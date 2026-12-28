'use strict';

// 性能口径与轮次全部由环境变量注入；默认值只在这里定义一次。
// 回滚值即默认值：500 / 300 / 5。
const DEFAULTS = Object.freeze({
  perfListP95Ms: 500,
  perfSwitchP95Ms: 300,
  perfRounds: 5
});

function nonNegativeNumber(name, fallback) {
  const raw = process.env[name];
  if (raw === undefined || raw === '') {
    return fallback;
  }
  const value = Number(raw);
  if (!Number.isFinite(value) || value < 0) {
    throw new Error('invalid environment value for ' + name + ': ' + raw);
  }
  return value;
}

const config = {
  defaults: DEFAULTS,
  perfListP95Ms: nonNegativeNumber('VERIFIER_PERF_LIST_P95_MS', DEFAULTS.perfListP95Ms),
  perfSwitchP95Ms: nonNegativeNumber('VERIFIER_PERF_SWITCH_P95_MS', DEFAULTS.perfSwitchP95Ms),
  perfRounds: Math.max(1, Math.floor(nonNegativeNumber('VERIFIER_PERF_ROUNDS', DEFAULTS.perfRounds)))
};

module.exports = config;
