"""订单 2963 · 会员列表**接口桩（mock）**：只用标准库实现的最小替身。

用途
----
S2-CRM 的会员列表接口尚未就绪时，用它做脚本自测（冒烟、故障注入）：

* 冒烟：``python3 member_list_stub.py --port 18081`` 之后
  ``BASE_URL=http://127.0.0.1:18081 TEST_TOKEN=local k6 run --stage 2s:1 member-space-members.k6.js``
* 故障注入：把阈值改成 ``p(95)<1`` 后必须以非零码退出。

**mock 结果不能当作测试环境结果**（汇总里 mode=mock）。
数据全部来自 `members.seed.json` 的虚构种子。

跑法::

    python3 member_list_stub.py --port 18081
"""

from __future__ import annotations

import argparse
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SEED_PATH = Path(__file__).with_name("members.seed.json")

_MEMBERS = []
_TOKENS = {"local"}


def load_seed(path: Path = SEED_PATH):
    raw = json.loads(path.read_text(encoding="utf-8"))
    members = []
    for item in raw["members"]:
        contacts = item.get("contacts") or []
        members.append(
            {
                "id": item["id"],
                "org_id": item["org_id"],
                "site_id": item["site_id"],
                "enterprise_name": item["enterprise_name"],
                "industry": item["industry"],
                "lifecycle_status": item["lifecycle_status"],
                "contacts": contacts,
                "contact_names": " ".join(c["name"] for c in contacts),
                "created_at": item["created_at"],
                "updated_at": item["updated_at"],
                "deleted_at": item.get("deleted_at"),
            }
        )
    return members


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 静默：压测时日志会淹没终端
        pass

    def _send(self, status: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/healthz":
            self._send(200, {"status": "ok", "members": len(_MEMBERS)})
            return
        if parsed.path != "/api/crm/members":
            self._send(404, {"code": "not_found"})
            return

        auth = self.headers.get("Authorization", "")
        token = auth.split(" ", 1)[1].strip() if auth.lower().startswith("bearer ") else ""
        if token not in _TOKENS:
            self._send(401, {"code": "unauthorized"})
            return

        q = parse_qs(parsed.query)
        page = int(q.get("page", ["1"])[0])
        page_size = int(q.get("page_size", ["20"])[0])
        industry = q.get("industry", [None])[0]
        lifecycle = q.get("lifecycle_status", [None])[0]
        keyword = q.get("keyword", [None])[0]
        search_field = q.get("search_field", [None])[0]

        rows = _MEMBERS
        if industry:
            rows = [m for m in rows if m["industry"] == industry]
        if lifecycle:
            rows = [m for m in rows if m["lifecycle_status"] == lifecycle]
        if keyword:
            if search_field == "contact_name":
                rows = [m for m in rows if keyword in m["contact_names"]]
            else:
                rows = [m for m in rows if keyword in m["enterprise_name"]]

        total = len(rows)
        pages = (total + page_size - 1) // page_size
        window = rows[(page - 1) * page_size : (page - 1) * page_size + page_size]
        items = [
            {
                "id": m["id"],
                "org_id": m["org_id"],
                "site_id": m["site_id"],
                "enterprise_name": m["enterprise_name"],
                "industry": m["industry"],
                "lifecycle_status": m["lifecycle_status"],
                "contacts": m["contacts"],
                "created_at": m["created_at"],
                "updated_at": m["updated_at"],
                "deleted_at": m["deleted_at"],
            }
            for m in window
        ]
        self._send(
            200,
            {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages},
        )

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path != "/api/iam/auth/login":
            self._send(404, {"code": "not_found"})
            return
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except ValueError:
            self._send(400, {"code": "bad_json"})
            return
        if not payload.get("username") or not payload.get("password"):
            self._send(400, {"code": "missing_credentials"})
            return
        token = "local-" + secrets.token_hex(8)
        _TOKENS.add(token)
        self._send(200, {"access_token": token, "token_type": "bearer", "expires_in": 3600})


def main() -> None:
    global _MEMBERS
    parser = argparse.ArgumentParser(description="会员列表接口桩（mock）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18081)
    parser.add_argument("--seed", default=str(SEED_PATH))
    args = parser.parse_args()

    _MEMBERS = load_seed(Path(args.seed))
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    print("mock 会员列表接口桩已启动：http://%s:%d/api/crm/members" % (args.host, args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
