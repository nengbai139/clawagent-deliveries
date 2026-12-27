"""操作/画面/结果三要素录制器。

每帧固定包含：version、scenario、op_seq、timestamp_ms、state、action、screen、result。
headless 模式使用确定性虚拟时钟（frame_interval_ms 递增），同一输入可逐字节复现。
"""

from __future__ import annotations

from typing import Any


class InputRecorder:
    def __init__(self, version: str, scenario: str, frame_interval_ms: int):
        if frame_interval_ms <= 0:
            raise ValueError("frame_interval_ms 必须 > 0")
        self.version = version
        self.scenario = scenario
        self.frame_interval_ms = frame_interval_ms
        self._next_seq = 0
        self._next_timestamp_ms = 0
        self.frames: list[dict[str, Any]] = []

    def _stamp(self) -> tuple[int, int]:
        seq = self._next_seq
        timestamp_ms = self._next_timestamp_ms
        self._next_seq += 1
        self._next_timestamp_ms += self.frame_interval_ms
        return seq, timestamp_ms

    @staticmethod
    def _copy_screen(screen: list[list[int | None]]) -> list[list[int | None]]:
        return [list(row) for row in screen]

    def record_state(self, state: str, screen: list[list[int | None]], result: Any) -> dict[str, Any]:
        seq, timestamp_ms = self._stamp()
        frame = {
            "version": self.version,
            "scenario": self.scenario,
            "op_seq": seq,
            "timestamp_ms": timestamp_ms,
            "state": state,
            "action": {"type": "state_transition", "to": state},
            "screen": self._copy_screen(screen),
            "result": result,
        }
        self.frames.append(frame)
        return frame

    def record_operation(
        self,
        state: str,
        action: dict[str, Any],
        screen_before: list[list[int | None]],
        screen_after: list[list[int | None]],
        result: dict[str, Any],
    ) -> dict[str, Any]:
        seq, timestamp_ms = self._stamp()
        frame = {
            "version": self.version,
            "scenario": self.scenario,
            "op_seq": seq,
            "timestamp_ms": timestamp_ms,
            "state": state,
            "action": action,
            "screen_before": self._copy_screen(screen_before),
            "screen": self._copy_screen(screen_after),
            "result": result,
        }
        self.frames.append(frame)
        return frame

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "scenario": self.scenario,
            "frame_interval_ms": self.frame_interval_ms,
            "frame_count": len(self.frames),
            "frames": self.frames,
        }
