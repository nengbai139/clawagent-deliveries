"""模拟器配置载体。

配置优先级（高 → 低）：
1. 环境变量（见 ``ENV_OVERRIDES``）
2. ``meta/seed.json`` 配置文件（或 ``--config`` 指定的文件）
3. 本模块中仅保留不可调的基础常量（无路径、无业务数字）

所有可调参数都在 ``meta/seed.json`` 中声明，并可被环境变量覆盖，无需改代码。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PACKAGE_ROOT / "meta" / "seed.json"
DEFAULT_OUTPUT_DIR = PACKAGE_ROOT / "trajectory"

# 配置键 → 环境变量名。改参数只需改 seed.json 或设置这些环境变量。
ENV_OVERRIDES: dict[str, str] = {
    "seed": "B3_SEED",
    "version": "B3_VERSION",
    "matches": "B3_MATCHES",
    "players": "B3_PLAYERS",
    "frames_per_scene": "B3_FRAMES_PER_SCENE",
    "frame_interval_ms": "B3_FRAME_INTERVAL_MS",
    "input_events_per_scene": "B3_INPUT_EVENTS_PER_SCENE",
    "input_jitter_max_ms": "B3_INPUT_JITTER_MAX_MS",
    "align_tolerance_ms": "B3_ALIGN_TOLERANCE_MS",
}

INT_KEYS = (
    "seed",
    "matches",
    "players",
    "frames_per_scene",
    "frame_interval_ms",
    "input_events_per_scene",
    "input_jitter_max_ms",
    "align_tolerance_ms",
)


@dataclass(frozen=True)
class SimConfig:
    seed: int
    version: str
    matches: int
    players: int
    frames_per_scene: int
    frame_interval_ms: int
    input_events_per_scene: int
    input_jitter_max_ms: int
    align_tolerance_ms: int
    scenes: tuple[str, ...]
    keys: tuple[str, ...]
    event_types: tuple[str, ...]

    @property
    def frames_per_match(self) -> int:
        return len(self.scenes) * self.frames_per_scene

    @property
    def duration_ms(self) -> int:
        return self.frames_per_match * self.frame_interval_ms

    def validate(self) -> None:
        if not self.scenes:
            raise ValueError("scenes must not be empty")
        if self.matches < 1 or self.players < 1 or self.frames_per_scene < 1:
            raise ValueError("matches/players/frames_per_scene must be >= 1")
        if self.frame_interval_ms < 1:
            raise ValueError("frame_interval_ms must be >= 1")
        if self.input_jitter_max_ms < 0:
            raise ValueError("input_jitter_max_ms must be >= 0")
        # 保证输入事件时间戳的最近帧仍是事件所属帧（误差 <= 抖动上限）。
        if self.input_jitter_max_ms * 2 >= self.frame_interval_ms:
            raise ValueError(
                "input_jitter_max_ms must be < frame_interval_ms / 2"
            )
        if self.align_tolerance_ms < self.input_jitter_max_ms:
            raise ValueError(
                "align_tolerance_ms must be >= input_jitter_max_ms"
            )


def load_config(
    config_path: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
) -> SimConfig:
    """从 seed.json + 环境变量构建配置。"""

    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))
    environ = os.environ if env is None else env

    for key, env_name in ENV_OVERRIDES.items():
        if env_name not in environ:
            continue
        value = environ[env_name]
        raw[key] = int(value) if key in INT_KEYS else value

    cfg = SimConfig(
        seed=int(raw["seed"]),
        version=str(raw["version"]),
        matches=int(raw["matches"]),
        players=int(raw["players"]),
        frames_per_scene=int(raw["frames_per_scene"]),
        frame_interval_ms=int(raw["frame_interval_ms"]),
        input_events_per_scene=int(raw["input_events_per_scene"]),
        input_jitter_max_ms=int(raw["input_jitter_max_ms"]),
        align_tolerance_ms=int(raw["align_tolerance_ms"]),
        scenes=tuple(str(item) for item in raw["scenes"]),
        keys=tuple(str(item) for item in raw["keys"]),
        event_types=tuple(str(item) for item in raw["event_types"]),
    )
    cfg.validate()
    return cfg
