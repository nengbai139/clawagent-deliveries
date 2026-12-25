"""Delivery self-checks for task #11714 / #02703 (icon microinteraction).

Run from icon-microinteraction/:
    python3 -m pytest scripts/test_delivery.py -q

7 tests map to the 5 acceptance criteria plus clean-environment startup and
quantitative-threshold computability. Only Python stdlib + pytest are required;
when Node 18+ is on PATH the real solution/interactions.js state machine is also
driven with a fake/real clock (no browser or npm install needed).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import struct
import subprocess
import threading
import urllib.request
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin

import pytest

TEST_DIR = Path(__file__).resolve().parent
PKG_DIR = TEST_DIR.parent
REPO_DIR = PKG_DIR.parent
SOLUTION = PKG_DIR / "solution"
ASSETS = PKG_DIR / "assets"
NODE = shutil.which("node")

REQUIRED_FILES = [
    "README.md",
    "requirements/brief.md",
    "assets/reference.png",
    "assets/icons.svg",
    "assets/LICENSE.assets.md",
    "solution/index.html",
    "solution/styles.css",
    "solution/interactions.js",
    "solution/README.build.md",
    "rubric/rubric.md",
    "scripts/test_delivery.py",
]
ICON_IDS = ["bell", "heart", "star", "send"]
# Built by concatenation so this test file itself does not trip the leak scan.
ABS_PATH_MARKERS = ("/" + "data/clawagent", "clawagent-" + "work-")
EXPECTED_CONFIG = {
    "LONG_PRESS_MS": 450,
    "BOUNCE_MS": 600,
    "ERROR_MS": 800,
    "CLICK_SCALE_MS": 220,
    "HOVER_MS": 180,
    "FRAME_SAMPLE_SIZE": 100,
    "P95_THRESHOLD_MS": 1200,
    "MEDIAN_THRESHOLD_MS": 600,
    "ABNORMAL_FRAME_MS": 1200,
    "MAX_ERROR_RATE": 0,
}


def read_text(rel: str | Path) -> str:
    path = rel if isinstance(rel, Path) else PKG_DIR / rel
    return path.read_text(encoding="utf-8")


def png_header(path: Path) -> tuple[int, int]:
    raw = path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    width, height = struct.unpack(">II", raw[16:24])
    return width, height


def svg_symbol_ids(path: Path) -> list[str]:
    root = ET.parse(path).getroot()
    ids = []
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "symbol" and "id" in el.attrib:
            ids.append(el.attrib["id"])
    return ids


def parse_js_config(js: str) -> dict[str, int | float]:
    match = re.search(r"const CONFIG = Object\.freeze\(\{(.*?)\}\);", js, re.S)
    assert match, "CONFIG object not found in interactions.js"
    out: dict[str, int | float] = {}
    for key, raw in re.findall(r"(\w+):\s*(-?\d+(?:\.\d+)?)", match.group(1)):
        out[key] = float(raw) if "." in raw else int(raw)
    return out


def parse_md_tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    tables: list[tuple[list[str], list[list[str]]]] = []
    block: list[list[str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            block.append([c.strip() for c in stripped.strip("|").split("|")])
        elif block:
            tables.append(_finish_table(block))
            block = []
    if block:
        tables.append(_finish_table(block))
    return tables


def _finish_table(block: list[list[str]]):
    header = block[0]
    rows = [r for r in block[1:] if not all(re.fullmatch(r":?-{3,}:?", c) for c in r)]
    return header, rows


def rubric_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for header, body in parse_md_tables(read_text("rubric/rubric.md")):
        for cells in body:
            if len(cells) >= 6 and re.fullmatch(r"[VFQ]\d+", cells[1]):
                rows.append(
                    {
                        "dim": cells[0],
                        "id": cells[1],
                        "req": cells[2],
                        "cond": cells[3],
                        "method": cells[4],
                        "result": cells[5],
                        "header": "|".join(header),
                    }
                )
    return rows


def license_rows() -> dict[str, dict[str, str]]:
    for header, body in parse_md_tables(read_text("assets/LICENSE.assets.md")):
        if "文件名" in header[0] and any("训练" in c for c in header):
            out: dict[str, dict[str, str]] = {}
            for cells in body:
                row = dict(zip(header, cells))
                name = row.get("文件名", "").strip("` ")
                out[name] = {k.strip(): v.strip("` ") for k, v in row.items()}
            return out
    raise AssertionError("asset license table not found")


class _RefCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[dict] = []
        self.refs: list[tuple[str, str, dict]] = []
        self.ids: list[str] = []

    def handle_starttag(self, tag, attrs):
        attr = {k: (v or "") for k, v in attrs}
        self.tags.append({"tag": tag, "attrs": attr})
        if attr.get("id"):
            self.ids.append(attr["id"])
        for key in ("href", "src"):
            if key in attr and attr[key]:
                self.refs.append((tag, attr[key], attr))
        self.handle_startendtag(tag, attrs)

    def handle_startendtag(self, tag, attrs):
        pass


def parse_html(html: str) -> _RefCollector:
    collector = _RefCollector()
    collector.feed(html)
    collector.close()
    return collector


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - stdlib signature
        return


@contextmanager
def serve_directory(directory: Path):
    handler = lambda *args, **kwargs: _QuietHandler(*args, directory=str(directory), **kwargs)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def fetch(url: str) -> tuple[int, str, bytes]:
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.headers.get("Content-Type", ""), response.read()


def run_node_script(script: str, arg: Path) -> dict:
    proc = subprocess.run(
        [NODE, "-e", script, str(arg)],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(PKG_DIR),
    )
    assert proc.returncode == 0, f"node failed: {proc.stderr}\n{proc.stdout}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


NODE_STATE_HARNESS = r"""
const lib = require(process.argv[1]);
const { IconStateMachine, FrameProbe, median, p95, summarizeFrames, CONFIG, STATES } = lib;

