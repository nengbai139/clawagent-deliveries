#!/usr/bin/env python3
"""Deterministic generator for the B3 game delivery fixture assets.

Everything produced here is self-authored / synthetic:
  * art PNGs          -> game_project/Assets/Art/
  * audio WAVs        -> game_project/Assets/Audio/
  * level JSONs       -> game_project/Assets/Resources/Levels/
  * game config JSON  -> game_project/Assets/Resources/Config/
  * Unity scenes      -> game_project/Assets/Scenes/
  * prefabs + .meta   -> game_project/Assets/...
  * design_draft.md   -> b3_game_07644/design_draft.md
  * play traces       -> play_traces/trace_0{1,2,3}/

Only the Python standard library is used. Re-running the script overwrites
every generated file with byte-identical content (no timestamps, no RNG).
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import struct
import zlib
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]          # b3_game_07644/
GAME = ROOT / "game_project"
ASSETS = GAME / "Assets"
TRACES = ROOT / "play_traces"

# ---------------------------------------------------------------------------
# Level data (single source of truth: written to JSON + design_draft.md)
# ---------------------------------------------------------------------------

ENEMY_TYPES = {
    "scout": {"display": "侦察虫", "rgb": (232, 84, 84)},
    "raider": {"display": "掠袭者", "rgb": (240, 148, 64)},
    "brute": {"display": "重装兽", "rgb": (172, 92, 208)},
    "drone": {"display": "蜂群无人机", "rgb": (250, 214, 74)},
    "boss": {"display": "星门巨像", "rgb": (255, 48, 48)},
}

TOWER_CONFIG = [
    {
        "type": "pulse",
        "display_name": "脉冲炮台",
        "cost": 60,
        "upgrade_cost": 55,
        "range": 3.5,
        "damage": 12.0,
        "fire_rate": 1.5,
        "priority": "first",
        "slow_factor": 0.0,
        "chain_targets": 1,
    },
    {
        "type": "arc",
        "display_name": "电弧链塔",
        "cost": 90,
        "upgrade_cost": 75,
        "range": 3.0,
        "damage": 9.0,
        "fire_rate": 1.2,
        "priority": "nearest",
        "slow_factor": 0.0,
        "chain_targets": 3,
    },
    {
        "type": "rail",
        "display_name": "磁轨狙击塔",
        "cost": 120,
        "upgrade_cost": 95,
        "range": 5.5,
        "damage": 46.0,
        "fire_rate": 0.55,
        "priority": "strongest",
        "slow_factor": 0.0,
        "chain_targets": 1,
    },
    {
        "type": "cryo",
        "display_name": "霜冻阻滞塔",
        "cost": 80,
        "upgrade_cost": 65,
        "range": 2.75,
        "damage": 6.0,
        "fire_rate": 1.0,
        "priority": "first",
        "slow_factor": 0.35,
        "chain_targets": 1,
    },
]

GAME_CONFIG = {
    "config_version": "1.0.0",
    "fixed_timestep": 0.02,
    "max_ticks_per_frame": 5,
    "trace_input_fps": 10,
    "trace_screenshot_interval_frames": 20,
    "trace_alignment_tolerance_frames": 1,
    "enemy_path_length": 24.0,
    "towers": TOWER_CONFIG,
}


def _w(interval: float, *groups: Tuple[str, int, float, float, int, int, float]) -> dict:
    enemies = []
    for etype, count, hp, speed, reward, base_damage, gap in groups:
        enemies.append(
            {
                "type": etype,
                "count": count,
                "hp": hp,
                "speed": speed,
                "reward": reward,
                "base_damage": base_damage,
                "spawn_gap": gap,
            }
        )
    return {"spawn_interval": interval, "enemies": enemies}


def _level(level_id, scene, display_name, difficulty, base_hp, starting_gold,
           build_slots, path_length, version, waves):
    out_waves = []
    for i, w in enumerate(waves, start=1):
        w = dict(w)
        w["wave"] = i
        out_waves.append(w)
    return {
        "level_id": level_id,
        "scene": scene,
        "display_name": display_name,
        "version": version,
        "difficulty": difficulty,
        "base_hp": base_hp,
        "starting_gold": starting_gold,
        "build_slots": build_slots,
        "path_length": path_length,
        "waves": out_waves,
    }


LEVELS = [
    _level(
        "level_01_tutorial",
        "scene_01_tutorial",
        "边港试炼",
        "困难",
        20,
        260,
        8,
        24.0,
        "1.0.0",
        [
            _w(2.0, ("scout", 6, 40, 1.2, 6, 1, 0.7)),
            _w(2.0, ("scout", 8, 46, 1.25, 6, 1, 0.65)),
            _w(2.2, ("scout", 6, 52, 1.3, 7, 1, 0.6), ("raider", 3, 90, 0.9, 12, 2, 1.0)),
            _w(2.2, ("raider", 6, 100, 0.95, 12, 2, 0.9)),
            _w(2.4, ("scout", 10, 58, 1.35, 7, 1, 0.55), ("drone", 4, 70, 1.5, 10, 1, 0.8)),
            _w(2.4, ("brute", 3, 260, 0.6, 25, 3, 1.4), ("scout", 8, 62, 1.35, 7, 1, 0.6)),
            _w(2.6, ("raider", 8, 120, 1.0, 12, 2, 0.85), ("drone", 6, 80, 1.55, 10, 1, 0.75)),
            _w(3.0, ("boss", 1, 1200, 0.45, 80, 5, 1.0), ("brute", 2, 280, 0.6, 25, 3, 1.5)),
        ],
    ),
    _level(
        "level_02_refinery",
        "scene_02_refinery",
        "熔炉回廊",
        "困难",
        24,
        320,
        10,
        28.0,
        "1.0.0",
        [
            _w(2.0, ("scout", 8, 60, 1.3, 7, 1, 0.6)),
            _w(2.0, ("scout", 10, 66, 1.35, 7, 1, 0.55), ("drone", 4, 90, 1.5, 11, 1, 0.7)),
            _w(2.2, ("raider", 6, 130, 1.0, 14, 2, 0.8)),
            _w(2.2, ("scout", 12, 72, 1.4, 8, 1, 0.5), ("drone", 6, 100, 1.55, 11, 1, 0.65)),
            _w(2.4, ("brute", 4, 340, 0.62, 30, 3, 1.3), ("raider", 4, 140, 1.05, 14, 2, 0.8)),
            _w(2.4, ("drone", 10, 110, 1.6, 12, 1, 0.5), ("scout", 10, 80, 1.45, 8, 1, 0.5)),
            _w(2.5, ("raider", 10, 160, 1.1, 15, 2, 0.7)),
            _w(2.5, ("brute", 6, 380, 0.65, 32, 3, 1.2), ("drone", 8, 120, 1.6, 12, 1, 0.55)),
            _w(2.6, ("scout", 16, 90, 1.5, 8, 1, 0.4)),
            _w(2.6, ("raider", 12, 180, 1.15, 16, 2, 0.65), ("brute", 4, 420, 0.68, 34, 3, 1.1)),
            _w(2.7, ("drone", 14, 135, 1.65, 13, 1, 0.45), ("raider", 8, 195, 1.18, 16, 2, 0.65)),
            _w(3.0, ("boss", 1, 2400, 0.42, 120, 6, 1.0), ("brute", 4, 460, 0.7, 35, 3, 1.1), ("drone", 8, 140, 1.6, 13, 1, 0.5)),
        ],
    ),
    _level(
        "level_03_citadel",
        "scene_03_citadel",
        "星门决战",
        "困难",
        18,
        360,
        12,
        32.0,
        "1.0.0",
        [
            _w(2.0, ("scout", 10, 80, 1.4, 8, 1, 0.5)),
            _w(2.1, ("drone", 8, 120, 1.6, 12, 1, 0.5), ("scout", 8, 85, 1.4, 8, 1, 0.5)),
            _w(2.1, ("raider", 8, 180, 1.1, 16, 2, 0.65)),
            _w(2.2, ("brute", 3, 520, 0.62, 38, 3, 1.1), ("scout", 12, 95, 1.45, 8, 1, 0.45)),
            _w(2.2, ("drone", 12, 140, 1.65, 13, 1, 0.42), ("raider", 6, 200, 1.15, 17, 2, 0.6)),
            _w(2.3, ("brute", 5, 580, 0.66, 40, 3, 1.0), ("drone", 10, 150, 1.65, 13, 1, 0.45)),
            _w(2.3, ("raider", 12, 220, 1.2, 18, 2, 0.55), ("scout", 14, 110, 1.5, 9, 1, 0.4)),
            _w(2.4, ("brute", 7, 640, 0.68, 42, 3, 0.95), ("drone", 12, 165, 1.7, 14, 1, 0.42)),
            _w(2.4, ("raider", 14, 250, 1.22, 19, 2, 0.5), ("brute", 5, 700, 0.7, 44, 3, 0.95)),
            _w(2.5, ("drone", 18, 180, 1.75, 14, 1, 0.38), ("scout", 16, 130, 1.55, 9, 1, 0.38)),
            _w(2.5, ("brute", 8, 760, 0.72, 46, 3, 0.9), ("raider", 10, 280, 1.25, 20, 2, 0.5)),
            _w(2.6, ("drone", 20, 200, 1.78, 15, 1, 0.35), ("scout", 18, 145, 1.6, 10, 1, 0.35)),
            _w(2.6, ("brute", 9, 820, 0.75, 48, 3, 0.85), ("raider", 12, 310, 1.3, 21, 2, 0.45)),
            _w(2.7, ("drone", 24, 220, 1.8, 16, 1, 0.32), ("brute", 8, 880, 0.76, 50, 3, 0.85)),
            _w(3.0, ("boss", 2, 3600, 0.4, 160, 8, 4.0), ("brute", 6, 950, 0.78, 52, 3, 0.85), ("drone", 16, 230, 1.8, 16, 1, 0.35)),
        ],
    ),
]

LEVEL_BY_ID = {lv["level_id"]: lv for lv in LEVELS}


def count_enemies(level: dict, upto_wave: int | None = None) -> int:
    waves = level["waves"] if upto_wave is None else level["waves"][:upto_wave]
    return sum(sp["count"] for w in waves for sp in w["enemies"])


# ---------------------------------------------------------------------------
# Minimal deterministic PNG / WAV writers
# ---------------------------------------------------------------------------

def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path: Path, width: int, height: int, pixels: List[List[Tuple[int, int, int]]]) -> None:
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            r, g, b = pixels[y][x]
            raw.extend((r & 0xFF, g & 0xFF, b & 0xFF))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + _png_chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def blank_canvas(w: int, h: int, color=(0, 0, 0)) -> List[List[Tuple[int, int, int]]]:
    return [[color for _ in range(w)] for _ in range(h)]


def fill_rect(canvas, x0, y0, x1, y1, color):
    h, w = len(canvas), len(canvas[0])
    for y in range(max(0, y0), min(h, y1)):
        for x in range(max(0, x0), min(w, x1)):
            canvas[y][x] = color


def draw_sprite(name: str, size: int, bg, fg, shape: str) -> None:
    c = blank_canvas(size, size, (18, 22, 34))
    if shape == "tower":
        fill_rect(c, 4, 4, size - 4, size - 4, bg)
        fill_rect(c, size // 2 - 2, size // 2 - 2, size // 2 + 2, size // 2 + 2, fg)
        fill_rect(c, size // 2 - 1, 2, size // 2 + 1, size - 2, fg)
    elif shape == "enemy":
        fill_rect(c, 6, 6, size - 6, size - 6, bg)
        fill_rect(c, 9, 9, size - 9, size - 9, fg)
    elif shape == "base":
        fill_rect(c, 6, 6, size - 6, size - 6, bg)
        fill_rect(c, 14, 14, size - 14, size - 14, fg)
        fill_rect(c, size // 2 - 3, 2, size // 2 + 3, size - 2, fg)
    elif shape == "tile":
        fill_rect(c, 0, 0, size, size, bg)
        for i in range(0, size, 8):
            fill_rect(c, i, 0, i + 1, size, fg)
            fill_rect(c, 0, i, size, i + 1, fg)
    elif shape == "frame":
        fill_rect(c, 0, 0, size, size, bg)
        fill_rect(c, 3, 3, size - 3, size - 3, fg)
    else:
        fill_rect(c, 2, 2, size - 2, size - 2, bg)
    write_png(ASSETS / "Art" / f"{name}.png", size, size, c)


def write_wav(path: Path, samples: List[float], rate: int = 8000) -> None:
    frames = bytearray()
    for s in samples:
        v = max(-1.0, min(1.0, s))
        frames.extend(struct.pack("<h", int(round(v * 32767))))
    data_len = len(frames)
    header = b"RIFF" + struct.pack("<I", 36 + data_len) + b"WAVE"
    fmt = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    data = b"data" + struct.pack("<I", data_len) + bytes(frames)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + fmt + data)


def tone(duration: float, start_hz: float, end_hz: float, rate: int = 8000, amp: float = 0.25) -> List[float]:
    n = int(duration * rate)
    out = []
    phase = 0.0
    for i in range(n):
        p = i / max(1, n - 1)
        hz = start_hz + (end_hz - start_hz) * p
        phase += 2.0 * math.pi * hz / rate
        env = min(1.0, i / (0.01 * rate)) * (1.0 - p * 0.85)
        out.append(math.sin(phase) * amp * env)
    return out


# ---------------------------------------------------------------------------
# Unity scaffolding
# ---------------------------------------------------------------------------

def guid_for(relpath: str) -> str:
    return hashlib.md5(("b3-game-07644:" + relpath).encode("utf-8")).hexdigest()


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_game_config() -> None:
    write_text(
        ASSETS / "Resources" / "Config" / "game_config.json",
        json.dumps(GAME_CONFIG, ensure_ascii=False, indent=2) + "\n",
    )


def write_levels() -> None:
    for lv in LEVELS:
        write_text(
            ASSETS / "Resources" / "Levels" / f"{lv['level_id']}.json",
            json.dumps(lv, ensure_ascii=False, indent=2) + "\n",
        )


def write_unity_project_settings() -> None:
    write_text(
        GAME / "Packages" / "manifest.json",
        json.dumps(
            {
                "dependencies": {
                    "com.unity.textmeshpro": "3.0.6",
                    "com.unity.test-framework": "1.1.33",
                    "com.unity.ugui": "1.0.0",
                    "com.unity.modules.audio": "1.0.0",
                    "com.unity.modules.imageconversion": "1.0.0",
                    "com.unity.modules.jsonserialize": "1.0.0",
                    "com.unity.modules.physics2d": "1.0.0",
                    "com.unity.modules.ui": "1.0.0",
                    "com.unity.modules.uielements": "1.0.0",
                }
            },
            indent=2,
        ) + "\n",
    )
    write_text(
        GAME / "ProjectSettings" / "ProjectVersion.txt",
        "m_EditorVersion: 2022.3.21f1\n"
        "m_EditorVersionWithRevision: 2022.3.21f1 (7c2f2d4b0f8f)\n",
    )
    write_text(
        GAME / "ProjectSettings" / "ProjectSettings.asset",
        "%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!129 &1\nPlayerSettings:\n"
        "  m_ObjectHideFlags: 0\n  serializedVersion: 26\n"
        "  productGUID: 8f3a9c1d4e5b4a7c9d0e1f2a3b4c5d6e\n"
        "  companyName: ClawHuntB3Studio\n"
        "  productName: StarportWardens\n"
        "  bundleVersion: 1.0.0\n"
        "  defaultScreenWidth: 1280\n"
        "  defaultScreenHeight: 720\n"
        "  m_ActiveColorSpace: 0\n",
    )


COMPONENT_FILES = [
    ("GameLoop", "GameLoop.cs"),
    ("WaveSpawner", "WaveSpawner.cs"),
    ("TowerAI", "TowerAI.cs"),
    ("UIManager", "UIManager.cs"),
    ("SaveLoad", "SaveLoad.cs"),
    ("InputRecorder", "InputRecorder.cs"),
]


def _unity_header() -> str:
    return "%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n"


def _scene_doc(lv: dict) -> str:
    lines = [_unity_header()]
    lines.append(f"# B3_GAME_SCENE scene={lv['scene']} version=v{lv['version']} level={lv['level_id']}\n")
    lines.append(
        """--- !u!29 &1
