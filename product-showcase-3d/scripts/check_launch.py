#!/usr/bin/env python3
"""Launch check for the HALO 01 reference solution (stdlib entry).

What it does:
  1. starts a clean static HTTP server rooted at product-showcase-3d/ (default
     port 8000, matching every README; pass --port 0 for an ephemeral port);
  2. fetches every required asset/module over HTTP and validates bytes;
  3. loads solution/index.html in a headless runtime and verifies:
       - WebGL context created (and WebGL-unavailable path shows error state)
       - model loaded with all named nodes
       - interaction handlers bound and material/color/keyboard/reset work
       - first-frame metric is finite and thresholds pass
  4. prints `launch ok` on success.

Backend selection:
  * Playwright + Chromium when available (`pip install playwright` +
    `playwright install chromium`) -> real headless browser;
  * otherwise Node.js v20+ headless DOM/WebGL probe (scripts/headless_probe.mjs),
    which imports the same ES modules, loads the GLB/PNG over HTTP and
    exercises the real handlers.
  * `--require-browser` makes a missing real browser a hard failure.

Usage:
  python3 scripts/check_launch.py
  python3 scripts/check_launch.py --port 0
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SOLUTION = PACKAGE_ROOT / "solution"
ASSETS = PACKAGE_ROOT / "assets"
PROBE_JS = PACKAGE_ROOT / "scripts" / "headless_probe.mjs"
DEFAULT_PORT = 8000
REQUIRED_NODES = ["Base", "BaseTrim", "Switch", "Stem", "Joint", "Arm", "ArmJoint", "Shade", "Bulb"]
REQUIRED_HANDLERS = [
    "materialButtons",
    "colorButtons",
    "resetButton",
    "orbitControls",
    "keyboard",
    "resize",
    "errorListeners",
]
HTTP_PATHS = [
    ("/solution/index.html", "text/html"),
    ("/solution/styles.css", "text/css"),
    ("/solution/main.js", "javascript"),
    ("/solution/config.js", "javascript"),
    ("/solution/metrics.js", "javascript"),
    ("/solution/standalone.html", "text/html"),
    ("/solution/vendor/three.module.min.js", "javascript"),
    ("/solution/vendor/addons/controls/OrbitControls.js", "javascript"),
    ("/solution/vendor/addons/loaders/GLTFLoader.js", "javascript"),
    ("/solution/vendor/addons/utils/BufferGeometryUtils.js", "javascript"),
    ("/assets/product-model.glb", "octet-stream"),
    ("/assets/texture-diffuse.png", "image/png"),
    ("/manifest.json", "json"),
]


class LaunchFailure(AssertionError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise LaunchFailure(message)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - stdlib signature
        pass


class StaticServer:
    def __init__(self, port: int) -> None:
        handler = functools.partial(_QuietHandler, directory=str(PACKAGE_ROOT))
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> "StaticServer":
        self.thread.start()
        return self

    def __exit__(self, *exc_info) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


def fetch(base_url: str, path: str) -> tuple[int, str, bytes]:
    request = urllib.request.Request(f"{base_url}{path}", headers={"Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Content-Type", ""), error.read()


def verify_http(base_url: str) -> dict:
    details = {}
    for path, expected_type in HTTP_PATHS:
        status, content_type, body = fetch(base_url, path)
        require(status == 200, f"HTTP {status} for {path}")
        require(len(body) > 0, f"empty response for {path}")
        type_ok = expected_type in content_type
        if expected_type == "javascript" and "ecmascript" in content_type:
            type_ok = True
        if expected_type == "octet-stream" and "gltf" in content_type:
            type_ok = True
        require(type_ok, f"{path}: content-type {content_type!r} lacks {expected_type!r}")
        details[path] = len(body)
    _, _, glb = fetch(base_url, "/assets/product-model.glb")
    require(glb[:4] == b"glTF", "product-model.glb served without glTF magic")
    _, _, png = fetch(base_url, "/assets/texture-diffuse.png")
    require(png[:8] == b"\x89PNG\r\n\x1a\n", "texture-diffuse.png served without PNG signature")
    _, _, manifest_raw = fetch(base_url, "/manifest.json")
    manifest = json.loads(manifest_raw.decode("utf-8"))
    require(manifest.get("topic_id") == "#03803", "manifest topic_id mismatch over HTTP")
    require(manifest.get("assets", {}).get("product-model.glb", {}).get("nodes", []), "manifest nodes missing")
    return details


def _validate_probe_result(result: dict, label: str, expect_material: str, expect_color: str) -> None:
    require(result.get("ok") is True, f"{label}: probe failed: {result.get('failures')}")
    state = result.get("state") or {}
    require(state.get("ready") is True, f"{label}: page not ready")
    require(state.get("webgl") is True, f"{label}: WebGL context missing")
    require(state.get("modelLoaded") is True, f"{label}: model not loaded")
    require(state.get("modelNodes"), f"{label}: model nodes empty")
    missing_nodes = [name for name in REQUIRED_NODES if name not in state["modelNodes"]]
    require(not missing_nodes, f"{label}: missing model nodes {missing_nodes}")
    bound = state.get("handlersBound") or {}
    for key in REQUIRED_HANDLERS:
        require(bound.get(key) is True, f"{label}: handler not bound: {key}")
    require(state.get("material") == expect_material, f"{label}: material {state.get('material')}")
    require(state.get("color") == expect_color, f"{label}: color {state.get('color')}")
    metrics = state.get("metrics") or {}
    require(isinstance(metrics.get("firstFrameMs"), (int, float)), f"{label}: firstFrameMs invalid")
    require(metrics.get("errors") == 0, f"{label}: errors={metrics.get('errors')}")
    require((metrics.get("evaluation") or {}).get("firstFramePass") is True, f"{label}: first frame budget failed")


EXPECT_MATERIAL = "matte"
EXPECT_COLOR = "warm"


def run_node_probe(base_url: str, timeout_ms: int) -> dict:
    node = shutil.which("node")
    require(node is not None, "node not found and Playwright is unavailable")
    require(PROBE_JS.is_file(), f"missing probe script: {PROBE_JS}")

    def run(search: str, extra: list[str], expect_material: str, expect_color: str) -> dict:
        cmd = [
            node,
            str(PROBE_JS),
            "--base-url",
            base_url,
            "--search",
            search,
            "--expect-material",
            expect_material,
            "--expect-color",
            expect_color,
            "--timeout-ms",
            str(timeout_ms),
            *extra,
        ]
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_ms / 1000 + 20)
        output_line = None
        for line in completed.stdout.splitlines():
            if line.startswith("PROBE_RESULT "):
                output_line = line[len("PROBE_RESULT ") :]
        if output_line is None:
            raise LaunchFailure(
                f"headless probe produced no result (exit {completed.returncode}): "
                f"{completed.stderr[-500:]}"
            )
        return json.loads(output_line)

    default = run("", [], EXPECT_MATERIAL, EXPECT_COLOR)
    _validate_probe_result(default, "default probe", EXPECT_MATERIAL, EXPECT_COLOR)

    override = run("?material=metal&color=cool", [], "metal", "cool")
    _validate_probe_result(override, "query override probe", "metal", "cool")

    no_webgl = run("", ["--no-webgl"], EXPECT_MATERIAL, EXPECT_COLOR)
    require(no_webgl.get("ok") is True, f"no-webgl probe failed: {no_webgl.get('failures')}")
    error_state = no_webgl.get("state") or {}
    require(error_state.get("failed") is True, "no-webgl: failed flag not set")
    require(error_state.get("webgl") is False, "no-webgl: webgl flag should be false")
    require((error_state.get("ui") or {}).get("bodyState") == "error", "no-webgl: body state != error")
    require((error_state.get("ui") or {}).get("errorPanelVisible") is True, "no-webgl: error panel hidden")
    require("WebGL" in ((error_state.get("ui") or {}).get("errorMessage") or ""), "no-webgl: error message lacks WebGL")

    missing_handlers = [k for k in REQUIRED_HANDLERS if not (default["state"]["handlersBound"].get(k) is True)]
    return {
        "backend": "node-headless-probe",
        "state": default["state"],
        "override_state": override["state"],
        "no_webgl_state": error_state,
        "missing_handlers": missing_handlers,
        "node_version": subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip(),
    }


def run_playwright_probe(base_url: str, timeout_ms: int) -> dict:
    from playwright.sync_api import sync_playwright  # type: ignore

    def evaluate_state(page) -> dict:
        return page.evaluate("() => window.__showcase.getState()")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=[
                "--use-gl=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
                "--disable-dev-shm-usage",
            ],
        )
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.goto(f"{base_url}/solution/index.html", wait_until="load")
        page.wait_for_function(
            "() => window.__showcase && (window.__showcase.getState().ready || window.__showcase.getState().failed)",
            timeout=timeout_ms,
        )
        page.wait_for_timeout(300)
        initial = evaluate_state(page)
        require(initial.get("ready") is True, f"browser: not ready: {initial.get('ui')}")
        require(initial.get("webgl") is True, "browser: WebGL context missing")
        require(initial.get("modelLoaded") is True, "browser: model not loaded")
        missing_nodes = [name for name in REQUIRED_NODES if name not in initial.get("modelNodes", [])]
        require(not missing_nodes, f"browser: missing model nodes {missing_nodes}")
        for key in REQUIRED_HANDLERS:
            require(initial["handlersBound"].get(key) is True, f"browser: handler not bound: {key}")
        for material in ("metal", "walnut", "matte"):
            page.click(f'button[data-material="{material}"]')
            after = evaluate_state(page)
            require(after["material"] == material, f"browser: material click {material} failed")
            require(after["ui"]["materialPressed"] == [material], f"browser: aria-pressed {material} failed")
        for color in ("neutral", "cool", "warm"):
            page.click(f'button[data-color="{color}"]')
            after = evaluate_state(page)
            require(after["color"] == color, f"browser: color click {color} failed")
            require(after["ui"]["colorPressed"] == [color], f"browser: color aria-pressed {color} failed")
        page.focus("#scene-canvas")
        page.keyboard.press("ArrowRight")
        rotated = evaluate_state(page)["camera"]["position"]
        page.keyboard.press("r")
        reset_state = evaluate_state(page)
        require(rotated != initial["camera"]["position"], "browser: ArrowRight did not rotate")
        for a, b in zip(reset_state["camera"]["position"], initial["camera"]["position"]):
            require(abs(a - b) < 1e-3, "browser: R did not reset camera")

        override_page = context.new_page()
        override_page.goto(f"{base_url}/solution/index.html?material=metal&color=cool", wait_until="load")
        override_page.wait_for_function("() => window.__showcase && window.__showcase.getState().ready", timeout=timeout_ms)
        override_state = evaluate_state(override_page)
        require(override_state["material"] == "metal" and override_state["color"] == "cool", "browser: query override failed")

        error_page = context.new_page()
        error_page.add_init_script("HTMLCanvasElement.prototype.getContext = function () { return null; };")
        error_page.goto(f"{base_url}/solution/index.html", wait_until="load")
        error_page.wait_for_function("() => window.__showcase && window.__showcase.getState().failed", timeout=timeout_ms)
        error_state = evaluate_state(error_page)
        require(error_state["ui"]["bodyState"] == "error", "browser: no-webgl body state != error")
        require(error_state["ui"]["errorPanelVisible"] is True, "browser: no-webgl error panel hidden")
        require("WebGL" in error_state["ui"]["errorMessage"], "browser: no-webgl error message lacks WebGL")
        browser.close()

    return {
        "backend": "playwright-chromium",
        "state": initial,
        "override_state": override_state,
        "no_webgl_state": error_state,
        "missing_handlers": [],
    }


def main() -> int:
    global EXPECT_MATERIAL, EXPECT_COLOR
    parser = argparse.ArgumentParser(description="Launch-check HALO 01 reference solution")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="static server port (0 = ephemeral)")
    parser.add_argument("--timeout-ms", type=int, default=15000)
    parser.add_argument("--require-browser", action="store_true", help="fail if Playwright Chromium is unavailable")
    args = parser.parse_args()
    EXPECT_MATERIAL = "matte"
    EXPECT_COLOR = "warm"

    try:
        with StaticServer(args.port) as server:
            base_url = f"http://127.0.0.1:{server.port}"
            print(f"[launch] static server: {base_url} (root={PACKAGE_ROOT.name}/, port={server.port})")
            http_sizes = verify_http(base_url)
            print(f"[launch] http assets ok: {len(http_sizes)}/{len(HTTP_PATHS)} resources 200")

            backend = None
            probe = None
            try:
                import playwright  # noqa: F401

                probe = run_playwright_probe(base_url, args.timeout_ms)
                backend = "playwright-chromium"
            except LaunchFailure:
                raise
            except Exception as error:  # ImportError or missing browser binary
                if args.require_browser:
                    raise LaunchFailure(f"real browser required but unavailable: {error}") from error
                print(f"[launch] Playwright unavailable ({type(error).__name__}); falling back to Node headless DOM/WebGL probe")
            if probe is None:
                probe = run_node_probe(base_url, args.timeout_ms)
                backend = probe["backend"]

            state = probe["state"]
            override_state = probe["override_state"]
            no_webgl = probe["no_webgl_state"]
            print(
                f"[launch] backend={backend} "
                f"node={probe.get('node_version', 'n/a')} "
                f"webgl={state['webgl']} ready={state['ready']} "
                f"model_nodes={len(state['modelNodes'])} nodes_ok={len(REQUIRED_NODES)}/"
                f"{len(REQUIRED_NODES)} handlers={len(REQUIRED_HANDLERS)}/{len(REQUIRED_HANDLERS)}"
            )
            print(
                f"[launch] interactions: material={state['material']} color={state['color']} "
                f"query_override=({override_state['material']},{override_state['color']}) "
                f"first_frame_ms={state['metrics']['firstFrameMs']:.1f} "
                f"fps_p95={state['metrics']['fpsP95']:.1f} "
                f"error_rate={state['metrics']['errorRate']:.3f} "
                f"errors={state['metrics']['errors']}"
            )
            print(
                f"[launch] error-state: body={no_webgl['ui']['bodyState']} "
                f"panel_visible={no_webgl['ui']['errorPanelVisible']} "
                f"message={no_webgl['ui']['errorMessage']!r}"
            )
        print("launch ok")
        return 0
    except LaunchFailure as failure:
        print(f"[launch] FAIL: {failure}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