class FakeClock {
  constructor() { this.t = 0; this.seq = 0; this.timers = []; }
  now() { return this.t; }
  setTimeout(fn, ms) {
    const id = ++this.seq;
    const at = this.t + (ms > 0 ? ms : 0.001);
    this.timers.push({ id, at, fn });
    return id;
  }
  clearTimeout(id) { this.timers = this.timers.filter((x) => x.id !== id); }
  advance(ms) {
    const target = this.t + ms;
    for (;;) {
      let next = null;
      for (const t of this.timers) {
        if (t.at <= target + 1e-9 && (!next || t.at < next.at || (t.at === next.at && t.id < next.id))) next = t;
      }
      if (!next) break;
      this.timers = this.timers.filter((x) => x !== next);
      this.t = next.at;
      next.fn();
    }
    this.t = target;
  }
}

function makeMachine(extra = {}) {
  const clock = new FakeClock();
  const events = [];
  const machine = new IconStateMachine(Object.assign({
    id: 'test',
    now: () => clock.now(),
    scheduler: clock,
    onAction: (type) => events.push(type)
  }, extra));
  return { clock, machine, events };
}

const results = {};

// R2 hover
{
  const { machine } = makeMachine();
  machine.pointerEnter();
  const afterEnter = machine.state;
  machine.pointerLeave();
  results.hover = { afterEnter, afterLeave: machine.state };
}

// R3 short press (<450ms) toggles selected, leaves active after 220ms
{
  const { clock, machine, events } = makeMachine();
  machine.pointerEnter();
  machine.pointerDown();
  clock.advance(200);
  const mid = machine.state;
  machine.pointerUp();
  const selected = machine.selected;
  const afterUp = machine.state;
  clock.advance(220);
  results.click = { mid, selected, afterUp, afterSettle: machine.state, events };
}

// R4 long press >=450ms -> longpress, reset selected, bounceEnd at 1050ms, no click
{
  const { clock, machine, events } = makeMachine();
  machine.pointerEnter();
  machine.pointerDown();
  clock.advance(449);
  const before = machine.state;
  clock.advance(1);
  const during = { state: machine.state, selected: machine.selected };
  machine.pointerUp();
  clock.advance(550);
  const midState = machine.state;
  clock.advance(50);
  results.longpress = {
    before, during, midState,
    stateAfter: machine.state,
    selectedAfter: machine.selected,
    durations: machine.lastDurations,
    events,
    noClick: events.indexOf('click') === -1
  };
}

