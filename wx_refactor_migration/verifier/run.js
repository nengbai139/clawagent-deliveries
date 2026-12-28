'use strict';

// 零依赖 verifier 入口：
//   node verifier/run.js                       # 校验 reference_solution（默认）
//   node verifier/run.js --fixture incomplete  # 期望 FAIL（退出码非 0）
//   node verifier/run.js --fixture evasive     # 期望 FAIL（退出码非 0）
//   node verifier/run.js --fixture alt_correct # 期望 PASS（不同正确实现）
//   node verifier/run.js --baseline            # 校验 workspace 故障基线可复现
//   node verifier/run.js --solution <dir>      # 校验任意候选实现目录

const path = require('path');
const harness = require('./lib/harness');
const { Recorder } = require('./lib/recorder');
const { config, describe } = require('./lib/config');

const WX_ROOT = path.resolve(__dirname, '..');

const FIXTURES = {
  reference: path.join(WX_ROOT, 'reference_solution'),
  incomplete: path.join(__dirname, 'fixtures', 'incomplete'),
  evasive: path.join(__dirname, 'fixtures', 'evasive'),
  alt_correct: path.join(__dirname, 'fixtures', 'alt_correct'),
  workspace: path.join(WX_ROOT, 'workspace'),
};

function parseArgs(argv) {
  const args = { fixture: 'reference', baseline: false, solution: null, help: false };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--fixture') {
      args.fixture = argv[i + 1] || '';
      i += 1;
    } else if (arg === '--solution') {
      args.solution = argv[i + 1] || '';
      i += 1;
    } else if (arg === '--baseline') {
      args.baseline = true;
    } else if (arg === '--help' || arg === '-h') {
      args.help = true;
    }
  }
  return args;
}

function printHelp() {
  console.log([
    'Usage: node verifier/run.js [options]',
    '  --fixture <reference|incomplete|evasive|alt_correct|workspace>',
    '  --solution <candidate_dir>',
    '  --baseline',
  ].join('\n'));
}

function printRecorder(rec) {
  for (const step of rec.steps) {
    console.log(`  ${step.passed ? 'PASS' : 'FAIL'} ${step.name}${step.detail ? ` (${step.detail})` : ''}`);
  }
  const passed = rec.steps.filter((step) => step.passed).length;
  console.log(`[${rec.name}] ${rec.passed ? 'PASS' : 'FAIL'} ${passed}/${rec.steps.length}`);
  return { passed, total: rec.steps.length };
}

function failureRecorder(name, error) {
  const rec = new Recorder(name);
  const message = error && error.message ? error.message.split('\n')[0] : String(error);
  rec.add(`${name}.load_error`, false, message);
  return rec;
}

async function runBaseline(label) {
  const startedAt = Number(process.hrtime.bigint()) / 1e6;
  const baseline = require('./checks/baseline_check');
  console.log(`[candidate] ${label}`);
  console.log(`[config] ${describe()}`);
  const seed = harness.loadSeed(FIXTURES.workspace, WX_ROOT);
  let rec;
  try {
    rec = await baseline.run(FIXTURES.workspace, seed);
  } catch (error) {
    rec = failureRecorder('baseline', error);
  }
  const counts = printRecorder(rec);
  const elapsedMs = Number(process.hrtime.bigint()) / 1e6 - startedAt;
  const overall = rec.passed && counts.passed === counts.total;
  console.log(`[metrics] baseline_steps=${counts.passed}/${counts.total} elapsed_ms=${elapsedMs.toFixed(2)}`);
  console.log(`[result] ${overall ? 'PASS' : 'FAIL'}`);
  process.exitCode = overall ? 0 : 1;
}

async function runSolution(args, label, candidateRoot) {
  const startedAt = Number(process.hrtime.bigint()) / 1e6;
  const checkModules = [
    require('./checks/functional_check'),
    require('./checks/regression_check'),
    require('./checks/migration_check'),
    require('./checks/concurrency_check'),
  ];
  console.log(`[candidate] ${label}`);
  console.log(`[config] ${describe()}`);

  let candidate = null;
  let loadError = null;
  try {
    candidate = harness.loadCandidate(candidateRoot, { pageFile: 'pages/member_list.js' });
  } catch (error) {
    loadError = error;
  }
  const seed = harness.loadSeed(candidateRoot, WX_ROOT);

  const recorders = [];
  for (const checkModule of checkModules) {
    const checkName = checkModule.name || 'check';
    console.log(`[check] ${checkName}`);
    let rec;
    if (loadError) {
      rec = failureRecorder(checkName, loadError);
    } else {
      try {
        rec = await checkModule.run(candidate, seed);
      } catch (error) {
        rec = failureRecorder(checkName, error);
      }
    }
    printRecorder(rec);
    recorders.push(rec);
  }

  const totalSteps = recorders.reduce((sum, rec) => sum + rec.steps.length, 0);
  const failedSteps = recorders.reduce(
    (sum, rec) => sum + rec.steps.filter((step) => !step.passed).length,
    0
  );
  const errorRate = totalSteps === 0 ? 1 : failedSteps / totalSteps;
  const elapsedMs = Number(process.hrtime.bigint()) / 1e6 - startedAt;
  const summary = recorders
    .map((rec) => {
      const passed = rec.steps.filter((step) => step.passed).length;
      return `${rec.name}: ${rec.passed ? 'PASS' : 'FAIL'} (${passed}/${rec.steps.length})`;
    })
    .join(' | ');
  console.log(`[summary] ${summary}`);
  console.log(
    `[metrics] error_rate=${errorRate.toFixed(4)} (${failedSteps}/${totalSteps}) threshold<=${config.errorRateThreshold} | elapsed_ms=${elapsedMs.toFixed(2)}`
  );
  const overall =
    totalSteps > 0 && errorRate <= config.errorRateThreshold && recorders.every((rec) => rec.passed);
  console.log(`[result] ${overall ? 'PASS' : 'FAIL'}`);
  process.exitCode = overall ? 0 : 1;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) {
    printHelp();
    return;
  }
  if (args.baseline || args.fixture === 'workspace') {
    await runBaseline('workspace');
    return;
  }
  if (args.solution) {
    const candidateRoot = path.resolve(process.cwd(), args.solution);
    await runSolution(args, args.solution, candidateRoot);
    return;
  }
  if (!Object.prototype.hasOwnProperty.call(FIXTURES, args.fixture) || !args.fixture.startsWith('reference') && !['incomplete', 'evasive', 'alt_correct'].includes(args.fixture)) {
    console.error(`[error] unknown fixture: ${args.fixture}`);
    process.exitCode = 2;
    return;
  }
  await runSolution(args, args.fixture, FIXTURES[args.fixture]);
}

main().catch((error) => {
  console.error(`[error] ${error && error.stack ? error.stack : error}`);
  process.exitCode = 1;
});
