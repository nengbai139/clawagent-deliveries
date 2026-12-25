import test from 'node:test';
import assert from 'node:assert/strict';

import {
  COLOR_ORDER,
  CONFIG,
  DEFAULTS_ROLLBACK,
  MATERIAL_ORDER,
  resolveAssetUrl,
  resolveDefaults,
} from '../solution/config.js';
import {
  computeErrorRate,
  evaluateMetrics,
  formatMetrics,
  nextBreakpoint,
  percentile,
  summarizeFrameTimes,
} from '../solution/metrics.js';

test('percentile uses nearest-rank on ascending samples', () => {
  const sorted = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100];
  assert.equal(percentile(sorted, 50), 50);
  assert.equal(percentile(sorted, 95), 100);
  assert.equal(percentile(sorted, 0), 10);
  assert.equal(percentile([], 95), null);
  assert.equal(percentile([42], 95), 42);
});

test('summarizeFrameTimes returns P95 interval and derived FPS', () => {
  assert.deepEqual(summarizeFrameTimes([]), {
    samples: 0,
    medianMs: null,
    p95Ms: null,
    fpsP95: null,
  });
  const frames = Array.from({ length: 100 }, (_, index) => 10 + index * 0.2);
  const summary = summarizeFrameTimes(frames);
  assert.equal(summary.samples, 100);
  // nearest-rank p95 over 100 samples = index 94 -> 10 + 94 * 0.2 = 28.8 ms
  assert.ok(Math.abs(summary.p95Ms - 28.8) < 1e-9);
  assert.ok(Math.abs(summary.fpsP95 - 1000 / 28.8) < 1e-9);
  assert.equal(summarizeFrameTimes([0, -1, Number.NaN]).samples, 0);
});

test('computeErrorRate divides errors by interactions', () => {
  assert.equal(computeErrorRate(0, 0), 0);
  assert.equal(computeErrorRate(1, 0), 1);
  assert.equal(computeErrorRate(0, 12), 0);
  assert.equal(computeErrorRate(1, 20), 0.05);
  assert.equal(computeErrorRate(3, 10), 0.3);
});

test('evaluateMetrics applies strict thresholds', () => {
  const thresholds = CONFIG.metrics;
  assert.equal(thresholds.firstFrameMedianMsMax, 2000);
  assert.equal(thresholds.fpsP95Min, 30);
  assert.equal(thresholds.errorRateMax, 0.05);

  assert.deepEqual(
    evaluateMetrics({ firstFrameMs: 1999, fpsP95: 30.1, errorRate: 0.049 }, thresholds),
    { firstFramePass: true, fpsPass: true, errorRatePass: true, passed: true },
  );
  // Exactly on a threshold is a fail (rubric boundary rule).
  assert.equal(
    evaluateMetrics({ firstFrameMs: 2000, fpsP95: 30, errorRate: 0.05 }, thresholds).passed,
    false,
  );
  assert.equal(
    evaluateMetrics({ firstFrameMs: null, fpsP95: 60, errorRate: 0 }, thresholds)
      .firstFramePass,
    false,
  );
});

test('nextBreakpoint mirrors the 768px and 480px CSS media queries', () => {
  const { breakpoints } = CONFIG;
  assert.equal(nextBreakpoint(320, breakpoints), 'narrow');
  assert.equal(nextBreakpoint(480, breakpoints), 'narrow');
  assert.equal(nextBreakpoint(481, breakpoints), 'compact');
  assert.equal(nextBreakpoint(768, breakpoints), 'compact');
  assert.equal(nextBreakpoint(769, breakpoints), 'wide');
  assert.equal(nextBreakpoint(Number.NaN, breakpoints), 'wide');
});

test('config declares complete material and color presets with rollback values', () => {
  assert.deepEqual([...MATERIAL_ORDER], ['matte', 'metal', 'walnut']);
  assert.deepEqual([...COLOR_ORDER], ['warm', 'neutral', 'cool']);
  for (const id of MATERIAL_ORDER) {
    const preset = CONFIG.materials[id];
    assert.ok(preset, `missing material ${id}`);
    for (const key of ['label', 'color', 'roughness', 'metalness', 'accentColor', 'textureRepeat']) {
      assert.ok(key in preset, `${id} missing ${key}`);
    }
  }
  for (const id of COLOR_ORDER) {
    const preset = CONFIG.colors[id];
    assert.ok(preset, `missing color ${id}`);
    for (const key of ['label', 'kelvin', 'hex', 'intensity', 'bulbEmissive', 'cssVar']) {
      assert.ok(key in preset, `${id} missing ${key}`);
    }
  }
  assert.ok(MATERIAL_ORDER.includes(CONFIG.defaults.material));
  assert.ok(COLOR_ORDER.includes(CONFIG.defaults.color));
  assert.equal(DEFAULTS_ROLLBACK.material, CONFIG.defaults.material);
  assert.equal(DEFAULTS_ROLLBACK.color, CONFIG.defaults.color);
  assert.equal(DEFAULTS_ROLLBACK.firstFrameMedianMsMax, CONFIG.metrics.firstFrameMedianMsMax);
  assert.equal(DEFAULTS_ROLLBACK.fpsP95Min, CONFIG.metrics.fpsP95Min);
  assert.equal(DEFAULTS_ROLLBACK.errorRateMax, CONFIG.metrics.errorRateMax);
});

test('resolveDefaults accepts only known query values', () => {
  assert.deepEqual(resolveDefaults(''), { material: 'matte', color: 'warm' });
  assert.deepEqual(resolveDefaults('?material=metal&color=cool'), {
    material: 'metal',
    color: 'cool',
  });
  assert.deepEqual(resolveDefaults('?material=gold&color=uv'), {
    material: 'matte',
    color: 'warm',
  });
});

test('resolveAssetUrl uses CONFIG paths and standalone overrides', () => {
  const base = 'http://127.0.0.1:8000/solution/main.js';
  assert.equal(
    resolveAssetUrl('model', base),
    'http://127.0.0.1:8000/assets/product-model.glb',
  );
  assert.equal(
    resolveAssetUrl('texture', base),
    'http://127.0.0.1:8000/assets/texture-diffuse.png',
  );
  globalThis.__SHOWCASE_ASSET_OVERRIDES__ = { model: 'data:application/octet-stream;base64,AA==', texture: 'data:image/png;base64,AA==' };
  assert.equal(
    resolveAssetUrl('model', base),
    'data:application/octet-stream;base64,AA==',
  );
  delete globalThis.__SHOWCASE_ASSET_OVERRIDES__;
  assert.throws(() => resolveAssetUrl('nope', base), /unknown asset key/);
});

test('formatMetrics renders human-readable HUD values', () => {
  assert.deepEqual(
    formatMetrics({ firstFrameMs: 812.4, fpsP95: 58.23, errorRate: 0.012 }),
    { firstFrame: '812 ms', fpsP95: '58.2 fps', errorRate: '1.2%' },
  );
  assert.deepEqual(
    formatMetrics({ firstFrameMs: null, fpsP95: null, errorRate: 0 }),
    { firstFrame: '--', fpsP95: '--', errorRate: '0.0%' },
  );
});
