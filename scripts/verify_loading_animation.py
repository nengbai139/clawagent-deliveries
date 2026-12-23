#!/usr/bin/env python3
"""验收检查脚本 · 订单 11620 / 题号 #02609（Prism Orbit 加载动画）

仅使用 Python 标准库，不依赖数据库、网络、账号或第三方包。
从仓库任意目录运行均可：
    python3 scripts/verify_loading_animation.py

执行 4 项检查：
  1. 题目完整性（四部分齐全且位于 loading-animation/ 单目录）
  2. 参考成品干净环境启动（临时目录副本 + 标准库静态服务器抓取页面断言）
  3. 素材授权表（来源 / 许可证 / 允许训练 / 允许改写逐项比对 + 文件校验）
  4. rubric（视觉 / 功能 / 定量三维，逐行是/否判据，定量口径齐全）
全部通过时末行打印 `4 passed` 且退出码为 0。
"""
from __future__ import annotations

import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "loading-animation"
SOLUTION = PKG / "solution"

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

KEY_IDS = [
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
]


def read(rel: str) -> str:
    return (PKG / rel).read_text(encoding="utf-8")


def parse_markdown_tables(text: str):
    """返回 [(header, rows), ...]，rows 为 list[list[str]]。"""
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
                header = block[0]
                rows = [r for r in block[2:] if any(c for c in r)]
                tables.append((header, rows))
            continue
        i += 1
    return tables


def check_completeness():
    errors = []
    missing = [rel for rel in REQUIRED_FILES if not (PKG / rel).is_file()]
    if missing:
        errors.append(f"缺少文件: {missing}")

    # 确认四部分都在 loading-animation/ 一个目录下
    for part in ("requirements/brief.md", "assets/reference.png", "solution/index.html", "rubric/rubric.md"):
        if not (PKG / part).is_file():
            errors.append(f"四部分之一缺失: {part}")

    if not errors:
        brief = read("requirements/brief.md")
        for token in ("第 1 轮需求", "第 2 轮演进", "约束", "边界", "独立制作声明"):
            if token not in brief:
                errors.append(f"brief.md 缺少 `{token}`")
        for token in ("加载动画", "SVG", "三段", "200×200", "prefers-reduced-motion: reduce", "375px",
                      "重播加载", "减弱动态", "中位数", "P95", "异常帧率"):
            if token not in brief:
                errors.append(f"brief.md 缺少需求要点 `{token}`")
        readme = read("README.md")
        for token in ("目录结构", "快速开始", "验收标准"):
            if token not in readme:
                errors.append(f"README.md 缺少 `{token}`")
    return errors, f"required={len(REQUIRED_FILES)} present={len(REQUIRED_FILES) - len(missing)} brief_rounds=2"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def check_clean_env_startup():
    errors = []
    if not SOLUTION.is_dir():
        return ["solution/ 目录不存在"], ""
    tmp = Path(tempfile.mkdtemp(prefix="order11620-solution-"))
    copied = tmp / "solution"
    shutil.copytree(SOLUTION, copied)
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(copied)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    started = time.perf_counter()
    try:
        base = f"http://127.0.0.1:{port}"
        html = css = js = None
        statuses = {}
        deadline = time.perf_counter() + 8.0
        last_err = None
        while time.perf_counter() < deadline:
            try:
                with urllib.request.urlopen(base + "/", timeout=1.5) as resp:
                    statuses["/"] = resp.status
                    html = resp.read().decode("utf-8")
                break
            except (urllib.error.URLError, OSError) as exc:
                last_err = exc
                time.sleep(0.05)
        if html is None:
            errors.append(f"静态服务器启动失败: {last_err}")
            return errors, ""
        for path, key in (("/styles.css", "css"), ("/animation.js", "js")):
            with urllib.request.urlopen(base + path, timeout=2) as resp:
                statuses[path] = resp.status
                body = resp.read().decode("utf-8")
            if key == "css":
                css = body
            else:
                js = body
        elapsed_ms = (time.perf_counter() - started) * 1000

        if any(code != 200 for code in statuses.values()):
            errors.append(f"HTTP 状态异常: {statuses}")

        for element_id in KEY_IDS:
            if f'id="{element_id}"' not in html:
                errors.append(f"index.html 缺少 id={element_id}")

        if re.search(r'(?:src|href)\s*=\s*["\']https?://', html, re.I):
            errors.append("index.html 含外部资源链接")
        if re.search(r"@import|url\(\s*['\"]?https?://", css, re.I):
            errors.append("styles.css 含外部资源引用")
        external_js = [u for u in re.findall(r"https?://[^\s\"'<>)]+", js) if u != "http://www.w3.org/2000/svg"]
        if external_js:
            errors.append(f"animation.js 含外部 URL: {external_js}")

        for token in ("@keyframes spin", "@keyframes segment", "prefers-reduced-motion: reduce",
                      "animation-duration: 0s", "max-width: 500px"):
            if token not in css:
                errors.append(f"styles.css 缺少 `{token}`")
        for token in ("startLoading", "replay", "toggleMotion", "collectFrameStats",
                      "computeFrameStats", "requestAnimationFrame", "prefers-reduced-motion"):
            if token not in js:
                errors.append(f"animation.js 缺少 `{token}`")

        checks = {
            "三色分段": all(c in css for c in ("#38bdf8", "#f59e0b", "#a78bfa")),
            "重播按钮": "replay-btn" in html and "replay" in js,
            "减弱动态": "toggle-motion-btn" in html and "aria-pressed" in js,
            "响应式": "max-width: 500px" in css,
            "指标面板": all(m in html for m in ("metric-loop", "metric-p95", "metric-error")),
        }
        failed_checks = [k for k, v in checks.items() if not v]
        if failed_checks:
            errors.append(f"需求对应项未通过: {failed_checks}")
        stat = (
            f"copied_solution_files={len(list(copied.iterdir()))} "
            f"http={sorted(statuses.values())} elapsed_ms={elapsed_ms:.1f} "
            f"bytes=html:{len(html)} css:{len(css)} js:{len(js)} "
            f"requirements_mapped={len(checks) - len(failed_checks)}/{len(checks)}"
        )
        return errors, stat
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


