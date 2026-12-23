/* Prism Orbit 加载动画 · 订单 11620 / #02609
 * 原生 ES2020，无第三方依赖。纯函数（median / percentile / computeFrameStats）
 * 可在 Node 中通过 require 复用，DOM 初始化仅在浏览器中执行。
 */
(function (global) {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";

  const DEFAULT_CONFIG = Object.freeze({
    durationMs: 3200,        // 0% -> 100% 的加载时长
    statusDelayMs: 2000,     // 超过该时长切换为「仍在加载，请稍候…」
    frameSamples: 100,       // rAF 帧间隔采样数（P95 取升序第 95 位）
    frameThresholdMs: 50,    // 异常帧阈值：间隔 > 50ms 或非有限/负值
    loopCycles: 3,           // 循环时长取 3 次运行的中位数
    loopTimeoutMs: 7000,     // 等待 animationiteration 的超时兜底
    segmentRadius: 78,
    progressRadius: 60,
    segments: Object.freeze([
      { cls: "segment-1", color: "#38bdf8", start: 0, length: 163.36 },
      { cls: "segment-2", color: "#f59e0b", start: 185, length: 122.52 },
      { cls: "segment-3", color: "#a78bfa", start: 330, length: 122.52 }
    ])
  });

  const state = {
    elements: null,
    runtimeConfig: {},
    rafId: null,
    startTime: null,
    running: false,
    reducedMotion: false,
    motionQuery: null,
    statsToken: 0
  };

  /* ------------------------------ 配置读取 ------------------------------ */

  function positiveNumber(value, fallback) {
    const num = Number(value);
    return Number.isFinite(num) && num > 0 ? num : fallback;
  }

  function sanitizeConfig(raw) {
    const cfg = {};
    if (!raw || typeof raw !== "object") return cfg;
    const keys = ["durationMs", "statusDelayMs", "frameSamples", "frameThresholdMs", "loopCycles", "loopTimeoutMs"];
    for (const key of keys) {
      if (raw[key] !== undefined) {
        const fallback = DEFAULT_CONFIG[key];
        const num = positiveNumber(raw[key], fallback);
        cfg[key] = key === "frameSamples" || key === "loopCycles" ? Math.floor(num) : num;
      }
    }
    return cfg;
  }

  // URL 查询参数是运行时配置载体：?duration=1600&statusDelay=900&samples=120&threshold=60&loopCycles=3
  function readRuntimeConfig(search) {
    const query = new URLSearchParams(search || "");
    const alias = {
      duration: "durationMs",
      statusDelay: "statusDelayMs",
      samples: "frameSamples",
      threshold: "frameThresholdMs",
      loopCycles: "loopCycles"
    };
    const raw = {};
    for (const [param, key] of Object.entries(alias)) {
      if (query.has(param)) raw[key] = query.get(param);
    }
    return sanitizeConfig(raw);
  }

  function effectiveConfig(overrides) {
    return Object.assign({}, DEFAULT_CONFIG, state.runtimeConfig, sanitizeConfig(overrides || {}));
  }

  function configure(overrides) {
    state.runtimeConfig = Object.assign({}, state.runtimeConfig, sanitizeConfig(overrides));
    return effectiveConfig();
  }

  /* ------------------------------ 统计纯函数 ------------------------------ */

  function median(values) {
    const nums = (Array.isArray(values) ? values : [])
      .filter((v) => typeof v === "number" && Number.isFinite(v))
      .slice()
      .sort((a, b) => a - b);
    if (nums.length === 0) return 0;
    const mid = Math.floor(nums.length / 2);
    return nums.length % 2 === 1 ? nums[mid] : (nums[mid - 1] + nums[mid]) / 2;
  }

  // P95：升序排列后第 95 位（1-based；n=100 时取索引 94）
  function percentile(values, p) {
    const nums = (Array.isArray(values) ? values : [])
      .filter((v) => typeof v === "number" && Number.isFinite(v))
      .slice()
      .sort((a, b) => a - b);
    if (nums.length === 0) return 0;
    const clamped = Math.min(100, Math.max(0, Number(p) || 0));
    const rank = Math.ceil((clamped / 100) * nums.length);
    const index = Math.min(nums.length - 1, Math.max(0, rank - 1));
    return nums[index];
  }

  function computeFrameStats(frameIntervals, loopDurations, thresholdMs) {
    const frames = Array.isArray(frameIntervals) ? frameIntervals : [];
    const loops = (Array.isArray(loopDurations) ? loopDurations : []).filter(
      (v) => typeof v === "number" && Number.isFinite(v)
    );
    const threshold = positiveNumber(thresholdMs, DEFAULT_CONFIG.frameThresholdMs);
    let abnormalFrames = 0;
    for (const interval of frames) {
      const invalid =
        typeof interval !== "number" ||
        !Number.isFinite(interval) ||
        interval < 0 ||
        interval > threshold;
      if (invalid) abnormalFrames += 1;
    }
    const totalFrames = frames.length;
    return {
      medianLoopMs: median(loops),
      p95FrameMs: percentile(frames, 95),
      errorRate: totalFrames === 0 ? 0 : abnormalFrames / totalFrames,
      abnormalFrames,
      totalFrames,
      loopSamples: loops.length,
      thresholdMs: threshold
    };
  }

  /* ------------------------------ 浏览器采集 ------------------------------ */

  function measureCssLoopDurations(element, cycles, timeoutMs) {
    return new Promise((resolve) => {
      if (!element || typeof element.addEventListener !== "function") {
        resolve([]);
        return;
      }
      const durations = [];
      let lastElapsed = null;
      let settled = false;
      const timer = setTimeout(finish, positiveNumber(timeoutMs, DEFAULT_CONFIG.loopTimeoutMs));

      function finish() {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        element.removeEventListener("animationiteration", onIteration);
        resolve(durations.slice(0, cycles));
      }

      function onIteration(event) {
        if (event.animationName !== "spin") return;
        const elapsedMs =
          typeof event.elapsedTime === "number"
            ? event.elapsedTime * 1000
            : typeof global.performance !== "undefined"
              ? global.performance.now()
              : null;
        if (elapsedMs === null) return;
        if (lastElapsed !== null && elapsedMs > lastElapsed) {
          durations.push(elapsedMs - lastElapsed);
        }
        lastElapsed = elapsedMs;
        if (durations.length >= cycles) finish();
      }

      element.addEventListener("animationiteration", onIteration);
    });
  }

  function measureFrameIntervals(frames, rafImpl) {
    return new Promise((resolve) => {
      const intervals = [];
      let last = null;
      let remaining = Math.max(1, Math.floor(frames));
      function step(timestamp) {
        const now = typeof timestamp === "number" ? timestamp : global.performance.now();
        if (last !== null) intervals.push(now - last);
        last = now;
        remaining -= 1;
        if (remaining <= 0) {
          resolve(intervals);
          return;
        }
        rafImpl(step);
      }
      rafImpl(step);
    });
  }

  // 采集 100 帧间隔 + 3 次循环时长，并用同一口径计算指标
  function collectFrameStats(options) {
    const cfg = effectiveConfig(options);
    if (options && Array.isArray(options.frameIntervals)) {
      return Promise.resolve(
        computeFrameStats(
          options.frameIntervals,
          options.loopDurations || [],
          cfg.frameThresholdMs
        )
      );
    }
    const rafImpl =
      (options && typeof options.raf === "function" && options.raf) ||
      (typeof global.requestAnimationFrame === "function" ? global.requestAnimationFrame.bind(global) : null);
    if (!rafImpl) {
      return Promise.resolve(computeFrameStats([], [], cfg.frameThresholdMs));
    }
    const loopElement =
      (options && options.loopElement) ||
      (state.elements && state.elements.rotor) ||
      (typeof document !== "undefined" ? document.querySelector(".rotor") : null);
    const loopPromise = measureCssLoopDurations(loopElement, cfg.loopCycles, cfg.loopTimeoutMs);
    const framePromise = measureFrameIntervals(cfg.frameSamples, rafImpl);
    return Promise.all([framePromise, loopPromise]).then(([frames, loops]) =>
      computeFrameStats(frames, loops, cfg.frameThresholdMs)
    );
  }

  /* ------------------------------ DOM 与状态控制 ------------------------------ */

  function byId(id) {
    return typeof document !== "undefined" ? document.getElementById(id) : null;
  }

  function cacheElements() {
    return {
      overlay: byId("loading-overlay"),
      spinner: byId("spinner"),
      rotor: byId("rotor"),
      segments: byId("segments"),
      percent: byId("progress-percent"),
      caption: byId("progress-caption"),
      status: byId("status-text"),
      fill: byId("progress-fill"),
      replayBtn: byId("replay-btn"),
      motionBtn: byId("toggle-motion-btn"),
      metricLoop: byId("metric-loop"),
      metricP95: byId("metric-p95"),
      metricError: byId("metric-error")
    };
  }

  function createSvgCircle(attrs) {
    const circle = document.createElementNS(SVG_NS, "circle");
    for (const [key, value] of Object.entries(attrs)) {
      if (key === "style") {
        for (const [prop, val] of Object.entries(value)) circle.style.setProperty(prop, val);
      } else {
        circle.setAttribute(key, String(value));
      }
    }
    return circle;
  }

  function ensureGeometry() {
    const els = state.elements;
    if (!els || !els.rotor) return;
    const cfg = effectiveConfig();
    const circumference = 2 * Math.PI * cfg.segmentRadius;
    if (els.segments && !els.segments.querySelector(".segment")) {
      for (const seg of cfg.segments) {
        const circle = createSvgCircle({
          class: `segment ${seg.cls}`,
          cx: 100,
          cy: 100,
          r: cfg.segmentRadius,
          fill: "none",
          stroke: seg.color,
          "stroke-width": 14,
          "stroke-linecap": "round",
          "stroke-dasharray": `${seg.length} ${(circumference - seg.length).toFixed(2)}`,
          style: {
            "--dash-start": `${seg.start}px`,
            "--circumference": `${circumference.toFixed(2)}px`,
            "stroke-dashoffset": `${seg.start}px`
          }
        });
        els.segments.appendChild(circle);
      }
    }
    if (!byId("progress-ring")) {
      const progressCircumference = 2 * Math.PI * cfg.progressRadius;
      const ring = createSvgCircle({
        id: "progress-ring",
        cx: 100,
        cy: 100,
        r: cfg.progressRadius,
        fill: "none",
        "stroke-width": 4,
        "stroke-linecap": "round",
        "stroke-dasharray": progressCircumference.toFixed(2),
        "stroke-dashoffset": progressCircumference.toFixed(2)
      });
      (els.spinner || els.rotor).appendChild(ring);
    }
  }

  function formatPercent(value) {
    return `${Math.max(0, Math.min(100, Math.round(value)))}%`;
  }

  function updateProgress(progress) {
    const els = state.elements;
    if (!els) return;
    const cfg = effectiveConfig();
    const clamped = Math.max(0, Math.min(100, progress));
    if (els.percent) els.percent.textContent = formatPercent(clamped);
    if (els.fill) els.fill.style.width = `${clamped.toFixed(1)}%`;
    const ring = byId("progress-ring");
    if (ring) {
      const circumference = 2 * Math.PI * cfg.progressRadius;
      ring.setAttribute("stroke-dashoffset", (circumference * (1 - clamped / 100)).toFixed(2));
    }
  }

  function setStatus(text) {
    if (state.elements && state.elements.status) {
      state.elements.status.textContent = text;
    }
  }

  function setCaption(text) {
    if (state.elements && state.elements.caption) {
      state.elements.caption.textContent = text;
    }
  }

  function setOverlayState(value) {
    if (state.elements && state.elements.overlay) {
      state.elements.overlay.dataset.state = value;
    }
  }

  function resetMetrics() {
    const els = state.elements;
    if (!els) return;
    if (els.metricLoop) els.metricLoop.textContent = "—";
    if (els.metricP95) els.metricP95.textContent = "—";
    if (els.metricError) els.metricError.textContent = "—";
  }

  function renderMetrics(stats) {
    const els = state.elements;
    if (!els) return;
    if (els.metricLoop) {
      els.metricLoop.textContent = stats.loopSamples > 0 ? `${stats.medianLoopMs.toFixed(0)} ms` : "—";
    }
    if (els.metricP95) els.metricP95.textContent = `${stats.p95FrameMs.toFixed(1)} ms`;
    if (els.metricError) els.metricError.textContent = `${(stats.errorRate * 100).toFixed(1)}%`;
  }

  function cancelLoop() {
    if (state.rafId !== null && typeof global.cancelAnimationFrame === "function") {
      global.cancelAnimationFrame(state.rafId);
    }
    state.rafId = null;
    state.startTime = null;
    state.running = false;
  }

  function statusForProgress(progress, elapsedMs, cfg) {
    if (progress >= 100) return "加载完成";
    if (elapsedMs >= cfg.statusDelayMs && progress < 92) return "仍在加载，请稍候…";
    if (progress < 35) return "正在准备资源…";
    if (progress < 70) return "正在解析数据…";
    return "即将完成…";
  }

  function startLoading(overrides) {
    const els = state.elements || (state.elements = cacheElements());
    if (!els || !els.overlay) return null;
    const cfg = effectiveConfig(overrides);
    cancelLoop();
    state.statsToken += 1;
    const token = state.statsToken;
    ensureGeometry();

    setOverlayState("loading");
    updateProgress(0);
    setStatus("正在准备资源…");
    setCaption("加载中");
    resetMetrics();

    if (state.reducedMotion) {
      // 减弱动态：不播放动画，维持静态可见
      updateProgress(100);
      setStatus("已加载（减弱动态静态显示）");
      setCaption("静态");
      setOverlayState("complete");
      return { state: "static", progress: 100, reducedMotion: true };
    }

    state.running = true;
    updateProgress(0);
    const raf = typeof global.requestAnimationFrame === "function" ? global.requestAnimationFrame.bind(global) : null;
    if (!raf) {
      updateProgress(100);
      setStatus("加载完成");
      setCaption("完成");
      setOverlayState("complete");
      state.running = false;
      return { state: "complete", progress: 100, reducedMotion: false };
    }

    const tick = (timestamp) => {
      if (!state.running) return;
      if (state.startTime === null) state.startTime = timestamp;
      const elapsed = Math.max(0, timestamp - state.startTime);
      const progress = Math.min(100, (elapsed / cfg.durationMs) * 100);
      updateProgress(progress);
      if (elapsed >= cfg.durationMs) {
        setStatus("加载完成");
        setCaption("完成");
        setOverlayState("complete");
        state.running = false;
        state.rafId = null;
        return;
      }
      setStatus(statusForProgress(progress, elapsed, cfg));
      state.rafId = raf(tick);
    };
    state.rafId = raf(tick);

    collectFrameStats({ loopElement: els.rotor }).then((stats) => {
      if (token !== state.statsToken || state.reducedMotion) return;
      renderMetrics(stats);
    });

    return { state: "loading", progress: 0, reducedMotion: false };
  }

  function replay() {
    return startLoading();
  }

  function applyMotionUi() {
    const els = state.elements;
    const flag = String(state.reducedMotion);
    if (typeof document !== "undefined") {
      document.documentElement.dataset.reducedMotion = flag;
      if (document.body) document.body.dataset.reducedMotion = flag;
    }
    if (els && els.motionBtn) {
      els.motionBtn.setAttribute("aria-pressed", flag);
      els.motionBtn.textContent = state.reducedMotion ? "减弱动态：开" : "减弱动态：关";
    }
  }

  function setReducedMotion(enabled, options) {
    state.reducedMotion = Boolean(enabled);
    const shouldRestart = !options || options.restart !== false;
    if (state.reducedMotion) {
      state.statsToken += 1;
      cancelLoop();
      resetMetrics();
    }
    applyMotionUi();
    if (shouldRestart) startLoading();
    return state.reducedMotion;
  }

  function toggleMotion(force) {
    const next = typeof force === "boolean" ? force : !state.reducedMotion;
    return setReducedMotion(next);
  }

  function getSnapshot() {
    const els = state.elements;
    return {
      state: els && els.overlay ? els.overlay.dataset.state : null,
      progress: els && els.percent ? parseInt(els.percent.textContent, 10) || 0 : 0,
      status: els && els.status ? els.status.textContent : null,
      reducedMotion: state.reducedMotion,
      running: state.running,
      config: effectiveConfig()
    };
  }

  function init() {
    state.elements = cacheElements();
    state.runtimeConfig = Object.assign({}, readRuntimeConfig(global.location ? global.location.search : ""));
    if (typeof global.matchMedia === "function") {
      state.motionQuery = global.matchMedia("(prefers-reduced-motion: reduce)");
      state.reducedMotion = Boolean(state.motionQuery.matches);
    }
    applyMotionUi();
    if (state.elements.replayBtn) {
      state.elements.replayBtn.addEventListener("click", replay);
    }
    if (state.elements.motionBtn) {
      state.elements.motionBtn.addEventListener("click", () => toggleMotion());
    }
    if (state.motionQuery && typeof state.motionQuery.addEventListener === "function") {
      state.motionQuery.addEventListener("change", (event) => {
        setReducedMotion(event.matches);
      });
    }
    startLoading();
  }

  const api = {
    DEFAULT_CONFIG,
    median,
    percentile,
    computeFrameStats,
    collectFrameStats,
    configure,
    readRuntimeConfig,
    startLoading,
    replay,
    toggleMotion,
    setReducedMotion,
    getSnapshot
  };

  if (typeof global !== "undefined") {
    global.LoadingDemo = api;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", init);
    } else {
      init();
    }
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
