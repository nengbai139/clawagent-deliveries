#!/usr/bin/env python3
"""Validate the order-16656 B3 game delivery (b3_game_07644/).

Checks (7):
  1. 文件完整性          MANIFEST 全量文件表与真实文件树一致
  2. 场景版本映射        版本历史 / 场景 / 关卡配置 / EditorBuildSettings 一致
  3. 轨迹对齐            画面·操作·结果三要素按帧号与时间戳对齐，误差 <= 1 帧
  4. 评审定位            两位评审均含版本、场景、Bug 复现步骤与 0 错误率记录
  5. 可供量              MANIFEST 写明同类可供量与每次交付数量/单位
  6. 来源授权            SOURCES 覆盖全部文件，且许可证覆盖 AI 训练与改写
  7. 结构一致性          Unity 2022.3 工程结构、脚本、配置与无硬编码检查

Only the Python standard library is used. Exit code 0 and final line "7 passed"
when every check passes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Callable, Dict, List, Tuple


class ValidationError(Exception):
    def __init__(self, errors: List[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _fail(errors: List[str]) -> None:
    if errors:
        raise ValidationError(errors)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. 文件完整性
# ---------------------------------------------------------------------------

def check_file_completeness(root: Path) -> str:
    errors: List[str] = []
    manifest = root / "MANIFEST.md"
    if not manifest.is_file():
        raise ValidationError(["MANIFEST.md 不存在"])
    text = _read(manifest)
    marker = "## 6. 文件清单（机器可校验）"
    if marker not in text:
        raise ValidationError(["MANIFEST.md 缺少文件清单章节"])
    section = text.split(marker, 1)[1]
    next_h = re.search(r"\n## ", section)
    if next_h:
        section = section[: next_h.start()]
    listed = set(re.findall(r"^\|\s*`([^`]+)`\s*\|", section, flags=re.M))
    if not listed:
        raise ValidationError(["MANIFEST.md 文件清单为空"])
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    missing_in_manifest = sorted(actual - listed)
    missing_on_disk = sorted(listed - actual)
    if missing_in_manifest:
        errors.append(f"MANIFEST 未列出 {len(missing_in_manifest)} 个文件，如 {missing_in_manifest[:3]}")
    if missing_on_disk:
        errors.append(f"MANIFEST 列出但磁盘不存在 {len(missing_on_disk)} 个文件，如 {missing_on_disk[:3]}")
    required_top = [
        "MANIFEST.md", "SOURCES.md", "design_draft.md", "version_history.md",
        "game_project", "play_traces", "play_reviews", "tools/generate_assets.py",
    ]
    for item in required_top:
        if not (root / item).exists():
            errors.append(f"缺少必需交付路径: {item}")
    _fail(errors)
    return f"{len(actual)} files"


# ---------------------------------------------------------------------------
# shared parsers
# ---------------------------------------------------------------------------

def parse_version_history(root: Path) -> Tuple[Dict[str, Dict[str, object]], Dict[str, str], List[str]]:
    """Return (versions{ver: {commit, scenes:set}}, scene_release{scene:ver}, errors)."""
    errors: List[str] = []
    path = root / "version_history.md"
    if not path.is_file():
        return {}, {}, ["version_history.md 不存在"]
    text = _read(path)
    versions: Dict[str, Dict[str, object]] = {}
    for line in text.splitlines():
        m = re.match(
            r"^\|\s*(v\d+\.\d+\.\d+)\s*\|\s*`([0-9a-f]{7,40})`\s*\|\s*([^|]*)\|\s*([^|]*)\|\s*([^|]*)\|",
            line,
        )
        if not m:
            continue
        ver, commit, message, scenes_cell, summary = m.groups()
        scenes = set(re.findall(r"`(scene_[a-z0-9_]+)`", scenes_cell))
        if not scenes:
            errors.append(f"版本 {ver} 未列出对应场景")
        versions[ver] = {"commit": commit, "scenes": scenes, "message": message.strip(), "summary": summary.strip()}
    if not versions:
        errors.append("version_history.md 未解析到版本行")
    commits = [v["commit"] for v in versions.values()]
    if len(commits) != len(set(commits)):
        errors.append("version_history.md 提交哈希重复")
    scene_release: Dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(
            r"^\|\s*`(scene_[a-z0-9_]+)`\s*\|\s*(v\d+\.\d+\.\d+)\s*\|\s*(v\d+\.\d+\.\d+)\s*\|",
            line,
        )
        if m:
            scene, _introduced, current = m.groups()
            scene_release[scene] = current
    return versions, scene_release, errors


def _load_levels(root: Path) -> List[dict]:
    levels = []
    for p in sorted((root / "game_project/Assets/Resources/Levels").glob("*.json")):
        levels.append(json.loads(_read(p)))
    return levels


# ---------------------------------------------------------------------------
# 2. 场景版本映射
# ---------------------------------------------------------------------------

def check_scene_version_mapping(root: Path) -> str:
    versions, scene_release, errors = parse_version_history(root)
    levels = _load_levels(root)
    if len(levels) != 3:
        errors.append(f"关卡配置应为 3 份，实际 {len(levels)}")
    scenes_dir = root / "game_project/Assets/Scenes"
    seen_scenes = set()
    for lv in levels:
        scene = lv.get("scene")
        level_id = lv.get("level_id")
        lv_ver = "v" + str(lv.get("version", ""))
        seen_scenes.add(scene)
        if lv_ver not in versions:
            errors.append(f"关卡 {level_id} 版本 {lv_ver} 不在 version_history.md")
        elif scene not in versions[lv_ver]["scenes"]:
            errors.append(f"关卡 {level_id} 场景 {scene} 未映射到版本 {lv_ver}")
        if scene_release.get(scene) != lv_ver:
            errors.append(f"场景 {scene} 当前发布版本应为 {lv_ver}，实际 {scene_release.get(scene)}")
        scene_file = scenes_dir / f"{scene}.unity"
        if not scene_file.is_file():
            errors.append(f"场景文件不存在: {scene_file.relative_to(root)}")
            continue
        scene_text = _read(scene_file)
        m = re.search(r"# B3_GAME_SCENE scene=(\S+) version=(\S+) level=(\S+)", scene_text)
        if not m:
            errors.append(f"{scene_file.name} 缺少 B3_GAME_SCENE 标记")
        else:
            if m.group(1) != scene or m.group(3) != level_id or m.group(2) != lv_ver:
                errors.append(f"{scene_file.name} 文件头标记 {m.groups()} 与关卡配置不一致")
        # scene must reference GameLoop script GUID
        for script in ("GameLoop.cs", "WaveSpawner.cs", "TowerAI.cs", "UIManager.cs", "SaveLoad.cs", "InputRecorder.cs"):
            meta = root / "game_project/Assets/Scripts" / (script + ".meta")
            if not meta.is_file():
                errors.append(f"缺少脚本元数据: {script}.meta")
                continue
            gm = re.search(r"guid:\s*([0-9a-f]{32})", _read(meta))
            if not gm or gm.group(1) not in scene_text:
                errors.append(f"{scene_file.name} 未引用 {script} 的 GUID")
    if seen_scenes != set(scene_release):
        errors.append(f"场景集合不一致: 关卡 {sorted(seen_scenes)} vs 版本历史 {sorted(scene_release)}")
    build_file = root / "game_project/ProjectSettings/EditorBuildSettings.asset"
    if not build_file.is_file():
        errors.append("缺少 EditorBuildSettings.asset")
    else:
        build_text = _read(build_file)
        for scene in sorted(seen_scenes):
            rel = f"Assets/Scenes/{scene}.unity"
            if rel not in build_text:
                errors.append(f"EditorBuildSettings 未包含 {rel}")
            meta = root / "game_project/Assets/Scenes" / f"{scene}.unity.meta"
            gm = re.search(r"guid:\s*([0-9a-f]{32})", _read(meta)) if meta.is_file() else None
            if not gm or gm.group(1) not in build_text:
                errors.append(f"EditorBuildSettings 场景 GUID 不匹配: {scene}")
    _fail(errors)
    return f"{len(list(scenes_dir.glob('*.unity')))} scenes, {len(versions)} versions"


# ---------------------------------------------------------------------------
# 3. 轨迹对齐
# ---------------------------------------------------------------------------

def _png_size(data: bytes) -> Tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not PNG")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def check_trace_alignment(root: Path) -> str:
    errors: List[str] = []
    versions, scene_release, vh_errors = parse_version_history(root)
    errors.extend(vh_errors)
    levels = {lv["scene"]: lv for lv in _load_levels(root)}
    traces_root = root / "play_traces"
    trace_dirs = sorted(p for p in traces_root.glob("trace_*") if p.is_dir())
    if len(trace_dirs) < 3:
        errors.append(f"游玩轨迹至少 3 条，实际 {len(trace_dirs)}")
    global_max_error = 0.0
    checked_frames = 0
    checked_results = 0
    for td in trace_dirs:
        csv_path = td / "input_log.csv"
        summary_path = td / "summary.json"
        if not csv_path.is_file() or not summary_path.is_file():
            errors.append(f"{td.name}: 缺少 input_log.csv 或 summary.json")
            continue
        summary = json.loads(_read(summary_path))
        rec = summary.get("recording", {})
        step_ms = float(rec.get("frame_step_ms", 0))
        tolerance = float(rec.get("alignment_tolerance_frames", -1))
        fps = float(rec.get("input_fps", 0))
        if step_ms <= 0 or tolerance < 0 or fps <= 0:
            errors.append(f"{td.name}: recording 字段非法")
            continue
        if abs(step_ms - 1000.0 / fps) > 1e-6:
            errors.append(f"{td.name}: input_fps={fps} 与 frame_step_ms={step_ms} 不一致")
        # CSV
        with csv_path.open(newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            rows = list(reader)
        expected_header = ["timestamp_ms", "frame", "input_event", "scene", "version"]
        if header != expected_header:
            errors.append(f"{td.name}: CSV 表头 {header} != {expected_header}")
            continue
        if not rows:
            errors.append(f"{td.name}: CSV 无数据行")
            continue
        row_by_frame: Dict[int, Tuple[int, str, str, str]] = {}
        prev_ts = None
        max_error = 0.0
        for idx, row in enumerate(rows):
            if len(row) != 5:
                errors.append(f"{td.name}: CSV 第 {idx + 2} 行列数 {len(row)}")
                continue
            ts_s, frame_s, event, scene, version = row
            try:
                ts = int(ts_s)
                frame = int(frame_s)
            except ValueError:
                errors.append(f"{td.name}: CSV 第 {idx + 2} 行时间戳/帧号非整数")
                continue
            if frame in row_by_frame:
                errors.append(f"{td.name}: 帧号重复 {frame}")
            row_by_frame[frame] = (ts, event, scene, version)
            if frame != idx:
                errors.append(f"{td.name}: 帧号不连续，期望 {idx} 实际 {frame}")
            if prev_ts is not None and ts <= prev_ts:
                errors.append(f"{td.name}: 时间戳非递增 @frame {frame}")
            prev_ts = ts
            if not event:
                errors.append(f"{td.name}: 空 input_event @frame {frame}")
            err = abs(ts - frame * step_ms) / step_ms
            max_error = max(max_error, err)
            if err > tolerance:
                errors.append(f"{td.name}: frame {frame} 对齐误差 {err:.3f} 帧 > {tolerance}")
        # consistent scene/version in csv
        csv_meta = {(v[2], v[3]) for v in row_by_frame.values()}
        if len(csv_meta) != 1:
            errors.append(f"{td.name}: CSV 中 scene/version 不唯一: {sorted(csv_meta)}")
        scene, version = summary.get("scene"), summary.get("version")
        if version not in versions or scene not in versions[version]["scenes"]:
            errors.append(f"{td.name}: 版本 {version} 与场景 {scene} 映射非法")
        if scene_release.get(scene) != version:
            errors.append(f"{td.name}: 场景 {scene} 当前发布版本 {scene_release.get(scene)} != {version}")
        level = levels.get(scene)
        if not level or level.get("level_id") != summary.get("level_id"):
            errors.append(f"{td.name}: level_id {summary.get('level_id')} 与场景 {scene} 不一致")
        # frames
        frames = summary.get("frames", [])
        if not frames:
            errors.append(f"{td.name}: summary.frames 为空")
        for fr in frames:
            checked_frames += 1
            frame = fr.get("frame")
            if frame not in row_by_frame:
                errors.append(f"{td.name}: 画面帧 frame {frame} 不在 input_log")
                continue
            ts = row_by_frame[frame][0]
            if fr.get("timestamp_ms") != ts:
                errors.append(f"{td.name}: 画面帧 {frame} 时间戳 {fr.get('timestamp_ms')} != CSV {ts}")
            err = abs(ts - frame * step_ms) / step_ms
            if err > tolerance:
                errors.append(f"{td.name}: 画面帧 {frame} 误差 {err:.3f} 帧 > 容差")
            file_rel = fr.get("file", "")
            img_path = td / file_rel
            if not img_path.is_file():
                errors.append(f"{td.name}: 画面文件不存在 {file_rel}")
                continue
            data = img_path.read_bytes()
            try:
                w, h = _png_size(data)
            except ValueError:
                errors.append(f"{td.name}: {file_rel} 非 PNG")
                continue
            if (w, h) != (128, 72):
                errors.append(f"{td.name}: {file_rel} 尺寸 {w}x{h} 非 128x72")
            if fr.get("sha256") != hashlib.sha256(data).hexdigest():
                errors.append(f"{td.name}: {file_rel} sha256 与 summary 不一致")
        # results
        results = summary.get("results", [])
        if not results:
            errors.append(f"{td.name}: summary.results 为空")
        for rr in results:
            checked_results += 1
            frame = rr.get("frame")
            if frame not in row_by_frame:
                errors.append(f"{td.name}: 结果 frame {frame} 不在 input_log")
                continue
            ts = row_by_frame[frame][0]
            if rr.get("timestamp_ms") != ts:
                errors.append(f"{td.name}: 结果 frame {frame} 时间戳与 CSV 不一致")
            err = abs(ts - frame * step_ms) / step_ms
            if err > tolerance:
                errors.append(f"{td.name}: 结果 frame {frame} 误差 {err:.3f} 帧 > 容差")
            if not rr.get("event"):
                errors.append(f"{td.name}: 结果 frame {frame} 缺少 event")
        res = summary.get("result", {})
        outcome = res.get("outcome")
        if outcome not in ("victory", "defeat"):
            errors.append(f"{td.name}: 非法 outcome {outcome}")
        if results and results[-1].get("event") != outcome:
            errors.append(f"{td.name}: 最后一条结果事件 {results[-1].get('event')} != {outcome}")
        if res.get("enemies_defeated", 0) + res.get("enemies_leaked", 0) != res.get("enemies_spawned", -1):
            errors.append(f"{td.name}: 击败+漏怪 != 生成总数")
        if outcome == "victory":
            if res.get("waves_completed") != res.get("total_waves"):
                errors.append(f"{td.name}: victory 但 waves_completed != total_waves")
            if not (0 < res.get("base_hp_end", 0) <= res.get("base_hp_max", 0)):
                errors.append(f"{td.name}: victory 但 base_hp_end 非法")
        elif outcome == "defeat":
            if res.get("base_hp_end") != 0:
                errors.append(f"{td.name}: defeat 但 base_hp_end != 0")
            if not (0 < res.get("waves_completed", 0) < res.get("total_waves", 0)):
                errors.append(f"{td.name}: defeat 但 waves_completed 非法")
        reported = float(rec.get("measured_max_error_frames", -1))
        if abs(reported - round(max_error, 6)) > 1e-6:
            errors.append(
                f"{td.name}: summary 记录误差 {reported} != 实测 {round(max_error, 6)}"
            )
        if max_error > tolerance:
            errors.append(f"{td.name}: 实测最大误差 {max_error:.6f} > 容差 {tolerance}")
        if len(summary.get("frames", [])) != rec.get("screenshot_count"):
            errors.append(f"{td.name}: screenshot_count 与 frames 数量不一致")
        if not summary.get("elements"):
            errors.append(f"{td.name}: 缺少 elements 三要素声明")
        global_max_error = max(global_max_error, max_error)
    _fail(errors)
    return (
        f"{len(trace_dirs)} traces, {checked_frames} frames, {checked_results} results, "
        f"max_error={global_max_error:.2f} frame (tol<=1)"
    )


# ---------------------------------------------------------------------------
# 4. 评审定位
# ---------------------------------------------------------------------------

def check_review_locating(root: Path) -> str:
    errors: List[str] = []
    versions, scene_release, vh_errors = parse_version_history(root)
    errors.extend(vh_errors)
    reviews_dir = root / "play_reviews"
    expected = ["reviewer_a.md", "reviewer_b.md"]
    for name in expected:
        p = reviews_dir / name
        if not p.is_file():
            errors.append(f"缺少评审文件 {name}")
            continue
        text = _read(p)
        mv = re.search(r"^-\s*Version:\s*(v\d+\.\d+\.\d+)\s*$", text, flags=re.M)
        ms = re.search(r"^-\s*Scene:\s*(scene_[a-z0-9_]+)\s*$", text, flags=re.M)
        if not mv:
            errors.append(f"{name}: 缺少 Version 字段")
        if not ms:
            errors.append(f"{name}: 缺少 Scene 字段")
        if mv and ms:
            ver, scene = mv.group(1), ms.group(1)
            if ver not in versions or scene not in versions[ver]["scenes"]:
                errors.append(f"{name}: Version {ver} / Scene {scene} 不能在版本历史中定位")
            if scene_release.get(scene) != ver:
                errors.append(f"{name}: Scene {scene} 当前发布版本 {scene_release.get(scene)} != {ver}")
            # trace reference must match version/scene
            mt = re.search(r"play_traces/(trace_\d+)", text)
            if not mt:
                errors.append(f"{name}: 未关联 play_traces/trace_xx")
            else:
                sp = root / "play_traces" / mt.group(1) / "summary.json"
                if not sp.is_file():
                    errors.append(f"{name}: 引用轨迹 {mt.group(1)} 不存在")
                else:
                    ss = json.loads(_read(sp))
                    if ss.get("scene") != scene or ss.get("version") != ver:
                        errors.append(
                            f"{name}: 引用轨迹 {mt.group(1)} 的 {ss.get('scene')}/{ss.get('version')} "
                            f"与评审 {scene}/{ver} 不一致"
                        )
        for needle in ("## 问题列表", "## Bug 复现", "复现步骤", "预期", "实际", "复现结果"):
            if needle not in text:
                errors.append(f"{name}: 缺少章节/字段「{needle}」")
        mr = re.search(r"复现结果:\s*失败\s*(\d+)\s*/\s*(\d+)（错误率\s*([0-9.]+)）", text)
        if not mr:
            errors.append(f"{name}: 缺少「复现结果: 失败 X / Y（错误率 Z）」")
        else:
            failed, attempts, rate = int(mr.group(1)), int(mr.group(2)), float(mr.group(3))
            if failed != 0 or attempts <= 0 or rate != 0.0:
                errors.append(f"{name}: 复现失败 {failed}/{attempts} 错误率 {rate} 必须为 0")
    _fail(errors)
    return f"{len(expected)} reviews located to version+scene (error_rate=0)"


# ---------------------------------------------------------------------------
# 5. 可供量
# ---------------------------------------------------------------------------

def check_supply_quantity(root: Path) -> str:
    errors: List[str] = []
    manifest = root / "MANIFEST.md"
    if not manifest.is_file():
        raise ValidationError(["MANIFEST.md 不存在"])
    text = _read(manifest)
    if "## 4. 可供量" not in text:
        errors.append("MANIFEST 缺少 可供量 章节")
    m1 = re.search(r"同类可运行游戏工程\s*\*{0,2}\s*(\d+)\s*\*{0,2}\s*套", text)
    m2 = re.search(r"每次交付\s*\*{0,2}\s*(\d+)\s*\*{0,2}\s*套", text)
    if not m1:
        errors.append("MANIFEST 未写明同类可运行游戏工程数量（N 套）")
    if not m2:
        errors.append("MANIFEST 未写明每次交付数量（每次交付 N 套）")
    if "交付单位" not in text:
        errors.append("MANIFEST 未写明交付单位")
    if m1 and m2:
        if int(m1.group(1)) <= 0 or int(m2.group(1)) <= 0:
            errors.append("可供量与每次交付数量必须为正整数")
    _fail(errors)
    return f"available={m1.group(1)} sets, per-delivery={m2.group(1)} set"


# ---------------------------------------------------------------------------
# 6. 来源授权
# ---------------------------------------------------------------------------

def check_sources_license(root: Path) -> str:
    errors: List[str] = []
    sources = root / "SOURCES.md"
    if not sources.is_file():
        raise ValidationError(["SOURCES.md 不存在"])
    text = _read(sources)
    marker = "## 3. 逐文件来源与许可证"
    if marker not in text:
        raise ValidationError(["SOURCES.md 缺少逐文件来源章节"])
    section = text.split(marker, 1)[1]
    rows: Dict[str, Tuple[str, str]] = {}
    for line in section.splitlines():
        m = re.match(
            r"^\|\s*`([^`]+)`\s*\|\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|",
            line,
        )
        if m:
            rows[m.group(1)] = (m.group(4).strip(), m.group(5).strip())
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    missing = sorted(actual - set(rows))
    extra = sorted(set(rows) - actual)
    if missing:
        errors.append(f"SOURCES 未覆盖 {len(missing)} 个文件，如 {missing[:3]}")
    if extra:
        errors.append(f"SOURCES 列出不存在文件 {len(extra)} 个，如 {extra[:3]}")
    allowed_licenses = {"CC0-1.0", "MIT"}
    for path, (lic, auth) in rows.items():
        if lic not in allowed_licenses:
            errors.append(f"SOURCES 许可证不在允许集合: {path} -> {lic}")
        if "AI 模型训练" not in auth or "改写加工" not in auth:
            errors.append(f"SOURCES 授权未覆盖 AI 训练/改写: {path}")
    for needle in ("允许用于 AI 模型训练与评测", "允许改写加工", "CC0-1.0", "MIT", "虚构"):
        if needle not in text:
            errors.append(f"SOURCES 缺少授权声明关键字: {needle}")
    # basic secret scan (synthetic delivery must not contain live credentials)
    secret_pattern = re.compile(
        r"(AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[A-Za-z0-9]{20,}|password\s*=\s*['\"][^'\"]{6,})"
    )
    for p in root.rglob("*"):
        if not p.is_file() or p.suffix in (".png", ".wav"):
            continue
        try:
            body = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if secret_pattern.search(body):
            errors.append(f"疑似凭证/私钥出现在 {p.relative_to(root)}")
    _fail(errors)
    return f"{len(rows)} files covered, licenses=CC0-1.0/MIT"


# ---------------------------------------------------------------------------
# 7. 结构一致性
# ---------------------------------------------------------------------------

REQUIRED_SCRIPTS = {
    "GameLoop.cs": ["class GameLoop", "void Update(", "void Tick(", "fixed_timestep",
                    "BaseHp <= 0", "pathProgress >= 1.0f", "GameState.Defeat", "GameState.Victory"],
    "GameConfig.cs": ["class GameConfig", "GameConfigLoader", "Resources.Load<TextAsset>",
                      "JsonUtility.FromJson<GameConfig>"],
    "WaveSpawner.cs": ["class WaveSpawner", "LoadLevel(", "Resources.Load<TextAsset>",
                       "JsonUtility.FromJson<LevelConfig>", "AllWavesSpawned"],
    "TowerAI.cs": ["class TowerAI", "SelectTarget(", "TryBuild(", "TryUpgrade(", "chainTargets"],
    "UIManager.cs": ["class UIManager", "Refresh(", "OnBuildClicked", "OnUpgradeClicked"],
    "SaveLoad.cs": ["class SaveLoad", "JsonUtility.ToJson", "LoadInto(", "File.WriteAllText"],
    "InputRecorder.cs": ["class InputRecorder", "timestamp_ms,frame,input_event,scene,version",
                         "CaptureScreenshot", "summary.json"],
    "ReplayValidator.cs": ["class ReplayValidator", "ValidateTrace(", "ValidateAll(",
                           "alignment_tolerance_frames"],
}

HARDCODED_TOKENS = [
    "60", "90", "120", "80", "55", "75", "95", "65",  # costs / upgrade costs
    "12.0", "46.0", "3.5", "5.5", "2.75",            # damage / range
]


def check_structure_consistency(root: Path, unity: str = "2022.3") -> str:
    errors: List[str] = []
    game = root / "game_project"
    version_file = game / "ProjectSettings/ProjectVersion.txt"
    if not version_file.is_file():
        errors.append("缺少 ProjectSettings/ProjectVersion.txt")
    else:
        vt = _read(version_file)
        m = re.search(r"m_EditorVersion:\s*([0-9]+\.[0-9]+\.[0-9]+f[0-9]+)", vt)
        if not m:
            errors.append("ProjectVersion.txt 格式非法")
        else:
            editor = m.group(1)
            if not editor.startswith(unity + "."):
                errors.append(f"Unity 版本 {editor} 与 --unity {unity} 不匹配")
    for sub in ("Assets/Scripts", "Assets/Art", "Assets/Audio", "Assets/Scenes", "Assets/Prefabs"):
        if not (game / sub).is_dir():
            errors.append(f"缺少目录 game_project/{sub}")
        elif not any((game / sub).glob("*")):
            errors.append(f"目录为空 game_project/{sub}")
    # packages
    pkg = game / "Packages/manifest.json"
    if not pkg.is_file():
        errors.append("缺少 Packages/manifest.json")
    else:
        try:
            deps = json.loads(_read(pkg)).get("dependencies", {})
        except json.JSONDecodeError as exc:
            deps = {}
            errors.append(f"Packages/manifest.json 非法 JSON: {exc}")
        for required in ("com.unity.textmeshpro", "com.unity.ugui", "com.unity.modules.jsonserialize"):
            if required not in deps:
                errors.append(f"Packages/manifest.json 缺少依赖 {required}")
    # scripts
    scripts_dir = game / "Assets/Scripts"
    combined = []
    for fname, tokens in REQUIRED_SCRIPTS.items():
        p = scripts_dir / fname
        if not p.is_file():
            errors.append(f"缺少脚本 {fname}")
            continue
        src = _read(p)
        combined.append(src)
        if f"class {Path(fname).stem}" not in src:
            errors.append(f"{fname} 缺少对应类声明")
        if "namespace StarportWardens" not in src:
            errors.append(f"{fname} 缺少命名空间 StarportWardens")
        if src.count("{") != src.count("}"):
            errors.append(f"{fname} 花括号不平衡")
        for token in tokens:
            if token not in src:
                errors.append(f"{fname} 缺少关键实现 `{token}`")
    # configs
    config_path = game / "Assets/Resources/Config/game_config.json"
    if not config_path.is_file():
        errors.append("缺少 game_config.json")
    else:
        try:
            cfg = json.loads(_read(config_path))
        except json.JSONDecodeError as exc:
            cfg = {}
            errors.append(f"game_config.json 非法 JSON: {exc}")
        for key in ("fixed_timestep", "max_ticks_per_frame", "trace_input_fps",
                    "trace_screenshot_interval_frames", "trace_alignment_tolerance_frames", "towers"):
            if key not in cfg:
                errors.append(f"game_config.json 缺少键 {key}")
        if cfg.get("fixed_timestep") != 0.02:
            errors.append(f"fixed_timestep 应为 0.02，实际 {cfg.get('fixed_timestep')}")
        if cfg.get("trace_alignment_tolerance_frames") != 1:
            errors.append("trace_alignment_tolerance_frames 应为 1")
        towers = cfg.get("towers", [])
        if len(towers) != 4:
            errors.append(f"towers 应有 4 种，实际 {len(towers)}")
    # levels + design draft
    levels = _load_levels(root)
    draft = root / "design_draft.md"
    if not draft.is_file():
        errors.append("缺少 design_draft.md")
        draft_text = ""
    else:
        draft_text = _read(draft)
        for needle in ("失败条件", "BaseHp <= 0", "边界取上界", "三关卡难度曲线", "逐关卡波次表"):
            if needle not in draft_text:
                errors.append(f"design_draft.md 缺少「{needle}」")
    for lv in levels:
        for key in ("level_id", "scene", "version", "base_hp", "starting_gold",
                    "build_slots", "path_length", "waves"):
            if key not in lv:
                errors.append(f"关卡配置缺少字段 {key}")
        if lv.get("level_id") not in draft_text or lv.get("scene") not in draft_text:
            errors.append(f"design_draft.md 未包含关卡 {lv.get('level_id')}/{lv.get('scene')}")
        if lv.get("base_hp") is None or lv.get("waves") is None or not lv.get("waves"):
            errors.append(f"关卡 {lv.get('level_id')} 波次为空")
    # no hardcoded gameplay tunables in C#
    joined = "\n".join(combined)
    for token in HARDCODED_TOKENS:
        pattern = re.compile(r"(?<![0-9.])" + re.escape(token) + r"(?![0-9.])")
        if pattern.search(joined):
            errors.append(f"C# 中出现硬编码配置数值 {token}（应放在 JSON 配置）")
    # manifest structure/format section + draft-level docs exist
    manifest = _read(root / "MANIFEST.md") if (root / "MANIFEST.md").is_file() else ""
    for needle in ("交付结构与格式说明", "格式约定", "可运行步骤与命令", "参数与配置载体"):
        if needle not in manifest:
            errors.append(f"MANIFEST.md 缺少「{needle}」")
    _fail(errors)
    return f"Unity {unity}, {len(REQUIRED_SCRIPTS)} scripts, {len(levels)} levels, 0 hardcoded tunables"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

CHECKS: List[Tuple[str, Callable[[Path, str], str]]] = [
    ("文件完整性", lambda root, unity: check_file_completeness(root)),
    ("场景版本映射", lambda root, unity: check_scene_version_mapping(root)),
    ("轨迹对齐", lambda root, unity: check_trace_alignment(root)),
    ("评审定位", lambda root, unity: check_review_locating(root)),
    ("可供量", lambda root, unity: check_supply_quantity(root)),
    ("来源授权", lambda root, unity: check_sources_license(root)),
    ("结构一致性", lambda root, unity: check_structure_consistency(root, unity)),
]


def run_all(root: Path, unity: str) -> List[Tuple[str, bool, str, List[str]]]:
    results = []
    for name, fn in CHECKS:
        try:
            detail = fn(root, unity)
            results.append((name, True, detail, []))
        except ValidationError as exc:
            results.append((name, False, "", exc.errors))
        except Exception as exc:  # keep CLI informative for malformed delivery
            results.append((name, False, "", [f"{type(exc).__name__}: {exc}"]))
    return results


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate order 16656 game delivery")
    parser.add_argument("--root", default="b3_game_07644", help="delivery root directory")
    parser.add_argument("--unity", default="2022.3", help="expected Unity editor version prefix")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.is_absolute():
        root = (Path.cwd() / root).resolve()
    if not root.is_dir():
        print(f"delivery root not found: {args.root}")
        return 2
    results = run_all(root, args.unity)
    total = len(results)
    passed = 0
    for i, (name, ok, detail, errs) in enumerate(results, start=1):
        if ok:
            passed += 1
            print(f"[{i}/{total}] {name} ... PASS ({detail})")
        else:
            print(f"[{i}/{total}] {name} ... FAIL")
            for e in errs:
                print(f"    - {e}")
    if passed == total:
        print(f"{passed} passed")
        return 0
    print(f"{total - passed} failed ({passed}/{total} passed)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
