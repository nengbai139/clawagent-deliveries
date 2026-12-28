"""星屑点击场（Starlight Tap）· 休闲小品·专家级 · 确定性游戏规则引擎.

设计目标：
- 只依赖 Python 标准库，可在无 Unity / 无图形环境下运行（headless）。
- 所有随机数来自自带的 LCG（不依赖 ``random`` 的实现细节），同一 seed +
  同一输入序列 ⇒ 逐帧状态、分数、结算完全一致，便于轨迹三要素对齐复核。
- 规则与 ``Assets/Scripts/GameManager.cs`` / ``ScoreCounter.cs`` 保持同一口径
  （版本 1.0.0 / 场景 scene_01 / 10 FPS / 600 帧 / 60 秒 / 初始 5 条命）。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

VERSION = "1.0.0"
SCENE_ID = "scene_01"
SCENE_NAME = "星屑点击场（休闲小品·专家）"

WIDTH = 1280
HEIGHT = 720
FRAME_RATE_HZ = 10
FRAME_MS = 1000 // FRAME_RATE_HZ
TOTAL_FRAMES = 600
TIME_MS = TOTAL_FRAMES * FRAME_MS  # 60000

# 可点击区域（避开顶部 HUD）
PLAYFIELD_X0 = 60
PLAYFIELD_Y0 = 140
PLAYFIELD_X1 = WIDTH - 60
PLAYFIELD_Y1 = HEIGHT - 60

TARGET_RADIUS = 34
TARGET_SCORE_GOAL = 700
NORMAL_BASE_SCORE = 10
GOLD_BASE_SCORE = 50
BOMB_PENALTY = 40
MAX_COMBO_MULTIPLIER = 10
MAX_LIVES = 5

TTL_BY_KIND = {
    "normal": 16,
    "gold": 12,
    "bomb": 18,
}

# 10 FPS 下每 12 帧生成一波，专家难度：每 3 波里有 1 波双目标
SPAWN_START_FRAME = 10
SPAWN_INTERVAL = 12
SPAWN_PATTERN_PERIOD = 3


class Rng:
    """固定参数的 32 位 LCG（Numerical Recipes 常数），跨平台结果一致."""

    A = 1664525
    C = 1013904223
    MASK = 0xFFFFFFFF

    def __init__(self, seed: int) -> None:
        self.state = int(seed) & self.MASK
        if self.state == 0:
            self.state = 0x1A2B3C4D

    def next_u32(self) -> int:
        self.state = (self.A * self.state + self.C) & self.MASK
        return self.state

    def randint(self, lo: int, hi: int) -> int:
        if hi < lo:
            raise ValueError("hi must be >= lo")
        return lo + (self.next_u32() % (hi - lo + 1))

    def choice(self, seq: Sequence):
        return seq[self.next_u32() % len(seq)]


@dataclass(frozen=True)
class Target:
    id: int
    kind: str
    x: int
    y: int
    radius: int
    spawn_frame: int
    ttl: int

    @property
    def expires_at(self) -> int:
        """在第 expires_at 帧的 end_frame 过期（即存活 ttl 帧）."""
        return self.spawn_frame + self.ttl

    def to_dict(self) -> Dict[str, object]:
        d = asdict(self)
        d["expires_at"] = self.expires_at
        return d


@dataclass
class GameResult:
    session_id: str
    score: int
    time_ms: int
    version: str
    scene_id: str
    result: str
    total_frames: int
    frame_rate_hz: int
    seed: int
    taps_count: int
    lives_left: int
    targets_spawned: int
    targets_hit: int
    targets_missed: int
    bombs_hit: int
    target_score: int

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


class Game:
    """一局游戏的状态机；一帧的固定顺序：

    1. ``begin_frame()``  —— 按帧计划生成目标；
    2. 玩家对当前活动目标应用 ``apply_tap(x, y)``；
    3. ``end_frame()``    —— 过期未点中的普通/金色目标扣 1 条命，帧号 +1。
    """

    def __init__(self, seed: int) -> None:
        self.seed = int(seed)
        self.rng = Rng(seed)
        self.frame = 0
        self.score = 0
        self.combo = 0
        self.lives = MAX_LIVES
        self.next_id = 1
        self.targets: List[Target] = []
        self.targets_spawned = 0
        self.targets_hit = 0
        self.targets_missed = 0
        self.bombs_hit = 0
        self.taps_count = 0
        self._frame_begun = False
        # 每个帧生成计划在构造时预先由 RNG 决定，保证与玩家操作无关。
        self._spawn_plan = self._build_spawn_plan()

    def _build_spawn_plan(self) -> Dict[int, List[Target]]:
        plan: Dict[int, List[Target]] = {}
        wave = 0
        frame = SPAWN_START_FRAME
        while frame < TOTAL_FRAMES:
            count = 2 if (wave % SPAWN_PATTERN_PERIOD == 0) else 1
            # 双目标波次落在首波，保证第一帧不空；其余按间隔推进
            targets: List[Target] = []
            for _ in range(count):
                roll = self.rng.next_u32() % 100
                if roll < 12:
                    kind = "bomb"
                elif roll < 24:
                    kind = "gold"
                else:
                    kind = "normal"
                x = self.rng.randint(PLAYFIELD_X0, PLAYFIELD_X1)
                y = self.rng.randint(PLAYFIELD_Y0, PLAYFIELD_Y1)
                targets.append(
                    Target(
                        id=self.next_id,
                        kind=kind,
                        x=x,
                        y=y,
                        radius=TARGET_RADIUS,
                        spawn_frame=frame,
                        ttl=TTL_BY_KIND[kind],
                    )
                )
                self.next_id += 1
            plan[frame] = targets
            wave += 1
            frame += SPAWN_INTERVAL
        return plan

    @property
    def total_planned_targets(self) -> int:
        return sum(len(v) for v in self._spawn_plan.values())

    def begin_frame(self) -> List[Target]:
        if self._frame_begun:
            raise RuntimeError("begin_frame called twice without end_frame")
        self._frame_begun = True
        spawned = self._spawn_plan.get(self.frame, [])
        if spawned:
            self.targets.extend(spawned)
            self.targets_spawned += len(spawned)
        return list(spawned)

    def active_targets(self) -> List[Target]:
        return list(self.targets)

    def _find_hit(self, x: int, y: int) -> Optional[Target]:
        # 命中判定：点击点落在目标圆内；重叠时取「最新生成（id 最大）」的目标（最上层）。
        hits = [
            t
            for t in self.targets
            if (x - t.x) ** 2 + (y - t.y) ** 2 <= t.radius ** 2
        ]
        if not hits:
            return None
        return max(hits, key=lambda t: t.id)

    def apply_tap(self, x: int, y: int) -> str:
        if not self._frame_begun:
            raise RuntimeError("apply_tap must be called between begin_frame and end_frame")
        self.taps_count += 1
        target = self._find_hit(x, y)
        if target is None:
            self.combo = 0
            return "empty"
        self.targets.remove(target)
        if target.kind == "bomb":
            self.bombs_hit += 1
            self.lives = max(0, self.lives - 1)
            self.score = max(0, self.score - BOMB_PENALTY)
            self.combo = 0
            return "bomb"
        self.targets_hit += 1
        self.combo += 1
        if target.kind == "gold":
            self.score += GOLD_BASE_SCORE
        else:
            multiplier = min(self.combo, MAX_COMBO_MULTIPLIER)
            self.score += NORMAL_BASE_SCORE * multiplier
        return target.kind

    def end_frame(self) -> List[Target]:
        if not self._frame_begun:
            raise RuntimeError("end_frame called without begin_frame")
        expired: List[Target] = []
        remaining: List[Target] = []
        for t in self.targets:
            if self.frame - t.spawn_frame >= t.ttl:
                expired.append(t)
            else:
                remaining.append(t)
        self.targets = remaining
        for t in expired:
            if t.kind != "bomb":
                # 漏掉普通/金色目标：专家难度下扣 1 条命并断连击
                self.lives = max(0, self.lives - 1)
                self.combo = 0
                self.targets_missed += 1
        self.frame += 1
        self._frame_begun = False
        return expired

    def snapshot(self, cursor: Optional[Tuple[int, int]] = None, tapped: Optional[Tuple[int, int]] = None) -> Dict[str, object]:
        return {
            "frame": self.frame if not self._frame_begun else self.frame,
            "score": self.score,
            "combo": self.combo,
            "lives": self.lives,
            "version": VERSION,
            "scene_id": SCENE_ID,
            "targets": [t.to_dict() for t in sorted(self.targets, key=lambda t: t.id)],
            "cursor": list(cursor) if cursor is not None else None,
            "tapped": list(tapped) if tapped is not None else None,
        }

    def final_result(self, session_id: str, taps_count: int) -> GameResult:
        if self.lives <= 0:
            outcome = "game_over"
        elif self.score >= TARGET_SCORE_GOAL:
            outcome = "cleared"
        else:
            outcome = "timeout"
        return GameResult(
            session_id=session_id,
            score=self.score,
            time_ms=TOTAL_FRAMES * FRAME_MS,
            version=VERSION,
            scene_id=SCENE_ID,
            result=outcome,
            total_frames=TOTAL_FRAMES,
            frame_rate_hz=FRAME_RATE_HZ,
            seed=self.seed,
            taps_count=taps_count,
            lives_left=self.lives,
            targets_spawned=self.targets_spawned,
            targets_hit=self.targets_hit,
            targets_missed=self.targets_missed,
            bombs_hit=self.bombs_hit,
            target_score=TARGET_SCORE_GOAL,
        )


def _taps_by_frame(events: Iterable[Dict[str, object]]) -> Dict[int, List[Tuple[int, int]]]:
    taps: Dict[int, List[Tuple[int, int]]] = {}
    for ev in events:
        if ev.get("event") != "tap":
            continue
        frame = int(ev["frame"])  # type: ignore[arg-type]
        taps.setdefault(frame, []).append((int(ev["x"]), int(ev["y"])))  # type: ignore[arg-type]
    return taps


def run_replay(
    seed: int,
    events: Iterable[Dict[str, object]],
    session_id: str = "session_01",
    total_frames: int = TOTAL_FRAMES,
) -> GameResult:
    """只按 input_log 的 tap 事件重放整局，返回与录制时同口径的结算."""
    game = Game(seed)
    if total_frames != TOTAL_FRAMES:
        raise ValueError(f"engine only supports {TOTAL_FRAMES} frames, got {total_frames}")
    taps = _taps_by_frame(events)
    for frame in range(TOTAL_FRAMES):
        game.begin_frame()
        for x, y in taps.get(frame, []):
            game.apply_tap(x, y)
        game.end_frame()
    return game.final_result(session_id=session_id, taps_count=game.taps_count)
