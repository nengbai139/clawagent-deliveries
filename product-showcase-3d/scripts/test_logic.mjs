// Node 内置测试运行器（无第三方依赖）：node --test scripts/test_logic.mjs
// 覆盖 rubric 定量维度口径（旋转延迟中位数 / 帧 P95 / 错误率）与状态逻辑。
import test from 'node:test';
import assert from 'node:assert/strict';
import { CONFIG } from '../solution/config.js';
import {
  errorRate,
  errorRateFromCounts,
  isAbnormalFrame,
  isCompactLayout,
  median,
  nextMaterialId,
  p95FrameLatency,
  resolveMaterial,
  resolveRuntimeOverrides,
  shouldDisableAutoRotate,
  summarizePerformance,
} from '../solution/logic.js';

test('config: 默认阈值与口径与 rubric 约定一致', () => {
  assert.equal(CONFIG.responsive.compactBreakpointPx, 768);
  assert.equal(CONFIG.performance.frameSampleCount, 100);
  assert.equal(CONFIG.performance.p95Rank, 95);
  assert.equal(CONFIG.performance.dragSampleCount, 5);
  assert.equal(CONFIG.performance.rotateLatencyMedianBudgetMs, 50);
  assert.equal(CONFIG.performance.frameP95BudgetMs, 33.4);
  assert.equal(CONFIG.performance.errorRateBudget, 0.01);
  assert.equal(CONFIG.lighting.defaultOn, true);
  assert.deepEqual(
    CONFIG.materials.options.map((o) => o.id),
    ['ceramic', 'metal', 'terrazzo'],
  );
  assert.equal(CONFIG.materials.defaultId, 'ceramic');
});

test('median: 奇数取中间、偶数取平均、忽略非有限值', () => {
  assert.equal(median([30, 10, 20, 50, 40]), 30);
  assert.equal(median([1, 2, 3, 4]), 2.5);
  assert.equal(median([]), null);
  assert.equal(median([12, Number.NaN, 18]), 15);
});

test('p95FrameLatency: 100 帧升序第 95 位，样本不足取最大值', () => {
  const hundred = Array.from({ length: 100 }, (_, i) => i + 1);
  assert.equal(p95FrameLatency(hundred, CONFIG.performance.p95Rank), 95);
  assert.equal(p95FrameLatency(Array.from({ length: 40 }, (_, i) => i + 1), 95), 40);
  assert.equal(p95FrameLatency([], 95), null);
  assert.equal(p95FrameLatency([Number.NaN, 10, 20], 2), 20);
});

test('errorRate: 异常帧 / 总帧；>max、负值、NaN 记为异常', () => {
  const max = CONFIG.performance.maxFrameIntervalMs;
  assert.equal(isAbnormalFrame(250, max), false);
  assert.equal(isAbnormalFrame(250.1, max), true);
  assert.equal(isAbnormalFrame(-1, max), true);
  assert.equal(isAbnormalFrame(Number.NaN, max), true);
  assert.equal(errorRate([16, 16, 300, -1, Number.NaN, 250], max), 0.5);
  assert.equal(errorRate([], max), null);
  assert.equal(errorRateFromCounts(2, 1000), 0.002);
  assert.equal(errorRateFromCounts(0, 0), null);
});

test('summarizePerformance: 达标场景三项全 true（含 5 次拖拽中位数 / 100 帧 P95）', () => {
  const frames = Array.from({ length: 100 }, () => 16.0);
  const summary = summarizePerformance({
    frameIntervals: frames,
    dragLatencies: [22, 35, 28, 31, 26],
    config: CONFIG,
    totalFrames: 1000,
    abnormalFrames: 2,
  });
  assert.equal(summary.dragSamples, 5);
  assert.equal(summary.frameSamples, 100);
  assert.equal(summary.medianDragLatencyMs, 28);
  assert.equal(summary.p95FrameMs, 16);
  assert.ok(Math.abs(summary.errorRate - 0.002) < 1e-12);
  assert.deepEqual(summary.meets, {
    rotateLatency: true,
    frameP95: true,
    errorRate: true,
    all: true,
  });
});

