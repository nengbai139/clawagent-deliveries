#!/usr/bin/env node
/*
 * 引擎运行时冒烟测试（供 pytest 调用）：
 *  - 真实执行 game.js 的三消/连击/步数/胜负/录制帧逻辑
 *  - 输出单行 JSON，pytest 逐项断言
 */

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..', '..');
const require = createRequire(import.meta.url);
const G = require(path.join(ROOT, 'casual-puzzle-trajectory', 'game', 'game.js'));

function assert(cond, message) {
  if (!cond) throw new Error('ASSERT: ' + message);
}

const FRAME_KEYS = ['frame_id', 'timestamp_ms', 'operation', 'result_state', 'scene_id'];

// ------------------------------------------------------------------ 1. 关卡定义
assert(G.LEVELS.length === 3, '应有 3 个关卡');
assert(
  G.LEVELS.every((l) => l.difficulty === 'hard'),
  '3 个关卡都应为 hard'
);
assert(JSON.stringify(G.LEVELS.map((l) => l.move_limit)) === JSON.stringify([18, 15, 12]), '步数应为 18/15/12');
assert(
  G.LEVELS[0].target_score < G.LEVELS[1].target_score && G.LEVELS[1].target_score < G.LEVELS[2].target_score,
  '目标分应严格递增'
);

// ------------------------------------------------------------------ 2. 连击倍率 + 录制帧
const cascadeGame = G.createGame({ levelIndex: 0, now: () => 0, startedAt: 0 });
const board = [];
for (let r = 0; r < 8; r++) {
  const row = [];
  for (let c = 0; c < 8; c++) row.push((r + c) % 2 === 0 ? 2 : 3);
  board.push(row);
}
for (const [r, c] of cascadeGame.level.obstacles) board[r][c] = -1;
board[5][0] = 4;
board[6][0] = 4;
board[7][0] = 2;
board[7][1] = 4;
assert(G.findMatches(board).length === 0, '构造盘面初始不应有三连');
const refillQueue = [0, 0, 0, 1, 2, 3, 4, 5, 0, 1, 2, 3, 4, 5];
cascadeGame.board = board;
cascadeGame.rng = () => {
  const v = refillQueue.length ? refillQueue.shift() : 4;
  return (v + 0.5) / 6;
};
const cascade = cascadeGame.trySwap([7, 0], [7, 1]);
assert(cascade.accepted === true, '构造的四连交换应生效');
assert(cascade.score_delta === 75, '两层连击得分应为 75（30 + 45），实际 ' + cascade.score_delta);
assert(cascade.combo === 2, '连击层数应为 2');
assert(cascade.result.cascade_steps.length === 2, 'cascade_steps 应有 2 层');
assert(cascade.result.cascade_steps[0].multiplier === 1, '第 1 层倍率应为 1');
assert(cascade.result.cascade_steps[0].points === 30, '第 1 层分数应为 30');
assert(cascade.result.cascade_steps[1].multiplier === 1.5, '第 2 层倍率应为 1.5');
assert(cascade.result.cascade_steps[1].points === 45, '第 2 层分数应为 45');
assert(cascade.result.cleared === 6 && cascade.result.matched_cells.length === 6, '两层共消除 6 格');
assert(cascadeGame.movesLeft === 17, '有效交换应扣 1 步');
assert(cascadeGame.maxCombo === 2, 'maxCombo 应为 2');
assert(JSON.stringify(Object.keys(cascade.frame)) === JSON.stringify(FRAME_KEYS), '帧顶层字段应恰好五个且有序');
assert(
  cascade.frame.result_state.screen_hash ===
    G.screenHash(cascadeGame.board, cascadeGame.score, cascadeGame.movesLeft, cascadeGame.status),
  'screen_hash 应可由当前状态复算'
);

// ------------------------------------------------------------------ 3. 无效操作（不扣步、不改分、盘面回弹）
const invalidGame = G.createGame({ levelIndex: 0, now: () => 0, startedAt: 0 });
const beforeBoard = JSON.stringify(invalidGame.board);
const beforeScore = invalidGame.score;
const beforeMoves = invalidGame.movesLeft;

const obstacleSwap = invalidGame.trySwap([2, 3], [2, 2]);
assert(obstacleSwap.accepted === false && obstacleSwap.reason === 'obstacle', '障碍格交换应判 obstacle');
const nonAdjacent = invalidGame.trySwap([0, 0], [0, 2]);
assert(nonAdjacent.accepted === false && nonAdjacent.reason === 'not_adjacent', '不相邻交换应判 not_adjacent');
const outOfBounds = invalidGame.trySwap([0, 0], [-1, 0]);
assert(outOfBounds.accepted === false && outOfBounds.reason === 'out_of_bounds', '越界交换应判 out_of_bounds');