OcclusionCullingSettings:
  m_ObjectHideFlags: 0
  serializedVersion: 2
  m_OcclusionBakeSettings:
    smallestOccluder: 5
    smallestHole: 0.25
    backfaceThreshold: 100
  m_SceneGUID: 00000000000000000000000000000000
  m_OcclusionCullingData: {fileID: 0}
--- !u!104 &2
RenderSettings:
  m_ObjectHideFlags: 0
  serializedVersion: 9
  m_Fog: 0
  m_AmbientSkyColor: {r: 0.212, g: 0.227, b: 0.259, a: 1}
  m_AmbientIntensity: 1
  m_SkyboxMaterial: {fileID: 0}
  m_HaloStrength: 0.5
  m_FlareStrength: 1
  m_FlareFadeSpeed: 3
  m_HaloTexture: {fileID: 0}
  m_SpotCookie: {fileID: 10001, guid: 0000000000000000f000000000000000, type: 0}
  m_DefaultReflectionMode: 0
  m_DefaultReflectionResolution: 128
  m_ReflectionBounces: 1
  m_ReflectionIntensity: 1
  m_CustomReflection: {fileID: 0}
  m_Sun: {fileID: 0}
  m_IndirectSpecularColor: {r: 0, g: 0, b: 0, a: 1}
  m_UseRadianceAmbientProbe: 0
