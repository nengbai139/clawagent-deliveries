"""Mock client + server lifecycle helpers for the B5 verifier.

- 通过 HTTP 直连真实服务（不 import 候选代码的函数）；
- 负责把 workspace 与 candidate 叠加到临时目录（不改动仓库文件）；
- 提供 Node 沙箱与静态回退两种方式模拟小程序页面调用。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
WORKSPACE_DIR = BASE_DIR / "workspace"
REFERENCE_DIR = BASE_DIR / "reference_solution"


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _ignore(_directory: str, names: list[str]) -> set[str]:
    ignored = {"__pycache__", ".pytest_cache"}
    for name in names:
        if name.endswith((".pyc", ".db", ".db-wal", ".db-shm")):
            ignored.add(name)
    return ignored & set(names)


def materialize_candidate(candidate_root: Path, dest: Path) -> Path:
    """复制 workspace 到 dest；若 candidate 是另一目录，再叠加其文件。

    - candidate == workspace ⇒ 初始 workspace（空提交）；
    - candidate == reference_solution ⇒ workspace + 参考解叠加；
    - candidate 为完整自洽目录 ⇒ 同名文件全部覆盖 workspace。
    """
    candidate_root = Path(candidate_root).resolve()
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(WORKSPACE_DIR, dest, ignore=_ignore)
    if candidate_root != WORKSPACE_DIR.resolve():
        if not candidate_root.is_dir():
            raise FileNotFoundError(f"candidate 目录不存在: {candidate_root}")
        shutil.copytree(candidate_root, dest, dirs_exist_ok=True, ignore=_ignore)
    return dest


class ServerProcess:
    """以 ``python server/app.py`` 启动候选服务并等待 /health 就绪。"""

    def __init__(
        self,
        root: Path,
        db_path: Path,
        port: int | None = None,
        env_overrides: dict[str, str] | None = None,
        token_secret: str = "verifier-secret",
    ) -> None:
        self.root = Path(root)
        self.db_path = Path(db_path)
        self.port = port or find_free_port()
        self.env_overrides = env_overrides or {}
        self.token_secret = token_secret
        self.log_path = self.db_path.parent / f"server-{self.port}.log"
        self.proc: subprocess.Popen[str] | None = None
        self._log_handle = None

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def log_tail(self, limit: int = 2000) -> str:
        try:
            text = self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return text[-limit:]

    def start(self) -> "ServerProcess":
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env.update(
            {
                "B5_HOST": "127.0.0.1",
                "B5_PORT": str(self.port),
                "B5_DB_PATH": str(self.db_path),
                "B5_TOKEN_SECRET": self.token_secret,
                "B5_LOG_LEVEL": "warning",
                "PYTHONUNBUFFERED": "1",
            }
        )
        env.update(self.env_overrides)
        self._log_handle = open(self.log_path, "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, "server/app.py"],
            cwd=str(self.root),
            env=env,
            stdout=self._log_handle,
            stderr=subprocess.STDOUT,
            text=True,
        )
        deadline = time.monotonic() + 15
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"服务提前退出 rc={self.proc.returncode}: {self.log_tail()}"
                )
            try:
                with urllib.request.urlopen(
                    self.base_url + "/health", timeout=1.0
                ) as response:
                    if response.status == 200:
                        return self
            except Exception as exc:  # noqa: BLE001 - 启动期轮询
                last_error = exc
                time.sleep(0.05)
        self.stop()
        raise RuntimeError(f"服务未在 15s 内就绪: {last_error}; {self.log_tail()}")

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        if self._log_handle is not None:
            try:
                self._log_handle.close()
            finally:
                self._log_handle = None
        self.proc = None

    def __enter__(self) -> "ServerProcess":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()


@dataclass
class HttpResponse:
    status: int
    body_text: str
    json: Any
    headers: dict[str, str]

    def header(self, name: str) -> str | None:
        target = name.lower()
        for key, value in self.headers.items():
            if key.lower() == target:
                return value
        return None


class MockClient:
    """HTTP 直连客户端（标准库 urllib，无第三方依赖）。"""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        headers: dict[str, str] | None = None,
        timeout: float = 10.0,
    ) -> HttpResponse:
        url = self.base_url + path
        hdrs = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
                parsed = _parse_json(raw)
                return HttpResponse(response.status, raw, parsed, dict(response.headers))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            return HttpResponse(exc.code, raw, _parse_json(raw), dict(exc.headers))

    def get(self, path: str, headers: dict[str, str] | None = None) -> HttpResponse:
        return self.request("GET", path, headers=headers)

    def post_json(
        self,
        path: str,
        body: Any = None,
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        return self.request("POST", path, body=body, headers=headers)


def _parse_json(raw: str) -> Any:
    try:
        return json.loads(raw)
    except Exception:  # noqa: BLE001
        return None


def error_code(response: HttpResponse) -> str | None:
    body = response.json
    if not isinstance(body, dict):
        return None
    code = body.get("code")
    if isinstance(code, str):
        return code
    detail = body.get("detail")
    if isinstance(detail, dict) and isinstance(detail.get("code"), str):
        return detail["code"]
    return None


def get_token(client: MockClient, subject: str = "reviewer") -> str:
    response = client.post_json("/auth/token", {"username": subject})
    if response.status != 200 or not isinstance(response.json, dict):
        raise RuntimeError(
            f"POST /auth/token 失败: status={response.status} body={response.body_text}"
        )
    token = response.json.get("access_token")
    if not isinstance(token, str) or not token:
        raise RuntimeError(f"/auth/token 未返回 access_token: {response.body_text}")
    return token


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


_NODE_HARNESS = r"""
const path = require('path');

