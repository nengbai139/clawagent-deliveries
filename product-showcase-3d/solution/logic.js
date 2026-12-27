/**
 * KERN 01 3D 产品展示 · 纯函数口径（无 DOM / 无 Three.js 依赖，可 Node 单测）。
 *
 * 所有阈值与几何参数来自 ./config.js；本文件不写业务数字字面量。
 */

export function clampNumber(value, min, max) {
  if (!Number.isFinite(value)) return min;
  if (value < min) return min;
  if (value > max) return max;
  return value;
}

/** 角度回绕到 [0, wrapAtDeg)：359° + 2° → 1°，0° 与 359° 都在区间内。 */
export function wrapDegrees(deg, wrapAtDeg) {
  if (!Number.isFinite(deg) || !Number.isFinite(wrapAtDeg) || wrapAtDeg <= 0) return 0;
  const wrapped = ((deg % wrapAtDeg) + wrapAtDeg) % wrapAtDeg;
  return Object.is(wrapped, -0) ? 0 : wrapped;
}

export function clampPolarDeg(polarDeg, cameraConfig) {
  return clampNumber(polarDeg, cameraConfig.polarMinDeg, cameraConfig.polarMaxDeg);
}

/** 指针位移 → 方位角/俯仰角（rotateProduct 的纯函数口径）。 */
export function applyDragRotation(angles, deltaX, deltaY, rotationConfig, cameraConfig) {
  const baseAzimuth = Number.isFinite(angles && angles.azimuthDeg) ? angles.azimuthDeg : 0;
  const basePolar = Number.isFinite(angles && angles.polarDeg)
    ? angles.polarDeg
    : cameraConfig.initialPolarDeg;
  const azimuthDeg = wrapDegrees(
    baseAzimuth + deltaX * rotationConfig.degreesPerPixel,
    rotationConfig.wrapAtDeg,
  );
  const polarDeg = clampPolarDeg(
    basePolar - deltaY * rotationConfig.polarDegreesPerPixel,
    cameraConfig,
  );
  return { azimuthDeg, polarDeg };
}

export function clampZoom(zoom, zoomConfig) {
  return clampNumber(Number(zoom), zoomConfig.min, zoomConfig.max);
}

/** zoomProduct 的纯函数口径：zoom 限幅在 [min, max]（默认 0.5–2.0）。 */
export function zoomBy(zoom, delta, zoomConfig) {
  const base = Number.isFinite(Number(zoom)) ? Number(zoom) : zoomConfig.default;
  return clampZoom(base + Number(delta || 0), zoomConfig);
}

export function zoomToDistance(zoom, cameraConfig, zoomConfig) {
  const safeZoom = clampZoom(zoom, zoomConfig);
  return clampNumber(cameraConfig.baseDistance / safeZoom, cameraConfig.minDistance, cameraConfig.maxDistance);
}

export function distanceToZoom(distance, cameraConfig, zoomConfig) {
  if (!Number.isFinite(distance) || distance <= 0) return zoomConfig.default;
  return clampZoom(cameraConfig.baseDistance / distance, zoomConfig);
}

export function resolveMaterial(options, id, defaultId) {
  if (!Array.isArray(options) || options.length === 0) return null;
  return (
    options.find((option) => option.id === id) ||
    options.find((option) => option.id === defaultId) ||
    options[0]
  );
}

export function nextMaterialId(options, currentId, defaultId) {
  if (!Array.isArray(options) || options.length === 0) return null;
  const current = resolveMaterial(options, currentId, defaultId);
  const index = options.indexOf(current);
  return options[(index + 1) % options.length].id;
}

/** 贴图加载失败时的纯函数口径：回退到默认材质并标记 fellBack。 */
export function materialAfterTextureError(requestedId, defaultId) {
  return { id: defaultId, fellBack: requestedId !== defaultId };
}

export function clampGrindSetting(value, grindConfig) {
  return Math.round(clampNumber(Number(value), grindConfig.min, grindConfig.max));
}

export function grindDialDegrees(setting, grindConfig) {
  const clamped = clampGrindSetting(setting, grindConfig);
  return (clamped - grindConfig.min) * grindConfig.dialDegreesPerStep;
}

export function isCompactLayout(viewportWidth, breakpointPx) {
  if (!Number.isFinite(viewportWidth) || !Number.isFinite(breakpointPx)) return false;
  return viewportWidth <= breakpointPx;
}

export function shouldDisableAutoRotate(reducedMotion, config) {
  return Boolean(reducedMotion && config.reducedMotion.disableAutoRotate);
}

export function isAbnormalFrame(deltaMs, maxFrameIntervalMs) {
  if (!Number.isFinite(deltaMs)) return true;
  if (deltaMs < 0) return true;
  return deltaMs > maxFrameIntervalMs;
}

