"""订单 19007 · 验收标准 ↔ 自动化测试。

测试对象：deploy-debug-react-node/ 交付物（任务说明、初始 workspace、参考解、
独立 verifier、来源授权），并实际运行 verifier 验证：
  - 初始 workspace 5 次冷启动稳定且缺陷 100% 复现（verifier 退出码非 0）；
  - 参考解应用后 verifier 29 项全 PASS（退出码 0）；
  - 规避实现被检出、替代正确实现通过（verifier regression 段）；
  - 依赖来源/许可证清单、静态扫描无硬编码、文档索引齐全。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DELIVER = ROOT / "deploy-debug-react-node"
WORKSPACE = DELIVER / "workspace"
VERIFIER = DELIVER / "verifier"
REFERENCE = DELIVER / "reference-solution"
STATIC_SCAN = ROOT / "scripts" / "static_scan_19007.py"

PATCHES = ("server", "nginx", "client")


def _copy_workspace(dst: Path) -> Path:
    ignore = shutil.ignore_patterns("node_modules", "dist", ".vite")
    shutil.copytree(WORKSPACE, dst, ignore=ignore)
    for sub in ("server", "client"):
        src_nm = WORKSPACE / sub / "node_modules"
        assert src_nm.exists(), (
            f"缺少 {src_nm}；请先在 {WORKSPACE / sub} 执行 npm ci 再跑 pytest"
        )
        os.symlink(src_nm, dst / sub / "node_modules")
    return dst


def _apply_reference(ws: Path) -> None:
    for name in PATCHES:
        patch_file = REFERENCE / f"{name}.patch"
        proc = subprocess.run(
            ["patch", "-p1", "-i", str(patch_file)],
            cwd=ws,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"patch {name} failed: {proc.stdout}\n{proc.stderr}"


def _run_verifier(ws: Path, timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "run.sh", "--local", "--workspace", str(ws)],
        cwd=VERIFIER,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


@pytest.fixture(scope="session")
def fixed_workspace(tmp_path_factory) -> Path:
    ws = _copy_workspace(tmp_path_factory.mktemp("order19007") / "fixed")
    _apply_reference(ws)
    return ws


@pytest.fixture(scope="session")
def reference_verifier(fixed_workspace) -> subprocess.CompletedProcess:
    return _run_verifier(fixed_workspace)


@pytest.fixture(scope="session")
def broken_verifier(tmp_path_factory) -> subprocess.CompletedProcess:
    ws = _copy_workspace(tmp_path_factory.mktemp("order19007") / "broken")
    return _run_verifier(ws)


# ---------------------------------------------------------------------------
# 验收标准 1：完整题目（任务说明 / 初始 workspace / 参考解 / verifier）
# ---------------------------------------------------------------------------
def test_acceptance1_complete_task_package_artifacts():
    task_md = (DELIVER / "task.md").read_text(encoding="utf-8")
    for keyword in ("背景", "复现步骤", "交付要求", "约束", "验收"):
        assert keyword in task_md, f"task.md missing section: {keyword}"
    assert "npm ci" in task_md and "run.sh --local" in task_md

    for rel in (
        "workspace/server/app.js",
        "workspace/server/routes/sessions.js",
        "workspace/client/package.json",
        "workspace/client/vite.config.js",
        "workspace/client/src/pages/SessionsPage.jsx",
        "workspace/client/src/pages/SessionDetail.jsx",
        "workspace/nginx/default.conf",
        "workspace/seed-data/sessions.json",
        "reference-solution/server.patch",
        "reference-solution/nginx.patch",
        "reference-solution/client.patch",
        "verifier/run.sh",
        "verifier/checks/health.sh",
        "verifier/checks/functional.sh",
        "verifier/checks/recovery.sh",
        "verifier/checks/regression.sh",
        "verifier/fixtures/seed-sessions.json",
        "SOURCES-LICENSES.md",
        "README.md",
    ):
        path = DELIVER / rel
        assert path.is_file() and path.stat().st_size > 0, f"missing deliverable: {rel}"

    seed = json.loads((WORKSPACE / "seed-data/sessions.json").read_text(encoding="utf-8"))
    assert len(seed) == 6
    for item in seed:
        assert set(item) == {"id", "customer", "status", "createdAt"}
        assert "虚构" in item["customer"]

    for name in PATCHES:
        patch_text = (REFERENCE / f"{name}.patch").read_text(encoding="utf-8")
        assert "--- a/" in patch_text and "+++ b/" in patch_text


def test_acceptance1_task_md_has_no_placeholders():
    task_md = (DELIVER / "task.md").read_text(encoding="utf-8")
    assert not re.search(r"TODO|TBD|FIXME|待补充|占位|placeholder", task_md, re.IGNORECASE)


def test_reference_patches_apply_cleanly(tmp_path):
    ws = _copy_workspace(tmp_path / "patched")
    _apply_reference(ws)
    app_js = (ws / "server/app.js").read_text(encoding="utf-8")
    nginx_conf = (ws / "nginx/default.conf").read_text(encoding="utf-8")
    client_js = (ws / "client/src/api/client.js").read_text(encoding="utf-8")
    assert app_js.index("app.use('/api/sessions'") < app_js.index("app.get('*'")
    assert "127.0.0.1:3000" in nginx_conf and "proxy_read_timeout 30s" in nginx_conf
    assert "baseURL: '/api'" in client_js


# ---------------------------------------------------------------------------
# 验收标准 2：环境独立启动且稳定复现
# ---------------------------------------------------------------------------
def test_acceptance2_environment_starts_and_reproduces_defects(broken_verifier):
    out = broken_verifier.stdout + broken_verifier.stderr
    assert broken_verifier.returncode == 1, out
    for i in range(1, 6):
        assert f"[PASS] health.cold_start_{i} -" in out, out
    # 5 次冷启动里，经 nginx 的 /api/sessions 都稳定复现 502（端口写错）
    assert out.count("proxy /api/sessions status=502") == 5, out
    for expected_fail in (
        "functional.sessions_status_200",
        "functional.sessions_json_array",
        "functional.client_base_url_contract",
        "recovery.ten_requests_zero_gateway_errors",
        "recovery.nginx_port_matches_server",
        "recovery.nginx_timeout_covers_slow_query",
    ):
        assert f"[FAIL] {expected_fail} -" in out, out
    assert "summary:" in out and "failed" in out


# ---------------------------------------------------------------------------
# 验收标准 3：verifier 独立设计，覆盖功能/回归/正确性/性能
# ---------------------------------------------------------------------------
def test_acceptance3_verifier_independent_and_covers_all_groups(reference_verifier):
    out = reference_verifier.stdout + reference_verifier.stderr
    assert reference_verifier.returncode == 0, out
    summary = re.search(r"summary: (\d+) passed, (\d+) failed \(total (\d+) checks\)", out)
    assert summary, out
    passed, failed, total = map(int, summary.groups())
    assert failed == 0 and passed == total and passed >= 12, out

    for prefix, minimum in (("health.", 5), ("functional.", 10), ("recovery.", 6), ("regression.", 8)):
        lines = [ln for ln in out.splitlines() if ln.startswith(f"[PASS] {prefix}")]
        assert len(lines) >= minimum, f"{prefix} expected >= {minimum}, got {len(lines)}\n{out}"
    assert "[FAIL]" not in out

    # 正确性 + 性能/交互检查存在
    assert "functional.sessions_match_seed_fixture" in out
    assert "functional.detail_all_sessions" in out
    assert "functional.unknown_detail_404" in out
    assert "functional.client_base_url_contract" in out
    assert "functional.client_build" in out
    assert "recovery.p95_latency_within_budget" in out
    assert "recovery.ten_requests_zero_gateway_errors" in out

    # verifier 不读取、不 import 参考解
    verifier_text = "\n".join(
        p.read_text(encoding="utf-8")
        for p in VERIFIER.rglob("*")
        if p.is_file() and p.suffix in (".sh", ".mjs", ".js")
    )
    assert "reference-solution" not in verifier_text
    assert "reference_solution" not in verifier_text


# ---------------------------------------------------------------------------
# 验收标准 4：不完整/规避实现不通过；不同正确实现通过
# ---------------------------------------------------------------------------
def test_acceptance4_verifier_rejects_evasions_and_accepts_alt_correct(reference_verifier):
    out = reference_verifier.stdout + reference_verifier.stderr
    expected_regression = (
        "regression.baseline_broken_fails",
        "regression.variant_nginx_only_fails",
        "regression.variant_server_only_fails",
        "regression.evasion_partial_route_fails",
        "regression.evasion_timeout_stays_fails",
        "regression.evasion_absolute_client_url_fails",
        "regression.canonical_fix_passes",
        "regression.alt_correct_implementation_passes",
    )
    for check_id in expected_regression:
        assert f"[PASS] {check_id} -" in out, out
    assert "partial route detected=true, listOk=true, detailOk=false" in out
    assert "1s timeout detected=true" in out
    assert "absolute baseURL detected=true" in out
    assert "alt_correct_implementation_passes" in out and "core=true, client=true" in out


def test_acceptance4_incomplete_fix_fails_functional(tmp_path):
    """只改 nginx（不含路由顺序/前端）时，functional 检查必须失败。"""
    ws = _copy_workspace(tmp_path / "nginx-only")
    subprocess.run(
        ["patch", "-p1", "-i", str(REFERENCE / "nginx.patch")],
        cwd=ws,
        capture_output=True,
        text=True,
        check=True,
    )
    env = {
        **os.environ,
        "VERIFIER_MODE": "local",
        "VERIFIER_WORKSPACE": str(ws),
        "VERIFIER_TMP_ROOT": str(tmp_path / "vtmp"),
    }
    proc = subprocess.run(
        ["bash", str(VERIFIER / "checks/functional.sh")],
        cwd=VERIFIER,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert "[FAIL] functional.sessions_status_200" not in out  # 端口已修，HTTP 200
    assert "[FAIL] functional.sessions_match_seed_fixture" in out  # 但返回 HTML 兜底
    assert "[FAIL] functional.detail_all_sessions" in out
    assert "[FAIL] functional.client_base_url_contract" in out
    assert proc.returncode in (0, 1)


# ---------------------------------------------------------------------------
# 验收标准 5：来源与授权
# ---------------------------------------------------------------------------
def test_acceptance5_sources_and_licenses_cover_all_dependencies():
    doc = (DELIVER / "SOURCES-LICENSES.md").read_text(encoding="utf-8")
    assert "虚构" in doc
    assert "无真实个人信息" in doc or "无真实生产数据" in doc
    for pkg_dir in ("server", "client"):
        pkg_json = json.loads((WORKSPACE / pkg_dir / "package.json").read_text(encoding="utf-8"))
        deps = {}
        deps.update(pkg_json.get("dependencies", {}))
        deps.update(pkg_json.get("devDependencies", {}))
        assert deps, f"no dependencies in {pkg_dir}/package.json"
        for name in deps:
            meta_path = WORKSPACE / pkg_dir / "node_modules" / name / "package.json"
            assert meta_path.exists(), f"{name} not installed in {pkg_dir}"
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            version = meta["version"]
            license_id = meta.get("license", "")
            assert name in doc, f"SOURCES-LICENSES.md missing package {name}"
            assert version in doc, f"SOURCES-LICENSES.md missing version {name}@{version}"
            assert license_id in doc, f"SOURCES-LICENSES.md missing license {license_id} for {name}"
    assert "nginx" in doc and "BSD-2-Clause" in doc
    assert "Node.js" in doc and "MIT" in doc


def test_verifier_fixtures_match_initial_workspace():
    baseline = VERIFIER / "fixtures/baseline"
    for src in WORKSPACE.rglob("*"):
        if not src.is_file():
            continue
        rel = src.relative_to(WORKSPACE)
        if any(part in ("node_modules", "dist", ".vite") for part in rel.parts):
            continue
        fixture = baseline / rel
        assert fixture.is_file(), f"baseline fixture missing {rel}"
        assert fixture.read_bytes() == src.read_bytes(), f"baseline fixture stale: {rel}"
    seed_fixture = VERIFIER / "fixtures/seed-sessions.json"
    assert seed_fixture.read_bytes() == (WORKSPACE / "seed-data/sessions.json").read_bytes()


# ---------------------------------------------------------------------------
# 交付正文要求：配置载体 + 无硬编码（静态扫描）
# ---------------------------------------------------------------------------
def test_static_scan_proves_configuration_not_hardcoded(fixed_workspace, tmp_path):
    proc = subprocess.run(
        [sys.executable, str(STATIC_SCAN), str(fixed_workspace)],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "SCAN_OK" in out
    assert "client baseURL string(s): ['/api']" in out

    broken = subprocess.run(
        [sys.executable, str(STATIC_SCAN), str(WORKSPACE)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert broken.returncode != 0
    assert "client/src/api/client.js missing" in broken.stdout


def test_configuration_carriers_documented():
    readme = (DELIVER / "README.md").read_text(encoding="utf-8")
    for token in ("PORT", "SLOW_EVERY", "SLOW_LATENCY_MS", "proxy_read_timeout", "baseURL", "回滚"):
        assert token in readme, f"README missing config carrier: {token}"
    assert "scripts/static_scan_19007.py" in readme
    assert "proxy_read_timeout 30s" in readme


def test_no_real_credentials_or_production_data():
    suspicious = re.compile(
        r"AKIA[0-9A-Z]{16}|BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY|sk-[A-Za-z0-9]{20,}|"
        r"ghp_[A-Za-z0-9]{30,}|password\s*[:=]\s*['\"][^'\"]{6,}['\"]",
        re.IGNORECASE,
    )
    for path in DELIVER.rglob("*"):
        if not path.is_file() or any(p in ("node_modules", "dist", ".vite") for p in path.parts):
            continue
        if path.suffix not in (".js", ".jsx", ".json", ".md", ".conf", ".sh", ".mjs", ".css", ".html"):
            continue
        text = path.read_text(encoding="utf-8")
        assert not suspicious.search(text), f"suspicious credential pattern in {path}"


def test_docs_order_19007_and_root_index_present():
    order_doc = ROOT / "docs/orders/19007.md"
    assert order_doc.is_file()
    doc = order_doc.read_text(encoding="utf-8")
    for i in range(1, 6):
        assert f"验收标准 {i}" in doc or f"标准 {i}" in doc or f"| {i} " in doc
    assert "bash run.sh --local" in doc
    assert "npm ci" in doc
    root_readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/orders/19007.md" in root_readme
    assert "19007" in root_readme
    # 文档中不能出现构建机绝对路径
    for path in (order_doc, DELIVER / "README.md", DELIVER / "task.md", DELIVER / "SOURCES-LICENSES.md"):
        assert "/data/clawagent" not in path.read_text(encoding="utf-8"), path
