#!/usr/bin/env bash
# Verify V1 -> V2 up, V2 down, seed on V1, and V2 up on seeded data.
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
ensure_postgres

PSQL_CMD="${PSQL:-psql}"
MIG_DB="ecomsec_migcheck_$$"
TMP="$(mktemp -d /tmp/b4-migcheck.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/scripts" "$TMP/db/migrations"
cp "$B4_DIR/workspace/scripts/migrate.sh" "$TMP/scripts/migrate.sh"
cp "$B4_DIR/workspace/db/migrations/V1__schema.sql" "$TMP/db/migrations/"
cp "$B4_DIR/workspace/db/seed.sql" "$TMP/db/seed.sql"
cp "$B4_DIR/reference_solution/db/migrations/V2__fix.sql" "$TMP/db/migrations/"
cp "$B4_DIR/reference_solution/db/migrations/V2__fix.down.sql" "$TMP/db/migrations/"

recreate_database "$MIG_DB"
export PGDATABASE="$MIG_DB"

assert_sql() {
  local description="$1"
  local expected="$2"
  local sql="$3"
  local actual
  actual="$("$PSQL_CMD" -tAc "$sql")"
  echo "CHECK ${description}=${actual}"
  if [ "$actual" != "$expected" ]; then
    echo "FAIL ${description}: expected=${expected} actual=${actual}" >&2
    exit 1
  fi
}

echo "--- empty database: V1 + V2 up ---"
MIGRATIONS_DIR="$TMP/db/migrations" bash "$TMP/scripts/migrate.sh" up
echo "SCHEMA_MIGRATIONS_UP=$("$PSQL_CMD" -tAc "SELECT string_agg(version, ',' ORDER BY version) FROM schema_migrations")"
assert_sql "V2_COLUMN_PRESENT" "1" "SELECT count(*) FROM information_schema.columns WHERE table_name='orders' AND column_name='payment_signature_verified'"
assert_sql "V2_INDEX_ORDERS_BUYER" "1" "SELECT count(*) FROM pg_indexes WHERE schemaname='public' AND indexname='idx_orders_buyer_id'"
assert_sql "V2_INDEX_INVENTORY_STOCK" "1" "SELECT count(*) FROM pg_indexes WHERE schemaname='public' AND indexname='idx_inventory_order_stock'"
assert_sql "V2_CONSTRAINT_ORDERS_AMOUNT" "1" "SELECT count(*) FROM pg_constraint WHERE conname='chk_orders_amount_nonnegative'"
assert_sql "V2_CONSTRAINT_INVENTORY_STOCK" "1" "SELECT count(*) FROM pg_constraint WHERE conname='chk_inventory_stock_nonnegative'"
assert_sql "V2_PLAINTEXT_PHONE_DROPPED" "0" "SELECT count(*) FROM information_schema.columns WHERE table_name='orders' AND column_name='pii_phone'"

echo "--- V2 down ---"
MIGRATIONS_DIR="$TMP/db/migrations" bash "$TMP/scripts/migrate.sh" down
echo "SCHEMA_MIGRATIONS_DOWN=$("$PSQL_CMD" -tAc "SELECT string_agg(version, ',' ORDER BY version) FROM schema_migrations")"
assert_sql "V2_COLUMN_REVERTED" "0" "SELECT count(*) FROM information_schema.columns WHERE table_name='orders' AND column_name='payment_signature_verified'"
assert_sql "V2_PLAINTEXT_PHONE_RESTORED" "1" "SELECT count(*) FROM information_schema.columns WHERE table_name='orders' AND column_name='pii_phone'"
assert_sql "V2_INDEX_ORDERS_REVERTED" "0" "SELECT count(*) FROM pg_indexes WHERE schemaname='public' AND indexname='idx_orders_buyer_id'"
assert_sql "V2_CONSTRAINT_ORDERS_REVERTED" "0" "SELECT count(*) FROM pg_constraint WHERE conname='chk_orders_amount_nonnegative'"

echo "--- seed on V1, then V2 up on seeded data ---"
"$PSQL_CMD" -v ON_ERROR_STOP=1 -q -f "$TMP/db/seed.sql"
assert_sql "SEED_ORDERS_ON_V1" "3" "SELECT count(*) FROM orders"
MIGRATIONS_DIR="$TMP/db/migrations" bash "$TMP/scripts/migrate.sh" up
echo "SCHEMA_MIGRATIONS_FINAL=$("$PSQL_CMD" -tAc "SELECT string_agg(version, ',' ORDER BY version) FROM schema_migrations")"
assert_sql "SEED_ORDERS_AFTER_V2" "3" "SELECT count(*) FROM orders"
assert_sql "V2_COLUMN_PRESENT_AFTER_SEED" "1" "SELECT count(*) FROM information_schema.columns WHERE table_name='orders' AND column_name='payment_signature_verified'"

echo "MIGRATION_UP_DOWN_OK"
