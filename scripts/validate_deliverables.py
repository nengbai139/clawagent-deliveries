#!/usr/bin/env python3
"""遗迹守卫者（订单 16651）交付物校验器 —— 仅使用 Python 标准库。

用法（在仓库根目录）：
    python scripts/validate_deliverables.py --root relic-guardian
    python scripts/validate_deliverables.py --root relic-guardian \
        --unity-path "/path/to/Unity"          # 可选：Unity 2022.3 batchmode 探测

参数载体：
- 阈值/路径/列名全部来自 <root>/config/validation.json（可用 --config 覆盖）；
- --root / --config / --unity-path 未传时读取环境变量
  RELIC_VALIDATE_ROOT / RELIC_CONFIG / RELIC_UNITY_PATH；
- 源码中不写死绝对路径与业务阈值。
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

DEFAULT_ROOT = "relic-guardian"
DEFAULT_CONFIG_REL = "config/validation.json"
ENV_ROOT = "RELIC_VALIDATE_ROOT"
ENV_CONFIG = "RELIC_CONFIG"
ENV_UNITY_PATH = "RELIC_UNITY_PATH"
UNITY_EXECUTE_METHOD = "RelicGuardian.EditorTools.ValidateProject.Run"
UNITY_REPORT_REL = "UnityProject/Temp/relic_validate_report.json"

REQUIRED_CONFIG_KEYS = (
    "required_paths",
    "readme",
    "unity",
    "trajectory",
    "reviews",
    "license",
    "supply",
    "history",
    "design",
)


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str
    metrics: Dict[str, object] = field(default_factory=dict)


class ConfigError(Exception):
    """配置文件缺失或结构不合法。"""


def load_config(root: Path, config_path: Optional[Path]) -> dict:
    path = config_path if config_path is not None else root / DEFAULT_CONFIG_REL
    if not path.is_file():
        raise ConfigError(f"config not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config is not valid JSON: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"config root must be an object: {path}")
    missing = [key for key in REQUIRED_CONFIG_KEYS if key not in data]
    if missing:
        raise ConfigError(f"config missing keys: {', '.join(missing)}")
    return data


def read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def parse_markdown_tables(text: str) -> List[Tuple[List[str], List[Dict[str, str]]]]:
    """解析 markdown 中的管道表格，返回 [(headers, rows), ...]。"""
    blocks: List[List[str]] = []
    current: List[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            current.append(stripped)
            continue
        if current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)

    tables: List[Tuple[List[str], List[Dict[str, str]]]] = []
    for block in blocks:
        if len(block) < 2:
            continue
        header_cells = split_row(block[0])
        separator_cells = split_row(block[1])
        if len(separator_cells) != len(header_cells):
            continue
        if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in separator_cells):
            continue
        rows: List[Dict[str, str]] = []
        for line in block[2:]:
            cells = split_row(line)
            if len(cells) != len(header_cells):
                continue
            rows.append(dict(zip(header_cells, cells)))
        tables.append((header_cells, rows))
    return tables


def split_row(line: str) -> List[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def find_table(text: str, required_columns: Sequence[str]) -> Optional[Tuple[List[str], List[Dict[str, str]]]]:
    for headers, rows in parse_markdown_tables(text):
        if all(column in headers for column in required_columns):
            return headers, rows
    return None


def extract_versions(root: Path, cfg: dict) -> List[str]:
    history_cfg = cfg["history"]
    text = read_text(root / history_cfg["path"])
    pattern = re.compile(history_cfg["version_pattern"])
    versions: List[str] = []
    for match in pattern.finditer(text):
        value = match.group(1)
        if value not in versions:
            versions.append(value)
    return versions


def script_meta_guid(script_path: Path) -> str:
    meta = read_text(Path(str(script_path) + ".meta"))
    match = re.search(r"^guid:\s*([0-9a-fA-F]{32})\s*$", meta, re.MULTILINE)
    return match.group(1) if match else ""


def check_structure_and_format(root: Path, cfg: dict) -> CheckResult:
    required_paths = cfg["required_paths"]
    missing_paths = [rel for rel in required_paths if not (root / rel).exists()]
    readme_cfg = cfg["readme"]
    readme_text = read_text(root / readme_cfg["path"])
    missing_markers = [marker for marker in readme_cfg["required_markers"] if marker not in readme_text]
    ok = not missing_paths and not missing_markers
    detail = (
        f"required_paths={len(required_paths) - len(missing_paths)}/{len(required_paths)}"
        f" readme_markers={len(readme_cfg['required_markers']) - len(missing_markers)}"
        f"/{len(readme_cfg['required_markers'])} readme_chars={len(readme_text)}"
    )
    if missing_paths:
        detail += f" missing_paths={missing_paths}"
    if missing_markers:
        detail += f" missing_markers={missing_markers}"
    return CheckResult(
        "structure_and_format",
        ok,
        detail,
        {"missing_paths": missing_paths, "missing_markers": missing_markers},
    )


def check_unity_project(root: Path, cfg: dict) -> CheckResult:
    unity_cfg = cfg["unity"]
    problems: List[str] = []

    version_text = read_text(root / unity_cfg["project_settings_version"])
    match = re.search(r"^m_EditorVersion:\s*(\S+)\s*$", version_text, re.MULTILINE)
    editor_version = match.group(1) if match else ""
    if not editor_version.startswith(unity_cfg["editor_version_prefix"]):
        problems.append(f"editor_version={editor_version or 'missing'}")

    manifest_text = read_text(root / unity_cfg["manifest"])
    try:
        manifest = json.loads(manifest_text) if manifest_text else {}
    except json.JSONDecodeError:
        manifest = {}
    dependencies = manifest.get("dependencies") if isinstance(manifest, dict) else None
    if not isinstance(dependencies, dict) or not dependencies:
        problems.append("manifest dependencies missing")

    scene_text = read_text(root / unity_cfg["scene_file"])
    if "%YAML 1.1" not in scene_text:
        problems.append("scene YAML header missing")
    scene_roots_found = 0
    for scene_name in unity_cfg["scene_names"]:
        if re.search(rf"m_Name:\s*{re.escape(scene_name)}\s*$", scene_text, re.MULTILINE):
            scene_roots_found += 1
        else:
            problems.append(f"scene root missing: {scene_name}")

    scripts_checked = 0
    for rel_path, class_name in unity_cfg["script_classes"].items():
        script_text = read_text(root / rel_path)
        if not script_text:
            problems.append(f"script missing: {rel_path}")
            continue
        scripts_checked += 1
        if not re.search(rf"\bclass\s+{re.escape(class_name)}\b", script_text):
            problems.append(f"class {class_name} not found in {rel_path}")

    for scene_component_script in (
        "UnityProject/Assets/Scripts/LevelManager.cs",
        "UnityProject/Assets/Scripts/TrajectoryRecorder.cs",
    ):
        guid = script_meta_guid(root / scene_component_script)
        if not guid:
            problems.append(f"meta guid missing: {scene_component_script}")
        elif guid not in scene_text:
            problems.append(f"scene does not reference {scene_component_script} guid")

    config_text = read_text(root / unity_cfg["config_file"])
    try:
        game_config = json.loads(config_text) if config_text else {}
    except json.JSONDecodeError:
        game_config = {}
    player_cfg = game_config.get("player") if isinstance(game_config, dict) else None
    if not isinstance(player_cfg, dict):
        problems.append("game_config.player missing")
    else:
        for key, expected in unity_cfg["expected_player_defaults"].items():
            actual = player_cfg.get(key)
            if not isinstance(actual, (int, float)) or float(actual) != float(expected):
                problems.append(f"player.{key}={actual!r} expected {expected!r}")

    levels = game_config.get("levels") if isinstance(game_config, dict) else None
    level_ids = [item.get("id") for item in levels if isinstance(item, dict)] if isinstance(levels, list) else []
    if len(level_ids) < unity_cfg["min_levels"]:
        problems.append(f"levels={len(level_ids)} < {unity_cfg['min_levels']}")
    missing_level_ids = [name for name in unity_cfg["scene_names"] if name not in level_ids]
    if missing_level_ids:
        problems.append(f"levels missing ids: {missing_level_ids}")

    for script_rel in unity_cfg.get("editor_scripts", []):
        if not (root / script_rel).is_file():
            problems.append(f"editor script missing: {script_rel}")

    ok = not problems
    detail = (
        f"editor={editor_version or 'missing'} scene_roots={scene_roots_found}"
        f"/{len(unity_cfg['scene_names'])} scripts={scripts_checked}"
        f"/{len(unity_cfg['script_classes'])} levels={len(level_ids)}"
    )
    if problems:
        detail += f" problems={problems}"
    return CheckResult(
        "unity_project",
        ok,
        detail,
        {"problems": problems, "levels": len(level_ids), "scene_roots": scene_roots_found},
    )


def _parse_int(value: str) -> Optional[int]:
    try:
        return int(value.strip())
    except (TypeError, ValueError):
        return None


def check_trajectory_alignment(root: Path, cfg: dict) -> CheckResult:
    trajectory_cfg = cfg["trajectory"]
    unity_cfg = cfg["unity"]
    versions = set(extract_versions(root, cfg))
    scenes = set(unity_cfg["scene_names"])
    allowed_inputs = set(trajectory_cfg["allowed_inputs"])
    allowed_results = set(trajectory_cfg["allowed_results"])
    required_columns = list(trajectory_cfg["required_columns"])

    directory = root / trajectory_cfg["dir"]
    csv_files = sorted(directory.glob("*.csv")) if directory.is_dir() else []
    problems: List[str] = []
    if len(csv_files) < int(trajectory_cfg["min_sessions"]):
        problems.append(f"sessions={len(csv_files)} < {trajectory_cfg['min_sessions']}")

    total_rows = 0
    aligned_rows = 0
    per_file: Dict[str, int] = {}
    first_invalid: Optional[str] = None

    for csv_path in csv_files:
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames or []
            missing_columns = [column for column in required_columns if column not in fieldnames]
            if missing_columns:
                problems.append(f"{csv_path.name} missing columns {missing_columns}")
                continue
            prev_timestamp: Optional[int] = None
            prev_frame: Optional[int] = None
            file_rows = 0
            for line_no, row in enumerate(reader, start=2):
                file_rows += 1
                total_rows += 1
                row_ok = True
                reason = ""
                timestamp = _parse_int(row.get("timestamp_ms", ""))
                frame = _parse_int(row.get("frame_no", ""))
                input_key = (row.get("input_key") or "").strip()
                result = (row.get("result") or "").strip()
                version = (row.get("version") or "").strip()
                scene = (row.get("scene") or "").strip()

                if timestamp is None or timestamp <= 0 or (prev_timestamp is not None and timestamp <= prev_timestamp):
                    row_ok, reason = False, "timestamp_ms not strictly increasing"
                elif frame is None or frame <= 0 or (prev_frame is not None and frame <= prev_frame):
                    row_ok, reason = False, "frame_no not strictly increasing"
                elif input_key not in allowed_inputs:
                    row_ok, reason = False, f"input_key={input_key!r}"
                elif result not in allowed_results:
                    row_ok, reason = False, f"result={result!r}"
                elif version not in versions:
                    row_ok, reason = False, f"version={version!r}"
                elif scene not in scenes:
                    row_ok, reason = False, f"scene={scene!r}"

                if timestamp is not None:
                    prev_timestamp = timestamp
                if frame is not None:
                    prev_frame = frame
                if row_ok:
                    aligned_rows += 1
                elif first_invalid is None:
                    first_invalid = f"{csv_path.name}:{line_no} {reason}"
            per_file[csv_path.name] = file_rows
            if file_rows < int(trajectory_cfg["min_rows"]):
                problems.append(f"{csv_path.name} rows={file_rows} < {trajectory_cfg['min_rows']}")

    alignment_rate = (aligned_rows / total_rows) if total_rows else 0.0
    if total_rows == 0:
        problems.append("no trajectory rows")
    elif alignment_rate < float(trajectory_cfg["min_alignment_rate"]):
        problems.append(f"alignment_rate={alignment_rate:.4f} < {trajectory_cfg['min_alignment_rate']}")
    if first_invalid:
        problems.append(f"invalid row: {first_invalid}")

    ok = not problems
    detail = (
        f"sessions={len(csv_files)} rows={total_rows} aligned={aligned_rows}"
        f" alignment_rate={alignment_rate:.3f} files={per_file}"
    )
    if problems:
        detail += f" problems={problems}"
    return CheckResult(
        "trajectory_alignment",
        ok,
        detail,
        {"rows": total_rows, "aligned": aligned_rows, "alignment_rate": alignment_rate},
    )


def check_review_locator(root: Path, cfg: dict) -> CheckResult:
    review_cfg = cfg["reviews"]
    unity_cfg = cfg["unity"]
    versions = set(extract_versions(root, cfg))
    scenes = set(unity_cfg["scene_names"])
    required_columns = list(review_cfg["required_columns"])

    text = read_text(root / review_cfg["path"])
    table = find_table(text, required_columns)
    problems: List[str] = []
    rows: List[Dict[str, str]] = []
    if table is None:
        problems.append("review table not found or columns missing")
    else:
        rows = table[1]
        if len(rows) < int(review_cfg["min_rows"]):
            problems.append(f"rows={len(rows)} < {review_cfg['min_rows']}")

    covered_scenes = set()
    seen_versions = set()
    bug_ids = set()
    for index, row in enumerate(rows, start=1):
        bug_id = row.get("Bug 编号", "").strip()
        version = row.get("版本", "").strip()
        scene = row.get("场景", "").strip()
        reviewer = row.get("评审者", "").strip()
        description = row.get("问题描述", "").strip()
        steps = row.get("复现步骤", "").strip()
        missing = [
            column for column in required_columns if not (row.get(column) or "").strip()
        ]
        if missing:
            problems.append(f"row {bug_id or index} empty columns {missing}")
            continue
        if version not in versions:
            problems.append(f"row {bug_id} version {version!r} not in changelog")
            continue
        if scene not in scenes:
            problems.append(f"row {bug_id} scene {scene!r} not in scene names")
            continue
        if bug_id in bug_ids:
            problems.append(f"duplicate bug id {bug_id}")
            continue
        if not (reviewer and description and steps):
            problems.append(f"row {bug_id} reviewer/description/steps empty")
            continue
        bug_ids.add(bug_id)
        covered_scenes.add(scene)
        seen_versions.add(version)

    missing_scenes = [scene for scene in review_cfg["required_scenes"] if scene not in covered_scenes]
    if missing_scenes:
        problems.append(f"scenes not covered: {missing_scenes}")
    if len(seen_versions) < int(review_cfg["min_distinct_versions"]):
        problems.append(f"distinct_versions={len(seen_versions)} < {review_cfg['min_distinct_versions']}")

    ok = not problems
    detail = (
        f"rows={len(rows)} scenes={len(covered_scenes)}/{len(review_cfg['required_scenes'])}"
        f" versions={len(seen_versions)} ({','.join(sorted(seen_versions))})"
    )
    if problems:
        detail += f" problems={problems}"
    return CheckResult("review_locator", ok, detail, {"rows": len(rows), "scenes": len(covered_scenes)})


def is_truthy(value: str, truthy_tokens: Sequence[str]) -> bool:
    normalized = value.strip().lower()
    if not normalized:
        return False
    return normalized in {token.strip().lower() for token in truthy_tokens}


def row_matches_file(pattern: str, relative_path: str) -> bool:
    pure = pattern.strip().strip("`")
    if not pure:
        return False
    if pure.endswith("/"):
        return relative_path.startswith(pure)
    if any(char in pure for char in "*?["):
        return fnmatch.fnmatch(relative_path, pure)
    return pure == relative_path


def check_license_sources(root: Path, cfg: dict) -> CheckResult:
    license_cfg = cfg["license"]
    truthy_tokens = list(license_cfg["truthy_tokens"])
    required_columns = list(license_cfg["required_columns"])
    text = read_text(root / license_cfg["path"])
    table = find_table(text, required_columns)
    problems: List[str] = []
    patterns: List[str] = []
    if table is None:
        problems.append("license table not found or columns missing")
    else:
        headers, rows = table
        if not rows:
            problems.append("license table has no rows")
        for row in rows:
            file_pattern = row.get("文件", "").strip()
            source = row.get("来源", "").strip()
            license_name = row.get("许可证", "").strip()
            allow_train = row.get("允许训练", "").strip()
            allow_rewrite = row.get("允许改写", "").strip()
            if not file_pattern:
                problems.append("license row with empty 文件")
                continue
            patterns.append(file_pattern)
            if not source or not license_name:
                problems.append(f"{file_pattern}: source/license empty")
                continue
            if not is_truthy(allow_train, truthy_tokens):
                problems.append(f"{file_pattern}: 允许训练={allow_train!r}")
            if not is_truthy(allow_rewrite, truthy_tokens):
                problems.append(f"{file_pattern}: 允许改写={allow_rewrite!r}")

    all_files = sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    )
    uncovered = [
        relative
        for relative in all_files
        if not any(row_matches_file(pattern, relative) for pattern in patterns)
    ]
    if uncovered:
        problems.append(f"uncovered files={len(uncovered)} e.g. {uncovered[:3]}")

    ok = not problems
    detail = (
        f"rows={len(patterns)} files={len(all_files)} covered={len(all_files) - len(uncovered)}"
        f"/{len(all_files)} train_allowed=yes rewrite_allowed=yes"
    )
    if problems:
        detail += f" problems={problems}"
    return CheckResult(
        "license_sources",
        ok,
        detail,
        {"rows": len(patterns), "files": len(all_files), "uncovered": uncovered},
    )


def check_supply_capacity(root: Path, cfg: dict) -> CheckResult:
    supply_cfg = cfg["supply"]
    text = read_text(root / supply_cfg["path"])
    patterns = list(supply_cfg["patterns"])
    matched = [pattern for pattern in patterns if re.search(pattern, text)]
    missing = [pattern for pattern in patterns if pattern not in matched]
    ok = not missing and bool(patterns)
    detail = f"patterns={len(matched)}/{len(patterns)}"
    if missing:
        detail += f" missing={missing}"
    return CheckResult("supply_capacity", ok, detail, {"missing": missing})


def check_design_and_history(root: Path, cfg: dict) -> CheckResult:
    design_cfg = cfg["design"]
    history_cfg = cfg["history"]
    design_text = read_text(root / design_cfg["path"])
    missing_markers = [marker for marker in design_cfg["required_markers"] if marker not in design_text]
    versions = extract_versions(root, cfg)
    problems: List[str] = []
    if len(design_text) < int(design_cfg["min_chars"]):
        problems.append(f"design chars={len(design_text)} < {design_cfg['min_chars']}")
    if missing_markers:
        problems.append(f"design missing markers={missing_markers}")
    if len(versions) < int(history_cfg["min_versions"]):
        problems.append(f"changelog versions={len(versions)} < {history_cfg['min_versions']}")
    ok = not problems
    detail = (
        f"design_chars={len(design_text)} design_markers={len(design_cfg['required_markers']) - len(missing_markers)}"
        f"/{len(design_cfg['required_markers'])} changelog_versions={len(versions)}"
    )
    if problems:
        detail += f" problems={problems}"
    return CheckResult(
        "design_history",
        ok,
        detail,
        {"design_chars": len(design_text), "versions": versions},
    )


CheckFunction = Callable[[Path, dict], CheckResult]

CHECKS: List[Tuple[str, CheckFunction]] = [
    ("structure_and_format", check_structure_and_format),
    ("unity_project", check_unity_project),
    ("trajectory_alignment", check_trajectory_alignment),
    ("review_locator", check_review_locator),
    ("license_sources", check_license_sources),
    ("supply_capacity", check_supply_capacity),
    ("design_history", check_design_and_history),
]


def run_checks(root: Path, cfg: dict) -> List[CheckResult]:
    results: List[CheckResult] = []
    for name, check_function in CHECKS:
        try:
            result = check_function(root, cfg)
        except Exception as exc:  # noqa: BLE001 - 校验器不能因单项异常而中断汇总
            result = CheckResult(name, False, f"exception: {type(exc).__name__}: {exc}")
        results.append(result)
    return results


def build_unity_batch_command(editor_path: Path, project_dir: Path) -> List[str]:
    return [
        str(editor_path),
        "-batchmode",
        "-nographics",
        "-quit",
        "-projectPath",
        str(project_dir),
        "-executeMethod",
        UNITY_EXECUTE_METHOD,
        "-logFile",
        "-",
    ]


def run_unity_probe(editor_path: Path, root: Path, cfg: dict) -> CheckResult:
    project_dir = root / "UnityProject"
    report_path = root / UNITY_REPORT_REL
    timeout_seconds = int(cfg["unity"].get("probe_timeout_seconds", 600))
    if not editor_path.is_file():
        return CheckResult("unity_runtime", False, f"editor not found: {editor_path}")
    if report_path.exists():
        report_path.unlink()
    command = build_unity_batch_command(editor_path, project_dir)
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return CheckResult("unity_runtime", False, f"timeout after {timeout_seconds}s")
    report: dict = {}
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            report = {}
    ok = completed.returncode == 0 and report.get("ok") is True
    failures = report.get("failures", [])
    detail = (
        f"exit={completed.returncode} report_ok={report.get('ok')!r}"
        f" unity_version={report.get('unity_version')!r} failures={failures}"
    )
    return CheckResult("unity_runtime", ok, detail, {"exit": completed.returncode, "report": report})


def print_result(result: CheckResult, elapsed_seconds: float) -> None:
    status = "PASS" if result.ok else "FAIL"
    print(f"{status} {result.name} ({elapsed_seconds:.3f}s): {result.detail}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="校验遗迹守卫者交付物")
    parser.add_argument(
        "--root",
        default=os.environ.get(ENV_ROOT, DEFAULT_ROOT),
        help="交付物根目录（默认读 RELIC_VALIDATE_ROOT 或 relic-guardian）",
    )
    parser.add_argument(
        "--config",
        default=os.environ.get(ENV_CONFIG),
        help="校验配置 JSON（默认 <root>/config/validation.json）",
    )
    parser.add_argument(
        "--unity-path",
        default=os.environ.get(ENV_UNITY_PATH),
        help="可选：Unity 2022.3 可执行文件，传入后运行 batchmode 探测",
    )
    args = parser.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print(f"FAIL config: root directory not found: {root}")
        return 1
    config_path = Path(args.config) if args.config else None
    try:
        cfg = load_config(root, config_path)
    except ConfigError as exc:
        print(f"FAIL config: {exc}")
        return 1

    started = time.perf_counter()
    results = run_checks(root, cfg)
    elapsed = time.perf_counter() - started
    for result in results:
        print_result(result, elapsed)
    if args.unity_path:
        probe_started = time.perf_counter()
        probe_result = run_unity_probe(Path(args.unity_path), root, cfg)
        print_result(probe_result, time.perf_counter() - probe_started)
        results.append(probe_result)
    else:
        print("SKIP unity_runtime (no --unity-path; set RELIC_UNITY_PATH to enable)")

    passed = sum(1 for result in results if result.ok)
    failed = len(results) - passed
    total_elapsed = time.perf_counter() - started
    if failed == 0:
        print(f"{passed} passed in {total_elapsed:.3f}s")
    else:
        print(f"{passed} passed, {failed} failed in {total_elapsed:.3f}s")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
