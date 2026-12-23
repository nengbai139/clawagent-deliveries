"""订单 18827（React + Node·需求变更）交付物验收测试。

所有测试都直接跑真实交付物：Node verifier、workspace 服务冷启动、来源/授权文件扫描。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
NODE = shutil.which("node") or "node"


def run_verifier(*args: str, env: dict | None = None, timeout: int = 120):
    cmd = [NODE, "verifier/check.mjs", *args, "--json"]
    proc = subprocess.run(
        cmd,
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=timeout,
        env={**os.environ, **(env or {})},
    )
    assert proc.stdout.strip(), f"verifier produced no JSON stdout; stderr={proc.stderr}"
    report = json.loads(proc.stdout)
    return proc.returncode, report, proc.stderr


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _prepare_app(dest: Path, overlay: Path | None = None) -> None:
    shutil.copytree(
        REPO / "workspace",
        dest,
        ignore=shutil.ignore_patterns("node_modules", ".git", "data", "dist"),
    )
    if overlay:
        shutil.copytree(overlay, dest, dirs_exist_ok=True)
    (dest / "node_modules").symlink_to(REPO / "node_modules", target_is_directory=True)
    build = subprocess.run(
        [NODE, "scripts/build-client.mjs"], cwd=dest, capture_output=True, text=True, timeout=60
    )
    assert build.returncode == 0, build.stderr


def _wait_health(port: int, timeout: float = 30.0) -> float:
    deadline = time.monotonic() + timeout
    url = f"http://127.0.0.1:{port}/health"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.5) as resp:
                if resp.status == 200:
                    return time.monotonic()
        except Exception:
            time.sleep(0.05)
    raise AssertionError(f"service on port {port} did not become healthy within {timeout}s")


def test_four_artifacts_present():
    """验收标准 1：任务说明、初始 workspace、参考解、verifier 四件套齐全。"""
    required = {
        "task_doc": [REPO / "workspace/README.md"],
        "workspace": [
            REPO / "workspace/package.json",
            REPO / "workspace/server/index.js",
            REPO / "workspace/server/db.js",
            REPO / "workspace/server/seed.js",
            REPO / "workspace/server/routes/member.js",
            REPO / "workspace/client/index.html",
            REPO / "workspace/client/src/main.jsx",
            REPO / "workspace/client/pages/MemberEdit.jsx",
            REPO / "workspace/client/components/LegacyBadge.jsx",
        ],
        "solution": [
            REPO / "solution/server/routes/member.js",
            REPO / "solution/client/pages/MemberEdit.jsx",
            REPO / "solution/client/components/LegacyBadge.jsx",
        ],
        "verifier": [
            REPO / "verifier/check.mjs",
            REPO / "verifier/fixtures/incomplete_no_history/server/routes/member.js",
            REPO / "verifier/fixtures/incomplete_snapshot/server/routes/member.js",
            REPO / "verifier/fixtures/correct_variant_b/server/routes/member.js",
        ],
    }
    for group, paths in required.items():
        assert paths, f"empty group {group}"
        for p in paths:
            assert p.is_file() and p.stat().st_size > 0, f"missing/empty artifact: {p.relative_to(REPO)}"

    # 参考解与初始 workspace 确实不同（workspace 是可作答的不完整起点）
    ws_route = (REPO / "workspace/server/routes/member.js").read_text(encoding="utf-8")
    sol_route = (REPO / "solution/server/routes/member.js").read_text(encoding="utf-8")
    assert ws_route != sol_route
    assert "role_required" in ws_route and "member_roles" in sol_route
    task_doc = (REPO / "workspace/README.md").read_text(encoding="utf-8")
    for keyword in ("需求变更", "member_roles", "member_history", "Legacy", "验收"):
        assert keyword in task_doc, f"task README missing {keyword}"


def test_cold_start_and_restart():
    """验收标准 2：独立启动、连续 3 次同端口冷启动无冲突/无残留进程。"""
    port = _free_port()
    cold_starts = []
    with tempfile.TemporaryDirectory(prefix="order18827-cold-") as tmp:
        app_dir = Path(tmp) / "app"
        _prepare_app(app_dir, overlay=REPO / "solution")
        for i in range(3):
            db_path = app_dir / "data" / f"cold_{i}.db"
            env = {**os.environ, "PORT": str(port), "DB_PATH": str(db_path)}
            t0 = time.monotonic()
            proc = subprocess.Popen(
                [NODE, "server/index.js"],
                cwd=app_dir,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                _wait_health(port)
                elapsed = time.monotonic() - t0
                assert elapsed <= 60.0, f"cold start #{i + 1} took {elapsed:.2f}s"
                cold_starts.append(round(elapsed, 3))
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/members/m-1001", timeout=2) as r:
                    assert r.status == 200
                    assert "林小满（虚构）" in r.read().decode("utf-8")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            assert proc.poll() is not None, "server process did not exit"
            # 端口已释放，无残留监听
            with socket.socket() as probe:
                probe.settimeout(0.2)
                assert probe.connect_ex(("127.0.0.1", port)) != 0, "port still listening after shutdown"
    assert len(cold_starts) == 3
    assert max(cold_starts) <= 60.0
    print(f"cold_starts_seconds={cold_starts}")


def test_verifier_correctness_and_regression():
    """验收标准 3：verifier 覆盖功能、回归、正确性与性能/交互，参考解 8/8 通过。"""
    code, report, stderr = run_verifier("--solution")
    assert code == 0, f"verifier failed on solution: {report}\n{stderr}"
    assert report["verdict"] == "pass"
    assert report["passed"] == 8 and report["failed"] == 0
    names = [c["name"] for c in report["checks"]]
    expected = [
        "service_starts",
        "seed_baseline",
        "multi_role_create",
        "history_preserved_and_appended",
        "missing_field_rejected",
        "duplicate_is_idempotent",
        "p95_latency",
        "browser_interaction",
    ]
    assert names == expected
    by_name = {c["name"]: c for c in report["checks"]}
    assert by_name["service_starts"]["coldStartMs"] <= 60000
    assert by_name["seed_baseline"]["legacyValue"] == "silver"
    assert by_name["history_preserved_and_appended"]["legacyRowUnchanged"] is True
    assert by_name["history_preserved_and_appended"]["historyCount"] == 2
    assert by_name["missing_field_rejected"]["sideEffects"] == 0
    assert by_name["duplicate_is_idempotent"]["duplicate"] is True
    assert by_name["p95_latency"]["samples"] == 10
    assert by_name["p95_latency"]["errorRate"] == 0
    assert by_name["p95_latency"]["p95Ms"] <= 500
    assert by_name["browser_interaction"]["modeUsed"] in {"playwright", "jsdom", "api_fallback"}
    assert by_name["browser_interaction"]["rolesAfter"] == ["family", "student"]
    assert report["browserMode"] in {"playwright", "jsdom", "api_fallback"}
    print(
        f"verifier_solution passed={report['passed']} failed={report['failed']} "
        f"browser={report['browserMode']} coldStartMs={report['coldStartMs']} "
        f"p95Ms={by_name['p95_latency']['p95Ms']}"
    )


def test_incomplete_fails_and_variants_pass():
    """验收标准 4：不完整实现/固定快照不通过；另一组不同正确实现通过。"""
    cases = [
        ("workspace_incomplete", (), False, None),
        ("incomplete_no_history", ("--overlay", "verifier/fixtures/incomplete_no_history"), False, "history_preserved_and_appended"),
        ("incomplete_snapshot", ("--overlay", "verifier/fixtures/incomplete_snapshot"), False, "multi_role_create"),
        ("correct_variant_b", ("--overlay", "verifier/fixtures/correct_variant_b"), True, None),
    ]
    summary = {}
    for label, args, should_pass, must_fail_check in cases:
        code, report, stderr = run_verifier(*args)
        failed_names = [c["name"] for c in report["checks"] if not c["passed"]]
        summary[label] = {
            "verdict": report["verdict"],
            "passed": report["passed"],
            "failed": report["failed"],
            "failed_names": failed_names,
        }
        if should_pass:
            assert code == 0, f"{label} should pass but failed: {failed_names}\n{stderr}"
            assert report["verdict"] == "pass" and report["failed"] == 0
        else:
            assert code != 0, f"{label} should fail but passed: {report}"
            assert report["verdict"] == "fail" and report["failed"] > 0
            if must_fail_check:
                assert must_fail_check in failed_names, f"{label} missing expected failure {must_fail_check}"
    assert summary["workspace_incomplete"]["failed"] >= 3
    print("variant_summary=" + json.dumps(summary, ensure_ascii=False))


def test_sources_and_license_present():
    """验收标准 5：来源与授权说明齐全、可追溯。"""
    sources = (REPO / "SOURCES.md").read_text(encoding="utf-8")
    for keyword in ("虚构", "MIT", "Apache-2.0", "react", "express", "better-sqlite3", "https://"):
        assert keyword in sources, f"SOURCES.md missing {keyword}"
    for dep in ("react", "react-dom", "express", "better-sqlite3", "esbuild", "jsdom", "playwright"):
        assert re.search(rf"\|\s*{re.escape(dep)}\s*\|", sources), f"SOURCES.md missing dependency row: {dep}"
    license_text = (REPO / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in license_text and "Permission is hereby granted" in license_text
    # 种子数据是虚构的，且代码中不含真实凭证形状
    seed_src = (REPO / "workspace/server/db.js").read_text(encoding="utf-8")
    assert "（虚构）" in seed_src
    for path in [
        REPO / "workspace/server",
        REPO / "workspace/client",
        REPO / "solution",
        REPO / "verifier",
    ]:
        for file in path.rglob("*"):
            if file.suffix not in {".js", ".jsx", ".mjs"} or "node_modules" in file.parts:
                continue
            text = file.read_text(encoding="utf-8")
            assert not re.search(r"(sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,})", text), (
                f"possible credential in {file.relative_to(REPO)}"
            )


def test_config_carrier_and_no_hardcode():
    """参数载体：PORT/DB_PATH/VERIFIER_* 走环境变量，无硬编码端口/密钥/外链。"""
    server = (REPO / "workspace/server/index.js").read_text(encoding="utf-8")
    assert "process.env.PORT" in server and "process.env.DB_PATH" in server
    verifier = (REPO / "verifier/check.mjs").read_text(encoding="utf-8")
    for env_name in ("VERIFIER_P95_THRESHOLD_MS", "VERIFIER_COLD_START_TIMEOUT_MS", "VERIFIER_BROWSER"):
        assert env_name in verifier, f"verifier missing env carrier {env_name}"
    # 源码中不得出现写死的固定监听端口
    for path in [REPO / "workspace/server", REPO / "solution", REPO / "workspace/client"]:
        for file in path.rglob("*"):
            if file.suffix not in {".js", ".jsx", ".mjs"}:
                continue
            text = file.read_text(encoding="utf-8")
            assert not re.search(r"127\.0\.0\.1:\d{2,5}", text), f"hardcoded localhost port in {file.relative_to(REPO)}"
    # 依赖版本锁定为精确版本号（无 ^ / ~ / *）
    ws_pkg = json.loads((REPO / "workspace/package.json").read_text(encoding="utf-8"))
    for section in ("dependencies", "devDependencies"):
        for name, version in ws_pkg[section].items():
            assert re.fullmatch(r"\d+\.\d+\.\d+", version), f"{name} version not pinned: {version}"


def test_root_readme_index_has_order_18827():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert "18827" in readme and "docs/orders/18827.md" in readme
    assert "docs/orders/18827.md" in [str(p.relative_to(REPO)) for p in REPO.glob("docs/orders/18827.md")]
