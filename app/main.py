"""应用装配。

生产启动：
    uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000

测试：直接调用 create_app(...) 注入 SQLite 引擎、fakeredis 与 FakeProvider。
"""

from __future__ import annotations

import logging

from fastapi import FastAPI

from app.api.iam.auth import login as login_routes
from app.api.iam.auth import totp as totp_routes
from app.api.iam.auth import qr as qr_routes
from app.api.iam.me import identities as identity_routes
from app.api.crm import membership_history_api as membership_history_routes
from app.core.config import Settings
from app.core.config import validate_settings
from app.core.db import build_engine, build_session_factory, create_all, require_migrated
from app.core.redis_client import build_redis_client
from app.crm.permissions import IamProvider, MockIamProvider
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
    iam_provider: IamProvider | None = None,
) -> FastAPI:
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
        engine = build_engine(settings.database_url)
    # ⚠️ **生产不建表，只校验**（2026-11-25 合规体检）。
    #
    #	原先这里无条件 `create_all(engine)` ⇒ ⇒ 生产建表靠**应用启动副作用** ⇒
    #	⇒ 表结构由**模型**决定、而不是**迁移** ⇒ ⇒ 偏离客户统一技术约定的
    #	Alembic 要求（且模型改了结构、线上库却不会跟着变）⇒ ⇒ 现在：
    #
    #	  - **生产**：表必须已经由 `alembic upgrade head` 建好 ⇒ 缺表就**报错
    #	    并说清怎么建**（fail-closed）⇒ 而不是悄悄建出一张和迁移不一致的表；
    #	  - **非生产**：仍然 `create_all`（本地开发与单测要的是「一条命令就能跑」）。
    if settings.is_production:
        require_migrated(engine)
    elif settings.allow_auto_create_tables:
        # ⚠️ **显式开了 `APP_ALLOW_AUTO_CREATE_TABLES=1`** ⇒ ⇒ 恢复「一条
        #    命令就能跑」的旧行为（**本地开发用，不作交付证据**）。
        create_all(engine)
    else:
        # ⚠️ **非生产也不再无条件 `create_all`**（实测 2026-12-01，订单
        #    #2913/#2961/#2963/#2974/#2889 五单同款）。
        #
        # 评审退回本单（#2889）的根因是「验收证据全部来自内存 SQLite / 表由
        # `create_all` 建出 ⇒ ⇒ 仓库里的 `migrations/versions/0004_*.py`
        # **从来没有任何用例执行过**」。
        #
        # ⚠️ **为什么「非生产也 create_all」会让整改白做**：本文件末尾有
        #    **模块级 `app = create_app()`** ⇒ ⇒ 任何 `import app.main`
        #    （包括 `tests/conftest.py` 的 `from app.main import create_app`）
        #    都会**立刻**跑一遍 `create_app()` ⇒ ⇒ 而它会先 `create_all`
        #    ⇒ ⇒ **表由模型建出、`alembic_version` 表根本不存在** ⇒ ⇒
        #    随后夹具再跑 `alembic upgrade head` ⇒ ⇒ **撞 DuplicateTable**
        #    （实测：`relation "employees" already exists`）。
        #
        # ⇒ ⇒ 后果是：**在全新空库上跑必然红**，而在**建过表的旧库**上跑
        #    却是绿的 ⇒ ⇒ ⇒ 「PG16 上 N passed」这条证据**只在库是旧的
        #    时候成立**。
        #
        # ⇒ ⇒ 现在：**建表权只交给迁移链** ⇒ ⇒ 表只可能由 `alembic upgrade
        #    head` 建出 ⇒ ⇒ `alembic_version` 一定在 ⇒ ⇒ 迁移链真的被执行了。
        #
        # ⚠️ **`crm_change_log` 桩表照旧要显式建**（它是「企业变更历史」
        #    工单的桩，**独立 metadata ⇒ 不进本单的主迁移链** ⇒ ⇒ 迁移链
        #    建不出它）⇒ ⇒ 这里建 ⇒ ⇒ 但**业务表**（`crm_companies` /
        #    `crm_memberships` / `employees` …）**只由迁移链建**。
        require_migrated(engine)

        # ⚠️ `crm_change_log` 是「企业变更历史」工单的**桩表**（独立 metadata，
        #    不进主迁移链 ⇒ 见 app/crm/change_log.py 的说明）⇒ ⇒ 本地/单测
        #    需要显式建它；生产由对方的迁移建（合入后删掉本单这段）。
        from app.crm.change_log import ensure_change_log_table

        ensure_change_log_table(engine)

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.redis = redis_client if redis_client is not None else build_redis_client(settings.redis_url)
    app.state.qr_providers = ProviderRegistry(providers or [])
    app.state.totp_verifier = totp_verifier or NotImplementedTotpVerifier()
    # IAM 接缝：S2-IAM 合入后把这里的桩换成正式实现 ⇒ 接口层不用动
    app.state.iam_provider = iam_provider or MockIamProvider()

    app.include_router(login_routes.router)
    app.include_router(totp_routes.router)
    app.include_router(qr_routes.router)
    app.include_router(identity_routes.router)
    app.include_router(membership_history_routes.router)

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


# ⚠️ **模块级不构造 app**（实测 2026-12-01，订单 #2913/#2961/#2963/#2974/
#    #2889 五单同款）。
#
# 原先这里是 `app = create_app()` ⇒ ⇒ **任何 `import app.main` 都会立刻
# 构造一个 app** ⇒ ⇒ 而 `create_app()` 内部会 `create_all(engine)` ⇒ ⇒
# ⇒ ⇒ **表由模型建出、`alembic_version` 表根本不存在** ⇒ ⇒ 随后测试夹具
# 跑 `alembic upgrade head` ⇒ ⇒ **撞 DuplicateTable**
# （实测：`relation "employees" already exists`）。
#
# ⇒ ⇒ 后果：**在全新空库上跑必然红**，在**建过表的旧库**上却是绿的
# ⇒ ⇒ ⇒ 「PG16 上 N passed」只在库是旧的时候成立 ⇒ ⇒ ⇒ 迁移链其实
# **一次都没在真 PG16 上执行过**（这正是评审退回本单的理由）。
#
# ⇒ ⇒ 现在：**import 不再有任何副作用** ⇒ ⇒ 库只可能由迁移链建表。
#
# ⚠️ **服务怎么起**（ASGI 服务器要一个可导入的对象）：
#     uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
#   （`--factory` ⇒ 调 `create_app()`；**不要**用 `app.main:app` ⇒ ⇒
#   那个名字现在不存在了）
#
# ⚠️ **想保留 `app.main:app` 这个名字** ⇒ ⇒ 用下面的惰性 `__getattr__`：
#     它只在**真的有人访问 `app.main.app` 时**才构造 ⇒ ⇒ import 仍然无副作用。
def __getattr__(name: str):
    """惰性构造模块级 `app`（PEP 562）。

    ⚠️ **为什么惰性而不是直接 `app = create_app()`**：见上面那段注释
    ⇒ ⇒ import 时的副作用会在**任何人还没决定要不要建表**时就把表建出来
    ⇒ ⇒ 迁移链因此永远轮不到执行。
    """
    if name == "app":
        application = create_app()
        globals()["app"] = application
        return application
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
