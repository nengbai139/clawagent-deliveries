#!/usr/bin/env bash
# Shared helpers for verifier scripts. Source this file; do not execute it.

B4_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export B4_DIR

if [ -n "${B4_M2_REPO:-}" ]; then
  export MAVEN_OPTS="${MAVEN_OPTS:-} -Dmaven.repo.local=$B4_M2_REPO"
fi

find_mvn() {
  if [ -n "${MVN:-}" ]; then
    echo "$MVN"
    return 0
  fi
  if command -v mvn >/dev/null 2>&1; then
    echo "mvn"
    return 0
  fi
  if [ -x "$B4_DIR/workspace/mvnw" ]; then
    echo "$B4_DIR/workspace/mvnw"
    return 0
  fi
  echo "mvn not found: install Maven 3.9+ or set MVN=/path/to/mvn" >&2
  return 1
}

copy_workspace() {
  local dest="$1"
  mkdir -p "$dest"
  tar -C "$B4_DIR/workspace" --exclude=target --exclude=.git -cf - . | tar -C "$dest" -xf -
}

overlay_reference() {
  local dest="$1"
  cp -r "$B4_DIR/reference_solution/src/." "$dest/src/"
  cp -r "$B4_DIR/reference_solution/db/." "$dest/db/"
}

install_pristine_tests() {
  local dest="$1"
  rm -rf "$dest/src/test/java"
  mkdir -p "$dest/src/test/java"
  cp -r "$B4_DIR/verifier/tests/." "$dest/src/test/java/"
}

psql_bin() {
  if [ -n "${PSQL:-}" ]; then
    echo "$PSQL"
  else
    command -v psql
  fi
}

_psql_admin() {
  local psql_cmd
  psql_cmd="$(psql_bin)"
  "$psql_cmd" -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d postgres "$@"
}

ensure_database() {
  local db="$1"
  local exists
  exists="$(_psql_admin -tAc "SELECT 1 FROM pg_database WHERE datname = '$db'")"
  if [ "$exists" != "1" ]; then
    _psql_admin -q -c "CREATE DATABASE \"$db\""
  fi
}

recreate_database() {
  local db="$1"
  _psql_admin -q -c "DROP DATABASE IF EXISTS \"$db\" WITH (FORCE)"
  _psql_admin -q -c "CREATE DATABASE \"$db\""
}

find_pg_bin() {
  local d
  for d in /usr/lib/postgresql/*/bin /usr/local/pgsql/bin /opt/homebrew/bin; do
    if [ -x "$d/initdb" ] && [ -x "$d/pg_ctl" ]; then
      echo "$d"
      return 0
    fi
  done
  return 1
}

ensure_postgres() {
  if [ "${B4_PG_READY:-0}" = "1" ]; then
    return 0
  fi
  local psql_cmd
  psql_cmd="$(psql_bin)"

  # 1. Use an already reachable PostgreSQL (e.g. reviewer ran docker compose up -d db).
  if PGPASSWORD="${PGPASSWORD:-postgres}" "$psql_cmd" \
      -h "${PGHOST:-localhost}" -p "${PGPORT:-5432}" -U "${PGUSER:-postgres}" \
      -d postgres -tAc "SELECT 1" >/dev/null 2>&1; then
    export PGHOST="${PGHOST:-localhost}"
    export PGPORT="${PGPORT:-5432}"
    export PGUSER="${PGUSER:-postgres}"
    export PGPASSWORD="${PGPASSWORD:-postgres}"
    export PGDATABASE="${PGDATABASE:-postgres}"
    export DB_URL="${DB_URL:-jdbc:postgresql://$PGHOST:$PGPORT/ecomsec}"
    export DB_USER="$PGUSER"
    export DB_PASSWORD="$PGPASSWORD"
    ensure_database ecomsec
    export B4_PG_READY=1
    return 0
  fi

  # 2. If Docker daemon is usable, start the pinned postgres:15 service.
  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    docker compose -f "$B4_DIR/docker-compose.yml" up -d db
    local i
    for i in $(seq 1 40); do
      if PGPASSWORD=postgres "$psql_cmd" -h localhost -p 5432 -U postgres -d postgres \
          -tAc "SELECT 1" >/dev/null 2>&1; then
        break
      fi
      sleep 1
    done
    export PGHOST=localhost PGPORT=5432 PGUSER=postgres PGPASSWORD=postgres PGDATABASE=postgres
    export DB_URL="jdbc:postgresql://localhost:5432/ecomsec"
    export DB_USER=postgres DB_PASSWORD=postgres
    export B4_PG_READY=1
    return 0
  fi

  # 3. Fall back to a local ephemeral cluster (works without Docker daemon).
  local pgbin
  if ! pgbin="$(find_pg_bin)"; then
    echo "No PostgreSQL server available: run 'docker compose up -d db' or install PostgreSQL." >&2
    return 1
  fi
  local base="${B4_PG_DIR:-/tmp/b4_ecom_sec_pg_$(id -u)}"
  local port="${B4_PG_PORT:-55432}"
  local data="$base/data"
  local sock="$base/sock"
  mkdir -p "$base" "$sock"
  if [ ! -f "$data/PG_VERSION" ]; then
    "$pgbin/initdb" -D "$data" -U postgres --auth=trust >/dev/null
  fi
  if ! "$pgbin/pg_ctl" -D "$data" status >/dev/null 2>&1; then
    "$pgbin/pg_ctl" -D "$data" \
      -o "-p $port -k $sock -c listen_addresses=127.0.0.1" \
      -l "$base/postgres.log" start >/dev/null
  fi
  local i
  for i in $(seq 1 40); do
    if "$pgbin/pg_isready" -h 127.0.0.1 -p "$port" -U postgres >/dev/null 2>&1; then
      break
    fi
    sleep 0.5
  done
  export PGHOST=127.0.0.1 PGPORT="$port" PGUSER=postgres PGPASSWORD=postgres PGDATABASE=postgres
  export DB_URL="jdbc:postgresql://127.0.0.1:$port/ecomsec"
  export DB_USER=postgres DB_PASSWORD=postgres
  ensure_database ecomsec
  export B4_PG_READY=1
  return 0
}
