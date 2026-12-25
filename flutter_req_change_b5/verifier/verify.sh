#!/usr/bin/env bash
# B5 Flutter 需求变更题 · 独立 verifier
#
# 用法：
#   ./verify.sh                 # 跑完整验收矩阵（初始 workspace 失败 / 参考解通过 / 多实现 / 规避实现）
#   ./verify.sh --logs <目录>   # 额外把每个场景的完整 flutter test 输出保存到该目录
#
# 环境变量：
#   FLUTTER_BIN   指定 flutter 可执行文件（默认使用 PATH 里的 flutter）
#
# 退出码：0 = 所有场景都符合预期；1 = 有场景不符合预期或环境缺失。

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
FLUTTER="${FLUTTER_BIN:-flutter}"
CANONICAL_TEST="$SCRIPT_DIR/tests/profile_flow_test.dart"
EXPECTED_TEST_COUNT=21

LOGS_DIR=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --logs)
      LOGS_DIR="${2:-}"
      shift 2
      ;;
    *)
      echo "unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

if ! command -v "$FLUTTER" >/dev/null 2>&1; then
  echo "ERROR: flutter not found (set FLUTTER_BIN or add flutter to PATH)" >&2
  exit 1
fi

TMP="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP"
}
trap cleanup EXIT

if [[ -n "$LOGS_DIR" ]]; then
  mkdir -p "$LOGS_DIR"
fi

FAILURES=0

pub_get() {
  local dir="$1"
  (cd "$dir" && "$FLUTTER" pub get --offline >/dev/null 2>&1) || \
    (cd "$dir" && "$FLUTTER" pub get >/dev/null 2>&1)
}

# run_flutter_test <dir> <logfile>
# 返回 flutter test 的退出码。
run_flutter_test() {
  local dir="$1"
  local log="$2"
  (
    cd "$dir" && "$FLUTTER" test --reporter expanded 2>&1
  ) > "$log"
  return $?
}

# parse_summary <logfile>：输出最后一行的汇总（如 "00:04 +21: All tests passed!"）
parse_summary() {
  local log="$1"
  grep -E 'All tests passed!|Some tests failed\.' "$log" | tail -n 1
}

parse_passed() {
  local log="$1"
  local line
  line="$(parse_summary "$log")"
  if [[ "$line" =~ \+([0-9]+) ]]; then
    echo "${BASH_REMATCH[1]}"
  else
    echo "0"
  fi
}

parse_failed() {
  local log="$1"
  local line
  line="$(parse_summary "$log")"
  if [[ "$line" =~ -([0-9]+) ]]; then
    echo "${BASH_REMATCH[1]}"
  else
    echo "0"
  fi
}