--- !u!157 &3
LightmapSettings:
  m_ObjectHideFlags: 0
  serializedVersion: 12
  m_GISettings:
    serializedVersion: 2
    m_BounceScale: 1
    m_IndirectOutputScale: 1
    m_AlbedoBoost: 1
    m_EnvironmentLightingMode: 0
    m_EnableBakedLightmaps: 0
    m_EnableRealtimeLightmaps: 0
  m_LightmapEditorSettings:
    serializedVersion: 12
    m_Resolution: 2
    m_BakeResolution: 40
    m_AtlasSize: 1024
    m_AO: 0
    m_AOMaxDistance: 1
    m_CompAOExponent: 1
    m_CompAOExponentDirect: 0
    m_ExtractAmbientOcclusion: 0
    m_Padding: 2
    m_LightmapParameters: {fileID: 0}
    m_LightmapsBakeMode: 1
    m_TextureCompression: 1
    m_FinalGather: 0
    m_FinalGatherFiltering: 1
    m_FinalGatherRayCount: 256
    m_ReflectionCompression: 2
    m_MixedBakeMode: 2
    m_BakeBackend: 1
    m_PVRSampling: 1
    m_PVRDirectSampleCount: 32
    m_PVRSampleCount: 512
    m_PVRBounces: 2
    m_PVREnvironmentSampleCount: 256
    m_PVREnvironmentReferencePointCount: 2048
    m_PVRFilteringMode: 1
    m_PVRDenoiserTypeDirect: 1
    m_PVRDenoiserTypeIndirect: 1
    m_PVRDenoiserTypeAO: 1
    m_PVRFilterTypeDirect: 0
    m_PVRFilterTypeIndirect: 0
    m_PVRFilterTypeAO: 0
    m_PVREnvironmentMIS: 1
    m_PVRCulling: 1
    m_PVRFilteringGaussRadiusDirect: 1
    m_PVRFilteringGaussRadiusIndirect: 5
    m_PVRFilteringGaussRadiusAO: 2
    m_PVRFilteringAtrousPositionSigmaDirect: 0.5
    m_PVRFilteringAtrousPositionSigmaIndirect: 2
    m_PVRFilteringAtrousPositionSigmaAO: 1
    m_ExportTrainingData: 0
    m_TrainingDataDestination: TrainingData
    m_LightProbeSampleCountMultiplier: 4
  m_LightingDataAsset: {fileID: 0}
  m_LightingSettings: {fileID: 0}
--- !u!196 &4
NavMeshSettings:
  serializedVersion: 2
  m_ObjectHideFlags: 0
  m_BuildSettings:
    serializedVersion: 3
    agentTypeID: 0
    agentRadius: 0.5
    agentHeight: 2
    agentSlope: 45
    agentClimb: 0.4
    ledgeDropHeight: 0
    maxJumpAcrossDistance: 0
    minRegionArea: 2
    manualCellSize: 0
    cellSize: 0.16666667
    manualTileSize: 0
    tileSize: 256
    buildHeightMesh: 0
    maxJobWorkers: 0
    preserveTilesOutsideBounds: 0
    debug:
      m_Flags: 0
  m_NavMeshData: {fileID: 0}
