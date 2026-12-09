"""数据安全与合规模块的运行期配置。

约定（与全仓库一致）：配置与密钥只从环境变量读取，不写死在业务代码里。
保留期 / TTL 都是配置项 ⇒ 改环境变量即可生效（无需改代码），回滚 = 改回原值。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# ── 保险箱 KMS ────────────────────────────────────────────────
ENV_KMS_BACKEND = "VAULT_KMS_BACKEND"  # file | vault-mock
ENV_KMS_FILE = "VAULT_KMS_FILE"        # LocalFileKms 的密钥 JSON 文件路径
ENV_KMS_KEYS = "VAULT_KMS_KEYS"        # vault-mock 的初始密钥（JSON：{"1": "<b64>"}）

# ── 保留期（任务 5/5 的默认值，均可被环境变量覆盖）─────────────
ENV_RETENTION_NOT_HIRED_DAYS = "RETENTION_NOT_HIRED_DAYS"      # 未录用默认 90 天
ENV_RETENTION_CONVERSATION_DAYS = "RETENTION_CONVERSATION_DAYS"  # 对话原文 30 天
ENV_RETENTION_MINOR_HOURS = "RETENTION_MINOR_HOURS"            # 未成年人 24 小时

# ── 异常告警阈值 ──────────────────────────────────────────────
ENV_ALERT_VIEW_WINDOW_SECONDS = "ALERT_VIEW_WINDOW_SECONDS"    # 窗口（秒）
ENV_ALERT_VIEW_THRESHOLD = "ALERT_VIEW_THRESHOLD"              # 窗口内查看次数上限
ENV_ALERT_EXPORT_THRESHOLD = "ALERT_EXPORT_THRESHOLD"          # 窗口内导出次数上限


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


@dataclass(frozen=True)
class RetentionConfig:
    """按字段配置的保留期（天数 / 小时）。"""

    not_hired_days: int = 90
    conversation_days: int = 30
    minor_hours: int = 24

    @classmethod
    def from_env(cls) -> "RetentionConfig":
        return cls(
            not_hired_days=_env_int(ENV_RETENTION_NOT_HIRED_DAYS, 90),
            conversation_days=_env_int(ENV_RETENTION_CONVERSATION_DAYS, 30),
            minor_hours=_env_int(ENV_RETENTION_MINOR_HOURS, 24),
        )


@dataclass(frozen=True)
class AlertConfig:
    """异常告警阈值。"""

    view_window_seconds: int = 60
    view_threshold: int = 20
    export_threshold: int = 5

    @classmethod
    def from_env(cls) -> "AlertConfig":
        return cls(
            view_window_seconds=_env_int(ENV_ALERT_VIEW_WINDOW_SECONDS, 60),
            view_threshold=_env_int(ENV_ALERT_VIEW_THRESHOLD, 20),
            export_threshold=_env_int(ENV_ALERT_EXPORT_THRESHOLD, 5),
        )
