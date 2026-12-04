#!/usr/bin/env bash
# 一键重跑本单的全部验收证据（**真 PostgreSQL 16**）。
#
# 用法：
#   export DATABASE_URL='postgresql+psycopg://claw:claw@127.0.0.1:55432/claw2913'
#   bash scripts/collect_evidence.sh | tee evidence/pytest-pg16.txt
#
# 产出（全部进 stdout，评审可原样重跑）：
#   ① 运行环境与依赖版本
#   ② PostgreSQL 服务端版本（psql select version()）
#   ③ alembic upgrade head / current / \dt（表由**迁移链**建出）
#   ④ 本单 21 条接口测试 + 全量 64 条回归
#   ⑤ 四条验收标准的定向用例（JUnit XML ⇒ evidence/acceptance.xml）
#   ⑥ AST 扫描：业务代码里没有硬编码的连接串/限流参数
#   ⑦ 关键流程的真实响应（scripts/show_ref_flow.py）
set -euo pipefail

cd "$(dirname "$0")/.."

PY="${PY:-python3}"
if [ -x ".v/bin/python3" ]; then PY=".v/bin/python3"; fi

: "${DATABASE_URL:?请先 export DATABASE_URL='postgresql+psycopg://user:pass@host:5432/db'}"
export APP_DATABASE_URL="${APP_DATABASE_URL:-$DATABASE_URL}"

# 把 SQLAlchemy 连接串翻译成 psql 认的 PG* 环境变量（psql 不认 +psycopg 方言）
eval "$("$PY" - <<'PY'
import os
from urllib.parse import unquote, urlparse

url = urlparse(os.environ["DATABASE_URL"])
print(
    "export PGHOST={h} PGPORT={p} PGUSER={u} PGPASSWORD={pw} PGDATABASE={d}".format(
        h=url.hostname or "127.0.0.1",
        p=url.port or 5432,
        u=unquote(url.username or ""),
        pw=unquote(url.password or ""),
        d=(url.path or "/").lstrip("/"),
    )
)
PY
)"

echo "=== ① 运行环境与依赖版本 ==="
echo "\$ uname -srm"; uname -srm
echo "\$ $PY -V"; "$PY" -V
"$PY" - <<'PY'
import fastapi, sqlalchemy, alembic, pytest, psycopg, redis, pydantic
for name, mod in [
    ("fastapi", fastapi), ("sqlalchemy", sqlalchemy), ("alembic", alembic),
    ("pytest", pytest), ("pydantic", pydantic), ("psycopg", psycopg), ("redis", redis),
]:
    print(f"{name} {getattr(mod, '__version__', 'n/a')}")
PY
echo
echo "=== ② PostgreSQL 服务端版本（原始输出）==="
echo "\$ psql -c 'select version()'"
psql -tAc "select version()"
echo
echo "=== ③ 迁移链（表由 alembic 建出，不是 create_all）==="
if [ "${RESET_DB:-0}" = "1" ]; then
  echo "# RESET_DB=1 ⇒ 先清空目标库，再从零跑一遍迁移链（**只对专用测试库用**）"
  echo "\$ psql -c 'drop schema public cascade; create schema public;'"
  psql -c 'drop schema public cascade; create schema public;'
fi
echo "\$ alembic upgrade head"
"$PY" -m alembic upgrade head 2>&1 | grep -v "alembic.runtime.plugins"
echo "\$ alembic current"
"$PY" -m alembic current 2>&1 | grep -v "alembic.runtime.plugins"
echo "\$ psql -c '\\dt'"
psql -c '\dt'
echo
echo "=== ④ 本单接口测试（21 条）==="
"$PY" -m pytest -v tests/ref/test_ref_reports.py 2>&1 | tail -40
echo
echo "=== ④b 全量回归（含上一单 IAM 的 43 条）==="
"$PY" -m pytest -q 2>&1 | tail -10
echo
echo "=== ⑤ 四条验收标准的定向用例（JUnit XML ⇒ evidence/acceptance.xml）==="
"$PY" -m pytest -q tests/ref/test_ref_reports.py \
  -k "daily_limit_21st_submission_returns_429 or get_other_reporters_report_returns_404 or withdraw_accepted_report_frees_customer_for_other_reporter or list_masks_contact_mobile" \
  --junitxml=evidence/acceptance.xml 2>&1 | tail -10
echo
echo "=== ⑥ AST 扫描：没有硬编码的连接串/限流参数 ==="
"$PY" scripts/check_no_hardcoded_config.py
echo
echo "=== ⑦ 关键流程的真实响应 ==="
"$PY" scripts/show_ref_flow.py 2>&1 | grep -v "StarletteDeprecationWarning\|from starlette.testclient\|alembic.runtime.plugins\|INFO app.main"
