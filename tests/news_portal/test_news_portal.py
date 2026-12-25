"""订单 8424：新闻资讯门户（Visual Coding）交付物验收测试。

覆盖 5 条验收标准：
1. 四部分齐全（原始需求 / 输入素材 / 参考成品 / rubric）
2. 参考成品干净环境可启动、与原始需求逐条对应
3. rubric 视觉 / 功能 / 定量三维均具是/否判据
4. 素材来源与授权覆盖训练并允许改写
5. 指定场景（新闻资讯门户）且不与其他订单重复
"""

from __future__ import annotations

import functools
import hashlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.request
from contextlib import contextmanager
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PORTAL = ROOT / "news-portal"


def read(relative: str) -> str:
    return (PORTAL / relative).read_text(encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_table(text: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    header: list[str] | None = None
    pending: list[str] | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            header = None
            pending = None
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
            header = pending
            pending = None
            continue
        if header is None:
            pending = cells
            continue
        if len(cells) == len(header):
            rows.append(dict(zip(header, cells)))
    return rows


def extract_js_array(text: str, marker: str) -> str:
    start = text.index("[", text.index(marker))
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise AssertionError(f"无法解析数组: {marker}")


def png_size(path: Path) -> tuple[int, int]:
    payload = path.read_bytes()
    assert payload[:8] == b"\x89PNG\r\n\x1a\n"
    length, chunk_type = struct.unpack(">I4s", payload[8:16])
    assert chunk_type == b"IHDR" and length == 13
    width, height, bit_depth, color_type = struct.unpack(">IIBB", payload[16:26])
    assert bit_depth == 8 and color_type == 2
    assert payload[-8:-4] == b"IEND"
    return width, height


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


@contextmanager
def serve_directory(directory: Path):
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.ids: list[str] = []
        self.labels_for: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key: (value or "") for key, value in attrs}
        self.tags.append((tag, data))
        if data.get("id"):
            self.ids.append(data["id"])
        if tag == "label" and data.get("for"):
            self.labels_for.add(data["for"])

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def parse_page(name: str) -> PageParser:
    parser = PageParser()
    parser.feed(read(f"solution/{name}"))
    return parser


def relative_luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = []
    for offset in (0, 2, 4):
        channel = int(value[offset : offset + 2], 16) / 255
        channels.append(channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg: str, bg: str) -> float:
    lighter = max(relative_luminance(fg), relative_luminance(bg))
    darker = min(relative_luminance(fg), relative_luminance(bg))
    return (lighter + 0.05) / (darker + 0.05)


# ---------------------------------------------------------------------------
# 验收标准 1：四部分齐全
# ---------------------------------------------------------------------------


def test_package_contains_all_four_parts() -> None:
    required = [
        "README.md",
        "requirements/brief.md",
        "assets/reference-home.png",
        "assets/reference-detail.png",
        "assets/LICENSE.assets.md",
        "solution/index.html",
        "solution/list.html",
        "solution/detail.html",
        "solution/css/portal.css",
        "solution/js/data.js",
        "solution/js/portal.js",
        "solution/README.build.md",
        "solution/assets/logo.svg",
        "rubric/rubric.md",
    ]
    missing = [rel for rel in required if not (PORTAL / rel).is_file()]
    assert missing == []
    assert (PORTAL / "requirements/brief.md").is_file()
    assert (PORTAL / "assets").is_dir()
    assert (PORTAL / "solution").is_dir()
    assert (PORTAL / "rubric/rubric.md").is_file()


def test_brief_has_three_rounds_and_feature_index() -> None:
    text = read("requirements/brief.md")
    for marker in ("第 1 轮", "第 2 轮", "第 3 轮"):
        assert marker in text
    for index in range(1, 8):
        assert f"F{index}" in text
    for marker in ("新闻资讯门户", "12 条", "6 个栏目", "150ms", "每页 6 条", "960px", "640px", "明确不做"):
        assert marker in text
    assert "虚构" in text


def test_verify_script_reports_12_passed() -> None:
    result = subprocess.run(
        [sys.executable, str(PORTAL / "scripts/verify_portal.py")],
        cwd=PORTAL,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    assert lines[-1] == "12 passed"
    assert sum(line.startswith("PASS ") for line in lines) == 12


# ---------------------------------------------------------------------------
# 验收标准 2：参考成品干净环境可启动并对应需求
# ---------------------------------------------------------------------------


def test_reference_assets_are_valid_and_regenerable() -> None:
    assert png_size(PORTAL / "assets/reference-home.png") == (1200, 1000)
    assert png_size(PORTAL / "assets/reference-detail.png") == (1200, 1000)
    logo = read("solution/assets/logo.svg")
    assert logo.lstrip().startswith("<svg")
    assert 'xmlns="http://www.w3.org/2000/svg"' in logo and "<title" in logo
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            [sys.executable, str(PORTAL / "scripts/generate_assets.py"), "--out-dir", tmp],
            cwd=PORTAL,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
        for name in ("reference-home.png", "reference-detail.png"):
            assert (Path(tmp) / name).read_bytes() == (PORTAL / "assets" / name).read_bytes()


def test_clean_env_server_serves_all_pages() -> None:
    with tempfile.TemporaryDirectory(prefix="news-portal-clean-") as tmp:
        root = Path(tmp) / "solution"
        shutil.copytree(PORTAL / "solution", root)
        with serve_directory(root) as port:
            base = f"http://127.0.0.1:{port}"
            expectations = {
                "/index.html": ('data-page="home"', "text/html"),
                "/list.html": ('data-page="list"', "text/html"),
                "/detail.html": ('data-page="detail"', "text/html"),
                "/css/portal.css": ("--brand", "text/css"),
                "/js/data.js": ("qh-001", "javascript"),
                "/js/portal.js": ("initList", "javascript"),
                "/assets/logo.svg": ("<svg", "image/svg+xml"),
            }
            for path, (marker, content_type) in expectations.items():
                with urllib.request.urlopen(base + path, timeout=5) as response:
                    assert response.status == 200
                    assert content_type in response.headers.get("Content-Type", "")
                    assert marker in response.read().decode("utf-8")
        for page in ("index.html", "list.html", "detail.html"):
            parser = parse_page(page)
            for tag, attrs in parser.tags:
                ref = attrs.get("href", "") if tag == "a" else attrs.get("src", "")
                if not ref or ref.startswith(("http:", "https:", "mailto:", "#")):
                    continue
                target = ref.split("?")[0]
                if target:
                    assert (root / target).is_file(), f"{page} 引用缺失: {ref}"


def test_solution_docs_pin_start_command_and_port() -> None:
    readme = read("README.md")
    build = read("solution/README.build.md")
    for text in (readme, build):
        assert "python3 -m http.server 8000" in text
        assert "localhost:8000" in text
        assert "solution/index.html" in text or "index.html" in text
    assert "npx serve -l 8000" in build
    assert "无需构建" in build or "无需构建" in readme


def test_solution_has_no_external_requests() -> None:
    files = [
        "solution/index.html",
        "solution/list.html",
        "solution/detail.html",
        "solution/css/portal.css",
        "solution/js/data.js",
        "solution/js/portal.js",
    ]
    for relative in files:
        text = read(relative)
        assert not re.search(r"https?://", text), f"{relative} 含外部 URL"
        assert "@import" not in text, f"{relative} 含 @import"


def test_html_accessibility_baseline() -> None:
    total_imgs = 0
    for page in ("index.html", "list.html", "detail.html"):
        parser = parse_page(page)
        tags = [tag for tag, _ in parser.tags]
        assert len(parser.ids) == len(set(parser.ids)), f"{page} 有重复 id"
        html_attrs = dict(parser.tags[tags.index("html")][1])
        assert html_attrs.get("lang") == "zh-CN"
        metas = [attrs for tag, attrs in parser.tags if tag == "meta"]
        assert any(m.get("name") == "viewport" and "width=device-width" in m.get("content", "") for m in metas)
        assert {"header", "nav", "main", "footer"}.issubset(tags)
        nav = [attrs for tag, attrs in parser.tags if tag == "nav"]
        assert nav and all(attrs.get("aria-label") for attrs in nav)
        main = [attrs for tag, attrs in parser.tags if tag == "main"][0]
        assert main.get("id") == "main-content"
        assert tags.count("h1") == 1
        anchors = [attrs for tag, attrs in parser.tags if tag == "a"]
        assert any(a.get("class") == "skip-link" and a.get("href") == "#main-content" for a in anchors)
        for tag, attrs in parser.tags:
            if tag == "img":
                total_imgs += 1
                assert attrs.get("alt", "").strip()
                assert attrs.get("src", "").startswith("assets/")
            if tag in ("input", "select", "textarea"):
                element_id = attrs.get("id", "")
                assert element_id
                assert element_id in parser.labels_for or attrs.get("aria-label")
            if tag == "button":
                assert attrs.get("type") in ("button", "submit", "reset")
        if page == "list.html":
            assert any("aria-live" in attrs for _, attrs in parser.tags)
        scripts = [attrs.get("src", "") for tag, attrs in parser.tags if tag == "script"]
        assert scripts == ["js/data.js", "js/portal.js"]
    assert total_imgs == 3


def test_css_defines_responsive_breakpoints_and_aa_contrast() -> None:
    css = read("solution/css/portal.css")
    for marker in (
        "@media (max-width: 960px)",
        "@media (max-width: 640px)",
        ":focus-visible",
        "prefers-reduced-motion: reduce",
        ".skip-link",
        "[hidden]",
        ".sr-only",
    ):
        assert marker in css
    tokens = dict(re.findall(r"(--[a-z-]+):\s*(#[0-9a-fA-F]{6});", css))
    for fg, bg in (
        ("ink", "surface"),
        ("ink", "bg"),
        ("muted", "surface"),
        ("muted", "bg"),
        ("muted", "surface-alt"),
        ("on-brand", "brand"),
        ("on-accent", "accent"),
        ("brand-dark", "surface"),
        ("brand-dark", "bg"),
        ("ink", "surface-alt"),
    ):
        assert contrast_ratio(tokens[f"--{fg}"], tokens[f"--{bg}"]) >= 4.5, f"{fg}/{bg}"


def test_seed_data_has_12_fictional_articles_with_required_fields() -> None:
    text = read("solution/js/data.js")
    assert "虚构" in text
    assert "searchDebounceMs: 150" in text and "pageSize: 6" in text
    categories = re.findall(r'id:\s*"([a-z]+)"', extract_js_array(text, "var categories ="))
    assert categories == ["tech", "finance", "culture", "sports", "health", "city"]
    articles = extract_js_array(text, "var articles =")
    ids = re.findall(r'id:\s*"(qh-\d{3})"', articles)
    assert ids == [f"qh-{i:03d}" for i in range(1, 13)]
    for field in ("title", "category", "date", "source", "summary", "body", "tags", "readingMinutes"):
        assert len(re.findall(rf"\b{field}:", articles)) == 12
    assert len(re.findall(r'date:\s*"\d{4}-\d{2}-\d{2}"', articles)) == 12
    assert len(re.findall(r"tags:\s*\[[^\]]+\]", articles)) == 12
    article_categories = re.findall(r'category:\s*"([a-z]+)"', articles)
    assert all(category in categories for category in article_categories)


def test_reference_solution_pure_logic_in_node() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed; pure JS logic covered by scripts/verify_portal.py static checks")
    result = subprocess.run([node, "scripts/check_logic.js"], cwd=PORTAL, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "logic checks passed:" in result.stdout


def test_reference_solution_dom_interactions_in_node() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed; DOM interaction harness requires node")
    result = subprocess.run([node, "scripts/check_dom.js"], cwd=PORTAL, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "dom checks passed:" in result.stdout


def test_config_is_runtime_overridable_not_hardcoded() -> None:
    portal = read("solution/js/portal.js")
    assert "source.config" in portal
    assert "raw.searchDebounceMs" in portal and "raw.pageSize" in portal
    assert "cfg.pageSize" in portal and "cfg.searchDebounceMs" in portal
    data_js = read("solution/js/data.js")
    assert "searchDebounceMs: 150" in data_js and "pageSize: 6" in data_js
    node = shutil.which("node")
    if not node:
        return
    script = r"""
const data = JSON.parse(JSON.stringify(require("./solution/js/data.js")));
const portal = require("./solution/js/portal.js");
data.config = { searchDebounceMs: 25, pageSize: 2 };
const cfg = portal.resolveConfig(data);
const sorted = portal.filterArticles(data.articles, {}, data.categories);
const page = portal.paginate(sorted, 1, cfg.pageSize);
console.log(JSON.stringify({ debounce: cfg.searchDebounceMs, size: cfg.pageSize, totalPages: page.totalPages }));
"""
    result = subprocess.run([node, "-e", script], cwd=PORTAL, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert '"debounce":25' in result.stdout
    assert '"size":2' in result.stdout
    assert '"totalPages":6' in result.stdout


# ---------------------------------------------------------------------------
# 验收标准 3：rubric 三维是/否判据
# ---------------------------------------------------------------------------


def test_rubric_has_binary_criteria_in_all_three_dimensions() -> None:
    text = read("rubric/rubric.md")
    rows = [row for row in parse_table(text) if row.get("编号", "").startswith(("V", "F", "Q"))]
    assert len(rows) == 12
    prefixes = [row["编号"][0] for row in rows]
    assert prefixes.count("V") == 4
    assert prefixes.count("F") == 5
    assert prefixes.count("Q") == 3
    for row in rows:
        assert "是" in row["是/否"] and "否" in row["是/否"]
        assert row["达标条件（可判定）"].strip()
        assert row["判定方式"].strip()
    conditions = "\n".join(row["达标条件（可判定）"] for row in rows)
    assert "1500ms" in conditions and "300ms" in conditions and "0%" in conditions
    for dim in ("视觉", "功能", "定量"):
        assert dim in text


# ---------------------------------------------------------------------------
# 验收标准 4：素材来源与授权（训练 + 改写）
# ---------------------------------------------------------------------------


def test_asset_license_covers_source_license_training_and_derivatives() -> None:
    text = read("assets/LICENSE.assets.md")
    for phrase in ("CC0-1.0", "允许训练", "允许改写", "AI 模型训练"):
        assert phrase in text
    rows = parse_table(text)
    assert rows
    assert {"文件名", "来源", "许可证", "是否允许训练", "是否允许改写", "SHA-256"}.issubset(rows[0])
    expected = {
        "assets/reference-home.png": PORTAL / "assets/reference-home.png",
        "assets/reference-detail.png": PORTAL / "assets/reference-detail.png",
        "solution/assets/logo.svg": PORTAL / "solution/assets/logo.svg",
    }
    seen = {}
    for row in rows:
        name = row["文件名"].strip("`").strip()
        if name in expected:
            seen[name] = row
    assert set(seen) == set(expected)
    for name, row in seen.items():
        assert row["来源"].strip()
        assert "CC0-1.0" in row["许可证"]
        assert "允许" in row["是否允许训练"] and "禁止" not in row["是否允许训练"]
        assert "允许" in row["是否允许改写"] and "禁止" not in row["是否允许改写"]
        assert sha256(expected[name]) in row["SHA-256"]
    assert any("data.js" in row["文件名"] and "CC0-1.0" in row["许可证"] for row in rows)


# ---------------------------------------------------------------------------
# 验收标准 5：指定场景且不与其他订单重复
# ---------------------------------------------------------------------------


def test_scenario_is_news_portal_and_distinct_from_other_orders() -> None:
    brief = read("requirements/brief.md")
    assert "新闻资讯门户" in brief
    assert "Visual Coding" in brief
    assert "青禾资讯" in brief
    data_js = read("solution/js/data.js")
    ids = re.findall(r'id:\s*"(q[a-z]-\d{3})"', data_js)
    assert len(ids) == 12 and all(item.startswith("qh-") for item in ids)
    dirs = [p for p in ROOT.glob("**/news-portal") if ".git" not in p.parts and ".venv" not in p.parts]
    assert dirs == [PORTAL]
    other_orders = [p for p in (ROOT / "docs/orders").glob("*.md") if p.name != "8424.md"]
    for order in other_orders:
        content = order.read_text(encoding="utf-8")
        assert "青禾资讯" not in content
        assert "news-portal" not in content
    assert "独立制作" in brief or "独立" in brief


# ---------------------------------------------------------------------------
# 文档与索引（交付说明）
# ---------------------------------------------------------------------------


def test_order_readme_documents_acceptance_mapping() -> None:
    order_doc = ROOT / "docs/orders/8424.md"
    assert order_doc.is_file()
    text = order_doc.read_text(encoding="utf-8")
    for section in ("技术栈", "快速开始", "验收标准", "环境", "参数", "关键实现", "PR"):
        assert section in text, f"docs/orders/8424.md 缺少章节: {section}"
    rows = [row for row in parse_table(text) if row and next(iter(row.values())).startswith("标准 ")]
    assert len(rows) == 5
    for row in rows:
        values = list(row.values())
        assert "::test_" in values[1], f"验收标准表缺少测试函数全名: {row}"
    assert "tests/news_portal/test_news_portal.py::" in text
    assert "python3 scripts/verify_portal.py" in text or "scripts/verify_portal.py" in text
    root_readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/orders/8424.md" in root_readme
    assert "order-8424" in root_readme