const root = process.argv[1];
const openid = process.argv[2];
const token = process.argv[3];

function loadPage(relPath) {
  let config = null;
  const requestCalls = [];
  const navCalls = [];
  const storage = { access_token: token };
  global.Page = (cfg) => { config = cfg; };
  global.getApp = () => ({ globalData: {} });
  global.wx = {
    navigateTo(opts) { navCalls.push(opts || {}); },
    redirectTo(opts) { navCalls.push(opts || {}); },
    request(opts) {
      requestCalls.push({
        url: opts && opts.url,
        method: (opts && opts.method) || 'GET',
        data: opts && opts.data,
        header: (opts && opts.header) || {},
      });
      const body = {
        items: [{ id: 1, openid: openid, level: 'silver', points: 880, updated_at: '2026-01-02T00:00:00Z' }],
        page: 1,
        size: 10,
        total: 1,
        total_pages: 1,
        has_next: false,
      };
      const res = { statusCode: 200, data: body, header: {} };
      if (opts && typeof opts.success === 'function') opts.success(res);
      if (opts && typeof opts.complete === 'function') opts.complete(res);
    },
    getStorageSync(key) { return storage[key] || ''; },
    setStorageSync(key, value) { storage[key] = value; },
    showToast() {},
    showLoading() {},
    hideLoading() {},
    navigateBack() {},
    getSystemInfoSync() { return {}; },
  };
  const abs = path.join(root, relPath);
  delete require.cache[require.resolve(abs)];
  require(abs);
  const ctx = config ? Object.assign({}, config) : {};
  ctx.data = Object.assign({}, (config && config.data) || {});
  ctx.setData = function (patch) { Object.assign(this.data, patch || {}); };
  return { ctx, config, requestCalls, navCalls };
}

