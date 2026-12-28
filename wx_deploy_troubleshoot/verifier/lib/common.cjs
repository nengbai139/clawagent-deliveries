'use strict';

const path = require('path');
const { spawnSync } = require('child_process');

const VERIFIER_DIR = path.resolve(__dirname, '..');
const PROBE_SCRIPT = path.join(__dirname, 'probe_workspace.cjs');

function runProbe(workspaceDir, options = {}) {
  const args = [PROBE_SCRIPT, path.resolve(workspaceDir)];
  if (options.forceFail) args.push('--force-fail');

  const startedAt = Date.now();
  const proc = spawnSync(process.execPath, args, {
    encoding: 'utf8',
    timeout: options.timeoutMs || 10000,
    env: { ...process.env, NODE_ENV: 'test' },
  });
  const elapsedMs = Date.now() - startedAt;

  if (proc.error) {
    return {
      ok: false,
      elapsedMs,
      probe: null,
      error: String(proc.error.message || proc.error),
      stdout: proc.stdout || '',
      stderr: proc.stderr || '',
    };
  }

  const lines = String(proc.stdout || '')
    .trim()
    .split(/\r?\n/)
    .filter(Boolean);
  let probe = null;
  for (let i = lines.length - 1; i >= 0; i -= 1) {
    try {
      probe = JSON.parse(lines[i]);
      break;
    } catch (_err) {
      probe = null;
    }
  }

  return {
    ok: proc.status === 0 && Boolean(probe),
    elapsedMs,
    probe,
    error: probe ? null : `probe exit=${proc.status} stderr=${String(proc.stderr || '').trim()}`,
    stdout: proc.stdout || '',
    stderr: proc.stderr || '',
  };
}

function createCard(name) {
  const items = [];
  return {
    add(id, ok, detail) {
      items.push({
        id,
        ok: Boolean(ok),
        detail: detail === undefined || detail === null ? '' : String(detail),
      });
    },
    finish() {
      for (const item of items) {
        console.log(`${item.ok ? 'PASS' : 'FAIL'}  ${item.id}${item.detail ? ` — ${item.detail}` : ''}`);
      }
      const passed = items.filter((item) => item.ok).length;
      console.log(`CARD ${name}: ${passed}/${items.length} PASS`);
      const allOk = items.length > 0 && passed === items.length;
      process.exitCode = allOk ? 0 : 1;
      return allOk;
    },
  };
}

module.exports = {
  VERIFIER_DIR,
  PROBE_SCRIPT,
  runProbe,
  createCard,
};