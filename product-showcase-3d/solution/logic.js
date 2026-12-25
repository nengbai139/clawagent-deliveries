/**
 * 纯函数逻辑层（不依赖 DOM / Three.js），可被 Node 直接单测。
 * 所有阈值与口径参数均由调用方从 config.js 传入；本文件不含业务阈值字面量。
 */

/** 中位数：忽略非有限值；偶数个取中间两数平均。 */
export function median(values) {
  const nums = Array.from(values, Number).filter(Number.isFinite).sort((a, b) => a - b);
  if (nums.length === 0) return null;
  const mid = Math.floor(nums.length / 2);
  if (nums.length % 2 === 1) return nums[mid];
  return (nums[mid - 1] + nums[mid]) / 2;
}

/**
 * P95 口径：把帧间隔升序排列后取第 rank 位（1-based，rank 来自 config.performance.p95Rank）。
 * 样本不足 rank 时取当前最大值。
 */
export function p95FrameLatency(samples, rank) {
  const nums = Array.from(samples, Number).filter(Number.isFinite).sort((a, b) => a - b);
  if (nums.length === 0) return null;
  const r = Number.isFinite(rank) ? rank : nums.length;
  const idx = Math.min(Math.max(Math.floor(r) - 1, 0), nums.length - 1);
  return nums[idx];
}

/** 异常帧判定：非有限、负值，或帧间隔超过 maxFrameIntervalMs。 */
export function isAbnormalFrame(delta, maxFrameIntervalMs) {
  const d = Number(delta);
  return !Number.isFinite(d) || d < 0 || d > maxFrameIntervalMs;
}

/** 错误率 = 异常帧 / 总帧。 */
export function errorRate(intervals, maxFrameIntervalMs) {
  const nums = Array.from(intervals, Number);
  if (nums.length === 0) return null;
  let bad = 0;
  for (const d of nums) {
    if (isAbnormalFrame(d, maxFrameIntervalMs)) bad += 1;
  }
  return bad / nums.length;
}

/** 用累计计数算错误率（总帧为页面开始渲染以来的全部帧）。 */
export function errorRateFromCounts(abnormalFrames, totalFrames) {
  if (!Number.isFinite(totalFrames) || totalFrames <= 0) return null;
  return abnormalFrames / totalFrames;
}

/**
 * 汇总性能口径并给出是否达标：
 * - 旋转响应延迟：dragSampleCount 次拖拽延迟的中位数 ≤ rotateLatencyMedianBudgetMs
 * - 帧间隔 P95：frameSampleCount 帧升序第 p95Rank 位 ≤ frameP95BudgetMs
 * - 错误率：异常帧 / 总帧 ≤ errorRateBudget
 */
export function summarizePerformance({
  frameIntervals = [],
  dragLatencies = [],
  config,
  totalFrames = null,
  abnormalFrames = null,
} = {}) {
  const perf = config.performance;
  const medianDragLatencyMs = median(dragLatencies);
  const p95FrameMs = p95FrameLatency(frameIntervals, perf.p95Rank);
  const rate = Number.isFinite(totalFrames)
    ? errorRateFromCounts(abnormalFrames || 0, totalFrames)
    : errorRate(frameIntervals, perf.maxFrameIntervalMs);
  const rotateLatencyOk = medianDragLatencyMs !== null && medianDragLatencyMs <= perf.rotateLatencyMedianBudgetMs;
  const frameP95Ok = p95FrameMs !== null && p95FrameMs <= perf.frameP95BudgetMs;
  const errorRateOk = rate !== null && rate <= perf.errorRateBudget;
  return {
    frameSamples: frameIntervals.length,
    dragSamples: dragLatencies.length,
    medianDragLatencyMs,
    p95FrameMs,
    errorRate: rate,
    meets: {
      rotateLatency: rotateLatencyOk,
      frameP95: frameP95Ok,
      errorRate: errorRateOk,
      all: rotateLatencyOk && frameP95Ok && errorRateOk,
    },
  };
}

/** 按 id 取材质选项；未知 id 回退默认项，再回退第一项。 */
export function resolveMaterial(options, requestedId, defaultId) {
  const found = options.find((option) => option.id === requestedId);
  if (found) return found;
  const fallback = options.find((option) => option.id === defaultId) || options[0];
  return fallback || null;
}

/** 下一个材质 id（到末尾回绕），用于键盘循环切换。 */
export function nextMaterialId(options, currentId) {
  const idx = options.findIndex((option) => option.id === currentId);
  if (idx < 0) return options.length ? options[0].id : null;
  const next = (idx + 1) % options.length;
  return options[next].id;
}

/** 响应式判定：innerWidth ≤ compactBreakpointPx 命中紧凑布局。 */
export function isCompactLayout(innerWidth, breakpointPx) {
  return Number(innerWidth) <= Number(breakpointPx);
}

/** 减少动态：系统偏好命中且配置允许禁用自动旋转。 */
export function shouldDisableAutoRotate(reducedMotionMatches, config) {
  return Boolean(reducedMotionMatches && config.reducedMotion.disableAutoRotate);
}

/**
 * 运行时查询参数覆盖（不改 config.js 也能回滚到默认表现）：
 * ?autorotate=0&light=0&material=ceramic
 */
export function resolveRuntimeOverrides(config, searchParams) {
  const get = (key) => {
    if (!searchParams || typeof searchParams.get !== 'function') return null;
    return searchParams.get(key);
  };
  const keys = config.queryOverrides;
  const rawAuto = get(keys.autoRotate);
  const rawLight = get(keys.light);
  const rawMaterial = get(keys.material);
  const isFalse = (raw) => raw === '0' || raw === 'false';
  const material = resolveMaterial(config.materials.options, rawMaterial, config.materials.defaultId);
  return {
    autoRotate: rawAuto === null ? true : !isFalse(rawAuto),
    lightOn: rawLight === null ? Boolean(config.lighting.defaultOn) : !isFalse(rawLight),
    materialId: material ? material.id : config.materials.defaultId,
  };
}
