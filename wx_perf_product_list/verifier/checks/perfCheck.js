'use strict';

const assert = require('assert');
const { createRuntime } = require('../harness');
const { thresholds } = require('../config');

/**
 * 滚动帧率确定性模型（Node 环境无真机/开发者工具，避免测试抖动）：
 *   frameMs = baseFrameMs + visibleItems * perVisibleItemMs
 *             + visibleItems * (lazyLoad ? lazyImageDecodeMsPerItem : eagerImageDecodeMsPerItem)
 *   eager(非懒加载) = 2 + 6*0.4 + 6*4.0 = 28.4ms => 35.2 FPS
 *   lazy(懒加载)    = 2 + 6*0.4 + 6*0.2 = 5.6ms  => 上限 60 FPS
 * 是否懒加载通过解析 WXML 的 lazy-load 属性并对页面 data 求值得到（行为判定，不看 JS 写法）。
 */
const SCROLL_MODEL = Object.freeze({
  visibleItems: 6,
  baseFrameMs: 2.0,
  perVisibleItemMs: 0.4,
  eagerImageDecodeMsPerItem: 4.0,
  lazyImageDecodeMsPerItem: 0.2,
  maxFps: 60,
});

const metricsCache = new Map();

function estimateScrollFps(lazyLoad) {
  const visibleCost = SCROLL_MODEL.visibleItems * SCROLL_MODEL.perVisibleItemMs;
  const imageCost = SCROLL_MODEL.visibleItems * (
    lazyLoad ? SCROLL_MODEL.lazyImageDecodeMsPerItem : SCROLL_MODEL.eagerImageDecodeMsPerItem
  );
  const frameMs = SCROLL_MODEL.baseFrameMs + visibleCost + imageCost;
  return Math.min(SCROLL_MODEL.maxFps, 1000 / frameMs);
}

function percentile95(values) {
  const sorted = values.slice().sort((a, b) => a - b);
  const rank = Math.ceil(0.95 * sorted.length);
  return sorted[Math.max(0, Math.min(sorted.length - 1, rank - 1))];
}

function median(values) {
  const sorted = values.slice().sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length % 2 === 1) return sorted[mid];
  return (sorted[mid - 1] + sorted[mid]) / 2;
}

function formatRounds(values, digits) {
  return values.map((v) => Number(v).toFixed(digits)).join(',');
}

async function measureMetrics(ctx) {
  const rounds = ctx.rounds || thresholds.perfRounds;
  const key = [
    ctx.targetDir,
    rounds,
    thresholds.mockDelayMs,
    thresholds.firstScreenP95Ms,
    thresholds.minFps,
    thresholds.maxSetDataItems,
  ].join('|');
  if (metricsCache.has(key)) return metricsCache.get(key);

  const runtime = createRuntime({ target: ctx.targetDir, delayMs: thresholds.mockDelayMs });
  const firstScreenRounds = [];
  const fpsRounds = [];
  const batchRounds = [];
  let totalErrors = 0;
  let lazyLoad = false;

  for (let round = 0; round < rounds; round += 1) {
    const instance = runtime.createPage();
    await runtime.loadPage(instance);
    if (instance.firstScreenMs === null) {
      throw new Error('首屏未产生包含商品数据的 setData');
    }
    firstScreenRounds.push(instance.firstScreenMs);
    lazyLoad = runtime.lazyLoadEnabled(instance);
    fpsRounds.push(estimateScrollFps(lazyLoad));
    const maxBatch = instance.setDataLog.reduce(
      (max, entry) => Math.max(max, entry.productCount),
      0
    );
    batchRounds.push(maxBatch);
    totalErrors += instance.errors.length + runtime.stats.errors;
  }

  const metrics = {
    rounds,
    firstScreenRounds,
    firstScreenP95Ms: percentile95(firstScreenRounds),
    fpsRounds,
    fpsMedian: median(fpsRounds),
    batchRounds,
    maxSetDataItems: Math.max(...batchRounds),
    lazyLoad,
    totalErrors,
  };
  metricsCache.set(key, metrics);
  return metrics;
}

const tests = [
  {
    name: 'test_first_screen_p95_within_500ms',
    run: async (ctx) => {
      const metrics = await measureMetrics(ctx);
      assert.ok(
        metrics.firstScreenP95Ms <= thresholds.firstScreenP95Ms,
        `首屏 P95=${metrics.firstScreenP95Ms.toFixed(1)}ms > ${thresholds.firstScreenP95Ms}ms`
      );
      assert.equal(metrics.totalErrors, 0, `运行错误数=${metrics.totalErrors}`);
      return `rounds=[${formatRounds(metrics.firstScreenRounds, 1)}] p95=${metrics.firstScreenP95Ms.toFixed(1)}ms threshold<=${thresholds.firstScreenP95Ms}ms`;
    },
  },
  {
    name: 'test_scroll_frame_rate_median_at_least_55fps',
    run: async (ctx) => {
      const metrics = await measureMetrics(ctx);
      assert.ok(
        metrics.fpsMedian >= thresholds.minFps,
        `帧率中位数=${metrics.fpsMedian.toFixed(1)} < ${thresholds.minFps}`
      );
      return `lazyLoad=${metrics.lazyLoad} rounds=[${formatRounds(metrics.fpsRounds, 1)}] median=${metrics.fpsMedian.toFixed(1)}fps threshold>=${thresholds.minFps}fps`;
    },
  },
  {
    name: 'test_single_setdata_batch_within_configured_limit',
    run: async (ctx) => {
      const metrics = await measureMetrics(ctx);
      assert.ok(
        metrics.maxSetDataItems <= thresholds.maxSetDataItems,
        `单次 setData 最大商品条数=${metrics.maxSetDataItems} > ${thresholds.maxSetDataItems}`
      );
      return `maxBatch=${metrics.maxSetDataItems} threshold<=${thresholds.maxSetDataItems} rounds=[${metrics.batchRounds.join(',')}]`;
    },
  },
];

module.exports = { name: 'perf', tests, measureMetrics, estimateScrollFps, SCROLL_MODEL };
