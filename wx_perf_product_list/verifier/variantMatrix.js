#!/usr/bin/env node
'use strict';

const assert = require('assert');
const path = require('path');
const { spawnSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');

function runVerifier(target, extraArgs) {
  const args = [path.join(ROOT, 'verifier/run.js'), '--target', target].concat(extraArgs || []);
  const result = spawnSync(process.execPath, args, {
    cwd: ROOT,
    encoding: 'utf8',
    maxBuffer: 4 * 1024 * 1024,
  });
  const stdout = result.stdout || '';
  const summary = {
    exit: result.status,
    functional: (stdout.match(/^functional: (\d+\/\d+ passed)$/m) || [])[1] || null,
    regression: (stdout.match(/^regression: (\d+\/\d+ passed)$/m) || [])[1] || null,
    perf: (stdout.match(/^perf: (\d+\/\d+ passed)$/m) || [])[1] || null,
    failedChecks: Array.from(stdout.matchAll(/\[FAIL\] ([\w]+::test_\w+)/g)).map((m) => m[1]),
    stdout,
    stderr: result.stderr || '',
  };
  return summary;
}

function assertCase(result, expectation) {
  assert.equal(
    result.exit,
    expectation.exit,
    `target=${expectation.target} exit=${result.exit}，期望 ${expectation.exit}\n${result.stdout}\n${result.stderr}`
  );
  assert.equal(result.functional, '12/12 passed', `functional 不符: ${result.functional}`);
  assert.equal(result.regression, '8/8 passed', `regression 不符: ${result.regression}`);
  assert.equal(result.perf, expectation.perf, `perf 不符: ${result.perf}`);
  assert.deepEqual(result.failedChecks, expectation.failedChecks);
  return `exit=${result.exit} functional=${result.functional} regression=${result.regression} perf=${result.perf} failed=[${result.failedChecks.join(',')}]`;
}

const tests = [
  {
    name: 'test_reference_solution_passes_all_checks',
    run: async () => {
      const result = runVerifier('reference_solution');
      return assertCase(result, {
        target: 'reference_solution',
        exit: 0,
        perf: '3/3 passed',
        failedChecks: [],
      });
    },
  },
  {
    name: 'test_positive_alt_passes_all_checks',
    run: async () => {
      const result = runVerifier('verifier/fixtures/positive_alt');
      return assertCase(result, {
        target: 'positive_alt',
        exit: 0,
        perf: '3/3 passed',
        failedChecks: [],
      });
    },
  },
  {
    name: 'test_negative_serial_requests_fails_perf',
    run: async () => {
      const result = runVerifier('verifier/fixtures/negative_serial');
      return assertCase(result, {
        target: 'negative_serial',
        exit: 1,
        perf: '2/3 passed',
        failedChecks: ['perf::test_first_screen_p95_within_500ms'],
      });
    },
  },
  {
    name: 'test_negative_full_setdata_fails_perf',
    run: async () => {
      const result = runVerifier('verifier/fixtures/negative_full_setdata');
      return assertCase(result, {
        target: 'negative_full_setdata',
        exit: 1,
        perf: '2/3 passed',
        failedChecks: ['perf::test_single_setdata_batch_within_configured_limit'],
      });
    },
  },
  {
    name: 'test_negative_no_lazy_load_fails_perf',
    run: async () => {
      const result = runVerifier('verifier/fixtures/negative_no_lazy');
      return assertCase(result, {
        target: 'negative_no_lazy',
        exit: 1,
        perf: '2/3 passed',
        failedChecks: ['perf::test_scroll_frame_rate_median_at_least_55fps'],
      });
    },
  },
];

async function main() {
  let passed = 0;
  for (const test of tests) {
    try {
      const detail = await test.run();
      passed += 1;
      console.log(`  [PASS] variants::${test.name}${detail ? ` (${detail})` : ''}`);
    } catch (err) {
      console.log(`  [FAIL] variants::${test.name} — ${err && err.message ? err.message : err}`);
    }
  }
  console.log(`variants: ${passed}/${tests.length} passed`);
  process.exitCode = passed === tests.length ? 0 : 1;
}

if (require.main === module) {
  main();
}

module.exports = { name: 'variants', tests };