test('summarizePerformance: 任一项超阈值即对应项 false', () => {
  const slowDrag = summarizePerformance({
    frameIntervals: Array.from({ length: 100 }, () => 16),
    dragLatencies: [60, 70, 65, 62, 68],
    config: CONFIG,
    totalFrames: 100,
    abnormalFrames: 0,
  });
  assert.equal(slowDrag.meets.rotateLatency, false);
  assert.equal(slowDrag.meets.frameP95, true);
  assert.equal(slowDrag.meets.errorRate, true);
  assert.equal(slowDrag.meets.all, false);

  const janky = summarizePerformance({
    frameIntervals: [...Array.from({ length: 94 }, () => 16), ...Array.from({ length: 6 }, () => 50)],
    dragLatencies: [20, 20, 20, 20, 20],
    config: CONFIG,
    totalFrames: 100,
    abnormalFrames: 0,
  });
  assert.equal(janky.p95FrameMs, 50);
  assert.equal(janky.meets.frameP95, false);

  const errors = summarizePerformance({
    frameIntervals: Array.from({ length: 100 }, () => 16),
    dragLatencies: [20, 20, 20, 20, 20],
    config: CONFIG,
    totalFrames: 100,
    abnormalFrames: 2,
  });
  assert.equal(errors.errorRate, 0.02);
  assert.equal(errors.meets.errorRate, false);
  assert.equal(errors.meets.all, false);
});

test('resolveMaterial / nextMaterialId: 未知 id 回退默认，循环切换', () => {
  const opts = CONFIG.materials.options;
  assert.equal(resolveMaterial(opts, 'metal', 'ceramic').id, 'metal');
  assert.equal(resolveMaterial(opts, 'unknown', 'ceramic').id, 'ceramic');
  assert.equal(resolveMaterial(opts, 'unknown', 'nope').id, opts[0].id);
  assert.equal(resolveMaterial([], 'x', 'y'), null);
  assert.equal(nextMaterialId(opts, 'ceramic'), 'metal');
  assert.equal(nextMaterialId(opts, 'metal'), 'terrazzo');
  assert.equal(nextMaterialId(opts, 'terrazzo'), 'ceramic');
  assert.equal(nextMaterialId(opts, 'unknown'), 'ceramic');
});

test('isCompactLayout: innerWidth ≤ 768 命中紧凑布局', () => {
  assert.equal(isCompactLayout(768, CONFIG.responsive.compactBreakpointPx), true);
  assert.equal(isCompactLayout(390, CONFIG.responsive.compactBreakpointPx), true);
  assert.equal(isCompactLayout(769, CONFIG.responsive.compactBreakpointPx), false);
});

test('shouldDisableAutoRotate: 减少动态命中时禁用自动旋转', () => {
  assert.equal(shouldDisableAutoRotate(true, CONFIG), true);
  assert.equal(shouldDisableAutoRotate(false, CONFIG), false);
  const disabledByConfig = { ...CONFIG, reducedMotion: { ...CONFIG.reducedMotion, disableAutoRotate: false } };
  assert.equal(shouldDisableAutoRotate(true, disabledByConfig), false);
});

test('resolveRuntimeOverrides: URL 查询参数覆盖与回滚到默认', () => {
  assert.deepEqual(resolveRuntimeOverrides(CONFIG, new URLSearchParams('')), {
    autoRotate: true,
    lightOn: true,
    materialId: 'ceramic',
  });
  assert.deepEqual(
    resolveRuntimeOverrides(CONFIG, new URLSearchParams('?autorotate=0&light=false&material=metal')),
    { autoRotate: false, lightOn: false, materialId: 'metal' },
  );
  assert.deepEqual(
    resolveRuntimeOverrides(CONFIG, new URLSearchParams('?material=nope&light=1&autorotate=true')),
    { autoRotate: true, lightOn: true, materialId: 'ceramic' },
  );
});
