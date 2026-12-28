'use strict';

// 配置无硬编码检查（等价 AST 扫描的源码扫描 + 环境变量覆盖实测）：
// 1) 阈值与并发参数只允许出现在 verifier/lib/config.js，其它 verifier 文件不得写死数值；
// 2) 非 config.js 文件不得直接读 process.env；
// 3) 设置 VERIFIER_* 环境变量后配置真正生效，run.js 输出与运行行为随之变化。

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const WX_ROOT = path.resolve(__dirname, '..');
const VERIFIER_DIR = path.join(WX_ROOT, 'verifier');
const CONFIG_FILE = path.join(VERIFIER_DIR, 'lib', 'config.js');

function walk(dir) {
  const results = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === 'fixtures') continue;
      results.push(...walk(full));
    } else if (entry.name.endsWith('.js')) {
      results.push(full);
    }
  }
  return results;
}

function rel(file) {
  return path.relative(WX_ROOT, file).split(path.sep).join('/');
}

const files = walk(VERIFIER_DIR).filter((file) => path.resolve(file) !== path.resolve(CONFIG_FILE));
const forbidden = /\b(0\.005|5000|250|15)\b/g;

let literalHits = 0;
for (const file of files) {
  const source = fs.readFileSync(file, 'utf8');
  const matches = source.match(forbidden);
  if (matches) {
    literalHits += matches.length;
    console.log(`  FAIL literal_in_non_config file=${rel(file)} hits=${matches.join(',')}`);
  }
}
console.log(`check_config: forbidden_literals_outside_config=${literalHits} ${literalHits === 0 ? 'PASS' : 'FAIL'}`);

const envReaders = files.filter((file) => /process\.env/.test(fs.readFileSync(file, 'utf8')));
for (const file of envReaders) {
  console.log(`  FAIL process_env_outside_config file=${rel(file)}`);
}
console.log(
  `check_config: process_env_reads_outside_config=${envReaders.length} ${envReaders.length === 0 ? 'PASS' : 'FAIL'}`
);

function readEffective(envPatch) {
  const script =
    "const { config } = require('./verifier/lib/config'); console.log(JSON.stringify(config));";
  const env = { ...process.env, ...envPatch };
  for (const [key, value] of Object.entries(envPatch)) {
    if (value === null) delete env[key];
  }
  const out = execFileSync(process.execPath, ['-e', script], {
    cwd: WX_ROOT,
    env,
    encoding: 'utf8',
  });
  return JSON.parse(out.trim());
}

const defaults = readEffective({
  VERIFIER_STORE_DELAY_MS: null,
  VERIFIER_CONCURRENCY_WORKERS: null,
  VERIFIER_CONCURRENCY_ROUNDS: null,
  VERIFIER_ERROR_RATE_THRESHOLD: null,
  VERIFIER_PERF_BUDGET_MS: null,
  VERIFIER_GET_AVG_THRESHOLD_MS: null,
});
const defaultsOk =
  defaults.concurrencyWorkers === 15 &&
  defaults.storeDelayMs === 2 &&
  defaults.concurrencyRounds === 3 &&
  defaults.errorRateThreshold === 0.005 &&
  defaults.perfBudgetMs === 5000 &&
  defaults.getAvgThresholdMs === 250;
console.log(
  `check_config: defaults_match_documented=${defaultsOk} ${defaultsOk ? 'PASS' : 'FAIL'} (workers=${defaults.concurrencyWorkers} threshold=${defaults.errorRateThreshold})`
);

const overridden = readEffective({
  VERIFIER_STORE_DELAY_MS: '0',
  VERIFIER_CONCURRENCY_WORKERS: '5',
  VERIFIER_CONCURRENCY_ROUNDS: '1',
  VERIFIER_ERROR_RATE_THRESHOLD: '0.01',
  VERIFIER_PERF_BUDGET_MS: '9000',
  VERIFIER_GET_AVG_THRESHOLD_MS: '120',
});
const overrideOk =
  overridden.storeDelayMs === 0 &&
  overridden.concurrencyWorkers === 5 &&
  overridden.concurrencyRounds === 1 &&
  overridden.errorRateThreshold === 0.01 &&
  overridden.perfBudgetMs === 9000 &&
  overridden.getAvgThresholdMs === 120;
console.log(
  `check_config: env_override_effective=${overrideOk} ${overrideOk ? 'PASS' : 'FAIL'} (workers=${overridden.concurrencyWorkers} threshold=${overridden.errorRateThreshold})`
);

const runOutput = execFileSync(process.execPath, ['verifier/run.js'], {
  cwd: WX_ROOT,
  env: {
    ...process.env,
    VERIFIER_STORE_DELAY_MS: '0',
    VERIFIER_CONCURRENCY_WORKERS: '5',
    VERIFIER_CONCURRENCY_ROUNDS: '1',
    VERIFIER_DISTINCT_WORKERS: '2',
    VERIFIER_LATENCY_SAMPLES: '5',
  },
  encoding: 'utf8',
});
const reflects =
  runOutput.includes('concurrency_workers=5') &&
  runOutput.includes('store_delay_ms=0') &&
  runOutput.includes('concurrency_rounds=1') &&
  runOutput.includes('[result] PASS');
console.log(
  `check_config: runtime_output_reflects_override=${reflects} ${reflects ? 'PASS' : 'FAIL'}`
);

const allPassed = literalHits === 0 && envReaders.length === 0 && defaultsOk && overrideOk && reflects;
console.log(`check_config: result=${allPassed ? 'PASS' : 'FAIL'}`);
process.exitCode = allPassed ? 0 : 1;
