import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const apiPort = process.env.PORT || '4000';
const vitePort = process.env.VITE_PORT || '5173';

const children = [];
let shuttingDown = false;

function start(name, command, args, env) {
  const child = spawn(command, args, {
    cwd: root,
    env: { ...process.env, ...env },
    stdio: 'inherit',
  });
  children.push(child);
  child.on('exit', (code, signal) => {
    if (shuttingDown) return;
    if (code !== 0 && signal !== 'SIGTERM') {
      console.error(`[dev] ${name} exited with code ${code ?? signal}`);
      shutdown(1);
    }
  });
  return child;
}

function shutdown(code) {
  if (shuttingDown) return;
  shuttingDown = true;
  for (const child of children) {
    if (!child.killed) child.kill('SIGTERM');
  }
  setTimeout(() => process.exit(code), 200).unref();
}

process.on('SIGINT', () => shutdown(0));
process.on('SIGTERM', () => shutdown(0));

const viteBin = path.join(root, 'node_modules', 'vite', 'bin', 'vite.js');
start('api', process.execPath, ['server.js'], { PORT: apiPort });
start('web', process.execPath, [viteBin, '--host', '127.0.0.1', '--port', vitePort, '--strictPort'], {
  PORT: apiPort,
  VITE_PORT: vitePort,
});

console.log(`[dev] API  http://127.0.0.1:${apiPort}/api/health`);
console.log(`[dev] Web  http://127.0.0.1:${vitePort}/`);