export function computeMedian(values) {
  const finite = (values || []).filter((v) => Number.isFinite(v)).sort((a, b) => a - b);
  if (finite.length === 0) return null;
  const mid = Math.floor(finite.length / 2);
  if (finite.length % 2 === 1) return finite[mid];
  return (finite[mid - 1] + finite[mid]) / 2;
}

export function frameP95(intervals, rank) {
  const finite = (intervals || []).filter((v) => Number.isFinite(v)).sort((a, b) => a - b);
  if (finite.length === 0) return null;
  const clampedRank = clampNumber(Math.round(rank), 1, finite.length);
  return finite[clampedRank - 1];
}

export function errorRateFromCounts(abnormalFrames, totalFrames) {
  if (!Number.isFinite(abnormalFrames) || !Number.isFinite(totalFrames) || totalFrames <= 0) return null;
  return clampNumber(abnormalFrames, 0, totalFrames) / totalFrames;
}

export function errorRate(frameIntervals, maxFrameIntervalMs) {
  const all = intervalsToArray(frameIntervals);
  if (all.length === 0) return null;
  const abnormal = all.filter((delta) => isAbnormalFrame(delta, maxFrameIntervalMs)).length;
  return abnormal / all.length;
}

function intervalsToArray(intervals) {
  return Array.isArray(intervals) ? intervals : [];
}

/** 定量 Q3 双门槛：异常帧错误率 ≤ 预算 且 控制台未捕获异常数 = 0。 */
export function evaluateErrorGate(errorRateValue, consoleErrorCount, budget) {
  const rateOk = Number.isFinite(errorRateValue) && errorRateValue <= budget;
  const consoleOk = Number.isFinite(consoleErrorCount) && consoleErrorCount <= 0;
  return { rateOk, consoleOk, ok: rateOk && consoleOk };
}

/** 定量 rubric 口径：5 次拖拽延迟中位数 / 最近 120 帧升序第 95 位 / 错误率。 */
export function summarizePerformance({
  frameIntervals = [],
  dragLatencies = [],
  config,
  totalFrames = null,
  abnormalFrames = null,
  consoleErrors = 0,
} = {}) {
  const perf = config.performance;
  const frames = frameIntervals.slice(-perf.frameSampleCount);
  const drags = dragLatencies.slice(-perf.dragSampleCount);
  const medianDragLatencyMs = computeMedian(drags);
  const p95FrameMs = frameP95(frames, perf.p95Rank);
  const rate =
    Number.isFinite(totalFrames) && totalFrames > 0
      ? errorRateFromCounts(Number.isFinite(abnormalFrames) ? abnormalFrames : 0, totalFrames)
      : errorRate(frameIntervals, perf.maxFrameIntervalMs);
  const rotateLatencyOk =
    medianDragLatencyMs !== null && medianDragLatencyMs <= perf.rotateLatencyMedianBudgetMs;
  const frameP95Ok = p95FrameMs !== null && p95FrameMs <= perf.frameP95BudgetMs;
  const errorGate = evaluateErrorGate(rate, consoleErrors, perf.errorRateBudget);
  return {
    frameSamples: frames.length,
    dragSamples: drags.length,
    medianDragLatencyMs,
    p95FrameMs,
    errorRate: rate,
    consoleErrors,
    meets: {
      rotateLatency: rotateLatencyOk,
      frameP95: frameP95Ok,
      errorRate: errorGate.ok,
      consoleErrors: errorGate.consoleOk,
      all: rotateLatencyOk && frameP95Ok && errorGate.ok,
    },
  };
}

export function parseBooleanFlag(raw, fallback) {
  if (raw === null || raw === undefined) return fallback;
  const text = String(raw).trim().toLowerCase();
  if (['0', 'false', 'off', 'no'].includes(text)) return false;
  if (['1', 'true', 'on', 'yes'].includes(text)) return true;
  return fallback;
}

/** URL 查询参数覆盖（运行时，不改文件）；未知值回退默认。 */
export function resolveRuntimeOverrides(config, searchParams) {
  const get = (key) => (searchParams && typeof searchParams.get === 'function' ? searchParams.get(key) : null);
  const material = resolveMaterial(
    config.materials.options,
    get('material'),
    config.materials.defaultId,
  );
  const rawGrind = get('grind');
  const rawZoom = get('zoom');
  const grindValue = rawGrind === null || rawGrind === '' ? config.grind.default : Number(rawGrind);
  const zoomValue = rawZoom === null || rawZoom === '' ? config.zoom.default : Number(rawZoom);
  return {
    autoRotate: parseBooleanFlag(get('autorotate'), config.rotation.autoRotateDefault),
    materialId: material ? material.id : config.materials.defaultId,
    grindSetting: clampGrindSetting(Number.isFinite(grindValue) ? grindValue : config.grind.default, config.grind),
    zoom: clampZoom(Number.isFinite(zoomValue) ? zoomValue : config.zoom.default, config.zoom),
  };
}
