"""集中配置入口（环境变量 + 默认值）。

所有可调参数只在本文件出现默认值；其余脚本一律通过 config.<NAME> 读取，
避免连接串/端口/进程名散落在业务代码里。对应的 AST 扫描见
scripts/config_scan.py。
"""

from __future__ import annotations

import os
from pathlib import Path

HARBOR_ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = HARBOR_ROOT / "db" / "migrations"

# 若显式设置 EMR_PG_DSN，则全部脚本连接该实例；否则使用
# scripts/pg_local.py 管理的本地临时 PostgreSQL 集群（无需 Docker）。
EXPLICIT_DSN = os.environ.get("EMR_PG_DSN")

PG_HOST = os.environ.get("EMR_PG_HOST", "127.0.0.1")
PG_PORT = int(os.environ.get("EMR_PG_PORT", "55432"))
PG_USER = os.environ.get("EMR_PG_USER", "emr")
PG_DB = os.environ.get("EMR_PG_DB", "emr")
PG_DATA_DIR = Path(os.environ.get("EMR_PG_DATA_DIR", str(HARBOR_ROOT / ".pglocal")))
PG_BIN_DIR = os.environ.get("EMR_PG_BIN")  # 可选：显式指定 initdb/pg_ctl 所在目录

# 故障注入里“未提交导入事务”的会话标识（pg_stat_activity.application_name）。
LOCK_APP_NAME = os.environ.get("EMR_LOCK_APP_NAME", "emr_import_worker")

# 等待陈旧事务被终止 / 等待锁持有者就绪的上限（秒）。
LOCK_WAIT_SECONDS = float(os.environ.get("EMR_LOCK_WAIT_SECONDS", "15"))

# 模型试做（可选，仅 scripts/run_ai_trial.py 使用）。
TRIAL_PROTOCOL = os.environ.get("EMR_TRIAL_PROTOCOL", "anthropic")
TRIAL_API_BASE = os.environ.get("EMR_TRIAL_API_BASE")
TRIAL_API_KEY = os.environ.get("EMR_TRIAL_API_KEY")
TRIAL_MODEL = os.environ.get("EMR_TRIAL_MODEL", "deepseek-v4-flash")
TRIAL_TIMEOUT_SECONDS = float(os.environ.get("EMR_TRIAL_TIMEOUT_SECONDS", "120"))
