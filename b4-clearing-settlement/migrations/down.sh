#!/bin/sh
# 一键复位：删除全部表，回到空库状态（之后可再次执行 up.sh 验证迁移链）。
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
DATABASE_URL="${DATABASE_URL:-postgresql://clearing:clearing@127.0.0.1:55433/clearing}"

if command -v psql >/dev/null 2>&1; then
    psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -c \
        "DROP TABLE IF EXISTS reconciliation_alerts, settlement_records, clearing_records, orders, accounts, schema_migrations CASCADE;" >/dev/null
else
    docker compose -f "$DIR/../docker-compose.yml" exec -T db \
        psql -U clearing -d clearing -v ON_ERROR_STOP=1 -c \
        "DROP TABLE IF EXISTS reconciliation_alerts, settlement_records, clearing_records, orders, accounts, schema_migrations CASCADE;" >/dev/null
fi
echo "dropped all tables (empty database)"
