import fs from 'node:fs';
import path from 'node:path';

const reportDir = process.argv[2];
if (!reportDir) {
  console.error('usage: node summarize.mjs <report_dir>');
  process.exit(2);
}

const PACKAGE_CATALOG = ['P01', 'P02', 'P03', 'P04', 'P05', 'P06'];
const APP_CATALOG = [
  'S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S09', 'S10',
  'U01', 'U02', 'U03', 'U04', 'U05', 'U06', 'U07', 'U08', 'U09', 'U10',
];

function load(name) {
  const file = path.join(reportDir, `${name}.json`);
  if (!fs.existsSync(file)) return null;
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    return null;
  }
}

const reports = {
  package: load('package'),
  reference: load('reference'),
  'alt-correct': load('alt-correct'),
  workspace: load('workspace'),
  'no-responsive': load('no-responsive'),
  'hardcoded-seed': load('hardcoded-seed'),
};

let ok = true;
const covered = new Set();

function ids(report, status) {
  if (!report?.results) return [];
  return report.results.filter((r) => r.status === status).map((r) => r.id);
}

function hasAll(report, catalog) {
  return catalog.every((id) => report?.results?.some((r) => r.id === id));
}

function fail(msg) {
  ok = false;
  console.log(`matrix: FAIL — ${msg}`);
}

function pass(msg) {
  console.log(`matrix: PASS — ${msg}`);
}

// package report
if (!reports.package) {
  fail('package report missing');
} else {
  for (const r of reports.package.results) covered.add(r.id);
  if (reports.package.ok && ids(reports.package, 'FAIL').length === 0 && hasAll(reports.package, PACKAGE_CATALOG)) {
    pass(`package ${ids(reports.package, 'PASS').length}/${PACKAGE_CATALOG.length} checks passed`);
  } else {
    fail(`package failed=[${ids(reports.package, 'FAIL').join(',')}]`);
  }
}

// app reports
for (const [name, report] of Object.entries(reports)) {
  if (name === 'package') continue;
  if (!report) {
    fail(`${name} report missing`);
    continue;
  }
  for (const r of report.results) covered.add(r.id);
}

function checkApp(name) {
  const report = reports[name];
  if (!report) return null;
  return {
    failed: ids(report, 'FAIL'),
    passed: ids(report, 'PASS'),
    all: APP_CATALOG.every((id) => report.results?.some((r) => r.id === id)),
    ok: report.ok === true,
    report,
  };
}

function expectPass(name) {
  const r = checkApp(name);
  if (!r) return;
  if (!r.all) {
    fail(`${name} did not execute all ${APP_CATALOG.length} checks (covered ${r.failed.length + r.passed.length})`);
  } else if (r.ok && r.failed.length === 0) {
    pass(`${name} ${r.passed.length}/${APP_CATALOG.length} checks passed`);
  } else {
    fail(`${name} expected PASS but failed=[${r.failed.join(',')}]`);
  }
}

function expectFail(name, { requiredFailed = [], requiredPassed = [], minFailed = 1, allServerPassed = false }) {
  const r = checkApp(name);
  if (!r) return;
  if (!r.all) {
    fail(`${name} did not execute all ${APP_CATALOG.length} checks`);
    return;
  }
  const problems = [];
  if (r.ok || r.failed.length === 0) problems.push('expected FAIL but all checks passed');
  if (r.failed.length < minFailed) problems.push(`failed count ${r.failed.length} < ${minFailed}`);
  for (const id of requiredFailed) {
    if (!r.failed.includes(id)) problems.push(`expected ${id} to FAIL`);
  }
  for (const id of requiredPassed) {
    if (!r.passed.includes(id)) problems.push(`expected ${id} to PASS`);
  }
  if (allServerPassed) {
    const failedServer = r.failed.filter((id) => id.startsWith('S'));
    if (failedServer.length > 0) problems.push(`server checks should all pass, got failed=[${failedServer.join(',')}]`);
  }
  if (problems.length === 0) {
    pass(`${name} correctly rejected; failed=[${r.failed.join(',')}]`);
  } else {
    fail(`${name} ${problems.join('; ')}; failed=[${r.failed.join(',')}]`);
  }
}

expectPass('reference');
expectPass('alt-correct');
expectFail('workspace', {
  requiredFailed: ['S03', 'S06', 'U04'],
  requiredPassed: ['S01'],
  minFailed: 5,
});
expectFail('no-responsive', {
  requiredFailed: ['U04', 'U05'],
  requiredPassed: ['S01', 'S03', 'S06', 'S09'],
  allServerPassed: true,
  minFailed: 2,
});
expectFail('hardcoded-seed', {
  requiredFailed: ['S10', 'U10'],
  requiredPassed: ['S03', 'S06', 'S09'],
  minFailed: 2,
});

const catalog = [...PACKAGE_CATALOG, ...APP_CATALOG];
const uncovered = catalog.filter((id) => !covered.has(id));

console.log(`catalog: ${catalog.length} checks; uncovered: ${uncovered.length}${uncovered.length ? ` (${uncovered.join(',')})` : ''}`);

if (uncovered.length > 0) ok = false;
console.log(`overall: ${ok ? 'PASS' : 'FAIL'}`);
process.exit(ok ? 0 : 1);
