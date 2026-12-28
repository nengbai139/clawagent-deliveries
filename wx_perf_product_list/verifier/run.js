#!/usr/bin/env node
'use strict';

const path = require('path');
const { thresholds } = require('./config');
const { resolveTargetDir } = require('./harness');
const { measureMetrics } = require('./checks/perfCheck');

function parseArgs(argv) {
  const args = { target: 'reference_solution', rounds: null, only: null };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === '--target') {
      args.target = argv[i + 1];
      i += 1;
    } else if (token === '--rounds') {
      args.rounds = Number(argv[i + 1]);
      i += 1;
    } else if (token === '--only') {
      args.only = argv[i + 1];
      i += 1;
    } else if (token === '--help' || token === '-h') {
      console.log('用法: node verifier/run.js [--target <目录>] [--rounds <N>] [--only functional|regression|perf]');
      process.exit(0);
    } else {
      throw new Error(`未知参数: ${token}`);
    }
  }
  if (args.rounds !== null && (!Number.isFinite(args.rounds) || args.rounds <= 0)) {
    throw new Error('--rounds 必须是正数');
  }
  return args;
}

const SUITES = {
  functional: require('./checks/functionalCheck'),
  regression: require('./checks/regressionCheck'),
  perf: require('./checks/perfCheck'),
};

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const targetDir = resolveTargetDir(args.target);
  const ctx = {
    target: args.target,
    targetDir,
    rounds: args.rounds || thresholds.perfRounds,
    fastDelayMs: 5,
  };

  const selected = args.only ? [args.only] : ['functional', 'regression', 'perf'];
  selected.forEach((name) => {
    if (!SUITES[name]) throw new Error(`未知检查模块: ${name}`);
  });

  let allPassed = true;
  const summaryLines = [];
  for (const suiteName of selected) {
    const suite = SUITES[suiteName];
    let passed = 0;
    const details = [];
    for (const test of suite.tests) {
      try {
        const detail = await test.run(ctx);
        passed += 1;
        details.push(`  [PASS] ${suiteName}::${test.name}${detail ? ` (${detail})` : ''}`);
      } catch (err) {
        allPassed = false;
        details.push(`  [FAIL] ${suiteName}::${test.name} — ${err && err.message ? err.message : String(err)}`);
      }
    }
    console.log(suiteName);
    details.forEach((line) => console.log(line));
    const line = `${suiteName}: ${passed}/${suite.tests.length} passed`;
    console.log(line);
    summaryLines.push(line);
  }

  if (selected.includes('perf')) {
    try {
      const metrics = await measureMetrics(ctx);
      console.log(
        `perf metrics: firstScreenP95=${metrics.firstScreenP95Ms.toFixed(1)}ms fpsMedian=${metrics.fpsMedian.toFixed(1)} maxSetDataItems=${metrics.maxSetDataItems} lazyLoad=${metrics.lazyLoad} rounds=${metrics.rounds} target=${path.relative(process.cwd(), targetDir) || '.'}`
      );
    } catch (err) {
      console.log(`perf metrics unavailable: ${err.message}`);
    }
  }

  console.log(`SUMMARY target=${args.target}`);
  summaryLines.forEach((line) => console.log(line));
  process.exitCode = allPassed ? 0 : 1;
}

main().catch((err) => {
  console.error(err && err.stack ? err.stack : String(err));
  process.exitCode = 2;
});