def check_asset_license():
    errors = []
    license_path = PKG / "assets" / "LICENSE.assets.md"
    if not license_path.is_file():
        return ["缺少 assets/LICENSE.assets.md"], ""
    text = license_path.read_text(encoding="utf-8")
    if "AI 模型训练" not in text or "允许改写" not in text:
        errors.append("授权声明未明确覆盖 AI 训练与改写")

    tables = parse_markdown_tables(text)
    row_map = {}
    for header, rows in tables:
        if "文件名" not in header:
            continue
        idx = {name: header.index(name) for name in header}
        for row in rows:
            if len(row) < len(header):
                continue
            filename = row[idx["文件名"]].strip("` ")
            row_map[filename] = {
                "来源": row[idx["来源"]],
                "许可证": row[idx["许可证"]],
                "训练": row[idx["允许 AI 模型训练"]],
                "改写": row[idx["允许改写"]],
            }

    asset_files = sorted(p.name for p in (PKG / "assets").iterdir() if p.is_file() and p.name != "LICENSE.assets.md")
    if sorted([f"assets/{name}" for name in asset_files]) != ["assets/reference.png", "assets/spinner.svg"]:
        errors.append(f"assets 目录文件集合不符合预期: {asset_files}")

    checked = 0
    for filename, info in row_map.items():
        if not filename.startswith("assets/"):
            continue
        checked += 1
        if not info["来源"] or info["来源"] == "无":
            errors.append(f"{filename} 来源为空")
        if not info["许可证"] or info["许可证"] == "无":
            errors.append(f"{filename} 许可证为空")
        if info["训练"] != "是":
            errors.append(f"{filename} 未允许 AI 训练")
        if info["改写"] != "是":
            errors.append(f"{filename} 未允许改写")
    for asset in asset_files:
        if f"assets/{asset}" not in row_map:
            errors.append(f"授权表缺少 {asset}")

    # reference.png 校验
    png = (PKG / "assets" / "reference.png").read_bytes()
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        errors.append("reference.png 不是合法 PNG")
    else:
        width, height = struct.unpack(">II", png[16:24])
        if (width, height) != (960, 600):
            errors.append(f"reference.png 尺寸异常: {width}x{height}")
        if b"11620" not in png:
            errors.append("reference.png 缺少订单号可追溯元数据")

    # spinner.svg 校验
    try:
        tree = ET.fromstring((PKG / "assets" / "spinner.svg").read_text(encoding="utf-8"))
        ns = {"svg": "http://www.w3.org/2000/svg"}
        paths = tree.findall("svg:path", ns)
        circles = tree.findall("svg:circle", ns)
        titles = tree.findall("svg:title", ns)
        if len(paths) < 3:
            errors.append(f"spinner.svg 圆弧数量不足: {len(paths)}")
        if len(circles) < 1:
            errors.append("spinner.svg 缺少轨道圆形")
        if not titles:
            errors.append("spinner.svg 缺少 title")
        if tree.attrib.get("data-order") != "11620":
            errors.append("spinner.svg 缺少 data-order=11620")
    except ET.ParseError as exc:
        errors.append(f"spinner.svg XML 解析失败: {exc}")

    return errors, f"assets={len(asset_files)} asset_rows_checked={checked} license_rows={len(row_map)}"


