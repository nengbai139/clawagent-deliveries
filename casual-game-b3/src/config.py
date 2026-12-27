"""运行参数配置：所有可调参数集中在此，通过环境变量覆盖。

其余模块只接收 Settings 字段，不写死棋盘尺寸 / 颜色数 / 帧间隔。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 环境变量 -> 默认值（也是回滚值，见 README §4）
DEFAULTS: dict[str, object] = {
    "B3_BOARD_SIZE": 8,
    "B3_COLOR_COUNT": 5,
    "B3_BASE_SEED": 20261227,
    "B3_FRAME_INTERVAL_MS": 100,
    "B3_EVIDENCE_DIR": "evidence",
}


class ConfigError(ValueError):
    """环境变量值非法。"""


def _env_int(env: dict[str, str], name: str, default: int, minimum: int | None = None) -> int:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} 必须是整数，实际={raw!r}") from exc
    if minimum is not None and value < minimum:
        raise ConfigError(f"{name} 必须 >= {minimum}，实际={value}")
    return value


@dataclass(frozen=True)
class Settings:
    board_size: int
    color_count: int
    base_seed: int
    frame_interval_ms: int
    evidence_dir: Path

    def as_dict(self) -> dict[str, object]:
        try:
            evidence_dir = str(self.evidence_dir.relative_to(PROJECT_ROOT))
        except ValueError:
            evidence_dir = "<external>"
        return {
            "board_size": self.board_size,
            "color_count": self.color_count,
            "base_seed": self.base_seed,
            "frame_interval_ms": self.frame_interval_ms,
            "evidence_dir": evidence_dir,
        }


def load_settings(env: dict[str, str] | None = None) -> Settings:
    source = os.environ if env is None else env
    board_size = _env_int(source, "B3_BOARD_SIZE", int(DEFAULTS["B3_BOARD_SIZE"]), minimum=3)
    color_count = _env_int(source, "B3_COLOR_COUNT", int(DEFAULTS["B3_COLOR_COUNT"]), minimum=3)
    base_seed = _env_int(source, "B3_BASE_SEED", int(DEFAULTS["B3_BASE_SEED"]))
    frame_interval_ms = _env_int(
        source, "B3_FRAME_INTERVAL_MS", int(DEFAULTS["B3_FRAME_INTERVAL_MS"]), minimum=1
    )
    raw_dir = (source.get("B3_EVIDENCE_DIR") or str(DEFAULTS["B3_EVIDENCE_DIR"])).strip()
    evidence_dir = Path(raw_dir)
    if not evidence_dir.is_absolute():
        evidence_dir = PROJECT_ROOT / evidence_dir
    return Settings(
        board_size=board_size,
        color_count=color_count,
        base_seed=base_seed,
        frame_interval_ms=frame_interval_ms,
        evidence_dir=evidence_dir,
    )