// R3/R4 release after long press must not click
{
  const { clock, machine, events } = makeMachine();
  machine.pointerEnter();
  machine.pointerDown();
  clock.advance(450);
  machine.pointerUp();
  const releaseState = machine.state;
  const releaseSelected = machine.selected;
  clock.advance(600);
  results.longpressRelease = {
    releaseState,
    releaseSelected,
    stateAfter: machine.state,
    events,
    noClick: events.indexOf('click') === -1
  };
}

// R5 pointerleave before 450ms cancels
{
  const { clock, machine, events } = makeMachine();
  machine.pointerEnter();
  machine.pointerDown();
  clock.advance(449);
  machine.pointerLeave();
  const stateAfterLeave = machine.state;
  clock.advance(1000);
  results.cancelLeave = { stateAfterLeave, stateAfterWait: machine.state, events };
}

// R5 Escape cancels
{
  const { clock, machine, events } = makeMachine();
  machine.pointerEnter();
  machine.pointerDown();
  clock.advance(100);
  machine.keyDown('Escape');
  clock.advance(1000);
  results.cancelEscape = { state: machine.state, selected: machine.selected, events };
}

// R6 keyboard Enter click + Escape
{
  const { clock, machine, events } = makeMachine();
  machine.pointerEnter();
  machine.keyDown('Enter');
  const selected = machine.selected;
  const afterPress = machine.state;
  clock.advance(220);
  results.keyboard = { selected, afterPress, afterSettle: machine.state, events };
}

// R8 error state, aria/performance mark, auto recovery after 800ms
{
  const clock = new FakeClock();
  const events = [];
  const machine = new IconStateMachine({
    id: 'heart',
    now: () => clock.now(),
    scheduler: clock,
    onAction: (type) => {
      events.push(type);
      if (type === 'click') throw new Error('boom');
    }
  });
  machine.pointerEnter();
  machine.pointerDown();
  machine.pointerUp();
  const errorState = machine.state;
  const errorCount = machine.errorCount;
  const marks = performance.getEntriesByType('mark').map((m) => m.name);
  clock.advance(800);
  results.error = {
    errorState,
    errorCount,
    markRecorded: marks.indexOf('icon-micro:error:heart') !== -1,
    stateAfterRecover: machine.state,
    events
  };
}

// R7 reduced motion: threshold still 450ms, bounce completes without waiting
{
  const clock = new FakeClock();
  const machine = new IconStateMachine({
    id: 'star', reducedMotion: true, now: () => clock.now(), scheduler: clock
  });
  machine.pointerEnter();
  machine.pointerDown();
  clock.advance(449);
  const before = machine.state;
  clock.advance(1);
  const afterLongPress = machine.state;
  machine.pointerUp();
  clock.advance(0.001);
  results.reduced = {
    before,
    afterLongPress,
    stateAfterBounce: machine.state,
    durations: machine.lastDurations,
    totalMs: machine.getMetrics().longPressTotalMs
  };
}

// Pure statistics helpers
{
  const intervals = Array.from({ length: 100 }, (_, i) => 16 + (i % 5));
  const withAbnormal = intervals.map((v, i) => (i === 0 ? 1500 : v));
  const probe = new FrameProbe({ limit: 100 });
  for (let i = 0; i < 101; i += 1) probe.tick(i * 16.7);
  results.stats = {
    median3: median([1048, 1052, 1050]),
    p95: p95(intervals),
    summary: summarizeFrames(intervals),
    abnormalSummary: summarizeFrames(withAbnormal),
    probe: probe.summary(),
    states: Array.from(STATES),
    config: CONFIG
  };
}

