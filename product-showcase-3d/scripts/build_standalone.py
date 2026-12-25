#!/usr/bin/env python3
"""Bundle solution/main.js + vendored Three.js + assets into solution/standalone.html.

The result is a single self-contained HTML file that works over file:// (double-click).
Requires Node.js + npx (esbuild is fetched on demand; only needed when rebuilding).

Usage:
  python3 product-showcase-3d/scripts/build_standalone.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SOLUTION = PACKAGE_ROOT / "solution"
SCRIPTS = PACKAGE_ROOT / "scripts"
ESBUILD_VERSION = "0.21.5"


def main() -> int:
    if shutil.which("npx") is None:
        print("npx not found; cannot rebuild standalone.html", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory() as tmp:
        bundle_path = Path(tmp) / "bundle.js"
        cmd = [
            "npx",
            "--yes",
            f"esbuild@{ESBUILD_VERSION}",
            str(SCRIPTS / "standalone_entry.js"),
            "--bundle",
            "--format=esm",
            "--target=es2022",
            "--minify",
            "--loader:.glb=dataurl",
            "--loader:.png=dataurl",
            "--alias:three=./solution/vendor/three.module.min.js",
            "--alias:three/addons=./solution/vendor/addons",
            f"--outfile={bundle_path}",
        ]
        result = subprocess.run(cmd, cwd=PACKAGE_ROOT, capture_output=True, text=True)
        if result.returncode != 0:
            print(result.stdout)
            print(result.stderr, file=sys.stderr)
            return result.returncode
        bundle = bundle_path.read_text(encoding="utf-8").replace("</script", "<\\/script")

    index_html = (SOLUTION / "index.html").read_text(encoding="utf-8")
    css = (SOLUTION / "styles.css").read_text(encoding="utf-8")

    importmap = """    <script type="importmap">
      {
        "imports": {
          "three": "./vendor/three.module.min.js",
          "three/addons/": "./vendor/addons/"
        }
      }
    </script>
"""
    link = '    <link rel="stylesheet" href="./styles.css" />\n'
    module_script = '    <script type="module" src="./main.js"></script>\n'
    file_guard = """    <script>
      // file:// cannot load ES modules or fetch assets; jump to the self-contained bundle.
      if (window.location.protocol === 'file:') {
        window.location.replace('./standalone.html');
      }
    </script>
"""

    for needle in (link, importmap, module_script, file_guard):
        if needle not in index_html:
            print(f"index.html marker missing: {needle[:48]!r}", file=sys.stderr)
            return 1

    standalone = index_html
    standalone = standalone.replace(link, f"    <style>\n{css}\n    </style>\n")
    standalone = standalone.replace(importmap, "")
    standalone = standalone.replace(file_guard, "")
    standalone = standalone.replace(
        module_script, f"    <script type=\"module\">\n{bundle}\n    </script>\n"
    )
    standalone = standalone.replace(
        "<title>HALO 01 桌面氛围灯 · 3D 产品展示（#03803）</title>",
        "<title>HALO 01 桌面氛围灯 · 3D 产品展示（#03803）· 单文件离线版</title>",
    )
    out_path = SOLUTION / "standalone.html"
    out_path.write_text(standalone, encoding="utf-8")
    print(f"wrote {out_path.relative_to(PACKAGE_ROOT)} ({out_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