let noMatchPair = null;
for (let r = 0; r < 8 && !noMatchPair; r++) {
  for (let c = 0; c < 8 && !noMatchPair; c++) {
    if (invalidGame.board[r][c] < 0) continue;
    for (const [nr, nc] of [
      [r, c + 1],
      [r + 1, c]
    ]) {
      if (nr >= 8 || nc >= 8 || invalidGame.board[nr][nc] < 0) continue;
      const temp = invalidGame.board.map((row) => row.slice());
      const tmp = temp[r][c];
      temp[r][c] = temp[nr][nc];
      temp[nr][nc] = tmp;
      if (G.findMatches(temp).length === 0) {
        noMatchPair = [
          [r, c],
          [nr, nc]
        ];
        break;
      }
    }
  }
}
assert(noMatchPair !== null, '应能找到一个会回弹的相邻交换');
const noMatch = invalidGame.trySwap(noMatchPair[0], noMatchPair[1]);
assert(noMatch.accepted === false && noMatch.reason === 'no_match', '无三连交换应判 no_match');
assert(JSON.stringify(invalidGame.board) === beforeBoard, '无效操作后盘面必须回弹');
assert(invalidGame.score === beforeScore && invalidGame.movesLeft === beforeMoves, '无效操作不得改分/扣步');
assert(invalidGame.frames.length === 4, '4 次无效操作应各记录 1 帧');
for (const frame of invalidGame.frames) {
  assert(JSON.stringify(Object.keys(frame)) === JSON.stringify(FRAME_KEYS), '无效操作帧字段应完整');
  assert(frame.result_state.accepted === false, '无效操作帧 accepted 应为 false');
  assert(frame.result_state.moves_left === beforeMoves, '无效操作帧 moves_left 应不变');
}

// ------------------------------------------------------------------ 4. 三个困难关卡可通关（确定性贪心策略）
const levelResults = [];
for (let li = 0; li < G.LEVELS.length; li++) {
  const game = G.createGame({ levelIndex: li, now: () => 0, startedAt: 0 });
  let turns = 0;
  while (game.status === 'playing' && turns < 60) {
    const moves = G.findValidMoves(game.board);
    if (moves.length === 0) break;
    moves.sort((a, b) => b.matched - a.matched);
    game.trySwap(moves[0].from, moves[0].to);
    turns += 1;
  }
  assert(game.status === 'won', `${game.level.scene_id} 应可通关，实际 ${game.status}`);
  assert(game.score >= game.level.target_score, `${game.level.scene_id} 得分应达标`);
  assert(game.movesLeft >= 0 && game.movesLeft <= game.level.move_limit, `${game.level.scene_id} 步数非法`);
  assert(game.frames.length === turns, `${game.level.scene_id} 每步应恰好录 1 帧`);
  levelResults.push({
    scene_id: game.level.scene_id,
    level_id: game.level.id,
    status: game.status,
    score: game.score,
    target_score: game.level.target_score,
    moves_left: game.movesLeft,
    turns: turns,
    max_combo: game.maxCombo
  });
}

// ------------------------------------------------------------------ 5. 步数用尽判负
const lossLevel = Object.assign({}, G.LEVELS[0], {
  id: 'test-loss',
  scene_id: 'S-T99',
  move_limit: 2,
  target_score: 999999,
  seed: 6014
});
const lossGame = G.createGame({ levels: [lossLevel], levelIndex: 0, now: () => 0, startedAt: 0 });
let lossTurns = 0;
while (lossGame.status === 'playing' && lossTurns < 10) {
  const moves = G.findValidMoves(lossGame.board);
  if (moves.length === 0) break;
  moves.sort((a, b) => b.matched - a.matched);
  lossGame.trySwap(moves[0].from, moves[0].to);
  lossTurns += 1;
}
assert(lossGame.status === 'lost', '步数用尽未达标应判 lost');
assert(lossGame.movesLeft === 0, '判负时 moves_left 应为 0');
assert(lossGame.score < lossLevel.target_score, '判负时分数应低于目标');

// ------------------------------------------------------------------ 6. 时间戳严格递增
const clockValues = [500, 400, 600];
let clockIndex = 0;
const clockGame = G.createGame({
  levelIndex: 0,
  now: () => clockValues[Math.min(clockIndex, clockValues.length - 1)],
  startedAt: 0
});
clockGame.trySwap([2, 3], [2, 2]);
clockIndex = 1;
clockGame.trySwap([0, 0], [0, 2]);
clockIndex = 2;
clockGame.trySwap([0, 0], [-1, 0]);
const timestamps = clockGame.frames.map((f) => f.timestamp_ms);
assert(timestamps[0] === 500, '首帧时间戳应为 500');
assert(timestamps[1] === 501, '时钟回退时时间戳应 +1 保持严格递增');
assert(timestamps[2] === 600, '时钟前进后应取真实时间');
for (let i = 1; i < timestamps.length; i++) {
  assert(timestamps[i] > timestamps[i - 1], 'timestamp_ms 应严格递增');
}

console.log(
  JSON.stringify({
    ok: true,
    version: G.VERSION,
    cascade: {
      score_delta: cascade.score_delta,
      combo: cascade.combo,
      steps: cascade.result.cascade_steps,
      cleared: cascade.result.cleared,
      moves_left: cascadeGame.movesLeft
    },
    invalid_reasons: [obstacleSwap.reason, nonAdjacent.reason, outOfBounds.reason, noMatch.reason],
    levels: levelResults,
    loss: { status: lossGame.status, turns: lossTurns, moves_left: lossGame.movesLeft, score: lossGame.score },
    timestamps: timestamps
  })
);
