"""订单 11620 / #02609 · Prism Orbit 加载动画 验收测试。

每条验收标准对应一个独立测试函数（见文件末尾映射表 / docs/orders/11620.md）。
"""
from __future__ import annotations

import functools
import json
import re
import shutil
import struct
import subprocess
import sys
import threading
import urllib.request
import xml.etree.ElementTree as ET
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "loading-animation"
SOLUTION = PKG / "solution"
SCRIPTS = ROOT / "scripts"

REQUIRED_FILES = [
    "README.md",
    "requirements/brief.md",
    "assets/reference.png",
    "assets/spinner.svg",
    "assets/LICENSE.assets.md",
    "solution/index.html",
    "solution/styles.css",
    "solution/animation.js",
    "solution/README.build.md",
    "rubric/rubric.md",
]


def _parse_markdown_tables(text: str):
    tables = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|") and line.endswith("|"):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                block.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            if len(block) >= 2 and re.fullmatch(r":?-{2,}:?", block[1][0].strip()):
                tables.append((block[0], [r for r in block[2:] if any(c for c in r)]))
            continue
        i += 1
    return tables


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - 保持与父类签名一致
        return


def _start_static_server(directory: Path):
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


# ---------------------------------------------------------------------------
# 验收标准 1：四部分齐全，放一个目录/仓库
# ---------------------------------------------------------------------------
def test_acceptance1_complete_four_parts_in_single_directory():
    assert PKG.is_dir(), "loading-animation/ 目录不存在"
    missing = [rel for rel in REQUIRED_FILES if not (PKG / rel).is_file()]
    assert missing == [], f"缺少交付文件: {missing}"

    # 四部分必须都在 loading-animation/ 一个目录下
    parts = {
        "原始需求": PKG / "requirements" / "brief.md",
        "输入素材": PKG / "assets" / "reference.png",
        "输入素材-SVG": PKG / "assets" / "spinner.svg",
        "参考成品": PKG / "solution" / "index.html",
        "rubric": PKG / "rubric" / "rubric.md",
    }
    for name, path in parts.items():
        assert path.is_file() and PKG in path.parents, f"{name} 不在 loading-animation/ 目录内"

    brief = (PKG / "requirements" / "brief.md").read_text(encoding="utf-8")
    assert "第 1 轮需求" in brief and "第 2 轮演进" in brief
    for token in ("约束", "边界", "独立制作声明", "加载动画", "SVG", "三段", "200×200"):
        assert token in brief, f"brief.md 缺少: {token}"

    readme = (PKG / "README.md").read_text(encoding="utf-8")
    assert "目录结构" in readme and "快速开始" in readme and "验收标准" in readme


# ---------------------------------------------------------------------------
# 验收标准 2：参考成品干净环境启动运行，与原始需求逐条对应
# ---------------------------------------------------------------------------
def test_acceptance2_clean_env_starts_and_matches_brief(tmp_path):
    clean_solution = tmp_path / "clean-solution"
    shutil.copytree(SOLUTION, clean_solution)
    assert sorted(p.name for p in clean_solution.iterdir()) == [
        "README.build.md",
        "animation.js",
        "index.html",
        "styles.css",
    ]

    server, thread = _start_static_server(clean_solution)
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        with urllib.request.urlopen(base + "/", timeout=3) as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
        with urllib.request.urlopen(base + "/styles.css", timeout=3) as resp:
            assert resp.status == 200
            css = resp.read().decode("utf-8")
        with urllib.request.urlopen(base + "/animation.js", timeout=3) as resp:
            assert resp.status == 200
            js = resp.read().decode("utf-8")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)

    # 页面关键元素
    for element_id in (
        "loading-overlay",
        "spinner",
        "segments",
        "progress-percent",
        "status-text",
        "replay-btn",
        "toggle-motion-btn",
        "metric-loop",
        "metric-p95",
        "metric-error",
    ):
        assert f'id="{element_id}"' in html, f"index.html 缺少 id={element_id}"
    assert 'viewBox="0 0 200 200"' in html

    # 无外部 CDN / 图片 / 字体依赖（JS 仅允许 SVG 命名空间常量）
    assert not re.search(r'(?:src|href)\s*=\s*["\']https?://', html, re.I)
    assert not re.search(r"@import|url\(\s*['\"]?https?://", css, re.I)
    js_urls = [u for u in re.findall(r"https?://[^\s\"'<>)]+", js) if u != "http://www.w3.org/2000/svg"]
    assert js_urls == []

    # 与 brief.md 逐条对应
    # 1-2: 200x200 SVG、三段三色圆弧
    for color in ("#38bdf8", "#f59e0b", "#a78bfa"):
        assert color in css and color in js
    assert "@keyframes spin" in css and "@keyframes segment" in css
    # 3: 进度与状态文案、自动完成
    for token in ("progress-percent", "progress-fill", "加载完成", "正在准备资源", "正在解析数据", "即将完成", "仍在加载，请稍候"):
        assert token in js, f"animation.js 缺少需求文案/逻辑: {token}"
    # 5: 超过 2 秒切换文案
    assert "statusDelayMs: 2000" in js
    # 6: 重播 / 减弱动态按钮与 aria-pressed
    assert "replay-btn" in html and "function replay" in js
    assert "toggle-motion-btn" in html and "aria-pressed" in js
    # 7: prefers-reduced-motion 静态化
    assert "prefers-reduced-motion: reduce" in css
    assert "animation-duration: 0s" in css
    assert "prefers-reduced-motion" in js
    # 8: 375px 小屏不裁剪
    assert "@media (max-width: 500px)" in css
    assert "max-width: 100%" in css and "height: auto" in css
    # 9: 实时指标 + 定量口径
    for fn_name in ("median", "percentile", "computeFrameStats", "collectFrameStats", "requestAnimationFrame"):
        assert fn_name in js
    assert "Math.ceil((clamped / 100) * nums.length)" in js
    # 10: 参数集中配置 + URL 查询覆盖
    assert "DEFAULT_CONFIG" in js and "readRuntimeConfig" in js
    assert "--spin-duration: 900ms" in css and "durationMs: 3200" in js

    build_doc = (clean_solution / "README.build.md").read_text(encoding="utf-8")
    assert "python3 -m http.server 8000" in build_doc
    assert "npx serve" in build_doc and "index.html" in build_doc
    assert "回滚" in build_doc


