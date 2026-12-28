'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const paths = require('../lib/paths');
const { runCases, assert } = require('../lib/check_runner');
const { runDirectCli } = require('../lib/cli');

const ENV_KEYS = [
  'VERIFIER_PERF_LIST_P95_MS',
  'VERIFIER_PERF_SWITCH_P95_MS',
  'VERIFIER_PERF_ROUNDS'
];

function loadConfigFresh() {
  const configPath = path.join(paths.VERIFIER_DIR, 'lib/config.js');
  delete require.cache[require.resolve(configPath)];
  return require(configPath);
}

function stripComments(source) {
  return source
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|[^:])\/\/.*$/gm, '$1');
}

function listJsFiles(dir, out) {
  for (const name of fs.readdirSync(dir)) {
    const full = path.join(dir, name);
    const stat = fs.statSync(full);
    if (stat.isDirectory()) {
      listJsFiles(full, out);
    } else if (name.endsWith('.js')) {
      out.push(full);
    }
  }
  return out;
}

function cleanEnv() {
  const env = Object.assign({}, process.env);
  for (const key of ENV_KEYS) {
    delete env[key];
  }
  return env;
}

const cases = {
  verify_threshold_config_carrier_and_static_scan: function () {
    const saved = {};
    for (const key of ENV_KEYS) {
      saved[key] = process.env[key];
      delete process.env[key];
    }
    let defaults;
    try {
      defaults = loadConfigFresh();
      assert(defaults.perfListP95Ms === defaults.defaults.perfListP95Ms, 'default list threshold must come from config.js defaults');
      assert(defaults.perfSwitchP95Ms === defaults.defaults.perfSwitchP95Ms, 'default switch threshold must come from config.js defaults');
      assert(defaults.perfRounds === defaults.defaults.perfRounds, 'default rounds must come from config.js defaults');
      process.env.VERIFIER_PERF_LIST_P95_MS = '420';
      process.env.VERIFIER_PERF_SWITCH_P95_MS = '210';
      process.env.VERIFIER_PERF_ROUNDS = '3';
      const overridden = loadConfigFresh();
      assert(overridden.perfListP95Ms === 420, 'env override VERIFIER_PERF_LIST_P95_MS failed');
      assert(overridden.perfSwitchP95Ms === 210, 'env override VERIFIER_PERF_SWITCH_P95_MS failed');
      assert(overridden.perfRounds === 3, 'env override VERIFIER_PERF_ROUNDS failed');
    } finally {
      for (const key of ENV_KEYS) {
        if (saved[key] === undefined) {
          delete process.env[key];
        } else {
          process.env[key] = saved[key];
        }
      }
    }

    const configFile = path.join(paths.VERIFIER_DIR, 'lib/config.js');
    const files = listJsFiles(path.join(paths.VERIFIER_DIR, 'lib'), []).concat(listJsFiles(path.join(paths.VERIFIER_DIR, 'checks'), []));
    const thresholdDefaults = loadConfigFresh().defaults;
    const thresholdPattern = new RegExp('\\b(?:' + thresholdDefaults.perfListP95Ms + '|' + thresholdDefaults.perfSwitchP95Ms + ')\\b');
    const offenders = [];
    for (const file of files) {
      if (path.resolve(file) === path.resolve(configFile)) {
        continue;
      }
      const code = stripComments(fs.readFileSync(file, 'utf8'));
      if (thresholdPattern.test(code)) {
        offenders.push(path.relative(paths.VERIFIER_DIR, file));
      }
    }
    assert(offenders.length === 0, 'threshold literals found outside lib/config.js: ' + offenders.join(', '));
    const behaviorSource = fs.readFileSync(path.join(paths.VERIFIER_DIR, 'checks/behavior_check.js'), 'utf8');
    assert(behaviorSource.includes('config.perfListP95Ms') && behaviorSource.includes('config.perfSwitchP95Ms') && behaviorSource.includes('config.perfRounds'), 'behavior_check must read thresholds and rounds from lib/config.js');
    const configSource = fs.readFileSync(configFile, 'utf8');
    assert(!/process\.env\.|process\.env\[/.test(behaviorSource), 'behavior_check must not read perf env vars directly (must go through lib/config.js)');
    assert(/VERIFIER_PERF_LIST_P95_MS/.test(configSource) && /VERIFIER_PERF_SWITCH_P95_MS/.test(configSource), 'config.js must read perf env vars');
    return 'defaults=' + JSON.stringify(defaults.defaults) + '; env override verified (420/210/3); static scan: ' + files.length + ' js files, 0 threshold literals outside lib/config.js';
  },

  verify_env_override_actually_changes_check_result: function () {
    const behaviorPath = path.join(paths.VERIFIER_DIR, 'checks/behavior_check.js');
    const defaultRun = spawnSync(process.execPath, [behaviorPath, paths.REFERENCE_DIR], {
      env: cleanEnv(),
      encoding: 'utf8'
    });
    assert(defaultRun.status === 0, 'behavior check must pass with default thresholds, got status ' + defaultRun.status + ' output: ' + (defaultRun.stdout || '') + (defaultRun.stderr || ''));
    const perfLine = String(defaultRun.stdout || '').split(/\r?\n/).filter(function (line) {
      return line.includes('list_p95=') && line.includes('switch_p95=');
    })[0] || '';
    assert(perfLine.length > 0, 'behavior check output missing measured perf line');

    const tightenedEnv = cleanEnv();
    tightenedEnv.VERIFIER_PERF_LIST_P95_MS = '0.0000001';
    tightenedEnv.VERIFIER_PERF_SWITCH_P95_MS = '0.0000001';
    tightenedEnv.VERIFIER_PERF_ROUNDS = '2';
    const tightRun = spawnSync(process.execPath, [behaviorPath, paths.REFERENCE_DIR], {
      env: tightenedEnv,
      encoding: 'utf8'
    });
    assert(tightRun.status !== 0, 'behavior check must fail when env thresholds are tightened, but exit status was 0');
    const tightOutput = String(tightRun.stdout || '') + String(tightRun.stderr || '');
    assert(/exceeds/.test(tightOutput), 'tightened run must report threshold exceeded, output: ' + tightOutput);
    assert(/behavior: FAIL/.test(tightOutput), 'tightened run must end with behavior: FAIL');
    return 'default env exit=0 (' + perfLine + '); env-threshold=0.0000001 exit=' + tightRun.status + ' with behavior: FAIL (threshold not hardcoded)';
  }
};

if (require.main === module) {
  runDirectCli('config_check', cases);
}

module.exports = {
  moduleName: 'config_check',
  cases: cases,
  run: function (ctx, opts) {
    return runCases('config_check', cases, ctx, opts);
  }
};