console.log(JSON.stringify(results));
"""


# ---------------------------------------------------------------------------
# Acceptance criterion 1: four parts present in one directory/repository
# ---------------------------------------------------------------------------
def test_four_parts_present():
    assert (REPO_DIR / "icon-microinteraction").is_dir()
    for rel in REQUIRED_FILES:
        path = PKG_DIR / rel
        assert path.is_file(), f"missing deliverable: {rel}"
        assert path.stat().st_size > 0, f"empty deliverable: {rel}"

    # Input assets are real files with expected geometry.
    assert png_header(ASSETS / "reference.png") == (960, 540)
    assert svg_symbol_ids(ASSETS / "icons.svg") == [
        "icon-bell", "icon-heart", "icon-star", "icon-send"
    ]
    assert (PKG_DIR / "scripts" / "generate_reference.py").is_file()
    assert (PKG_DIR / "scripts" / "measure_interaction.js").is_file()

    # Brief has numbered requirements R1..R10; rubric has a table.
    brief = read_text("requirements/brief.md")
    for i in range(1, 11):
        assert re.search(rf"\| R{i} \|", brief), f"brief missing R{i}"
    assert "原始需求" in brief and "输入素材" in brief
    assert "| 维度 | 编号 |" in read_text("rubric/rubric.md")

    # README links resolve to real paths inside the single package directory.
    readme = read_text("README.md")
    links = re.findall(r"\]\(([^)]+)\)", readme)
    assert links, "README has no navigation links"
    for link in links:
        if link.startswith(("http://", "https://", "#")):
            continue
        target = link.split("#", 1)[0]
        assert (PKG_DIR / target).exists(), f"README link missing: {link}"

    # No build-machine absolute paths leaked into package text files.
    for path in PKG_DIR.rglob("*"):
        if path.is_file() and path.suffix in {".md", ".html", ".css", ".js", ".py", ".svg"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for marker in ABS_PATH_MARKERS:
                assert marker not in text, f"absolute path leaked in {path.name}"


# ---------------------------------------------------------------------------
# Acceptance criterion 2: solution matches brief item by item
# ---------------------------------------------------------------------------
def test_brief_to_behavior():
    html = read_text("solution/index.html")
    css = read_text("solution/styles.css")
    js = read_text("solution/interactions.js")

    # R1: four tiles, external symbol refs, fallback symbols, ARIA labels.
    collector = parse_html(html)
    tiles = [t for t in collector.tags if t["tag"] == "button" and "icon-tile" in t["attrs"].get("class", "")]
    assert [t["attrs"]["data-icon-id"] for t in tiles] == ICON_IDS
    for tile in tiles:
        attrs = tile["attrs"]
        icon = attrs["data-icon-id"]
        assert attrs["data-state"] == "idle"
        assert attrs["data-selected"] == "false"
        assert attrs["aria-pressed"] == "false"
        assert attrs["aria-label"].strip()
    uses = [t for t in collector.tags if t["tag"] == "use"]
    assert [u["attrs"]["href"] for u in uses] == [
        f"../assets/icons.svg#icon-{icon}" for icon in ICON_IDS
    ]
    assert [u["attrs"]["data-fallback-href"] for u in uses] == [
        f"#local-icon-{icon}" for icon in ICON_IDS
    ]
    assert svg_symbol_ids(ASSETS / "icons.svg") == [f"icon-{i}" for i in ICON_IDS]
    for icon in ICON_IDS:
        assert f'id="local-icon-{icon}"' in html

    # R2/R3/R4/R7: CSS state selectors and reduced-motion fallback.
    for state in ("hover", "active", "longpress", "error"):
        assert f'.icon-tile[data-state="{state}"]' in css
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "animation: none !important" in css
    assert "transition-duration: 0.01ms !important" in css
    assert "var(--scale-active)" in css
    assert "var(--duration-bounce)" in css

    # R5/R6/R8/R10: JS machine, keyboard, reduced motion, error mark, config.
    for state in ("idle", "hover", "active", "longpress", "error"):
        assert f"'{state}'" in js
    assert "matchMedia('(prefers-reduced-motion: reduce)')" in js
    assert "performance.mark" in js
    assert "icon-micro:error:" in js
    assert "pointerdown" in js and "pointerup" in js and "pointerleave" in js
    assert "pointercancel" in js
    assert "keydown" in js and "Escape" in js and "Enter" in js
    assert "location.protocol === 'file:'" in js
    assert "try {" in js and "catch (err)" in js
    assert parse_js_config(js) == EXPECTED_CONFIG

    # Dynamic behavior: drive the real state machine in Node when available.
    if NODE:
        results = run_node_script(NODE_STATE_HARNESS, SOLUTION / "interactions.js")
        assert results["hover"] == {"afterEnter": "hover", "afterLeave": "idle"}

        click = results["click"]
        assert click["mid"] == "active"
        assert click["selected"] is True
        assert click["afterUp"] == "active"
        assert click["afterSettle"] == "hover"
        assert click["events"] == ["click"]

        lp = results["longpress"]
        assert lp["before"] == "active"
        assert lp["during"] == {"state": "longpress", "selected": False}
        assert lp["midState"] == "longpress"
        assert lp["stateAfter"] == "hover"
        assert lp["selectedAfter"] is False
        assert lp["durations"] == [1050]
        assert lp["events"] == ["longpress", "reset", "bounceEnd"]
        assert lp["noClick"] is True

        lpr = results["longpressRelease"]
        assert lpr["releaseState"] == "longpress"
        assert lpr["releaseSelected"] is False
        assert lpr["stateAfter"] == "hover"
        assert lpr["events"] == ["longpress", "reset", "bounceEnd"]
        assert lpr["noClick"] is True

        cancel = results["cancelLeave"]
        assert cancel["stateAfterLeave"] == "idle"
        assert cancel["stateAfterWait"] == "idle"
        assert cancel["events"] == ["cancel"]

        esc = results["cancelEscape"]
        assert esc["state"] == "hover"
        assert esc["selected"] is False
        assert esc["events"] == ["cancel"]

        kb = results["keyboard"]
        assert kb["selected"] is True
        assert kb["afterPress"] == "active"
        assert kb["afterSettle"] == "hover"
        assert kb["events"] == ["click"]

        err = results["error"]
        assert err["errorState"] == "error"
        assert err["errorCount"] == 1
        assert err["markRecorded"] is True
        assert err["stateAfterRecover"] == "hover"
        assert err["events"] == ["click"]

        red = results["reduced"]
        assert red["before"] == "active"
        assert red["afterLongPress"] == "longpress"
        assert red["stateAfterBounce"] == "hover"
        assert red["totalMs"] == 450
        assert abs(red["durations"][0] - 450) <= 1.0


# ---------------------------------------------------------------------------
# Acceptance criterion 3: rubric has visual / functional / quantitative yes/no
# ---------------------------------------------------------------------------
def test_rubric_three_dimensions():
    rows = rubric_rows()
    dims = {row["dim"] for row in rows}
    assert {"视觉", "功能", "定量"} <= dims

    by_dim: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_dim.setdefault(row["dim"], []).append(row)
    assert len(by_dim["视觉"]) >= 5
    assert len(by_dim["功能"]) >= 8
    assert len(by_dim["定量"]) >= 5

    brief_reqs = set(re.findall(r"\| (R\d+) \|", read_text("requirements/brief.md")))
    assert brief_reqs == {f"R{i}" for i in range(1, 11)}

    for row in rows:
        assert row["result"] == "是/否", f"{row['id']} has no yes/no verdict column"
        assert row["cond"].strip() and row["method"].strip()
        reqs = [r for r in re.split(r"[/,、\s]+", row["req"]) if r]
        assert reqs and all(r in brief_reqs for r in reqs), (
            f"{row['id']} maps to unknown requirement: {row['req']}"
        )
        assert row["dim"] in {"视觉", "功能", "定量"}
        # Every condition must name an observable / numeric check (not just prose).
        assert re.search(
            r"[0-9]|data-|aria-|animation|transition|transform|use|symbol|"
            r"pointer|Enter|Escape|error|click|longpress|bounce|可见|完整|无|非空|同时|为",
            row["cond"],
        ), f"{row['id']} condition is not observable: {row['cond']}"

    header = rows[0]["header"]
    assert "维度" in header and "编号" in header and "达标条件" in header
    assert "判定方式" in header and "是/否" in header

    # Quantitative rows must spell out the three agreed formulas/thresholds.
    q = {row["id"]: row for row in by_dim["定量"]}
    assert "≥ 600ms" in q["Q1"]["cond"] and "中位数" in q["Q1"]["cond"]
    assert "≤ 1200ms" in q["Q2"]["cond"] and "第 95 位" in q["Q2"]["cond"]
    assert "= 0" in q["Q3"]["cond"] and "错误率" in q["Q3"]["cond"]
    rubric_text = read_text("rubric/rubric.md")
    assert "100 帧" in rubric_text and "异常帧数 / 总帧数" in rubric_text
    assert "任一条为否" in rubric_text and "全部为「是」" in rubric_text


# ---------------------------------------------------------------------------
# Acceptance criterion 4: asset provenance + license allows training/edit
# ---------------------------------------------------------------------------
def test_asset_license_fields():
    rows = license_rows()
    for name in ("assets/icons.svg", "assets/reference.png", "scripts/generate_reference.py"):
        assert name in rows, f"license table missing {name}"
        row = rows[name]
        assert row["来源"].strip()
        assert re.search(r"CC0|MIT", row["许可证"])
        assert "NC" not in row["许可证"].upper() and "ND" not in row["许可证"].upper()
        assert row["可改写"] == "是"
        assert row["可用于训练"] == "是"

    assert (ASSETS / "icons.svg").is_file()
    assert (ASSETS / "reference.png").is_file()
    assert (PKG_DIR / "scripts" / "generate_reference.py").is_file()

    # Integrity hashes in LICENSE.assets.md match the real files.
    text = read_text("assets/LICENSE.assets.md")
    hashes = dict(re.findall(r"SHA256\s+(\S+)\s*=\s*([0-9a-f]{64})", text))
    assert set(hashes) >= {"assets/icons.svg", "assets/reference.png"}
    for rel, expected in hashes.items():
        actual = hashlib.sha256((PKG_DIR / rel).read_bytes()).hexdigest()
        assert actual == expected, f"sha256 mismatch for {rel}"

    assert "允许改写 = 是" in text and "可用于训练 = 是" in text
    assert "第三方素材数量：0" in text


# ---------------------------------------------------------------------------
# Acceptance criterion 5: correct scenario/type and no duplicates elsewhere
# ---------------------------------------------------------------------------
def test_no_duplicate_title_or_structure():
    readme = read_text("README.md")
    brief = read_text("requirements/brief.md")
    rubric = read_text("rubric/rubric.md")
    order_doc = REPO_DIR / "docs" / "orders" / "11714.md"
    assert order_doc.is_file(), "docs/orders/11714.md missing"

    title = "图标微交互 · Visual Coding SVG 与动画 · 专家"
    assert "图标微交互" in readme and "Visual Coding" in readme and "#02703" in readme
    assert "图标微交互" in brief and "SVG 与动画" in brief and "专家" in brief
    assert "图标微交互" in rubric and "#02703" in rubric

    # Specified scenario and the three triggers live in the brief.
    for token in ("图标微交互", "悬停", "点击", "长按", "回弹", "减缓动态", "SVG"):
        assert token in brief, f"brief missing scenario token: {token}"

    # Order README index and delivery doc point at this order only.
    root_readme = (REPO_DIR / "README.md").read_text(encoding="utf-8")
    assert "docs/orders/11714.md" in root_readme and "order-11714" in root_readme
    doc = order_doc.read_text(encoding="utf-8")
    assert "11714" in doc and title in doc and "order-11714" in doc
    for fn in (
        "test_four_parts_present",
        "test_brief_to_behavior",
        "test_rubric_three_dimensions",
        "test_asset_license_fields",
        "test_no_duplicate_title_or_structure",
        "test_static_server_no_console_error",
        "test_quantitative_thresholds",
    ):
        assert fn in doc, f"delivery doc missing test mapping: {fn}"
    assert ABS_PATH_MARKERS[0] not in doc and ABS_PATH_MARKERS[1] not in doc

    # No other order duplicates this title/task id.
    for other in sorted((REPO_DIR / "docs" / "orders").glob("*.md")):
        if other.name == "11714.md":
            continue
        other_text = other.read_text(encoding="utf-8")
        assert "#02703" not in other_text
        assert "图标微交互" not in other_text

    # No second icon-microinteraction package or copied implementation markers.
    pkg_dirs = [
        p for p in REPO_DIR.rglob("icon-microinteraction")
        if p.is_dir() and ".git" not in p.parts
    ]
    assert pkg_dirs == [PKG_DIR]

    marker_files = []
    for path in REPO_DIR.rglob("*"):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        if path.name == "TASK.md" or path.suffix not in {".md", ".html", ".css", ".js", ".py", ".svg"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if 'data-icon-id="bell"' in text or "data-state=\"longpress\"" in text:
            marker_files.append(path)
    allowed = {SOLUTION / "index.html", SOLUTION / "styles.css", PKG_DIR / "scripts" / "test_delivery.py", order_doc}
    assert marker_files, "implementation markers not found"
    for path in marker_files:
        assert path in allowed or PKG_DIR in path.parents, f"duplicate structure marker in {path}"


# ---------------------------------------------------------------------------
# Clean-environment startup: static server, resources 200, no console errors
# ---------------------------------------------------------------------------
def test_static_server_no_console_error():
    with serve_directory(PKG_DIR) as base:
        status, ctype, html_bytes = fetch(base + "/solution/")
        assert status == 200 and "text/html" in ctype
        html = html_bytes.decode("utf-8")
        collector = parse_html(html)
        assert len(set(collector.ids)) == len(collector.ids), "duplicate HTML ids"
        assert html.count('class="icon-tile"') == 4
        assert 'aria-live="polite"' in html
        assert "<noscript>" in html

        refs = collector.refs
        local_refs = 0
        external_refs = 0
        for tag, ref, attrs in refs:
            if ref.startswith("#"):
                continue
            if ref.startswith(("http://", "https://", "//")):
                external_refs += 1
                continue
            url = urljoin(base + "/solution/", ref.split("#", 1)[0])
            st, ct, body = fetch(url)
            assert st == 200, f"{tag} {ref} -> HTTP {st}"
            assert body, f"{tag} {ref} returned empty body"
            local_refs += 1
        assert external_refs == 0, "solution references external resources"
        assert local_refs >= 8

        # Expected endpoints and content types.
        checks = {
            "/solution/styles.css": ("text/css", "--duration-bounce"),
            "/solution/interactions.js": ("javascript", "IconStateMachine"),
            "/assets/icons.svg": ("image/svg+xml", "icon-bell"),
            "/assets/LICENSE.assets.md": ("", "可用于训练"),
            "/requirements/brief.md": ("", "R10"),
            "/rubric/rubric.md": ("", "定量"),
        }
        for path, (ctype_part, needle) in checks.items():
            st, ct, body = fetch(base + path)
            assert st == 200
            if ctype_part:
                assert ctype_part in ct.lower(), f"{path} content-type={ct}"
            assert needle in body.decode("utf-8")

        st, ct, png = fetch(base + "/assets/reference.png")
        assert st == 200 and "image/png" in ct and png[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", png[16:24]) == (960, 540)

    css = read_text("solution/styles.css")
    js = read_text("solution/interactions.js")
    assert "@import" not in css
    assert not re.search(r"url\(\s*['\"]?https?://", css)
    assert "console." not in js, "normal path must not use console.*"

    if NODE:
        syntax = subprocess.run(
            [NODE, "--check", str(SOLUTION / "interactions.js")],
            capture_output=True, text=True, timeout=15,
        )
        assert syntax.returncode == 0, syntax.stderr
        loaded = subprocess.run(
            [NODE, "-e",
             "const m=require(process.argv[1]);"
             "if(!m.CONFIG||!m.IconStateMachine||!m.bootstrap)process.exit(2);"
             "process.stdout.write('ok')",
             str(SOLUTION / "interactions.js")],
            capture_output=True, text=True, timeout=15,
        )
        assert loaded.returncode == 0, loaded.stderr
        assert loaded.stdout == "ok"


# ---------------------------------------------------------------------------
# Quantitative thresholds are computable and match implementation carriers
# ---------------------------------------------------------------------------
def test_quantitative_thresholds():
    js = read_text("solution/interactions.js")
    css = read_text("solution/styles.css")
    config = parse_js_config(js)
    assert config == EXPECTED_CONFIG

    rows = {row["id"]: row for row in rubric_rows()}
    assert "≥ 600ms" in rows["Q1"]["cond"]
    assert "≤ 1200ms" in rows["Q2"]["cond"]
    assert "= 0" in rows["Q3"]["cond"]
    assert "≤ 50ms" in rows["Q4"]["cond"]
    assert "450" in rows["Q5"]["cond"] and "600" in rows["Q5"]["cond"]
    rubric_text = read_text("rubric/rubric.md")
    assert "ceil(0.95×100)-1 = 94" in rubric_text
    assert "异常帧数 / 总帧数" in rubric_text

    # Reproduce the agreed arithmetic in Python.
    durations = [config["LONG_PRESS_MS"] + config["BOUNCE_MS"]] * 3
    assert durations == [1050, 1050, 1050]
    durations_sorted = sorted(durations)
    median = durations_sorted[len(durations_sorted) // 2]
    assert median == 1050 >= config["MEDIAN_THRESHOLD_MS"] == 600

    intervals = [16 + (i % 5) for i in range(100)]
    sorted_intervals = sorted(intervals)
    p95_value = sorted_intervals[math.ceil(0.95 * len(sorted_intervals)) - 1]
    assert p95_value == 20 <= config["P95_THRESHOLD_MS"] == 1200
    assert 0 / 100 == config["MAX_ERROR_RATE"] == 0

    # Real measurement with Node timers, when Node is available.
    if NODE:
        proc = subprocess.run(
            [NODE, str(TEST_DIR / "measure_interaction.js"), "--json"],
            capture_output=True, text=True, timeout=30, cwd=str(PKG_DIR),
        )
        assert proc.returncode == 0, proc.stderr
        measured = json.loads(proc.stdout)
        assert measured["passed"] is True
        assert measured["environment"]["node"].startswith("v")
        assert measured["longPressMedianMs"] >= config["MEDIAN_THRESHOLD_MS"]
        assert measured["frames"]["count"] == config["FRAME_SAMPLE_SIZE"] == 100
        assert measured["frames"]["p95Ms"] <= config["P95_THRESHOLD_MS"]
        assert measured["errorRate"] == config["MAX_ERROR_RATE"] == 0
        assert measured["abnormalFrames"] == 0
        assert measured["checks"]["longPressNoClick"] is True

    # No hardcoded thresholds: isolate the class body with an AST-equivalent scan.
    start = js.index("class IconStateMachine {")
    end = js.index("  function bootstrap()")
    class_body = js[start:end]
    for literal in ("450", "600", "800", "220"):
        assert not re.search(rf"\b{literal}\b", class_body), (
            f"literal {literal} hardcoded inside IconStateMachine"
        )
    for ref in (
        "this.cfg.LONG_PRESS_MS",
        "this.cfg.BOUNCE_MS",
        "this.cfg.ERROR_MS",
        "this.cfg.CLICK_SCALE_MS",
    ):
        assert ref in class_body, f"state machine does not read {ref}"
    # Outside CONFIG no threshold literal may appear anywhere in the JS file.
    config_match = re.search(r"const CONFIG = Object\.freeze\(\{.*?\}\);", js, re.S)
    assert config_match, "CONFIG block not found"
    config_body = config_match.group(0)
    rest_js = js[: config_match.start()] + js[config_match.end():]
    for literal in ("450", "600", "800", "220", "1200"):
        assert not re.search(rf"\b{literal}\b", rest_js), (
            f"literal {literal} hardcoded outside CONFIG"
        )
        expected_count = sum(1 for v in EXPECTED_CONFIG.values() if v == int(literal))
        assert len(re.findall(rf"\b{literal}\b", config_body)) == expected_count, (
            f"CONFIG should define {literal} exactly {expected_count} time(s)"
        )

    # CSS: values live in :root; comments stripped before scanning the rest.
    root_block = re.search(r":root\s*\{(.*?)\}", css, re.S)
    assert root_block, ":root block missing"
    root_css = root_block.group(1)
    for decl in (
        "--duration-hover: 180ms",
        "--duration-click: 220ms",
        "--duration-bounce: 600ms",
        "--duration-shake: 300ms",
        "--scale-active: 0.90",
        "--bounce-peak: 1.12",
    ):
        assert decl in root_css, f"missing CSS variable {decl}"
    rest_css = css[: root_block.start()] + css[root_block.end():]
    rest_css = re.sub(r"/\*.*?\*/", "", rest_css, flags=re.S)
    for raw in (r"\b(?:180|220|600|300)ms\b", r"scale\(0\.90\)", r"\b1\.12\b"):
        assert not re.search(raw, rest_css), f"raw timing/scale literal outside :root: {raw}"
    for var_ref in (
        "var(--duration-hover)",
        "var(--duration-click)",
        "var(--duration-bounce)",
        "var(--duration-shake)",
        "var(--scale-active)",
        "var(--bounce-peak)",
    ):
        assert var_ref in rest_css, f"CSS does not consume {var_ref}"
    assert 'style="' not in read_text("solution/index.html")

    build_doc = read_text("solution/README.build.md")
    assert "450" in build_doc and "600" in build_doc and "1200" in build_doc
    assert "无需构建或重启" in build_doc and "回滚值" in build_doc
