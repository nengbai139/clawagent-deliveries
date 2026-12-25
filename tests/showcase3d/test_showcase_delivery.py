"""Order 12808 · B1 Visual Coding 3D 场景（产品展示·中等·#03797）交付验收测试。

每条验收标准（TASK.md 1–5）至少有一个直接断言它的测试：
  1 四部分齐全           -> test_four_parts_exist_in_one_directory / test_readme_indexes_all_four_parts
  2 干净环境可启动可交付 -> test_reference_solution_serves_in_clean_copied_environment
  3 rubric 三维是/否     -> test_rubric_has_visual_functional_quantitative_yes_no_rows
  4 素材来源与授权       -> test_license_table_covers_every_asset_with_rewrite_and_training_allowed
  5 场景题型且不重复     -> test_scenario_metadata_matches_order_and_is_unique_in_repo
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE = REPO_ROOT / "product-showcase-3d"
SOLUTION = PACKAGE / "solution"
ASSETS = PACKAGE / "assets"
SCRIPTS = PACKAGE / "scripts"
DOCS_ORDER = REPO_ROOT / "docs" / "orders" / "12808.md"


def _load_verify_module():
    spec = importlib.util.spec_from_file_location("verify_delivery_12808", SCRIPTS / "verify_delivery.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pick_port() -> int:
    """Prefer the documented port 8137 when free, otherwise an ephemeral port."""
    for candidate in (8137, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", candidate))
                return sock.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("no free TCP port")


def _wait_for_server(base: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/solution/index.html", timeout=2) as response:
                if response.status == 200:
                    response.read()
                    return
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            time.sleep(0.1)
    raise AssertionError(f"static server did not become ready: {last_error}")


def _table_rows(markdown: str) -> list[list[str]]:
    rows = []
    for line in markdown.splitlines():
        if not line.startswith("|") or set(line.replace("|", "").strip()) <= {"-", ":", " "}:
            continue
        rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


# ---------------------------------------------------------------------------
# 验收标准 1：四部分齐全，放一个目录/仓库
# ---------------------------------------------------------------------------


def test_four_parts_exist_in_one_directory():
    parts = {
        "原始需求": PACKAGE / "requirements/brief.md",
        "输入素材": ASSETS,
        "参考成品": SOLUTION,
        "验收 rubric": PACKAGE / "rubric/rubric.md",
    }
    for name, path in parts.items():
        assert path.exists(), f"{name} missing at {path}"
        assert PACKAGE in path.resolve().parents or path.resolve() == PACKAGE, f"{name} not under product-showcase-3d/"

    required = [
        PACKAGE / "README.md",
        PACKAGE / "meta.json",
        PACKAGE / "requirements/brief.md",
        ASSETS / "product.glb",
        ASSETS / "reference.png",
        ASSETS / "LICENSE.assets.md",
        ASSETS / "textures/ceramic.png",
        ASSETS / "textures/brushed-metal.png",
        ASSETS / "textures/terrazzo.png",
        SOLUTION / "index.html",
        SOLUTION / "main.js",
        SOLUTION / "logic.js",
        SOLUTION / "config.js",
        SOLUTION / "style.css",
        SOLUTION / "standalone.html",
        SOLUTION / "README.build.md",
        PACKAGE / "rubric/rubric.md",
        SCRIPTS / "verify_delivery.py",
        SCRIPTS / "build_assets.py",
    ]
    missing = [str(p.relative_to(REPO_ROOT)) for p in required if not p.is_file()]
    assert not missing, f"missing deliverables: {missing}"


def test_readme_indexes_all_four_parts():
    readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
    for rel in ("requirements/brief.md", "assets/", "solution/", "rubric/rubric.md"):
        assert rel in readme, f"package README missing four-part index entry {rel}"
    for rel in ("docs/orders/12808.md", "#12808"):
        assert rel in (REPO_ROOT / "README.md").read_text(encoding="utf-8"), f"root README index missing {rel}"
    assert DOCS_ORDER.is_file(), "docs/orders/12808.md missing"


def test_brief_has_two_evolution_rounds_and_edge_constraints():
    brief = (PACKAGE / "requirements/brief.md").read_text(encoding="utf-8")
    for marker in (
        "第 1 轮",
        "第 2 轮",
        "产品展示",
        "Visual Coding 3D 场景",
        "中等",
        "#03797",
        "拖拽旋转",
        "滚轮缩放",
        "材质切换",
        "光照开关",
        "边界条件",
        "prefers-reduced-motion",
        "768",
        "50 ms",
        "33.4 ms",
        "1%",
    ):
        assert marker in brief, f"brief.md missing {marker!r}"


# ---------------------------------------------------------------------------
# 验收标准 2：参考成品在干净环境可启动，与原始需求逐条对应，达可交付水准
# ---------------------------------------------------------------------------


def test_reference_solution_serves_in_clean_copied_environment(tmp_path: Path):
    clean = tmp_path / "product-showcase-3d"
    shutil.copytree(PACKAGE, clean, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"))
    port = _pick_port()
    proc = subprocess.Popen(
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
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_for_server(base)
        paths = [
            "/solution/index.html",
            "/solution/style.css",
            "/solution/main.js",
            "/solution/logic.js",
            "/solution/config.js",
            "/solution/standalone.html",
            "/solution/vendor/three.module.min.js",
            "/solution/vendor/addons/controls/OrbitControls.js",
            "/solution/vendor/addons/loaders/GLTFLoader.js",
            "/solution/vendor/addons/utils/BufferGeometryUtils.js",
            "/assets/product.glb",
            "/assets/textures/ceramic.png",
            "/assets/textures/brushed-metal.png",
            "/assets/textures/terrazzo.png",
            "/assets/reference.png",
        ]
        for rel in paths:
            with urllib.request.urlopen(base + rel, timeout=10) as response:
                body = response.read()
                assert response.status == 200, f"GET {rel} -> {response.status}"
                assert len(body) > 0, f"GET {rel} empty"
                if rel.endswith(".js"):
                    assert "javascript" in response.headers.get("Content-Type", ""), rel
        with urllib.request.urlopen(base + "/solution/index.html", timeout=10) as response:
            html = response.read().decode("utf-8")
        assert "AURA Mini" in html and "#03797" in html
        assert 'id="showcase-canvas"' in html
        assert 'id="material-buttons"' in html and 'id="light-toggle"' in html and 'id="status-text"' in html
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)

    # 干净副本中没有构建产物/缓存；手写源码不含外部 URL（无 CDN 依赖）
    for name in ("index.html", "main.js", "logic.js", "config.js", "style.css"):
        text = (clean / "solution" / name).read_text(encoding="utf-8")
        assert not re.search(r"https?://", text), f"solution/{name} contains external URL"
    assert not (clean / "node_modules").exists()


def test_solution_has_no_build_step_or_cdn_dependency():
    build_doc = (SOLUTION / "README.build.md").read_text(encoding="utf-8")
    for marker in (
        "Three.js 0.160.0",
        "python3 -m http.server 8137",
        "npx --yes serve@14",
        "http://127.0.0.1:8137/solution/index.html",
        "solution/standalone.html",
        "无打包、无 npm install、无 CDN",
    ):
        assert marker in build_doc, f"README.build.md missing {marker!r}"

    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    assert '"three": "./vendor/three.module.min.js"' in index_html
    assert '"three/addons/": "./vendor/addons/"' in index_html
    assert (SOLUTION / "vendor/three.module.min.js").stat().st_size > 500_000
    assert "MIT" in (SOLUTION / "vendor/THREE.LICENSE.txt").read_text(encoding="utf-8")

    package_json = json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))
    assert package_json.get("type") == "module"
    assert "dependencies" not in package_json, "package.json must not declare npm dependencies"
    assert "devDependencies" not in package_json


def test_standalone_is_self_contained_and_index_redirects_file_protocol():
    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    assert "window.location.protocol === 'file:'" in index_html
    assert "window.location.replace('./standalone.html')" in index_html

    standalone = (SOLUTION / "standalone.html").read_text(encoding="utf-8")
    assert len(standalone) > 500_000
    assert "window.__SHOWCASE_EMBEDDED__" in standalone
    assert "data:model/gltf-binary;base64," in standalone
    assert standalone.count("data:image/png;base64,") >= 3
    for forbidden in ('<script type="module"', 'type="importmap"', '<script src=', 'rel="stylesheet"'):
        assert forbidden not in standalone, f"standalone.html must not contain {forbidden}"
    assert not re.search(r'(?:src|href)="https?://', standalone)


def test_solution_interaction_contract_matches_brief():
    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    for element_id in (
        "showcase-canvas",
        "loading",
        "material-buttons",
        "light-toggle",
        "reset-view",
        "status-text",
        "telemetry-rotate",
        "telemetry-p95",
        "telemetry-error",
    ):
        assert f'id="{element_id}"' in index_html, f"index.html missing #{element_id}"
    assert 'aria-label="AURA Mini' in index_html
    assert 'aria-live="polite"' in index_html
    assert "拖拽旋转" in index_html and "滚轮缩放" in index_html

    main_js = (SOLUTION / "main.js").read_text(encoding="utf-8")
    for marker in (
        "OrbitControls",
        "GLTFLoader",
        "enableDamping",
        "controls.enablePan",
        "mat.name === 'body'",
        "mat.name === 'accent'",
        "keyLight.visible = state.lightOn",
        "isCompactLayout",
        "shouldDisableAutoRotate",
        "pointerdown",
        "pointermove",
        "requestAnimationFrame",
        "globalThis.__showcase",
        "loader.load(",
        "showFailure(",
    ):
        assert marker in main_js, f"main.js missing {marker!r}"
    assert "from './config.js'" in main_js
    assert not re.search(r"textures/|\.glb['\"]|768|33\.4|0\.01", main_js), "assets/thresholds must come from config.js"

    css = (SOLUTION / "style.css").read_text(encoding="utf-8")
    assert ".is-compact .controls" in css and "flex-direction: column" in css
    assert ":focus-visible" in css
    assert "prefers-reduced-motion: reduce" in css
    assert ".btn[aria-pressed=\"true\"]" in css


# ---------------------------------------------------------------------------
# 验收标准 3：rubric 对视觉、功能、定量结果各有可判定（是/否）达标条件
# ---------------------------------------------------------------------------


def test_rubric_has_visual_functional_quantitative_yes_no_rows():
    rubric = (PACKAGE / "rubric/rubric.md").read_text(encoding="utf-8")
    for heading in ("视觉维度", "功能维度", "定量维度"):
        assert heading in rubric, f"rubric missing section {heading}"
    rows = {"V": [], "F": [], "Q": []}
    for cells in _table_rows(rubric):
        if len(cells) >= 5 and cells[0] in {"视觉", "功能", "定量"}:
            match = re.fullmatch(r"([VFQ])(\d+)", cells[1])
            if not match:
                continue
            prefix, number = match.groups()
            rows[prefix].append(int(number))
            assert cells[2], f"row {cells[1]} missing condition"
            assert cells[3], f"row {cells[1]} missing judgement method"
            assert "□ 是" in cells[4] and "□ 否" in cells[4], f"row {cells[1]} lacks yes/no checkbox"
    assert sorted(rows["V"]) == [1, 2, 3, 4, 5]
    assert sorted(rows["F"]) == [1, 2, 3, 4, 5, 6]
    assert sorted(rows["Q"]) == [1, 2, 3]
    assert "旋转延迟中位数" in rubric and "中位数" in rubric
    assert "升序排列后取**第 95 位**" in rubric
    assert "异常帧 / 总帧" in rubric
    assert "全部为「是」⇒ 本题通过" in rubric


def test_rubric_quantitative_thresholds_match_config_and_protocol():
    rubric = (PACKAGE / "rubric/rubric.md").read_text(encoding="utf-8")
    config = (SOLUTION / "config.js").read_text(encoding="utf-8")

    def config_value(key: str) -> str:
        match = re.search(rf"\b{re.escape(key)}\s*:\s*([0-9]+(?:\.[0-9]+)?)", config)
        assert match, f"config.js missing {key}"
        return match.group(1)

    assert config_value("compactBreakpointPx") == "768"
    assert config_value("frameSampleCount") == "100"
    assert config_value("p95Rank") == "95"
    assert config_value("dragSampleCount") == "5"
    assert config_value("rotateLatencyMedianBudgetMs") == "50"
    assert config_value("frameP95BudgetMs") == "33.4"
    assert config_value("errorRateBudget") == "0.01"
    assert config_value("maxFrameIntervalMs") == "250"

    q_rows = {
        int(m.group(1)): line
        for line in rubric.splitlines()
        if (m := re.match(r"\|\s*定量\s*\|\s*Q(\d+)\s*\|", line))
    }
    assert "50" in q_rows[1] and "中位数" in q_rows[1]
    assert "33.4" in q_rows[2] and "第 95 位" in q_rows[2]
    assert "1%" in q_rows[3] and "0.01" in q_rows[3]
    assert "5" in rubric and "100" in rubric and "250 ms" in rubric


def test_performance_protocol_pure_functions_via_node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed in this environment")
    proc = subprocess.run(
        [node, "--test", "scripts/test_logic.mjs"],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = proc.stdout + proc.stderr
    assert proc.returncode == 0, output
    assert "pass 10" in output and "fail 0" in output, output


def test_config_single_source_scanner_passes_and_has_no_hardcoded_thresholds():
    proc = subprocess.run(
        [sys.executable, "scripts/check_config_single_source.py"],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK: config is single source of truth" in proc.stdout
    assert "[scan] solution/main.js: 12 numeric literals, outside [0.0, 1.0, 2.0]: []" in proc.stdout
    assert "[scan] solution/logic.js: 20 numeric literals, outside [0.0, 1.0, 2.0]: []" in proc.stdout
    assert "[scan] solution/style.css hardcoded 768: no" in proc.stdout


# ---------------------------------------------------------------------------
# 验收标准 4：附素材来源与授权说明（覆盖训练并允许改写）
# ---------------------------------------------------------------------------


def test_license_table_covers_every_asset_with_rewrite_and_training_allowed():
    license_text = (ASSETS / "LICENSE.assets.md").read_text(encoding="utf-8")
    rows: dict[str, list[str]] = {}
    for cells in _table_rows(license_text):
        if len(cells) >= 7 and cells[1].strip("`").startswith("assets/"):
            rows[cells[1].strip("`")] = cells
    asset_files = sorted(
        p.relative_to(ASSETS).as_posix()
        for p in ASSETS.rglob("*")
        if p.is_file() and p.name != "LICENSE.assets.md"
    )
    assert asset_files == [
        "product.glb",
        "reference.png",
        "textures/brushed-metal.png",
        "textures/ceramic.png",
        "textures/terrazzo.png",
    ]
    for rel in asset_files:
        key = f"assets/{rel}"
        assert key in rows, f"{key} not listed in LICENSE.assets.md"
        cells = rows[key]
        assert "自建" in cells[2], f"{key} source: {cells[2]!r}"
        assert "CC0-1.0" in cells[3], f"{key} license: {cells[3]!r}"
        assert cells[4] == "是", f"{key} 可改写 must be 是"
        assert cells[5] == "是", f"{key} 可训练 must be 是"
    assert "MIT" in license_text and "three.js 0.160.0" in license_text
    assert "允许 AI 模型训练" in license_text or "允许 AI 模型训练" in (PACKAGE / "README.md").read_text(encoding="utf-8")


def test_assets_are_reproducible_from_script(tmp_path: Path):
    verify = _load_verify_module()
    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"
    for out in (out1, out2):
        proc = subprocess.run(
            [sys.executable, "scripts/build_assets.py", "--out", str(out)],
            cwd=PACKAGE,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr

    rels = ["product.glb", "reference.png", "textures/ceramic.png", "textures/brushed-metal.png", "textures/terrazzo.png"]
    for rel in rels:
        a = (out1 / rel).read_bytes()
        b = (out2 / rel).read_bytes()
        assert a == b, f"{rel}: two rebuilds differ"
        committed = (ASSETS / rel).read_bytes()
        if rel.endswith(".glb"):
            assert committed == a, f"{rel}: committed bytes differ from rebuilt"
        else:
            assert verify._decode_png(committed) == verify._decode_png(a), f"{rel}: committed pixels differ from rebuilt"

    gltf, bin_blob = verify._read_glb((ASSETS / "product.glb").read_bytes())
    assert len(gltf["meshes"]) == 1
    assert [m["name"] for m in gltf["materials"]] == ["body", "accent"]
    assert [len(gltf["meshes"][0]["primitives"]), len(bin_blob) > 0] == [2, True]
    assert gltf["buffers"][0]["byteLength"] == len(bin_blob)
    assert "uri" not in gltf["buffers"][0]


# ---------------------------------------------------------------------------
# 验收标准 5：属指定场景与题型，不与其他单重复
# ---------------------------------------------------------------------------


def test_scenario_metadata_matches_order_and_is_unique_in_repo():
    meta = json.loads((PACKAGE / "meta.json").read_text(encoding="utf-8"))
    assert meta["order"] == 12808
    assert meta["item_code"] == "#03797"
    assert meta["scene"] == "产品展示"
    assert meta["task_type"] == "Visual Coding 3D 场景"
    assert meta["difficulty"] == "中等"
    assert meta["slug"] == "product-showcase-3d"
    assert meta["fictional_data"] is True
    assert meta["license"] == "CC0-1.0"
    assert set(meta["interactions"]) >= {"拖拽旋转", "滚轮缩放", "材质切换", "光照开关", "响应式", "减少动态"}

    # 仓库里只有本单声明该 slug / order / 题号
    metadata_hits = []
    for meta_path in REPO_ROOT.rglob("meta.json"):
        if any(part in {".git", ".venv", ".v", "node_modules"} for part in meta_path.parts):
            continue
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("slug") == "product-showcase-3d" or data.get("order") == 12808:
            metadata_hits.append(meta_path.resolve())
    assert metadata_hits == [(PACKAGE / "meta.json").resolve()]

    package_dirs = [
        p for p in REPO_ROOT.rglob("product-showcase-3d")
        if p.is_dir() and not any(part in {".git", ".venv", ".v", "node_modules"} for part in p.parts)
    ]
    assert len(package_dirs) == 1

    # 其他订单的交付文档不得重复本单题号/场景包
    for doc in sorted((REPO_ROOT / "docs" / "orders").glob("*.md")):
        if doc.name == "12808.md":
            continue
        text = doc.read_text(encoding="utf-8")
        assert "03797" not in text and "product-showcase-3d" not in text, f"{doc.name} duplicates order 12808"


# ---------------------------------------------------------------------------
# 集成：验证脚本 + 交付文档
# ---------------------------------------------------------------------------


def test_standalone_smoke_runs_under_stub_dom():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed in this environment")
    proc = subprocess.run(
        [node, "scripts/smoke_standalone.mjs"],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "standalone smoke OK" in proc.stdout
    assert "陶瓷白" in proc.stdout and "水磨石" in proc.stdout


def test_verify_delivery_script_reports_seven_passes():
    proc = subprocess.run(
        [sys.executable, "scripts/verify_delivery.py", "--port", "0"],
        cwd=PACKAGE,
        capture_output=True,
        text=True,
        timeout=180,
    )
    output = proc.stdout + proc.stderr
    assert proc.returncode == 0, output
    assert "RESULT: 7/7 assertions passed" in output, output
    for name in (
        "four_parts_complete",
        "clean_env_serves",
        "rubric_three_dimensions_yes_no",
        "license_table_complete",
        "scenario_metadata_unique",
        "assets_valid_and_reproducible",
        "config_and_standalone",
    ):
        assert f"PASS {name}" in output, f"missing PASS line for {name}"


def test_order_doc_covers_acceptance_mapping_and_rollback():
    assert DOCS_ORDER.is_file(), "docs/orders/12808.md must exist"
    doc = DOCS_ORDER.read_text(encoding="utf-8")
    for marker in (
        "## 1. 技术栈",
        "## 2. 快速开始",
        "## 3. 验收标准逐条对应",
        "## 4. 参数载体与回滚",
        "## 5. 关键实现代码",
        "## 6. 测试原始输出",
        "Python 3.12.3",
        "pytest 9.2.0",
        "python3 scripts/verify_delivery.py",
        "order-12808",
        "RESULT: 7/7 assertions passed",
        "passed",
    ):
        assert marker in doc, f"docs/orders/12808.md missing {marker!r}"
    # 仓库相对路径：不写构建机绝对路径
    assert "/data/clawagent" not in doc
    # 验收标准 1–5 每条都有一行映射
    for n in range(1, 6):
        assert re.search(rf"\| 标准 {n} ", doc), f"docs/orders/12808.md missing mapping row 标准 {n}"
