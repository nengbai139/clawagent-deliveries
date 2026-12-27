// Node 内置测试运行器（无第三方依赖）：node --test scripts/test_logic.mjs
// 覆盖旋转回绕、缩放限幅、材质回退、研磨档位、响应式与定量 rubric 口径。
import test from 'node:test';
import assert from 'node:assert/strict';
import { CONFIG } from '../solution/config.js';
import {
  applyDragRotation,
  clampGrindSetting,
  clampZoom,
  computeMedian,
  distanceToZoom,
  errorRate,
  errorRateFromCounts,
  evaluateErrorGate,
  frameP95,
  grindDialDegrees,
  isAbnormalFrame,
  isCompactLayout,
  materialAfterTextureError,
  nextMaterialId,
  parseBooleanFlag,
  resolveMaterial,
  resolveRuntimeOverrides,
  shouldDisableAutoRotate,
  summarizePerformance,
  wrapDegrees,
  zoomBy,
  zoomToDistance,
} from '../solution/logic.js';

test('config: 默认阈值与口径与 rubric 约定一致', () => {
  assert.equal(CONFIG.zoom.min, 0.5);
  assert.equal(CONFIG.zoom.max, 2.0);
  assert.equal(CONFIG.zoom.default, 1.0);
  assert.equal(CONFIG.camera.baseDistance / CONFIG.zoom.max, CONFIG.camera.minDistance);
  assert.equal(CONFIG.camera.baseDistance / CONFIG.zoom.min, CONFIG.camera.maxDistance);
  assert.equal(CONFIG.rotation.wrapAtDeg, 360);
  assert.equal(CONFIG.grind.min, 1);
  assert.equal(CONFIG.grind.max, 24);
  assert.equal(CONFIG.grind.default, 12);
  assert.equal(CONFIG.responsive.compactBreakpointPx, 720);
  assert.equal(CONFIG.performance.frameSampleCount, 120);
  assert.equal(CONFIG.performance.p95Rank, 95);
  assert.equal(CONFIG.performance.dragSampleCount, 5);
  assert.equal(CONFIG.performance.rotateLatencyMedianBudgetMs, 50);
  assert.equal(CONFIG.performance.frameP95BudgetMs, 33.4);
  assert.equal(CONFIG.performance.errorRateBudget, 0.01);
  assert.deepEqual(
    CONFIG.materials.options.map((o) => o.id),
    ['ceramic', 'walnut', 'steel'],
  );
  assert.equal(CONFIG.materials.defaultId, 'ceramic');
  const bodyTextures = CONFIG.materials.options.map((o) => o.bodyTexture);
  assert.equal(new Set(bodyTextures).size, 3);
});

test('wrapDegrees: 359° 再前进回绕到 0° 附近，0° 与 359° 均在区间', () => {
  const wrap = CONFIG.rotation.wrapAtDeg;
  assert.equal(wrapDegrees(0, wrap), 0);
  assert.equal(wrapDegrees(359, wrap), 359);
  assert.equal(wrapDegrees(360, wrap), 0);
  assert.equal(wrapDegrees(361, wrap), 1);
  assert.equal(wrapDegrees(-1, wrap), 359);
  assert.equal(wrapDegrees(720, wrap), 0);
  assert.equal(wrapDegrees(Number.NaN, wrap), 0);
  assert.ok(wrapDegrees(359, wrap) < wrap);
});

test('applyDragRotation: 指针位移换算角度、极角限幅、跨 360 回绕', () => {
  const next = applyDragRotation(
    { azimuthDeg: 0, polarDeg: 74 },
    10,
    -10,
    CONFIG.rotation,
    CONFIG.camera,
  );
  assert.ok(Math.abs(next.azimuthDeg - 4.5) < 1e-9);
  assert.ok(Math.abs(next.polarDeg - 77) < 1e-9);
  const wrapped = applyDragRotation(
    { azimuthDeg: 359, polarDeg: 74 },
    10,
    0,
    CONFIG.rotation,
    CONFIG.camera,
  );
  assert.ok(Math.abs(wrapped.azimuthDeg - 3.5) < 1e-9);
  const high = applyDragRotation({ azimuthDeg: 0, polarDeg: 74 }, 0, -1000, CONFIG.rotation, CONFIG.camera);
  assert.equal(high.polarDeg, CONFIG.camera.polarMaxDeg);
  const low = applyDragRotation({ azimuthDeg: 0, polarDeg: 74 }, 0, 1000, CONFIG.rotation, CONFIG.camera);
  assert.equal(low.polarDeg, CONFIG.camera.polarMinDeg);
});

