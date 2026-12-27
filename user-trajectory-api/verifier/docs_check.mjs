#!/usr/bin/env node
/**
 * 交付物与来源授权静态检查（对应验收标准 1 与 5）。
 *
 *   node verifier/docs_check.mjs
 *
 * 用法：node verifier/docs_check.mjs
 */

import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');

function read(relPath) {
  return fs.readFileSync(path.join(ROOT, relPath), 'utf8');
}

export function test_delivery_bundle_complete() {
  const requiredFiles = [
    'README.md',
    'requirements/brief.md',
    'LICENSE.sources.md',
    'workspace/package.json',
    'workspace/server/index.js',
    'workspace/server/db.js',
    'workspace/server/seed.js',
    'workspace/client/src/App.jsx',
    'solution/server/index.js',
    'solution/server/db.js',
    'solution/server/seed.js',
    'solution/client/src/App.jsx',
    'verifier/verify.sh',
    'verifier/run_cases.mjs',
    'verifier/frontend_check.mjs',
    'verifier/cases.json',
    'verifier/selfcheck.sh',
    'verifier/fixtures/alternate/server.js',
    'verifier/fixtures/alternate/client/src/App.jsx',
  ];
  for (const rel of requiredFiles) {
    assert.ok(fs.existsSync(path.join(ROOT, rel)), `missing required deliverable: ${rel}`);
  }
  const brief = read('requirements/brief.md');
  for (const token of ['POST /api/events', 'GET /api/trajectory/:userId', 'idempotent', 'pageSize', '429', 'Retry-After']) {
    assert.ok(brief.includes(token), `requirements/brief.md missing contract item: ${token}`);
  }
  const cases = JSON.parse(read('verifier/cases.json'));
  assert.equal(cases.cases.length, 15, 'cases.json must define 15 fixed cases');
  console.log(`DOCS CHECK PASS: bundle files=${requiredFiles.length}, cases=${cases.cases.length}, brief contract items=6`);
}

export function test_license_sources_complete() {
  const license = read('LICENSE.sources.md');
  for (const dep of ['express', 'sql.js', 'react', 'react-dom', 'vite', '@vitejs/plugin-react', 'esbuild', 'jsdom']) {
    assert.ok(license.includes('`' + dep + '`'), `LICENSE.sources.md missing dependency: ${dep}`);
  }
  for (const keyword of ['MIT', '虚构', '训练', '可改写']) {
    assert.ok(license.includes(keyword), `LICENSE.sources.md missing required statement: ${keyword}`);
  }
  console.log('DOCS CHECK PASS: LICENSE.sources.md deps=8, license=MIT, training/rewrite allowed, data=fictitious');
}

export function test_readme_ports_and_config() {
  const readme = read('README.md');
  for (const token of ['3000', '5173', 'API_TOKEN', 'dev-token', 'VITE_API_BASE', 'verify.sh', 'requirements/brief.md']) {
    assert.ok(readme.includes(token), `README.md missing setup/config item: ${token}`);
  }
  const cases = JSON.parse(read('verifier/cases.json'));
  assert.equal(cases.performance.rounds, 5, 'performance rounds must be 5');
  assert.equal(cases.performance.p95Requests, 100, 'p95 sample count must be 100');
  assert.equal(cases.performance.medianMsMax, 100, 'median threshold must be 100ms');
  assert.equal(cases.performance.p95MsMax, 300, 'p95 threshold must be 300ms');
  console.log('DOCS CHECK PASS: README ports=3000/5173, auth=API_TOKEN, verifier auto-port + thresholds=5/100/100ms/300ms');
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    test_delivery_bundle_complete();
    test_license_sources_complete();
    test_readme_ports_and_config();
    console.log('DOCS CHECK OVERALL PASS');
  } catch (err) {
    console.error(`DOCS CHECK FAIL: ${err && err.message ? err.message : err}`);
    process.exit(1);
  }
}