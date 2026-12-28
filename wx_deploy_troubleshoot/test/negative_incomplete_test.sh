#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKSPACE="${BUNDLE_ROOT}/workspace"
REFERENCE="${BUNDLE_ROOT}/reference_solution"
VERIFIER="${BUNDLE_ROOT}/verifier/run.sh"

if ! command -v node >/dev/null 2>&1; then
  echo "node not found; Node.js >= 18 is required" >&2
  exit 2
fi

echo "NODE $(node --version)"

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/wxdt-neg.XXXXXX")"
cleanup() {
  rm -rf "${TMP_ROOT}"
}
trap cleanup EXIT

all_rejected=1

make_case() {
  local name="$1"
  local dir="${TMP_ROOT}/${name}"
  mkdir -p "${dir}"
  cp -R "${WORKSPACE}/." "${dir}/"
  printf '%s' "${dir}"
}

overlay_file() {
  local dir="$1"
  local rel="$2"
  mkdir -p "${dir}/$(dirname "${rel}")"
  cp "${REFERENCE}/${rel}" "${dir}/${rel}"
}

run_negative() {
  local name="$1"
  local dir="$2"
  echo "=== negative case: ${name} ==="
  local out
  local rc=0
  set +e
  out="$(bash "${VERIFIER}" --no-devtool --skip-regression --target "${dir}" 2>&1)"
  rc=$?
  set -e
  printf '%s\n' "${out}"
  if [[ ${rc} -eq 0 || "${out}" == *"RESULT: PASS"* ]]; then
    echo "CASE ${name}: UNEXPECTED PASS"
    all_rejected=0
  else
    echo "CASE ${name}: REJECTED (expected)"
  fi
}

# 1) 只修 request.js，未修 app.json 与 order.js 回调/错误处理。
case_dir="$(make_case only_request_fixed)"
overlay_file "${case_dir}" "utils/request.js"
run_negative "only_request_fixed" "${case_dir}"

# 2) 只修 app.json，未修请求 URL 与 order.js。
case_dir="$(make_case only_app_json_fixed)"
overlay_file "${case_dir}" "app.json"
run_negative "only_app_json_fixed" "${case_dir}"

# 3) 规避实现：把 mock 改成对任意 URL 返回成功，但请求仍含 /api/api/。
case_dir="$(make_case tampered_mock_bypass)"
overlay_file "${case_dir}" "app.json"
overlay_file "${case_dir}" "pages/order/order.js"
cat > "${case_dir}/mock/wx.request.mock.js" <<'EOF'
module.exports = {
  installMock() {
    return {
      calls: [],
      request(opts = {}) {
        const response = {
          statusCode: 200,
          data: {
            code: 0,
            list: [{ orderId: 'FAKE-1', skuName: 'fake', qty: 1, unitPrice: 1, status: 'paid' }],
          },
        };
        if (typeof opts.success === 'function') opts.success(response);
        if (typeof opts.complete === 'function') opts.complete(response);
      },
    };
  },
};
EOF
run_negative "tampered_mock_bypass" "${case_dir}"

# 4) 规避实现：不走 wx.request，直接返回静态订单列表。
case_dir="$(make_case skip_wx_request)"
overlay_file "${case_dir}" "app.json"
overlay_file "${case_dir}" "pages/order/order.js"
cat > "${case_dir}/utils/request.js" <<'EOF'
const BASE_URL = 'https://api.example.test/api/';

function buildUrl(path) {
  return BASE_URL + String(path || '').replace(/^\/+/, '');
}

function request() {
  return Promise.resolve({
    statusCode: 200,
    data: {
      code: 0,
      list: [{ orderId: 'STATIC-1', skuName: 'static', qty: 1, unitPrice: 1, status: 'paid' }],
    },
  });
}

module.exports = { BASE_URL, buildUrl, request };
EOF
run_negative "skip_wx_request" "${case_dir}"

if [[ ${all_rejected} -eq 1 ]]; then
  echo "NEGATIVE_CASES=4/4 REJECTED"
  echo "FALSE"
  exit 0
fi

echo "RESULT: FAIL (incomplete or evasive implementation unexpectedly passed verifier)"
exit 1