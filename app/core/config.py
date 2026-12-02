"""集中读取环境变量配置。

约定（与投标方案一致）：配置与密钥只从环境变量读取，不落库、不写死在业务代码里。
测试通过构造 Settings 实例覆盖，不需要改环境变量。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, replace

# 扫码登录相关环境变量名（README 对接说明里用同一套名字）
ENV_APP_ENV = "APP_ENV"
ENV_DATABASE_URL = "APP_DATABASE_URL"

# 数据库连接池相关环境变量名（订单 #2982：数据库连接池与参数调优）
#
# ⚠️ **没有默认值**：按客户统一技术约定「配置与密钥只从环境变量读取」⇒
#    连接池参数必须由部署方显式给出 ⇒ 缺失/非法一律**报错**（fail-closed），
#    **不做静默默认回退**（否则「文件里写了 15、代码里悄悄回退成 5」这种
#    现场就查不出来的分叉会一直存在）。
ENV_DB_POOL_SIZE = "DB_POOL_SIZE"
ENV_DB_MAX_OVERFLOW = "DB_MAX_OVERFLOW"
ENV_DB_POOL_TIMEOUT_SECONDS = "DB_POOL_TIMEOUT_SECONDS"
ENV_DB_POOL_RECYCLE_SECONDS = "DB_POOL_RECYCLE_SECONDS"
ENV_DB_POOL_PRE_PING = "DB_POOL_PRE_PING"
ENV_REDIS_URL = "REDIS_URL"
ENV_TOKEN_SECRET = "APP_TOKEN_SECRET"
ENV_TOKEN_TTL = "APP_TOKEN_TTL_SECONDS"
ENV_QR_STATE_TTL = "APP_QR_STATE_TTL_SECONDS"
ENV_QR_BIND_TTL = "APP_QR_BIND_TICKET_TTL_SECONDS"
ENV_QR_TOTP_TTL = "APP_QR_TOTP_CHALLENGE_TTL_SECONDS"
ENV_QR_SKIP_TOTP = "APP_QR_LOGIN_SKIP_TOTP"
ENV_QR_FORCE_TOTP = "APP_QR_LOGIN_FORCE_TOTP"
ENV_QR_ALLOWLIST = "APP_QR_REDIRECT_ALLOWLIST"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_int_strict(name: str, environ: Mapping[str, str]) -> int | None:
    """严格读取整数环境变量：**缺失 → None，非法 → 抛异常**（不静默回退）。"""
    raw = environ.get(name)
    if raw is None or raw.strip() == "":
        return None
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(
            f"环境变量 {name} 必须是整数，当前值 {raw!r} 非法 ⇒ 拒绝启动"
        ) from exc


def _env_bool_strict(name: str, environ: Mapping[str, str], default: bool | None = None):
    """严格读取布尔环境变量：**缺失 → default（None 表示缺失），非法 → 抛异常**。"""
    raw = environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ValueError(
        f"环境变量 {name} 必须是布尔值（1/0、true/false、yes/no、on/off），"
        f"当前值 {raw!r} 非法 ⇒ 拒绝启动"
    )


@dataclass(frozen=True)
class DbPoolSettings:
    """SQLAlchemy 连接池参数（订单 #2982）。

    ⚠️ **全部来自环境变量**：这里只有字段与校验，**没有默认值** ⇒
    每个候选值只有一个受控来源（env / 配置文件）⇒ 不会出现「代码里写死
    一份、env 里写一份、两份不一致」的分叉。
    """

    pool_size: int
    max_overflow: int
    pool_timeout_seconds: int
    pool_recycle_seconds: int
    pre_ping: bool = False

    def __post_init__(self) -> None:
        if self.pool_size < 1:
            raise ValueError(f"DB_POOL_SIZE 必须 >= 1，当前值 {self.pool_size}")
        if self.max_overflow < 0:
            raise ValueError(f"DB_MAX_OVERFLOW 必须 >= 0，当前值 {self.max_overflow}")
        if self.pool_timeout_seconds < 1:
            raise ValueError(
                f"DB_POOL_TIMEOUT_SECONDS 必须 >= 1，当前值 {self.pool_timeout_seconds}"
            )
        if self.pool_recycle_seconds < 0:
            raise ValueError(
                f"DB_POOL_RECYCLE_SECONDS 必须 >= 0，当前值 {self.pool_recycle_seconds}"
            )

    @property
    def max_connections_per_worker(self) -> int:
        """单个进程（worker）能同时占用的数据库连接上限 = pool_size + max_overflow。"""
        return self.pool_size + self.max_overflow


# DEFAULT_TOKEN_SECRET 是**兜底默认值**（本地开发/单测用）。
#
# ⚠️ **它同时是「生产不许用它」的判据**（见 validate_settings）：因为这个值
#    **写在公开的交付仓库里**（任何人都能读到）⇒ ⇒ 生产拿它签发令牌等于
#    **用公开已知的密钥签发登录令牌**。
DEFAULT_TOKEN_SECRET = "dev-only-change-me"


def validate_settings(settings: "Settings") -> None:
    """校验配置；**不合法就抛异常**（调用方要么启动失败，要么不调它）。

    ⚠️ **为什么只在生产拦**（实测 2026-11-25，订单 #2968 合规体检）：
    #   - 本地开发与单测到处直接构造 `Settings()` ⇒ 若「没有默认值就不给」
    #     ⇒ 到处都得先配环境变量 ⇒ ⇒ 改造成本大；
    #   - 而**本地的默认值本身没有风险**（生产的密钥本来就不该是默认值）
    #     ⇒ ⇒ 只在生产拦，恰好堵住「忘配环境变量 ⇒ 用公开密钥上线」这条路。
    #
    ⚠️ **与客户统一技术约定的关系**：「配置与密钥只从环境变量读取」
    #   ⇒ 生产必须显式给 `APP_TOKEN_SECRET` ⇒ ⇒ 本闸门就是那条约定的守卫。
    """
    if not settings.is_production:
        return
    if not settings.database_url.strip():
        raise ValueError(
            "生产环境必须设置 APP_DATABASE_URL"
            "（不设默认值 ⇒ 缺配置时直接起不来，而不是悄悄连到别的库）"
        )
    if not settings.token_secret.strip():
        raise ValueError(
            "生产环境必须设置 APP_TOKEN_SECRET（当前为空 ⇒ 签发的登录令牌任何人都能伪造）"
        )
    if settings.token_secret == DEFAULT_TOKEN_SECRET:
        raise ValueError(
            "生产环境不能使用默认的 APP_TOKEN_SECRET（dev-only-change-me）："
            "该值写在公开的交付仓库里，任何人都能读到 ⇒ 等于用公开的密钥签发令牌"
        )


@dataclass(frozen=True)
class Settings:
    """运行期配置快照。"""

    app_env: str = "local"
    # ⚠️ **没有默认连接串**（订单 #2982 修订）：上一轮交付被「统一技术约定」检查
    #    挡下 ⇒ 夹具/默认把库钉死成 SQLite ⇒ 用例永远跑不到真 PostgreSQL 上
    #    ⇒ 证据是假的 ⇒ ⇒ 现在**只有 PostgreSQL 16** 一个后端 ⇒ 连接串
    #    **只从环境变量读**（`APP_DATABASE_URL`）⇒ 没配就是没配（不静默回退）。
    database_url: str = ""
    redis_url: str = "redis://localhost:6379/0"
    token_secret: str = DEFAULT_TOKEN_SECRET
    token_ttl_seconds: int = 3600
    # state / bind_ticket 默认 5 分钟
    qr_state_ttl_seconds: int = 300
    qr_bind_ticket_ttl_seconds: int = 300
    qr_totp_challenge_ttl_seconds: int = 300
    # 默认 false：扫码登录仍需 TOTP 二次验证（员工启用 TOTP 时）
    qr_login_skip_totp: bool = False
    # 置 true 时，所有扫码登录都强制走 TOTP（默认 false）
    qr_login_force_totp: bool = False
    # redirect_uri 白名单（逗号分隔），为空时 fail-closed
    qr_redirect_allowlist: tuple[str, ...] = ()

    # ---- 数据库连接池（订单 #2982）：**默认 None = 未配置** ----
    #
    # ⚠️ **默认 None 而不是具体数字** ⇒ 少写一个环境变量时，
    #    `db_pool_settings` 会**报错**而不是悄悄用一个「看起来合理」的默认值。
    db_pool_size: int | None = None
    db_max_overflow: int | None = None
    db_pool_timeout_seconds: int | None = None
    db_pool_recycle_seconds: int | None = None
    db_pool_pre_ping: bool = False

    @property
    def db_pool_settings(self) -> DbPoolSettings | None:
        """把四个连接池环境变量收成一份配置。

        - 四个都缺 ⇒ 返回 None（**未配置**连接池参数 ⇒ 建引擎时 fail-closed）；
        - 缺一部分 ⇒ **报错**（配置写一半最容易出事故）；
        - 全部齐 ⇒ 返回 DbPoolSettings（数值非法由其 `__post_init__` 拦）。
        """
        values = (
            self.db_pool_size,
            self.db_max_overflow,
            self.db_pool_timeout_seconds,
            self.db_pool_recycle_seconds,
        )
        present = [value for value in values if value is not None]
        if not present:
            return None
        if len(present) != len(values):
            missing = [
                name
                for name, value in (
                    (ENV_DB_POOL_SIZE, self.db_pool_size),
                    (ENV_DB_MAX_OVERFLOW, self.db_max_overflow),
                    (ENV_DB_POOL_TIMEOUT_SECONDS, self.db_pool_timeout_seconds),
                    (ENV_DB_POOL_RECYCLE_SECONDS, self.db_pool_recycle_seconds),
                )
                if value is None
            ]
            raise ValueError(
                f"数据库连接池参数只配了一部分 ⇒ 拒绝启动；缺失：{missing}"
            )
        return DbPoolSettings(
            pool_size=int(self.db_pool_size),
            max_overflow=int(self.db_max_overflow),
            pool_timeout_seconds=int(self.db_pool_timeout_seconds),
            pool_recycle_seconds=int(self.db_pool_recycle_seconds),
            pre_ping=self.db_pool_pre_ping,
        )

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"prod", "production"}

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        environ = os.environ if environ is None else environ
        allowlist = tuple(
            item.strip()
            for item in environ.get(ENV_QR_ALLOWLIST, "").split(",")
            if item.strip()
        )
        return cls(
            app_env=environ.get(ENV_APP_ENV, "local"),
            database_url=environ.get(ENV_DATABASE_URL, ""),
            redis_url=environ.get(ENV_REDIS_URL, "redis://localhost:6379/0"),
            token_secret=environ.get(ENV_TOKEN_SECRET, DEFAULT_TOKEN_SECRET),
            token_ttl_seconds=_env_int(ENV_TOKEN_TTL, 3600),
            qr_state_ttl_seconds=_env_int(ENV_QR_STATE_TTL, 300),
            qr_bind_ticket_ttl_seconds=_env_int(ENV_QR_BIND_TTL, 300),
            qr_totp_challenge_ttl_seconds=_env_int(ENV_QR_TOTP_TTL, 300),
            qr_login_skip_totp=_env_bool(ENV_QR_SKIP_TOTP, False),
            qr_login_force_totp=_env_bool(ENV_QR_FORCE_TOTP, False),
            qr_redirect_allowlist=allowlist,
            db_pool_size=_env_int_strict(ENV_DB_POOL_SIZE, environ),
            db_max_overflow=_env_int_strict(ENV_DB_MAX_OVERFLOW, environ),
            db_pool_timeout_seconds=_env_int_strict(
                ENV_DB_POOL_TIMEOUT_SECONDS, environ
            ),
            db_pool_recycle_seconds=_env_int_strict(
                ENV_DB_POOL_RECYCLE_SECONDS, environ
            ),
            db_pool_pre_ping=bool(
                _env_bool_strict(ENV_DB_POOL_PRE_PING, environ, False)
            ),
        )

    def with_overrides(self, **kwargs) -> "Settings":
        return replace(self, **kwargs)
