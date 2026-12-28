#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKSPACE="${BUNDLE_ROOT}/workspace"
PROBE="${BUNDLE_ROOT}/verifier/lib/probe_workspace.cjs"

if ! command -v node >/dev/null 2>&1; then
  echo "node not found; Node.js >= 18 is required" >&2
  exit 2
fi

echo "NODE $(node --version)"

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/wxdt-repro.XXXXXX")"
cleanup() {
  rm -rf "${TMP_ROOT}"
}
trap cleanup EXIT

SANDBOX="${TMP_ROOT}/workspace"
mkdir -p "${SANDBOX}"
cp -R "${WORKSPACE}/." "${SANDBOX}/"

outputs=()
for i in 1 2 3; do
  out="$(node "${PROBE}" "${SANDBOX}")"
  outputs+=("${out}")
  echo "--- run ${i} ---"
  node -e '
    const r = JSON.parse(process.argv[1]);
    const req = (r.requests || [])[0] || {};
    const err = r.loadError || {};
    const data = (r.page && r.page.data) || {};
    console.log(
      `url=${req.url || "(none)"} statusCode=${req.statusCode === null ? "null" : req.statusCode} ` +
      `loadErrorCode=${err.errorCode === undefined ? "none" : err.errorCode} ` +
      `pageErrorCode=${data.errorCode} loading=${data.loading} orders=${(data.orders || []).length}`
    );
  ' "${out}"
done

if [[ "${outputs[0]}" != "${outputs[1]}" || "${outputs[1]}" != "${outputs[2]}" ]]; then
  echo "REPRO=UNSTABLE (runs differ)"
  echo "RESULT: FAIL"
  exit 1
fi

node -e '
  const r = JSON.parse(process.argv[1]);
  const req = (r.requests || [])[0] || {};
  const url = String(req.url || "");
  const code = r.loadError && r.loadError.errorCode;
  const ok = url === "https://api.example.test/api/api/orders" && code === -1 && req.statusCode === null;
  if (!ok) {
    console.error(`unexpected starter state: url=${url} loadErrorCode=${code} statusCode=${req.statusCode}`);
    process.exit(1);
  }
' "${outputs[0]}"

echo "REPRO=STABLE (3/3 identical)"
echo "STARTER_FAULT=url=.../api/api/orders loadErrorCode=-1"
echo "RESULT: PASS"