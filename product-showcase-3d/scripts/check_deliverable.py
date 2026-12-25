#!/usr/bin/env python3
"""Static delivery self-check for product-showcase-3d (stdlib only).

Runs four independent checks and prints `4 passed` on success:
  1. four task parts complete + binary assets structurally valid
  2. rubric has visual / functional / quantitative dimensions with binary criteria
  3. license table covers every asset and marks rewrite + training allowed; hashes match
  4. topic identity is unique and config is the single source of tunables

Usage:
  python3 scripts/check_deliverable.py
Exit code 0 iff all four checks pass.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
ASSETS = PACKAGE_ROOT / "assets"
SOLUTION = PACKAGE_ROOT / "solution"
REQUIRED_NODES = ["Base", "BaseTrim", "Switch", "Stem", "Joint", "Arm", "ArmJoint", "Shade", "Bulb"]
REQUIRED_MATERIALS = ["body", "accent", "bulb"]
ASSET_FILES = ["reference.png", "product-model.glb", "texture-diffuse.png"]
EXPECTED_TOPIC = "#03803"
EXPECTED_ORDER = "12814"
COLLISION_MARKERS = ["aura mini", "#03797", "order-12808", "订单 12808", "订单12808"]


class CheckFailure(AssertionError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailure(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_text(rel: str) -> str:
    path = PACKAGE_ROOT / rel
    require(path.is_file(), f"missing file: {rel}")
    return path.read_text(encoding="utf-8")


def parse_markdown_tables(text: str) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    current: list[list[str]] | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("|") and line.endswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if cells and all(re.fullmatch(r":?-{2,}:?", cell.replace(" ", "")) for cell in cells):
                continue
            if current is None:
                current = []
                tables.append(current)
            current.append(cells)
        else:
            current = None
    return tables


def decode_png(path: Path) -> tuple[int, int, bytes]:
    data = path.read_bytes()
    require(data.startswith(b"\x89PNG\r\n\x1a\n"), f"{path.name}: bad PNG signature")
    pos = 8
    width = height = bit_depth = color_type = None
    idat = bytearray()
    saw_iend = False
    while pos < len(data):
        require(pos + 8 <= len(data), f"{path.name}: truncated chunk header")
        length, tag = struct.unpack(">I4s", data[pos : pos + 8])
        payload = data[pos + 8 : pos + 8 + length]
        require(len(payload) == length, f"{path.name}: truncated chunk {tag!r}")
        crc_actual = struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])[0]
        crc_expected = zlib.crc32(tag + payload) & 0xFFFFFFFF
        require(crc_actual == crc_expected, f"{path.name}: CRC mismatch in {tag!r}")
        if tag == b"IHDR":
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(
                ">IIBBBBB", payload
            )
            require(bit_depth == 8 and color_type == 2 and interlace == 0, f"{path.name}: unsupported PNG format")
        elif tag == b"IDAT":
            idat.extend(payload)
        elif tag == b"IEND":
            saw_iend = True
        pos += 12 + length
    require(width is not None and height is not None, f"{path.name}: missing IHDR")
    require(saw_iend, f"{path.name}: missing IEND")
    raw = zlib.decompress(bytes(idat))
    stride = 1 + width * 3
    require(len(raw) == stride * height, f"{path.name}: unexpected decompressed size")
    rgb = bytearray()
    for y in range(height):
        row_start = y * stride
        require(raw[row_start] == 0, f"{path.name}: unsupported PNG filter on row {y}")
        rgb.extend(raw[row_start + 1 : row_start + stride])
    return width, height, bytes(rgb)


def parse_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    require(len(data) >= 20, f"{path.name}: too small for GLB")
    magic, version, total = struct.unpack("<III", data[:12])
    require(magic == 0x46546C67, f"{path.name}: bad GLB magic")
    require(version == 2, f"{path.name}: GLB version must be 2")
    require(total == len(data), f"{path.name}: declared length {total} != actual {len(data)}")
    json_len, json_type = struct.unpack("<II", data[12:20])
    require(json_type == 0x4E4F534A, f"{path.name}: first chunk must be JSON")
    json_bytes = data[20 : 20 + json_len]
    pos = 20 + json_len
    require(pos + 8 <= len(data), f"{path.name}: missing BIN chunk header")
    bin_len, bin_type = struct.unpack("<II", data[pos : pos + 8])
    require(bin_type == 0x004E4942, f"{path.name}: second chunk must be BIN")
    bin_bytes = data[pos + 8 : pos + 8 + bin_len]
    require(pos + 8 + bin_len == len(data), f"{path.name}: trailing bytes after BIN chunk")
    gltf = json.loads(json_bytes.decode("utf-8"))
    return gltf, bin_bytes


# ---------------------------------------------------------------------------
# 1. four parts complete + assets valid
# ---------------------------------------------------------------------------


def check_four_parts_and_assets() -> str:
    required_files = [
        "README.md",
        "manifest.json",
        "package.json",
        "requirements/brief.md",
        "assets/reference.png",
        "assets/product-model.glb",
        "assets/texture-diffuse.png",
        "assets/LICENSE.assets.md",
        "solution/index.html",
        "solution/styles.css",
        "solution/main.js",
        "solution/config.js",
        "solution/metrics.js",
        "solution/README.build.md",
        "solution/standalone.html",
        "solution/vendor/three.module.min.js",
        "solution/vendor/LICENSE.three.txt",
        "solution/vendor/addons/controls/OrbitControls.js",
        "solution/vendor/addons/loaders/GLTFLoader.js",
        "solution/vendor/addons/utils/BufferGeometryUtils.js",
        "rubric/rubric.md",
        "scripts/build_assets.py",
        "scripts/build_standalone.py",
        "scripts/check_deliverable.py",
        "scripts/check_launch.py",
        "scripts/headless_probe.mjs",
        "scripts/check_logic.mjs",
        "scripts/standalone_entry.js",
    ]
    missing = [rel for rel in required_files if not (PACKAGE_ROOT / rel).is_file()]
    require(not missing, f"missing deliverable files: {missing}")
    empty = [rel for rel in required_files if (PACKAGE_ROOT / rel).stat().st_size == 0]
    require(not empty, f"empty deliverable files: {empty}")

    manifest = json.loads(read_text("manifest.json"))
    require(manifest.get("order_id") == EXPECTED_ORDER, "manifest order_id mismatch")
    require(manifest.get("topic_id") == EXPECTED_TOPIC, "manifest topic_id mismatch")

    # --- reference.png ---
    ref_w, ref_h, ref_rgb = decode_png(ASSETS / "reference.png")
    require((ref_w, ref_h) == (1200, 800), f"reference.png size {ref_w}x{ref_h} != 1200x800")
    require(
        (ref_w, ref_h) == (manifest["assets"]["reference.png"]["width"], manifest["assets"]["reference.png"]["height"]),
        "reference.png dimensions differ from manifest",
    )
    colors = {ref_rgb[i : i + 3] for i in range(0, len(ref_rgb), 3 * 997)}
    require(len(colors) > 24, f"reference.png looks blank (sampled colors={len(colors)})")

    # --- texture-diffuse.png ---
    tex_w, tex_h, tex_rgb = decode_png(ASSETS / "texture-diffuse.png")
    require((tex_w, tex_h) == (512, 512), f"texture-diffuse.png size {tex_w}x{tex_h} != 512x512")
    channel_values = {tex_rgb[i] for i in range(0, len(tex_rgb), 3 * 127)}
    require(len(channel_values) > 8, f"texture-diffuse.png looks flat (levels={len(channel_values)})")
    tex_mean = sum(tex_rgb) / len(tex_rgb)
    require(150 < tex_mean < 250, f"texture-diffuse.png mean too dark/bright: {tex_mean:.1f}")

    # --- product-model.glb ---
    gltf, bin_bytes = parse_glb(ASSETS / "product-model.glb")
    require(gltf.get("asset", {}).get("version") == "2.0", "GLB asset.version != 2.0")
    node_names = [node.get("name") for node in gltf.get("nodes", [])]
    missing_nodes = [name for name in REQUIRED_NODES if name not in node_names]
    require(not missing_nodes, f"GLB missing nodes: {missing_nodes}")
    material_names = [mat.get("name") for mat in gltf.get("materials", [])]
    require(
        all(name in material_names for name in REQUIRED_MATERIALS),
        f"GLB materials {material_names} missing one of {REQUIRED_MATERIALS}",
    )
    require("Halo01_Root" in node_names, "GLB missing root node Halo01_Root")
    meshes = gltf.get("meshes", [])
    require(len(meshes) >= 7, f"GLB has only {len(meshes)} meshes (need >= 7)")
    triangles = 0
    for mesh in meshes:
        for primitive in mesh.get("primitives", []):
            require("attributes" in primitive and "POSITION" in primitive["attributes"], "primitive missing POSITION")
            if "indices" in primitive:
                idx_acc = gltf["accessors"][primitive["indices"]]
                triangles += idx_acc["count"] // 3
    require(triangles >= 500, f"GLB triangle count {triangles} < 500")
    require(gltf["buffers"][0]["byteLength"] == len(bin_bytes), "GLB buffer byteLength != BIN chunk length")
    for view in gltf["bufferViews"]:
        require(
            view.get("byteOffset", 0) + view["byteLength"] <= len(bin_bytes),
            "GLB bufferView out of bounds",
        )
    for accessor in gltf["accessors"]:
        if accessor["type"] == "VEC3" and "min" in accessor:
            require(len(accessor["min"]) == 3 and len(accessor["max"]) == 3, "bad POSITION min/max")
    manifest_model = manifest["assets"]["product-model.glb"]
    require(manifest_model.get("triangles") == triangles, "manifest triangle count mismatch")
    require(manifest_model.get("nodes") == node_names, "manifest node list mismatch")
    require(manifest_model.get("materials") == material_names, "manifest material list mismatch")

    # --- brief is a real two-round commission with numbered constraints ---
    brief = read_text("requirements/brief.md")
    for marker in ("第 1 轮", "第 2 轮", "R1.1", "R1.6", "R2.1", "R2.8", "不做什么"):
        require(marker in brief, f"brief.md missing section/marker: {marker}")
    for topic_word in ("旋转", "缩放", "材质", "色温", "响应式", "错误态", "无障碍", "首屏", "帧率", "错误率"):
        require(topic_word in brief, f"brief.md missing requirement keyword: {topic_word}")
    require(EXPECTED_TOPIC in brief and "#03803" in brief, "brief.md missing topic id #03803")

    # --- README gives runnable entry points ---
    readme = read_text("README.md")
    for needle in (
        "python3 -m http.server 8000",
        "npx serve",
        "solution/standalone.html",
        "requirements/brief.md",
        "rubric/rubric.md",
        "LICENSE.assets.md",
    ):
        require(needle in readme, f"README.md missing runnable instruction: {needle}")
    build_readme = read_text("solution/README.build.md")
    for needle in ("8000", "standalone.html", "CONFIG", "回滚"):
        require(needle in build_readme, f"solution/README.build.md missing: {needle}")

    return (
        f"files={len(required_files)} png={ref_w}x{ref_h}/{tex_w}x{tex_h} "
        f"glb_nodes={len(node_names)} meshes={len(meshes)} triangles={triangles}"
    )


# ---------------------------------------------------------------------------
# 2. rubric: visual / functional / quantitative, all binary
# ---------------------------------------------------------------------------


def _config_numbers() -> dict[str, float]:
    text = read_text("solution/config.js")
    wanted = {
        "firstFrameMedianMsMax": r"firstFrameMedianMsMax:\s*(\d+)",
        "fpsP95Min": r"fpsP95Min:\s*(\d+)",
        "errorRateMax": r"errorRateMax:\s*([0-9.]+)",
        "compact": r"compact:\s*(\d+)",
        "narrow": r"narrow:\s*(\d+)",
        "timeoutMs": r"timeoutMs:\s*(\d+)",
        "coldLoadSamples": r"coldLoadSamples:\s*(\d+)",
        "fpsSampleSeconds": r"fpsSampleSeconds:\s*(\d+)",
        "minDistance": r"minDistance:\s*([0-9.]+)",
        "maxDistance": r"maxDistance:\s*([0-9.]+)",
    }
    out = {}
    for key, pattern in wanted.items():
        match = re.search(pattern, text)
        require(match is not None, f"config.js missing numeric setting: {key}")
        out[key] = float(match.group(1)) if "." in match.group(1) else int(match.group(1))
    return out


def check_rubric() -> str:
    rubric = read_text("rubric/rubric.md")
    tables = parse_markdown_tables(rubric)
    targets = [
        table
        for table in tables
        if len(table[0]) >= 5 and "维度" in table[0] and "达标条件" in table[0]
    ]
    require(len(targets) == 3, f"rubric.md: expected 3 dimension tables (视觉/功能/定量), found {len(targets)}")
    rows = []
    for target in targets:
        header = target[0]
        for col in ("维度", "达标条件", "判定方式", "是否达标"):
            require(any(col in cell for cell in header), f"rubric header missing column: {col}")
        rows.extend(target[1:])
    require(len(rows) >= 12, f"rubric has {len(rows)} criteria rows (need >= 12)")
    counts = {"视觉": 0, "功能": 0, "定量": 0}
    seen_ids: set[str] = set()
    prefix_for = {"视觉": "V", "功能": "F", "定量": "Q"}
    for row in rows:
        require(len(row) == 5, f"rubric row must have 5 columns: {row}")
        dimension, code, condition, method, binary = row
        require(dimension in counts, f"rubric unknown dimension: {dimension}")
        counts[dimension] += 1
        require(re.fullmatch(r"[VFQ]\d+", code), f"rubric bad criterion id: {code}")
        require(code.startswith(prefix_for[dimension]), f"rubric id {code} does not match dimension {dimension}")
        require(code not in seen_ids, f"rubric duplicate criterion id: {code}")
        seen_ids.add(code)
        require(len(condition) >= 10, f"rubric {code} condition too short")
        require(len(method) >= 10, f"rubric {code} judgment method too short")
        require(
            binary.replace(" ", "") == "是/否",
            f"rubric {code} must use binary 是 / 否 column, got {binary!r}",
        )

    for dimension, minimum in (("视觉", 3), ("功能", 6), ("定量", 3)):
        require(counts[dimension] >= minimum, f"rubric {dimension} has {counts[dimension]} rows (need >= {minimum})")

    cfg = _config_numbers()
    quantitative = "\n".join(" ".join(row) for row in rows if row[0] == "定量")
    for token in ("中位数", "P95", "错误率", "冷加载", "60 秒", "requestAnimationFrame"):
        require(token in quantitative, f"rubric quantitative dimension missing metric definition: {token}")
    require(f"{cfg['firstFrameMedianMsMax']}" in quantitative, "rubric Q1 threshold does not match config firstFrameMedianMsMax")
    require(f"{cfg['fpsP95Min']}" in quantitative, "rubric Q2 threshold does not match config fpsP95Min")
    error_pct = cfg["errorRateMax"] * 100
    require(
        f"{error_pct:g}%" in quantitative or f"{cfg['errorRateMax']}" in quantitative,
        "rubric Q3 threshold does not match config errorRateMax",
    )
    require("5 次" in quantitative, "rubric Q1 must specify 5 cold loads")
    require("全部" in rubric and "通过" in rubric, "rubric missing overall pass rule")
    missing_classes = [c for c in ("视觉", "功能", "定量") if c not in rubric]
    require(not missing_classes, f"rubric missing dimensions: {missing_classes}")
    return (
        f"criteria={len(rows)} visual={counts['视觉']} functional={counts['功能']} "
        f"quantitative={counts['定量']} thresholds={cfg['firstFrameMedianMsMax']}ms/"
        f"{cfg['fpsP95Min']}fps/{error_pct:g}%"
    )


# ---------------------------------------------------------------------------
# 3. license coverage, rewrite/train flags, hashes
# ---------------------------------------------------------------------------


def check_license() -> str:
    license_text = read_text("assets/LICENSE.assets.md")
    tables = parse_markdown_tables(license_text)
    require(len(tables) >= 2, "LICENSE.assets.md must contain asset table and third-party table")
    asset_table = tables[0]
    header = asset_table[0]
    for col in ("文件", "来源", "许可证", "可改写", "可训练", "SHA-256"):
        require(any(col in cell for cell in header), f"asset license table missing column: {col}")

    actual_assets = sorted(p.name for p in ASSETS.iterdir() if p.is_file() and p.name != "LICENSE.assets.md")
    require(actual_assets == sorted(ASSET_FILES), f"unexpected asset files: {actual_assets}")
    listed: dict[str, list[str]] = {}
    for row in asset_table[1:]:
        if not row or not row[0].startswith("`"):
            continue
        name = row[0].strip("`")
        listed[name] = row
    require(sorted(listed) == sorted(ASSET_FILES), f"license table files {sorted(listed)} != {sorted(ASSET_FILES)}")

    manifest = json.loads(read_text("manifest.json"))
    for name in ASSET_FILES:
        row = listed[name]
        require(len(row) >= 7, f"license row for {name} has too few columns")
        _, source, license_name, rewrite, train, method, digest_cell = row[:7]
        require(source.strip() and "本单自建" in source, f"{name}: source missing or not self-made")
        require("CC0-1.0" in license_name, f"{name}: license must be CC0-1.0")
        require(rewrite.replace(" ", "") == "是", f"{name}: 可改写 must be 是")
        require(train.replace(" ", "") == "是", f"{name}: 可训练 must be 是")
        require(method.strip(), f"{name}: generation method missing")
        actual = sha256_bytes((ASSETS / name).read_bytes())
        require(actual in digest_cell, f"{name}: SHA-256 in license table does not match file")
        require(manifest["assets"][name]["sha256"] == actual, f"{name}: manifest SHA-256 mismatch")
        require(manifest["assets"][name]["bytes"] == (ASSETS / name).stat().st_size, f"{name}: manifest byte size mismatch")

    third_party = tables[1]
    third_party_text = "\n".join(" ".join(row) for row in third_party)
    for token in ("three.module.min.js", "MIT", "可改写", "可训练", "是"):
        require(token in third_party_text, f"third-party license table missing: {token}")
    require("训练" in license_text and "改写" in license_text, "license must explicitly allow training and rewriting")

    combined = "".join(manifest["assets"][name]["sha256"] for name in ASSET_FILES)
    require(
        hashlib.sha256(combined.encode()).hexdigest() == manifest.get("packaged_asset_digest"),
        "manifest packaged_asset_digest mismatch",
    )
    return f"assets={len(ASSET_FILES)} rewrite/train=yes/yes packaged_digest={manifest['packaged_asset_digest'][:12]}"


# ---------------------------------------------------------------------------
# 4. scenario identity, uniqueness, config single source
# ---------------------------------------------------------------------------


def check_identity_and_config() -> str:
    manifest = json.loads(read_text("manifest.json"))
    expected_fields = {
        "order_id": EXPECTED_ORDER,
        "topic_id": EXPECTED_TOPIC,
        "scenario": "产品展示",
        "task_type": "Visual Coding 3D 场景",
        "difficulty": "中等",
        "product": "HALO 01",
        "slug": "halo-01-desk-lamp",
    }
    for key, expected in expected_fields.items():
        require(manifest.get(key) == expected, f"manifest {key}={manifest.get(key)!r} != {expected!r}")

    text_files = [
        "README.md",
        "requirements/brief.md",
        "rubric/rubric.md",
        "assets/LICENSE.assets.md",
        "solution/index.html",
        "solution/README.build.md",
    ]
    for rel in text_files:
        text = read_text(rel)
        require(EXPECTED_TOPIC in text, f"{rel} does not mention topic {EXPECTED_TOPIC}")
        require("HALO 01" in text, f"{rel} does not mention product HALO 01")
        lowered = text.lower()
        for marker in COLLISION_MARKERS:
            require(marker not in lowered, f"{rel} collides with another order marker: {marker}")

    # No external network dependencies in authored solution files.
    external_patterns = [
        r"https?://",
        r"//cdn\.",
        r"unpkg\.com",
        r"jsdelivr",
    ]
    for rel in (
        "solution/index.html",
        "solution/styles.css",
        "solution/main.js",
        "solution/config.js",
        "solution/metrics.js",
    ):
        text = read_text(rel)
        for pattern in external_patterns:
            require(
                re.search(pattern, text, flags=re.IGNORECASE) is None,
                f"{rel} contains external reference pattern: {pattern}",
            )
    index_html = read_text("solution/index.html")
    require('"three": "./vendor/three.module.min.js"' in index_html, "index.html missing local three importmap")
    require('"three/addons/": "./vendor/addons/"' in index_html, "index.html missing local addons importmap")
    require("standalone.html" in index_html, "index.html missing file:// fallback to standalone.html")

    standalone = read_text("solution/standalone.html")
    require("<script type=\"module\">" in standalone, "standalone.html missing inline module script")
    require('src="./main.js"' not in standalone, "standalone.html still loads external main.js")
    require("<style>" in standalone, "standalone.html did not inline styles.css")
    require("data:image/png;base64," in standalone, "standalone.html missing embedded texture data URI")
    require("base64," in standalone, "standalone.html missing embedded model data URI")
    require("importmap" not in standalone, "standalone.html should not need an importmap")

    # Config is the single source of truth: main.js consumes CONFIG, no literal palette/URLs.
    main_js = read_text("solution/main.js")
    for token in (
        "CONFIG.materials",
        "CONFIG.colors",
        "CONFIG.camera",
        "CONFIG.breakpoints",
        "CONFIG.metrics",
        "CONFIG.loading",
        "resolveDefaults",
    ):
        require(token in main_js, f"main.js does not read {token} from config")
    require(re.search(r"0x[0-9a-fA-F]{6}", main_js) is None, "main.js hardcodes hex colors instead of CONFIG")
    require("product-model.glb" not in main_js, "main.js hardcodes model path instead of CONFIG.assets")
    require("texture-diffuse.png" not in main_js, "main.js hardcodes texture path instead of CONFIG.assets")
    require("768" not in main_js and "480" not in main_js, "main.js hardcodes breakpoints instead of CONFIG.breakpoints")
    require("2000" not in main_js and "0.05" not in main_js, "main.js hardcodes metric thresholds instead of CONFIG.metrics")

    cfg = _config_numbers()
    css = read_text("solution/styles.css")
    require(f"max-width: {cfg['compact']}px" in css, "styles.css compact breakpoint differs from CONFIG.breakpoints.compact")
    require(f"max-width: {cfg['narrow']}px" in css, "styles.css narrow breakpoint differs from CONFIG.breakpoints.narrow")
    config_js = read_text("solution/config.js")
    for token in ("DEFAULTS_ROLLBACK", "firstFrameMedianMsMax", "errorRateMax", "resolveDefaults"):
        require(token in config_js, f"config.js missing {token}")
    build_readme = read_text("solution/README.build.md")
    for token in ("2000", "30", "0.05", "DEFAULTS_ROLLBACK", "?material="):
        require(token in build_readme, f"README.build.md missing config/rollback documentation: {token}")

    return (
        f"topic={EXPECTED_TOPIC} slug={manifest['slug']} "
        f"breakpoints={cfg['compact']}/{cfg['narrow']} external_refs=0 collision_markers=0"
    )


CHECKS = [
    ("four parts complete + binary assets valid", check_four_parts_and_assets),
    ("rubric three dimensions + binary criteria", check_rubric),
    ("asset license + rewrite/train flags + hashes", check_license),
    ("scenario identity + uniqueness + config carrier", check_identity_and_config),
]


def main() -> int:
    passed = 0
    try:
        for index, (name, fn) in enumerate(CHECKS, start=1):
            detail = fn()
            passed += 1
            print(f"[check {index}/4] PASS {name}: {detail}")
    except CheckFailure as exc:
        print(f"[check {passed + 1}/4] FAIL {CHECKS[passed][0]}: {exc}")
        print(f"{passed} passed, {len(CHECKS) - passed} failed")
        return 1
    print(f"{passed} passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
