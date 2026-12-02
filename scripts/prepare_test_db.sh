#!/usr/bin/env bash
# 准备**测试库**：建库 + 用**迁移链**建表（订单 #2982）
#
# ⚠️ **为什么要有这个脚本**：客户统一技术约定要求「表由 Alembic 迁移建出」
#    ⇒ ⇒ 评审在自己机器上复核时，**先跑迁移、再跑测试** ⇒
#    ⇒ 测试夹具连的是**真 PostgreSQL 16**（不是任何退化后端）。
#
# 用法（PostgreSQL 16 实例上）：
#   export PGHOST=127.0.0.1 PGPORT=55432 PGUSER=postgres
#   export PGDATABASE=member_space_test
#   export PYTHON=.venv/bin/python        # 或 python3
#   scripts/prepare_test_db.sh
#
# 之后跑测试（**连接串只从环境变量读**；没配就 skip，不退化成别的数据库）：
#   export TEST_DATABASE_URL="postgresql+psycopg://${PGUSER}@${PGHOST}:${PGPORT}/${PGDATABASE}"
#   $PYTHON -m pytest -q
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"

: "${PGHOST:=127.0.0.1}"
: "${PGPORT:=5432}"
: "${PGUSER:=postgres}"
: "${PGDATABASE:=member_space_test}"
export PGHOST PGPORT PGUSER PGDATABASE

if [ -z "${APP_DATABASE_URL:-}" ]; then
  APP_DATABASE_URL="postgresql+psycopg://${PGUSER}@${PGHOST}:${PGPORT}/${PGDATABASE}"
fi
export APP_DATABASE_URL

echo "### 1/2 建库（已存在就跳过）"
if psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d postgres -Atc \
   "select 1 from pg_database where datname = '${PGDATABASE}'" | grep -q 1; then
  echo "database exists: ${PGDATABASE}"
else
  createdb -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" "${PGDATABASE}"
  echo "database created: ${PGDATABASE}"
fi

echo "### 2/2 迁移链建表（alembic upgrade head）"
"$PYTHON" -m alembic upgrade head

echo "### 服务端版本（证据：后端确实是 PostgreSQL 16）"
psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -c "select version()"
echo "done."
