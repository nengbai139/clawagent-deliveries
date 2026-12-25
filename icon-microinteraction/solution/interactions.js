/* Icon microinteraction state machine · task #02703.
 * Pure ES2020, no dependencies. Loads in the browser and in Node (module.exports)
 * so the delivery tests can drive the real state machine with a fake clock.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.IconMicroInteractions = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  /* Single source of truth for every timing / quantitative threshold. */
  const CONFIG = Object.freeze({
    LONG_PRESS_MS: 450,
    BOUNCE_MS: 600,
    ERROR_MS: 800,
    CLICK_SCALE_MS: 220,
    HOVER_MS: 180,
    FRAME_SAMPLE_SIZE: 100,
    P95_THRESHOLD_MS: 1200,
    MEDIAN_THRESHOLD_MS: 600,
    ABNORMAL_FRAME_MS: 1200,
    MAX_ERROR_RATE: 0,
    ICON_IDS: Object.freeze(['bell', 'heart', 'star', 'send'])
  });

  const STATES = Object.freeze(['idle', 'hover', 'active', 'longpress', 'error']);

  function defaultNow() {
    if (typeof performance !== 'undefined' && typeof performance.now === 'function') {
      return performance.now();
    }
    return Date.now();
  }

  function defaultScheduler() {
    return {
      setTimeout: function (fn, ms) { return setTimeout(fn, ms); },
      clearTimeout: function (id) { clearTimeout(id); }
    };
  }

  function median(values) {
    const sorted = Array.from(values).sort(function (a, b) { return a - b; });
    const n = sorted.length;
    if (n === 0) return 0;
    const mid = Math.floor(n / 2);
    return n % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
  }

  /* P95 = the 95th value when ascending (0-based index ceil(0.95*n)-1).
   * For a 100-frame sample this is index 94, matching the rubric wording. */
  function p95(values) {
    const sorted = Array.from(values).sort(function (a, b) { return a - b; });
    const n = sorted.length;
    if (n === 0) return 0;
    const index = Math.min(n - 1, Math.max(0, Math.ceil(0.95 * n) - 1));
    return sorted[index];
  }

  function errorRate(abnormalFrames, totalFrames) {
    if (!totalFrames || totalFrames <= 0) return 0;
    return abnormalFrames / totalFrames;
  }

  function summarizeFrames(intervals, abnormalMs) {
    const list = Array.from(intervals || []);
    const threshold = typeof abnormalMs === 'number' ? abnormalMs : CONFIG.ABNORMAL_FRAME_MS;
    const abnormalFrames = list.filter(function (v) { return v > threshold; }).length;
    return {
      count: list.length,
      medianMs: median(list),
      p95Ms: p95(list),
      abnormalFrames: abnormalFrames,
      errorRate: errorRate(abnormalFrames, list.length),
      p95ThresholdMs: CONFIG.P95_THRESHOLD_MS,
      medianThresholdMs: CONFIG.MEDIAN_THRESHOLD_MS,
      maxErrorRate: CONFIG.MAX_ERROR_RATE
    };
  }

  class FrameProbe {
    constructor(options) {
      const opts = options || {};
      this.limit = opts.limit || CONFIG.FRAME_SAMPLE_SIZE;
      this.abnormalMs = opts.abnormalMs || CONFIG.ABNORMAL_FRAME_MS;
      this.intervals = [];
      this.last = null;
    }

    tick(now) {
      const t = typeof now === 'number' ? now : defaultNow();
      if (this.last !== null) {
        const delta = t - this.last;
        if (delta >= 0) {
          this.intervals.push(delta);
          if (this.intervals.length > this.limit) this.intervals.shift();
        }
      }
      this.last = t;
      return this;
    }

    reset() {
      this.intervals = [];
      this.last = null;
      return this;
    }

    summary() {
      return summarizeFrames(this.intervals, this.abnormalMs);
    }
  }

  class IconStateMachine {
    constructor(options) {
      const opts = options || {};
      this.id = opts.id || 'icon';
      this.cfg = Object.assign({}, CONFIG, opts.config || {});
      this.reducedMotion = Boolean(opts.reducedMotion);
      this.now = opts.now || defaultNow;
      this.scheduler = opts.scheduler || defaultScheduler();
      this.onChange = opts.onChange || function () {};
      this.onAction = opts.onAction || null;

      this.state = 'idle';
      this.selected = false;
      this.hovering = false;
      this.pressing = false;
      this.longPressTriggered = false;
      this.pressStart = null;
      this.timers = { longPress: null, bounce: null, settle: null, error: null };
      this.lastDurations = [];
      this.errorCount = 0;
      this.events = [];
    }

    _clearTimer(name) {
      const id = this.timers[name];
      if (id !== null && id !== undefined) this.scheduler.clearTimeout(id);
      this.timers[name] = null;
    }

    _clearAllTimers() {
      const names = Object.keys(this.timers);
      for (let i = 0; i < names.length; i += 1) this._clearTimer(names[i]);
    }

    _mark(name) {
      try {
        if (typeof performance !== 'undefined' && typeof performance.mark === 'function') {
          performance.mark(name);
        }
      } catch (_) { /* performance is optional */ }
    }

    _snapshot(reason, extra) {
      return Object.assign({
        id: this.id,
        state: this.state,
        selected: this.selected,
        reason: reason || '',
        at: this.now()
      }, extra || {});
    }

    _notify(reason, extra) {
      const snap = this._snapshot(reason, extra);
      try {
        this.onChange(snap);
      } catch (err) {
        if (this.state !== 'error') this._enterError(err);
      }
    }

    _setState(next, reason, extra) {
      if (STATES.indexOf(next) === -1) throw new Error('unknown state: ' + next);
      const previous = this.state;
      this.state = next;
      this._notify(reason, Object.assign({ previous: previous }, extra || {}));
    }

    _emit(type, detail) {
      const event = { type: type, at: this.now(), id: this.id, state: this.state, detail: detail || null };
      this.events.push(event);
      if (!this.onAction) return true;
      try {
        this.onAction(type, this._snapshot(type, detail), detail);
        return true;
      } catch (err) {
        this._enterError(err);
        return false;
      }
    }

    _enterError(err) {
      if (this.state === 'error') return;
      this._clearAllTimers();
      this.pressing = false;
      this.pressStart = null;
      this.longPressTriggered = false;
      this.errorCount += 1;
      this._mark('icon-micro:error:' + this.id);
      const message = err && err.message ? err.message : String(err);
      this._setState('error', 'action-error', { error: message });
      const wait = this.reducedMotion ? 0 : this.cfg.ERROR_MS;
      this.timers.error = this.scheduler.setTimeout(() => {
        this.timers.error = null;
        if (this.state !== 'error') return;
        this._settle('error-recovered');
      }, wait);
    }

    _settle(reason, extra) {
      if (this.pressing) {
        this._setState('active', reason, extra);
        return;
      }
      this._setState(this.hovering ? 'hover' : 'idle', reason, extra);
    }

    pointerEnter() {
      this.hovering = true;
      if (this.state === 'idle') this._setState('hover', 'pointerenter');
    }

    pointerLeave() {
      this.hovering = false;
      if (this.pressing && !this.longPressTriggered) {
        this._clearTimer('longPress');
        this.pressing = false;
        this.pressStart = null;
        this._emit('cancel', { cause: 'pointerleave' });
        if (this.state !== 'error') this._setState('idle', 'cancel-pointerleave');
        return;
      }
      if (this.pressing && this.longPressTriggered) {
        /* Released outside after long press: stop pressing, let bounce finish. */
        this.pressing = false;
      }
      if (this.state === 'hover') this._setState('idle', 'pointerleave');
    }

    pointerDown() {
      if (this.state === 'error' || this.pressing) return;
      this._clearTimer('settle');
      this._clearTimer('bounce');
      this.pressing = true;
      this.longPressTriggered = false;
      this.pressStart = this.now();
      this._setState('active', 'pointerdown');
      if (this.state === 'error') return;
      this.timers.longPress = this.scheduler.setTimeout(() => {
        this.timers.longPress = null;
        if (!this.pressing || this.longPressTriggered || this.state === 'error') return;
        this._startLongPress();
      }, this.cfg.LONG_PRESS_MS);
    }

    _startLongPress() {
      this.longPressTriggered = true;
      this._mark('icon-micro:longpress:' + this.id);
      this.selected = false;
      this._setState('longpress', 'longpress');
      if (this.state === 'error') return;
      if (!this._emit('longpress', { id: this.id })) return;
      if (!this._emit('reset', { id: this.id })) return;
      if (this.state === 'error') return;

      const bounceMs = this.reducedMotion ? 0 : this.cfg.BOUNCE_MS;
      this.timers.bounce = this.scheduler.setTimeout(() => {
        this.timers.bounce = null;
        if (this.state === 'error') return;
        const totalMs = this.now() - this.pressStart;
        this.lastDurations.push(totalMs);
        this._mark('icon-micro:bounce-end:' + this.id);
        this._emit('bounceEnd', { id: this.id, totalMs: totalMs });
        if (this.state === 'longpress') this._settle('bounce-end', { durationMs: totalMs });
      }, bounceMs);
    }

    pointerUp() {
      if (!this.pressing) return;
      const releaseAt = this.now();
      const heldMs = releaseAt - this.pressStart;
      this.pressing = false;
      this._clearTimer('longPress');

      if (this.longPressTriggered || heldMs >= this.cfg.LONG_PRESS_MS) {
        if (!this.longPressTriggered) this._startLongPress();
        if (this.state === 'error') return;
        /* Long press release must never emit click. Bounce timer settles state. */
        if (this.state === 'active') this._settle('longpress-release', { heldMs: heldMs });
        return;
      }

      if (!this._emit('click', { heldMs: heldMs })) return;
      this.selected = !this.selected;
      this._mark('icon-micro:click:' + this.id);
      this._setState('active', 'click', { heldMs: heldMs });
      if (this.state === 'error') return;

      const settleMs = this.reducedMotion ? 0 : this.cfg.CLICK_SCALE_MS;
      this.timers.settle = this.scheduler.setTimeout(() => {
        this.timers.settle = null;
        if (this.state === 'active' && !this.pressing) {
          this._settle('click-settle', { heldMs: heldMs });
        }
      }, settleMs);
    }

    cancel() {
      if (this.state === 'error') return;
      const active = this.pressing || this.state === 'longpress' || this.state === 'active';
      if (!active) return;
      this._clearTimer('longPress');
      this._clearTimer('bounce');
      this._clearTimer('settle');
      this.pressing = false;
      this.pressStart = null;
      this.longPressTriggered = false;
      this._emit('cancel', { cause: 'cancel' });
      if (this.state !== 'error') this._settle('cancel');
    }

    keyDown(key) {
      if (key === 'Escape' || key === 'Esc') {
        this.cancel();
        return;
      }
      if (key === 'Enter' || key === ' ' || key === 'Spacebar') {
        if (this.state === 'error' || this.pressing) return;
        this.hovering = true;
        this.pointerDown();
        this.pointerUp();
      }
    }

    forceError(err) {
      this._enterError(err || new Error('forced-error'));
    }

    getMetrics() {
      const last = this.lastDurations.length
        ? this.lastDurations[this.lastDurations.length - 1]
        : null;
      return {
        id: this.id,
        state: this.state,
        selected: this.selected,
        errorCount: this.errorCount,
        lastDurationMs: last,
        longPressTotalMs: this.reducedMotion
          ? this.cfg.LONG_PRESS_MS
          : this.cfg.LONG_PRESS_MS + this.cfg.BOUNCE_MS,
        reducedMotion: this.reducedMotion
      };
    }
  }

  function bootstrap() {
    if (typeof document === 'undefined') return null;
    const reducedQuery = typeof window !== 'undefined' && window.matchMedia
      ? window.matchMedia('(prefers-reduced-motion: reduce)')
      : null;
    let reduced = Boolean(reducedQuery && reducedQuery.matches);
    const rootEl = document.documentElement;
    if (rootEl) rootEl.setAttribute('data-reduced-motion', reduced ? 'true' : 'false');

    const stateReadout = document.getElementById('state-readout');
    const metricsReadout = document.getElementById('metrics-readout');
    const tiles = Array.prototype.slice.call(document.querySelectorAll('.icon-tile'));
    const controllers = new Map();

    function announce(message) {
      if (stateReadout) stateReadout.textContent = message;
    }

    function updateMetrics(machine) {
      if (!metricsReadout) return;
      const m = machine.getMetrics();
      const last = m.lastDurationMs === null ? '—' : Math.round(m.lastDurationMs) + 'ms';
      metricsReadout.textContent =
        '长按 ' + m.longPressTotalMs + 'ms · 最后回弹 ' + last +
        ' · 错误 ' + m.errorCount + ' · P95 ≤ ' + CONFIG.P95_THRESHOLD_MS + 'ms';
    }

    function createTile(tile) {
      const id = tile.getAttribute('data-icon-id');
      const label = tile.getAttribute('data-label') || id;
      const use = tile.querySelector('use');

      /* file:// cannot load external <use>; switch to the inline fallback symbol. */
      if (use && typeof location !== 'undefined' && location.protocol === 'file:') {
        const fallback = use.getAttribute('data-fallback-href');
        if (fallback) use.setAttribute('href', fallback);
      }

      const machine = new IconStateMachine({
        id: id,
        reducedMotion: reduced,
        onChange: function (snap) {
          tile.setAttribute('data-state', snap.state);
          tile.setAttribute('data-selected', String(snap.selected));
          tile.setAttribute('aria-pressed', String(snap.selected));
          if (snap.state === 'error') {
            announce(label + ' 动作失败，已进入错误态并自动恢复');
          } else if (snap.reason === 'longpress' || snap.reason === 'click') {
            announce(label + (snap.selected ? ' 已选中' : (snap.reason === 'longpress' ? ' 长按复位' : ' 已取消选中')));
          } else if (snap.state === 'hover') {
            announce(label + ' 悬停');
          } else if (snap.state === 'idle' && (snap.reason === 'pointerleave' || snap.reason === 'cancel-pointerleave')) {
            announce('就绪');
          }
          updateMetrics(machine);
        },
        onAction: function (type) {
          if (typeof window !== 'undefined' && window.__iconMicroForceError === id) {
            throw new Error('simulated failure on ' + id + ' (' + type + ')');
          }
          return type;
        }
      });

      tile.addEventListener('pointerenter', function () { machine.pointerEnter(); });
      tile.addEventListener('pointerleave', function () { machine.pointerLeave(); });
      tile.addEventListener('pointerdown', function (event) {
        if (event.pointerType === 'mouse' && event.button !== 0) return;
        machine.pointerDown();
      });
      tile.addEventListener('pointerup', function () { machine.pointerUp(); });
      tile.addEventListener('pointercancel', function () { machine.cancel(); });
      tile.addEventListener('contextmenu', function (event) { event.preventDefault(); });
      tile.addEventListener('focus', function () { machine.pointerEnter(); });
      tile.addEventListener('blur', function () { machine.pointerLeave(); });
      tile.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
          event.preventDefault();
          machine.cancel();
          return;
        }
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          if (!event.repeat) machine.keyDown(event.key);
        }
      });
      tile.addEventListener('click', function (event) { event.preventDefault(); });

      controllers.set(id, machine);
      updateMetrics(machine);
      return machine;
    }

    tiles.forEach(createTile);

    if (reducedQuery) {
      const onMotionChange = function (event) {
        reduced = Boolean(event.matches);
        if (rootEl) rootEl.setAttribute('data-reduced-motion', reduced ? 'true' : 'false');
        controllers.forEach(function (machine) {
          machine.reducedMotion = reduced;
          updateMetrics(machine);
        });
      };
      if (typeof reducedQuery.addEventListener === 'function') {
        reducedQuery.addEventListener('change', onMotionChange);
      } else if (typeof reducedQuery.addListener === 'function') {
        reducedQuery.addListener(onMotionChange);
      }
    }

    const api = {
      controllers: controllers,
      getController: function (id) { return controllers.get(id); },
      triggerError: function (id) {
        const machine = controllers.get(id);
        if (machine) machine.forceError(new Error('simulated failure on ' + id));
      },
      summarizeFrames: summarizeFrames,
      CONFIG: CONFIG,
      STATES: STATES
    };
    if (typeof window !== 'undefined') window.IconMicroApp = api;
    return api;
  }

  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', function () { bootstrap(); });
    } else {
      bootstrap();
    }
  }

  return {
    CONFIG: CONFIG,
    STATES: STATES,
    IconStateMachine: IconStateMachine,
    FrameProbe: FrameProbe,
    median: median,
    p95: p95,
    errorRate: errorRate,
    summarizeFrames: summarizeFrames,
    bootstrap: bootstrap
  };
});
