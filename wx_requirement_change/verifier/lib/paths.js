'use strict';

const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..');
const WORKSPACE_DIR = path.join(ROOT, 'workspace');
const REFERENCE_DIR = path.join(ROOT, 'reference_solution');
const VERIFIER_DIR = path.join(ROOT, 'verifier');
const FIXTURES_DIR = path.join(VERIFIER_DIR, 'fixtures');
const ALTERNATE_DIR = path.join(FIXTURES_DIR, 'alternate_solution');

module.exports = {
  ROOT: ROOT,
  WORKSPACE_DIR: WORKSPACE_DIR,
  REFERENCE_DIR: REFERENCE_DIR,
  VERIFIER_DIR: VERIFIER_DIR,
  FIXTURES_DIR: FIXTURES_DIR,
  ALTERNATE_DIR: ALTERNATE_DIR
};
