"""棋盘生成、合法性校验、交换与状态快照。"""

from __future__ import annotations

import random

from .match_resolver import Board, MatchResolver, Pos


class BoardController:
    """8×8（尺寸由 Settings 注入）棋盘控制器。"""

    def __init__(self, board_size: int, color_count: int, rng: random.Random):
        if board_size < 3 or color_count < 3:
            raise ValueError("board_size 与 color_count 必须 >= 3")
        self.board_size = board_size
        self.color_count = color_count
        self.rng = rng
        self.board: Board = self._generate_board()

    def _generate_board(self) -> Board:
        for _ in range(200):
            board: Board = []
            for r in range(self.board_size):
                row: list[int | None] = []
                for c in range(self.board_size):
                    forbidden: set[int] = set()
                    if c >= 2 and row[c - 1] == row[c - 2]:
                        forbidden.add(int(row[c - 1]))  # type: ignore[arg-type]
                    if r >= 2 and board[r - 1][c] == board[r - 2][c]:
                        forbidden.add(int(board[r - 1][c]))  # type: ignore[arg-type]
                    choices = [k for k in range(self.color_count) if k not in forbidden]
                    if not choices:
                        choices = list(range(self.color_count))
                    row.append(self.rng.choice(choices))
                board.append(row)
            if self.find_valid_moves(board):
                return board
        raise RuntimeError("无法生成同时满足「无初始消除」与「有可行步」的棋盘")

    @staticmethod
    def _adjacent_pairs(rows: int, cols: int) -> list[tuple[Pos, Pos]]:
        pairs: list[tuple[Pos, Pos]] = []
        for r in range(rows):
            for c in range(cols):
                if c + 1 < cols:
                    pairs.append(((r, c), (r, c + 1)))
                if r + 1 < rows:
                    pairs.append(((r, c), (r + 1, c)))
        return pairs

    def find_valid_moves(self, board: Board | None = None) -> list[tuple[Pos, Pos]]:
        """返回所有交换后可产生消除的相邻位置对（确定性顺序）。"""
        current = self.board if board is None else board
        rows = len(current)
        cols = len(current[0]) if rows else 0
        moves: list[tuple[Pos, Pos]] = []
        for a, b in self._adjacent_pairs(rows, cols):
            ra, ca = a
            rb, cb = b
            current[ra][ca], current[rb][cb] = current[rb][cb], current[ra][ca]
            produces_match = MatchResolver.has_match(current)
            current[ra][ca], current[rb][cb] = current[rb][cb], current[ra][ca]
            if produces_match:
                moves.append((a, b))
        return moves

    def swap(self, r1: int, c1: int, r2: int, c2: int) -> bool:
        """交换相邻块；若不能产生消除则回滚并返回 False。"""
        size = self.board_size
        if not (0 <= r1 < size and 0 <= c1 < size and 0 <= r2 < size and 0 <= c2 < size):
            return False
        if abs(r1 - r2) + abs(c1 - c2) != 1:
            return False
        self.board[r1][c1], self.board[r2][c2] = self.board[r2][c2], self.board[r1][c1]
        if not MatchResolver.has_match(self.board):
            self.board[r1][c1], self.board[r2][c2] = self.board[r2][c2], self.board[r1][c1]
            return False
        return True

    def snapshot(self) -> list[list[int | None]]:
        return [list(row) for row in self.board]
