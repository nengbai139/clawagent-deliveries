"""集中读取环境变量配置。

约定（与投标方案一致）：配置与密钥只从环境变量读取，不落库、不写死在业务代码里。
测试通过构造 Settings 实例覆盖，不需要改环境变量。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace

# 扫码登录相关环境变量名（README 对接说明里用同一套名字）
ENV_APP_ENV = "APP_ENV"
ENV_DATABASE_URL = "APP_DATABASE_URL"
ENV_REDIS_URL = "REDIS_URL"
ENV_TOKEN_SECRET = "APP_TOKEN_SECRET"
ENV_TOKEN_TTL = "APP_TOKEN_TTL_SECONDS"
ENV_QR_STATE_TTL = "APP_QR_STATE_TTL_SECONDS"
ENV_QR_BIND_TTL = "APP_QR_BIND_TICKET_TTL_SECONDS"
ENV_QR_TOTP_TTL = "APP_QR_TOTP_CHALLENGE_TTL_SECONDS"
ENV_QR_SKIP_TOTP = "APP_QR_LOGIN_SKIP_TOTP"
ENV_QR_FORCE_TOTP = "APP_QR_LOGIN_FORCE_TOTP"
ENV_QR_ALLOWLIST = "APP_QR_REDIRECT_ALLOWLIST"

# ── CRM 企业 360 概览（订单 2935）──────────────────────────────────────
# ⚠️ **口径参数一律从环境变量读**（客户统一技术约定：配置与密钥只从环境变量读取）
#    ⇒ ⇒ 代码里不写死 5 / 90 / 10 这样的阈值（可用 tests/crm/test_crm_overview.py
#    里的 AST 扫描用例证明）⇒ ⇒ 回滚 = **不设该环境变量**（回到下面的默认值）。
ENV_CRM_QUERY_BUDGET = "APP_CRM_OVERVIEW_QUERY_BUDGET"
ENV_CRM_RECENT_INTERACTIONS = "APP_CRM_OVERVIEW_RECENT_INTERACTIONS"
ENV_CRM_INTERACTION_WINDOW_DAYS = "APP_CRM_OVERVIEW_INTERACTION_WINDOW_DAYS"
ENV_CRM_SUMMARY_PREVIEW_LEN = "APP_CRM_OVERVIEW_SUMMARY_PREVIEW_LEN"
ENV_CRM_MOBILE_MASK_PREFIX = "APP_CRM_OVERVIEW_MOBILE_MASK_PREFIX_LEN"
ENV_CRM_MOBILE_MASK_SUFFIX = "APP_CRM_OVERVIEW_MOBILE_MASK_SUFFIX_LEN"
ENV_CRM_BUSINESS_TZ = "APP_CRM_OVERVIEW_BUSINESS_TZ"
ENV_CRM_LEAD_OPEN_STATUSES = "APP_CRM_OVERVIEW_LEAD_OPEN_STATUSES"
ENV_CRM_OPPORTUNITY_OPEN_STAGES = "APP_CRM_OVERVIEW_OPPORTUNITY_OPEN_STAGES"
ENV_CRM_OPPORTUNITY_WON_STAGE = "APP_CRM_OVERVIEW_OPPORTUNITY_WON_STAGE"
ENV_CRM_CONTRACT_ACTIVE_STATUSES = "APP_CRM_OVERVIEW_CONTRACT_ACTIVE_STATUSES"
ENV_CRM_MEMBERSHIP_ACTIVE_STATUS = "APP_CRM_OVERVIEW_MEMBERSHIP_ACTIVE_STATUS"
ENV_CRM_PAYMENT_UNPAID_STATUSES = "APP_CRM_OVERVIEW_PAYMENT_UNPAID_STATUSES"
# 是否并发跑 8 个块（并发时每块用**独立会话**；默认顺序执行）
ENV_CRM_PARALLEL = "APP_CRM_OVERVIEW_PARALLEL"
# IAM 权限替身的选择器：stub=本地替身；S2-IAM 合入后换成真实实现的模块名
ENV_IAM_SCOPE_PROVIDER = "APP_IAM_SCOPE_PROVIDER"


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


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """逗号分隔的字符串列表（状态集合这类口径参数）。"""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    items = tuple(item.strip() for item in raw.split(",") if item.strip())
    return items or default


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
    database_url: str = "sqlite+pysqlite:///:memory:"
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

    # ── CRM 企业 360 概览（订单 2935）──────────────────────────────────
    # 单次请求允许的数据库查询条数上限（口径：身份 + 企业 + 8 个块 ≤ 10）
    crm_overview_query_budget: int = 10
    # 「最近 N 条互动」的 N
    crm_overview_recent_interactions: int = 5
    # 「最近 N 天互动」的窗口天数（窗口 = [D-(N-1), D]）
    crm_overview_interaction_window_days: int = 90
    # summary_preview 截断长度
    crm_overview_summary_preview_len: int = 50
    # 手机号脱敏：保留前 N 位与后 M 位
    crm_overview_mobile_mask_prefix_len: int = 3
    crm_overview_mobile_mask_suffix_len: int = 4
    # 平台业务时区（口径里的「今天 D」按这个时区算）
    crm_overview_business_tz: str = "Asia/Shanghai"
    # 口径：状态集合（真实 CRM 状态枚举确认后可覆盖）
    crm_overview_lead_open_statuses: tuple[str, ...] = ("open",)
    crm_overview_opportunity_open_stages: tuple[str, ...] = ("open", "negotiating")
    crm_overview_opportunity_won_stage: str = "won"
    crm_overview_contract_active_statuses: tuple[str, ...] = ("active",)
    crm_overview_membership_active_status: str = "active"
    crm_overview_payment_unpaid_statuses: tuple[str, ...] = ("unpaid",)
    # IAM 权限替身：stub=本地替身（S2-IAM 合入后换成真实实现）
    iam_scope_provider: str = "stub"
    # 是否并发跑 8 个块（并发 ⇒ 每块独立会话；默认 false = 顺序执行）
    crm_overview_parallel: bool = False

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"prod", "production"}

    @classmethod
    def from_env(cls) -> "Settings":
        allowlist = tuple(
            item.strip()
            for item in os.getenv(ENV_QR_ALLOWLIST, "").split(",")
            if item.strip()
        )
        return cls(
            app_env=os.getenv(ENV_APP_ENV, "local"),
            database_url=os.getenv(
                ENV_DATABASE_URL, "sqlite+pysqlite:///:memory:"
            ),
            redis_url=os.getenv(ENV_REDIS_URL, "redis://localhost:6379/0"),
            token_secret=os.getenv(ENV_TOKEN_SECRET, DEFAULT_TOKEN_SECRET),
            token_ttl_seconds=_env_int(ENV_TOKEN_TTL, 3600),
            qr_state_ttl_seconds=_env_int(ENV_QR_STATE_TTL, 300),
            qr_bind_ticket_ttl_seconds=_env_int(ENV_QR_BIND_TTL, 300),
            qr_totp_challenge_ttl_seconds=_env_int(ENV_QR_TOTP_TTL, 300),
            qr_login_skip_totp=_env_bool(ENV_QR_SKIP_TOTP, False),
            qr_login_force_totp=_env_bool(ENV_QR_FORCE_TOTP, False),
            qr_redirect_allowlist=allowlist,
            crm_overview_query_budget=_env_int(ENV_CRM_QUERY_BUDGET, 10),
            crm_overview_recent_interactions=_env_int(ENV_CRM_RECENT_INTERACTIONS, 5),
            crm_overview_interaction_window_days=_env_int(
                ENV_CRM_INTERACTION_WINDOW_DAYS, 90
            ),
            crm_overview_summary_preview_len=_env_int(ENV_CRM_SUMMARY_PREVIEW_LEN, 50),
            crm_overview_mobile_mask_prefix_len=_env_int(ENV_CRM_MOBILE_MASK_PREFIX, 3),
            crm_overview_mobile_mask_suffix_len=_env_int(ENV_CRM_MOBILE_MASK_SUFFIX, 4),
            crm_overview_business_tz=os.getenv(
                ENV_CRM_BUSINESS_TZ, "Asia/Shanghai"
            ).strip() or "Asia/Shanghai",
            crm_overview_lead_open_statuses=_env_list(
                ENV_CRM_LEAD_OPEN_STATUSES, ("open",)
            ),
            crm_overview_opportunity_open_stages=_env_list(
                ENV_CRM_OPPORTUNITY_OPEN_STAGES, ("open", "negotiating")
            ),
            crm_overview_opportunity_won_stage=os.getenv(
                ENV_CRM_OPPORTUNITY_WON_STAGE, "won"
            ).strip() or "won",
            crm_overview_contract_active_statuses=_env_list(
                ENV_CRM_CONTRACT_ACTIVE_STATUSES, ("active",)
            ),
            crm_overview_membership_active_status=os.getenv(
                ENV_CRM_MEMBERSHIP_ACTIVE_STATUS, "active"
            ).strip() or "active",
            crm_overview_payment_unpaid_statuses=_env_list(
                ENV_CRM_PAYMENT_UNPAID_STATUSES, ("unpaid",)
            ),
            iam_scope_provider=os.getenv(ENV_IAM_SCOPE_PROVIDER, "stub").strip() or "stub",
            crm_overview_parallel=_env_bool(ENV_CRM_PARALLEL, False),
        )

    def with_overrides(self, **kwargs) -> "Settings":
        return replace(self, **kwargs)
