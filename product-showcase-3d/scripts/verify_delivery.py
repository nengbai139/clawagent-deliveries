#!/usr/bin/env python3
"""Delivery self-check for product-showcase-3d (stdlib only).

Run from anywhere:
  python3 scripts/verify_delivery.py            # uses port 8138 (documented in README.build.md)
  python3 scripts/verify_delivery.py --port 0   # ephemeral free port (for tests/CI)

Prints exactly 8 assertions; exit code 0 iff all 8 pass.
"""
from __future__ import annotations

import argparse
import base64
import functools
import hashlib
import http.server
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zlib
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PACKAGE_ROOT.parent
ASSETS = PACKAGE_ROOT / "assets"
SOLUTION = PACKAGE_ROOT / "solution"
SCRIPTS = PACKAGE_ROOT / "scripts"
DOCS_ORDER = REPO_ROOT / "docs" / "orders" / "12811.md"
DOCUMENTED_PORT = 8138
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

REQUIRED_FILES = [
    "README.md",
    "meta.json",
    "package.json",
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
    "solution/vendor/THREE.LICENSE.txt",
    "solution/vendor/addons/loaders/GLTFLoader.js",
    "solution/vendor/addons/utils/BufferGeometryUtils.js",
    "rubric/rubric.md",
    "scripts/build_assets.py",
    "scripts/build_standalone.py",
    "scripts/check_config_single_source.py",
    "scripts/verify_delivery.py",
    "scripts/test_logic.mjs",
    "scripts/smoke_standalone.mjs",
]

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


class CheckFailure(AssertionError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailure(message)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. four parts complete
# ---------------------------------------------------------------------------


def check_four_parts_complete() -> str:
    missing = [rel for rel in REQUIRED_FILES if not (PACKAGE_ROOT / rel).is_file()]
    require(not missing, f"missing required files: {missing}")
    for part in ("requirements", "assets", "solution", "rubric"):
        require((PACKAGE_ROOT / part).is_dir(), f"missing part directory: {part}")
    return f"{len(REQUIRED_FILES)} required files present in product-showcase-3d/"


# ---------------------------------------------------------------------------
# 2. clean copy serves over plain static HTTP, no CDN
# ---------------------------------------------------------------------------


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        return


def _start_static_server(directory: Path, requested_port: int):
    handler = functools.partial(_QuietHandler, directory=str(directory))
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", requested_port), handler)
    except OSError:
        if requested_port == 0:
            raise
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1], thread


def check_clean_env_serves(port: int = DOCUMENTED_PORT) -> str:
    with tempfile.TemporaryDirectory(prefix="kern01-clean-") as tmp:
        clean = Path(tmp) / "product-showcase-3d"
        shutil.copytree(
            PACKAGE_ROOT,
            clean,
            ignore=shutil.ignore_patterns("__pycache__", "node_modules", ".pytest_cache"),
        )
        require(not (clean / "node_modules").exists(), "clean copy must not have node_modules")
        server, actual_port, _thread = _start_static_server(clean, port)
        try:
            base = f"http://127.0.0.1:{actual_port}"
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
                    require(response.status == 200, f"GET /{rel} -> {response.status}")
                    require(len(body) > 0, f"GET /{rel} returned empty body")
            with urllib.request.urlopen(f"{base}/solution/index.html", timeout=10) as response:
                html = response.read().decode("utf-8")
            require("./main.js" in html and "./vendor/three.module.min.js" in html, "index.html must load local module + vendored three")
        finally:
            server.shutdown()
            server.server_close()

        external = []
        for rel in (
            "solution/index.html",
            "solution/styles.css",
            "solution/main.js",
            "solution/config.js",
            "solution/logic.js",
        ):
            source = read_text(clean / rel)
            for match in re.findall(r"https?://[^\s\"'`)<>]+", source):
                external.append(f"{rel}:{match}")
        require(not external, f"first-party solution files reference external URLs: {external}")
        return (
            f"clean copy served at http://127.0.0.1:{actual_port}/solution/index.html "
            f"(port {actual_port}); {len(resources)} resources HTTP 200; 0 external URLs"
        )


# ---------------------------------------------------------------------------
# 3. rubric: visual / functional / quantitative, each with yes/no
# ---------------------------------------------------------------------------


