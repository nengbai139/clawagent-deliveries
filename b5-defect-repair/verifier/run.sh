#!/usr/bin/env bash
# B5 订单中心 · verifier 启动与执行脚本
#
# 用法：
#   bash run.sh --verify       优先 docker compose 起整套环境；Docker 不可用时自动降级到 --local-db
#   bash run.sh --local-db     本机启动：H2 内存库后端（8080）+ Vite 前端（5173），再跑 verify.py
#   bash run.sh --postgres     本机启动：连接 B5_DB_URL 指定的【全新】PostgreSQL 库 + Vite 前端，再跑 verify.py
#   bash run.sh --verify-only  不启动服务，对 B5_API_URL / B5_FRONTEND_URL 已有实例跑 verify.py
#   bash run.sh --verify --keep  跑完保留服务与日志（默认跑完停掉本地进程 / docker compose down -v）
#
# 常用环境变量：
#   B5_SERVER_PORT(8080) B5_FRONTEND_PORT(5173) B5_PYTHON(python3) B5_MVN(mvn) B5_MVN_ARGS("")
#   B5_WORKSPACE(../workspace) B5_LOG_DIR(./.run) B5_SKIP_BUILD(0) B5_P95_THRESHOLD_MS(800)
#   --postgres 模式：B5_DB_URL / B5_DB_USER / B5_DB_PASSWORD

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
WORKSPACE="${B5_WORKSPACE:-$ROOT_DIR/workspace}"
PYTHON="${B5_PYTHON:-python3}"
LOG_DIR="${B5_LOG_DIR:-$SCRIPT_DIR/.run}"
API_PORT="${B5_SERVER_PORT:-8080}"
FRONTEND_PORT="${B5_FRONTEND_PORT:-5173}"
KEEP=0
NO_UI=0
MODE="verify"
STARTED_PIDS=()

while [ $# -gt 0 ]; do
  case "$1" in
    --verify) MODE="verify" ;;
    --local-db) MODE="local-db" ;;
    --postgres) MODE="postgres" ;;
    --verify-only) MODE="verify-only" ;;
    --keep) KEEP=1 ;;
    --no-ui) NO_UI=1 ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
  shift
done

mkdir -p "$LOG_DIR"

cleanup() {
  local rc=$?
  if [ "$KEEP" -eq 0 ]; then
    if [ "$MODE" = "docker" ]; then
      ( cd "$WORKSPACE" && docker compose down -v --remove-orphans >/dev/null 2>&1 ) || true
    fi
    local pid
    for pid in "${STARTED_PIDS[@]:-}"; do
      [ -n "$pid" ] || continue
      kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
    done
    sleep 0.5
    for pid in "${STARTED_PIDS[@]:-}"; do
      [ -n "$pid" ] || continue
      kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true
    done
  fi
  exit "$rc"
}
trap cleanup EXIT

log() { echo "[run.sh] $*"; }

is_port_busy() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null && { exec 3>&-; return 0; } || return 1
}

wait_http() {
  local url="$1" name="$2" tries="${3:-120}"
  local i
  for i in $(seq 1 "$tries"); do
    if curl -sf --max-time 2 "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.5
  done
  log "timeout waiting for $name at $url"
  return 1
}

docker_usable() {
  command -v docker >/dev/null 2>&1 || return 1
  docker info >/dev/null 2>&1 || return 1
  docker compose version >/dev/null 2>&1 || return 1
  return 0
}

has_playwright() {
  "$PYTHON" -c "import playwright" >/dev/null 2>&1
}

run_verify() {
  local api_url="$1" frontend_url="$2"
  local args=("$SCRIPT_DIR/verify.py" --api-url "$api_url" --frontend-url "$frontend_url")
  if [ "$NO_UI" -eq 1 ]; then
    args+=(--no-ui)
  fi
  "$PYTHON" "${args[@]}"
}

