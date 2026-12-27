"""Verifier 运行框架：构建/启动候选 workspace（H2 或 PostgreSQL），并从外部做黑盒检查。"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VERIFIER_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = VERIFIER_DIR.parent
INITIAL_DIR = PACKAGE_ROOT / "initial"
REFERENCE_DIR = PACKAGE_ROOT / "reference"
DEFAULT_WORKSPACE = REFERENCE_DIR

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _parse(raw: str) -> Any:
    try:
        return json.loads(raw)
    except Exception:
        return raw


def http_json(
    method: str,
    url: str,
    payload: dict | None = None,
    timeout: float = 20.0,
    accept: str = "application/json",
) -> tuple[int, Any]:
    data = None
    headers = {"Accept": accept}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, _parse(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        return exc.code, _parse(exc.read().decode("utf-8", errors="replace"))
    except Exception as exc:  # 网络错误统一用 status=0，交给调用方计入错误率
        return 0, {"error": str(exc)}


def _detect_maven(backend_dir: Path) -> list[str]:
    env_mvn = os.environ.get("B5_MAVEN")
    if env_mvn:
        return [env_mvn]
    which = shutil.which("mvn")
    if which:
        return [which]
    mvnw = backend_dir / "mvnw"
    if mvnw.exists():
        return ["sh", str(mvnw)]
    raise RuntimeError("Maven 3.9+ not found; install mvn or set B5_MAVEN")


@dataclass
class WorkspaceConfig:
    workspace: Path
    maven: list[str]
    maven_repo: str | None
    db_mode: str
    db_url: str | None
    db_user: str
    db_password: str
    renewal_days: int
    log_dir: Path

    @classmethod
    def from_env(cls) -> "WorkspaceConfig":
        workspace = Path(os.environ.get("B5_WORKSPACE", str(DEFAULT_WORKSPACE))).resolve()
        mode = os.environ.get("B5_DB_MODE")
        if mode is None:
            mode = "postgres" if os.environ.get("B5_DB_URL") else "h2"
        if mode not in {"h2", "postgres"}:
            raise ValueError(f"B5_DB_MODE must be h2 or postgres, got {mode!r}")
        log_dir = Path(
            os.environ.get("B5_LOG_DIR")
            or str(VERIFIER_DIR / ".run" / f"run-{os.getpid()}-{int(time.time())}")
        ).resolve()
        log_dir.mkdir(parents=True, exist_ok=True)
        return cls(
            workspace=workspace,
            maven=_detect_maven(workspace / "backend"),
            maven_repo=os.environ.get("B5_MAVEN_REPO"),
            db_mode=mode,
            db_url=os.environ.get("B5_DB_URL", "jdbc:postgresql://127.0.0.1:5432/b5_renewal"),
            db_user=os.environ.get("B5_DB_USER", "b5"),
            db_password=os.environ.get("B5_DB_PASSWORD", "b5pass"),
            renewal_days=int(os.environ.get("B5_RENEWAL_DAYS", "30")),
            log_dir=log_dir,
        )

    @property
    def p95_threshold_ms(self) -> float:
        return float(os.environ.get("B5_P95_THRESHOLD_MS", "2000"))

    @property
    def error_rate_max(self) -> float:
        return float(os.environ.get("B5_ERROR_RATE_MAX", "0.0"))

    @property
    def concurrency_n(self) -> int:
        return int(os.environ.get("B5_CONCURRENCY_N", "10"))

    @property
    def concurrency_rounds(self) -> int:
        return int(os.environ.get("B5_CONCURRENCY_ROUNDS", "5"))


def ensure_node_modules(frontend_dir: Path) -> None:
    node_modules = frontend_dir / "node_modules"
    if node_modules.exists():
        return
    shared = os.environ.get("B5_NODE_MODULES")
    if shared and Path(shared).exists():
        node_modules.symlink_to(Path(shared).resolve(), target_is_directory=True)
        return
    npm = os.environ.get("B5_NPM") or shutil.which("npm")
    if not npm:
        raise RuntimeError("npm not found; install Node 18+ / npm 9+")
    result = subprocess.run(
        [npm, "ci", "--no-audit", "--no-fund"],
        cwd=frontend_dir,
        capture_output=True,
        text=True,
        timeout=600,
    )
    if result.returncode != 0:
        raise RuntimeError(f"npm ci failed:\n{result.stdout[-3000:]}\n{result.stderr[-3000:]}")


def build_backend(cfg: WorkspaceConfig) -> Path:
    backend_dir = cfg.workspace / "backend"
    cmd = [*cfg.maven, "-q", "-DskipTests", "package"]
    if cfg.maven_repo:
        cmd.append(f"-Dmaven.repo.local={cfg.maven_repo}")
    result = subprocess.run(cmd, cwd=backend_dir, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(
            f"backend build failed in {backend_dir}:\n{result.stdout[-4000:]}\n{result.stderr[-4000:]}"
        )
    jars = [p for p in (backend_dir / "target").glob("*.jar") if not p.name.endswith(".original")]
    if not jars:
        raise RuntimeError(f"no jar produced in {backend_dir / 'target'}")
    return max(jars, key=lambda p: p.stat().st_mtime)


def _log_tail(path: Path, lines: int = 60) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except Exception:
        return "<no log>"


def wait_http(
    url: str,
    timeout: float,
    proc: subprocess.Popen | None = None,
    log_path: Path | None = None,
    accept: str = "application/json",
) -> Any:
    deadline = time.time() + timeout
    last: Any = None
    while time.time() < deadline:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(
                f"process exited with {proc.returncode} before {url} became ready:\n"
                f"{_log_tail(log_path) if log_path else ''}"
            )
        status, body = http_json("GET", url, timeout=2.0, accept=accept)
        if status == 200:
            return body
        last = (status, body)
        time.sleep(0.25)
    raise RuntimeError(f"timed out waiting for {url}: {last}\n{_log_tail(log_path) if log_path else ''}")


class Workbench:
    def __init__(self, cfg: WorkspaceConfig):
        self.cfg = cfg
        self.processes: list[subprocess.Popen] = []
        self._files: list[Any] = []
        self.backend_port: int | None = None
        self.frontend_port: int | None = None
        self.jar: Path | None = None

    @property
    def api_url(self) -> str:
        assert self.backend_port is not None
        return f"http://127.0.0.1:{self.backend_port}"

    @property
    def frontend_url(self) -> str:
        assert self.frontend_port is not None
        return f"http://127.0.0.1:{self.frontend_port}"

    def start(self) -> None:
        java = os.environ.get("B5_JAVA") or shutil.which("java")
        if not java:
            raise RuntimeError("java not found; install JDK 17+")
        self.jar = build_backend(self.cfg)

        backend_port = free_port()
        env = os.environ.copy()
        env["B5_RENEWAL_DAYS"] = str(self.cfg.renewal_days)
        cmd = [java, "-jar", str(self.jar), f"--server.port={backend_port}"]
        if self.cfg.db_mode == "h2":
            cmd.append("--spring.profiles.active=h2")
        else:
            env["B5_DB_URL"] = str(self.cfg.db_url)
            env["B5_DB_USER"] = self.cfg.db_user
            env["B5_DB_PASSWORD"] = self.cfg.db_password
        backend_log = self.cfg.log_dir / f"backend-{backend_port}.log"
        backend_file = backend_log.open("w", encoding="utf-8")
        self._files.append(backend_file)
        backend_proc = subprocess.Popen(
            cmd,
            cwd=self.cfg.workspace / "backend",
            env=env,
            stdout=backend_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self.processes.append(backend_proc)
        wait_http(f"http://127.0.0.1:{backend_port}/api/health", 90, backend_proc, backend_log)
        self.backend_port = backend_port

        frontend_dir = self.cfg.workspace / "frontend"
        ensure_node_modules(frontend_dir)
        frontend_port = free_port()
        npm = os.environ.get("B5_NPM") or shutil.which("npm")
        if not npm:
            raise RuntimeError("npm not found; install Node 18+ / npm 9+")
        fenv = os.environ.copy()
        fenv["VITE_API_TARGET"] = f"http://127.0.0.1:{backend_port}"
        fenv["VITE_PORT"] = str(frontend_port)
        frontend_log = self.cfg.log_dir / f"frontend-{frontend_port}.log"
        frontend_file = frontend_log.open("w", encoding="utf-8")
        self._files.append(frontend_file)
        frontend_proc = subprocess.Popen(
            [npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(frontend_port)],
            cwd=frontend_dir,
            env=fenv,
            stdout=frontend_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self.processes.append(frontend_proc)
        wait_http(f"http://127.0.0.1:{frontend_port}/", 90, frontend_proc, frontend_log, accept="text/html")
        self.frontend_port = frontend_port

        meta = {
            "workspace": str(self.cfg.workspace),
            "jar": str(self.jar),
            "db_mode": self.cfg.db_mode,
            "renewal_days": self.cfg.renewal_days,
            "backend_port": backend_port,
            "frontend_port": frontend_port,
            "backend_log": str(backend_log),
            "frontend_log": str(frontend_log),
        }
        (self.cfg.log_dir / "harness.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    def stop(self) -> None:
        for proc in reversed(self.processes):
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
        deadline = time.time() + 5
        for proc in self.processes:
            while proc.poll() is None and time.time() < deadline:
                time.sleep(0.05)
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
        for handle in self._files:
            try:
                handle.close()
            except Exception:
                pass


def copy_workspace(src: Path, dest: Path) -> Path:
    ignore = shutil.ignore_patterns(
        "node_modules", "target", "dist", ".run", "__pycache__", ".pytest_cache", "*.pyc", "local_*.db"
    )
    shutil.copytree(src, dest, ignore=ignore)
    node_modules = _find_node_modules(src)
    if node_modules is not None:
        dest_nm = dest / "frontend" / "node_modules"
        if not dest_nm.exists():
            dest_nm.symlink_to(node_modules.resolve(), target_is_directory=True)
    return dest


def _find_node_modules(workspace: Path) -> Path | None:
    candidates = [
        os.environ.get("B5_NODE_MODULES"),
        str(workspace / "frontend" / "node_modules"),
        str(REFERENCE_DIR / "frontend" / "node_modules"),
        str(INITIAL_DIR / "frontend" / "node_modules"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return Path(candidate)
    return None


def run_nested_pytest(
    workspace: Path,
    test_files: list[str],
    log_dir: Path,
    timeout: int = 420,
) -> tuple[int, str]:
    env = os.environ.copy()
    env["B5_WORKSPACE"] = str(workspace)
    env["B5_LOG_DIR"] = str(log_dir)
    cmd = [sys.executable, "-m", "pytest", "-q", "--tb=short", "--browser=chromium", *test_files]
    result = subprocess.run(
        cmd,
        cwd=VERIFIER_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return result.returncode, (result.stdout or "") + (result.stderr or "")