def _config_tunables() -> dict[str, str]:
    config_source = read_text(SOLUTION / "config.js")
    patterns = {
        "compactBreakpointPx": r"compactBreakpointPx:\s*([0-9.]+)",
        "rotateLatencyMedianBudgetMs": r"rotateLatencyMedianBudgetMs:\s*([0-9.]+)",
        "frameP95BudgetMs": r"frameP95BudgetMs:\s*([0-9.]+)",
        "errorRateBudget": r"errorRateBudget:\s*([0-9.]+)",
        "frameSampleCount": r"frameSampleCount:\s*([0-9.]+)",
        "p95Rank": r"p95Rank:\s*([0-9.]+)",
        "dragSampleCount": r"dragSampleCount:\s*([0-9.]+)",
        "maxFrameIntervalMs": r"maxFrameIntervalMs:\s*([0-9.]+)",
    }
    found = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, config_source)
        require(match is not None, f"config.js missing tunable: {key}")
        found[key] = match.group(1)
    return found


def _parse_rubric_rows(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 5:
            continue
        if cells[0] in ("视觉", "功能", "定量") and re.fullmatch(r"[VFQ]\d+", cells[1]):
            rows.append({"dimension": cells[0], "id": cells[1], "criterion": cells[2], "method": cells[3], "check": cells[-1]})
    return rows


def check_rubric_three_dimensions_yes_no() -> str:
    text = read_text(PACKAGE_ROOT / "rubric" / "rubric.md")
    rows = _parse_rubric_rows(text)
    by_dim = {"视觉": [], "功能": [], "定量": []}
    for row in rows:
        by_dim[row["dimension"]].append(row)
    require(len(by_dim["视觉"]) >= 3, "visual dimension needs at least 3 rows")
    require(len(by_dim["功能"]) >= 3, "functional dimension needs at least 3 rows")
    require(len(by_dim["定量"]) >= 3, "quantitative dimension needs at least 3 rows")
    for row in rows:
        require("□ 是" in row["check"] and "□ 否" in row["check"], f"{row['id']} lacks yes/no checkboxes")
        require(bool(row["criterion"]), f"{row['id']} criterion empty")
        require(bool(row["method"]), f"{row['id']} method empty")
    tunables = _config_tunables()
    for key in ("rotateLatencyMedianBudgetMs", "frameP95BudgetMs", "errorRateBudget", "frameSampleCount", "p95Rank", "dragSampleCount"):
        require(tunables[key] in text, f"rubric.md does not mention config threshold {key}={tunables[key]}")
    for phrase in ("3 次", "中位数", "10 秒", "控制台异常"):
        require(phrase in text, f"rubric.md missing protocol phrase: {phrase}")
    return (
        f"V1-V{len(by_dim['视觉'])} / F1-F{len(by_dim['功能'])} / Q1-Q{len(by_dim['定量'])} all have yes/no checkboxes; "
        f"Q thresholds match config.js ({tunables['rotateLatencyMedianBudgetMs']} / "
        f"{tunables['frameP95BudgetMs']} / {tunables['errorRateBudget']})"
    )


# ---------------------------------------------------------------------------
# 4. asset license table complete
# ---------------------------------------------------------------------------


def check_license_table_complete() -> str:
    text = read_text(ASSETS / "LICENSE.assets.md")
    for rel in ASSET_FILES:
        name = rel.split("/")[-1]
        matching = [line for line in text.splitlines() if line.strip().startswith("|") and name in line]
        require(bool(matching), f"LICENSE.assets.md has no row for {rel}")
        line = matching[0]
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        require(any("build_assets.py" in c or "自建" in c for c in cells), f"{rel}: source not stated as self-made")
        require(any("CC0-1.0" in c for c in cells), f"{rel}: license CC0-1.0 missing")
        require(sum(1 for c in cells if c == "是") >= 3, f"{rel}: rewrite/train/eval must all be 是")
        actual_hash = sha256_file(ASSETS / rel)
        require(actual_hash in line, f"{rel}: SHA-256 {actual_hash} not recorded in license table")
    require("three.js" in text.lower() and "MIT" in text, "Three.js MIT note missing")
    require("THREE.LICENSE.txt" in text, "THREE.LICENSE.txt reference missing")
    return (
        f"{len(ASSET_FILES)} asset files listed: self-made, CC0-1.0, 可改写=是, 可训练=是, SHA-256 matched; "
        "Three.js 0.160.0 MIT noted"
    )


# ---------------------------------------------------------------------------
# 5. scenario metadata + uniqueness in repo
# ---------------------------------------------------------------------------


def check_scenario_metadata_unique() -> str:
    meta = json.loads(read_text(PACKAGE_ROOT / "meta.json"))
    require(meta.get("order") == 12811, "meta.order must be 12811")
    require(meta.get("item_code") == "#03800", "meta.item_code must be #03800")
    require(meta.get("scene") == "产品展示", "meta.scene must be 产品展示")
    require(meta.get("task_type") == "Visual Coding 3D 场景", "meta.task_type must be Visual Coding 3D 场景")
    require(meta.get("difficulty") == "中等", "meta.difficulty must be 中等")
    require(meta.get("slug") == "product-showcase-3d", "meta.slug must be product-showcase-3d")
    require("KERN 01" in str(meta.get("product", "")), "meta.product must name KERN 01")

    brief = read_text(PACKAGE_ROOT / "requirements" / "brief.md")
    require("第 1 轮" in brief and "第 2 轮" in brief, "brief must contain two evolution rounds")
    r1_markers = sorted(set(re.findall(r"R1\.\d+", brief)))
    r2_markers = sorted(set(re.findall(r"R2\.\d+", brief)))
    require(len(r1_markers) >= 5 and len(r2_markers) >= 5, "brief needs >=5 R1 and >=5 R2 markers")
    for token in ("0°", "359°", "10 秒", "0.5", "2.0", "720"):
        require(token in brief, f"brief missing constraint token: {token}")

    skip_parts = {".git", ".venv", ".v", "node_modules", ".pytest_cache", "__pycache__"}
    for meta_path in REPO_ROOT.rglob("meta.json"):
        if any(part in skip_parts for part in meta_path.parts):
            continue
        if meta_path.resolve() == (PACKAGE_ROOT / "meta.json").resolve():
            continue
        other = json.loads(read_text(meta_path))
        require(other.get("item_code") != "#03800", f"duplicate item_code in {meta_path}")
        require(other.get("slug") != "product-showcase-3d", f"duplicate slug in {meta_path}")
        require("KERN 01" not in str(other.get("product", "")), f"duplicate product in {meta_path}")

    docs_dir = REPO_ROOT / "docs" / "orders"
    if docs_dir.is_dir():
        for doc in docs_dir.glob("*.md"):
            if doc.name == "12811.md":
                continue
            text = read_text(doc)
            require("#03800" not in text and "KERN 01" not in text, f"duplicate item/product in {doc.relative_to(REPO_ROOT)}")

    return (
        f"meta matches #03800 / 产品展示 / Visual Coding 3D 场景 / 中等; "
        f"brief has 2 rounds + {len(r1_markers) + len(r2_markers)} markers; unique in repo"
    )


# ---------------------------------------------------------------------------
# 6. assets structurally valid and reproducible from script
# ---------------------------------------------------------------------------


def _validate_png(path: Path, expected_size: tuple[int, int]) -> tuple[int, int]:
    raw = path.read_bytes()
    require(raw[:8] == PNG_SIGNATURE, f"{path.name}: bad PNG signature")
    pos = 8
    width = height = None
    idat = bytearray()
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        tag = raw[pos + 4 : pos + 8]
        data = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height, bit_depth, color_type, _comp, _filter, _interlace = struct.unpack(">IIBBBBB", data)
            require(bit_depth == 8 and color_type == 2, f"{path.name}: expected RGB8")
        elif tag == b"IDAT":
            idat.extend(data)
        elif tag == b"IEND":
            break
    require((width, height) == expected_size, f"{path.name}: size {(width, height)} != {expected_size}")
    decoded = zlib.decompress(bytes(idat))
    require(len(decoded) == height * (1 + width * 3), f"{path.name}: decoded length mismatch")
    return width, height


def _validate_glb(path: Path) -> dict:
    raw = path.read_bytes()
    require(len(raw) >= 20, "model.glb too small")
    magic, version, total = struct.unpack("<III", raw[:12])
    require(magic == 0x46546C67 and version == 2, "model.glb: bad header")
    require(total == len(raw), "model.glb: total length mismatch")
    json_len, json_type = struct.unpack("<II", raw[12:20])
    require(json_type == 0x4E4F534A, "model.glb: first chunk is not JSON")
    gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8"))
    bin_start = 20 + json_len
    bin_len, bin_type = struct.unpack("<II", raw[bin_start : bin_start + 8])
    require(bin_type == 0x004E4942, "model.glb: second chunk is not BIN")
    require(bin_len == gltf["buffers"][0]["byteLength"], "model.glb: BIN length mismatch")
    require(bin_len == len(raw) - bin_start - 8, "model.glb: BIN trailing bytes mismatch")

    node_names = [node.get("name") for node in gltf["nodes"]]
    expected_nodes = {"Base", "GripRing", "Body", "Collar", "Hopper", "Lid", "Dial", "CrankArm", "CrankKnob"}
    require(expected_nodes.issubset(set(node_names)), f"model.glb missing nodes: {sorted(expected_nodes - set(node_names))}")
    material_names = [material.get("name") for material in gltf["materials"]]
    require(set(material_names) == {"body", "accent", "metal"}, f"model.glb materials: {material_names}")
    used_materials = set()
    primitive_count = 0
    for mesh in gltf["meshes"]:
        for primitive in mesh["primitives"]:
            primitive_count += 1
            attrs = primitive["attributes"]
            for attr in ("POSITION", "NORMAL", "TEXCOORD_0"):
                require(attr in attrs, f"mesh {mesh.get('name')} lacks {attr}")
            pos_acc = gltf["accessors"][attrs["POSITION"]]
            require("min" in pos_acc and "max" in pos_acc, f"mesh {mesh.get('name')} POSITION lacks min/max")
            require("indices" in primitive, f"mesh {mesh.get('name')} lacks indices")
            used_materials.add(primitive["material"])
    require(used_materials == {0, 1, 2}, f"not all 3 materials referenced: {sorted(used_materials)}")
    return {"nodes": len(node_names), "meshes": len(gltf["meshes"]), "primitives": primitive_count, "materials": material_names}


def check_assets_valid_and_reproducible() -> str:
    _validate_png(ASSETS / "reference.png", (960, 540))
    for rel in ASSET_FILES[2:]:
        _validate_png(ASSETS / rel, (256, 256))
    texture_hashes = {sha256_file(ASSETS / rel) for rel in ASSET_FILES[2:]}
    require(len(texture_hashes) == 3, "three textures must be visually/hash distinct")
    glb_info = _validate_glb(ASSETS / "model.glb")

    committed = {rel: (ASSETS / rel).read_bytes() for rel in ASSET_FILES}
    with tempfile.TemporaryDirectory(prefix="kern01-rebuild-") as tmp:
        out_a = Path(tmp) / "a"
        out_b = Path(tmp) / "b"
        for out_dir in (out_a, out_b):
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "build_assets.py"), "--out", str(out_dir)],
                cwd=PACKAGE_ROOT,
                capture_output=True,
                text=True,
            )
            require(proc.returncode == 0, f"build_assets.py failed: {proc.stderr.strip()}")
        for rel in ASSET_FILES:
            a = (out_a / rel).read_bytes()
            b = (out_b / rel).read_bytes()
            require(a == b, f"{rel}: two rebuilds differ")
            require(a == committed[rel], f"{rel}: committed asset does not match rebuild")
    return (
        f"GLB valid ({glb_info['nodes']} nodes / {glb_info['meshes']} meshes / "
        f"{'+'.join(glb_info['materials'])} / TEXCOORD_0); 4 PNG valid; "
        "2 rebuilds byte-identical; committed bytes reproduce"
    )


