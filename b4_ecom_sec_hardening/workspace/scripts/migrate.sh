#!/usr/bin/env bash
# Apply / revert SQL migrations using psql.
#
# Connection comes from standard libpq env vars (PGHOST, PGPORT, PGUSER,
# PGPASSWORD, PGDATABASE). MIGRATIONS_DIR overrides the migration directory.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MIG_DIR="${MIGRATIONS_DIR:-$SCRIPT_DIR/../db/migrations}"
ACTION="${1:-up}"
PSQL="${PSQL:-psql}"

"$PSQL" -v ON_ERROR_STOP=1 -q -c \
  "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())" >/dev/null

list_up_files() {
  find "$MIG_DIR" -maxdepth 1 -type f -name 'V*__*.sql' ! -name '*.down.sql' | sort -V
}

if [ "$ACTION" = "up" ]; then
  found=0
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    found=1
    base="$(basename "$f")"
    ver="${base%%__*}"
    applied="$("$PSQL" -tAc "SELECT count(*) FROM schema_migrations WHERE version = '$ver'")"
    if [ "$applied" = "0" ]; then
      echo "Applying $base"
      "$PSQL" -v ON_ERROR_STOP=1 -q -f "$f"
      "$PSQL" -v ON_ERROR_STOP=1 -q -c "INSERT INTO schema_migrations(version) VALUES ('$ver')"
    else
      echo "Already applied $ver"
    fi
  done < <(list_up_files)
  if [ "$found" = "0" ]; then
    echo "No migration files found in $MIG_DIR" >&2
    exit 1
  fi
elif [ "$ACTION" = "down" ]; then
  reverted=0
  while IFS= read -r ver; do
    [ -n "$ver" ] || continue
    down="$(find "$MIG_DIR" -maxdepth 1 -type f -name "${ver}__*.down.sql" | sort | head -1 || true)"
    if [ -n "$down" ]; then
      echo "Reverting $ver ($(basename "$down"))"
      "$PSQL" -v ON_ERROR_STOP=1 -q -f "$down"
      "$PSQL" -v ON_ERROR_STOP=1 -q -c "DELETE FROM schema_migrations WHERE version = '$ver'"
      reverted=1
      break
    fi
  done < <("$PSQL" -tAc "SELECT version FROM schema_migrations ORDER BY version DESC")
  if [ "$reverted" = "0" ]; then
    echo "No reversible migration found" >&2
    exit 1
  fi
else
  echo "usage: $0 up|down" >&2
  exit 2
fi
