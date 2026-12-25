#!/usr/bin/env node
/*
 * 用真实游戏引擎录制 2 条游玩轨迹（JSONL）。
 *
 * 说明：
 *  - 直接复用 game/game.js 的规则与 recordFrame，不手工拼轨迹字段。
 *  - 确定性策略（script-greedy-v1）：每一步在 findValidMoves() 里选
 *    立即消除格数最多的交换（并列取行列序首个）；在指定步数前插入一次
 *    “相邻但无三连”的无效交换，用于体现操作错误率口径。
 *  - 时钟为确定性合成时钟（每帧递增 380–759ms），保证同一引擎版本逐字节可复现；
 *    浏览器实时对局使用 Date.now()，字段口径完全相同。
 *
 * 用法：
 *    node tools/record_trajectories.mjs                 # 写入 ../trajectory
 *    node tools/record_trajectories.mjs --out /tmp/x    # 写入指定目录
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const require = createRequire(import.meta.url);
const G = require(path.join(__dirname, '..', 'game', 'game.js'));

const SESSIONS = [
  {
    file: 'session-01-easy.jsonl',
    levelIndex: 0,
    invalidBeforeMoves: [4, 11],
    strategy: 'script-greedy-v1'
  },
  {
    file: 'session-02-hard.jsonl',
    levelIndex: 2,
    invalidBeforeMoves: [6],
    strategy: 'script-greedy-v1'
  }
];

function cloneBoard(board) {
  return board.map((row) => row.slice());
}

/** 找一对相邻且交换后不产生三连的格子（模拟 UI 里一次会回弹的交换）。 */
function findInvalidAdjacentPair(board) {
  for (let r = 0; r < G.ROWS; r++) {
    for (let c = 0; c < G.COLS; c++) {
      if (board[r][c] < 0) continue;
      for (const [nr, nc] of [
        [r, c + 1],
        [r + 1, c]
      ]) {
        if (nr >= G.ROWS || nc >= G.COLS || board[nr][nc] < 0) continue;
        const temp = cloneBoard(board);
        const swap = temp[r][c];
        temp[r][c] = temp[nr][nc];
        temp[nr][nc] = swap;
        if (G.findMatches(temp).length === 0) {
          return {
            from: [r, c],
            to: [nr, nc]
          };
        }
      }
    }
  }
  return null;
}

function bestMove(board) {
  const moves = G.findValidMoves(board);
  if (moves.length === 0) return null;
  moves.sort((a, b) => b.matched - a.matched);
  return moves[0];
}

function recordSession(spec) {
  let clock = 0;
  let stepIndex = 0;
  const game = G.createGame({
    levelIndex: spec.levelIndex,
    now: () => clock,
    startedAt: 0
  });
  const tick = () => {
    stepIndex += 1;
    clock += 380 + ((stepIndex * 137) % 380);
    return clock;
  };

  const invalidQueue = spec.invalidBeforeMoves.slice();
  let moveNumber = 0;

  while (game.status === 'playing') {
    const shouldTryInvalid = invalidQueue.length > 0 && moveNumber + 1 === invalidQueue[0];
    if (shouldTryInvalid) {
      invalidQueue.shift();
      const pair = findInvalidAdjacentPair(game.board);
      if (pair) {
        tick();
        game.trySwap(pair.from, pair.to);
        continue;
      }
    }
    const move = bestMove(game.board);
    if (!move) break;
    moveNumber += 1;
    tick();
    game.trySwap(move.from, move.to);
  }

  return { game, jsonl: game.exportJsonl() };
}

function parseOutArg(argv) {
  const index = argv.indexOf('--out');
  if (index >= 0 && argv[index + 1]) return path.resolve(argv[index + 1]);
  return path.join(__dirname, '..', 'trajectory');
}

function main() {
  const outDir = parseOutArg(process.argv.slice(2));
  fs.mkdirSync(outDir, { recursive: true });
  for (const spec of SESSIONS) {
    const { game, jsonl } = recordSession(spec);
    const target = path.join(outDir, spec.file);
    fs.writeFileSync(target, jsonl, 'utf8');
    console.log(
      JSON.stringify({
        file: spec.file,
        scene_id: game.level.scene_id,
        level_id: game.level.id,
        status: game.status,
        score: game.score,
        target_score: game.level.target_score,
        moves_left: game.movesLeft,
        frames: game.frames.length,
        invalid_ops: game.frames.filter((f) => !f.result_state.accepted).length,
        max_combo: game.maxCombo,
        strategy: spec.strategy
      })
    );
  }
}

main();