# ---------------------------------------------------------------------------
# 7. config single-source + standalone self-contained + docs port
# ---------------------------------------------------------------------------


def _decode_embedded_assets(html: str) -> dict[str, bytes]:
    pattern = re.compile(r"\s*['\"]([^'\"]+)['\"]:\s*'(data:[^;]+;base64,[A-Za-z0-9+/=]+)'")
    found = {}
    for rel, data_url in pattern.findall(html):
        prefix = f"data:"
        require(data_url.startswith(prefix) and ";base64," in data_url, f"embedded {rel}: bad data URL")
        header, b64 = data_url.split(";base64,", 1)
        found[rel] = base64.b64decode(b64)
    return found


def check_config_and_standalone() -> str:
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_config_single_source.py")],
        cwd=PACKAGE_ROOT,
        capture_output=True,
        text=True,
    )
    require(proc.returncode == 0, f"config scanner failed: {proc.stderr.strip()}")
    require("OK: config is single source of truth" in proc.stdout, "config scanner did not print OK")

    standalone = read_text(SOLUTION / "standalone.html")
    require("window.__SHOWCASE_EMBEDDED__" in standalone, "standalone.html missing embedded asset block")
    require('type="module"' not in standalone, "standalone.html must not use ES module script")
    require('type="importmap"' not in standalone, "standalone.html must not use importmap")
    require(re.search(r"<script[^>]*\ssrc=", standalone) is None, "standalone.html must not load external scripts")
    require(re.search(r"<link[^>]*\shref=", standalone) is None, "standalone.html must not load external stylesheets")
    embedded = _decode_embedded_assets(standalone)
    for rel, _mime in EMBED_FILES:
        require(rel in embedded, f"standalone.html missing embedded asset: {rel}")
        require(embedded[rel] == (ASSETS / rel).read_bytes(), f"standalone.html embedded {rel} differs from assets/{rel}")

    docs = [
        PACKAGE_ROOT / "README.md",
        SOLUTION / "README.build.md",
    ]
    port = str(DOCUMENTED_PORT)
    for doc in docs:
        text = read_text(doc)
        require(port in text, f"{doc.name} does not mention documented port {port}")
    for doc in (PACKAGE_ROOT / "README.md", SOLUTION / "README.build.md"):
        require(
            f"http://127.0.0.1:{port}/solution/index.html" in read_text(doc),
            f"{doc.name} missing documented URL http://127.0.0.1:{port}/solution/index.html",
        )
    require(DOCS_ORDER.is_file() and port in read_text(DOCS_ORDER), f"docs/orders/12811.md missing port {port}")

    return (
        f"config single-source scan OK; standalone.html self-contained ({len(standalone.encode('utf-8'))} bytes, "
        f"GLB + 3 PNG embedded); startup docs use port {port}"
    )


