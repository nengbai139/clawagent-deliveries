#!/usr/bin/env node
'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const { defaults } = require('./config');

const ROOT = path.resolve(__dirname, '..');

const tests = [
  {
    name: 'test_threshold_defaults_match_task_contract',
    run: async () => {
      assert.equal(defaults.firstScreenP95Ms, 500);
      assert.equal(defaults.minFps, 55);
      assert.equal(defaults.maxSetDataItems, 20);
      assert.equal(defaults.perfRounds, 5);
      assert.equal(defaults.mockDelayMs, 300);
      return `500ms/55fps/20items/5rounds/300ms`;
    },
  },
  {
    name: 'test_thresholds_read_from_env_not_hardcoded_in_checks',
    run: async () => {
      const configSource = fs.readFileSync(path.join(ROOT, 'verifier/config.js'), 'utf8');
      [
        'WX_FIRST_SCREEN_P95_MS',
        'WX_SCROLL_MIN_FPS',
        'WX_MAX_SETDATA_ITEMS',
        'WX_PERF_ROUNDS',
        'WX_MOCK_DELAY_MS',
      ].forEach((name) => {
        assert.ok(configSource.includes(name), `config.js 缺少环境变量: ${name}`);
      });
      const perfSource = fs.readFileSync(
        path.join(ROOT, 'verifier/checks/perfCheck.js'),
        'utf8'
      );
      [
        'thresholds.firstScreenP95Ms',
        'thresholds.minFps',
        'thresholds.maxSetDataItems',
      ].forEach((symbol) => {
        assert.ok(perfSource.includes(symbol), `perfCheck.js 未引用 ${symbol}`);
      });
      const thresholdLiteralComparison =
        /(?:<=|>=|<|>)\s*(?:500|55|20)(?:\D|$)|(?:500|55|20)\s*(?:<=|>=|<|>)/;
      assert.ok(
        !thresholdLiteralComparison.test(perfSource),
        'perfCheck.js 中不应把阈值字面量写进比较表达式'
      );
      return 'env=5 symbols=3 literalComparisons=0';
    },
  },
  {
    name: 'test_env_override_changes_perf_verdict',
    run: async () => {
      const runFile = path.join(ROOT, 'verifier/run.js');
      const overridden = spawnSync(
        process.execPath,
        [runFile, '--target', 'reference_solution', '--only', 'perf', '--rounds', '1'],
        {
          cwd: ROOT,
          encoding: 'utf8',
          env: Object.assign({}, process.env, { WX_FIRST_SCREEN_P95_MS: '1' }),
        }
      );
      assert.equal(overridden.status, 1, `期望退出码 1，实际 ${overridden.status}`);
      assert.ok(
        overridden.stdout.includes('perf: 2/3 passed'),
        `期望 perf: 2/3 passed，实际输出:\n${overridden.stdout}`
      );
      assert.ok(
        overridden.stdout.includes('> 1ms'),
        `期望失败信息包含 > 1ms，实际输出:\n${overridden.stdout}`
      );
      return 'override WX_FIRST_SCREEN_P95_MS=1 -> exit=1 perf=2/3';
    },
  },
  {
    name: 'test_invalid_env_value_is_rejected',
    run: async () => {
      const bad = spawnSync(
        process.execPath,
        [path.join(ROOT, 'verifier/run.js'), '--only', 'perf', '--rounds', '1'],
        {
          cwd: ROOT,
          encoding: 'utf8',
          env: Object.assign({}, process.env, { WX_MAX_SETDATA_ITEMS: 'not-a-number' }),
        }
      );
      assert.notEqual(bad.status, 0);
      assert.ok(`${bad.stderr || ''}${bad.stdout || ''}`.includes('WX_MAX_SETDATA_ITEMS'));
      return `invalid env -> exit=${bad.status}`;
    },
  },
];

async function main() {
  let passed = 0;
  for (const test of tests) {
    try {
      const detail = await test.run();
      passed += 1;
      console.log(`  [PASS] config::${test.name}${detail ? ` (${detail})` : ''}`);
    } catch (err) {
      console.log(`  [FAIL] config::${test.name} — ${err && err.message ? err.message : err}`);
    }
  }
  console.log(`config: ${passed}/${tests.length} passed`);
  process.exitCode = passed === tests.length ? 0 : 1;
}

if (require.main === module) {
  main();
}

module.exports = { name: 'config', tests };
