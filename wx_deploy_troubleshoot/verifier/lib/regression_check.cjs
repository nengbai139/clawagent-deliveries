#!/usr/bin/env node
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const { createCard, VERIFIER_DIR } = require('./common.cjs');

const BUNDLE_ROOT = path.resolve(VERIFIER_DIR, '..');
const WORKSPACE_DIR = path.join(BUNDLE_ROOT, 'workspace');
const ALT_DIR = path.join(VERIFIER_DIR, 'fixtures', 'alt_solution');
const FIXTURE_FILES = ['app.json', 'utils/request.js', 'pages/order/order.js'];

function runCheck(scriptName, target) {
  return spawnSync(
    process.execPath,
    [path.join(VERIFIER_DIR, 'lib', scriptName), target],
    { encoding: 'utf8' }
  );
}

function main() {
  const card = createCard('regression');
  const fixturePresent = FIXTURE_FILES.every((rel) => fs.existsSync(path.join(ALT_DIR, rel)));
  card.add(
    'fixture.alt_solution_present',
    fixturePresent,
    `files=${FIXTURE_FILES.join(',')}`
  );
  if (!fixturePresent) {
    card.finish();
    return;
  }

  const sandbox = fs.mkdtempSync(path.join(os.tmpdir(), 'wxdt-reg-'));
  try {
    fs.cpSync(WORKSPACE_DIR, sandbox, { recursive: true });
    for (const rel of FIXTURE_FILES) {
      const dest = path.join(sandbox, rel);
      fs.mkdirSync(path.dirname(dest), { recursive: true });
      fs.copyFileSync(path.join(ALT_DIR, rel), dest);
    }

    const functional = runCheck('functional_check.cjs', sandbox);
    const deploy = runCheck('deploy_check.cjs', sandbox);
    const functionalCard = String(functional.stdout || '').trim().split(/\r?\n/).pop() || 'no output';
    const deployCard = String(deploy.stdout || '').trim().split(/\r?\n/).pop() || 'no output';

    card.add(
      'equivalent_implementation.functional_passes',
      functional.status === 0,
      functionalCard
    );
    card.add(
      'equivalent_implementation.deploy_passes',
      deploy.status === 0,
      deployCard
    );
  } finally {
    fs.rmSync(sandbox, { recursive: true, force: true });
  }

  card.finish();
}

main();