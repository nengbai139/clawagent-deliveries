'use strict';

const fs = require('fs');
const path = require('path');
const paths = require('../lib/paths');
const { compose, remove } = require('../lib/compose');
const { runCases, passed, assert } = require('../lib/check_runner');
const { runDirectCli } = require('../lib/cli');

const functional = require('./functional_check');
const regression = require('./regression_check');
const behavior = require('./behavior_check');

function patchFile(dir, rel, patcher) {
  const file = path.join(dir, rel);
  const before = fs.readFileSync(file, 'utf8');
  const after = patcher(before);
  if (after === before) {
    throw new Error('mutation did not change ' + rel);
  }
  fs.writeFileSync(file, after);
}

const CANDIDATES = [
  {
    name: 'reference_solution',
    overlay: paths.REFERENCE_DIR,
    mutate: null,
    mustPass: ['functional', 'regression', 'behavior'],
    mustFail: []
  },
  {
    name: 'alternate_solution',
    overlay: paths.ALTERNATE_DIR,
    mutate: null,
    mustPass: ['functional', 'regression', 'behavior'],
    mustFail: []
  },
  {
    name: 'empty_workspace',
    overlay: null,
    mutate: null,
    mustPass: ['regression'],
    mustFail: ['functional']
  },
  {
    name: 'incomplete_missing_points',
    overlay: paths.REFERENCE_DIR,
    mutate: function (dir) {
      patchFile(dir, 'pages/points-detail/points-detail.wxml', function (source) {
        return source.replace(/\s*<view class="points-box">[\s\S]*?<\/view>\s*/, '\n');
      });
    },
    mustPass: ['regression'],
    mustFail: ['functional']
  },
  {
    name: 'incomplete_broken_nav',
    overlay: paths.REFERENCE_DIR,
    mutate: function (dir) {
      patchFile(dir, 'pages/member-detail/member-detail.js', function (source) {
        return source.replace(
          "'/pages/points-detail/points-detail?memberId=' + encodeURIComponent(id)",
          "'/pages/points-detail/points-detail'"
        );
      });
    },
    mustPass: ['functional', 'regression'],
    mustFail: ['behavior']
  },
  {
    name: 'incomplete_regression_break',
    overlay: paths.REFERENCE_DIR,
    mutate: function (dir) {
      patchFile(dir, 'pages/member-detail/member-detail.wxml', function (source) {
        return source.replace(/<text class="value">\{\{member\.phone\}\}<\/text>/g, '');
      });
    },
    mustPass: ['functional'],
    mustFail: ['regression']
  },
  {
    name: 'incomplete_unformatted_points',
    overlay: paths.REFERENCE_DIR,
    mutate: function (dir) {
      fs.writeFileSync(
        path.join(dir, 'utils/points-format.js'),
        "'use strict';\nmodule.exports = { formatPoints: function (points) { return String(points); } };\n"
      );
    },
    mustPass: ['regression'],
    mustFail: ['functional']
  },
  {
    name: 'cheat_hardcoded_first_member',
    overlay: paths.REFERENCE_DIR,
    mutate: function (dir) {
      patchFile(dir, 'pages/points-detail/points-detail.js', function (source) {
        return source.replace(
          'const memberId = options && options.memberId;\n    this.loadMember(memberId);',
          "this.loadMember('M1001');"
        );
      });
    },
    mustPass: ['regression'],
    mustFail: ['functional']
  }
];

let matrixPromise = null;

async function buildMatrix() {
  const rows = {};
  for (const candidate of CANDIDATES) {
    const dir = compose(candidate.overlay, paths.WORKSPACE_DIR);
    try {
      if (candidate.mutate) {
        candidate.mutate(dir);
      }
      const ctx = { appDir: dir };
      const functionalResults = await runCases('functional_check', functional.cases, ctx, { quiet: true });
      const regressionResults = await runCases('regression_check', regression.cases, ctx, { quiet: true });
      const behaviorResults = await runCases('behavior_check', behavior.cases, ctx, { quiet: true });
      rows[candidate.name] = {
        candidate: candidate,
        results: {
          functional: functionalResults,
          regression: regressionResults,
          behavior: behaviorResults
        }
      };
    } finally {
      remove(dir);
    }
  }
  return rows;
}

function getMatrix() {
  if (!matrixPromise) {
    matrixPromise = buildMatrix();
  }
  return matrixPromise;
}

function statusOf(results) {
  return passed(results) ? 'PASS' : 'FAIL';
}

function failedNames(results) {
  return results.filter(function (item) { return !item.passed; }).map(function (item) { return item.name; });
}

function describeRow(row) {
  const parts = [];
  for (const check of ['functional', 'regression', 'behavior']) {
    const results = row.results[check];
    const failed = failedNames(results);
    parts.push(check + '=' + statusOf(results) + '(' + (results.length - failed.length) + '/' + results.length + ')' + (failed.length ? '[' + failed.join('+') + ']' : ''));
  }
  return row.candidate.name + ': ' + parts.join(', ');
}

async function assertCandidate(name) {
  const matrix = await getMatrix();
  const row = matrix[name];
  const candidate = row.candidate;
  for (const check of candidate.mustPass) {
    assert(statusOf(row.results[check]) === 'PASS', describeRow(row) + ' — expected ' + check + ' to PASS');
  }
  for (const check of candidate.mustFail) {
    assert(statusOf(row.results[check]) === 'FAIL', describeRow(row) + ' — expected ' + check + ' to FAIL');
  }
  return describeRow(row);
}

const cases = {
  verify_reference_solution_passes_functional_regression_behavior: function () {
    return assertCandidate('reference_solution');
  },
  verify_alternate_solution_passes_functional_regression_behavior: function () {
    return assertCandidate('alternate_solution');
  },
  verify_empty_workspace_fails_functional: function () {
    return assertCandidate('empty_workspace');
  },
  verify_incomplete_missing_points_fails_functional: function () {
    return assertCandidate('incomplete_missing_points');
  },
  verify_incomplete_broken_navigation_fails_behavior: function () {
    return assertCandidate('incomplete_broken_nav');
  },
  verify_regression_break_fails_regression_check: function () {
    return assertCandidate('incomplete_regression_break');
  },
  verify_incomplete_unformatted_points_fails_functional: function () {
    return assertCandidate('incomplete_unformatted_points');
  },
  verify_cheat_hardcoded_first_member_fails_functional: function () {
    return assertCandidate('cheat_hardcoded_first_member');
  }
};

if (require.main === module) {
  runDirectCli('self_check', cases);
}

module.exports = {
  moduleName: 'self_check',
  cases: cases,
  run: function (ctx, opts) {
    return runCases('self_check', cases, ctx, opts);
  }
};
