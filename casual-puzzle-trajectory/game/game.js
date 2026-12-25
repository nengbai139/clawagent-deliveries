/*
 * 休闲小品 · 三消游戏核心（v1.0.0）
 *
 * 纯前端、零外部依赖；同一份逻辑既可在浏览器运行，也可在 Node 中被录制脚本
 * 与测试直接调用（UMD）。
 *
 * 规则：
 *  - 8x8 棋盘，6 种图块，-1 为固定障碍格（不可交换、不参与消除/下落）。
 *  - 交换相邻两格；若不产生三连则回弹且不扣步数（记为一次无效操作）。
 *  - 产生三连后消除、上方图块下落、顶部补新块，循环直到无三连（连击 cascade）。
 *  - 连击倍率 = 1 + 0.5 * (连击数 - 1)，单格基础分 10。
 *  - 步数归零未达标判负；达到目标分判胜。
 *  - 每次操作调用 recordFrame(operation, resultState)，写入五字段：
 *    frame_id, timestamp_ms, operation, result_state, scene_id。
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('./levels.js'));
  } else {
    root.PuzzleTrajectoryGame = factory(root.PuzzleTrajectoryLevels);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (LevelModule) {
  'use strict';

  var VERSION = 'v1.0.0';
  var LEVELS = (LevelModule && LevelModule.LEVELS) || [];
  var ROWS = 8;
  var COLS = 8;
  var TILE_TYPES = 6;
  var OBSTACLE = -1;
  var EMPTY = -2;
  var BASE_POINTS_PER_TILE = 10;
  var COMBO_STEP = 0.5;

  var TILE_ASSETS = [
    'assets/tile-amber.svg',
    'assets/tile-coral.svg',
    'assets/tile-jade.svg',
    'assets/tile-sky.svg',
    'assets/tile-violet.svg',
    'assets/tile-sand.svg'
  ];
  var OBSTACLE_ASSET = 'assets/obstacle-crate.svg';
  var BACKDROP_ASSET = 'assets/backdrop.svg';

  // ------------------------------------------------------------------ 随机数
  function mulberry32(seed) {
    var a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function randomInt(rng, n) {
    return Math.floor(rng() * n);
  }

  // ------------------------------------------------------------------ 棋盘工具
  function cloneBoard(board) {
    return board.map(function (row) {
      return row.slice();
    });
  }

  function inBounds(r, c) {
    return Number.isInteger(r) && Number.isInteger(c) && r >= 0 && r < ROWS && c >= 0 && c < COLS;
  }

  function isAdjacent(r1, c1, r2, c2) {
    return Math.abs(r1 - r2) + Math.abs(c1 - c2) === 1;
  }

  function obstacleSet(level) {
    var map = {};
    (level.obstacles || []).forEach(function (pair) {
      map[pair[0] + ',' + pair[1]] = true;
    });
    return map;
  }

  /** 找出棋盘上所有横向或纵向连续 >=3 的图块（去重，按行列排序）。 */
  function findMatches(board) {
    var seen = {};
    var out = [];

    function add(r, c) {
      var key = r + ',' + c;
      if (!seen[key]) {
        seen[key] = true;
        out.push([r, c]);
      }
    }

    for (var r = 0; r < ROWS; r++) {
      var c = 0;
      while (c < COLS) {
        var value = board[r][c];
        if (value < 0) {
          c += 1;
          continue;
        }
        var end = c + 1;
        while (end < COLS && board[r][end] === value) end += 1;
        if (end - c >= 3) {
          for (var k = c; k < end; k++) add(r, k);
        }
        c = end;
      }
    }

    for (var col = 0; col < COLS; col++) {
      var row = 0;
      while (row < ROWS) {
        var v = board[row][col];
        if (v < 0) {
          row += 1;
          continue;
        }
        var bottom = row + 1;
        while (bottom < ROWS && board[bottom][col] === v) bottom += 1;
        if (bottom - row >= 3) {
          for (var m = row; m < bottom; m++) add(m, col);
        }
        row = bottom;
      }
    }

    out.sort(function (a, b) {
      return a[0] - b[0] || a[1] - b[1];
    });
    return out;
  }

  function wouldMatchAt(board, r, c, value) {
    if (c >= 2 && board[r][c - 1] === value && board[r][c - 2] === value) return true;
    if (r >= 2 && board[r - 1][c] === value && board[r - 2][c] === value) return true;
    return false;
  }

  function generateBoard(level, rng) {
    var blocked = obstacleSet(level);
    var board;
    var attempts = 0;
    do {
      board = [];
      for (var r = 0; r < ROWS; r++) {
        board.push([]);
        for (var c = 0; c < COLS; c++) {
          board[r].push(blocked[r + ',' + c] ? OBSTACLE : 0);
        }
      }
      for (var rr = 0; rr < ROWS; rr++) {
        for (var cc = 0; cc < COLS; cc++) {
          if (board[rr][cc] === OBSTACLE) continue;
          var value;
          do {
            value = randomInt(rng, TILE_TYPES);
          } while (wouldMatchAt(board, rr, cc, value));
          board[rr][cc] = value;
        }
      }
      attempts += 1;
    } while (findMatches(board).length > 0 || findValidMoves(board).length === 0);
    // 极端情况（理论几乎不可能）保护：最多重试 500 次，超出后返回当前盘面。
    if (attempts > 500) return board;
    return board;
  }

  function dropAndRefill(board, rng) {
    for (var c = 0; c < COLS; c++) {
      var tiles = [];
      for (var r = ROWS - 1; r >= 0; r--) {
        if (board[r][c] >= 0) tiles.push(board[r][c]);
      }
      var index = 0;
      for (var rr = ROWS - 1; rr >= 0; rr--) {
        if (board[rr][c] === OBSTACLE) continue;
        if (index < tiles.length) {
          board[rr][c] = tiles[index];
          index += 1;
        } else {
          board[rr][c] = randomInt(rng, TILE_TYPES);
        }
      }
    }
  }

  /** 返回所有能直接形成三连的交换（用于提示、录制策略；按行列序稳定输出）。 */
  function findValidMoves(board) {
    var moves = [];
    for (var r = 0; r < ROWS; r++) {
      for (var c = 0; c < COLS; c++) {
        if (board[r][c] < 0) continue;
        var neighbors = [
          [r, c + 1],
          [r + 1, c]
        ];
        for (var i = 0; i < neighbors.length; i++) {
          var nr = neighbors[i][0];
          var nc = neighbors[i][1];
          if (!inBounds(nr, nc) || board[nr][nc] < 0) continue;
          var temp = cloneBoard(board);
          var swap = temp[r][c];
          temp[r][c] = temp[nr][nc];
          temp[nr][nc] = swap;
          var matched = findMatches(temp);
          if (matched.length > 0) {
            moves.push({
              from: [r, c],
              to: [nr, nc],
              matched: matched.length,
              matched_cells: matched
            });
          }
        }
      }
    }
    return moves;
  }

  function shuffleValues(values, rng) {
    var arr = values.slice();
    for (var i = arr.length - 1; i > 0; i--) {
      var j = randomInt(rng, i + 1);
      var tmp = arr[i];
      arr[i] = arr[j];
      arr[j] = tmp;
    }
    return arr;
  }

  /** 死局时重排现有图块（保持图块数量），直到无三连且有可行步。 */
  function reshuffleBoard(board, rng) {
    var positions = [];
    var values = [];
    for (var r = 0; r < ROWS; r++) {
      for (var c = 0; c < COLS; c++) {
        if (board[r][c] >= 0) {
          positions.push([r, c]);
          values.push(board[r][c]);
        }
      }
    }
    for (var attempt = 0; attempt < 300; attempt++) {
      var shuffled = shuffleValues(values, rng);
      for (var i = 0; i < positions.length; i++) {
        board[positions[i][0]][positions[i][1]] = shuffled[i];
      }
      if (findMatches(board).length === 0 && findValidMoves(board).length > 0) return true;
    }
    return false;
  }

  /** 结算一次交换触发的全部连击。 */
  function resolveCascades(board, rng) {
    var steps = [];
    var allMatched = [];
    var delta = 0;
    var combo = 0;
    while (true) {
      var matched = findMatches(board);
      if (matched.length === 0) break;
      combo += 1;
      var multiplier = 1 + COMBO_STEP * (combo - 1);
      var points = Math.round(matched.length * BASE_POINTS_PER_TILE * multiplier);
      delta += points;
      for (var i = 0; i < matched.length; i++) {
        board[matched[i][0]][matched[i][1]] = EMPTY;
      }
      dropAndRefill(board, rng);
      steps.push({
        combo: combo,
        cleared: matched.length,
        multiplier: multiplier,
        points: points
      });
      for (var j = 0; j < matched.length; j++) allMatched.push(matched[j]);
    }
    return { delta: delta, matchedCells: allMatched, steps: steps, combo: combo };
  }

  /** 渲染快照哈希：FNV-1a 32-bit，输入 = 盘面|分数|剩余步数|状态。 */
  function screenHash(board, score, movesLeft, status) {
    var text =
      board
        .map(function (row) {
          return row.join(',');
        })
        .join(';') +
      '|' +
      score +
      '|' +
      movesLeft +
      '|' +
      status;
    var h = 0x811c9dc5;
    for (var i = 0; i < text.length; i++) {
      h = Math.imul(h ^ text.charCodeAt(i), 0x01000193) >>> 0;
    }
    return ('00000000' + h.toString(16)).slice(-8);
  }

  // ------------------------------------------------------------------ Game
  function Game(options) {
    options = options || {};
    var levels = options.levels || LEVELS;
    var levelIndex = options.levelIndex || 0;
    if (!levels[levelIndex]) {
      throw new Error('unknown level index: ' + levelIndex);
    }
    this.levels = levels;
    this.levelIndex = levelIndex;
    this.level = levels[levelIndex];
    this.seed = (options.seed != null ? options.seed : this.level.seed) >>> 0;
    this.rng = mulberry32(this.seed);
    this.board = generateBoard(this.level, this.rng);
    this.score = 0;
    this.movesLeft = this.level.move_limit;
    this.maxCombo = 0;
    this.turn = 0;
    this.status = 'playing';
    this.frames = [];
    this.lastCombo = 0;
    this.reshuffleCount = 0;
    this.autoReshuffle = options.autoReshuffle !== false;
    this.onFrame = typeof options.onFrame === 'function' ? options.onFrame : null;
    this.now =
      typeof options.now === 'function'
        ? options.now
        : function () {
            return Date.now();
          };
    this.startedAt = options.startedAt != null ? options.startedAt : this.now();
    this.lastTimestamp = -1;
  }

  Game.prototype.getState = function () {
    return {
      version: VERSION,
      level_id: this.level.id,
      scene_id: this.level.scene_id,
      level_name: this.level.name,
      difficulty: this.level.difficulty,
      board: cloneBoard(this.board),
      score: this.score,
      target_score: this.level.target_score,
      moves_left: this.movesLeft,
      max_combo: this.maxCombo,
      status: this.status,
      turn: this.turn
    };
  };

  Game.prototype.recordFrame = function (operation, resultState) {
    var raw = Math.round(this.now() - this.startedAt);
    var ts = raw < 0 ? 0 : raw;
    if (ts <= this.lastTimestamp) ts = this.lastTimestamp + 1;
    this.lastTimestamp = ts;
    var frame = {
      frame_id: 'F' + String(this.frames.length + 1).padStart(4, '0'),
      timestamp_ms: ts,
      operation: operation,
      result_state: resultState,
      scene_id: this.level.scene_id
    };
    this.frames.push(frame);
    if (this.onFrame) this.onFrame(frame);
    return frame;
  };

  Game.prototype._resultState = function (accepted, reason, delta, matchedCells, steps, combo, reshuffled) {
    return {
      accepted: accepted,
      reason: reason || null,
      level_id: this.level.id,
      moves_left: this.movesLeft,
      score: this.score,
      score_delta: delta,
      target_score: this.level.target_score,
      combo: combo,
      max_combo: this.maxCombo,
      cleared: matchedCells.length,
      matched_cells: matchedCells,
      cascade_steps: steps,
      reshuffled: Boolean(reshuffled),
      status: this.status,
      board: cloneBoard(this.board),
      screen_hash: screenHash(this.board, this.score, this.movesLeft, this.status)
    };
  };

  Game.prototype.trySwap = function (from, to) {
    var f = [from[0], from[1]];
    var t = [to[0], to[1]];
    var operation = { type: 'swap', from: f, to: t };
    var reason = null;

    if (this.status !== 'playing') {
      reason = 'game_over';
    } else if (!inBounds(f[0], f[1]) || !inBounds(t[0], t[1])) {
      reason = 'out_of_bounds';
    } else if (this.board[f[0]][f[1]] < 0 || this.board[t[0]][t[1]] < 0) {
      reason = 'obstacle';
    } else if (!isAdjacent(f[0], f[1], t[0], t[1])) {
      reason = 'not_adjacent';
    }

    if (reason) {
      var invalidState = this._resultState(false, reason, 0, [], [], 0, false);
      var invalidFrame = this.recordFrame(operation, invalidState);
      return {
        accepted: false,
        reason: reason,
        score_delta: 0,
        combo: 0,
        status: this.status,
        frame: invalidFrame,
        result: invalidState
      };
    }

    var first = this.board[f[0]][f[1]];
    this.board[f[0]][f[1]] = this.board[t[0]][t[1]];
    this.board[t[0]][t[1]] = first;

    if (findMatches(this.board).length === 0) {
      var back = this.board[f[0]][f[1]];
      this.board[f[0]][f[1]] = this.board[t[0]][t[1]];
      this.board[t[0]][t[1]] = back;
      var noMatchState = this._resultState(false, 'no_match', 0, [], [], 0, false);
      var noMatchFrame = this.recordFrame(operation, noMatchState);
      return {
        accepted: false,
        reason: 'no_match',
        score_delta: 0,
        combo: 0,
        status: this.status,
        frame: noMatchFrame,
        result: noMatchState
      };
    }

    this.movesLeft -= 1;
    this.turn += 1;
    var cascade = resolveCascades(this.board, this.rng);
    this.score += cascade.delta;
    this.lastCombo = cascade.combo;
    if (cascade.combo > this.maxCombo) this.maxCombo = cascade.combo;

    var reshuffled = false;
    if (
      this.score < this.level.target_score &&
      this.movesLeft > 0 &&
      this.autoReshuffle &&
      findValidMoves(this.board).length === 0
    ) {
      reshuffled = reshuffleBoard(this.board, this.rng);
      if (reshuffled) this.reshuffleCount += 1;
    }

    if (this.score >= this.level.target_score) {
      this.status = 'won';
    } else if (this.movesLeft <= 0) {
      this.status = 'lost';
    }

    var state = this._resultState(true, null, cascade.delta, cascade.matchedCells, cascade.steps, cascade.combo, reshuffled);
    var frame = this.recordFrame(operation, state);
    return {
      accepted: true,
      reason: null,
      score_delta: cascade.delta,
      combo: cascade.combo,
      status: this.status,
      frame: frame,
      result: state
    };
  };

  Game.prototype.exportJsonl = function () {
    return this.frames
      .map(function (frame) {
        return JSON.stringify(frame);
      })
      .join('\n') + (this.frames.length ? '\n' : '');
  };

  function createGame(options) {
    return new Game(options);
  }

  // ------------------------------------------------------------------ 浏览器控制器
  function initBrowser() {
    if (typeof document === 'undefined') return null;
    var canvas = document.getElementById('board-canvas');
    if (!canvas || !canvas.getContext) return null;
    var ctx = canvas.getContext('2d');

    var ui = {
      levelSelect: document.getElementById('level-select'),
      restartBtn: document.getElementById('restart-btn'),
      exportBtn: document.getElementById('export-btn'),
      score: document.getElementById('score-value'),
      moves: document.getElementById('moves-value'),
      target: document.getElementById('target-value'),
      combo: document.getElementById('combo-value'),
      scene: document.getElementById('scene-value'),
      version: document.getElementById('version-value'),
      statusLine: document.getElementById('status-line'),
      frameCount: document.getElementById('frame-count'),
      overlay: document.getElementById('overlay'),
      overlayTitle: document.getElementById('overlay-title'),
      overlayDetail: document.getElementById('overlay-detail'),
      overlayRestartBtn: document.getElementById('overlay-restart-btn')
    };

    var images = {};
    var game = null;
    var selected = null;
    var CELL = canvas.width / COLS;
    var lastOverlayStatus = 'playing';

    function loadImages(done) {
      var paths = TILE_ASSETS.concat([OBSTACLE_ASSET, BACKDROP_ASSET]);
      var loaded = 0;
      paths.forEach(function (path) {
        var img = new Image();
        img.onload = function () {
          loaded += 1;
          if (loaded === paths.length && done) done();
        };
        img.onerror = function () {
          loaded += 1;
          if (loaded === paths.length && done) done();
        };
        img.src = path;
        images[path] = img;
      });
    }

    function playSfx(name) {
      try {
        var audio = new Audio('assets/' + name + '.wav');
        audio.volume = 0.35;
        var promise = audio.play();
        if (promise && typeof promise.catch === 'function') promise.catch(function () {});
      } catch (err) {
        /* 音频不可用时静默降级，不影响游戏 */
      }
    }

    function updateHud() {
      if (!game) return;
      var state = game.getState();
      if (ui.score) ui.score.textContent = String(state.score);
      if (ui.moves) ui.moves.textContent = String(state.moves_left);
      if (ui.target) ui.target.textContent = String(state.target_score);
      if (ui.combo) ui.combo.textContent = String(state.max_combo);
      if (ui.scene) ui.scene.textContent = state.scene_id;
      if (ui.version) ui.version.textContent = VERSION;
      if (ui.frameCount) ui.frameCount.textContent = String(game.frames.length);
      if (ui.statusLine) {
        if (state.status === 'playing') {
          ui.statusLine.textContent = '进行中 · ' + state.level_name;
        } else if (state.status === 'won') {
          ui.statusLine.textContent = '过关 · ' + state.level_name;
        } else {
          ui.statusLine.textContent = '步数用尽 · ' + state.level_name;
        }
      }
      if (state.status !== lastOverlayStatus) {
        lastOverlayStatus = state.status;
        if (state.status === 'playing') {
          if (ui.overlay) ui.overlay.hidden = true;
        } else if (ui.overlay) {
          ui.overlay.hidden = false;
          if (ui.overlayTitle) ui.overlayTitle.textContent = state.status === 'won' ? '过关！' : '步数用尽';
          if (ui.overlayDetail) {
            ui.overlayDetail.textContent =
              '得分 ' + state.score + ' / 目标 ' + state.target_score + ' · 剩余步数 ' + state.moves_left;
          }
        }
      }
    }

    function drawBoard() {
      if (!game) return;
      var state = game.getState();
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      var backdrop = images[BACKDROP_ASSET];
      if (backdrop && backdrop.complete && backdrop.naturalWidth > 0) {
        ctx.drawImage(backdrop, 0, 0, canvas.width, canvas.height);
      } else {
        ctx.fillStyle = '#141a29';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
      }
      for (var r = 0; r < ROWS; r++) {
        for (var c = 0; c < COLS; c++) {
          var x = c * CELL;
          var y = r * CELL;
          var value = state.board[r][c];
          var asset = value === OBSTACLE ? OBSTACLE_ASSET : TILE_ASSETS[value];
          var img = asset ? images[asset] : null;
          if (img && img.complete && img.naturalWidth > 0) {
            ctx.drawImage(img, x + 2, y + 2, CELL - 4, CELL - 4);
          } else {
            ctx.fillStyle = value === OBSTACLE ? '#5b4a3a' : '#3b4a6b';
            ctx.fillRect(x + 2, y + 2, CELL - 4, CELL - 4);
            ctx.fillStyle = '#ffffff';
            ctx.font = '20px sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(value === OBSTACLE ? '#' : String(value + 1), x + CELL / 2, y + CELL / 2);
          }
          if (selected && selected[0] === r && selected[1] === c) {
            ctx.strokeStyle = '#ffd166';
            ctx.lineWidth = 4;
            ctx.strokeRect(x + 3, y + 3, CELL - 6, CELL - 6);
          }
        }
      }
    }

    function refresh() {
      drawBoard();
      updateHud();
    }

    function startLevel(levelIndex) {
      selected = null;
      lastOverlayStatus = 'playing';
      if (ui.overlay) ui.overlay.hidden = true;
      game = createGame({
        levelIndex: levelIndex,
        onFrame: function () {
          updateHud();
        }
      });
      if (ui.levelSelect) ui.levelSelect.value = String(levelIndex);
      refresh();
    }

    function cellFromEvent(evt) {
      var rect = canvas.getBoundingClientRect();
      var x = ((evt.clientX - rect.left) / rect.width) * canvas.width;
      var y = ((evt.clientY - rect.top) / rect.height) * canvas.height;
      var c = Math.floor(x / CELL);
      var r = Math.floor(y / CELL);
      if (!inBounds(r, c)) return null;
      return [r, c];
    }

    function handleClick(evt) {
      if (!game || game.status !== 'playing') return;
      var cell = cellFromEvent(evt);
      if (!cell) return;
      var r = cell[0];
      var c = cell[1];
      if (game.board[r][c] === OBSTACLE) {
        // v1.0.0 现状：点击障碍格只清空选中态，不给出文字提示（见 review/bug-repro.md REV-01-002）。
        selected = null;
        refresh();
        return;
      }
      if (!selected) {
        selected = [r, c];
        refresh();
        return;
      }
      if (selected[0] === r && selected[1] === c) {
        selected = null;
        refresh();
        return;
      }
      if (!isAdjacent(selected[0], selected[1], r, c)) {
        selected = [r, c];
        refresh();
        return;
      }
      var from = selected;
      selected = null;
      var outcome = game.trySwap(from, [r, c]);
      if (outcome.accepted) {
        playSfx(outcome.combo > 1 ? 'sfx-cascade' : 'sfx-match');
        if (outcome.status === 'won') playSfx('sfx-win');
      } else {
        playSfx('sfx-swap');
      }
      refresh();
    }

    function exportTrajectory() {
      if (!game) return;
      var blob = new Blob([game.exportJsonl()], { type: 'application/x-ndjson;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var link = document.createElement('a');
      link.href = url;
      link.download = 'trajectory-' + game.level.scene_id + '.jsonl';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    }

    if (ui.levelSelect) {
      ui.levelSelect.innerHTML = '';
      LEVELS.forEach(function (level, index) {
        var option = document.createElement('option');
        option.value = String(index);
        option.textContent = level.scene_id + ' · ' + level.name + '（' + level.move_limit + ' 步 / 目标 ' + level.target_score + '）';
        ui.levelSelect.appendChild(option);
      });
      ui.levelSelect.addEventListener('change', function () {
        startLevel(Number(ui.levelSelect.value) || 0);
      });
    }
    if (ui.restartBtn) {
      ui.restartBtn.addEventListener('click', function () {
        startLevel(game ? game.levelIndex : 0);
      });
    }
    if (ui.overlayRestartBtn) {
      ui.overlayRestartBtn.addEventListener('click', function () {
        startLevel(game ? game.levelIndex : 0);
      });
    }
    if (ui.exportBtn) ui.exportBtn.addEventListener('click', exportTrajectory);
    canvas.addEventListener('click', handleClick);

    loadImages(function () {
      refresh();
    });
    startLevel(0);
    return { game: function () { return game; }, startLevel: startLevel };
  }

  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', initBrowser);
    } else {
      initBrowser();
    }
  }

  return {
    VERSION: VERSION,
    LEVELS: LEVELS,
    ROWS: ROWS,
    COLS: COLS,
    TILE_TYPES: TILE_TYPES,
    OBSTACLE: OBSTACLE,
    BASE_POINTS_PER_TILE: BASE_POINTS_PER_TILE,
    COMBO_STEP: COMBO_STEP,
    TILE_ASSETS: TILE_ASSETS,
    OBSTACLE_ASSET: OBSTACLE_ASSET,
    BACKDROP_ASSET: BACKDROP_ASSET,
    createGame: createGame,
    Game: Game,
    findMatches: findMatches,
    findValidMoves: findValidMoves,
    screenHash: screenHash,
    initBrowser: initBrowser
  };
});
