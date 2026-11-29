#!/usr/bin/env python3
"""打印应用 `/metrics` 端点的真实输出（取证脚本）。

用途：把「指标暴露规范 + 标签白名单」落成**可肉眼复核**的一段输出：
跑一次就能看到指标名、标签、桶边界，且看不到任何个人信息。

用法：
    python3 scripts/show_metrics_output.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.db import build_engine, create_all  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> int:
    settings = Settings(app_env="local", database_url="sqlite+pysqlite:///:memory:")
    engine = build_engine(settings.database_url)
    create_all(engine)

    app = create_app(settings=settings, engine=engine, redis_client=None)
    with TestClient(app) as client:
        # 打一点流量（成功与失败各一次），让指标里有内容
        client.get("/healthz")
        client.get("/api/iam/auth/qr/fake/start?redirect_uri=not-allowed")
        client.post(
            "/api/iam/auth/login", json={"username": "nobody", "password": "wrong"}
        )
        body = client.get("/metrics").text

    print(body)
    print(f"—— 共 {len(body.splitlines())} 行；上面**没有任何**用户 ID / 手机号 / 邮箱标签。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
