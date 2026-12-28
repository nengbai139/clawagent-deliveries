/**
 * 验收阈值与运行参数统一入口（环境变量可覆盖，无需改代码）。
 *
 * 默认值（回滚值）：
 *   WX_FIRST_SCREEN_P95_MS=500
 *   WX_SCROLL_MIN_FPS=55
 *   WX_MAX_SETDATA_ITEMS=20
 *   WX_PERF_ROUNDS=5
 *   WX_MOCK_DELAY_MS=300
 */
'use strict';

function positiveNumberFromEnv(name, fallback) {
  const raw = process.env[name];
  if (raw === undefined || raw === '') return fallback;
  const value = Number(raw);
  if (!Number.isFinite(value) || value <= 0) {
    throw new Error(`环境变量 ${name} 必须是正数，当前值: ${raw}`);
  }
  return value;
}

const defaults = Object.freeze({
  firstScreenP95Ms: 500,
  minFps: 55,
  maxSetDataItems: 20,
  perfRounds: 5,
  mockDelayMs: 300,
});

const thresholds = Object.freeze({
  firstScreenP95Ms: positiveNumberFromEnv('WX_FIRST_SCREEN_P95_MS', defaults.firstScreenP95Ms),
  minFps: positiveNumberFromEnv('WX_SCROLL_MIN_FPS', defaults.minFps),
  maxSetDataItems: positiveNumberFromEnv('WX_MAX_SETDATA_ITEMS', defaults.maxSetDataItems),
  perfRounds: positiveNumberFromEnv('WX_PERF_ROUNDS', defaults.perfRounds),
  mockDelayMs: positiveNumberFromEnv('WX_MOCK_DELAY_MS', defaults.mockDelayMs),
});

module.exports = { defaults, thresholds };
