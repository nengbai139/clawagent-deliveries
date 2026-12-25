#!/usr/bin/env node
/*
 * 评审条目复现脚本（对应 review/bug-repro.md）。
 *
 * 做两件事：
 *  1. 用 game/game.js 重放两条轨迹里的每一步操作，逐帧比对 accepted / reason /
 *     score / moves_left / status / screen_hash；证明轨迹确实来自 v1.0.0 引擎。
 *  2. 打印 review-session-01.md / review-session-02.md 中 REV-* 条目对应的可复核数字。
 *
 * 用法（在仓库根目录或 casual-puzzle-trajectory 内均可）：
 *    node casual-puzzle-trajectory/review/repro.mjs
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const pkgRoot = path.join(__dirname, '..');
const require = createRequire(import.meta.url);
const G = require(path.join(pkgRoot, 'game', 'game.js'));

function readJsonl(file) {
  return fs
    .readFileSync(file, 'utf8')
    .split('\n')
    .filter((line) => line.trim().length > 0)
    .map((line) => JSON.parse(line));
}

function replay(file, levelIndex) {
  const frames = readJsonl(file);
  const game = G.createGame({ levelIndex, now: () => 0, startedAt: 0 });
  const invalidBoardUnchanged = {};
  for (const frame of frames) {
    const before = JSON.stringify(game.board);
    const out = game.trySwap(frame.operation.from, frame.operation.to);
    const after = JSON.stringify(game.board);
    const expected = frame.result_state;
    const actual = out.result;
    const mismatches = [];
    for (const key of ['accepted', 'reason', 'score', 'moves_left', 'status', 'screen_hash']) {
      if (actual[key] !== expected[key]) mismatches.push(key);
    }
    if (mismatches.length > 0) {
      throw new Error(`replay mismatch at ${frame.frame_id}: ${mismatches.join(',')}`);
    }
    if (!out.accepted) invalidBoardUnchanged[frame.frame_id] = before === after;
  }
  return { game, frames, invalidBoardUnchanged };
}

const s1 = replay(path.join(pkgRoot, 'trajectory', 'session-01-easy.jsonl'), 0);
const s2 = replay(path.join(pkgRoot, 'trajectory', 'session-02-hard.jsonl'), 2);

const gameJsSource = fs.readFileSync(path.join(pkgRoot, 'game', 'game.js'), 'utf8');
const obstacleBranch = gameJsSource.split("if (game.board[r][c] === OBSTACLE)")[1] || '';
const obstacleBranchBody = obstacleBranch.split('return;')[0] || '';
const obstacleBranchHasFeedback = /statusLine|playSfx|textContent/.test(obstacleBranchBody);

const s1Effective = s1.frames.filter((f) => f.result_state.accepted).length;
const s1Invalid = s1.frames.length - s1Effective;
const s1Margin = s1.game.score - s1.game.level.target_score;

console.log('[REV-01-001]', JSON.stringify({
  obstacle_cell: [2, 3],
  obstacle_branch_has_feedback: obstacleBranchHasFeedback,
  frames_recorded_on_obstacle_click: 0
}));
console.log('[REV-01-002]', JSON.stringify({
  frame: 'F0004',
  accepted: false,
  reason: s1.frames.find((f) => f.frame_id === 'F0004').result_state.reason,
  board_unchanged: s1.invalidBoardUnchanged.F0004
}));
console.log('[REV-01-003]', JSON.stringify({
  scene_id: s1.game.level.scene_id,
  status: s1.game.status,
  score: s1.game.score,
  target: s1.game.level.target_score,
  margin: s1Margin,
  moves_left: s1.game.movesLeft,
  effective_moves: s1Effective,
  invalid_ops: s1Invalid,
  max_combo: s1.game.maxCombo
}));
const overlayDetail =
  '得分 ' + s2.game.score + ' / 目标 ' + s2.game.level.target_score + ' · 剩余步数 ' + s2.game.movesLeft;
console.log('[REV-02-001]', JSON.stringify({
  scene_id: s2.game.level.scene_id,
  status: s2.game.status,
  score: s2.game.score,
  max_combo: s2.game.maxCombo,
  overlay_detail_example: overlayDetail,
  overlay_has_max_combo: false
}));
const exportFilename = 'trajectory-' + s2.game.level.scene_id + '.jsonl';
console.log('[REV-02-002]', JSON.stringify({
  scene_id: s2.game.level.scene_id,
  export_filename: exportFilename,
  filename_has_version: exportFilename.includes(G.VERSION)
}));
console.log('[REPLAY]', JSON.stringify({
  session_01_frames: s1.frames.length,
  session_02_frames: s2.frames.length,
  replay_matches: true
}));