def check_rubric():
    errors = []
    path = PKG / "rubric" / "rubric.md"
    if not path.is_file():
        return ["缺少 rubric/rubric.md"], ""
    text = path.read_text(encoding="utf-8")
    tables = parse_markdown_tables(text)
    target = None
    for header, rows in tables:
        if "维度" in header and "达标条件" in header and "判定方式" in header and "是/否" in header:
            target = (header, rows)
            break
    if target is None:
        return ["rubric.md 缺少包含 维度/达标条件/判定方式/是/否 的判定表"], ""
    header, rows = target
    idx = {name: header.index(name) for name in header}
    dims = {}
    quant_text = []
    for row in rows:
        if len(row) < len(header):
            errors.append(f"rubric 行缺列: {row}")
            continue
        dim = row[idx["维度"]]
        cond = row[idx["达标条件"]]
        method = row[idx["判定方式"]]
        verdict = row[idx["是/否"]]
        dims.setdefault(dim, 0)
        dims[dim] += 1
        if not cond or not method:
            errors.append(f"rubric 行缺少达标条件或判定方式: {row}")
        if verdict not in ("是", "否"):
            errors.append(f"rubric 是/否列不是 是/否: {verdict!r}")
        if dim == "定量":
            quant_text.append(cond + " " + method)

    for required_dim in ("视觉", "功能", "定量"):
        if dims.get(required_dim, 0) < 1:
            errors.append(f"rubric 缺少维度: {required_dim}")
    joined = " ".join(quant_text)
    for token in ("中位数", "P95", "异常帧率"):
        if token not in joined:
            errors.append(f"定量维度缺少口径: {token}")
    if not re.search(r"\d+\s*ms", joined):
        errors.append("定量维度缺少毫秒阈值")
    if not re.search(r"\d+\s*%", joined):
        errors.append("定量维度缺少百分比阈值")

    return errors, f"rows={len(rows)} dims=" + ",".join(f"{k}:{v}" for k, v in dims.items())


def main() -> int:
    checks = [
        ("1/4 题目完整性", check_completeness),
        ("2/4 干净环境启动", check_clean_env_startup),
        ("3/4 素材授权", check_asset_license),
        ("4/4 rubric 三维判据", check_rubric),
    ]
    passed = 0
    for label, fn in checks:
        errors, stat = fn()
        if errors:
            print(f"[{label}] FAIL")
            for err in errors:
                print(f"  - {err}")
            if stat:
                print(f"  {stat}")
        else:
            passed += 1
            print(f"[{label}] PASS  {stat}")
    if passed == len(checks):
        print(f"{passed} passed")
        return 0
    print(f"{passed} passed, {len(checks) - passed} failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
