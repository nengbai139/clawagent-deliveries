#!/usr/bin/env python3
"""Delivery self-check for product-showcase-3d (stdlib only).

Run from anywhere:
  python3 scripts/verify_delivery.py            # uses port 8137 (documented in README.build.md)
  python3 scripts/verify_delivery.py --port 0   # ephemeral free port (for tests/CI)

Prints exactly 7 assertions; exit code 0 iff all 7 pass.
"""
from __future__ import annotations

import argparse
import functools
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

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class CheckFailure(AssertionError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailure(message)


# ---------------------------------------------------------------------------
# 1. four parts complete
# ---------------------------------------------------------------------------


def check_four_parts_complete() -> str:
    required = [
        "README.md",
        "meta.json",
        "requirements/brief.md",
        "assets/product.glb",
        "assets/reference.png",
        "assets/LICENSE.assets.md",
        "assets/textures/ceramic.png",
        "assets/textures/brushed-metal.png",
        "assets/textures/terrazzo.png",
        "solution/index.html",
        "solution/main.js",
        "solution/logic.js",
        "solution/config.js",
        "solution/style.css",
        "solution/standalone.html",
        "solution/README.build.md",
        "solution/vendor/three.module.min.js",
        "solution/vendor/THREE.LICENSE.txt",
        "solution/vendor/addons/controls/OrbitControls.js",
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
    missing = [rel for rel in required if not (PACKAGE_ROOT / rel).is_file()]
    require(not missing, f"missing files: {missing}")
    return f"{len(required)} required files present in product-showcase-3d/"


# ---------------------------------------------------------------------------
# 2. clean copy served over HTTP
# ---------------------------------------------------------------------------


def check_clean_env_serves(port: int) -> str:
    with tempfile.TemporaryDirectory(prefix="showcase-clean-") as tmp:
        clean_dir = Path(tmp) / "product-showcase-3d"
        shutil.copytree(
            PACKAGE_ROOT,
            clean_dir,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"),
        )
        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return None

        handler = functools.partial(QuietHandler, directory=str(clean_dir))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
        actual_port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{actual_port}"
        try:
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
                "/requirements/brief.md",
                "/rubric/rubric.md",
            ]
            for rel in paths:
                with urllib.request.urlopen(base + rel, timeout=10) as response:
                    body = response.read()
                    require(response.status == 200, f"GET {rel} -> {response.status}")
                    require(len(body) > 0, f"GET {rel} returned empty body")
                    if rel.endswith(".js"):
                        ctype = response.headers.get("Content-Type", "")
                        require("javascript" in ctype, f"GET {rel} bad Content-Type: {ctype!r}")

            # discover local refs in index.html and main.js
            index_html = (clean_dir / "solution/index.html").read_text(encoding="utf-8")
            for ref in re.findall(r'(?:src|href)="(\./[^"]+)"', index_html):
                resolved = re.sub(r"^\./", "/solution/", ref)
                with urllib.request.urlopen(base + resolved, timeout=10) as response:
                    body = response.read()
                    require(response.status == 200 and len(body) > 0, f"index.html ref {ref} -> {response.status}")
            main_js = (clean_dir / "solution/main.js").read_text(encoding="utf-8")
            for ref in re.findall(r"from '(\.[^']+)'", main_js):
                resolved = re.sub(r"^\./", "/solution/", ref)
                with urllib.request.urlopen(base + resolved, timeout=10) as response:
                    body = response.read()
                    require(response.status == 200 and len(body) > 0, f"main.js import {ref} -> {response.status}")

            # no external runtime URLs in hand-written solution files
            for name in ("index.html", "main.js", "logic.js", "config.js", "style.css"):
                text = (clean_dir / "solution" / name).read_text(encoding="utf-8")
                require(
                    not re.search(r"https?://", text),
                    f"solution/{name} contains an external http(s) URL",
                )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
    return f"clean copy served at {base} (port {actual_port}); {len(paths)} resources HTTP 200; 0 external URLs"


# ---------------------------------------------------------------------------
# 3. rubric: three dimensions with yes/no conditions
# ---------------------------------------------------------------------------


def _config_value(config_text: str, key: str) -> str:
    match = re.search(rf"\b{re.escape(key)}\s*:\s*([0-9]+(?:\.[0-9]+)?)", config_text)
    require(match is not None, f"config.js missing {key}")
    return match.group(1)  # type: ignore[union-attr]


def check_rubric_three_dimensions_yes_no() -> str:
    rubric = (PACKAGE_ROOT / "rubric/rubric.md").read_text(encoding="utf-8")
    config = (SOLUTION / "config.js").read_text(encoding="utf-8")
    for word in ("视觉", "功能", "定量"):
        require(word in rubric, f"rubric missing dimension {word}")
    rows = {"V": [], "F": [], "Q": []}
    for line in rubric.splitlines():
        match = re.match(r"\|\s*(视觉|功能|定量)\s*\|\s*([VFQ])(\d+)\s*\|", line)
        if not match:
            continue
        dimension, prefix, number = match.groups()
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        require(len(cells) >= 5, f"rubric row {prefix}{number} has too few columns")
        require("□ 是" in line and "□ 否" in line, f"rubric row {prefix}{number} lacks yes/no checkboxes")
        require(cells[2] and cells[3], f"rubric row {prefix}{number} lacks condition or method")
        rows[prefix].append(int(number))
    require(sorted(rows["V"]) == [1, 2, 3, 4, 5], f"visual rows unexpected: {rows['V']}")
    require(sorted(rows["F"]) == [1, 2, 3, 4, 5, 6], f"functional rows unexpected: {rows['F']}")
    require(sorted(rows["Q"]) == [1, 2, 3], f"quantitative rows unexpected: {rows['Q']}")

    q_lines = {
        int(m.group(1)): line
        for line in rubric.splitlines()
        if (m := re.match(r"\|\s*定量\s*\|\s*Q(\d+)\s*\|", line))
    }
    require("50" in q_lines[1] and _config_value(config, "rotateLatencyMedianBudgetMs") == "50", "Q1 threshold mismatch")
    require("33.4" in q_lines[2] and _config_value(config, "frameP95BudgetMs") == "33.4", "Q2 threshold mismatch")
    require("1%" in q_lines[3] and _config_value(config, "errorRateBudget") == "0.01", "Q3 threshold mismatch")
    require("中位数" in rubric and "升序" in rubric and "异常帧 / 总帧" in rubric, "rubric protocol wording missing")
    return "V1-V5 / F1-F6 / Q1-Q3 all have yes/no checkboxes; Q thresholds match config.js (50 / 33.4 / 0.01)"


# ---------------------------------------------------------------------------
# 4. license table covers every asset and allows rewrite + training
# ---------------------------------------------------------------------------


def check_license_table_complete() -> str:
    license_text = (ASSETS / "LICENSE.assets.md").read_text(encoding="utf-8")
    asset_rows: dict[str, list[str]] = {}
    for line in license_text.splitlines():
        if not line.startswith("|") or "---" in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 7 and cells[1].startswith("`assets/"):
            path = cells[1].strip("`")
            asset_rows[path] = cells
    asset_files = sorted(
        p.relative_to(ASSETS).as_posix()
        for p in ASSETS.rglob("*")
        if p.is_file() and p.name != "LICENSE.assets.md"
    )
    require(asset_files, "no asset files found")
    for rel in asset_files:
        key = f"assets/{rel}"
        require(key in asset_rows, f"asset {key} missing from LICENSE.assets.md table")
        cells = asset_rows[key]
        source, license_name, rewritable, trainable = cells[2], cells[3], cells[4], cells[5]
        require("自建" in source, f"{key}: source must state 自建, got {source!r}")
        require("CC0-1.0" in license_name, f"{key}: license must be CC0-1.0, got {license_name!r}")
        require(rewritable == "是", f"{key}: 可改写 must be 是, got {rewritable!r}")
        require(trainable == "是", f"{key}: 可训练 must be 是, got {trainable!r}")
    require("MIT" in license_text and "three.js 0.160.0" in license_text, "third-party Three.js MIT license not documented")
    return f"{len(asset_files)} asset files listed: self-made, CC0-1.0, 可改写=是, 可训练=是; Three.js 0.160.0 MIT noted"


# ---------------------------------------------------------------------------
# 5. scenario / task type metadata + uniqueness
# ---------------------------------------------------------------------------


def check_scenario_metadata_unique() -> str:
    meta = json.loads((PACKAGE_ROOT / "meta.json").read_text(encoding="utf-8"))
    expected = {
        "order": 12808,
        "item_code": "#03797",
        "scene": "产品展示",
        "task_type": "Visual Coding 3D 场景",
        "difficulty": "中等",
        "slug": "product-showcase-3d",
        "fictional_data": True,
    }
    for key, value in expected.items():
        require(meta.get(key) == value, f"meta.json {key}: expected {value!r}, got {meta.get(key)!r}")

    brief = (PACKAGE_ROOT / "requirements/brief.md").read_text(encoding="utf-8")
    for marker in (
        "第 1 轮",
        "第 2 轮",
        "产品展示",
        "拖拽旋转",
        "滚轮缩放",
        "材质切换",
        "光照开关",
        "768",
        "prefers-reduced-motion",
        "50 ms",
        "33.4 ms",
        "1%",
    ):
        require(marker in brief, f"requirements/brief.md missing marker {marker!r}")

    # uniqueness within the repo: only this package declares this slug/order
    matches = []
    for meta_path in REPO_ROOT.rglob("meta.json"):
        if any(part in {".git", ".venv", ".v", "node_modules"} for part in meta_path.parts):
            continue
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("slug") == "product-showcase-3d" or data.get("order") == 12808:
            matches.append(meta_path.resolve())
    require(matches == [(PACKAGE_ROOT / "meta.json").resolve()], f"duplicate showcase metadata: {matches}")
    package_dirs = [
        p for p in REPO_ROOT.rglob("product-showcase-3d")
        if p.is_dir() and not any(part in {".git", ".venv", ".v", "node_modules"} for part in p.parts)
    ]
    require(len(package_dirs) == 1, f"duplicate product-showcase-3d directories: {package_dirs}")
    return "meta matches #03797 / 产品展示 / Visual Coding 3D 场景 / 中等; brief has 2 rounds + 12 markers; unique in repo"


# ---------------------------------------------------------------------------
# 6. assets valid + deterministically rebuildable
# ---------------------------------------------------------------------------


def _read_glb(data: bytes) -> tuple[dict, bytes]:
    require(len(data) >= 20, "GLB too short")
    magic, version, total = struct.unpack("<3I", data[:12])
    require(magic == 0x46546C67, "bad GLB magic")
    require(version == 2, f"bad GLB version {version}")
    require(total == len(data), f"GLB length mismatch: header {total}, actual {len(data)}")
    json_len, json_type = struct.unpack("<2I", data[12:20])
    require(json_type == 0x4E4F534A, "first chunk is not JSON")
    gltf = json.loads(data[20 : 20 + json_len].decode("utf-8"))
    bin_off = 20 + json_len
    bin_len, bin_type = struct.unpack("<2I", data[bin_off : bin_off + 8])
    require(bin_type == 0x004E4942, "second chunk is not BIN")
    bin_blob = data[bin_off + 8 : bin_off + 8 + bin_len]
    require(len(bin_blob) == bin_len, "BIN chunk truncated")
    return gltf, bin_blob


def _decode_png(data: bytes) -> tuple[int, int, int, bytes]:
    require(data[:8] == PNG_SIGNATURE, "bad PNG signature")
    pos = 8
    idat = b""
    width = height = bit_depth = color_type = None
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        tag = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height, bit_depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", payload)
        elif tag == b"IDAT":
            idat += payload
        elif tag == b"IEND":
            break
    require(bit_depth == 8 and color_type == 2, f"unsupported PNG format depth={bit_depth} type={color_type}")
    channels = 3
    raw = zlib.decompress(idat)
    stride = width * channels
    pixels = bytearray()
    prev = bytearray(stride)
    p = 0
    for _ in range(height):
        filt = raw[p]
        p += 1
        row = bytearray(raw[p : p + stride])
        p += stride
        if filt == 1:
            for i in range(channels, stride):
                row[i] = (row[i] + row[i - channels]) & 0xFF
        elif filt == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                a = row[i - channels] if i >= channels else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                a = row[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pred) & 0xFF
        elif filt != 0:
            raise CheckFailure(f"unsupported PNG filter {filt}")
        pixels.extend(row)
        prev = row
    return width, height, channels, bytes(pixels)


def check_assets_valid_and_reproducible() -> str:
    glb = (ASSETS / "product.glb").read_bytes()
    gltf, bin_blob = _read_glb(glb)
    require(len(gltf.get("meshes", [])) == 1, "product.glb must contain exactly one mesh")
    mesh = gltf["meshes"][0]
    primitives = mesh["primitives"]
    require(len(primitives) == 2, f"expected 2 primitives, got {len(primitives)}")
    material_names = [m.get("name") for m in gltf.get("materials", [])]
    require(material_names == ["body", "accent"], f"material slot names: {material_names}")
    prim_mats = [material_names[p["material"]] for p in primitives]
    require(prim_mats == ["body", "accent"], f"primitive material mapping: {prim_mats}")
    require(not gltf.get("images"), "product.glb must not embed external image references")
    for buf in gltf.get("buffers", []):
        require("uri" not in buf, "product.glb buffer must be embedded (no uri)")
        require(buf.get("byteLength") == len(bin_blob), "buffer byteLength != BIN chunk length")
    for prim in primitives:
        acc = gltf["accessors"][prim["attributes"]["POSITION"]]
        require("min" in acc and "max" in acc, "POSITION accessor lacks min/max")
        require("NORMAL" in prim["attributes"] and "TEXCOORD_0" in prim["attributes"], "primitive lacks NORMAL/UV")

    texture_specs = {
        "textures/ceramic.png": (256, 256),
        "textures/brushed-metal.png": (256, 256),
        "textures/terrazzo.png": (256, 256),
        "reference.png": (960, 540),
    }
    for rel, (w, h) in texture_specs.items():
        data = (ASSETS / rel).read_bytes()
        dw, dh, channels, _pixels = _decode_png(data)
        require((dw, dh) == (w, h) and channels == 3, f"{rel}: expected {w}x{h} RGB, got {dw}x{dh}x{channels}")

    builder = SCRIPTS / "build_assets.py"
    with tempfile.TemporaryDirectory(prefix="showcase-rebuild-") as tmp:
        out1 = Path(tmp) / "run1"
        out2 = Path(tmp) / "run2"
        for out in (out1, out2):
            proc = subprocess.run(
                [sys.executable, str(builder), "--out", str(out)],
                capture_output=True,
                text=True,
            )
            require(proc.returncode == 0, f"build_assets.py failed: {proc.stderr.strip()}")
        files = ["product.glb", *texture_specs.keys()]
        for rel in files:
            a = (out1 / rel).read_bytes()
            b = (out2 / rel).read_bytes()
            require(a == b, f"{rel}: two rebuilds are not byte-identical")
            committed = (ASSETS / rel).read_bytes()
            if rel.endswith(".glb"):
                require(committed == a, f"{rel}: committed file differs from rebuilt bytes")
            else:
                require(
                    _decode_png(committed) == _decode_png(a),
                    f"{rel}: committed pixels differ from rebuilt pixels",
                )
    return "GLB valid (1 mesh / body+accent / embedded BIN); 4 PNG dimensions valid; 2 rebuilds byte-identical; committed GLB bytes & PNG pixels reproduce"


# ---------------------------------------------------------------------------
# 7. config single source + standalone self-contained
# ---------------------------------------------------------------------------


def check_config_and_standalone() -> str:
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_config_single_source.py")],
        capture_output=True,
        text=True,
    )
    require(proc.returncode == 0, f"check_config_single_source failed: {proc.stdout}\n{proc.stderr}")
    require("OK: config is single source of truth" in proc.stdout, "config scan did not print OK")

    standalone = (SOLUTION / "standalone.html").read_text(encoding="utf-8")
    require("window.__SHOWCASE_EMBEDDED__" in standalone, "standalone.html missing embedded asset map")
    require("data:model/gltf-binary;base64," in standalone, "standalone.html missing embedded GLB")
    require(standalone.count("data:image/png;base64,") >= 3, "standalone.html missing 3 embedded textures")
    for forbidden in ('<script type="module"', 'type="importmap"', '<script src=', 'rel="stylesheet"'):
        require(forbidden not in standalone, f"standalone.html must not contain {forbidden}")
    require(re.search(r"<script>\s*window\.__SHOWCASE_EMBEDDED__", standalone) is not None, "embedded map not in classic script")

    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    require("window.location.protocol === 'file:'" in index_html and "./standalone.html" in index_html,
            "index.html lacks file:// → standalone.html redirect")
    require('"three": "./vendor/three.module.min.js"' in index_html, "index.html importmap must point at vendored three")
    require(not re.search(r"https?://", index_html), "index.html references an external URL")

    build_doc = (SOLUTION / "README.build.md").read_text(encoding="utf-8")
    for marker in (
        "python3 -m http.server 8137",
        "npx --yes serve@14",
        "http://127.0.0.1:8137/solution/index.html",
        "solution/standalone.html",
        "无需构建",
    ):
        require(marker in build_doc, f"README.build.md missing {marker!r}")
    return f"config single-source scan OK; standalone.html self-contained ({len(standalone)} bytes, GLB + 3 PNG embedded); startup docs use port 8137"


CHECKS = [
    ("four_parts_complete", check_four_parts_complete),
    ("clean_env_serves", check_clean_env_serves),
    ("rubric_three_dimensions_yes_no", check_rubric_three_dimensions_yes_no),
    ("license_table_complete", check_license_table_complete),
    ("scenario_metadata_unique", check_scenario_metadata_unique),
    ("assets_valid_and_reproducible", check_assets_valid_and_reproducible),
    ("config_and_standalone", check_config_and_standalone),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the product-showcase-3d delivery package")
    parser.add_argument("--port", type=int, default=8137, help="HTTP port for the clean-copy check (0 = ephemeral; default 8137)")
    args = parser.parse_args()

    passed = 0
    for index, (name, fn) in enumerate(CHECKS, start=1):
        try:
            detail = fn(args.port) if name == "clean_env_serves" else fn()
        except CheckFailure as exc:
            print(f"[{index}/7] FAIL {name} — {exc}")
        except Exception as exc:  # noqa: BLE001
            print(f"[{index}/7] FAIL {name} — unexpected {type(exc).__name__}: {exc}")
        else:
            passed += 1
            print(f"[{index}/7] PASS {name} — {detail}")
    print(f"RESULT: {passed}/7 assertions passed")
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
