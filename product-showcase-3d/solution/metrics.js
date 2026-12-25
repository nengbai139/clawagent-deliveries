/**
 * Pure quantitative helpers shared by the runtime HUD and unit tests.
 * No DOM / WebGL access here, so Node can import this file directly.
 */

/** Nearest-rank percentile over an ascending numeric array. `p` in [0, 100]. */
export function percentile(sortedAsc, p) {
  if (!Array.isArray(sortedAsc) || sortedAsc.length === 0) {
    return null;
  }
  const clamped = Math.min(100, Math.max(0, Number(p)));
  const rank = Math.ceil((clamped / 100) * sortedAsc.length) - 1;
  return sortedAsc[Math.min(sortedAsc.length - 1, Math.max(0, rank))];
}

/** Summarise requestAnimationFrame deltas (ms) -> p95 interval + P95 FPS. */
export function summarizeFrameTimes(frameTimes) {
  const clean = (Array.isArray(frameTimes) ? frameTimes : []).filter(
    (value) => Number.isFinite(value) && value > 0,
  );
  if (clean.length === 0) {
    return { samples: 0, medianMs: null, p95Ms: null, fpsP95: null };
  }
  const sorted = [...clean].sort((a, b) => a - b);
  const p95Ms = percentile(sorted, 95);
  const medianMs = percentile(sorted, 50);
  return {
    samples: sorted.length,
    medianMs,
    p95Ms,
    fpsP95: p95Ms > 0 ? 1000 / p95Ms : null,
  };
}

/** errorRate = errorCount / interactionCount; 0 interactions + 0 errors => 0. */
export function computeErrorRate(errorCount, interactionCount) {
  const errors = Math.max(0, Number(errorCount) || 0);
  const interactions = Math.max(0, Number(interactionCount) || 0);
  if (interactions === 0) {
    return errors > 0 ? 1 : 0;
  }
  return errors / interactions;
}

/**
 * Binary pass/fail against the thresholds in CONFIG.metrics.
 * Boundary rule (matches rubric): strict comparison — exactly on the threshold fails.
 */
export function evaluateMetrics(metrics, thresholds) {
  const firstFrameMs = metrics ? metrics.firstFrameMs : null;
  const fpsP95 = metrics ? metrics.fpsP95 : null;
  const errorRate = metrics ? metrics.errorRate : null;
  const firstFramePass =
    Number.isFinite(firstFrameMs) && firstFrameMs < thresholds.firstFrameMedianMsMax;
  const fpsPass = Number.isFinite(fpsP95) && fpsP95 > thresholds.fpsP95Min;
  const errorRatePass =
    Number.isFinite(errorRate) && errorRate < thresholds.errorRateMax;
  return {
    firstFramePass,
    fpsPass,
    errorRatePass,
    passed: firstFramePass && fpsPass && errorRatePass,
  };
}

/** Width -> layout bucket; mirrors the 768px / 480px CSS media queries. */
export function nextBreakpoint(width, breakpoints) {
  if (!Number.isFinite(width)) {
    return 'wide';
  }
  if (width <= breakpoints.narrow) {
    return 'narrow';
  }
  if (width <= breakpoints.compact) {
    return 'compact';
  }
  return 'wide';
}

export function formatMetrics(metrics) {
  const first = Number.isFinite(metrics.firstFrameMs)
    ? `${Math.round(metrics.firstFrameMs)} ms`
    : '--';
  const fps = Number.isFinite(metrics.fpsP95) ? `${metrics.fpsP95.toFixed(1)} fps` : '--';
  const rate = Number.isFinite(metrics.errorRate)
    ? `${(metrics.errorRate * 100).toFixed(1)}%`
    : '--';
  return { firstFrame: first, fpsP95: fps, errorRate: rate };
}
