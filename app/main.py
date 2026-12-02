"""应用装配。

生产启动：
    uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000

测试：直接调用 create_app(...) 注入引擎（**真 PostgreSQL 16**）、fakeredis 与 FakeProvider。
"""

from __future__ import annotations

import logging

from fastapi import FastAPI

from app.api.iam.auth import login as login_routes
from app.api.iam.auth import totp as totp_routes
from app.api.iam.auth import qr as qr_routes
from app.api.iam.me import identities as identity_routes
from app.core.config import Settings
from app.core.config import validate_settings
from app.core.db import build_engine, build_session_factory, create_all, require_migrated
from app.core.redis_client import build_redis_client
from app.iam.auth.qr.registry import ProviderRegistry
from app.iam.auth.totp import NotImplementedTotpVerifier

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    engine=None,
    redis_client=None,
    providers: list | None = None,
    totp_verifier=None,
    auto_create_tables: bool | None = None,
) -> FastAPI:
    """装配应用。

    ⚠️ **`auto_create_tables`**（订单 #2982 修订）：
    - `None`（默认）⇒ 生产**不建表**只校验迁移，非生产仍然 `create_all`；
    - `False` ⇒ **只校验**「迁移跑过了」（`require_migrated`）⇒ ⇒ **测试用的
      就是这条路径** ⇒ 表**只能**由 `alembic upgrade head` 建出 ⇒ ⇒
      「create_all 顶替迁移链」这种假证据在测试里根本不可能发生。
    """
    settings = settings or Settings.from_env()

    # ⚠️ **生产守卫**（2026-11-25，订单 #2968 合规体检）：生产环境用**兜底
    #    默认密钥**（它写在公开的交付仓库里）⇒ 等于用公开已知的密钥签发登录
    #    令牌 ⇒ ⇒ **拒绝启动**（fail-closed）⇒ 而不是照常起来再让人发现。
    validate_settings(settings)

    app = FastAPI(
        title="会员空间平台 · IAM",
        version="0.1.0",
        description="扫码登录适配器接口、state 校验与身份绑定流程",
    )

    if engine is None:
        # ⚠️ **连接池参数来自环境变量**（订单 #2982）：PostgreSQL 下缺任何一项
        #    都会在 `build_engine` 里**报错**⇒ 不会带着「悄悄的默认值」上线。
        engine = build_engine(
            settings.database_url, pool_settings=settings.db_pool_settings
        )
    # ⚠️ **生产不建表，只校验**（2026-11-25 合规体检）。
    #
    #	原先这里无条件 `create_all(engine)` ⇒ ⇒ 生产建表靠**应用启动副作用** ⇒
    #	⇒ 表结构由**模型**决定、而不是**迁移** ⇒ ⇒ 偏离客户统一技术约定的
    #	Alembic 要求（且模型改了结构、线上库却不会跟着变）⇒ ⇒ 现在：
    #
    #	  - **生产**：表必须已经由 `alembic upgrade head` 建好 ⇒ 缺表就**报错
    #	    并说清怎么建**（fail-closed）⇒ 而不是悄悄建出一张和迁移不一致的表；
    #	  - **非生产**：仍然 `create_all`（本地开发要的是「一条命令就能跑」）；
    #	  - **单测**（订单 #2982 修订）：显式传 `auto_create_tables=False` ⇒
    #	    只校验迁移 ⇒ ⇒ **表只能由迁移链建出** ⇒ ⇒ 测试证据不会假。
    if auto_create_tables is None:
        auto_create_tables = not settings.is_production
    if auto_create_tables:
        create_all(engine)
    else:
        require_migrated(engine)

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.redis = redis_client if redis_client is not None else build_redis_client(settings.redis_url)
    app.state.qr_providers = ProviderRegistry(providers or [])
    app.state.totp_verifier = totp_verifier or NotImplementedTotpVerifier()

    app.include_router(login_routes.router)
    app.include_router(totp_routes.router)
    app.include_router(qr_routes.router)
    app.include_router(identity_routes.router)

    @app.get("/healthz", tags=["ops"])
    def healthz():
        return {"status": "ok"}

    @app.get("/api/iam/auth/qr/providers", tags=["iam-qr-login"])
    def list_providers():
        """列出已注册的扫码登录适配器（供前端判断可用厂商）。"""
        registry: ProviderRegistry = app.state.qr_providers
        health = {}
        for name in registry.names():
            adapter = registry.get(name)
            try:
                health[name] = bool(adapter.health_check())
            except Exception:  # noqa: BLE001 —— 探针不因单个厂商异常而失败
                health[name] = False
        return {"providers": registry.names(), "health": health}

    logger.info("app created: providers=%s", app.state.qr_providers.names())
    return app


# ⚠️ **模块级不再建 app**（订单 #2982 修订）：
# `import app.main` 就建引擎/建表 ⇒ 副作用（而且**没有 APP_DATABASE_URL 时会
# 直接炸**）⇒ ⇒ 启动一律用工厂：
#     uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
