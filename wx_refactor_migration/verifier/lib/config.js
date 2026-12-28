'use strict';

// 所有阈值与并发参数集中在本文件，由环境变量覆盖（无需重启服务，每次进程启动生效）。
// 修改方式：VERIFIER_XXX=value node verifier/run.js
// 回滚方式：取消该环境变量即回到下列默认值。

function readInt(name, fallback, { allowZero = false } = {}) {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return fallback;
  const parsed = Number(raw);
  if (!Number.isInteger(parsed) || parsed < (allowZero ? 0 : 1)) return fallback;
  return parsed;
}

function readFloat(name, fallback) {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return fallback;
  const parsed = Number(raw);
  if (!Number.isFinite(parsed) || parsed < 0) return fallback;
  return parsed;
}

const config = {
  storeDelayMs: readInt('VERIFIER_STORE_DELAY_MS', 2, { allowZero: true }),
  concurrencyWorkers: readInt('VERIFIER_CONCURRENCY_WORKERS', 15),
  concurrencyRounds: readInt('VERIFIER_CONCURRENCY_ROUNDS', 3),
  distinctWorkers: readInt('VERIFIER_DISTINCT_WORKERS', 8),
  latencySamples: readInt('VERIFIER_LATENCY_SAMPLES', 30),
  errorRateThreshold: readFloat('VERIFIER_ERROR_RATE_THRESHOLD', 0.005),
  perfBudgetMs: readInt('VERIFIER_PERF_BUDGET_MS', 5000),
  getAvgThresholdMs: readInt('VERIFIER_GET_AVG_THRESHOLD_MS', 250),
  defaultPageSize: readInt('VERIFIER_DEFAULT_PAGE_SIZE', 10),
};

const ENV_KEYS = {
  storeDelayMs: 'VERIFIER_STORE_DELAY_MS',
  concurrencyWorkers: 'VERIFIER_CONCURRENCY_WORKERS',
  concurrencyRounds: 'VERIFIER_CONCURRENCY_ROUNDS',
  distinctWorkers: 'VERIFIER_DISTINCT_WORKERS',
  latencySamples: 'VERIFIER_LATENCY_SAMPLES',
  errorRateThreshold: 'VERIFIER_ERROR_RATE_THRESHOLD',
  perfBudgetMs: 'VERIFIER_PERF_BUDGET_MS',
  getAvgThresholdMs: 'VERIFIER_GET_AVG_THRESHOLD_MS',
  defaultPageSize: 'VERIFIER_DEFAULT_PAGE_SIZE',
};

function describe() {
  return [
    `store_delay_ms=${config.storeDelayMs}`,
    `concurrency_workers=${config.concurrencyWorkers}`,
    `concurrency_rounds=${config.concurrencyRounds}`,
    `distinct_workers=${config.distinctWorkers}`,
    `latency_samples=${config.latencySamples}`,
    `error_rate_threshold=${config.errorRateThreshold}`,
    `perf_budget_ms=${config.perfBudgetMs}`,
    `get_avg_threshold_ms=${config.getAvgThresholdMs}`,
    `default_page_size=${config.defaultPageSize}`,
  ].join(' ');
}

module.exports = { config, ENV_KEYS, describe };