test('zoomBy / clampZoom / zoomToDistance: 缩放限幅 0.5–2.0 且与相机距离互逆', () => {
  assert.equal(zoomBy(1.0, 5, CONFIG.zoom), 2.0);
  assert.equal(zoomBy(1.0, -5, CONFIG.zoom), 0.5);
  assert.equal(clampZoom(0.1, CONFIG.zoom), 0.5);
  assert.equal(clampZoom(9, CONFIG.zoom), 2.0);
  assert.equal(zoomBy(1.0, CONFIG.zoom.keyStep, CONFIG.zoom), 1.1);
  assert.equal(zoomToDistance(2.0, CONFIG.camera, CONFIG.zoom), CONFIG.camera.minDistance);
  assert.equal(zoomToDistance(0.5, CONFIG.camera, CONFIG.zoom), CONFIG.camera.maxDistance);
  assert.ok(Math.abs(zoomToDistance(distanceToZoom(4.0, CONFIG.camera, CONFIG.zoom), CONFIG.camera, CONFIG.zoom) - 4.0) < 1e-9);
  assert.equal(distanceToZoom(0, CONFIG.camera, CONFIG.zoom), CONFIG.zoom.default);
});

test('resolveMaterial / nextMaterialId: 未知 id 回退默认，循环切换', () => {
  const opts = CONFIG.materials.options;
  assert.equal(resolveMaterial(opts, 'walnut', 'ceramic').id, 'walnut');
  assert.equal(resolveMaterial(opts, 'unknown', 'ceramic').id, 'ceramic');
  assert.equal(resolveMaterial(opts, 'unknown', 'nope').id, opts[0].id);
  assert.equal(resolveMaterial([], 'x', 'y'), null);
  assert.equal(nextMaterialId(opts, 'ceramic', 'ceramic'), 'walnut');
  assert.equal(nextMaterialId(opts, 'walnut', 'ceramic'), 'steel');
  assert.equal(nextMaterialId(opts, 'steel', 'ceramic'), 'ceramic');
  assert.equal(nextMaterialId(opts, 'unknown', 'ceramic'), 'walnut');
});

test('materialAfterTextureError: 贴图失败回退默认材质并标记 fellBack', () => {
  assert.deepEqual(materialAfterTextureError('walnut', 'ceramic'), { id: 'ceramic', fellBack: true });
  assert.deepEqual(materialAfterTextureError('ceramic', 'ceramic'), { id: 'ceramic', fellBack: false });
});

test('clampGrindSetting / grindDialDegrees: 研磨档位 1–24 与旋钮角度', () => {
  assert.equal(clampGrindSetting(1, CONFIG.grind), 1);
  assert.equal(clampGrindSetting(0, CONFIG.grind), 1);
  assert.equal(clampGrindSetting(99, CONFIG.grind), 24);
  assert.equal(clampGrindSetting(12.4, CONFIG.grind), 12);
  assert.equal(clampGrindSetting(Number.NaN, CONFIG.grind), 1);
  assert.equal(grindDialDegrees(1, CONFIG.grind), 0);
  assert.equal(grindDialDegrees(12, CONFIG.grind), 99);
  assert.equal(grindDialDegrees(24, CONFIG.grind), 207);
  assert.equal(grindDialDegrees(99, CONFIG.grind), grindDialDegrees(24, CONFIG.grind));
});

test('isCompactLayout: 宽度 ≤ 720 命中紧凑布局', () => {
  assert.equal(isCompactLayout(720, CONFIG.responsive.compactBreakpointPx), true);
  assert.equal(isCompactLayout(390, CONFIG.responsive.compactBreakpointPx), true);
  assert.equal(isCompactLayout(721, CONFIG.responsive.compactBreakpointPx), false);
  assert.equal(isCompactLayout(Number.NaN, CONFIG.responsive.compactBreakpointPx), false);
});

test('shouldDisableAutoRotate / parseBooleanFlag: 减少动态与运行时开关', () => {
  assert.equal(shouldDisableAutoRotate(true, CONFIG), true);
  assert.equal(shouldDisableAutoRotate(false, CONFIG), false);
  const relaxed = { ...CONFIG, reducedMotion: { ...CONFIG.reducedMotion, disableAutoRotate: false } };
  assert.equal(shouldDisableAutoRotate(true, relaxed), false);
  assert.equal(parseBooleanFlag('0', true), false);
  assert.equal(parseBooleanFlag('false', true), false);
  assert.equal(parseBooleanFlag('1', false), true);
  assert.equal(parseBooleanFlag('true', false), true);
  assert.equal(parseBooleanFlag(null, true), true);
  assert.equal(parseBooleanFlag('maybe', false), false);
});