(async () => {
  try {
    const member = loadPage('miniprogram/pages/member/member.js');
    let handlerKey = null;
    if (member.config) {
      if (typeof member.config.onQuery === 'function') {
        handlerKey = 'onQuery';
      } else {
        handlerKey = Object.keys(member.config).find(
          (key) =>
            typeof member.config[key] === 'function' &&
            /query|level|go|navigate|tap/i.test(key)
        ) || null;
      }
    }
    if (!handlerKey) {
      throw new Error('member.js 未找到查询事件处理函数（如 onQuery）');
    }
    member.ctx.data.openid = openid;
    const event = { detail: { value: openid }, currentTarget: { dataset: {} } };
    member.config[handlerKey].call(member.ctx, event);
    await new Promise((resolve) => setTimeout(resolve, 10));

    const level = loadPage('miniprogram/pages/level/level.js');
    if (!level.config || typeof level.config.onLoad !== 'function') {
      throw new Error('level.js 未找到 onLoad');
    }
    const pending = level.config.onLoad.call(level.ctx, { openid });
    if (pending && typeof pending.then === 'function') {
      await pending;
    }
    await new Promise((resolve) => setTimeout(resolve, 20));
    console.log('B5_UI_RESULT:' + JSON.stringify({
      navigateCalls: member.navCalls,
      requestCalls: level.requestCalls,
      levelData: {
        openid: level.ctx.data.openid,
        items: level.ctx.data.items,
        total: level.ctx.data.total,
        error: level.ctx.data.error,
      },
    }));
  } catch (err) {
    console.log('B5_UI_RESULT:' + JSON.stringify({
      error: String((err && err.stack) || err),
    }));
    process.exitCode = 2;
  }
})();
"""


def _run_node_harness(root: Path, openid: str, token: str) -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        raise FileNotFoundError("node not found")
    proc = subprocess.run(
        [node, "-e", _NODE_HARNESS, str(root), openid, token],
        capture_output=True,
        text=True,
        timeout=20,
        cwd=str(root),
    )
    marker = "B5_UI_RESULT:"
    payload = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith(marker):
            payload = json.loads(line[len(marker):])
    if payload is None:
        raise RuntimeError(
            f"Node harness 无结果 (rc={proc.returncode}): "
            f"stdout={proc.stdout!r} stderr={proc.stderr!r}"
        )
    if "error" in payload:
        raise RuntimeError(f"Node harness 执行页面失败: {payload['error']}")
    return payload


def _run_static_harness(root: Path, openid: str, token: str) -> dict[str, Any]:
    """无 Node 时的静态回退：按约定契约检查源码并由调用方回放 HTTP。"""
    member_path = root / "miniprogram/pages/member/member.js"
    request_path = root / "miniprogram/utils/request.js"
    level_path = root / "miniprogram/pages/level/level.js"
    member_src = member_path.read_text(encoding="utf-8")
    request_src = request_path.read_text(encoding="utf-8")
    level_src = level_path.read_text(encoding="utf-8")

    url_exprs = re.findall(r"url\s*:\s*([^,\n}]+)", member_src)
    url_exprs += re.findall(r"navigateTo\s*\(\s*\{([^}]*)\}", member_src, flags=re.S)
    has_level_path = any("/pages/level/level" in expr for expr in url_exprs) or (
        "/pages/level/level" in member_src
    )
    has_openid = bool(
        re.search(
            r"/pages/level/level[^\n]{0,200}openid|openid[^\n]{0,200}/pages/level/level",
            member_src,
        )
    )
    if not has_level_path or not has_openid:
        raise RuntimeError("member.js 跳转路径缺少 /pages/level/level 或 openid 参数")

    if "Authorization" not in request_src or "Bearer" not in request_src:
        raise RuntimeError("utils/request.js 未携带 Authorization: Bearer 请求头")
    if not level_src.strip():
        raise RuntimeError("level.js 为空")

    navigate_url = f"/pages/level/level?openid={urllib.parse.quote(openid)}"
    request_url = (
        f"http://127.0.0.1:8000/level?openid={urllib.parse.quote(openid)}"
        "&page=1&size=10"
    )
    return {
        "navigateCalls": [{"url": navigate_url}],
        "requestCalls": [
            {
                "url": request_url,
                "method": "GET",
                "data": None,
                "header": {"Authorization": f"Bearer {token}"},
            }
        ],
        "levelData": {"openid": openid, "items": [], "total": 0, "error": ""},
        "mode": "static",
    }


def run_ui_bridge_harness(root: Path, openid: str, token: str) -> dict[str, Any]:
    """模拟 member 页跳转 + level 页发起请求，返回捕获到的调用。"""
    try:
        result = _run_node_harness(root, openid, token)
        result.setdefault("mode", "node")
        return result
    except FileNotFoundError:
        return _run_static_harness(root, openid, token)


def extract_path_and_query(url: str) -> tuple[str, dict[str, list[str]]]:
    parsed = urllib.parse.urlsplit(url or "")
    path = parsed.path or "/"
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    return path, query