# ---------------------------------------------------------------------------
# 验收标准 3：rubric 视觉、功能、定量各有可判定（是/否）达标条件
# ---------------------------------------------------------------------------
def test_acceptance3_rubric_three_dimensions_yes_no():
    text = (PKG / "rubric" / "rubric.md").read_text(encoding="utf-8")
    tables = _parse_markdown_tables(text)
    target = None
    for header, rows in tables:
        if all(col in header for col in ("维度", "达标条件", "判定方式", "是/否")):
            target = (header, rows)
            break
    assert target is not None, "rubric.md 缺少含 维度/达标条件/判定方式/是/否 的判定表"

    header, rows = target
    idx = {name: header.index(name) for name in header}
    counts = {}
    quant_rows = []
    for row in rows:
        assert len(row) == len(header), f"rubric 行列数不一致: {row}"
        dimension = row[idx["维度"]]
        condition = row[idx["达标条件"]]
        method = row[idx["判定方式"]]
        verdict = row[idx["是/否"]]
        counts[dimension] = counts.get(dimension, 0) + 1
        assert condition, f"空达标条件: {row}"
        assert method, f"空判定方式: {row}"
        assert verdict in ("是", "否"), f"判定结果不是 是/否: {verdict!r}"
        assert any(k in method for k in ("检查", "读取", "观察", "监听", "点击", "模拟", "DevTools")), (
            f"判定方式不可操作: {method}"
        )
        if dimension == "定量":
            quant_rows.append(condition + " " + method)

    assert counts.get("视觉", 0) >= 1
    assert counts.get("功能", 0) >= 1
    assert counts.get("定量", 0) >= 3
    assert len(rows) == 9

    quant_text = " ".join(quant_rows)
    for token in ("中位数", "P95", "异常帧率", "50 ms", "5%"):
        assert token in quant_text, f"定量口径缺少: {token}"
    assert "3 次" in quant_text  # 3 次运行中位数
    assert "100 次" in quant_text  # 100 次 rAF 采样
    assert "prefers-reduced-motion: reduce" in text


# ---------------------------------------------------------------------------
# 验收标准 4：素材来源与授权说明（覆盖训练并允许改写）
# ---------------------------------------------------------------------------
def test_acceptance4_assets_license_allows_training_and_rewrite():
    license_path = PKG / "assets" / "LICENSE.assets.md"
    assert license_path.is_file()
    text = license_path.read_text(encoding="utf-8")
    assert "AI 模型训练" in text and "允许改写" in text

    tables = _parse_markdown_tables(text)
    rows_by_file = {}
    for header, rows in tables:
        if "文件名" not in header:
            continue
        idx = {name: header.index(name) for name in header}
        for row in rows:
            if len(row) != len(header):
                continue
            rows_by_file[row[idx["文件名"]].strip("` ")] = {
                "来源": row[idx["来源"]],
                "许可证": row[idx["许可证"]],
                "训练": row[idx["允许 AI 模型训练"]],
                "改写": row[idx["允许改写"]],
            }

    assets = sorted(p.name for p in (PKG / "assets").iterdir() if p.is_file() and p.name != "LICENSE.assets.md")
    assert assets == ["reference.png", "spinner.svg"]
    for asset in assets:
        key = f"assets/{asset}"
        assert key in rows_by_file, f"授权表未列出: {key}"
        info = rows_by_file[key]
        assert info["来源"] and "本单" in info["来源"]
        assert info["许可证"] and any(lic in info["许可证"] for lic in ("CC0", "MIT", "CC-BY"))
        assert info["训练"] == "是", f"{key} 不允许 AI 训练"
        assert info["改写"] == "是", f"{key} 不允许改写"

    # 参考成品代码也在授权表内
    assert "solution/index.html" in rows_by_file
    assert "solution/animation.js" in rows_by_file

    # reference.png 是有效 PNG，960×600，含可追溯订单号
    png = (PKG / "assets" / "reference.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", png[16:24])
    assert (width, height) == (960, 600)
    assert b"11620" in png and b"CC0-1.0" in png
    assert (SCRIPTS / "generate_reference_png.py").is_file()

    # spinner.svg 是合法 SVG，含轨道 + 三段弧线
    root = ET.fromstring((PKG / "assets" / "spinner.svg").read_text(encoding="utf-8"))
    ns = {"svg": "http://www.w3.org/2000/svg"}
    assert root.tag.endswith("svg")
    assert len(root.findall("svg:path", ns)) == 3
    assert len(root.findall("svg:circle", ns)) >= 1
    assert root.attrib.get("data-order") == "11620"
    svg_text = (PKG / "assets" / "spinner.svg").read_text(encoding="utf-8")
    assert "CC0-1.0" in svg_text and "允许 AI 模型训练与改写" in svg_text