resolve_mvn() {
  if [ -n "${B5_MVN:-}" ]; then
    echo "$B5_MVN"
  elif command -v mvn >/dev/null 2>&1; then
    echo "mvn"
  elif [ -x "$WORKSPACE/backend/mvnw" ]; then
    echo "$WORKSPACE/backend/mvnw"
  else
    echo ""
  fi
}

start_local() {
  local db_kind="$1"   # h2 | postgres
  local api_url="http://127.0.0.1:$API_PORT"
  local frontend_url="http://127.0.0.1:$FRONTEND_PORT"

  if is_port_busy "$API_PORT"; then
    log "port $API_PORT is already in use; set B5_SERVER_PORT to a free port"
    return 2
  fi
  if is_port_busy "$FRONTEND_PORT"; then
    log "port $FRONTEND_PORT is already in use; set B5_FRONTEND_PORT to a free port"
    return 2
  fi

  local jar=""
  if [ -n "${B5_JAR:-}" ] && [ -f "${B5_JAR}" ]; then
    jar="$B5_JAR"
    log "using prebuilt jar $jar"
  elif [ "${B5_SKIP_BUILD:-0}" != "1" ] || ! ls "$WORKSPACE/backend/target/"*.jar >/dev/null 2>&1; then
    local mvn_bin
    mvn_bin="$(resolve_mvn)"
    if [ -z "$mvn_bin" ]; then
      log "maven not found: install mvn (3.9+) or set B5_MVN"
      return 2
    fi
    log "building backend with $mvn_bin ..."
    local extra=()
    if [ -n "${B5_MVN_ARGS:-}" ]; then
      read -r -a extra <<< "$B5_MVN_ARGS"
    fi
    if ! ( cd "$WORKSPACE/backend" && "$mvn_bin" "${extra[@]}" -B -q -DskipTests package ) >"$LOG_DIR/build-backend.log" 2>&1; then
      log "backend build failed, see $LOG_DIR/build-backend.log"
      tail -n 30 "$LOG_DIR/build-backend.log" || true
      return 1
    fi
  fi
  if [ -z "$jar" ]; then
    jar="$(ls "$WORKSPACE/backend/target/"*.jar 2>/dev/null | grep -v '\.original$' | head -1)"
  fi
  if [ -z "$jar" ] || [ ! -f "$jar" ]; then
    log "backend jar not found under $WORKSPACE/backend/target"
    return 2
  fi

  if [ ! -d "$WORKSPACE/frontend/node_modules" ]; then
    log "installing frontend dependencies (npm ci) ..."
    if ! ( cd "$WORKSPACE/frontend" && npm ci --no-audit --no-fund ) >"$LOG_DIR/npm-install.log" 2>&1; then
      log "npm ci failed, see $LOG_DIR/npm-install.log"
      tail -n 30 "$LOG_DIR/npm-install.log" || true
      return 1
    fi
  fi

  local backend_log="$LOG_DIR/backend.log"
  local frontend_log="$LOG_DIR/frontend.log"
  : >"$backend_log"
  : >"$frontend_log"

  log "starting backend ($db_kind) on port $API_PORT ..."
  if [ "$db_kind" = "h2" ]; then
    ( cd "$WORKSPACE/backend" && exec setsid java -jar "$jar" --spring.profiles.active=h2 --server.port="$API_PORT" ) >>"$backend_log" 2>&1 &
  else
    if [ -z "${B5_DB_URL:-}" ]; then
      log "--postgres requires B5_DB_URL (e.g. jdbc:postgresql://127.0.0.1:5432/b5_order)"
      return 2
    fi
    ( cd "$WORKSPACE/backend" && exec setsid java -jar "$jar" --server.port="$API_PORT" ) >>"$backend_log" 2>&1 &
  fi
  STARTED_PIDS+=("$!")
  sleep 0.3
  # setsid 可能再 fork 一层，记录 java 进程组 leader
  if ! wait_http "$api_url/api/health" "backend" 120; then
    tail -n 40 "$backend_log" || true
    return 1
  fi

  log "starting frontend (vite dev) on port $FRONTEND_PORT ..."
  ( cd "$WORKSPACE/frontend" && exec setsid env VITE_API_TARGET="$api_url" npm run dev -- --port "$FRONTEND_PORT" --strictPort ) >>"$frontend_log" 2>&1 &
  STARTED_PIDS+=("$!")
  if ! wait_http "$frontend_url/api/health" "frontend proxy" 120; then
    tail -n 40 "$frontend_log" || true
    return 1
  fi
  log "services ready: api=$api_url frontend=$frontend_url"

  local rc=0
  run_verify "$api_url" "$frontend_url" || rc=$?
  if [ "$rc" -ne 0 ]; then
    log "verify failed (exit $rc); logs: backend=$backend_log frontend=$frontend_log"
  else
    log "verify passed; logs: backend=$backend_log frontend=$frontend_log"
  fi
  return "$rc"
}

