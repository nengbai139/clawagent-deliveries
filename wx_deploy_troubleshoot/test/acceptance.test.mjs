import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const TEST_DIR = path.dirname(fileURLToPath(import.meta.url));
const BUNDLE_ROOT = path.resolve(TEST_DIR, '..');

function runBash(scriptRel, args = []) {
  const script = path.join(BUNDLE_ROOT, scriptRel);
  const proc = spawnSync('bash', [script, ...args], {
    cwd: BUNDLE_ROOT,
    encoding: 'utf8',
    env: { ...process.env, LC_ALL: 'C' },
    timeout: 30000,
  });
  return {
    status: proc.status,
    stdout: proc.stdout || '',
    stderr: proc.stderr || '',
    combined: `${proc.stdout || ''}${proc.stderr || ''}`,
  };
}

function walkFiles(dir, base = dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walkFiles(full, base, out);
    } else if (entry.isFile()) {
      out.push(path.relative(base, full).split(path.sep).join('/'));
    }
  }
  return out.sort();
}

test('criterion_1_complete_task_bundle', () => {
  const requiredFiles = [
    'TASK.md',
    'SOURCES.md',
    'LICENSE.md',
    'workspace/app.json',
    'workspace/app.js',
    'workspace/project.config.json',
    'workspace/utils/request.js',
    'workspace/pages/order/order.js',
    'workspace/pages/order/order.wxml',
    'workspace/mock/wx.request.mock.js',
    'reference_solution/app.json',
    'reference_solution/utils/request.js',
    'reference_solution/pages/order/order.js',
    'verifier/run.sh',
    'verifier/suite/functional_check.sh',
    'verifier/suite/deploy_check.sh',
    'verifier/suite/regression_check.sh',
    'verifier/lib/common.cjs',
    'verifier/lib/probe_workspace.cjs',
    'verifier/lib/functional_check.cjs',
    'verifier/lib/deploy_check.cjs',
    'verifier/lib/regression_check.cjs',
    'test/startup_repro_test.sh',
    'test/negative_incomplete_test.sh',
    'test/positive_alt_solution_test.sh',
  ];

  for (const rel of requiredFiles) {
    const full = path.join(BUNDLE_ROOT, rel);
    assert.ok(fs.existsSync(full), `missing deliverable: ${rel}`);
    assert.ok(fs.statSync(full).size > 0, `empty deliverable: ${rel}`);
  }

  const taskText = fs.readFileSync(path.join(BUNDLE_ROOT, 'TASK.md'), 'utf8');
  for (const keyword of ['故障现象', '启动', '验收']) {
    assert.ok(taskText.includes(keyword), `TASK.md missing section keyword: ${keyword}`);
  }

  // Static scan: no build-machine absolute paths, real AppIDs, or credential literals.
  const allFiles = walkFiles(BUNDLE_ROOT);
  const forbiddenPatterns = [
    { name: 'build absolute path', re: /\/data\/clawagent\/|\/var\/lib\/clawagent\/|\/home\/[A-Za-z0-9._-]+\// },
    { name: 'real wechat appid', re: /\bwx[0-9a-f]{16}\b/i },
    { name: 'aws key', re: /\bAKIA[0-9A-Z]{16}\b/ },
    { name: 'private key', re: /BEGIN (RSA |EC )?PRIVATE KEY/ },
    { name: 'password literal', re: /password\s*=\s*['"][^'"]+['"]/i },
  ];
  for (const rel of allFiles) {
    const text = fs.readFileSync(path.join(BUNDLE_ROOT, rel), 'utf8');
    for (const rule of forbiddenPatterns) {
      assert.ok(!rule.re.test(text), `static scan failed (${rule.name}) in ${rel}`);
    }
  }

  for (const rel of allFiles.filter((file) => /\.(js|cjs|mjs)$/.test(file))) {
    const check = spawnSync(process.execPath, ['--check', path.join(BUNDLE_ROOT, rel)], {
      encoding: 'utf8',
    });
    assert.equal(check.status, 0, `syntax check failed for ${rel}: ${check.stderr}`);
  }

  const verifier = runBash('verifier/run.sh', ['--no-devtool']);
  assert.equal(verifier.status, 0, verifier.combined);
  assert.match(verifier.combined, /RESULT: PASS/);
  assert.doesNotMatch(verifier.combined, /^FAIL\s/m);
});

test('criterion_2_environment_starts_and_reproduces_stably', () => {
  const result = runBash('test/startup_repro_test.sh');
  assert.equal(result.status, 0, result.combined);
  assert.match(result.stdout, /NODE v\d+/);
  assert.match(result.stdout, /url=https:\/\/api\.example\.test\/api\/api\/orders/);
  assert.match(result.stdout, /loadErrorCode=-1/);
  assert.match(result.stdout, /REPRO=STABLE \(3\/3 identical\)/);
  assert.match(result.stdout, /RESULT: PASS/);
});

test('criterion_3_verifier_covers_functional_and_regression', () => {
  const reference = runBash('verifier/run.sh', ['--no-devtool']);
  assert.equal(reference.status, 0, reference.combined);
  for (const card of ['functional', 'deploy', 'regression']) {
    assert.match(reference.combined, new RegExp(`CARD ${card}: \\d+\\/\\d+ PASS`));
  }
  assert.match(reference.combined, /PASS {2}url\.single_api_prefix/);
  assert.match(reference.combined, /PASS {2}response\.status_200/);
  assert.match(reference.combined, /PASS {2}interaction\.error_path_returns_-1/);
  assert.match(reference.combined, /PASS {2}performance\.probe_within_budget/);
  assert.match(reference.combined, /PASS {2}subpackage\[0\]\.root_matches_directory/);
  assert.match(reference.combined, /PASS {2}equivalent_implementation\.functional_passes/);
  assert.match(reference.combined, /PASS {2}equivalent_implementation\.deploy_passes/);
  assert.doesNotMatch(reference.combined, /^FAIL\s/m);

  const starter = runBash('verifier/run.sh', ['--no-devtool', '--skip-regression', '--target', 'workspace']);
  assert.notEqual(starter.status, 0, 'starter workspace must fail verifier');
  assert.match(starter.combined, /FAIL {2}url\.single_api_prefix/);
  assert.match(starter.combined, /FAIL {2}subpackage\[0\]\.root_matches_directory/);
  assert.match(starter.combined, /RESULT: FAIL/);
});

test('criterion_4_incomplete_and_evasive_fail_alternatives_pass', () => {
  const negative = runBash('test/negative_incomplete_test.sh');
  assert.equal(negative.status, 0, negative.combined);
  assert.match(negative.combined, /NEGATIVE_CASES=4\/4 REJECTED/);
  assert.equal(negative.combined.trim().split(/\r?\n/).pop(), 'FALSE');
  assert.match(negative.combined, /CASE only_request_fixed: REJECTED \(expected\)/);
  assert.match(negative.combined, /CASE only_app_json_fixed: REJECTED \(expected\)/);
  assert.match(negative.combined, /CASE tampered_mock_bypass: REJECTED \(expected\)/);
  assert.match(negative.combined, /CASE skip_wx_request: REJECTED \(expected\)/);

  const positive = runBash('test/positive_alt_solution_test.sh');
  assert.equal(positive.status, 0, positive.combined);
  assert.match(positive.combined, /POSITIVE_CASE=ACCEPTED/);
  assert.equal(positive.combined.trim().split(/\r?\n/).pop(), 'PASS');
  assert.match(positive.combined, /RESULT: PASS/);
});

test('criterion_5_sources_and_license_cover_deliverables', () => {
  const sources = fs.readFileSync(path.join(BUNDLE_ROOT, 'SOURCES.md'), 'utf8');
  const license = fs.readFileSync(path.join(BUNDLE_ROOT, 'LICENSE.md'), 'utf8');

  const rows = new Map();
  for (const line of sources.split(/\r?\n/)) {
    if (!line.trim().startsWith('|')) continue;
    const cells = line.split('|').slice(1, -1).map((cell) => cell.trim());
    if (cells.length < 5) continue;
    const fileCell = cells[0].replace(/`/g, '').trim();
    if (!fileCell || fileCell === '文件' || /^-+$/.test(fileCell)) continue;
    rows.set(fileCell, cells.slice(1, 5));
  }

  const bundleFiles = walkFiles(BUNDLE_ROOT);
  for (const rel of bundleFiles) {
    assert.ok(rows.has(rel), `SOURCES.md missing row for ${rel}`);
    const fields = rows.get(rel);
    for (let i = 0; i < 4; i += 1) {
      assert.ok(fields[i] && fields[i].length > 0, `SOURCES.md empty authorization field for ${rel}`);
      assert.ok(!/^(TBD|N\/A|待定|-)$/i.test(fields[i]), `SOURCES.md placeholder field for ${rel}`);
    }
  }

  for (const keyword of ['虚构', '训练', '改写', '真实生产数据', '有效凭证', 'AppID', 'CC0']) {
    assert.ok(license.includes(keyword), `LICENSE.md missing declaration keyword: ${keyword}`);
  }
});