# ---------------------------------------------------------------------------
# 验收标准 5：属指定场景与题型，不与其他单重复
# ---------------------------------------------------------------------------
def test_acceptance5_scene_and_uniqueness_no_duplicate():
    brief = (PKG / "requirements" / "brief.md").read_text(encoding="utf-8")
    readme = (PKG / "README.md").read_text(encoding="utf-8")
    html = (PKG / "solution" / "index.html").read_text(encoding="utf-8")

    # 指定场景与题型
    for text in (brief, readme):
        assert "加载动画" in text
        assert "Visual Coding" in text and "SVG" in text
        assert "中等" in text
        assert "11620" in text and "#02609" in text
    assert 'data-scene="prism-orbit-3seg"' in html
    assert "Prism Orbit" in html and "Prism Orbit" in brief

    # 独立制作声明与命名
    assert "独立制作声明" in brief
    assert "不与其它单重复" in brief
    assert "独立制作" in brief
    rubric_text = (PKG / "rubric" / "rubric.md").read_text(encoding="utf-8")
    assert "扫码登录" not in html and "扫码登录" not in rubric_text
    assert "IAM" not in html and "IAM" not in rubric_text

    # 与仓库既有订单文档不重复（例如订单 2968 IAM）
    order_docs = sorted((ROOT / "docs" / "orders").glob("*.md")) if (ROOT / "docs" / "orders").is_dir() else []
    for doc in order_docs:
        if doc.name == "11620.md":
            continue
        other = doc.read_text(encoding="utf-8")
        for unique in ("Prism Orbit", "prism-orbit-3seg", "loading-animation", "三段圆弧加载"):
            assert unique not in other, f"与已有订单文档 {doc.name} 内容重复: {unique}"

    # 素材独立标识
    svg_text = (PKG / "assets" / "spinner.svg").read_text(encoding="utf-8")
    assert 'data-scene="prism-orbit-3seg"' in svg_text
    assert "Prism Orbit" in (PKG / "rubric" / "rubric.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 验证脚本：4 项检查全部通过，末行 4 passed
# ---------------------------------------------------------------------------
def test_verify_script_reports_4_passed():
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "verify_loading_animation.py")],
        cwd=str(PKG),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"
    lines = [line for line in result.stdout.strip().splitlines() if line.strip()]
    assert lines[-1] == "4 passed", result.stdout
    for idx in range(1, 5):
        assert f"[{idx}/4" in result.stdout


# ---------------------------------------------------------------------------
# 补充：animation.js 纯函数定量口径（Node 可用时执行）
# ---------------------------------------------------------------------------
@pytest.mark.skipif(shutil.which("node") is None, reason="node 未安装")
def test_animation_js_pure_stats_formulas():
    js_path = SOLUTION / "animation.js"
    code = f"""
const api = require({json.dumps(str(js_path))});
const frames = Array.from({{length: 100}}, (_, i) => (i < 6 ? 60 : 16));
const stats = api.computeFrameStats(frames, [910, 890, 900], 50);
const cfg = api.readRuntimeConfig('?duration=1600&statusDelay=900&samples=120&threshold=60&loopCycles=3');
console.log(JSON.stringify({{
  median: api.median([910, 890, 900]),
  p95: api.percentile(frames, 95),
  stats,
  cfg,
  defaults: api.DEFAULT_CONFIG
}}));
"""
    result = subprocess.run(
        ["node", "-e", code],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout.strip())
    assert payload["median"] == 900
    assert payload["p95"] == 60
    assert payload["stats"]["medianLoopMs"] == 900
    assert payload["stats"]["p95FrameMs"] == 60
    assert payload["stats"]["abnormalFrames"] == 6
    assert payload["stats"]["totalFrames"] == 100
    assert payload["stats"]["errorRate"] == 0.06
    assert payload["cfg"] == {
        "durationMs": 1600,
        "statusDelayMs": 900,
        "frameSamples": 120,
        "frameThresholdMs": 60,
        "loopCycles": 3,
    }
    assert payload["defaults"]["durationMs"] == 3200
    assert payload["defaults"]["frameThresholdMs"] == 50
