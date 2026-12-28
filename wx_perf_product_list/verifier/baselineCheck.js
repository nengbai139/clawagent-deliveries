#!/usr/bin/env node
'use strict';

const assert = require('assert');
const path = require('path');
const { WORKSPACE_DIR } = require('./harness');
const { thresholds } = require('./config');
const { measureMetrics } = require('./checks/perfCheck');

const tests = [
  {
    name: 'test_workspace_baseline_reproduces_slow_path',
    run: async () => {
      const metrics = await measureMetrics({
        targetDir: WORKSPACE_DIR,
        rounds: thresholds.perfRounds,
      });
      assert.ok(
        metrics.firstScreenP95Ms >= 800,
        `baseline 首屏 P95=${metrics.firstScreenP95Ms.toFixed(1)}ms，未复现 >=800ms`
      );
      assert.ok(
        metrics.fpsMedian <= 45,
        `baseline 帧率中位数=${metrics.fpsMedian.toFixed(1)}，未复现 <=45 FPS`
      );
      assert.ok(
        metrics.maxSetDataItems > thresholds.maxSetDataItems,
        `baseline 单次 setData=${metrics.maxSetDataItems}，未复现超限`
      );
      return `firstScreenP95=${metrics.firstScreenP95Ms.toFixed(1)}ms fpsMedian=${metrics.fpsMedian.toFixed(1)} maxSetDataItems=${metrics.maxSetDataItems} lazyLoad=${metrics.lazyLoad}`;
    },
  },
  {
    name: 'test_workspace_baseline_metrics_stable_across_5_rounds',
    run: async () => {
      const metrics = await measureMetrics({
        targetDir: WORKSPACE_DIR,
        rounds: thresholds.perfRounds,
      });
      const firstScreens = metrics.firstScreenRounds;
      assert.equal(firstScreens.length, thresholds.perfRounds);
      const spread = Math.max(...firstScreens) - Math.min(...firstScreens);
      assert.ok(spread < 250, `首屏 5 轮极差过大: ${spread.toFixed(1)}ms`);
      const uniqueBatches = new Set(metrics.batchRounds);
      assert.equal(uniqueBatches.size, 1, `batch 5 轮不一致: ${metrics.batchRounds.join(',')}`);
      const uniqueFps = new Set(metrics.fpsRounds.map((v) => v.toFixed(2)));
      assert.equal(uniqueFps.size, 1, `fps 5 轮不一致: ${metrics.fpsRounds.join(',')}`);
      return `rounds=${metrics.rounds} firstScreenSpread=${spread.toFixed(1)}ms batch=${metrics.maxSetDataItems} fps=${metrics.fpsMedian.toFixed(1)}`;
    },
  },
];

async function main() {
  let passed = 0;
  for (const test of tests) {
    try {
      const detail = await test.run();
      passed += 1;
      console.log(`  [PASS] baseline::${test.name}${detail ? ` (${detail})` : ''}`);
    } catch (err) {
      console.log(`  [FAIL] baseline::${test.name} — ${err && err.message ? err.message : err}`);
    }
  }
  console.log(`baseline: ${passed}/${tests.length} passed`);
  process.exitCode = passed === tests.length ? 0 : 1;
}

if (require.main === module) {
  main();
}

module.exports = { name: 'baseline', tests };