# prepare_dir <name> <source_dir> [overlay_dir]
prepare_dir() {
  local name="$1"
  local src="$2"
  local overlay="${3:-}"
  local dir="$TMP/$name"
  cp -r "$src" "$dir"
  rm -rf "$dir/.dart_tool" "$dir/build"
  if [[ -n "$overlay" ]]; then
    cp "$overlay"/pages/*.dart "$dir/lib/pages/"
  fi
  # 无论被测实现如何改动测试，都用 verifier 的权威测试覆盖。
  mkdir -p "$dir/test"
  cp "$CANONICAL_TEST" "$dir/test/profile_flow_test.dart"
  pub_get "$dir"
  echo "$dir"
}

# scenario <name> <expect: pass|fail> <source_dir> [overlay_dir]
scenario() {
  local name="$1"
  local expect="$2"
  local src="$3"
  local overlay="${4:-}"
  local dir log rc passed failed summary result
  dir="$(prepare_dir "$name" "$src" "$overlay")"
  log="$TMP/$name.log"
  run_flutter_test "$dir" "$log"
  rc=$?
  passed="$(parse_passed "$log")"
  failed="$(parse_failed "$log")"
  summary="$(parse_summary "$log")"

  local ok=0
  if [[ "$expect" == "pass" ]]; then
    if [[ $rc -eq 0 && "$passed" -eq "$EXPECTED_TEST_COUNT" && "$failed" -eq 0 ]]; then
      ok=1
    fi
  else
    if [[ $rc -ne 0 && "$failed" -ge 1 ]]; then
      ok=1
    fi
  fi

  if [[ $ok -eq 1 ]]; then
    result="PASS"
  else
    result="UNEXPECTED"
    FAILURES=$((FAILURES + 1))
  fi

  echo "== $name (expect: $expect) =="
  echo "   exit=$rc passed=$passed failed=$failed"
  echo "   summary: ${summary:-<no summary>}"
  if [[ "$expect" == "fail" ]]; then
    echo "   failing tests:"
    grep -E '^[0-9]{2}:[0-9]{2} \+[0-9]+ -[0-9]+: .* \[E\]$' "$log" \
      | sed -E 's/^[0-9:]+ \+[0-9]+ -[0-9]+: (.*) \[E\]$/     - \1/' \
      | sort -u || true
  fi
  echo "   RESULT: $result"

  if [[ -n "$LOGS_DIR" ]]; then
    cp "$log" "$LOGS_DIR/$name.log"
  fi
}

echo "Flutter: $("$FLUTTER" --version 2>/dev/null | head -n 1)"
echo "Deliverable root: $(basename "$ROOT")"
echo

scenario "workspace_initial" "fail" "$ROOT/workspace"

scenario "reference_solution" "pass" "$ROOT/reference_solution"

scenario "alt_correct" "pass" "$ROOT/reference_solution" "$SCRIPT_DIR/fixtures/alt_correct"

scenario "incomplete_no_prefill" "fail" "$ROOT/reference_solution" "$SCRIPT_DIR/fixtures/incomplete_no_prefill"
scenario "incomplete_no_merge" "fail" "$ROOT/reference_solution" "$SCRIPT_DIR/fixtures/incomplete_no_merge"
scenario "incomplete_no_error" "fail" "$ROOT/reference_solution" "$SCRIPT_DIR/fixtures/incomplete_no_error"

scenario "cheat_hardcoded" "fail" "$ROOT/reference_solution" "$SCRIPT_DIR/fixtures/cheat_hardcoded"
scenario "cheat_no_validation" "fail" "$ROOT/reference_solution" "$SCRIPT_DIR/fixtures/cheat_no_validation"
scenario "cheat_swallow_error" "fail" "$ROOT/reference_solution" "$SCRIPT_DIR/fixtures/cheat_swallow_error"

# 规避测试：作弊者把 workspace/test 换成永远通过的空壳测试。
# 1) 作弊者自己的测试确实全绿；2) verifier 用权威测试覆盖后，初始实现仍然失败。
tamper_dir="$(prepare_dir "tampered_tests" "$ROOT/workspace" "")"
cp "$SCRIPT_DIR/fixtures/tampered_test_all_pass.dart" "$tamper_dir/test/profile_flow_test.dart"
tamper_log="$TMP/tampered_tests_fake.log"
run_flutter_test "$tamper_dir" "$tamper_log"
fake_rc=$?
fake_passed="$(parse_passed "$tamper_log")"
cp "$CANONICAL_TEST" "$tamper_dir/test/profile_flow_test.dart"
tamper_log2="$TMP/tampered_tests_after_overwrite.log"
run_flutter_test "$tamper_dir" "$tamper_log2"
after_rc=$?
after_failed="$(parse_failed "$tamper_log2")"
tamper_ok=0
if [[ $fake_rc -eq 0 && "$fake_passed" -eq 1 && $after_rc -ne 0 && "$after_failed" -ge 1 ]]; then
  tamper_ok=1
fi
if [[ $tamper_ok -eq 1 ]]; then
  tamper_result="PASS"
else
  tamper_result="UNEXPECTED"
  FAILURES=$((FAILURES + 1))
fi
echo "== tampered_tests (expect: fake pass -> overwritten fail) =="
echo "   fake test: exit=$fake_rc passed=$fake_passed"
echo "   after verifier overwrote tests: exit=$after_rc failed=$after_failed"
echo "   RESULT: $tamper_result"
if [[ -n "$LOGS_DIR" ]]; then
  cp "$tamper_log" "$LOGS_DIR/tampered_tests_fake.log"
  cp "$tamper_log2" "$LOGS_DIR/tampered_tests_after_overwrite.log"
fi

# 静态检查：页面代码里不得写死 fixture 数据（数据只能来自注入的 ApiClient）。
echo "== static_no_hardcoded_fixture (expect: 0 hits in pages) =="
static_hits="$(grep -rnE '苏晚|林晓|13800138000|13912345678|su\.wan@|lin\.xiao@|杭州|成都' \
  "$ROOT/reference_solution/lib/pages" "$SCRIPT_DIR/fixtures/alt_correct/pages" 2>/dev/null || true)"
if [[ -z "$static_hits" ]]; then
  echo "   hits=0"
  echo "   RESULT: PASS"
else
  echo "$static_hits" | sed 's/^/   hit: /'
  echo "   RESULT: UNEXPECTED"
  FAILURES=$((FAILURES + 1))
fi

# 静态检查：交付目录下每个文件都必须在 SOURCES.md 的来源与授权表里出现。
echo "== static_sources_coverage (expect: every file listed in SOURCES.md) =="
sources_missing="$(cd "$ROOT" && find . -type f \
  ! -path './workspace/.dart_tool/*' ! -path './workspace/build/*' \
  ! -path './reference_solution/.dart_tool/*' ! -path './reference_solution/build/*' \
  | sed 's|^\./||' | LC_ALL=C sort | while IFS= read -r f; do
      grep -qF "\`$f\`" SOURCES.md || echo "$f"
    done)"
if [[ -z "$sources_missing" ]]; then
  echo "   missing=0"
  echo "   RESULT: PASS"
else
  echo "$sources_missing" | sed 's/^/   missing: /'
  echo "   RESULT: UNEXPECTED"
  FAILURES=$((FAILURES + 1))
fi

echo
if [[ $FAILURES -eq 0 ]]; then
  echo "ALL SCENARIOS MATCHED EXPECTATIONS"
  exit 0
else
  echo "FAILED: $FAILURES scenario(s) did not match expectations"
  exit 1
fi
