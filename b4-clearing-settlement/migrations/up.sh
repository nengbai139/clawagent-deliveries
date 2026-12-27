#!/bin/sh
# 应用迁移链 V1 -> V2 到空库（可重复执行；已应用版本不会重复写入）。
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
DATABASE_URL="${DATABASE_URL:-postgresql://clearing:clearing@127.0.0.1:55433/clearing}"

# 宿主机有 psql 时直连映射端口；没有 psql 时退回 docker compose 的 db 容器。
# 两种方式连接的是同一个数据库、同一个端口（55433 -> 容器内 5432）。
run_sql() {
    if command -v psql >/dev/null 2>&1; then
        psql "$DATABASE_URL" -v ON_ERROR_STOP=1 "$@"
    else
        docker compose -f "$DIR/../docker-compose.yml" exec -T db \
            psql -U clearing -d clearing -v ON_ERROR_STOP=1 "$@"
    fi
}

run_sql -f "$DIR/V1__init_tables.sql" >/dev/null
run_sql -f "$DIR/V2__seed_data.sql" >/dev/null
echo "applied migrations:"
run_sql -Atc "SELECT version FROM schema_migrations ORDER BY version;"
