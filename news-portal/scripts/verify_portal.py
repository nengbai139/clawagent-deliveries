#!/usr/bin/env python3
"""news-portal 交付自检（纯 Python 标准库，无第三方依赖）。

在 `news-portal/` 目录运行：
    python3 scripts/verify_portal.py

共 12 项检查，覆盖：四部分齐全、需求三轮演进、素材与授权、rubric 三维是/否判据、
种子数据、零外部请求、干净环境启动、HTML 无障碍、CSS 响应式与对比度、
JS 交互接线、参考图字节可复现。全部通过时最后一行输出 `12 passed`。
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
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


class CheckFailure(Exception):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailure(message)


def read_text(relative: str) -> str:
    return (BASE / relative).read_text(encoding="utf-8")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# 1. 四部分齐全
# ---------------------------------------------------------------------------

REQUIRED_FILES = [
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


def check_package_structure() -> str:
    missing = [rel for rel in REQUIRED_FILES if not (BASE / rel).is_file()]
    require(not missing, f"缺少文件: {missing}")
    parts = {
        "原始需求": BASE / "requirements/brief.md",
        "输入素材": BASE / "assets",
        "参考成品": BASE / "solution",
        "rubric": BASE / "rubric/rubric.md",
    }
    require(all(p.exists() for p in parts.values()), "四部分不齐全")
    return f"4 parts present, {len(REQUIRED_FILES)} required files verified"


# ---------------------------------------------------------------------------
# 2. 需求文档
# ---------------------------------------------------------------------------


def check_brief() -> str:
    text = read_text("requirements/brief.md")
    for marker in ("第 1 轮", "第 2 轮", "第 3 轮"):
        require(marker in text, f"brief 缺少 {marker}")
    for index in range(1, 8):
        require(f"F{index}" in text, f"brief 缺少功能点 F{index}")
    for marker in ("新闻资讯门户", "12 条", "6 个栏目", "150ms", "每页 6 条", "960px", "640px", "明确不做"):
        require(marker in text, f"brief 缺少关键约束: {marker}")
    return "3 evolution rounds + F1-F7 feature index present"


# ---------------------------------------------------------------------------
# 3. 参考图与标志
# ---------------------------------------------------------------------------


def png_info(path: Path) -> tuple[int, int, int, int]:
    payload = path.read_bytes()
    require(payload[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} PNG 签名错误")
    length, chunk_type = struct.unpack(">I4s", payload[8:16])
    require(chunk_type == b"IHDR" and length == 13, f"{path.name} IHDR 损坏")
    width, height, bit_depth, color_type = struct.unpack(">IIBB", payload[16:26])
    require(payload[-12:-8] == b"\x00\x00\x00\x00" and payload[-8:-4] == b"IEND", f"{path.name} 缺少 IEND")
    return width, height, bit_depth, color_type


def check_assets() -> str:
    dims = []
    for name in ("reference-home.png", "reference-detail.png"):
        path = BASE / "assets" / name
        width, height, bit_depth, color_type = png_info(path)
        require((width, height) == (1200, 1000), f"{name} 尺寸应为 1200x1000，实际 {width}x{height}")
        require(bit_depth == 8 and color_type == 2, f"{name} 应为 8-bit RGB")
        require(path.stat().st_size > 5000, f"{name} 文件过小")
        dims.append(f"{name}={width}x{height}")
    logo_path = BASE / "solution/assets/logo.svg"
    logo = logo_path.read_text(encoding="utf-8")
    require(logo.lstrip().startswith("<svg"), "logo.svg 不是 SVG")
    require('xmlns="http://www.w3.org/2000/svg"' in logo and "viewBox" in logo, "logo.svg 缺少命名空间或 viewBox")
    require("<title" in logo, "logo.svg 缺少可访问标题")
    return f"{', '.join(dims)}; logo.svg valid ({logo_path.stat().st_size} bytes)"


# ---------------------------------------------------------------------------
# 4. 素材来源与授权
# ---------------------------------------------------------------------------


def parse_markdown_table(text: str) -> list[dict[str, str]]:
    rows = []
    header = None
    pending = None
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


def check_license() -> str:
    text = read_text("assets/LICENSE.assets.md")
    for phrase in ("CC0-1.0", "允许训练", "允许改写", "AI 模型训练", "改写"):
        require(phrase in text, f"授权说明缺少: {phrase}")
    rows = parse_markdown_table(text)
    required_columns = {"文件名", "来源", "许可证", "是否允许训练", "是否允许改写", "SHA-256"}
    require(rows, "授权表为空")
    require(required_columns.issubset(rows[0].keys()), f"授权表列不全: {sorted(rows[0].keys())}")
    expected = {
        "assets/reference-home.png": BASE / "assets/reference-home.png",
        "assets/reference-detail.png": BASE / "assets/reference-detail.png",
        "solution/assets/logo.svg": BASE / "solution/assets/logo.svg",
    }
    found = set()
    for row in rows:
        filename = row["文件名"].strip("`").strip()
        if filename not in expected:
            if "data.js" in filename:
                require("CC0-1.0" in row["许可证"] and "允许" in row["是否允许训练"], "data.js 授权不完整")
            continue
        found.add(filename)
        require(row["来源"].strip(), f"{filename} 缺少来源")
        require("CC0-1.0" in row["许可证"], f"{filename} 许可证不是 CC0-1.0")
        require("允许" in row["是否允许训练"] and "禁止" not in row["是否允许训练"], f"{filename} 未允许训练")
        require("允许" in row["是否允许改写"] and "禁止" not in row["是否允许改写"], f"{filename} 未允许改写")
        actual_hash = sha256_file(expected[filename])
        require(actual_hash in row["SHA-256"], f"{filename} SHA-256 与授权表不一致: {actual_hash}")
    require(found == set(expected), f"授权表未覆盖全部素材: 缺 {sorted(set(expected) - found)}")
    return f"{len(expected)} assets + fictional data licensed (CC0-1.0, training=允许, rewrite=允许, sha256 verified)"


# ---------------------------------------------------------------------------
# 5. rubric 三维是/否判据
# ---------------------------------------------------------------------------


def check_rubric() -> str:
    text = read_text("rubric/rubric.md")
    rows = [
        row
        for row in parse_markdown_table(text)
        if row.get("编号", "").startswith(("V", "F", "Q"))
    ]
    require(len(rows) == 12, f"rubric 应有 12 条判据，实际 {len(rows)}")
    by_prefix = {"V": 0, "F": 0, "Q": 0}
    for row in rows:
        prefix = row["编号"][0]
        by_prefix[prefix] += 1
        verdict = row.get("是/否", "")
        require("是" in verdict and "否" in verdict, f"{row['编号']} 缺少是/否判定列")
        require(row.get("达标条件（可判定）", "").strip(), f"{row['编号']} 缺少达标条件")
        require(row.get("判定方式", "").strip(), f"{row['编号']} 缺少判定方式")
    require(by_prefix == {"V": 4, "F": 5, "Q": 3}, f"三维条数不符: {by_prefix}")
    joined = "\n".join(row["达标条件（可判定）"] for row in rows)
    for marker in ("1500ms", "300ms", "0%"):
        require(marker in joined, f"定量判据缺少阈值 {marker}")
    for marker in ("视觉", "功能", "定量"):
        require(marker in text, f"rubric 缺少维度 {marker}")
    return "12 binary criteria: visual=4, functional=5, quantitative=3; thresholds 1500ms/300ms/0%"


# ---------------------------------------------------------------------------
# 6. 种子数据（静态解析 data.js）
# ---------------------------------------------------------------------------


def extract_js_array(text: str, marker: str) -> str:
    start = text.index(marker)
    start = text.index("[", start)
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
    raise CheckFailure(f"无法解析数组: {marker}")


def check_seed_data() -> str:
    text = read_text("solution/js/data.js")
    require("虚构" in text and "FICTIONAL" not in text, "data.js 缺少虚构声明")
    require("searchDebounceMs: 150" in text, "data.js config.searchDebounceMs 应为 150")
    require("pageSize: 6" in text, "data.js config.pageSize 应为 6")
    cat_block = extract_js_array(text, "var categories =")
    article_block = extract_js_array(text, "var articles =")
    category_ids = re.findall(r'id:\s*"([a-z]+)"', cat_block)
    require(len(category_ids) == 6 and len(set(category_ids)) == 6, f"应有 6 个唯一分类: {category_ids}")
    require(category_ids == ["tech", "finance", "culture", "sports", "health", "city"], "分类顺序/名称不符")
    article_ids = re.findall(r'id:\s*"(qh-\d{3})"', article_block)
    require(len(article_ids) == 12, f"应有 12 条新闻，实际 {len(article_ids)}")
    require(len(set(article_ids)) == 12, "新闻 id 有重复")
    require(article_ids == [f"qh-{i:03d}" for i in range(1, 13)], "新闻 id 应为 qh-001..qh-012")
    for field in ("title", "category", "date", "source", "summary", "body", "tags", "readingMinutes"):
        count = len(re.findall(rf"\b{field}:", article_block))
        require(count == 12, f"字段 {field} 应出现 12 次，实际 {count}")
    categories = re.findall(r'category:\s*"([a-z]+)"', article_block)
    require(len(categories) == 12 and all(c in category_ids for c in categories), "存在未知分类")
    dates = re.findall(r'date:\s*"(\d{4}-\d{2}-\d{2})"', article_block)
    require(len(dates) == 12, "日期字段格式不符")
    tags = re.findall(r"tags:\s*\[([^\]]+)\]", article_block)
    require(len(tags) == 12 and all(t.strip() for t in tags), "标签字段不符")
    return "12 unique articles (qh-001..qh-012), 6 categories, required fields, fictional notice, config 150/6"


# ---------------------------------------------------------------------------
# 7. 零外部请求
# ---------------------------------------------------------------------------


def check_no_external_requests() -> str:
    offenders = []
    for relative in (
        "solution/index.html",
        "solution/list.html",
        "solution/detail.html",
        "solution/css/portal.css",
        "solution/js/data.js",
        "solution/js/portal.js",
    ):
        text = read_text(relative)
        for match in re.finditer(r"https?://[^\s\"'<>)]+", text):
            url = match.group(0)
            if url.startswith("http://www.w3.org/"):
                continue
            offenders.append(f"{relative}: {url}")
        if "@import" in text:
            offenders.append(f"{relative}: @import")
    require(not offenders, f"发现外部引用: {offenders}")
    return "0 external URLs / @import across 6 solution files"


# ---------------------------------------------------------------------------
# 8. 干净环境启动（临时目录拷贝 + 本地静态服务器）
# ---------------------------------------------------------------------------


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def check_clean_env_serve() -> str:
    with tempfile.TemporaryDirectory(prefix="news-portal-clean-") as tmp:
        root = Path(tmp) / "solution"
        shutil.copytree(BASE / "solution", root)
        handler = functools.partial(QuietHandler, directory=str(root))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            urls = {
                "/index.html": ("text/html", 'data-page="home"'),
                "/list.html": ("text/html", 'data-page="list"'),
                "/detail.html": ("text/html", 'data-page="detail"'),
                "/css/portal.css": ("text/css", "--brand"),
                "/js/data.js": ("javascript", "qh-001"),
                "/js/portal.js": ("javascript", "initList"),
                "/assets/logo.svg": ("image/svg+xml", "<svg"),
            }
            served = []
            for path, (content_type, marker) in urls.items():
                url = f"http://127.0.0.1:{port}{path}"
                with urllib.request.urlopen(url, timeout=5) as response:
                    require(response.status == 200, f"{path} 返回 {response.status}")
                    body = response.read().decode("utf-8")
                    header = response.headers.get("Content-Type", "")
                    require(content_type in header, f"{path} Content-Type={header}")
                    require(marker in body, f"{path} 缺少标记 {marker}")
                    served.append(path)
            # 检查 HTML 引用的本地文件均存在
            for page in ("index.html", "list.html", "detail.html"):
                html = read_text(f"solution/{page}")
                for ref in re.findall(r'(?:src|href)="([^"#]+)"', html):
                    if ref.startswith(("http:", "https:", "mailto:")):
                        continue
                    target = ref.split("?")[0]
                    require((root / target).is_file(), f"{page} 引用的本地文件不存在: {ref}")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
    return f"clean copy served {len(urls)} resources with HTTP 200 (temp port {port})"


# ---------------------------------------------------------------------------
# 9. HTML 无障碍
# ---------------------------------------------------------------------------


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.ids: list[str] = []
        self.labels_for: set[str] = set()
        self.text = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key: (value or "") for key, value in attrs}
        self.tags.append((tag, data))
        if "id" in data:
            self.ids.append(data["id"])
        if tag == "label" and "for" in data:
            self.labels_for.add(data["for"])

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_data(self, data: str) -> None:
        self.text.append(data)


def check_html_a11y() -> str:
    total_imgs = 0
    for page in ("index.html", "list.html", "detail.html"):
        parser = PageParser()
        parser.feed(read_text(f"solution/{page}"))
        require(len(parser.ids) == len(set(parser.ids)), f"{page} 存在重复 id")
        tag_names = [tag for tag, _ in parser.tags]
        require("html" in tag_names, f"{page} 缺少 html 标签")
        html_attrs = dict(parser.tags[tag_names.index("html")][1])
        require(html_attrs.get("lang") == "zh-CN", f"{page} lang 应为 zh-CN")
        meta = [attrs for tag, attrs in parser.tags if tag == "meta"]
        require(any(a.get("name") == "viewport" and "width=device-width" in a.get("content", "") for a in meta), f"{page} 缺少 viewport")
        require("main" in tag_names and "header" in tag_names and "footer" in tag_names, f"{page} 缺少语义地标")
        navs = [attrs for tag, attrs in parser.tags if tag == "nav"]
        require(navs and all(a.get("aria-label") for a in navs), f"{page} nav 缺少 aria-label")
        main_attrs = [attrs for tag, attrs in parser.tags if tag == "main"][0]
        require(main_attrs.get("id") == "main-content", f"{page} main 缺少 id=main-content")
        anchors = [attrs for tag, attrs in parser.tags if tag == "a"]
        require(any(a.get("class") == "skip-link" and a.get("href") == "#main-content" for a in anchors), f"{page} 缺少跳转链接")
        h1_count = tag_names.count("h1")
        require(h1_count == 1, f"{page} h1 数量应为 1，实际 {h1_count}")
        for tag, attrs in parser.tags:
            if tag == "img":
                total_imgs += 1
                require(attrs.get("alt", "").strip() != "", f"{page} img 缺少 alt")
                require(attrs.get("src", "").startswith("assets/"), f"{page} img src 应为本地 assets/")
            if tag in ("input", "select", "textarea"):
                element_id = attrs.get("id", "")
                require(element_id, f"{page} 表单控件缺少 id")
                require(element_id in parser.labels_for or attrs.get("aria-label"), f"{page} 控件 {element_id} 缺少标签")
            if tag == "button":
                require(attrs.get("type") in ("button", "submit", "reset"), f"{page} button 缺少 type")
        live_nodes = [attrs for tag, attrs in parser.tags if "aria-live" in attrs]
        require(page != "list.html" or live_nodes, f"{page} 缺少 aria-live 播报")
        scripts = [attrs.get("src", "") for tag, attrs in parser.tags if tag == "script"]
        require(scripts == ["js/data.js", "js/portal.js"], f"{page} 脚本顺序/路径不符: {scripts}")
    require(total_imgs >= 3, "三个页面应各有一个带 alt 的本地标志图")
    return f"lang/viewport/skip-link/main/landmarks/labels/aria-live/alt verified; imgs with alt={total_imgs}"


# ---------------------------------------------------------------------------
# 10. CSS 响应式、无障碍与对比度
# ---------------------------------------------------------------------------


def relative_luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = []
    for offset in (0, 2, 4):
        channel = int(value[offset : offset + 2], 16) / 255
        channels.append(channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(foreground: str, background: str) -> float:
    lighter = max(relative_luminance(foreground), relative_luminance(background))
    darker = min(relative_luminance(foreground), relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def check_css_responsive_a11y() -> str:
    css = read_text("solution/css/portal.css")
    for marker in (
        "@media (max-width: 960px)",
        "@media (max-width: 640px)",
        ":focus-visible",
        "prefers-reduced-motion: reduce",
        ".skip-link",
        "[hidden]",
        ".sr-only",
    ):
        require(marker in css, f"portal.css 缺少: {marker}")
    tokens = dict(re.findall(r"(--[a-z-]+):\s*(#[0-9a-fA-F]{6});", css))
    pairs = [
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
    ]
    ratios = {}
    for fg, bg in pairs:
        require(f"--{fg}" in tokens and f"--{bg}" in tokens, f"缺少颜色令牌 --{fg} / --{bg}")
        ratio = contrast_ratio(tokens[f"--{fg}"], tokens[f"--{bg}"])
        ratios[f"{fg}/{bg}"] = ratio
        require(ratio >= 4.5, f"对比度不足 {fg} on {bg}: {ratio:.2f} < 4.5")
    minimum = min(ratios.values())
    return f"breakpoints 960/640, focus-visible, reduced-motion; min WCAG AA contrast={minimum:.2f}:1"


# ---------------------------------------------------------------------------
# 11. JS 交互接线（静态检查 + 可选 node 语法检查）
# ---------------------------------------------------------------------------


def check_js_wiring() -> str:
    portal = read_text("solution/js/portal.js")
    data_js = read_text("solution/js/data.js")
    for symbol in (
        "resolveConfig",
        "filterArticles",
        "matchesQuery",
        "paginate",
        "parseListParams",
        "buildListSearchParams",
        "getArticleById",
        "initHome",
        "initList",
        "initDetail",
        "boot",
    ):
        require(f"function {symbol}" in portal, f"portal.js 缺少 {symbol}")
    require("source.config" in portal and "raw.searchDebounceMs" in portal and "raw.pageSize" in portal, "portal.js 未读取 data.js 配置")
    require("cfg.searchDebounceMs" in portal and "cfg.pageSize" in portal, "portal.js 未使用配置值")
    require("无匹配新闻" in read_text("solution/list.html"), "list.html 缺少空态文案")
    require("未找到该新闻" in read_text("solution/detail.html"), "detail.html 缺少错误态文案")
    require("history.replaceState" in portal, "portal.js 未同步 URL")
    require("aria-disabled" in portal, "portal.js 未更新 aria-disabled")
    require("searchDebounceMs: 150" in data_js and "pageSize: 6" in data_js, "data.js 配置默认值不符")
    node = shutil.which("node")
    if node:
        for js_file in ("solution/js/data.js", "solution/js/portal.js"):
            result = subprocess.run([node, "--check", str(BASE / js_file)], capture_output=True, text=True)
            require(result.returncode == 0, f"node --check 失败 {js_file}: {result.stderr}")
        return "wiring + config read + node --check OK (data.js, portal.js)"
    return "wiring + config read OK (node not installed; syntax check skipped)"


# ---------------------------------------------------------------------------
# 12. 参考图可复现 + 文档启动口径
# ---------------------------------------------------------------------------


def check_reproducibility_and_docs() -> str:
    with tempfile.TemporaryDirectory(prefix="news-portal-assets-") as tmp:
        out_dir = Path(tmp)
        result = subprocess.run(
            [sys.executable, str(BASE / "scripts/generate_assets.py"), "--out-dir", str(out_dir)],
            capture_output=True,
            text=True,
        )
        require(result.returncode == 0, f"generate_assets.py 失败: {result.stderr}")
        for name in ("reference-home.png", "reference-detail.png"):
            regenerated = (out_dir / name).read_bytes()
            committed = (BASE / "assets" / name).read_bytes()
            require(regenerated == committed, f"{name} 重新生成字节与仓库不一致")
    readme = read_text("README.md")
    build = read_text("solution/README.build.md")
    require("python3 -m http.server 8000" in readme, "README 缺少端口 8000 启动命令")
    require("python3 -m http.server 8000" in build, "README.build.md 缺少端口 8000 启动命令")
    require("localhost:8000" in readme and "localhost:8000" in build, "文档缺少 localhost:8000 地址")
    require("news-portal" in readme and "solution" in readme, "README 未说明目录/启动路径")
    return "reference PNGs byte-identical on regeneration; docs pin port 8000 and localhost:8000"


CHECKS = [
    ("package structure", check_package_structure),
    ("brief rounds & F1-F7", check_brief),
    ("reference assets", check_assets),
    ("asset license", check_license),
    ("rubric binary criteria", check_rubric),
    ("seed data", check_seed_data),
    ("zero external requests", check_no_external_requests),
    ("clean-env HTTP serve", check_clean_env_serve),
    ("HTML accessibility", check_html_a11y),
    ("CSS responsive & contrast", check_css_responsive_a11y),
    ("JS wiring", check_js_wiring),
    ("reproducibility & docs", check_reproducibility_and_docs),
]


def main() -> int:
    passed = 0
    failed = 0
    for index, (name, func) in enumerate(CHECKS, start=1):
        try:
            detail = func()
        except CheckFailure as error:
            failed += 1
            print(f"FAIL {index:02d} {name}: {error}")
        except Exception as error:  # noqa: BLE001
            failed += 1
            print(f"FAIL {index:02d} {name}: {type(error).__name__}: {error}")
        else:
            passed += 1
            print(f"PASS {index:02d} {name}: {detail}")
    if failed:
        print(f"{passed} passed, {failed} failed")
        return 1
    print(f"{passed} passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
