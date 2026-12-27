#!/usr/bin/env python3
"""starrail-farm 交付校验脚本（7 项检查）。

用法：
    python3 scripts/verify_delivery.py --root starrail-farm --godot <Godot 4.2 可执行文件>

检查项：
  1. structure      交付结构/格式说明完整
  2. project_config Godot 4.2 工程配置与 5 场景 / 8 脚本引用可解析
  3. trajectories   3 份轨迹 CSV 四列对齐、无空值、递增
  4. reviews        6 条评审可定位到版本 tag 与场景
  5. license        逐文件来源/许可/可否训练/可否改写，覆盖全部文件
  6. supply_quantity README 写明可供量 1+3 与 3.2 天/套
  7. runtime        工程能运行：3 次启动取中位数；未提供 Godot 时做静态预检

通过时打印 `DELIVERY_OK checks=7 passed=7 failed=0`；失败打印 `DELIVERY_FAIL`
并列出失败项与相关文件路径。脚本只使用 Python 标准库。
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

REQUIRED_SCENES = ["Main", "Farm", "Shop", "Quest", "HUD"]
REQUIRED_SCRIPTS = [
    "GameState",
    "PlayerController",
    "CropSystem",
    "Inventory",
    "TrajectoryRecorder",
    "SeedData",
    "ShopSystem",
    "QuestSystem",
]
REQUIRED_TRAJECTORIES = ["session_01.csv", "session_02.csv", "session_03.csv"]
REQUIRED_DOCS = [
    "README.md",
    "LICENSE.sources.md",
    "Design/draft.md",
    "History/CHANGELOG.md",
    "Reviews/review_log.md",
    "GodotProject/project.godot",
]
REQUIRED_README_SECTIONS = ["目录结构", "快速开始", "轨迹 CSV 列定义", "评审对齐方式", "可供量"]

TRAJECTORY_HEADER = ["timestamp", "frame", "action", "result_status"]
VALID_ACTIONS = {
    "move_left",
    "move_right",
    "move_up",
    "move_down",
    "interact",
    "harvest",
    "plant",
    "shop",
    "quest",
    "idle",
}
VALID_RESULT_STATUS = {
    "idle",
    "planted",
    "growing",
    "harvested",
    "failed",
    "bought",
    "sold",
    "quest_progress",
    "quest_done",
    "scene_main",
    "scene_farm",
    "scene_shop",
    "scene_quest",
    "scene_hud",
}
SESSION_MARKERS = {
    "session_01.csv": ({"plant", "harvest"}, {"growing", "harvested"}),
    "session_02.csv": ({"shop", "interact"}, {"bought", "sold"}),
    "session_03.csv": ({"quest", "interact"}, {"quest_progress", "quest_done"}),
}

IGNORED_DIR_PARTS = {".godot", "__pycache__"}
IGNORED_SUFFIXES = {".import"}


@dataclass
class CheckResult:
    name: str
    ok: bool
    details: list[str]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _parse_markdown_table(path: Path) -> tuple[list[str], list[list[str]]]:
    """读取文件里的第一个 Markdown 表格（表头 + 数据行）。"""
    header: list[str] | None = None
    rows: list[list[str]] = []
    separator_re = re.compile(r"^:?-{3,}:?$")
    for line in _read(path).splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if cells and all(separator_re.match(cell) for cell in cells):
            continue
        if header is None:
            header = cells
        else:
            rows.append(cells)
    return header or [], rows


def _clean_cell(value: str) -> str:
    return value.strip().strip("`").strip()


def _delivery_files(root: Path) -> list[str]:
    files: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORED_DIR_PARTS for part in rel.parts):
            continue
        if path.suffix in IGNORED_SUFFIXES:
            continue
        files.append(rel.as_posix())
    return files


# ------------------------------------------------------------------ 1. structure
def check_structure(root: Path) -> CheckResult:
    problems: list[str] = []
    for rel in REQUIRED_DOCS:
        if not (root / rel).is_file():
            problems.append(f"missing file: {rel}")
    for scene in REQUIRED_SCENES:
        rel = f"GodotProject/Scenes/{scene}.tscn"
        if not (root / rel).is_file():
            problems.append(f"missing file: {rel}")
    for script in REQUIRED_SCRIPTS:
        rel = f"GodotProject/Scripts/{script}.gd"
        if not (root / rel).is_file():
            problems.append(f"missing file: {rel}")
    for traj in REQUIRED_TRAJECTORIES:
        rel = f"Trajectories/{traj}"
        if not (root / rel).is_file():
            problems.append(f"missing file: {rel}")

    sprites_dir = root / "GodotProject" / "Assets" / "Sprites"
    audio_dir = root / "GodotProject" / "Assets" / "Audio"
    sprites = sorted(sprites_dir.glob("*")) if sprites_dir.is_dir() else []
    audio = sorted(audio_dir.glob("*")) if audio_dir.is_dir() else []
    svg_count = sum(1 for p in sprites if p.is_file() and p.suffix == ".svg")
    png_count = sum(1 for p in sprites if p.is_file() and p.suffix == ".png")
    wav_count = sum(1 for p in audio if p.is_file() and p.suffix == ".wav")
    if svg_count < 1:
        problems.append("missing file pattern: GodotProject/Assets/Sprites/*.svg")
    if png_count < 1:
        problems.append("missing file pattern: GodotProject/Assets/Sprites/*.png")
    if wav_count < 1:
        problems.append("missing file pattern: GodotProject/Assets/Audio/*.wav")

    readme_path = root / "README.md"
    missing_sections: list[str] = []
    if readme_path.is_file():
        readme = _read(readme_path)
        for section in REQUIRED_README_SECTIONS:
            if section not in readme:
                missing_sections.append(section)
    else:
        missing_sections = list(REQUIRED_README_SECTIONS)
    for section in missing_sections:
        problems.append(f"README.md missing section: {section}")

    files = _delivery_files(root)
    details = [
        f"files={len(files)} scenes={len(list((root / 'GodotProject' / 'Scenes').glob('*.tscn')))} "
        f"scripts={len(list((root / 'GodotProject' / 'Scripts').glob('*.gd')))} "
        f"sprites={svg_count + png_count} (svg={svg_count}, png={png_count}) audio={wav_count} "
        f"trajectories={len(list((root / 'Trajectories').glob('*.csv')))}",
        f"README sections={len(REQUIRED_README_SECTIONS) - len(missing_sections)}/{len(REQUIRED_README_SECTIONS)}",
    ]
    details.extend(problems)
    return CheckResult("structure", not problems, details)


# ------------------------------------------------------------------ 2. project_config
def check_project_config(root: Path) -> CheckResult:
    problems: list[str] = []
    project_dir = root / "GodotProject"
    project_file = project_dir / "project.godot"
    text = _read(project_file) if project_file.is_file() else ""
    if not text:
        problems.append("GodotProject/project.godot missing or empty")

    if not re.search(r"config/features\s*=\s*PackedStringArray\(\s*\"4\.2\"", text):
        problems.append("GodotProject/project.godot: config/features does not declare Godot 4.2")
    match = re.search(r'run/main_scene\s*=\s*"res://([^"]+)"', text)
    main_scene = match.group(1) if match else ""
    if not main_scene:
        problems.append("GodotProject/project.godot: run/main_scene not set")
    elif not (project_dir / main_scene).is_file():
        problems.append(f"GodotProject/{main_scene}: main scene does not exist")

    scenes = sorted((project_dir / "Scenes").glob("*.tscn"))
    scene_names = sorted(p.stem for p in scenes)
    if scene_names != sorted(REQUIRED_SCENES):
        problems.append(
            f"GodotProject/Scenes: expected {sorted(REQUIRED_SCENES)}, got {scene_names}"
        )

    ext_ref_re = re.compile(r'path="res://([^"]+)"')
    referenced: list[str] = []
    for scene_path in scenes:
        for ref in ext_ref_re.findall(_read(scene_path)):
            referenced.append(ref)
            if not (project_dir / ref).is_file():
                problems.append(f"GodotProject/Scenes/{scene_path.name}: missing res://{ref}")

    scripts = sorted((project_dir / "Scripts").glob("*.gd"))
    script_names = sorted(p.stem for p in scripts)
    if script_names != sorted(REQUIRED_SCRIPTS):
        problems.append(
            f"GodotProject/Scripts: expected {sorted(REQUIRED_SCRIPTS)}, got {script_names}"
        )
    for script_path in scripts:
        source = _read(script_path)
        if not re.search(r"^extends\s+\w+", source, re.MULTILINE):
            problems.append(f"GodotProject/Scripts/{script_path.name}: missing extends")
        if not re.search(r"^func\s+\w+\s*\(", source, re.MULTILINE):
            problems.append(f"GodotProject/Scripts/{script_path.name}: no function defined")

    # 8 个脚本都要被引用：场景 ext_resource 或脚本内 preload
    referenced_scripts = {
        Path(ref).stem for ref in referenced if ref.startswith("Scripts/")
    }
    for script_path in scripts:
        referenced_scripts.update(re.findall(r'res://Scripts/(\w+)\.gd', _read(script_path)))
    unreferenced = sorted(set(REQUIRED_SCRIPTS) - referenced_scripts)
    if unreferenced:
        problems.append(f"unreferenced scripts: {unreferenced}")

    details = [
        f"main_scene={main_scene or '?'} features=4.2 scenes={len(scenes)} scripts={len(scripts)} "
        f"ext_resources={len(referenced)} referenced_scripts={len(referenced_scripts)}"
    ]
    details.extend(problems)
    return CheckResult("project_config", not problems, details)


# ------------------------------------------------------------------ 3. trajectories
def check_trajectories(root: Path) -> CheckResult:
    problems: list[str] = []
    total_rows = 0
    aligned_rows = 0
    sessions = 0
    min_rows = None

    for name in REQUIRED_TRAJECTORIES:
        path = root / "Trajectories" / name
        if not path.is_file():
            problems.append(f"missing file: Trajectories/{name}")
            continue
        sessions += 1
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            rows = [row for row in reader if row and any(cell.strip() for cell in row)]
        if not rows:
            problems.append(f"Trajectories/{name}: empty file")
            continue
        header = [cell.strip() for cell in rows[0]]
        if header != TRAJECTORY_HEADER:
            problems.append(f"Trajectories/{name}: header {header} != {TRAJECTORY_HEADER}")
        data_rows = rows[1:]
        min_rows = len(data_rows) if min_rows is None else min(min_rows, len(data_rows))
        if len(data_rows) < 15:
            problems.append(f"Trajectories/{name}: only {len(data_rows)} data rows (<15)")

        prev_ts: float | None = None
        prev_frame: int | None = None
        seen_actions: set[str] = set()
        seen_statuses: set[str] = set()
        for line_no, row in enumerate(data_rows, start=2):
            cells = [cell.strip() for cell in row]
            total_rows += 1
            if len(cells) != 4:
                problems.append(f"Trajectories/{name}:{line_no}: expected 4 columns, got {len(cells)}")
                continue
            ts_raw, frame_raw, action, status = cells
            if ts_raw == "" or frame_raw == "" or action == "" or status == "":
                problems.append(f"Trajectories/{name}:{line_no}: empty column")
                continue
            try:
                ts = float(ts_raw)
                frame = int(frame_raw)
            except ValueError:
                problems.append(f"Trajectories/{name}:{line_no}: non-numeric timestamp/frame")
                continue
            aligned_rows += 1
            if prev_ts is not None and ts <= prev_ts:
                problems.append(f"Trajectories/{name}:{line_no}: timestamp not strictly increasing")
            if prev_frame is not None and frame <= prev_frame:
                problems.append(f"Trajectories/{name}:{line_no}: frame not strictly increasing")
            prev_ts, prev_frame = ts, frame
            if action not in VALID_ACTIONS:
                problems.append(f"Trajectories/{name}:{line_no}: unknown action {action!r}")
            if status not in VALID_RESULT_STATUS:
                problems.append(f"Trajectories/{name}:{line_no}: unknown result_status {status!r}")
            seen_actions.add(action)
            seen_statuses.add(status)

        need_actions, need_statuses = SESSION_MARKERS[name]
        if not need_actions.issubset(seen_actions) or not need_statuses.issubset(seen_statuses):
            problems.append(
                f"Trajectories/{name}: missing trajectory markers "
                f"(actions={sorted(need_actions - seen_actions)}, statuses={sorted(need_statuses - seen_statuses)})"
            )

    alignment_rate = (aligned_rows / total_rows * 100.0) if total_rows else 0.0
    if total_rows and aligned_rows != total_rows:
        problems.append(
            f"Trajectories: alignment {aligned_rows}/{total_rows} ({alignment_rate:.1f}%) < 100%"
        )
    details = [
        f"sessions={sessions} rows={total_rows} aligned={aligned_rows} "
        f"alignment_rate={alignment_rate:.1f}% min_rows_per_session={min_rows}"
    ]
    details.extend(problems)
    return CheckResult("trajectories", not problems, details)


# ------------------------------------------------------------------ 4. reviews
def check_reviews(root: Path) -> CheckResult:
    problems: list[str] = []
    changelog_path = root / "History" / "CHANGELOG.md"
    tags: list[str] = []
    if changelog_path.is_file():
        tags = re.findall(
            r"^##\s*\[?(v\d+\.\d+\.\d+)\]?", _read(changelog_path), re.MULTILINE
        )
    else:
        problems.append("missing file: History/CHANGELOG.md")
    if len(tags) < 5:
        problems.append(f"History/CHANGELOG.md: expected >=5 tags, got {len(tags)} {tags}")

    review_path = root / "Reviews" / "review_log.md"
    entries = 0
    locatable = 0
    seen_bugs: set[str] = set()
    if not review_path.is_file():
        problems.append("missing file: Reviews/review_log.md")
        return CheckResult("reviews", False, problems)

    header, rows = _parse_markdown_table(review_path)
    required_columns = ["Bug 编号", "评审者", "问题", "复现步骤", "版本号", "场景名"]
    try:
        index = {name: header.index(name) for name in required_columns}
    except ValueError as exc:
        problems.append(f"Reviews/review_log.md: missing column ({exc})")
        return CheckResult("reviews", False, problems)

    scene_names = set(REQUIRED_SCENES)
    for line_no, row in enumerate(rows, start=1):
        if len(row) < len(header):
            problems.append(f"Reviews/review_log.md: row {line_no}: column count mismatch")
            continue
        entries += 1
        bug_id = _clean_cell(row[index["Bug 编号"]])
        reviewer = _clean_cell(row[index["评审者"]])
        issue = _clean_cell(row[index["问题"]])
        repro = _clean_cell(row[index["复现步骤"]])
        version = _clean_cell(row[index["版本号"]])
        scene = _clean_cell(row[index["场景名"]])

        row_ok = True
        for label, value in (
            ("Bug 编号", bug_id),
            ("评审者", reviewer),
            ("问题", issue),
            ("复现步骤", repro),
            ("版本号", version),
            ("场景名", scene),
        ):
            if not value:
                problems.append(f"Reviews/review_log.md: row {line_no}: empty {label}")
                row_ok = False
        if bug_id:
            if not re.fullmatch(r"BUG-\d{3}", bug_id):
                problems.append(f"Reviews/review_log.md: row {line_no}: bad bug id {bug_id!r}")
                row_ok = False
            elif bug_id in seen_bugs:
                problems.append(f"Reviews/review_log.md: row {line_no}: duplicate bug id {bug_id}")
                row_ok = False
            seen_bugs.add(bug_id)
        if version and version not in tags:
            problems.append(
                f"Reviews/review_log.md: row {line_no}: version {version!r} not in CHANGELOG tags {tags}"
            )
            row_ok = False
        if scene and scene not in scene_names:
            problems.append(
                f"Reviews/review_log.md: row {line_no}: scene {scene!r} not in Scenes/ {sorted(scene_names)}"
            )
            row_ok = False
        if row_ok:
            locatable += 1

    if entries < 6:
        problems.append(f"Reviews/review_log.md: expected >=6 entries, got {entries}")
    locate_rate = (locatable / entries * 100.0) if entries else 0.0
    if entries and locatable != entries:
        problems.append(
            f"Reviews/review_log.md: locate_rate {locatable}/{entries} ({locate_rate:.1f}%) < 100%"
        )
    details = [
        f"entries={entries} locatable={locatable} locate_rate={locate_rate:.1f}% "
        f"versions={len(tags)} ({','.join(tags)})"
    ]
    details.extend(problems)
    return CheckResult("reviews", not problems, details)


# ------------------------------------------------------------------ 5. license
def _is_allowed(cell: str) -> bool:
    value = cell.strip().lower()
    bad_tokens = ["禁止", "不允许", "不可", "否", "no", "false", "forbid", "deny", "disallow"]
    if any(token in value for token in bad_tokens):
        return False
    good_tokens = ["允许", "可以", "yes", "true", "allow", "是"]
    return any(token in value for token in good_tokens)


def check_license(root: Path) -> CheckResult:
    problems: list[str] = []
    license_path = root / "LICENSE.sources.md"
    if not license_path.is_file():
        return CheckResult("license", False, ["missing file: LICENSE.sources.md"])

    header, rows = _parse_markdown_table(license_path)
    required_columns = ["文件", "来源", "许可证", "可否训练", "可否改写"]
    try:
        index = {name: header.index(name) for name in required_columns}
    except ValueError as exc:
        return CheckResult("license", False, [f"LICENSE.sources.md: missing column ({exc})"])

    listed: set[str] = set()
    train_allowed = 0
    rewrite_allowed = 0
    for line_no, row in enumerate(rows, start=1):
        if len(row) < len(header):
            problems.append(f"LICENSE.sources.md: row {line_no}: column count mismatch")
            continue
        file_rel = _clean_cell(row[index["文件"]])
        source = _clean_cell(row[index["来源"]])
        license_name = _clean_cell(row[index["许可证"]])
        train = _clean_cell(row[index["可否训练"]])
        rewrite = _clean_cell(row[index["可否改写"]])
        if not file_rel:
            problems.append(f"LICENSE.sources.md: row {line_no}: empty 文件")
            continue
        if file_rel in listed:
            problems.append(f"LICENSE.sources.md: duplicate entry {file_rel}")
        listed.add(file_rel)
        if not (root / file_rel).is_file():
            problems.append(f"LICENSE.sources.md: referenced file missing: {file_rel}")
        if not source:
            problems.append(f"LICENSE.sources.md: {file_rel}: empty 来源")
        if not license_name:
            problems.append(f"LICENSE.sources.md: {file_rel}: empty 许可证")
        if not _is_allowed(train):
            problems.append(f"LICENSE.sources.md: {file_rel}: 可否训练={train!r} not allowed")
        else:
            train_allowed += 1
        if not _is_allowed(rewrite):
            problems.append(f"LICENSE.sources.md: {file_rel}: 可否改写={rewrite!r} not allowed")
        else:
            rewrite_allowed += 1

    actual = set(_delivery_files(root))
    missing = sorted(actual - listed)
    extra = sorted(listed - actual)
    for rel in missing:
        problems.append(f"LICENSE.sources.md: file not listed: {rel}")
    for rel in extra:
        problems.append(f"LICENSE.sources.md: listed file not in delivery: {rel}")

    details = [
        f"files={len(actual)} listed={len(listed)} missing={len(missing)} extra={len(extra)} "
        f"train_allowed={train_allowed} rewrite_allowed={rewrite_allowed}"
    ]
    details.extend(problems)
    return CheckResult("license", not problems, details)


# ------------------------------------------------------------------ 6. supply_quantity
def check_supply_quantity(root: Path) -> CheckResult:
    problems: list[str] = []
    readme_path = root / "README.md"
    if not readme_path.is_file():
        return CheckResult("supply_quantity", False, ["missing file: README.md"])
    text = _read(readme_path)
    patterns = {
        "可供量": r"可供量",
        "1+3": r"1\s*\+\s*3",
        "标品 1 套": r"标品\s*\*{0,2}\s*1\s*套",
        "同结构可再造 3 套": r"同结构可再造\s*\*{0,2}\s*3\s*套",
        "每套 3.2 天": r"3\.2\s*天",
    }
    matched: list[str] = []
    for label, pattern in patterns.items():
        if re.search(pattern, text):
            matched.append(label)
        else:
            problems.append(f"README.md: 可供量声明缺少 {label!r}")
    details = [f"supply_patterns={len(matched)}/{len(patterns)} matched={','.join(matched)}"]
    details.extend(problems)
    return CheckResult("supply_quantity", not problems, details)


# ------------------------------------------------------------------ 7. runtime
def _resolve_godot(explicit: str | None) -> tuple[str | None, str]:
    if explicit:
        candidate = Path(explicit)
        if candidate.is_file():
            return str(candidate), explicit
        found = shutil.which(explicit)
        if found:
            return found, explicit
        return None, explicit
    env_bin = os.environ.get("GODOT_BIN")
    if env_bin:
        candidate = Path(env_bin)
        if candidate.is_file():
            return str(candidate), env_bin
        found = shutil.which(env_bin)
        if found:
            return found, env_bin
        return None, env_bin
    for name in ("godot", "godot4", "godot4.2"):
        found = shutil.which(name)
        if found:
            return found, name
    return None, ""


def _static_runtime_precheck(root: Path) -> list[str]:
    problems: list[str] = []
    project_dir = root / "GodotProject"
    required = [
        "project.godot",
        "Scenes/Main.tscn",
        "Scenes/Farm.tscn",
        "Scenes/Shop.tscn",
        "Scenes/Quest.tscn",
        "Scenes/HUD.tscn",
        "Scripts/GameState.gd",
        "Scripts/TrajectoryRecorder.gd",
    ]
    for rel in required:
        if not (project_dir / rel).is_file():
            problems.append(f"missing file: GodotProject/{rel}")
    game_state = project_dir / "Scripts" / "GameState.gd"
    if game_state.is_file():
        text = _read(game_state)
        for marker in ("--smoke-test", "run_smoke_test", "SMOKE_OK", "STARRAIL_FARM_READY"):
            if marker not in text:
                problems.append(f"GodotProject/Scripts/GameState.gd: missing smoke marker {marker!r}")
    return problems


def check_runtime(
    root: Path,
    godot: str | None = None,
    cold_starts: int = 3,
    timeout: float = 60.0,
) -> CheckResult:
    binary, label = _resolve_godot(godot)
    if binary is None:
        problems = _static_runtime_precheck(root)
        if godot:
            problems.insert(0, f"godot executable not found: {godot}")
        details = [f"godot=absent mode=static_precheck static_problems={len(problems)}"]
        details.extend(problems)
        return CheckResult("runtime", not problems, details)

    project_dir = (root / "GodotProject").resolve()
    times_ms: list[float] = []
    problems: list[str] = []
    for run_index in range(1, cold_starts + 1):
        command = [
            binary,
            "--headless",
            "--path",
            str(project_dir),
            "--",
            "--smoke-test",
        ]
        started = time.perf_counter()
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(root),
            )
            elapsed_ms = (time.perf_counter() - started) * 1000.0
        except (OSError, subprocess.TimeoutExpired) as exc:
            problems.append(f"run {run_index}: {type(exc).__name__}: {exc} (GodotProject/{project_dir.name})")
            continue
        output = (completed.stdout or "") + (completed.stderr or "")
        run_ok = (
            completed.returncode == 0
            and "STARRAIL_FARM_READY" in output
            and "SMOKE_OK" in output
            and "SMOKE_FAIL" not in output
        )
        if not run_ok:
            snippet = " | ".join(line.strip() for line in output.splitlines() if line.strip())[:400]
            problems.append(
                f"run {run_index}: rc={completed.returncode} output={snippet!r} "
                f"(GodotProject/Scenes/Main.tscn)"
            )
        else:
            times_ms.append(elapsed_ms)

    median_ms = statistics.median(times_ms) if times_ms else None
    runs_text = ",".join(f"{value:.1f}" for value in times_ms)
    details = [
        f"godot={label} mode=exec cold_starts={cold_starts} ok_runs={len(times_ms)} "
        f"median_ms={median_ms:.1f}" if median_ms is not None else
        f"godot={label} mode=exec cold_starts={cold_starts} ok_runs=0 median_ms=none",
        f"runs_ms=[{runs_text}]",
    ]
    if len(times_ms) != cold_starts:
        problems.append(f"runtime: {cold_starts - len(times_ms)}/{cold_starts} cold starts failed")
    details.extend(problems)
    return CheckResult("runtime", not problems, details)


# ------------------------------------------------------------------ runner
def run_all_checks(
    root: Path,
    godot: str | None = None,
    cold_starts: int = 3,
    timeout: float = 60.0,
) -> list[CheckResult]:
    checks = [
        ("structure", lambda: check_structure(root)),
        ("project_config", lambda: check_project_config(root)),
        ("trajectories", lambda: check_trajectories(root)),
        ("reviews", lambda: check_reviews(root)),
        ("license", lambda: check_license(root)),
        ("supply_quantity", lambda: check_supply_quantity(root)),
        ("runtime", lambda: check_runtime(root, godot=godot, cold_starts=cold_starts, timeout=timeout)),
    ]
    results: list[CheckResult] = []
    for name, fn in checks:
        try:
            results.append(fn())
        except Exception as exc:  # noqa: BLE001 - 校验脚本要把异常转成失败项
            results.append(CheckResult(name, False, [f"exception: {type(exc).__name__}: {exc}"]))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="starrail-farm 交付校验（7 项检查）")
    parser.add_argument("--root", default="starrail-farm", help="交付根目录（默认 starrail-farm）")
    parser.add_argument("--godot", default=None, help="Godot 4.2 可执行文件路径或名称；缺省读 GODOT_BIN")
    parser.add_argument("--cold-starts", type=int, default=3, help="冷启动次数（默认 3，取中位数）")
    parser.add_argument("--timeout", type=float, default=60.0, help="单次启动超时秒数（默认 60）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 结果")
    args = parser.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print(f"DELIVERY_FAIL checks=7 passed=0 failed=7")
        print(f"root not found: {args.root}")
        return 2

    results = run_all_checks(
        root,
        godot=args.godot,
        cold_starts=args.cold_starts,
        timeout=args.timeout,
    )
    passed = sum(1 for result in results if result.ok)
    failed = len(results) - passed
    ok = failed == 0

    if args.json:
        print(json.dumps({"ok": ok, "checks": len(results), "passed": passed, "failed": failed,
                          "results": [asdict(result) for result in results]}, ensure_ascii=False, indent=2))
        return 0 if ok else 1

    prefix = "DELIVERY_OK" if ok else "DELIVERY_FAIL"
    print(f"{prefix} checks={len(results)} passed={passed} failed={failed}")
    for position, result in enumerate(results, start=1):
        tag = "PASS" if result.ok else "FAIL"
        print(f"[{tag}] {position}/{len(results)} {result.name}: {'; '.join(result.details)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