--- !u!1 &1000
GameObject:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {fileID: 0}
  m_PrefabInstance: {fileID: 0}
  m_PrefabAsset: {fileID: 0}
  serializedVersion: 6
  m_Component:
  - component: {fileID: 1001}
  - component: {fileID: 1002}
  - component: {fileID: 1003}
  - component: {fileID: 1004}
  - component: {fileID: 1005}
  - component: {fileID: 1006}
  - component: {fileID: 1007}
  m_Layer: 0
  m_Name: GameRoot
  m_TagString: Untagged
  m_Icon: {fileID: 0}
  m_NavMeshLayer: 0
  m_StaticEditorFlags: 0
  m_IsActive: 1
--- !u!4 &1001
Transform:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {fileID: 0}
  m_PrefabInstance: {fileID: 0}
  m_PrefabAsset: {fileID: 0}
  m_GameObject: {fileID: 1000}
  m_LocalRotation: {x: 0, y: 0, z: 0, w: 1}
  m_LocalPosition: {x: 0, y: 0, z: 0}
  m_LocalScale: {x: 1, y: 1, z: 1}
  m_ConstrainProportionsScale: 0
  m_Children: []
  m_Father: {fileID: 0}
  m_RootOrder: 0
  m_LocalEulerAnglesHint: {x: 0, y: 0, z: 0}
