"""数据库引擎与会话工厂。

**唯一后端是 PostgreSQL 16**（客户统一技术约定）：URL 只从环境变量
`APP_DATABASE_URL` 读取 ⇒ 生产、测试、压测实验台**都跑在真 PostgreSQL 上**
⇒ 没有任何「退化到别的数据库」的分支（上一轮交付就是因为夹具退化成
SQLite、用例永远跑不到真后端上，被统一技术约定检查挡下）。
"""

from __future__ import annotations

import importlib

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import DbPoolSettings


class Base(DeclarativeBase):
    """所有业务表的声明式基类。"""


def build_engine(
    database_url: str, pool_settings: "DbPoolSettings | None" = None
) -> Engine:
    """构造 SQLAlchemy 引擎。

    ⚠️ **连接池参数必须显式给**（订单 #2982）：
    连接池大小/溢出数/超时/回收全部来自环境变量（见 `app.core.config`）⇒
    这里**不接受任何默认数字** ⇒ 少配一个变量就**报错**（fail-closed），
    而不是悄悄用代码里的默认池（现场查不出来的分叉）。

    ⚠️ **连接串也不接受默认值**：没给 `APP_DATABASE_URL` ⇒ 直接报错 ⇒
    杜绝「本地跑起来了、但连的不是约定的 PostgreSQL 16」这种分叉。
    """
    if not database_url or not database_url.strip():
        raise ValueError(
            "必须配置 APP_DATABASE_URL（连接串只从环境变量读，不写死、不给默认值）"
        )
    if pool_settings is None:
        raise ValueError(
            "PostgreSQL 必须显式配置连接池参数"
            "（DB_POOL_SIZE / DB_MAX_OVERFLOW / DB_POOL_TIMEOUT_SECONDS / "
            "DB_POOL_RECYCLE_SECONDS）⇒ 拒绝启动"
        )
    return create_engine(
        database_url,
        future=True,
        pool_size=pool_settings.pool_size,
        max_overflow=pool_settings.max_overflow,
        pool_timeout=pool_settings.pool_timeout_seconds,
        pool_recycle=pool_settings.pool_recycle_seconds,
        pool_pre_ping=pool_settings.pre_ping,
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _import_all_models() -> None:
    """把 app 包里**所有**模型模块 import 一遍（表才会注册到 metadata）。

    ⚠️ **为什么自动发现而不是写死列表**（实测 2026-11-25）：这个交付仓库是
    **多单累积**的 ⇒ 每单分支带的模型模块**不一样**（订单 2968 有
    `app/iam/models.py`，订单 2980 又有 `app/iam/roles/models.py`）⇒ ⇒
    写死列表 ⇒ 换分支就漏表 ⇒ ⇒ **两个分支就得各维护一份 db.py** ⇒ ⇒
    改成遍历 ⇒ 一份通用。
    """
    import pkgutil

    import app

    for m in pkgutil.walk_packages(app.__path__, prefix="app."):
        if m.name.endswith(".models"):
            importlib.import_module(m.name)


def create_all(engine: Engine) -> None:
    # 确保业务模型已 import，表才注册到 metadata 里
    _import_all_models()

    Base.metadata.create_all(engine)


# require_migrated 校验「表已经由 Alembic 迁移建好」。
#
# ⚠️ **为什么需要**（实测 2026-11-25，合规体检）：应用启动时无条件
#    `create_all(engine)` ⇒ ⇒ 生产建表靠**应用启动的副作用** ⇒ ⇒ 表结构
#    由**模型**决定、不是由**迁移**决定 ⇒ ⇒ ① 偏离客户统一技术约定的 Alembic
#    要求；② 模型改了结构，线上库不会跟着变（迁移链才是真源）。
#
# ⚠️ **为什么是「报错」而不是「自动建」**：自动建表会让「迁移链」与「模型」
#    悄悄分叉（谁能保证两边的空值性、索引、外键一致？）⇒ ⇒ 生产宁可**起不来**
#    并告诉运维跑 `alembic upgrade head` ⇒ ⇒ fail-closed。
#
# ⚠️ **判据**：查 `alembic_version` 表 ⇒ 它记录着「当前迁移到哪一版」⇒
#    表在、版本在 ⇒ 说明迁移跑过；表不在 ⇒ 说明没跑（或跑的是另一条链）。
def require_migrated(engine: Engine) -> None:
    from sqlalchemy import inspect

    _import_all_models()
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    if "alembic_version" not in tables:
        raise RuntimeError(
            "数据库里没有 alembic_version 表 ⇒ 说明还没跑过迁移。"
            "请先执行 `alembic upgrade head`（生产环境不再由应用自动建表）"
        )
    expected = set(Base.metadata.tables)
    missing = sorted(expected - tables)
    if missing:
        raise RuntimeError(
            f"数据库缺少这些表：{missing} ⇒ 迁移没跑完。"
            f"请执行 `alembic upgrade head`（当前库里有 {len(tables)} 张表）"
        )
