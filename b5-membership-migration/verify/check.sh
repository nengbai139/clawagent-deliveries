#!/usr/bin/env bash
# B5 verifier：独立在空库上验证迁移、接口、并发、性能与前端构建。
# 不读取参考解源码内容做 grep 断言；只执行 SQL、HTTP 请求并检查数据结果。
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOLUTION_DIR="${SOLUTION_DIR:-$ROOT/solution}"
STARTER_DIR="${STARTER_DIR:-$ROOT/starter}"
VERIFY_PORT="${VERIFY_PORT:-3100}"
STARTER_PORT="${STARTER_PORT:-3101}"
VERIFY_DB="${VERIFY_DB:-b5_verify}"
STARTER_DB="${STARTER_DB:-b5_verify_starter}"
P95_THRESHOLD_MS="${P95_THRESHOLD_MS:-80}"

PGHOST="${PGHOST:-127.0.0.1}"
PGPORT="${PGPORT:-5433}"
PGUSER="${PGUSER:-postgres}"
PGPASSWORD="${PGPASSWORD:-postgres}"
export PGOPTIONS="-c client_min_messages=warning"

PASS=0
FAIL=0
P95_VALUE=""
CHECK_NAMES=()
CHECK_RESULTS=()

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/b5-verify.XXXXXX")"
API_PID=""
STARTER_PID=""
LOCAL_PG_DIR=""
LOCAL_PG_BIN=""
PG_MODE="existing"

cleanup() {
    if [ -n "$API_PID" ]; then
        kill "$API_PID" 2>/dev/null || true
        wait "$API_PID" 2>/dev/null || true
        API_PID=""
    fi
    if [ -n "$STARTER_PID" ]; then
        kill "$STARTER_PID" 2>/dev/null || true
        wait "$STARTER_PID" 2>/dev/null || true
        STARTER_PID=""
    fi
    if [ -n "$LOCAL_PG_DIR" ] && [ -n "$LOCAL_PG_BIN" ]; then
        "$LOCAL_PG_BIN/pg_ctl" -D "$LOCAL_PG_DIR/data" -m immediate stop >/dev/null 2>&1 || true
        rm -rf "$LOCAL_PG_DIR"
    fi
    rm -rf "$TMP_DIR"
}
trap cleanup EXIT INT TERM

record() {
    local result="$1" name="$2"
    CHECK_NAMES+=("$name")
    if [ "$result" = "pass" ]; then
        PASS=$((PASS + 1))
        echo "[PASS] $name"
    else
        FAIL=$((FAIL + 1))
        echo "[FAIL] $name"
    fi
    CHECK_RESULTS+=("$result")
}

admin_url() {
    echo "postgresql://${PGUSER}:${PGPASSWORD}@${PGHOST}:${PGPORT}/postgres"
}
target_url() {
    echo "postgresql://${PGUSER}:${PGPASSWORD}@${PGHOST}:${PGPORT}/$1"
}

pg_ready() {
    psql "$(admin_url)" -X -q -t -A -c 'SELECT 1' >/dev/null 2>&1
}