# ---------------------------------------------------------------------------
# 8. solution interaction contract + accessibility
# ---------------------------------------------------------------------------


def check_solution_contract_and_a11y() -> str:
    html = read_text(SOLUTION / "index.html")
    main_js = read_text(SOLUTION / "main.js")
    css = read_text(SOLUTION / "styles.css")

    required_ids = [
        "showcase-canvas",
        "material-buttons",
        "grind-slider",
        "grind-value",
        "auto-rotate-toggle",
        "reset-view",
        "status-text",
    ]
    for element_id in required_ids:
        require(f'id="{element_id}"' in html, f"index.html missing element #{element_id}")
    for snippet in ('aria-live="polite"', 'aria-pressed="true"', 'role="img"', "tabindex=\"0\"", 'type="importmap"'):
        require(snippet in html, f"index.html missing markup: {snippet}")
    require("./vendor/three.module.min.js" in html, "index.html importmap must point at local three")

    for snippet in (
        "function rotateProduct(",
        "function zoomProduct(",
        "async function switchMaterial(",
        "materialAfterTextureError(",
        "globalThis.__showcase",
        "pointerdown",
        "pointermove",
        "wheel",
        "keydown",
        "isCompactLayout(",
        "shouldDisableAutoRotate(",
        "consoleErrors",
        "applyMaterialToProduct(",
        "dialNode.rotation.z",
        "> 0",
    ):
        require(snippet in main_js, f"main.js missing contract snippet: {snippet}")
    for exported in ("rotateProduct,", "zoomProduct,", "switchMaterial,", "snapshot,", "state: getState"):
        require(exported in main_js, f"__showcase export missing: {exported}")
    for material_slot in ("'body'", "'accent'", "'metal'"):
        require(material_slot in main_js, f"main.js missing material slot handling: {material_slot}")

    require(":focus-visible" in css and "2px solid" in css, "styles.css missing 2px :focus-visible outline")
    require("body.is-compact" in css, "styles.css missing compact layout rules")
    require("body.reduced-motion" in css, "styles.css missing reduced-motion rules")
    require(re.search(r"(?<![0-9])720(?![0-9])", css) is None, "styles.css must not hardcode 720")

    return (
        f"solution contract OK: {len(required_ids)} DOM hooks, 3 exported interactions "
        "(rotateProduct/zoomProduct/switchMaterial), a11y (focus-visible 2px / aria-live / aria-pressed), "
        "compact + reduced-motion CSS"
    )


CHECKS = [
    ("four_parts_complete", check_four_parts_complete),
    ("clean_env_serves", check_clean_env_serves),
    ("rubric_three_dimensions_yes_no", check_rubric_three_dimensions_yes_no),
    ("license_table_complete", check_license_table_complete),
    ("scenario_metadata_unique", check_scenario_metadata_unique),
    ("assets_valid_and_reproducible", check_assets_valid_and_reproducible),
    ("config_and_standalone", check_config_and_standalone),
    ("solution_contract_and_a11y", check_solution_contract_and_a11y),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DOCUMENTED_PORT)
    args = parser.parse_args()
    passed = 0
    for index, (name, func) in enumerate(CHECKS, start=1):
        try:
            if name == "clean_env_serves":
                detail = func(args.port)
            else:
                detail = func()
            passed += 1
            print(f"[{index}/{len(CHECKS)}] PASS {name} — {detail}")
        except Exception as error:  # noqa: BLE001 - report every check
            print(f"[{index}/{len(CHECKS)}] FAIL {name} — {error}")
    print(f"RESULT: {passed}/{len(CHECKS)} assertions passed")
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
