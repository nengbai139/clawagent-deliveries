'use strict';

const path = require('path');
const { compose, remove } = require('./compose');
const { runCases, passed, summaryLine } = require('./check_runner');
const paths = require('./paths');

function summaryLabel(moduleName) {
  if (moduleName === 'self_check') {
    return 'self_check';
  }
  return moduleName.replace(/_check$/, '');
}

function resolveCandidateOverlay(argv) {
  const arg = argv[2];
  if (arg === undefined) {
    return paths.REFERENCE_DIR;
  }
  if (arg === 'none' || arg === '--none') {
    return null;
  }
  return path.resolve(arg);
}

// 功能/回归/交互三类检查的 CLI：workspace + 候选实现 overlay 到临时目录再检查。
async function runComposedCli(moduleName, cases) {
  const label = summaryLabel(moduleName);
  let tmp = null;
  try {
    tmp = compose(resolveCandidateOverlay(process.argv), paths.WORKSPACE_DIR);
    const results = await runCases(moduleName, cases, { appDir: tmp });
    console.log(summaryLine(label, results));
    process.exitCode = passed(results) ? 0 : 1;
  } catch (err) {
    const message = err && err.message ? err.message : String(err);
    console.error('FAIL ' + moduleName + '::fatal — ' + message);
    console.log(label + ': FAIL (fatal)');
    process.exitCode = 1;
  } finally {
    remove(tmp);
  }
}

// 针对仓库内既有交付物（workspace / reference_solution / SOURCES.md 等）的检查。
async function runDirectCli(moduleName, cases, ctx) {
  const label = summaryLabel(moduleName);
  try {
    const results = await runCases(moduleName, cases, ctx || {});
    console.log(summaryLine(label, results));
    process.exitCode = passed(results) ? 0 : 1;
  } catch (err) {
    const message = err && err.message ? err.message : String(err);
    console.error('FAIL ' + moduleName + '::fatal — ' + message);
    console.log(label + ': FAIL (fatal)');
    process.exitCode = 1;
  }
}

module.exports = {
  runComposedCli: runComposedCli,
  runDirectCli: runDirectCli,
  resolveCandidateOverlay: resolveCandidateOverlay
};
