#!/usr/bin/env bash
# 本地一键起参考解双服务（离线、无外部依赖）：
#   1) 用 workspace/fixtures 的 schema+seed 造一个全新的旧库；
#   2) 执行 reference/migrate_up.sql；
#   3) split 成 member_svc / billing_svc 两个库；
#   4) 编译并启动 member_svc(:8081) 与 billing_svc(:8082)。
# 端口可用环境变量 MEMBER_PORT / BILLING_PORT 覆盖（默认 8081 / 8082）。
set -euo pipefail
cd "$(dirname "$0")/.."          # reference/
REF_DIR="$PWD"
ROOT_DIR="$(cd .. && pwd)"
MEMBER_PORT="${MEMBER_PORT:-8081}"
BILLING_PORT="${BILLING_PORT:-8082}"
DATA="$REF_DIR/data"
mkdir -p "$DATA" "$REF_DIR/bin"

rm -f "$DATA/dev.db" "$DATA/member.db" "$DATA/billing.db" "$DATA"/*.pid "$DATA"/*.log

go run ./cmd/migrate apply -db "$DATA/dev.db" -sql "$ROOT_DIR/workspace/fixtures/schema.sql"
go run ./cmd/migrate apply -db "$DATA/dev.db" -sql "$ROOT_DIR/workspace/fixtures/seed.sql"
go run ./cmd/migrate apply -db "$DATA/dev.db" -sql "$REF_DIR/migrate_up.sql"
go run ./cmd/migrate split -src "$DATA/dev.db" -member "$DATA/member.db" -billing "$DATA/billing.db"

(cd "$REF_DIR/member_svc" && go build -o "$REF_DIR/bin/member_svc" ./cmd/server)
(cd "$REF_DIR/billing_svc" && go build -o "$REF_DIR/bin/billing_svc" ./cmd/server)

BILLING_SVC_ADDR="127.0.0.1:${BILLING_PORT}" BILLING_DB="$DATA/billing.db" \
  "$REF_DIR/bin/billing_svc" > "$DATA/billing_svc.log" 2>&1 &
echo $! > "$DATA/billing_svc.pid"

MEMBER_SVC_ADDR="127.0.0.1:${MEMBER_PORT}" MEMBER_DB="$DATA/member.db" \
  BILLING_BASE_URL="http://127.0.0.1:${BILLING_PORT}" \
  "$REF_DIR/bin/member_svc" > "$DATA/member_svc.log" 2>&1 &
echo $! > "$DATA/member_svc.pid"

for _ in $(seq 1 100); do
  if curl -fsS "http://127.0.0.1:${MEMBER_PORT}/healthz" >/dev/null 2>&1 \
     && curl -fsS "http://127.0.0.1:${BILLING_PORT}/healthz" >/dev/null 2>&1; then
    echo "member_svc:  http://127.0.0.1:${MEMBER_PORT}"
    echo "billing_svc: http://127.0.0.1:${BILLING_PORT}"
    exit 0
  fi
  sleep 0.1
done

echo "services did not become healthy in time" >&2
cat "$DATA/billing_svc.log" "$DATA/member_svc.log" >&2 || true
exit 1