"""
    )
    script_rel = {
        "GameLoop.cs": "Assets/Scripts/GameLoop.cs",
        "WaveSpawner.cs": "Assets/Scripts/WaveSpawner.cs",
        "TowerAI.cs": "Assets/Scripts/TowerAI.cs",
        "UIManager.cs": "Assets/Scripts/UIManager.cs",
        "SaveLoad.cs": "Assets/Scripts/SaveLoad.cs",
        "InputRecorder.cs": "Assets/Scripts/InputRecorder.cs",
    }
    for i, (_cls, fname) in enumerate(COMPONENT_FILES):
        file_id = 1002 + i
        g = guid_for(script_rel[fname])
        extra = ""
        if fname == "GameLoop.cs":
            extra = f"  initialLevelId: {lv['level_id']}\n"
        lines.append(
            f"--- !u!114 &{file_id}\nMonoBehaviour:\n"
            "  m_ObjectHideFlags: 0\n"
            "  m_CorrespondingSourceObject: {fileID: 0}\n"
            "  m_PrefabInstance: {fileID: 0}\n"
            "  m_PrefabAsset: {fileID: 0}\n"
            "  m_GameObject: {fileID: 1000}\n"
            "  m_Enabled: 1\n"
            "  m_EditorHideFlags: 0\n"
            f"  m_Script: {{fileID: 11500000, guid: {g}, type: 3}}\n"
            "  m_Name: \n"
            "  m_EditorClassIdentifier: \n"
            f"{extra}"
        )
    camera_guid = guid_for("scene_camera_marker")
    lines.append(
        f"--- !u!1 &2000\nGameObject:\n  m_ObjectHideFlags: 0\n  serializedVersion: 6\n"
        "  m_Component:\n  - component: {fileID: 2001}\n  - component: {fileID: 2002}\n"
        "  m_Layer: 0\n  m_Name: Main Camera\n  m_TagString: MainCamera\n"
        "  m_Icon: {fileID: 0}\n  m_NavMeshLayer: 0\n  m_StaticEditorFlags: 0\n  m_IsActive: 1\n"
        "--- !u!4 &2001\nTransform:\n  m_ObjectHideFlags: 0\n  m_GameObject: {fileID: 2000}\n"
        "  m_LocalRotation: {x: 0, y: 0, z: 0, w: 1}\n"
        "  m_LocalPosition: {x: 0, y: 0, z: -10}\n"
        "  m_LocalScale: {x: 1, y: 1, z: 1}\n  m_Children: []\n  m_Father: {fileID: 0}\n"
        "  m_RootOrder: 1\n  m_LocalEulerAnglesHint: {x: 0, y: 0, z: 0}\n"
        "--- !u!20 &2002\nCamera:\n  m_ObjectHideFlags: 0\n  m_GameObject: {fileID: 2000}\n"
        "  m_Enabled: 1\n  serializedVersion: 2\n  m_ClearFlags: 1\n"
        "  m_BackGroundColor: {r: 0.04, g: 0.06, b: 0.1, a: 1}\n"
        "  m_projectionMatrixMode: 1\n  m_SensorSize: {x: 1, y: 1}\n"
        "  m_LensShift: {x: 0, y: 0}\n  m_FocalLength: 50\n"
        "  m_NormalizedViewPortRect:\n    serializedVersion: 2\n"
        "    x: 0\n    y: 0\n    width: 1\n    height: 1\n"
        "  near clip plane: 0.3\n  far clip plane: 1000\n  field of view: 60\n"
        "  orthographic: 1\n  orthographic size: 5.4\n  m_Depth: -1\n"
        "  m_CullingMask:\n    serializedVersion: 2\n    m_Bits: 4294967295\n"
        "  m_RenderingPath: -1\n  m_TargetTexture: {fileID: 0}\n"
        "  m_TargetDisplay: 0\n  m_TargetEye: 3\n  m_HDR: 1\n"
        "  m_AllowMSAA: 1\n  m_AllowDynamicResolution: 0\n  m_ForceIntoRT: 0\n"
        "  m_OcclusionCulling: 1\n  m_StereoConvergence: 10\n  m_StereoSeparation: 0.022\n"
        f"# camera-marker {camera_guid}\n"
    )
    return "".join(lines)


def write_scenes() -> None:
    build_scenes = []
    for lv in LEVELS:
        rel = f"Assets/Scenes/{lv['scene']}.unity"
        write_text(GAME / rel, _scene_doc(lv))
        build_scenes.append((rel, guid_for(rel)))
    lines = [_unity_header(), "--- !u!1045 &1\nEditorBuildSettings:\n  m_ObjectHideFlags: 0\n  serializedVersion: 2\n  m_Scenes:\n"]
    for rel, g in build_scenes:
        lines.append(f"  - enabled: 1\n    path: {rel}\n    guid: {g}\n")
    lines.append("  m_configObjects: {}\n")
    write_text(GAME / "ProjectSettings" / "EditorBuildSettings.asset", "".join(lines))


def _prefab_doc(name: str, sprite_rel: str, y: float) -> str:
    sg = guid_for(sprite_rel)
    return (
        _unity_header()
        + f"--- !u!1 &100\nGameObject:\n  m_ObjectHideFlags: 0\n  serializedVersion: 6\n"
        "  m_Component:\n  - component: {fileID: 101}\n  - component: {fileID: 102}\n"
        f"  m_Layer: 0\n  m_Name: {name}\n  m_TagString: Untagged\n"
        "  m_Icon: {fileID: 0}\n  m_NavMeshLayer: 0\n  m_StaticEditorFlags: 0\n  m_IsActive: 1\n"
        "--- !u!4 &101\nTransform:\n  m_ObjectHideFlags: 0\n  m_GameObject: {fileID: 100}\n"
        "  m_LocalRotation: {x: 0, y: 0, z: 0, w: 1}\n"
        f"  m_LocalPosition: {{x: 0, y: {y}, z: 0}}\n"
        "  m_LocalScale: {x: 1, y: 1, z: 1}\n  m_Children: []\n  m_Father: {fileID: 0}\n"
        "  m_RootOrder: 0\n  m_LocalEulerAnglesHint: {x: 0, y: 0, z: 0}\n"
        "--- !u!212 &102\nSpriteRenderer:\n  m_ObjectHideFlags: 0\n  m_GameObject: {fileID: 100}\n"
        "  m_Enabled: 1\n  m_CastShadows: 0\n  m_ReceiveShadows: 0\n  m_DynamicOccludee: 1\n"
        "  m_StaticShadowCaster: 0\n  m_MotionVectors: 1\n  m_LightProbeUsage: 1\n  m_ReflectionProbeUsage: 1\n"
        "  m_RayTracingMode: 0\n  m_RayTraceProcedural: 0\n  m_RenderingLayerMask: 1\n"
        "  m_RendererPriority: 0\n  m_Materials:\n  - {fileID: 0}\n  m_StaticBatchInfo:\n"
        "    firstSubMesh: 0\n    subMeshCount: 0\n  m_StaticBatchRoot: {fileID: 0}\n"
        "  m_ProbeAnchor: {fileID: 0}\n  m_LightProbeVolumeOverride: {fileID: 0}\n"
        "  m_ScaleInLightmap: 1\n  m_ReceiveGI: 1\n  m_PreserveUVs: 0\n  m_IgnoreNormalsForChartDetection: 0\n"
        "  m_ImportantGI: 0\n  m_StitchLightmapSeams: 1\n  m_SelectedEditorRenderState: 0\n"
        "  m_MinimumChartSize: 4\n  m_AutoUVMaxDistance: 0.5\n  m_AutoUVMaxAngle: 89\n"
        "  m_LightmapParameters: {fileID: 0}\n  m_SortingLayerID: 0\n  m_SortingLayer: 0\n"
        "  m_SortingOrder: 0\n  m_Sprite: {fileID: 21300000, guid: "
        f"{sg}, type: 3}}\n"
        "  m_Color: {r: 1, g: 1, b: 1, a: 1}\n  m_FlipX: 0\n  m_FlipY: 0\n"
        "  m_DrawMode: 0\n  m_Size: {x: 1, y: 1}\n  m_AdaptiveModeThreshold: 0.5\n"
        "  m_SpriteTileMode: 0\n  m_WasSpriteAssigned: 1\n  m_MaskInteraction: 0\n"
        "  m_SpriteSortPoint: 0\n"
    )


def write_prefabs() -> None:
    for name, sprite, y in [
        ("EnemyScout", "Assets/Art/enemy_scout.png", 0.0),
        ("TowerPulse", "Assets/Art/tower_pulse.png", 0.0),
        ("ProjectilePulse", "Assets/Art/ui_frame.png", 0.0),
    ]:
        write_text(GAME / "Assets" / "Prefabs" / f"{name}.prefab", _prefab_doc(name, sprite, y))


def write_metas() -> None:
    """Write deterministic .meta for every file under Assets/."""
    assets_root = GAME / "Assets"
    for path in sorted(assets_root.rglob("*")):
        if not path.is_file() or path.name.endswith(".meta"):
            continue
        rel = path.relative_to(GAME).as_posix()
        g = guid_for(rel)
        ext = path.suffix.lower()
        if ext == ".cs":
            body = (
                "fileFormatVersion: 2\n"
                f"guid: {g}\n"
                "MonoImporter:\n"
                "  externalObjects: {}\n"
                "  serializedVersion: 2\n"
                "  defaultReferences: []\n"
                "  executionOrder: 0\n"
                "  icon: {instanceID: 0}\n"
                "  userData: \n"
                "  assetBundleName: \n"
                "  assetBundleVariant: \n"
            )
        elif ext == ".unity":
            body = (
                "fileFormatVersion: 2\n"
                f"guid: {g}\n"
                "DefaultImporter:\n"
                "  externalObjects: {}\n"
                "  userData: \n"
                "  assetBundleName: \n"
                "  assetBundleVariant: \n"
            )
        elif ext == ".prefab":
            body = (
                "fileFormatVersion: 2\n"
                f"guid: {g}\n"
                "PrefabImporter:\n"
                "  externalObjects: {}\n"
                "  userData: \n"
                "  assetBundleName: \n"
                "  assetBundleVariant: \n"
            )
        elif ext == ".png":
            body = (
                "fileFormatVersion: 2\n"
                f"guid: {g}\n"
                "TextureImporter:\n"
                "  internalIDToNameTable: []\n"
                "  externalObjects: {}\n"
                "  serializedVersion: 12\n"
                "  mipmaps:\n"
                "    mipMapMode: 0\n"
                "    enableMipMap: 0\n"
                "  spriteMode: 1\n"
                "  spritePixelsToUnits: 100\n"
                "  textureType: 8\n"
                "  userData: \n"
                "  assetBundleName: \n"
                "  assetBundleVariant: \n"
            )
        elif ext == ".wav":
            body = (
                "fileFormatVersion: 2\n"
                f"guid: {g}\n"
                "AudioImporter:\n"
                "  externalObjects: {}\n"
                "  serializedVersion: 6\n"
                "  userData: \n"
                "  assetBundleName: \n"
                "  assetBundleVariant: \n"
            )
        else:  # .json TextAsset
            body = (
                "fileFormatVersion: 2\n"
                f"guid: {g}\n"
                "TextScriptImporter:\n"
                "  externalObjects: {}\n"
                "  userData: \n"
                "  assetBundleName: \n"
                "  assetBundleVariant: \n"
            )
        path.with_name(path.name + ".meta").write_text(body, encoding="utf-8")


# ---------------------------------------------------------------------------
# Design draft (kept in sync with LEVELS / TOWER_CONFIG)
# ---------------------------------------------------------------------------

def write_design_draft() -> None:
    lines = [
        "# 设计草案 · StarportWardens（星港守卫）",
        "",
        "- 项目代号：`b3_game_07644`",
        "- 引擎：Unity 2022.3.21f1 LTS / C#",
        "- 类型：科幻塔防（商业化上线项目，困难难度）",
        "- 文档版本：v1.0.0（与 `version_history.md` 对齐）",
        "",
        "## 1. 玩法概念",
        "",
        "玩家在星港的三条战术走廊上布置 4 种炮台，抵御 5 类敌人的 8/12/15 波进攻，",
        "保护基地核心。资源来自击杀奖励与波次结算；炮台可升级一次，",
        "每关限定建造位数量，强调射程覆盖与目标优先级的取舍。",
        "",
        "## 2. 核心循环",
        "",
        "1. 准备阶段（`Preparing`）：查看波次预告、建造/升级炮台、开始下一波。",
        "2. 战斗阶段（`Running`）：固定时间步长 `fixed_timestep = 0.02s` 驱动波次生成、",
        "   敌人沿 `path_length` 推进、炮台按冷却开火（见 `game_project/Assets/Scripts/GameLoop.cs`）。",
        "3. 结算阶段（`Victory` / `Defeat`）：记录金币、得分、剩余基地血量，可写入存档。",
        "",
        "## 3. 失败条件与边界",
        "",
        "- 失败条件：基地血量 `BaseHp <= 0`。",
        "- 边界取上界：敌人路径进度 `pathProgress >= 1.0` 触发基地伤害；",
        "  基地血量 `<= 0` 立即判负；波次清空且基地血量 `> 0` 判胜。",
        "- 胜利条件：全部波次已生成且场上敌人数量为 0，且 `BaseHp > 0`。",
        "",
        "## 4. 三关卡难度曲线",
        "",
        "| 关卡 ID | 场景名 | 名称 | 难度 | 波次 | 初始金币 | 基地血量 | 建造位 | 路径长度 | 敌人总数 | 可用版本 |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for lv in LEVELS:
        lines.append(
            f"| `{lv['level_id']}` | `{lv['scene']}` | {lv['display_name']} | {lv['difficulty']} | "
            f"{len(lv['waves'])} | {lv['starting_gold']} | {lv['base_hp']} | {lv['build_slots']} | "
            f"{lv['path_length']:.1f} | {count_enemies(lv)} | v{lv['version']} |"
        )
    lines += [
        "",
        "## 5. 塔配置（`Assets/Resources/Config/game_config.json`）",
        "",
        "| 塔类型 | 名称 | 造价 | 升级造价 | 射程 | 伤害 | 攻速(次/秒) | 目标优先级 | 减速 | 链击目标数 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |",
    ]
    for t in TOWER_CONFIG:
        lines.append(
            f"| `{t['type']}` | {t['display_name']} | {t['cost']} | {t['upgrade_cost']} | "
            f"{t['range']} | {t['damage']} | {t['fire_rate']} | `{t['priority']}` | "
            f"{t['slow_factor']} | {t['chain_targets']} |"
        )
    lines += [
        "",
        "## 6. 敌人类型",
        "",
        "| 类型 | 名称 | 特点 |",
        "| --- | --- | --- |",
        "| `scout` | 侦察虫 | 低血量、高移速、低奖励 |",
        "| `raider` | 掠袭者 | 中等血量与速度，对基地造成 2 点伤害 |",
        "| `brute` | 重装兽 | 高血量、低移速、高奖励 |",
        "| `drone` | 蜂群无人机 | 最快移速，数量多 |",
        "| `boss` | 星门巨像 | 波次末尾出现，极高血量 |",
        "",
        "## 7. 逐关卡波次表",
        "",
    ]
    for lv in LEVELS:
        lines += [
            f"### {lv['display_name']}（`{lv['level_id']}` / `{lv['scene']}`）",
            "",
            "| 波次 | 生成间隔(s) | 敌人组成（类型×数量 / HP / 速度） |",
            "| ---: | ---: | --- |",
        ]
        for w in lv["waves"]:
            parts = []
            for sp in w["enemies"]:
                parts.append(
                    f"{sp['type']}×{sp['count']} (HP {sp['hp']:g}, 速度 {sp['speed']:g}, "
                    f"奖励 {sp['reward']}, 基地伤害 {sp['base_damage']}, 间隔 {sp['spawn_gap']:g}s)"
                )
            lines.append(f"| {w['wave']} | {w['spawn_interval']:g} | " + "；".join(parts) + " |")
        lines.append("")
    lines += [
        "## 8. 场景与版本映射",
        "",
        "| 场景名 | 关卡 ID | 首次引入版本 | 当前发布版本 |",
        "| --- | --- | --- | --- |",
        "| `scene_01_tutorial` | `level_01_tutorial` | v0.1.0 | v1.0.0 |",
        "| `scene_02_refinery` | `level_02_refinery` | v0.2.0 | v1.0.0 |",
        "| `scene_03_citadel` | `level_03_citadel` | v1.0.0 | v1.0.0 |",
        "",
        "场景文件路径：`game_project/Assets/Scenes/<scene>.unity`；",
        "关卡配置路径：`game_project/Assets/Resources/Levels/<level_id>.json`。",
        "",
        "## 9. 失败条件与可复现性",
        "",
        "- 所有数值均来自 `design_draft.md` 对应的 JSON 配置，脚本不硬编码波次/塔数值。",
        "- 试玩轨迹与评审记录全部为虚构测试数据，由 `tools/generate_assets.py` 确定性生成。",
        "",
    ]
    write_text(ROOT / "design_draft.md", "\n".join(lines))


# ---------------------------------------------------------------------------
# Art / audio generation
# ---------------------------------------------------------------------------

def write_art() -> None:
    for t in TOWER_CONFIG:
        palette = {
            "pulse": ((40, 160, 220), (190, 240, 255)),
            "arc": ((160, 90, 220), (240, 210, 255)),
            "rail": ((220, 120, 40), (255, 235, 190)),
            "cryo": ((60, 190, 170), (220, 255, 250)),
        }[t["type"]]
        draw_sprite(f"tower_{t['type']}", 32, palette[0], palette[1], "tower")
    for etype, meta in ENEMY_TYPES.items():
        rgb = meta["rgb"]
        light = tuple(min(255, int(v * 0.6 + 255 * 0.4)) for v in rgb)
        draw_sprite(f"enemy_{etype}", 32, rgb, light, "enemy")
    draw_sprite("base_core", 64, (60, 200, 120), (225, 255, 235), "base")
    draw_sprite("tile_floor", 32, (26, 32, 46), (36, 44, 62), "tile")
    draw_sprite("tile_path", 32, (72, 58, 44), (96, 78, 58), "tile")
    draw_sprite("ui_frame", 32, (30, 40, 60), (120, 170, 220), "frame")


def write_audio() -> None:
    audio_dir = ASSETS / "Audio"
    write_wav(audio_dir / "bgm_main.wav", tone(2.0, 261.63, 261.63, 8000, 0.16) + tone(2.0, 329.63, 329.63, 8000, 0.16))
    write_wav(audio_dir / "sfx_pulse.wav", tone(0.12, 880, 660, 8000, 0.22))
    write_wav(audio_dir / "sfx_hit.wav", tone(0.10, 220, 180, 8000, 0.20))
    write_wav(audio_dir / "sfx_wave_start.wav", tone(0.25, 440, 880, 8000, 0.20))
    write_wav(audio_dir / "sfx_defeat.wav", tone(0.50, 330, 110, 8000, 0.20))
    write_wav(audio_dir / "sfx_build.wav", tone(0.15, 660, 990, 8000, 0.20))


# ---------------------------------------------------------------------------
# Play traces
# ---------------------------------------------------------------------------

TRACE_SPECS = [
    {
        "id": "trace_01",
        "scene": "scene_01_tutorial",
        "level_id": "level_01_tutorial",
        "version": "v1.0.0",
        "outcome": "victory",
        "seed": 101,
        "input_frames": 360,
        "target_waves_completed": 8,
        "base_hp_end": 14,
        "enemies_leaked": 3,
        "gold_end": 175,
        "score": 4820,
        "events": [
            (5, "start_wave"),
            (24, "build:pulse@slot0"),
            (40, "upgrade:slot0"),
            (62, "build:arc@slot2"),
            (96, "upgrade:slot2"),
            (132, "build:pulse@slot4"),
            (171, "upgrade:slot4"),
            (214, "build:cryo@slot1"),
            (251, "upgrade:slot1"),
            (300, "upgrade:slot0"),
        ],
    },
    {
        "id": "trace_02",
        "scene": "scene_02_refinery",
        "level_id": "level_02_refinery",
        "version": "v1.0.0",
        "outcome": "victory",
        "seed": 202,
        "input_frames": 480,
        "target_waves_completed": 12,
        "base_hp_end": 12,
        "enemies_leaked": 4,
        "gold_end": 240,
        "score": 9360,
        "events": [
            (6, "start_wave"),
            (28, "build:pulse@slot0"),
            (45, "build:arc@slot1"),
            (70, "upgrade:slot0"),
            (110, "build:rail@slot3"),
            (150, "upgrade:slot1"),
            (190, "build:cryo@slot2"),
            (235, "upgrade:slot3"),
            (280, "build:pulse@slot5"),
            (330, "upgrade:slot2"),
            (380, "upgrade:slot5"),
            (430, "upgrade:slot3"),
        ],
    },
    {
        "id": "trace_03",
        "scene": "scene_03_citadel",
        "level_id": "level_03_citadel",
        "version": "v1.0.0",
        "outcome": "defeat",
        "seed": 303,
        "input_frames": 400,
        "target_waves_completed": 9,
        "base_hp_end": 0,
        "enemies_leaked": 0,  # filled below
        "gold_end": 95,
        "score": 6110,
        "events": [
            (6, "start_wave"),
            (30, "build:pulse@slot0"),
            (48, "build:cryo@slot1"),
            (72, "upgrade:slot0"),
            (105, "build:rail@slot3"),
            (145, "upgrade:slot1"),
            (180, "build:arc@slot2"),
            (220, "upgrade:slot3"),
            (265, "build:pulse@slot4"),
            (310, "upgrade:slot2"),
            (355, "upgrade:slot4"),
        ],
    },
]


def frame_timestamp_ms(frame: int, step_ms: int, seed: int) -> int:
    if frame == 0:
        return 0
    jitter = ((frame * 37 + seed * 101) % 25) - 12  # -12..+12 ms
    return frame * step_ms + jitter


def trace_state(spec: dict, level: dict, frame: int, total_frames: int) -> dict:
    p = frame / max(1, total_frames - 1)
    total_waves = len(level["waves"])
    if spec["outcome"] == "victory":
        waves_done = min(spec["target_waves_completed"], int(round(p * spec["target_waves_completed"])))
        if frame == total_frames - 1:
            waves_done = spec["target_waves_completed"]
        current_wave = min(total_waves, waves_done + 1)
        hp_max = level["base_hp"]
        hp_end = spec["base_hp_end"]
        hp = int(round(hp_end + (hp_max - hp_end) * (1.0 - p)))
        enemies_alive = max(0, int(round(2 + 3 * math.sin(p * 18 + spec["seed"]))))
    else:
        waves_done = min(spec["target_waves_completed"], int(round(p * spec["target_waves_completed"])))
        if frame == total_frames - 1:
            waves_done = spec["target_waves_completed"]
        current_wave = min(spec["target_waves_completed"], waves_done + 1)
        hp_max = level["base_hp"]
        hp = max(0, int(round(hp_max * (1.0 - (p ** 1.35)))))
        enemies_alive = max(0, int(round(4 + 5 * math.sin(p * 22 + spec["seed"]))))
    gold = int(round(level["starting_gold"] + (spec["gold_end"] - level["starting_gold"]) * p))
    return {
        "wave": current_wave,
        "waves_completed": waves_done,
        "base_hp": hp,
        "base_hp_max": hp_max,
        "gold": gold,
        "starting_gold": level["starting_gold"],
        "enemies_alive": enemies_alive,
    }


def render_trace_frame(spec: dict, level: dict, frame: int, total_frames: int) -> bytes:
    w, h = 128, 72
    state = trace_state(spec, level, frame, total_frames)
    bg = (12, 16, 28)
    canvas = blank_canvas(w, h, bg)
    # subtle horizontal scanline for visual variety per frame
    for y in range(0, h, 4):
        fill_rect(canvas, 0, y, w, y + 1, ((bg[0] + frame) % 20 + 12, 18, 32))
    # path band
    fill_rect(canvas, 0, 30, w, 42, (70, 56, 44))
    fill_rect(canvas, 0, 31, w, 33, (94, 76, 58))
    # base core at right end
    fill_rect(canvas, 118, 27, 127, 45, (60, 200, 120))
    fill_rect(canvas, 121, 30, 124, 42, (225, 255, 235))
    # towers along lower band
    for slot in range(min(level["build_slots"], 8)):
        x = 8 + slot * 14
        fill_rect(canvas, x, 50, x + 8, 58, (40, 160, 220) if (slot + frame // 60) % 2 == 0 else (160, 90, 220))
        fill_rect(canvas, x + 3, 52, x + 5, 56, (235, 245, 255))
    # enemies moving along path
    for i in range(state["enemies_alive"]):
        ex = int(((frame * 1.7 + i * 37 + spec["seed"]) % 112))
        etype = list(ENEMY_TYPES.keys())[(i + spec["seed"]) % len(ENEMY_TYPES)]
        rgb = ENEMY_TYPES[etype]["rgb"]
        fill_rect(canvas, ex, 34, ex + 4, 38, rgb)
    # HP bar (top-left)
    fill_rect(canvas, 4, 4, 64, 9, (40, 44, 56))
    hp_w = int(round(60 * state["base_hp"] / max(1, state["base_hp_max"])))
    fill_rect(canvas, 4, 4, 4 + max(0, hp_w), 9, (60, 200, 120) if state["base_hp"] > 0 else (220, 60, 60))
    # gold bar (top-right)
    gold_ratio = min(1.0, state["gold"] / max(1, state["starting_gold"] * 2))
    fill_rect(canvas, 66, 4, 124, 9, (40, 44, 56))
    fill_rect(canvas, 66, 4, 66 + int(round(58 * gold_ratio)), 9, (250, 214, 74))
    # wave indicator (top-center blocks)
    for i in range(min(len(level["waves"]), 15)):
        x = 40 + i * 4
        color = (230, 120, 60) if i < state["waves_completed"] else (60, 64, 80)
        fill_rect(canvas, x, 13, x + 3, 17, color)
    # outcome marker on final frame
    if frame == total_frames - 1:
        fill_rect(canvas, 44, 60, 84, 68, (60, 200, 120) if spec["outcome"] == "victory" else (220, 60, 60))
    # write to bytes
    import io
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            r, g, b = canvas[y][x]
            raw.extend((r & 0xFF, g & 0xFF, b & 0xFF))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )


def write_traces() -> None:
    step_ms = int(round(1000 / GAME_CONFIG["trace_input_fps"]))  # 100 ms
    screenshot_interval = GAME_CONFIG["trace_screenshot_interval_frames"]  # 20 frames
    tolerance = GAME_CONFIG["trace_alignment_tolerance_frames"]
    for spec in TRACE_SPECS:
        level = LEVEL_BY_ID[spec["level_id"]]
        td = TRACES / spec["id"]
        frames_dir = td / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        # clean stale frame files so reruns stay deterministic
        for stale in frames_dir.glob("frame_*.png"):
            stale.unlink()
        n = spec["input_frames"]
        events = dict(spec["events"])
        total_enemies = count_enemies(level)
        waves_done = spec["target_waves_completed"]
        spawned = count_enemies(level, upto_wave=waves_done)
        if spec["outcome"] == "victory":
            leaked = spec["enemies_leaked"]
            defeated = total_enemies - leaked
            spawned = total_enemies
        else:
            defeated = int(round(spawned * 0.62))
            leaked = spawned - defeated
            spec["enemies_leaked"] = leaked
        # input log
        rows = []
        max_error = 0.0
        for frame in range(n):
            ts = frame_timestamp_ms(frame, step_ms, spec["seed"])
            err_frames = abs(ts - frame * step_ms) / step_ms
            if err_frames > max_error:
                max_error = err_frames
            rows.append((ts, frame, events.get(frame, "none"), spec["scene"], spec["version"]))
        csv_path = td / "input_log.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["timestamp_ms", "frame", "input_event", "scene", "version"])
            for row in rows:
                writer.writerow(row)
        ts_by_frame = {frame: ts for ts, frame, *_ in rows}
        # screenshots every 20 frames + final frame
        screenshot_frames = list(range(0, n, screenshot_interval))
        if screenshot_frames[-1] != n - 1:
            screenshot_frames.append(n - 1)
        frame_entries = []
        for idx, frame in enumerate(screenshot_frames):
            png_bytes = render_trace_frame(spec, level, frame, n)
            fname = f"frame_{idx:04d}.png"
            (frames_dir / fname).write_bytes(png_bytes)
            st = trace_state(spec, level, frame, n)
            frame_entries.append(
                {
                    "frame": frame,
                    "timestamp_ms": ts_by_frame[frame],
                    "file": f"frames/{fname}",
                    "sha256": hashlib.sha256(png_bytes).hexdigest(),
                    "wave": st["wave"],
                    "base_hp": st["base_hp"],
                    "gold": st["gold"],
                    "enemies_alive": st["enemies_alive"],
                }
            )
        # result milestones (aligned to input-log frame indices)
        results = []
        wave_frames = [int(round((i + 1) * (n - 2) / max(1, waves_done))) for i in range(waves_done)]
        for i, fr in enumerate(wave_frames):
            fr = max(1, min(n - 2, fr))
            results.append(
                {
                    "frame": fr,
                    "timestamp_ms": ts_by_frame[fr],
                    "event": f"wave_{i + 1}_start",
                    "detail": f"波次 {i + 1} 开始生成（{level['waves'][i]['spawn_interval']:g}s 间隔）",
                }
            )
            if i < waves_done - 1:
                clear_fr = max(fr + 1, min(n - 2, fr + max(1, (n - 2) // (waves_done * 2))))
                results.append(
                    {
                        "frame": clear_fr,
                        "timestamp_ms": ts_by_frame[clear_fr],
                        "event": f"wave_{i + 1}_cleared",
                        "detail": f"波次 {i + 1} 清空",
                    }
                )
        leak_frames = [max(1, min(n - 2, int(round(n * r)))) for r in (0.22, 0.48, 0.71)]
        for i, fr in enumerate(leak_frames[: max(1, min(3, leaked))]):
            results.append(
                {
                    "frame": fr,
                    "timestamp_ms": ts_by_frame[fr],
                    "event": "base_damage",
                    "detail": f"敌人突破防线，基地受到伤害（第 {i + 1} 次）",
                }
            )
        results.sort(key=lambda r: (r["frame"], r["event"]))
        last = n - 1
        results.append(
            {
                "frame": last,
                "timestamp_ms": ts_by_frame[last],
                "event": spec["outcome"],
                "detail": (
                    f"全部 {len(level['waves'])} 波清空且基地剩余 {spec['base_hp_end']} 血"
                    if spec["outcome"] == "victory"
                    else f"基地血量归零，倒在第 {waves_done}/{len(level['waves'])} 波"
                ),
            }
        )
        # validate computed alignment against results/screenshots too
        for item in frame_entries + results:
            fr = item["frame"]
            err_frames = abs(item["timestamp_ms"] - fr * step_ms) / step_ms
            if err_frames > max_error:
                max_error = err_frames
        summary = {
            "trace_id": spec["id"],
            "scene": spec["scene"],
            "level_id": spec["level_id"],
            "version": spec["version"],
            "recording": {
                "input_fps": GAME_CONFIG["trace_input_fps"],
                "frame_step_ms": step_ms,
                "input_frames": n,
                "duration_ms": rows[-1][0],
                "screenshot_interval_frames": screenshot_interval,
                "screenshot_count": len(frame_entries),
                "alignment_tolerance_frames": tolerance,
                "measured_max_error_frames": round(max_error, 6),
            },
            "elements": {
                "screen": "frames/",
                "input": "input_log.csv",
                "result": "results[] in summary.json",
            },
            "result": {
                "outcome": spec["outcome"],
                "waves_completed": waves_done,
                "total_waves": len(level["waves"]),
                "enemies_spawned": spawned,
                "enemies_defeated": defeated,
                "enemies_leaked": leaked,
                "base_hp_end": spec["base_hp_end"],
                "base_hp_max": level["base_hp"],
                "gold_end": spec["gold_end"],
                "score": spec["score"],
                "duration_ms": rows[-1][0],
            },
            "frames": frame_entries,
            "results": results,
        }
        write_text(td / "summary.json", json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
        # keep count unique for next runs
        spec["enemies_leaked"] = leaked


def main() -> None:
    write_game_config()
    write_levels()
    write_unity_project_settings()
    write_art()
    write_audio()
    write_prefabs()
    write_scenes()
    write_metas()
    write_design_draft()
    write_traces()
    print(f"generated delivery assets under {ROOT.name}/")


if __name__ == "__main__":
    main()
