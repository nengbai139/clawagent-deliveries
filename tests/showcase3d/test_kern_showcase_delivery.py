"""Order 12811 · B1 Visual Coding 3D 场景（产品展示·中等·#03800）交付验收测试。

每条验收标准（TASK.md 1–5）至少有一个直接断言它的测试：
  1 四部分齐全           -> test_four_parts_exist_in_one_directory / test_readme_indexes_all_four_parts /
                            test_brief_has_two_evolution_rounds_and_edge_constraints
  2 干净环境可启动可交付 -> test_reference_solution_serves_in_clean_copied_environment /
                            test_solution_has_no_build_step_or_cdn_dependency /
                            test_standalone_is_self_contained_and_index_redirects_file_protocol /
                            test_solution_interaction_contract_matches_brief /
                            test_standalone_smoke_runs_under_stub_dom /
                            test_verify_delivery_script_reports_eight_passes /
                            test_verify_all_zero_install_script_runs_without_pip
  3 rubric 三维是/否     -> test_rubric_has_visual_functional_quantitative_yes_no_rows /
                            test_rubric_quantitative_thresholds_match_config_and_protocol /
                            test_performance_protocol_pure_functions_via_node /
                            test_config_single_source_scanner_passes_and_has_no_hardcoded_thresholds
  4 素材来源与授权       -> test_license_table_covers_every_asset_with_rewrite_and_training_allowed /
                            test_assets_are_reproducible_from_script / test_glb_structure_has_expected_nodes_materials_and_texture_coords
  5 场景题型且不重复     -> test_scenario_metadata_matches_order_and_is_unique_in_repo
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import zlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE = REPO_ROOT / "product-showcase-3d"
SOLUTION = PACKAGE / "solution"
ASSETS = PACKAGE / "assets"
SCRIPTS = PACKAGE / "scripts"
DOCS_ORDER = REPO_ROOT / "docs" / "orders" / "12811.md"
DOCUMENTED_PORT = 8138

ASSET_FILES = [
    "reference.png",
    "model.glb",
    "textures/ceramic-mist.png",
    "textures/walnut-grain.png",
    "textures/brushed-steel.png",
]
EMBED_FILES = [
    ("model.glb", "model/gltf-binary"),
    ("textures/ceramic-mist.png", "image/png"),
    ("textures/walnut-grain.png", "image/png"),
    ("textures/brushed-steel.png", "image/png"),
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pick_port() -> int:
    """Prefer the documented port 8138 when free, otherwise an ephemeral port."""
    for candidate in (DOCUMENTED_PORT, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", candidate))
                return sock.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("no free TCP port")


def _wait_for_server(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    response.read()
                    return
        except Exception as error:  # noqa: BLE001
            last_error = error
        time.sleep(0.1)
    raise AssertionError(f"server did not become ready at {url}: {last_error}")


def _node_bin() -> str | None:
    return shutil.which("node")


def _config_tunables() -> dict[str, str]:
    source = (SOLUTION / "config.js").read_text(encoding="utf-8")
    patterns = {
        "compactBreakpointPx": r"compactBreakpointPx:\s*([0-9.]+)",
        "rotateLatencyMedianBudgetMs": r"rotateLatencyMedianBudgetMs:\s*([0-9.]+)",
        "frameP95BudgetMs": r"frameP95BudgetMs:\s*([0-9.]+)",
        "errorRateBudget": r"errorRateBudget:\s*([0-9.]+)",
        "frameSampleCount": r"frameSampleCount:\s*([0-9.]+)",
        "p95Rank": r"p95Rank:\s*([0-9.]+)",
        "dragSampleCount": r"dragSampleCount:\s*([0-9.]+)",
        "maxFrameIntervalMs": r"maxFrameIntervalMs:\s*([0-9.]+)",
        "wrapAtDeg": r"wrapAtDeg:\s*([0-9.]+)",
        "baseDistance": r"baseDistance:\s*([0-9.]+)",
        "minDistance": r"minDistance:\s*([0-9.]+)",
        "maxDistance": r"maxDistance:\s*([0-9.]+)",
        "zoomMin": r"zoom:\s*\{[^}]*?min:\s*([0-9.]+)",
        "zoomMax": r"zoom:\s*\{[^}]*?max:\s*([0-9.]+)",
        "grindMin": r"grind:\s*\{[^}]*?min:\s*([0-9.]+)",
        "grindMax": r"grind:\s*\{[^}]*?max:\s*([0-9.]+)",
    }
    found = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, source, flags=re.S)
        assert match, f"config.js missing tunable {key}"
        found[key] = match.group(1)
    return found


def _rubric_rows() -> list[dict]:
    text = (PACKAGE / "rubric" / "rubric.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 5 and cells[0] in ("视觉", "功能", "定量") and re.fullmatch(r"[VFQ]\d+", cells[1]):
            rows.append({"dimension": cells[0], "id": cells[1], "criterion": cells[2], "method": cells[3], "check": cells[-1]})
    return rows


# ---------------------------------------------------------------------------
# 标准 1：四部分齐全、放一个目录
# ---------------------------------------------------------------------------


def test_four_parts_exist_in_one_directory():
    required = [
        "README.md",
        "meta.json",
        "requirements/brief.md",
        "assets/reference.png",
        "assets/model.glb",
        "assets/LICENSE.assets.md",
        "assets/textures/ceramic-mist.png",
        "assets/textures/walnut-grain.png",
        "assets/textures/brushed-steel.png",
        "solution/index.html",
        "solution/styles.css",
        "solution/config.js",
        "solution/logic.js",
        "solution/main.js",
        "solution/standalone.html",
        "solution/README.build.md",
        "solution/vendor/three.module.min.js",
        "solution/vendor/addons/loaders/GLTFLoader.js",
        "solution/vendor/addons/utils/BufferGeometryUtils.js",
        "rubric/rubric.md",
    ]
    missing = [rel for rel in required if not (PACKAGE / rel).is_file()]
    assert not missing, f"missing files: {missing}"
    for part in ("requirements", "assets", "solution", "rubric"):
        assert (PACKAGE / part).is_dir(), f"missing part directory: {part}"
    assert not (PACKAGE / "TASK.md").exists()
    # 四部分都在同一个 product-showcase-3d/ 目录下：仓库里没有其它同名题目目录
    other_packages = [
        path
        for path in REPO_ROOT.rglob("product-showcase-3d")
        if path.is_dir()
        and path.resolve() != PACKAGE.resolve()
        and not any(part in {".git", ".venv", ".v", "node_modules"} for part in path.parts)
    ]
    assert other_packages == []


def test_readme_indexes_all_four_parts():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    for link in ("requirements/brief.md", "assets/", "solution/", "rubric/rubric.md", "LICENSE.assets.md"):
        assert link in readme, f"README.md missing index link: {link}"
    assert f"python3 -m http.server {DOCUMENTED_PORT}" in readme
    assert f"http://127.0.0.1:{DOCUMENTED_PORT}/solution/index.html" in readme
    assert "#03800" in readme and "12811" in readme


def test_brief_has_two_evolution_rounds_and_edge_constraints():
    brief = (PACKAGE / "requirements" / "brief.md").read_text(encoding="utf-8")
    assert "原始需求" in brief
    assert "第 1 轮" in brief and "第 2 轮" in brief
    r1 = sorted(set(re.findall(r"R1\.\d+", brief)))
    r2 = sorted(set(re.findall(r"R2\.\d+", brief)))
    assert len(r1) >= 5 and len(r2) >= 5, f"markers too few: {r1} {r2}"
    for token in ("KERN 01", "#03800", "0°", "359°", "10 秒", "0.5", "2.0", "720", "prefers-reduced-motion"):
        assert token in brief, f"brief missing: {token}"


# ---------------------------------------------------------------------------
# 标准 2：干净环境可启动、与需求逐条对应、可交付
# ---------------------------------------------------------------------------


def test_reference_solution_serves_in_clean_copied_environment(tmp_path: Path):
    clean = tmp_path / "product-showcase-3d"
    shutil.copytree(
        PACKAGE,
        clean,
        ignore=shutil.ignore_patterns("__pycache__", "node_modules", ".pytest_cache"),
    )
    assert not (clean / "node_modules").exists()
    port = _pick_port()
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "http.server",
            str(port),
            "--bind",
            "127.0.0.1",
            "--directory",
            str(clean),
        ],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_for_server(base + "/solution/index.html")
        resources = [
            "solution/index.html",
            "solution/styles.css",
            "solution/main.js",
            "solution/config.js",
            "solution/logic.js",
            "solution/standalone.html",
            "solution/vendor/three.module.min.js",
            "solution/vendor/addons/loaders/GLTFLoader.js",
            "solution/vendor/addons/utils/BufferGeometryUtils.js",
            "assets/model.glb",
            "assets/reference.png",
            "assets/textures/ceramic-mist.png",
            "assets/textures/walnut-grain.png",
            "assets/textures/brushed-steel.png",
        ]
        for rel in resources:
            with urllib.request.urlopen(f"{base}/{rel}", timeout=10) as response:
                body = response.read()
                assert response.status == 200, rel
                assert len(body) > 0, rel
        with urllib.request.urlopen(base + "/solution/index.html", timeout=10) as response:
            html = response.read().decode("utf-8")
        assert "./main.js" in html
        assert "./vendor/three.module.min.js" in html
        assert "http://" not in html and "https://" not in html
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=10)


def test_solution_has_no_build_step_or_cdn_dependency():
    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    assert '"three": "./vendor/three.module.min.js"' in index_html
    for rel in ("index.html", "styles.css", "config.js", "logic.js", "main.js"):
        source = (SOLUTION / rel).read_text(encoding="utf-8")
        assert "http://" not in source and "https://" not in source, f"{rel} references external URL"
    standalone = (SOLUTION / "standalone.html").read_text(encoding="utf-8")
    assert re.search(r"<script[^>]*\ssrc=", standalone) is None
    assert re.search(r"<link[^>]*\shref=", standalone) is None
    package_json = json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))
    assert "dependencies" not in package_json and "devDependencies" not in package_json
    vendor = (SOLUTION / "vendor" / "three.module.min.js").read_text(encoding="utf-8")
    assert 'const t="160"' in vendor
    license_text = (SOLUTION / "vendor" / "THREE.LICENSE.txt").read_text(encoding="utf-8")
    assert "MIT License" in license_text and "three.js authors" in license_text


def test_standalone_is_self_contained_and_index_redirects_file_protocol():
    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    assert "window.location.protocol === 'file:'" in index_html
    assert "window.location.replace('./standalone.html')" in index_html

    standalone = (SOLUTION / "standalone.html").read_text(encoding="utf-8")
    assert "window.__SHOWCASE_EMBEDDED__" in standalone
    assert 'type="module"' not in standalone
    assert 'type="importmap"' not in standalone
    assert len(standalone.encode("utf-8")) > 700_000

    found = {}
    pattern = re.compile(r"\s*['\"]([^'\"]+)['\"]:\s*'(data:[^;]+;base64,[A-Za-z0-9+/=]+)'")
    for rel, data_url in pattern.findall(standalone):
        header, b64 = data_url.split(";base64,", 1)
        assert header.startswith("data:")
        found[rel] = base64.b64decode(b64)
    for rel, _mime in EMBED_FILES:
        assert rel in found, f"standalone missing embedded {rel}"
        assert found[rel] == (ASSETS / rel).read_bytes(), f"embedded {rel} differs from assets/{rel}"


def test_solution_interaction_contract_matches_brief():
    main_js = (SOLUTION / "main.js").read_text(encoding="utf-8")
    for snippet in (
        "function rotateProduct(",
        "function zoomProduct(",
        "async function switchMaterial(",
        "materialAfterTextureError(",
        "window.__showcase" if "window.__showcase" in main_js else "globalThis.__showcase",
        "pointerdown",
        "pointermove",
        "onWheel",
        "onKeyDown",
        "isCompactLayout(",
        "shouldDisableAutoRotate(",
        "dialNode.rotation.z",
        "consoleErrors",
    ):
        assert snippet in main_js, f"main.js missing: {snippet}"
    for slot in ("'body'", "'accent'", "'metal'"):
        assert slot in main_js
    for exported in ("rotateProduct,", "zoomProduct,", "switchMaterial,", "snapshot,", "state: getState"):
        assert exported in main_js

    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    for markup in (
        'id="showcase-canvas"',
        'id="material-buttons"',
        'id="grind-slider"',
        'id="auto-rotate-toggle"',
        'aria-live="polite"',
        'aria-pressed="true"',
        'role="img"',
        'tabindex="0"',
    ):
        assert markup in index_html, f"index.html missing: {markup}"

    css = (SOLUTION / "styles.css").read_text(encoding="utf-8")
    assert ":focus-visible" in css and "2px solid" in css
    assert "body.is-compact" in css
    assert "body.reduced-motion" in css
    assert re.search(r"(?<![0-9])720(?![0-9])", css) is None

    tunables = _config_tunables()
    assert float(tunables["zoomMin"]) == 0.5
    assert float(tunables["zoomMax"]) == 2.0
    assert float(tunables["wrapAtDeg"]) == 360.0
    assert abs(float(tunables["baseDistance"]) / float(tunables["zoomMax"]) - float(tunables["minDistance"])) < 1e-9
    assert abs(float(tunables["baseDistance"]) / float(tunables["zoomMin"]) - float(tunables["maxDistance"])) < 1e-9


def test_standalone_smoke_runs_under_stub_dom():
    node = _node_bin()
    if node is None:
        pytest.skip("node is not installed in this environment")
    proc = subprocess.run(
        [node, "scripts/smoke_standalone.mjs"],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "standalone smoke OK" in proc.stdout
    assert "晨雾白" in proc.stdout and "胡桃木" in proc.stdout and "拉丝钢" in proc.stdout


def test_verify_delivery_script_reports_eight_passes():
    port = _pick_port()
    proc = subprocess.run(
        [sys.executable, "scripts/verify_delivery.py", "--port", str(port)],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    lines = proc.stdout.strip().splitlines()
    pass_lines = [line for line in lines if re.match(r"^\[\d/8\] PASS ", line)]
    assert len(pass_lines) == 8, proc.stdout
    assert not any(" FAIL " in line for line in lines), proc.stdout
    assert f"RESULT: 8/8 assertions passed" in proc.stdout


def test_verify_all_zero_install_script_runs_without_pip():
    script = SCRIPTS / "verify_all.sh"
    assert script.is_file(), "scripts/verify_all.sh missing"
    source = script.read_text(encoding="utf-8")
    assert re.search(r"^\s*(pip|npm)\s", source, flags=re.M) is None
    port = _pick_port()
    proc = subprocess.run(
        ["sh", "scripts/verify_all.sh", "--port", str(port)],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "RESULT: 8/8 assertions passed" in proc.stdout
    assert "OK: config is single source of truth" in proc.stdout
    assert "ℹ pass 12" in proc.stdout and "ℹ fail 0" in proc.stdout
    assert "standalone smoke OK" in proc.stdout
    assert "ALL ZERO-INSTALL CHECKS PASSED" in proc.stdout


# ---------------------------------------------------------------------------
# 标准 3：rubric 视觉 / 功能 / 定量 均有可判定（是/否）
# ---------------------------------------------------------------------------


def test_rubric_has_visual_functional_quantitative_yes_no_rows():
    rows = _rubric_rows()
    by_dim = {"视觉": [], "功能": [], "定量": []}
    for row in rows:
        by_dim[row["dimension"]].append(row)
    assert [r["id"] for r in by_dim["视觉"]] == ["V1", "V2", "V3", "V4", "V5"]
    assert [r["id"] for r in by_dim["功能"]] == ["F1", "F2", "F3", "F4", "F5", "F6"]
    assert [r["id"] for r in by_dim["定量"]] == ["Q1", "Q2", "Q3"]
    for row in rows:
        assert "□ 是" in row["check"] and "□ 否" in row["check"], row["id"]
        assert row["criterion"] and row["method"], row["id"]
    rubric = (PACKAGE / "rubric" / "rubric.md").read_text(encoding="utf-8")
    assert "全部为「是」⇒ 本题通过" in rubric
    assert "window.__showcase.snapshot()" in rubric


def test_rubric_quantitative_thresholds_match_config_and_protocol():
    rubric = (PACKAGE / "rubric" / "rubric.md").read_text(encoding="utf-8")
    tunables = _config_tunables()
    for key in (
        "rotateLatencyMedianBudgetMs",
        "frameP95BudgetMs",
        "errorRateBudget",
        "frameSampleCount",
        "p95Rank",
        "dragSampleCount",
        "maxFrameIntervalMs",
    ):
        assert tunables[key] in rubric, f"rubric missing {key}={tunables[key]}"
    for phrase in ("3 次", "中位数", "10 秒", "控制台异常", "异常帧"):
        assert phrase in rubric, f"rubric missing protocol phrase: {phrase}"
    assert "0.5" in rubric and "2.0" in rubric and "720" in rubric


def test_performance_protocol_pure_functions_via_node():
    node = _node_bin()
    if node is None:
        pytest.skip("node is not installed in this environment")
    proc = subprocess.run(
        [node, "--test", "scripts/test_logic.mjs"],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    output = proc.stdout + proc.stderr
    match = re.search(r"ℹ pass (\d+)", output)
    fail = re.search(r"ℹ fail (\d+)", output)
    assert match and int(match.group(1)) >= 12, output
    assert fail and int(fail.group(1)) == 0, output


def test_config_single_source_scanner_passes_and_has_no_hardcoded_thresholds():
    proc = subprocess.run(
        [sys.executable, "scripts/check_config_single_source.py"],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.count("outside [0.0, 1.0, 2.0]: []") == 2, proc.stdout
    assert "solution/main.js imports './config.js': yes" in proc.stdout
    assert "hardcoded 720: no" in proc.stdout
    assert "OK: config is single source of truth" in proc.stdout


# ---------------------------------------------------------------------------
# 标准 4：素材来源与授权（覆盖训练并允许改写）
# ---------------------------------------------------------------------------


def test_license_table_covers_every_asset_with_rewrite_and_training_allowed():
    text = (ASSETS / "LICENSE.assets.md").read_text(encoding="utf-8")
    for rel in ASSET_FILES:
        name = rel.split("/")[-1]
        lines = [line for line in text.splitlines() if line.strip().startswith("|") and name in line]
        assert lines, f"license table missing {rel}"
        line = lines[0]
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        assert any("build_assets.py" in cell or "自建" in cell for cell in cells), rel
        assert "CC0-1.0" in line, rel
        assert sum(1 for cell in cells if cell == "是") >= 3, rel
        assert _sha256(ASSETS / rel) in line, rel
    assert "three.js" in text.lower() and "MIT" in text and "THREE.LICENSE.txt" in text
    assert (SOLUTION / "vendor" / "THREE.LICENSE.txt").is_file()
    assert "AI 模型训练与评测" in text and "改写" in text


def test_assets_are_reproducible_from_script(tmp_path: Path):
    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    for out_dir in (out_a, out_b):
        proc = subprocess.run(
            [sys.executable, "scripts/build_assets.py", "--out", str(out_dir)],
            cwd=PACKAGE,
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stderr
    for rel in ASSET_FILES:
        a = (out_a / rel).read_bytes()
        b = (out_b / rel).read_bytes()
        committed = (ASSETS / rel).read_bytes()
        assert a == b, f"{rel}: rebuilds differ"
        assert a == committed, f"{rel}: committed asset differs from rebuild"
    assert len({_sha256(ASSETS / rel) for rel in ASSET_FILES[2:]}) == 3


def test_glb_structure_has_expected_nodes_materials_and_texture_coords():
    raw = (ASSETS / "model.glb").read_bytes()
    magic, version, total = struct.unpack("<III", raw[:12])
    assert magic == 0x46546C67 and version == 2 and total == len(raw)
    json_len, json_type = struct.unpack("<II", raw[12:20])
    assert json_type == 0x4E4F534A
    gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    bin_start = 20 + json_len
    bin_len, bin_type = struct.unpack("<II", raw[bin_start : bin_start + 8])
    assert bin_type == 0x004E4942
    assert bin_len == gltf["buffers"][0]["byteLength"]

    node_names = [node.get("name") for node in gltf["nodes"]]
    assert node_names == ["Base", "GripRing", "Body", "Collar", "Hopper", "Lid", "Dial", "CrankArm", "CrankKnob"]
    assert [material.get("name") for material in gltf["materials"]] == ["body", "accent", "metal"]
    assert len(gltf["meshes"]) == 9
    for mesh in gltf["meshes"]:
        for primitive in mesh["primitives"]:
            attrs = primitive["attributes"]
            assert {"POSITION", "NORMAL", "TEXCOORD_0"}.issubset(attrs)
            assert "indices" in primitive
            pos = gltf["accessors"][attrs["POSITION"]]
            assert "min" in pos and "max" in pos

    # PNG 尺寸与格式
    def png_size(path: Path):
        data = path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height, depth, color = struct.unpack(">IIBB", data[16:26])
        return width, height, depth, color

    assert png_size(ASSETS / "reference.png") == (960, 540, 8, 2)
    for rel in ASSET_FILES[2:]:
        assert png_size(ASSETS / rel) == (256, 256, 8, 2)
    # PNG 可解压为合法像素流
    ref = (ASSETS / "reference.png").read_bytes()
    pos = 8
    idat = bytearray()
    while pos < len(ref):
        length = struct.unpack(">I", ref[pos : pos + 4])[0]
        tag = ref[pos + 4 : pos + 8]
        data = ref[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IDAT":
            idat.extend(data)
    assert len(zlib.decompress(bytes(idat))) == 540 * (1 + 960 * 3)


# ---------------------------------------------------------------------------
# 标准 5：指定场景与题型、不与其他单重复
# ---------------------------------------------------------------------------


def test_scenario_metadata_matches_order_and_is_unique_in_repo():
    meta = json.loads((PACKAGE / "meta.json").read_text(encoding="utf-8"))
    assert meta["order"] == 12811
    assert meta["item_code"] == "#03800"
    assert meta["scene"] == "产品展示"
    assert meta["task_type"] == "Visual Coding 3D 场景"
    assert meta["difficulty"] == "中等"
    assert meta["slug"] == "product-showcase-3d"
    assert "KERN 01" in meta["product"]
    assert meta["fictional_data"] is True
    assert meta["license"] == "CC0-1.0"
    assert meta["documented_port"] == DOCUMENTED_PORT
    for rel, digest in meta["assets"].items():
        assert _sha256(ASSETS / rel) == digest, rel

    # 仓库内没有其它题目包使用同一题号 / slug / 产品
    for meta_path in REPO_ROOT.rglob("meta.json"):
        if meta_path.resolve() == (PACKAGE / "meta.json").resolve():
            continue
        if any(part in {".git", ".venv", ".v", "node_modules", ".pytest_cache"} for part in meta_path.parts):
            continue
        other = json.loads(meta_path.read_text(encoding="utf-8"))
        assert other.get("item_code") != "#03800"
        assert other.get("slug") != "product-showcase-3d"
        assert "KERN 01" not in str(other.get("product", ""))

    docs_dir = REPO_ROOT / "docs" / "orders"
    if docs_dir.is_dir():
        for doc in docs_dir.glob("*.md"):
            if doc.name == "12811.md":
                continue
            text = doc.read_text(encoding="utf-8")
            assert "#03800" not in text and "KERN 01" not in text, doc.name

    # brief 明确声明本单场景与题型
    brief = (PACKAGE / "requirements" / "brief.md").read_text(encoding="utf-8")
    assert "产品展示" in brief and "Visual Coding 3D 场景" in brief and "中等" in brief


# ---------------------------------------------------------------------------
# 交付文档：README（docs/orders/12811.md）
# ---------------------------------------------------------------------------


def test_order_doc_covers_acceptance_mapping_and_rollback():
    assert DOCS_ORDER.is_file(), "docs/orders/12811.md missing"
    doc = DOCS_ORDER.read_text(encoding="utf-8")
    assert str(DOCUMENTED_PORT) in doc
    assert f"http://127.0.0.1:{DOCUMENTED_PORT}/solution/index.html" in doc
    assert "git checkout order-12811 -- product-showcase-3d/solution/config.js" in doc
    for marker in ("标准 1", "标准 2", "标准 3", "标准 4", "标准 5"):
        assert marker in doc, f"order doc missing acceptance mapping: {marker}"
    for test_name in (
        "tests/showcase3d/test_kern_showcase_delivery.py::test_four_parts_exist_in_one_directory",
        "tests/showcase3d/test_kern_showcase_delivery.py::test_reference_solution_serves_in_clean_copied_environment",
        "tests/showcase3d/test_kern_showcase_delivery.py::test_rubric_has_visual_functional_quantitative_yes_no_rows",
        "tests/showcase3d/test_kern_showcase_delivery.py::test_license_table_covers_every_asset_with_rewrite_and_training_allowed",
        "tests/showcase3d/test_kern_showcase_delivery.py::test_scenario_metadata_matches_order_and_is_unique_in_repo",
    ):
        assert test_name in doc, f"order doc missing test reference: {test_name}"
    assert "python3 scripts/verify_delivery.py" in doc or "cd product-showcase-3d" in doc
    assert "产品展示" in doc and "#03800" in doc and "12811" in doc
