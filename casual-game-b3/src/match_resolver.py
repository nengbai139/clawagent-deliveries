"""三连消除判定、计分、下落填充与连锁结算。"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

Board = list[list[int | None]]
Pos = tuple[int, int]


@dataclass
class ResolveResult:
    cleared: int = 0
    score: int = 0
    cascades: int = 0
    steps: list[dict[str, object]] = field(default_factory=list)


class MatchResolver:
    """纯逻辑消解器：不依赖任何渲染库。"""

    BASE_SCORE_PER_TILE = 10
    MIN_RUN = 3

    @classmethod
    def find_matches(cls, board: Board) -> set[Pos]:
        rows = len(board)
        cols = len(board[0]) if rows else 0
        matched: set[Pos] = set()
        # 横向扫描
        for r in range(rows):
            c = 0
            while c < cols:
                value = board[r][c]
                end = c + 1
                while value is not None and end < cols and board[r][end] == value:
                    end += 1
                if value is not None and end - c >= cls.MIN_RUN:
                    for k in range(c, end):
                        matched.add((r, k))
                c = end
        # 纵向扫描
        for c in range(cols):
            r = 0
            while r < rows:
                value = board[r][c]
                end = r + 1
                while value is not None and end < rows and board[end][c] == value:
                    end += 1
                if value is not None and end - r >= cls.MIN_RUN:
                    for k in range(r, end):
                        matched.add((k, c))
                r = end
        return matched

    @classmethod
    def has_match(cls, board: Board) -> bool:
        return bool(cls.find_matches(board))

    def resolve(self, board: Board, rng: random.Random, color_count: int) -> ResolveResult:
        rows = len(board)
        cols = len(board[0]) if rows else 0
        result = ResolveResult()
        while True:
            matched = self.find_matches(board)
            if not matched:
                break
            result.cascades += 1
            cleared_now = len(matched)
            delta = self.BASE_SCORE_PER_TILE * cleared_now * result.cascades
            result.cleared += cleared_now
            result.score += delta
            result.steps.append(
                {
                    "cascade": result.cascades,
                    "cleared_count": cleared_now,
                    "cleared_positions": sorted([list(p) for p in matched]),
                    "score_delta": delta,
                }
            )
            if result.cascades > 100:
                raise RuntimeError("连锁消除超过 100 轮，疑似无法收敛")
            for r, c in matched:
                board[r][c] = None
            # 逐列重力下落 + 顶部补新块
            for c in range(cols):
                remaining = [board[r][c] for r in range(rows) if board[r][c] is not None]
                new_rows = rows - len(remaining)
                column = [rng.randrange(color_count) for _ in range(new_rows)] + remaining
                for r in range(rows):
                    board[r][c] = column[r]
        return result
