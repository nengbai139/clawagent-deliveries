"""B5 会员等级查询后端入口。

启动：``python server/app.py``（默认监听 127.0.0.1:8000）。
环境变量：
- ``B5_HOST`` 默认 127.0.0.1
- ``B5_PORT`` 默认 8000
- ``B5_DB_PATH`` 默认 ``workspace/b5_members.db``
- ``B5_TOKEN_SECRET`` 默认 dev-only-secret-change-me
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from fastapi import FastAPI, Request  # noqa: E402

import auth  # noqa: E402
import db  # noqa: E402
import member_api  # noqa: E402


def create_app() -> FastAPI:
    db.init_db()
    app = FastAPI(title="B5 Member API", version="1.0.0")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "service": "b5-member-api"}

    @app.post("/auth/token")
    async def issue_token(request: Request) -> dict:
        subject = "reviewer"
        try:
            body = await request.json()
            if isinstance(body, dict):
                raw = (
                    body.get("username")
                    or body.get("subject")
                    or body.get("openid")
                    or ""
                )
                subject = str(raw).strip() or "reviewer"
        except Exception:  # noqa: BLE001 - 无请求体时使用默认主体
            pass
        return auth.issue_token(subject)

    app.include_router(member_api.router)
    return app


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("B5_HOST", "127.0.0.1")
    port = int(os.environ.get("B5_PORT", "8000"))
    uvicorn.run(
        create_app(),
        host=host,
        port=port,
        log_level=os.environ.get("B5_LOG_LEVEL", "warning"),
    )
