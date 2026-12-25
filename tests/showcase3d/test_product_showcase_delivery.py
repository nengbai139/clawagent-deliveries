"""Order 12814 · HALO 01 Visual Coding 3D product-showcase delivery tests.

Each test maps to one acceptance criterion from TASK.md:
  1. complete task with requirements / assets / solution / rubric in one directory
  2. reference solution starts cleanly and matches the brief
  3. rubric has binary visual / functional / quantitative criteria
  4. asset provenance & license allow rewriting and training
  5. scenario/type match and identity is unique vs other orders
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = REPO_ROOT / "product-showcase-3d"
SCRIPTS = PACKAGE_ROOT / "scripts"


def _load_check_deliverable():
    spec = importlib.util.spec_from_file_location(
        "product_showcase_check_deliverable", SCRIPTS / "check_deliverable.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 90) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd or REPO_ROOT), capture_output=True, text=True, timeout=timeout)


def _node() -> str | None:
    return shutil.which("node")


# ---------------------------------------------------------------------------
# Acceptance criterion 1
# ---------------------------------------------------------------------------


def test_acceptance_1_four_parts_complete_in_single_directory():
    module = _load_check_deliverable()
    detail = module.check_four_parts_and_assets()
    assert "png=1200x800/512x512" in detail
    assert "glb_nodes=10" in detail
    assert "meshes=9" in detail
    assert int(detail.split("triangles=")[1]) >= 500

    # The four parts live under one directory and nowhere else.
    for rel in (
        "requirements/brief.md",
        "assets/reference.png",
        "assets/product-model.glb",
        "assets/texture-diffuse.png",
        "assets/LICENSE.assets.md",
        "solution/index.html",
        "solution/README.build.md",
        "rubric/rubric.md",
    ):
        assert (PACKAGE_ROOT / rel).is_file(), f"missing {rel}"
    brief = (PACKAGE_ROOT / "requirements/brief.md").read_text(encoding="utf-8")
    assert "第 1 轮" in brief and "第 2 轮" in brief
    assert all(code in brief for code in ("R1.1", "R1.6", "R2.1", "R2.8"))
    manifest = json.loads((PACKAGE_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["parts"] == {
        "requirements": "requirements/brief.md",
        "assets": "assets/",
        "solution": "solution/index.html",
        "rubric": "rubric/rubric.md",
    }


# ---------------------------------------------------------------------------
# Acceptance criterion 2
# ---------------------------------------------------------------------------


def test_acceptance_2_reference_solution_launches_cleanly():
    completed = _run([sys.executable, str(SCRIPTS / "check_launch.py"), "--port", "0"], timeout=120)
    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert "launch ok" in output
    assert "http assets ok: 13/13" in output
    assert "webgl=True" in output
    assert "ready=True" in output
    assert "nodes_ok=9/9" in output
    assert "handlers=7/7" in output
    assert "query_override=(metal,cool)" in output
    assert "errors=0" in output
    assert "error-state: body=error panel_visible=True" in output
    assert "WebGL" in output

    # Reference solution matches the brief's functional surface.
    index_html = (PACKAGE_ROOT / "solution/index.html").read_text(encoding="utf-8")
    for needle in (
        'id="scene-canvas"',
        'id="loading"',
        'id="error-panel"',
        'id="status"',
        'id="reset-view"',
        'data-material="matte"',
        'data-material="metal"',
        'data-material="walnut"',
        'data-color="warm"',
        'data-color="neutral"',
        'data-color="cool"',
        'aria-live="polite"',
        'role="alert"',
        "#03803",
        "HALO 01",
    ):
        assert needle in index_html, f"index.html missing {needle}"
    assert (PACKAGE_ROOT / "solution/standalone.html").stat().st_size > 500_000


# ---------------------------------------------------------------------------
# Acceptance criterion 3
# ---------------------------------------------------------------------------


def test_acceptance_3_rubric_binary_visual_functional_quantitative():
    module = _load_check_deliverable()
    detail = module.check_rubric()
    assert "criteria=18" in detail
    assert "visual=5" in detail
    assert "functional=9" in detail
    assert "quantitative=4" in detail
    assert "thresholds=2000ms/30fps/5%" in detail

    rubric = (PACKAGE_ROOT / "rubric/rubric.md").read_text(encoding="utf-8")
    tables = module.parse_markdown_tables(rubric)
    rows = []
    for table in tables:
        if len(table[0]) >= 5 and "维度" in table[0] and "达标条件" in table[0]:
            rows.extend(table[1:])
    assert len(rows) == 18
    assert {row[0] for row in rows} == {"视觉", "功能", "定量"}
    assert all(row[4].replace(" ", "") == "是/否" for row in rows)
    quantitative = " ".join(" ".join(row) for row in rows if row[0] == "定量")
    for token in ("2000", "30", "5%", "中位数", "P95", "错误率", "冷加载", "60 秒", "requestAnimationFrame"):
        assert token in quantitative, f"quantitative rubric missing {token}"
    # Every criterion has a concrete judgment method, not a subjective adjective only.
    for row in rows:
        assert len(row[2]) >= 10 and len(row[3]) >= 10, row


# ---------------------------------------------------------------------------
# Acceptance criterion 4
# ---------------------------------------------------------------------------


def test_acceptance_4_asset_license_covers_source_rewrite_training():
    module = _load_check_deliverable()
    detail = module.check_license()
    assert "assets=3" in detail
    assert "rewrite/train=yes/yes" in detail
    license_text = (PACKAGE_ROOT / "assets/LICENSE.assets.md").read_text(encoding="utf-8")
    for asset in ("reference.png", "product-model.glb", "texture-diffuse.png"):
        assert f"`{asset}`" in license_text
    assert license_text.count("CC0-1.0") >= 3
    assert license_text.count("| 是 | 是 |") >= 3
    assert "AI 模型训练" in license_text and "改写" in license_text
    manifest = json.loads((PACKAGE_ROOT / "manifest.json").read_text(encoding="utf-8"))
    for asset in ("reference.png", "product-model.glb", "texture-diffuse.png"):
        digest = hashlib.sha256((PACKAGE_ROOT / "assets" / asset).read_bytes()).hexdigest()
        assert digest == manifest["assets"][asset]["sha256"]
    vendor_license = (PACKAGE_ROOT / "solution/vendor/LICENSE.three.txt").read_text(encoding="utf-8")
    assert "MIT License" in vendor_license

    check = _run([sys.executable, str(SCRIPTS / "build_assets.py"), "--check"])
    assert check.returncode == 0, check.stdout + check.stderr
    for asset in ("reference.png", "product-model.glb", "texture-diffuse.png"):
        assert f"ok: {asset}" in check.stdout


# ---------------------------------------------------------------------------
# Acceptance criterion 5
# ---------------------------------------------------------------------------


def test_acceptance_5_scenario_type_and_uniqueness():
    module = _load_check_deliverable()
    detail = module.check_identity_and_config()
    assert "topic=#03803" in detail
    assert "slug=halo-01-desk-lamp" in detail
    assert "external_refs=0" in detail
    assert "collision_markers=0" in detail

    manifest = json.loads((PACKAGE_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["scenario"] == "产品展示"
    assert manifest["task_type"] == "Visual Coding 3D 场景"
    assert manifest["difficulty"] == "中等"
    assert manifest["product"] == "HALO 01"
    assert manifest["order_id"] == "12814"
    assert manifest["topic_id"] == "#03803"

    # Identity is present across all four parts, and no sibling-order markers leak in.
    for rel in (
        "README.md",
        "requirements/brief.md",
        "rubric/rubric.md",
        "assets/LICENSE.assets.md",
        "solution/index.html",
        "solution/README.build.md",
    ):
        text = (PACKAGE_ROOT / rel).read_text(encoding="utf-8")
        assert "#03803" in text and "HALO 01" in text
        for marker in ("AURA Mini", "#03797", "order-12808", "订单 12808"):
            assert marker.lower() not in text.lower(), f"{rel} collides with {marker}"
    # Packaged digest is derived from the three independent asset hashes.
    combined = "".join(
        manifest["assets"][name]["sha256"]
        for name in ("reference.png", "product-model.glb", "texture-diffuse.png")
    )
    assert hashlib.sha256(combined.encode()).hexdigest() == manifest["packaged_asset_digest"]


# ---------------------------------------------------------------------------
# Supporting tests (configuration carrier, offline bundle, logic, runtime)
# ---------------------------------------------------------------------------


def test_config_is_single_source_and_rollback_documented():
    module = _load_check_deliverable()
    cfg = module._config_numbers()
    assert cfg["firstFrameMedianMsMax"] == 2000
    assert cfg["fpsP95Min"] == 30
    assert cfg["errorRateMax"] == 0.05
    assert cfg["compact"] == 768 and cfg["narrow"] == 480
    assert cfg["timeoutMs"] == 15000
    assert cfg["coldLoadSamples"] == 5 and cfg["fpsSampleSeconds"] == 60
    assert cfg["minDistance"] == 2.2 and cfg["maxDistance"] == 6.2

    main_js = (PACKAGE_ROOT / "solution/main.js").read_text(encoding="utf-8")
    assert "CONFIG.materials" in main_js and "CONFIG.colors" in main_js
    assert "CONFIG.metrics" in main_js and "CONFIG.breakpoints" in main_js
    assert "2000" not in main_js and "0.05" not in main_js
    assert "product-model.glb" not in main_js and "texture-diffuse.png" not in main_js
    build_readme = (PACKAGE_ROOT / "solution/README.build.md").read_text(encoding="utf-8")
    for rollback in ("matte", "warm", "2000", "30", "0.05", "DEFAULTS_ROLLBACK", "?material="):
        assert rollback in build_readme
    config_js = (PACKAGE_ROOT / "solution/config.js").read_text(encoding="utf-8")
    assert "export const DEFAULTS_ROLLBACK" in config_js


def test_standalone_bundle_self_contained():
    path = PACKAGE_ROOT / "solution/standalone.html"
    standalone = path.read_text(encoding="utf-8")
    assert path.stat().st_size > 500_000
    assert '<script type="module">' in standalone
    assert '<link rel="stylesheet"' not in standalone
    assert 'src="./main.js"' not in standalone
    assert "importmap" not in standalone
    assert "data:image/png;base64," in standalone
    assert "data:application/octet-stream;base64," in standalone
    assert "HALO 01" in standalone
    assert 'src="http' not in standalone and 'href="http' not in standalone


def test_assets_reproducible_from_fixed_seed():
    check = _run([sys.executable, str(SCRIPTS / "build_assets.py"), "--check"])
    assert check.returncode == 0, check.stdout + check.stderr
    lines = [line for line in check.stdout.splitlines() if line.startswith("ok: ")]
    assert len(lines) == 3
    manifest = json.loads((PACKAGE_ROOT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 3803
    assert manifest["generator"] == "scripts/build_assets.py"


def test_node_logic_suite_passes():
    node = _node()
    if node is None:
        pytest.skip("node is not installed")
    completed = _run([node, "--test", str(SCRIPTS / "check_logic.mjs")], cwd=PACKAGE_ROOT)
    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert "pass 9" in output
    assert "fail 0" in output


def test_webgl_unavailable_shows_error_state_via_headless_probe():
    node = _node()
    if node is None:
        pytest.skip("node is not installed")
    spec = importlib.util.spec_from_file_location(
        "product_showcase_check_launch", SCRIPTS / "check_launch.py"
    )
    launch_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launch_module)
    with launch_module.StaticServer(0) as server:
        completed = _run(
            [
                node,
                str(SCRIPTS / "headless_probe.mjs"),
                "--base-url",
                f"http://127.0.0.1:{server.port}",
                "--no-webgl",
                "--timeout-ms",
                "8000",
            ]
        )
        line = next(
            (item for item in completed.stdout.splitlines() if item.startswith("PROBE_RESULT ")),
            None,
        )
        assert line is not None, completed.stdout + completed.stderr
        result = json.loads(line[len("PROBE_RESULT ") :])
        assert result["ok"] is True, result["failures"]
        state = result["state"]
        assert state["failed"] is True and state["webgl"] is False
        assert state["ui"]["bodyState"] == "error"
        assert state["ui"]["errorPanelVisible"] is True
        assert state["ui"]["loadingHidden"] is True
        assert "WebGL" in state["ui"]["errorMessage"]