run_docker() {
  local api_port="${B5_SERVER_PORT:-8080}"
  local frontend_port="${B5_FRONTEND_PORT:-5173}"
  local api_url="http://127.0.0.1:$api_port"
  local frontend_url="http://127.0.0.1:$frontend_port"
  MODE="docker"
  log "starting docker compose stack (postgres:15 + backend + frontend) ..."
  ( cd "$WORKSPACE" && docker compose down -v --remove-orphans >/dev/null 2>&1 ) || true
  if ! ( cd "$WORKSPACE" && docker compose up -d --build ) >"$LOG_DIR/compose-up.log" 2>&1; then
    log "docker compose up failed, see $LOG_DIR/compose-up.log"
    tail -n 40 "$LOG_DIR/compose-up.log" || true
    return 1
  fi
  if ! wait_http "$api_url/api/health" "backend container" 240; then
    return 1
  fi
  if ! wait_http "$frontend_url/api/health" "frontend container" 120; then
    return 1
  fi
  log "services ready: api=$api_url frontend=$frontend_url"

  local rc=0
  if has_playwright || [ "$NO_UI" -eq 1 ]; then
    run_verify "$api_url" "$frontend_url" || rc=$?
  else
    log "host python has no playwright; running verifier inside the compose 'verifier' service ..."
    ( cd "$WORKSPACE" && docker compose --profile verify run --rm \
        -e B5_API_URL=http://backend:8080 -e B5_FRONTEND_URL=http://frontend:5173 verifier ) || rc=$?
  fi
  return "$rc"
}

case "$MODE" in
  verify-only)
    api_url="${B5_API_URL:-http://127.0.0.1:$API_PORT}"
    frontend_url="${B5_FRONTEND_URL:-http://127.0.0.1:$FRONTEND_PORT}"
    rc=0
    run_verify "$api_url" "$frontend_url" || rc=$?
    exit "$rc"
    ;;
  verify)
    if docker_usable; then
      rc=0
      run_docker || rc=$?
      exit "$rc"
    else
      log "docker daemon unavailable -> falling back to --local-db (H2 in-memory + Vite)"
      if ! has_playwright; then
        log "warning: host python lacks playwright; UI checks will fail. Install with:"
        log "  $PYTHON -m pip install -r $SCRIPT_DIR/requirements.txt && $PYTHON -m playwright install --with-deps chromium"
      fi
      rc=0
      start_local h2 || rc=$?
      exit "$rc"
    fi
    ;;
  local-db)
    if ! has_playwright; then
      log "warning: host python lacks playwright; UI checks will fail. Install with:"
      log "  $PYTHON -m pip install -r $SCRIPT_DIR/requirements.txt && $PYTHON -m playwright install --with-deps chromium"
    fi
    rc=0
    start_local h2 || rc=$?
    exit "$rc"
    ;;
  postgres)
    if ! has_playwright; then
      log "warning: host python lacks playwright; UI checks will fail. Install with:"
      log "  $PYTHON -m pip install -r $SCRIPT_DIR/requirements.txt && $PYTHON -m playwright install --with-deps chromium"
    fi
    rc=0
    start_local postgres || rc=$?
    exit "$rc"
    ;;
esac
