/*
 * 困难级关卡定义（v1.0.0）
 *
 * 3 个困难级关卡：步数上限逐关递减（18 / 15 / 12），目标分数逐关递增，
 * 初始障碍格坐标逐关增加。scene_id 与 trajectory/*.jsonl、review/*.md 精确对应。
 *
 * 浏览器：加载后挂到 window.PuzzleTrajectoryLevels
 * Node：require('./levels.js') -> { VERSION, LEVELS }
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.PuzzleTrajectoryLevels = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var VERSION = 'v1.0.0';

  var LEVELS = [
    {
      id: 'hard-01',
      scene_id: 'S-H01',
      name: '困难 1 · 暮色庭院',
      difficulty: 'hard',
      move_limit: 18,
      target_score: 900,
      obstacles: [[2, 3], [5, 4]],
      seed: 6014
    },
    {
      id: 'hard-02',
      scene_id: 'S-H02',
      name: '困难 2 · 霜降回廊',
      difficulty: 'hard',
      move_limit: 15,
      target_score: 1100,
      obstacles: [[1, 1], [3, 5], [6, 2]],
      seed: 6079
    },
    {
      id: 'hard-03',
      scene_id: 'S-H03',
      name: '困难 3 · 星垂高台',
      difficulty: 'hard',
      move_limit: 12,
      target_score: 1350,
      obstacles: [[0, 4], [2, 2], [4, 5], [6, 1]],
      seed: 7122
    }
  ];

  return { VERSION: VERSION, LEVELS: LEVELS };
});