test('定量口径纯函数: 中位数 / P95 / 错误率 / 异常帧', () => {
  assert.equal(computeMedian([30, 10, 20, 50, 40]), 30);
  assert.equal(computeMedian([1, 2, 3, 4]), 2.5);
  assert.equal(computeMedian([]), null);
  assert.equal(computeMedian([12, Number.NaN, 18]), 15);

  const hundred = Array.from({ length: 100 }, (_, i) => i + 1);
  assert.equal(frameP95(hundred, CONFIG.performance.p95Rank), 95);
  assert.equal(frameP95(Array.from({ length: 40 }, (_, i) => i + 1), CONFIG.performance.p95Rank), 40);
  assert.equal(frameP95([], CONFIG.performance.p95Rank), null);

  const max = CONFIG.performance.maxFrameIntervalMs;
  assert.equal(isAbnormalFrame(250, max), false);
  assert.equal(isAbnormalFrame(250.1, max), true);
  assert.equal(isAbnormalFrame(-1, max), true);
  assert.equal(isAbnormalFrame(Number.NaN, max), true);
  assert.equal(errorRate([16, 16, 300, -1, Number.NaN, 250], max), 0.5);
  assert.equal(errorRate([], max), null);
  assert.equal(errorRateFromCounts(2, 1000), 0.002);
  assert.equal(errorRateFromCounts(0, 0), null);

  const gate = evaluateErrorGate(0.002, 0, 0.01);
  assert.deepEqual(gate, { rateOk: true, consoleOk: true, ok: true });
  const consoleFail = evaluateErrorGate(0, 1, 0.01);
  assert.deepEqual(consoleFail, { rateOk: true, consoleOk: false, ok: false });
});

test('summarizePerformance: 达标三项全 true；任一项或控制台异常即 false', () => {
  const frames = Array.from({ length: 120 }, () => 16.0);
  const pass = summarizePerformance({
    frameIntervals: frames,
    dragLatencies: [22, 35, 28, 31, 26],
    config: CONFIG,
    totalFrames: 1000,
    abnormalFrames: 2,
    consoleErrors: 0,
  });
  assert.equal(pass.dragSamples, 5);
  assert.equal(pass.frameSamples, 120);
  assert.equal(pass.medianDragLatencyMs, 28);
  assert.equal(pass.p95FrameMs, 16);
  assert.ok(Math.abs(pass.errorRate - 0.002) < 1e-12);
  assert.deepEqual(pass.meets, {
    rotateLatency: true,
    frameP95: true,
    errorRate: true,
    consoleErrors: true,
    all: true,
  });

  const slowDrag = summarizePerformance({
    frameIntervals: frames,
    dragLatencies: [60, 70, 65, 62, 68],
    config: CONFIG,
    totalFrames: 100,
    abnormalFrames: 0,
  });
  assert.equal(slowDrag.meets.rotateLatency, false);
  assert.equal(slowDrag.meets.all, false);

  const janky = summarizePerformance({
    frameIntervals: [...Array.from({ length: 94 }, () => 16), ...Array.from({ length: 26 }, () => 50)],
    dragLatencies: [20, 20, 20, 20, 20],
    config: CONFIG,
    totalFrames: 100,
    abnormalFrames: 0,
  });
  assert.equal(janky.p95FrameMs, 50);
  assert.equal(janky.meets.frameP95, false);

  const consoleError = summarizePerformance({
    frameIntervals: frames,
    dragLatencies: [20, 20, 20, 20, 20],
    config: CONFIG,
    totalFrames: 1000,
    abnormalFrames: 0,
    consoleErrors: 1,
  });
  assert.equal(consoleError.meets.errorRate, false);
  assert.equal(consoleError.meets.consoleErrors, false);
  assert.equal(consoleError.meets.all, false);
});

test('resolveRuntimeOverrides: URL 查询参数覆盖并回到默认', () => {
  assert.deepEqual(resolveRuntimeOverrides(CONFIG, new URLSearchParams('')), {
    autoRotate: true,
    materialId: 'ceramic',
    grindSetting: 12,
    zoom: 1.0,
  });
  assert.deepEqual(
    resolveRuntimeOverrides(CONFIG, new URLSearchParams('?autorotate=0&material=walnut&grind=18&zoom=1.4')),
    { autoRotate: false, materialId: 'walnut', grindSetting: 18, zoom: 1.4 },
  );
  assert.deepEqual(
    resolveRuntimeOverrides(CONFIG, new URLSearchParams('?material=nope&grind=99&zoom=9&autorotate=yes')),
    { autoRotate: true, materialId: 'ceramic', grindSetting: 24, zoom: 2.0 },
  );
});
