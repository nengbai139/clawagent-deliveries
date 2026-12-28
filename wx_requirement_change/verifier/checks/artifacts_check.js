'use strict';

const fs = require('fs');
const path = require('path');
const paths = require('../lib/paths');
const { runCases, assert } = require('../lib/check_runner');
const { runDirectCli } = require('../lib/cli');

const REQUIRED_FILES = [
  'TASK.md',
  'SOURCES.md',
  'LICENSE.md',
  'workspace/app.json',
  'workspace/app.js',
  'workspace/app.wxss',
  'workspace/project.config.json',
  'workspace/sitemap.json',
  'workspace/mock/api.js',
  'workspace/pages/member-list/member-list.js',
  'workspace/pages/member-list/member-list.json',
  'workspace/pages/member-list/member-list.wxml',
  'workspace/pages/member-list/member-list.wxss',
  'workspace/pages/member-detail/member-detail.js',
  'workspace/pages/member-detail/member-detail.json',
  'workspace/pages/member-detail/member-detail.wxml',
  'workspace/pages/member-detail/member-detail.wxss',
  'reference_solution/app.json',
  'reference_solution/mock/api.js',
  'reference_solution/utils/points-format.js',
  'reference_solution/pages/member-detail/member-detail.js',
  'reference_solution/pages/member-detail/member-detail.wxml',
  'reference_solution/pages/points-detail/points-detail.js',
  'reference_solution/pages/points-detail/points-detail.json',
  'reference_solution/pages/points-detail/points-detail.wxml',
  'reference_solution/pages/points-detail/points-detail.wxss',
  'verifier/run.sh',
  'verifier/lib/mini_runtime.js',
  'verifier/lib/wxml.js',
  'verifier/lib/compose.js',
  'verifier/lib/config.js',
  'verifier/lib/check_runner.js',
  'verifier/lib/paths.js',
  'verifier/lib/cli.js',
  'verifier/lib/seed.js',
  'verifier/lib/expected.js',
  'verifier/checks/artifacts_check.js',
  'verifier/checks/startup_check.js',
  'verifier/checks/functional_check.js',
  'verifier/checks/regression_check.js',
  'verifier/checks/behavior_check.js',
  'verifier/checks/sources_check.js',
  'verifier/checks/config_check.js',
  'verifier/checks/self_check.js',
  'verifier/fixtures/alternate_solution/app.json',
  'verifier/fixtures/alternate_solution/mock/api.js',
  'verifier/fixtures/alternate_solution/pages/member-detail/member-detail.js',
  'verifier/fixtures/alternate_solution/pages/member-detail/member-detail.wxml',
  'verifier/fixtures/alternate_solution/pages/points-detail/points-detail.js',
  'verifier/fixtures/alternate_solution/pages/points-detail/points-detail.json',
  'verifier/fixtures/alternate_solution/pages/points-detail/points-detail.wxml',
  'verifier/fixtures/alternate_solution/pages/points-detail/points-detail.wxss'
];

function read(rel) {
  return fs.readFileSync(path.join(paths.ROOT, rel), 'utf8');
}

const cases = {
  verify_required_deliverables_exist: function () {
    const missing = [];
    const empty = [];
    for (const rel of REQUIRED_FILES) {
      const full = path.join(paths.ROOT, rel);
      if (!fs.existsSync(full) || !fs.statSync(full).isFile()) {
        missing.push(rel);
      } else if (fs.statSync(full).size === 0) {
        empty.push(rel);
      }
    }
    assert(missing.length === 0, 'missing delivered files: ' + missing.join(', '));
    assert(empty.length === 0, 'empty delivered files: ' + empty.join(', '));
    assert(fs.statSync(path.join(paths.VERIFIER_DIR, 'run.sh')).mode & 0o111, 'verifier/run.sh must be executable');
    return REQUIRED_FILES.length + ' required files present (TASK.md + workspace + reference_solution + verifier + SOURCES.md + LICENSE.md)';
  },

  verify_task_md_defines_change_contract: function () {
    const task = read('TASK.md');
    const tokens = [
      '需求变更',
      'pages/points-detail/points-detail',
      'getPointRecords',
      '积分明细',
      '未找到该会员',
      '验收标准',
      'workspace',
      'reference_solution',
      'verifier'
    ];
    const lacking = tokens.filter(function (token) { return !task.includes(token); });
    assert(lacking.length === 0, 'TASK.md missing contract tokens: ' + lacking.join(', '));
    return 'TASK.md documents ' + tokens.length + ' required contract tokens';
  },

  verify_workspace_is_initial_state_without_solution: function () {
    const appJson = JSON.parse(read('workspace/app.json'));
    assert(Array.isArray(appJson.pages), 'workspace/app.json pages must be an array');
    assert(appJson.pages[0] === 'pages/member-list/member-list', 'workspace first page must remain member-list');
    assert(appJson.pages.includes('pages/member-detail/member-detail'), 'workspace must include member-detail route');
    assert(!appJson.pages.includes('pages/points-detail/points-detail'), 'initial workspace must not already register points-detail route');
    const detailWxml = read('workspace/pages/member-detail/member-detail.wxml');
    assert(!detailWxml.includes('积分明细'), 'initial member-detail must not already contain points-detail entry');
    const apiSource = read('workspace/mock/api.js');
    assert(apiSource.includes('getMembers') && apiSource.includes('getMemberById'), 'workspace mock api must expose getMembers/getMemberById');
    assert(!apiSource.includes('getPointRecords'), 'workspace initial mock api must not already implement getPointRecords');
    const referenceApp = JSON.parse(read('reference_solution/app.json'));
    assert(referenceApp.pages.includes('pages/points-detail/points-detail'), 'reference_solution/app.json must register points-detail');
    return 'workspace starts without solution; reference_solution overlay adds points-detail';
  },

  verify_reference_points_format_util_behavior: function () {
    const utilPath = path.join(paths.ROOT, 'reference_solution/utils/points-format.js');
    delete require.cache[require.resolve(utilPath)];
    const util = require(utilPath);
    assert(typeof util.formatPoints === 'function', 'reference_solution/utils/points-format.js must export formatPoints');
    const casesTable = [
      [1280, '+1,280'],
      [-120, '-120'],
      [0, '0'],
      [-5, '-5'],
      [460, '+460'],
      [75, '+75'],
      [1234567, '+1,234,567']
    ];
    for (const pair of casesTable) {
      const input = pair[0];
      const before = input;
      const actual = util.formatPoints(input);
      assert(actual === pair[1], 'formatPoints(' + input + ') expected ' + pair[1] + ' got ' + actual);
      assert(input === before, 'formatPoints must not alter original numeric value');
    }
    for (const bad of [1.5, '10', NaN, Infinity, null, undefined]) {
      let threw = false;
      try {
        util.formatPoints(bad);
      } catch (err) {
        threw = err instanceof TypeError;
      }
      assert(threw, 'formatPoints(' + String(bad) + ') must throw TypeError');
    }
    return 'formatPoints verified on ' + casesTable.length + ' values + 6 invalid inputs (sign, thousands, zero, non-mutation)';
  }
};

if (require.main === module) {
  runDirectCli('artifacts_check', cases);
}

module.exports = {
  moduleName: 'artifacts_check',
  cases: cases,
  run: function (ctx, opts) {
    return runCases('artifacts_check', cases, ctx, opts);
  }
};