locate_pg_bin() {
    local d
    if command -v initdb >/dev/null 2>&1; then
        dirname "$(command -v initdb)"
        return 0
    fi
    for d in /usr/lib/postgresql/*/bin /usr/local/pgsql/bin; do
        if [ -x "$d/initdb" ] && [ -x "$d/pg_ctl" ]; then
            echo "$d"
            return 0
        fi
    done
    return 1
}

ensure_postgres() {
    if pg_ready; then
        return 0
    fi

    if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
        docker compose -f "$ROOT/docker-compose.yml" up -d db >/dev/null 2>&1 || true
        local i
        for i in $(seq 1 40); do
            if pg_ready; then
                PG_MODE="docker-compose"
                return 0
            fi
            sleep 0.5
        done
    fi

    local pg_bin
    if pg_bin="$(locate_pg_bin)"; then
        PG_MODE="local-initdb-fallback"
        LOCAL_PG_BIN="$pg_bin"
        LOCAL_PG_DIR="$(mktemp -d "${TMPDIR:-/tmp}/b5-pg.XXXXXX")"
        PGUSER="postgres"
        PGPASSWORD="postgres"
        PGHOST="127.0.0.1"
        PGPORT="$(node -e "const s=require('net').createServer();s.listen(0,'127.0.0.1',()=>{console.log(s.address().port);s.close();});")"
        "$pg_bin/initdb" -D "$LOCAL_PG_DIR/data" -U "$PGUSER" --auth=trust >/dev/null 2>&1 || return 1
        "$pg_bin/pg_ctl" -D "$LOCAL_PG_DIR/data" \
            -o "-p $PGPORT -k $LOCAL_PG_DIR -h 127.0.0.1" \
            -l "$LOCAL_PG_DIR/postgres.log" start >/dev/null 2>&1 || return 1
        local i
        for i in $(seq 1 30); do
            if pg_ready; then
                return 0
            fi
            sleep 0.2
        done
    fi
    return 1
}

psql_admin() {
    psql "$(admin_url)" -X -q -v ON_ERROR_STOP=1 "$@"
}

psql_db() {
    local db="$1"
    shift
    psql "$(target_url "$db")" -X -q -v ON_ERROR_STOP=1 "$@"
}

reset_db() {
    local db="$1"
    psql_admin -c "DROP DATABASE IF EXISTS ${db} WITH (FORCE)" >/dev/null
    psql_admin -c "CREATE DATABASE ${db}" >/dev/null
}

apply_sql() {
    local db="$1" file="$2"
    psql_db "$db" -f "$file" >/dev/null
}

ensure_deps() {
    local dir="$1"
    if [ -d "$dir/node_modules" ]; then
        return 0
    fi
    (cd "$dir" && npm ci --no-audit --no-fund >/dev/null 2>&1)
}

start_node_api() {
    local dir="$1" port="$2" db="$3" log="$4" pid
    DATABASE_URL="$(target_url "$db")" PORT="$port" NODE_ENV=production \
        node "$dir/src/api.js" >"$log" 2>&1 &
    pid=$!
    local i
    for i in $(seq 1 60); do
        if curl -sf "http://127.0.0.1:${port}/health" >/dev/null 2>&1; then
            API_PID="$pid"
            return 0
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            return 1
        fi
        sleep 0.2
    done
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    return 1
}

stop_node_api() {
    if [ -n "$API_PID" ]; then
        kill "$API_PID" 2>/dev/null || true
        wait "$API_PID" 2>/dev/null || true
        API_PID=""
    fi
}

start_starter_api() {
    local dir="$1" port="$2" db="$3" log="$4" pid
    DATABASE_URL="$(target_url "$db")" PORT="$port" NODE_ENV=production \
        node "$dir/src/api.js" >"$log" 2>&1 &
    pid=$!
    local i
    for i in $(seq 1 60); do
        if curl -sf "http://127.0.0.1:${port}/health" >/dev/null 2>&1; then
            STARTER_PID="$pid"
            return 0
        fi
        if ! kill -0 "$pid" 2>/dev/null; then
            return 1
        fi
        sleep 0.2
    done
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    return 1
}

stop_starter_api() {
    if [ -n "$STARTER_PID" ]; then
        kill "$STARTER_PID" 2>/dev/null || true
        wait "$STARTER_PID" 2>/dev/null || true
        STARTER_PID=""
    fi
}

http_get() {
    local url="$1" out="$2"
    curl -sS -o "$out" -w '%{http_code}' "$url" 2>/dev/null || echo "000"
}

echo "== B5 verifier =="

if ! ensure_postgres; then
    echo "[FAIL] environment-postgres (cannot reach or start PostgreSQL)"
    echo "CHECKS FAILED"
    exit 1
fi
echo "postgres: ${PGHOST}:${PGPORT} (user=${PGUSER}, mode=${PG_MODE})"

# ---------------------------------------------------------------------------
# 1. migration-up
# ---------------------------------------------------------------------------
mig_up_ok=true
if ! { reset_db "$VERIFY_DB" && apply_sql "$VERIFY_DB" "$STARTER_DIR/db/schema.sql"; }; then
    mig_up_ok=false
fi
legacy_before="$(psql_db "$VERIFY_DB" -t -A -c \
    "SELECT md5(string_agg(legacy_id||':'||member_name||':'||total_points||':'||tier, ',' ORDER BY legacy_id)) FROM legacy_membership" 2>/dev/null || echo ERR)"
if [ "$mig_up_ok" = true ]; then
    if ! apply_sql "$VERIFY_DB" "$SOLUTION_DIR/db/migrate-up.sql"; then
        mig_up_ok=false
    fi
    if [ "$mig_up_ok" = true ] && [ -f "$SOLUTION_DIR/db/fix-trigger.sql" ]; then
        if ! apply_sql "$VERIFY_DB" "$SOLUTION_DIR/db/fix-trigger.sql"; then
            mig_up_ok=false
        fi
    fi
    if [ "$mig_up_ok" = true ] && [ ! -f "$SOLUTION_DIR/db/fix-trigger.sql" ]; then
        mig_up_ok=false
    fi
    n_membership="$(psql_db "$VERIFY_DB" -t -A -c 'SELECT count(*) FROM membership' 2>/dev/null || echo ERR)"
    [ "$n_membership" = "12" ] || mig_up_ok=false

    mismatch="$(psql_db "$VERIFY_DB" -t -A -c \
        "SELECT count(*) FROM legacy_membership l JOIN membership m USING (legacy_id)
         WHERE l.member_name <> m.display_name
            OR l.total_points <> m.total_points
            OR l.tier <> m.tier
            OR l.updated_at <> m.updated_at" 2>/dev/null || echo ERR)"
    [ "$mismatch" = "0" ] || mig_up_ok=false

    # 唯一约束：重复 legacy_id 必须被拒绝
    if psql_db "$VERIFY_DB" -c \
        "BEGIN; INSERT INTO membership (legacy_id, display_name, total_points, tier) VALUES (1, 'dup', 0, 'bronze'); ROLLBACK;" \
        >/dev/null 2>&1; then
        mig_up_ok=false
    fi

    # 触发器：UPDATE 自动刷新 updated_at，且拒绝负积分
    old_ts="$(psql_db "$VERIFY_DB" -t -A -c "SELECT updated_at::text FROM membership WHERE legacy_id = 1" 2>/dev/null || echo ERR)"
    if ! psql_db "$VERIFY_DB" -c "UPDATE membership SET total_points = total_points WHERE legacy_id = 1" >/dev/null 2>&1; then
        mig_up_ok=false
    fi
    new_ts="$(psql_db "$VERIFY_DB" -t -A -c "SELECT updated_at::text FROM membership WHERE legacy_id = 1" 2>/dev/null || echo ERR)"
    if [ "$old_ts" = "ERR" ] || [[ ! "$new_ts" > "$old_ts" ]]; then
        mig_up_ok=false
    fi
    if psql_db "$VERIFY_DB" -c \
        "BEGIN; UPDATE membership SET total_points = -1 WHERE legacy_id = 1; ROLLBACK;" \
        >/dev/null 2>&1; then
        mig_up_ok=false
    fi
else
    mig_up_ok=false
fi
if [ "$mig_up_ok" = true ]; then
    record pass migration-up
else
    record fail migration-up
fi

# ---------------------------------------------------------------------------
# 2. migration-down
# ---------------------------------------------------------------------------
mig_down_ok=true
if [ "$mig_up_ok" != true ]; then
    mig_down_ok=false
else
    # 修改新表值，验证 down 会按 legacy_id 回写旧表
    if ! psql_db "$VERIFY_DB" -c \
        "UPDATE membership SET total_points = 777, tier = 'gold' WHERE legacy_id = 1" >/dev/null 2>&1; then
        mig_down_ok=false
    fi
    if [ "$mig_down_ok" = true ]; then
        if ! apply_sql "$VERIFY_DB" "$SOLUTION_DIR/db/migrate-down.sql"; then
            mig_down_ok=false
        fi
    fi
    if [ "$mig_down_ok" = true ]; then
        members_exists="$(psql_db "$VERIFY_DB" -t -A -c "SELECT coalesce(to_regclass('public.membership')::text, '')" 2>/dev/null || echo ERR)"
        if [ "$members_exists" = "ERR" ]; then
            mig_down_ok=false
        elif [ -n "$members_exists" ]; then
            rows_left="$(psql_db "$VERIFY_DB" -t -A -c 'SELECT count(*) FROM membership' 2>/dev/null || echo ERR)"
            [ "$rows_left" = "0" ] || mig_down_ok=false
        fi

        legacy_n="$(psql_db "$VERIFY_DB" -t -A -c 'SELECT count(*) FROM legacy_membership' 2>/dev/null || echo ERR)"
        [ "$legacy_n" = "12" ] || mig_down_ok=false
        writeback_pts="$(psql_db "$VERIFY_DB" -t -A -c "SELECT total_points FROM legacy_membership WHERE legacy_id = 1" 2>/dev/null || echo ERR)"
        [ "$writeback_pts" = "777" ] || mig_down_ok=false
        writeback_tier="$(psql_db "$VERIFY_DB" -t -A -c "SELECT tier FROM legacy_membership WHERE legacy_id = 1" 2>/dev/null || echo ERR)"
        [ "$writeback_tier" = "gold" ] || mig_down_ok=false
        other_pts="$(psql_db "$VERIFY_DB" -t -A -c "SELECT total_points FROM legacy_membership WHERE legacy_id = 2" 2>/dev/null || echo ERR)"
        [ "$other_pts" = "80" ] || mig_down_ok=false

        # 回滚后重新 up 必须可再次执行（迁移链可逆）
        if [ -z "$members_exists" ]; then
            if apply_sql "$VERIFY_DB" "$SOLUTION_DIR/db/migrate-up.sql" \
                && apply_sql "$VERIFY_DB" "$SOLUTION_DIR/db/fix-trigger.sql"; then
                reup_n="$(psql_db "$VERIFY_DB" -t -A -c 'SELECT count(*) FROM membership' 2>/dev/null || echo ERR)"
                [ "$reup_n" = "12" ] || mig_down_ok=false
            else
                mig_down_ok=false
            fi
        fi
    fi
fi
if [ "$mig_down_ok" = true ]; then
    record pass migration-down
else
    record fail migration-down
fi

# ---------------------------------------------------------------------------
# 准备 fresh 数据库供 API / 并发 / P95 检查
# ---------------------------------------------------------------------------
api_setup_ok=true
if ! ensure_deps "$SOLUTION_DIR"; then
    api_setup_ok=false
fi
if [ "$api_setup_ok" = true ]; then
    if ! { reset_db "$VERIFY_DB" \
        && apply_sql "$VERIFY_DB" "$STARTER_DIR/db/schema.sql" \
        && apply_sql "$VERIFY_DB" "$SOLUTION_DIR/db/migrate-up.sql" \
        && apply_sql "$VERIFY_DB" "$SOLUTION_DIR/db/fix-trigger.sql"; }; then
        api_setup_ok=false
    fi
fi
API_STARTED=false
if [ "$api_setup_ok" = true ]; then
    if start_node_api "$SOLUTION_DIR" "$VERIFY_PORT" "$VERIFY_DB" "$TMP_DIR/api.log"; then
        API_STARTED=true
    fi
fi
API_BASE="http://127.0.0.1:${VERIFY_PORT}"

# ---------------------------------------------------------------------------
# 3. api-single-200（改新表值，确认数据源确实是 membership）
# ---------------------------------------------------------------------------
api_single_ok=false
if [ "$API_STARTED" = true ]; then
    api_single_ok=true
    if ! psql_db "$VERIFY_DB" -c "UPDATE membership SET total_points = 4321 WHERE legacy_id = 2" >/dev/null 2>&1; then
        api_single_ok=false
    fi
    if [ "$api_single_ok" = true ]; then
        code="$(http_get "$API_BASE/api/v1/membership/points?legacy_id=2" "$TMP_DIR/single.json")"
        [ "$code" = "200" ] || api_single_ok=false
        if [ "$api_single_ok" = true ]; then
            if ! node -e '
                const fs = require("node:fs");
                const body = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
                if (typeof body.legacy_id !== "number" || body.legacy_id !== 2) process.exit(1);
                if (typeof body.total_points !== "number" || body.total_points !== 4321) process.exit(1);
            ' "$TMP_DIR/single.json" >/dev/null 2>&1; then
                api_single_ok=false
            fi
        fi
    fi
fi
if [ "$api_single_ok" = true ]; then
    record pass api-single-200
else
    record fail api-single-200
fi

# ---------------------------------------------------------------------------
# 4. api-invalid-400
# ---------------------------------------------------------------------------
api_invalid_ok=false
if [ "$API_STARTED" = true ]; then
    api_invalid_ok=true
    for suffix in "" "?legacy_id=abc" "?legacy_id=0" "?legacy_id=-5"; do
        code="$(http_get "${API_BASE}/api/v1/membership/points${suffix}" "$TMP_DIR/invalid.json")"
        [ "$code" = "400" ] || api_invalid_ok=false
    done
    code="$(http_get "${API_BASE}/api/v1/membership/points?legacy_id=99999" "$TMP_DIR/notfound.json")"
    [ "$code" = "404" ] || api_invalid_ok=false
fi
if [ "$api_invalid_ok" = true ]; then
    record pass api-invalid-400
else
    record fail api-invalid-400
fi

# ---------------------------------------------------------------------------
# 5. concurrent-lock（legacy_id=12 余额 1，5 并发各扣 1，仅 1 成功）
# ---------------------------------------------------------------------------
concurrent_ok=false
if [ "$API_STARTED" = true ]; then
    before_pts="$(psql_db "$VERIFY_DB" -t -A -c "SELECT total_points FROM membership WHERE legacy_id = 12" 2>/dev/null || echo ERR)"
    if [ "$before_pts" = "1" ]; then
        concurrent_ok=true
        rm -f "$TMP_DIR"/conc_code_* "$TMP_DIR"/conc_body_*
        pids=()
        for i in 1 2 3 4 5; do
            (
                curl -sS -o "$TMP_DIR/conc_body_${i}" -w '%{http_code}' \
                    -X POST -H 'Content-Type: application/json' \
                    -d '{"legacy_id":12,"amount":1}' \
                    "${API_BASE}/api/v1/membership/points/deduct" \
                    >"$TMP_DIR/conc_code_${i}" 2>/dev/null || echo "000"
            ) &
            pids+=("$!")
        done
        for pid in "${pids[@]}"; do
            wait "$pid" 2>/dev/null || true
        done
        success=0
        conflict=0
        for i in 1 2 3 4 5; do
            code="$(cat "$TMP_DIR/conc_code_${i}" 2>/dev/null || echo ERR)"
            if [ "$code" = "200" ]; then
                success=$((success + 1))
            elif [ "$code" = "409" ]; then
                conflict=$((conflict + 1))
            fi
        done
        [ "$success" = "1" ] || concurrent_ok=false
        [ "$conflict" = "4" ] || concurrent_ok=false
        after_pts="$(psql_db "$VERIFY_DB" -t -A -c "SELECT total_points FROM membership WHERE legacy_id = 12" 2>/dev/null || echo ERR)"
        [ "$after_pts" = "0" ] || concurrent_ok=false
    fi
fi
if [ "$concurrent_ok" = true ]; then
    record pass concurrent-lock
else
    record fail concurrent-lock
fi

# ---------------------------------------------------------------------------
# 6. p95-latency（50 次单请求，P95 <= 80ms）
# ---------------------------------------------------------------------------
p95_ok=false
if [ "$API_STARTED" = true ]; then
    : >"$TMP_DIR/latency.txt"
    lat_errors=0
    samples=50
    for _ in $(seq 1 "$samples"); do
        if t="$(curl -sS -o /dev/null -w '%{time_total}' "${API_BASE}/api/v1/membership/points?legacy_id=1" 2>/dev/null)"; then
            echo "$t" >>"$TMP_DIR/latency.txt"
        else
            lat_errors=$((lat_errors + 1))
        fi
    done
    if [ "$lat_errors" = "0" ] && [ "$(wc -l <"$TMP_DIR/latency.txt")" = "$samples" ]; then
        p95_seconds="$(sort -n "$TMP_DIR/latency.txt" | awk -v n="$samples" 'NR == int((95 * n + 99) / 100) { print; exit }')"
        P95_VALUE="$(awk -v t="$p95_seconds" 'BEGIN { printf "%.2f", t * 1000 }')"
        if awk -v ms="$P95_VALUE" -v limit="$P95_THRESHOLD_MS" 'BEGIN { exit !(ms <= limit) }'; then
            p95_ok=true
        fi
    fi
fi
if [ "$p95_ok" = true ]; then
    record pass p95-latency
else
    record fail p95-latency
fi

stop_node_api

# ---------------------------------------------------------------------------
# 7. ui-build（starter 与 solution 的 React 页面均可构建）
# ---------------------------------------------------------------------------
ui_ok=true
if ! ensure_deps "$STARTER_DIR"; then
    ui_ok=false
fi
if [ "$ui_ok" = true ]; then
    if ! (cd "$SOLUTION_DIR" && npm run build >/dev/null 2>&1); then
        ui_ok=false
    fi
    [ -f "$SOLUTION_DIR/dist/index.html" ] || ui_ok=false
    if ! (cd "$STARTER_DIR" && npm run build >/dev/null 2>&1); then
        ui_ok=false
    fi
    [ -f "$STARTER_DIR/dist/index.html" ] || ui_ok=false
fi
if [ "$ui_ok" = true ]; then
    record pass ui-build
else
    record fail ui-build
fi

# ---------------------------------------------------------------------------
# 8. starter-baseline（初始 workspace 旧架构可独立启动）
# ---------------------------------------------------------------------------
starter_ok=false
if [ "$ui_ok" = true ]; then
    starter_ok=true
    if ! { reset_db "$STARTER_DB" && apply_sql "$STARTER_DB" "$STARTER_DIR/db/schema.sql"; }; then
        starter_ok=false
    fi
    if [ "$starter_ok" = true ]; then
        if start_starter_api "$STARTER_DIR" "$STARTER_PORT" "$STARTER_DB" "$TMP_DIR/starter.log"; then
            STARTER_BASE="http://127.0.0.1:${STARTER_PORT}"
            code="$(http_get "${STARTER_BASE}/api/v1/membership/points?legacy_id=1" "$TMP_DIR/starter_single.json")"
            [ "$code" = "200" ] || starter_ok=false
            if [ "$starter_ok" = true ]; then
                if ! node -e '
                    const fs = require("node:fs");
                    const body = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
                    if (body.legacy_id !== 1 || body.total_points !== 120) process.exit(1);
                ' "$TMP_DIR/starter_single.json" >/dev/null 2>&1; then
                    starter_ok=false
                fi
            fi
            code="$(http_get "${STARTER_BASE}/api/v1/membership/points" "$TMP_DIR/starter_invalid.json")"
            [ "$code" = "400" ] || starter_ok=false
            stop_starter_api
        else
            starter_ok=false
        fi
    fi
fi
if [ "$starter_ok" = true ]; then
    record pass starter-baseline
else
    record fail starter-baseline
fi

# ---------------------------------------------------------------------------
# 9. licenses-doc（来源与授权说明存在且包含来源/许可/虚构数据声明）
# ---------------------------------------------------------------------------
licenses_ok=false
if [ -f "$ROOT/LICENSES.md" ]; then
    licenses_ok=true
    for term in "来源" "许可" "虚构" "MIT"; do
        grep -q "$term" "$ROOT/LICENSES.md" || licenses_ok=false
    done
fi
if [ "$licenses_ok" = true ]; then
    record pass licenses-doc
else
    record fail licenses-doc
fi

# ---------------------------------------------------------------------------
# 汇总
# ---------------------------------------------------------------------------
psql_admin -c "DROP DATABASE IF EXISTS ${VERIFY_DB} WITH (FORCE)" >/dev/null 2>&1 || true
psql_admin -c "DROP DATABASE IF EXISTS ${STARTER_DB} WITH (FORCE)" >/dev/null 2>&1 || true

echo
echo "CHECK SUMMARY"
printf "%-20s %s\n" "CHECK" "RESULT"
for i in "${!CHECK_NAMES[@]}"; do
    printf "%-20s %s\n" "${CHECK_NAMES[$i]}" "$(echo "${CHECK_RESULTS[$i]}" | tr '[:lower:]' '[:upper:]')"
done
if [ -n "$P95_VALUE" ]; then
    echo "P95 latency: ${P95_VALUE} ms over 50 requests (threshold ${P95_THRESHOLD_MS} ms)"
fi

if [ "$FAIL" -eq 0 ]; then
    echo "ALL CHECKS PASSED (${PASS}/${PASS})"
    exit 0
else
    echo "CHECKS FAILED (${FAIL} failed, ${PASS} passed)"
    exit 1
fi
