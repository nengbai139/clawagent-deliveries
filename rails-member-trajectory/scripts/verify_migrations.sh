#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/workspace"

TMP_DB="storage/migration_check.sqlite3"
export APP_DATABASE_PATH="$TMP_DB"
export RAILS_ENV=development
rm -f "$TMP_DB" "$TMP_DB-wal" "$TMP_DB-shm"
trap 'rm -f "$TMP_DB" "$TMP_DB-wal" "$TMP_DB-shm"' EXIT

echo "== 空库：db:create + db:migrate =="
bin/rails db:create
bin/rails db:migrate
bin/rails runner 'c = ActiveRecord::Base.connection; puts "schema_version=#{c.select_value("SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1")} tables=#{c.tables.sort.inspect}"'

echo "== 回滚：db:rollback STEP=2（down） =="
bin/rails db:rollback STEP=2
bin/rails runner 'c = ActiveRecord::Base.connection; user_tables = c.tables - %w[schema_migrations ar_internal_metadata]; puts "user_tables_after_rollback=#{user_tables.sort.inspect}"'

echo "== 重新迁移 + seed =="
bin/rails db:migrate
bin/rails db:seed
bin/rails runner 'c = ActiveRecord::Base.connection; puts "members=#{c.select_value("SELECT COUNT(*) FROM members")} visit_logs=#{c.select_value("SELECT COUNT(*) FROM visit_logs")}"'

echo "== 复跑 seed 验证幂等 =="
bin/rails db:seed
bin/rails runner 'c = ActiveRecord::Base.connection; puts "members_after_reseed=#{c.select_value("SELECT COUNT(*) FROM members")} visit_logs_after_reseed=#{c.select_value("SELECT COUNT(*) FROM visit_logs")}"'
