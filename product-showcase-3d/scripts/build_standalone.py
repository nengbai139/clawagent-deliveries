#!/usr/bin/env python3
"""Generate solution/standalone.html: a zero-dependency single-file build for file://.

Usage (developer-time only; the reviewer does NOT need to run this):
  python3 scripts/build_standalone.py
  python3 scripts/build_standalone.py --esbuild-path /path/to/esbuild

It bundles solution/main.js + ./config.js + ./logic.js + vendored Three.js 0.160.0
(MIT) with esbuild into one classic IIFE script, embeds style.css, and embeds
assets/model.glb + the three texture PNGs as base64 data URLs under
window.__SHOWCASE_EMBEDDED__. Offline friendly: no external URL is loaded.
"""
from __future__ import annotations

import argparse
import base64
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SOLUTION = PACKAGE_ROOT / "solution"
ASSETS = PACKAGE_ROOT / "assets"
OUT_FILE = SOLUTION / "standalone.html"
ESBUILD_VERSION = "0.24.0"

EMBED_FILES = [
    ("model.glb", "model/gltf-binary"),
    ("textures/ceramic-mist.png", "image/png"),
    ("textures/walnut-grain.png", "image/png"),
    ("textures/brushed-steel.png", "image/png"),
]


def find_esbuild(explicit: str | None) -> list[str]:
    if explicit:
        return [explicit]
    local = PACKAGE_ROOT / "node_modules" / ".bin" / "esbuild"
    if local.exists():
        return [str(local)]
    npx = shutil.which("npx")
    if npx:
        return [npx, "--yes", f"esbuild@{ESBUILD_VERSION}"]
    sys.exit("esbuild not found: pass --esbuild-path or install npx (Node.js)")


def run_esbuild(cmd_prefix: list[str], out_file: Path) -> None:
    cmd = cmd_prefix + [
        str(SOLUTION / "main.js"),
        "--bundle",
        "--format=iife",
        "--minify",
        "--target=es2020",
        "--alias:three=./solution/vendor/three.module.min.js",
        f"--outfile={out_file}",
        "--log-level=warning",
        "--banner:js=/*! Bundled for solution/standalone.html from solution/main.js (source of truth). Three.js 0.160.0 MIT, see solution/vendor/THREE.LICENSE.txt. */",
    ]
    result = subprocess.run(cmd, cwd=PACKAGE_ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        sys.exit(f"esbuild failed with exit code {result.returncode}")
    if result.stderr.strip():
        sys.stderr.write(result.stderr)


def embed_assets() -> str:
    lines = ["window.__SHOWCASE_EMBEDDED__ = {"]
    for rel, mime in EMBED_FILES:
        raw = (ASSETS / rel).read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        lines.append(f"  {rel!r}: 'data:{mime};base64,{b64}',")
    lines.append("};")
    return "\n".join(lines)


def strip_block(html: str, start_marker: str) -> str:
    start = html.find(start_marker)
    if start == -1:
        sys.exit(f"index.html: block not found: {start_marker!r}")
    end = html.find("</script>", start)
    if end == -1:
        sys.exit(f"index.html: closing </script> not found for {start_marker!r}")
    end += len("</script>")
    # also swallow the trailing newline
    if end < len(html) and html[end] == "\n":
        end += 1
    return html[:start] + html[end:]


def build_standalone(esbuild_path: str | None = None) -> Path:
    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    style_css = (SOLUTION / "styles.css").read_text(encoding="utf-8")

    with tempfile.TemporaryDirectory(prefix="kern01-standalone-") as tmp:
        bundle_path = Path(tmp) / "main.bundle.js"
        run_esbuild(find_esbuild(esbuild_path), bundle_path)
        bundle_js = bundle_path.read_text(encoding="utf-8")

    html = index_html
    link_tag = '  <link rel="stylesheet" href="./styles.css">'
    if link_tag not in html:
        sys.exit("index.html: stylesheet link tag not found")
    html = html.replace(link_tag, f"  <style>\n{style_css}\n  </style>")

    html = strip_block(html, "  <script>\n    // 直接双击 index.html")
    html = strip_block(html, '  <script type="importmap">')

    module_tag = '  <script type="module" src="./main.js"></script>'
    if module_tag not in html:
        sys.exit("index.html: module script tag not found")
    inline = (
        "  <script>\n"
        + embed_assets()
        + "\n  </script>\n"
        + "  <script>\n"
        + bundle_js
        + "\n  </script>"
    )
    html = html.replace(module_tag, inline)
    if '<script type="module"' in html or 'type="importmap"' in html:
        sys.exit("standalone.html still contains module/importmap scripts")

    OUT_FILE.write_text(html, encoding="utf-8")
    return OUT_FILE


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esbuild-path", default=None)
    args = parser.parse_args()
    out = build_standalone(args.esbuild_path)
    print(f"wrote {out.relative_to(PACKAGE_ROOT)} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
