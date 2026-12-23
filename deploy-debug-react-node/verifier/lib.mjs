import { spawn } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const VERIFIER_DIR = path.dirname(fileURLToPath(import.meta.url));
export const EXPECTED_PORTS = { api: 3000, client: 5173, proxy: 8080 };
export const SLOW_LATENCY_MS = 1500;

export function findFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

export async function allocatePorts() {
  const ports = {};
  for (const key of ['api', 'client', 'proxy', 'dead']) {
    // eslint-disable-next-line no-await-in-loop
    ports[key] = await findFreePort();
  }
  checkPortsFree(ports);
  return ports;
}

export function checkPortsFree(ports) {
  if (ports.dead === ports.proxy || ports.dead === ports.api) {
    throw new Error(`allocated duplicate ports: ${JSON.stringify(ports)}`);
  }
}

// 把候选 nginx 配置的监听端口/上游端口映射到本次运行的空闲端口：
// 逻辑端口 3000（API 默认端口）⇒ 真实 API 端口；其它端口（如缺陷的 3001）
// 映射到无监听端口，保持“端口不对 ⇒ 502”的语义而不受本机 3000/8080 占用影响。
export function renderRuntimeNginxConfig(sourceConfig, ports, outFile) {
  let text = fs.readFileSync(sourceConfig, 'utf8');
  text = text.replace(/listen\s+\d+\s*;/g, `listen ${ports.proxy};`);
  text = text.replace(/location\s+([^\s{]+)\s*\{([\s\S]*?)\}/g, (full, loc, body) => {
    const newBody = body.replace(/proxy_pass\s+([^;]+);/g, (pm, target) => {
      let parsed;
      try {
        parsed = new URL(target.trim());
      } catch {
        return pm;
      }
      const logicalPort = Number(parsed.port || (parsed.protocol === 'https:' ? 443 : 80));
      let realPort;
      if (loc.startsWith('/api')) {
        realPort = logicalPort === EXPECTED_PORTS.api ? ports.api : ports.dead;
      } else {
        realPort = logicalPort === EXPECTED_PORTS.client ? ports.client : ports.dead;
      }
      const suffix = parsed.pathname && parsed.pathname !== '/' ? parsed.pathname : '';
      return `proxy_pass ${parsed.protocol}//127.0.0.1:${realPort}${suffix};`;
    });
    return `location ${loc} {${newBody}}`;
  });
  fs.mkdirSync(path.dirname(outFile), { recursive: true });
  fs.writeFileSync(outFile, text);
  return outFile;
}

export function workspaceFromEnv() {
  return process.env.VERIFIER_WORKSPACE || path.resolve(VERIFIER_DIR, '../workspace');
}

export function modeFromEnv() {
  return process.env.VERIFIER_MODE || 'local';
}

export function depsWorkspaceFromEnv() {
  return process.env.VERIFIER_DEPS_WORKSPACE || workspaceFromEnv();
}

export function tmpRootFromEnv() {
  return process.env.VERIFIER_TMP_ROOT || fs.mkdtempSync(path.join(os.tmpdir(), 'verifier-19007-'));
}

export function report(pass, id, detail) {
  const label = pass ? 'PASS' : 'FAIL';
  console.log(`[${label}] ${id} - ${detail}`);
}

export function httpGet(url, { timeoutMs = 5000 } = {}) {
  return new Promise((resolve) => {
    const req = http.get(
      url,
      { agent: false, headers: { connection: 'close' } },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const text = Buffer.concat(chunks).toString('utf8');
          let json = null;
          try {
            json = JSON.parse(text);
          } catch {
            json = null;
          }
          resolve({ status: res.statusCode || 0, headers: res.headers, text, json });
        });
      }
    );
    req.setTimeout(timeoutMs, () => {
      req.destroy(new Error('request timeout'));
    });
    req.on('error', (err) => {
      resolve({ status: 0, headers: {}, text: '', json: null, error: err.message });
    });
  });
}

export async function waitHttp(url, { timeoutMs = 8000, predicate = (r) => r.status > 0 } = {}) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    // eslint-disable-next-line no-await-in-loop
    last = await httpGet(url, { timeoutMs: 800 });
    if (predicate(last)) return last;
    // eslint-disable-next-line no-await-in-loop
    await sleep(120);
  }
  return last;
}

export function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

export function waitPortClosed(port, timeoutMs = 3000) {
  const deadline = Date.now() + timeoutMs;
  return new Promise((resolve) => {
    const attempt = () => {
      const socket = net.connect({ host: '127.0.0.1', port });
      socket.once('connect', () => {
        socket.destroy();
        if (Date.now() > deadline) resolve(false);
        else setTimeout(attempt, 100);
      });
      socket.once('error', () => resolve(true));
    };
    attempt();
  });
}

function spawnDetached(cmd, args, { cwd, env, logFile }) {
  const out = fs.openSync(logFile, 'a');
  const child = spawn(cmd, args, {
    cwd,
    env: { ...process.env, ...env },
    detached: true,
    stdio: ['ignore', out, out],
  });
  child.unref();
  return child;
}

async function killGroup(child) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return;
  try {
    process.kill(-child.pid, 'SIGTERM');
  } catch {
    try {
      child.kill('SIGTERM');
    } catch {
      /* ignore */
    }
  }
  const exited = await Promise.race([
    new Promise((resolve) => child.once('exit', () => resolve(true))),
    sleep(2000).then(() => false),
  ]);
  if (!exited) {
    try {
      process.kill(-child.pid, 'SIGKILL');
    } catch {
      try {
        child.kill('SIGKILL');
      } catch {
        /* ignore */
      }
    }
  }
}

function tail(file, lines = 8) {
  try {
    return fs.readFileSync(file, 'utf8').trim().split('\n').slice(-lines).join(' | ');
  } catch {
    return '';
  }
}

export function copyWorkspace(src, dest, { depsWorkspace } = {}) {
  fs.mkdirSync(dest, { recursive: true });
  fs.cpSync(src, dest, {
    recursive: true,
    filter: (p) => {
      const rel = path.relative(src, p);
      if (!rel) return true;
      const parts = rel.split(path.sep);
      return !parts.includes('node_modules') && !parts.includes('dist') && !parts.includes('.vite');
    },
  });
  const deps = depsWorkspace || src;
  for (const sub of ['server', 'client']) {
    const candidate = path.join(deps, sub, 'node_modules');
    if (fs.existsSync(candidate)) {
      const link = path.join(dest, sub, 'node_modules');
      if (!fs.existsSync(link)) fs.symlinkSync(candidate, link, 'dir');
    }
  }
  return dest;
}

function writeNginxConf(prefix, workspaceConfig) {
  fs.mkdirSync(prefix, { recursive: true });
  for (const dir of ['tmp_client_body', 'tmp_proxy', 'tmp_fastcgi', 'tmp_uwsgi', 'tmp_scgi']) {
    fs.mkdirSync(path.join(prefix, dir), { recursive: true });
  }
  const conf = path.join(prefix, 'nginx.conf');
  fs.writeFileSync(
    conf,
    `worker_processes 1;
pid ${path.join(prefix, 'nginx.pid')};
error_log ${path.join(prefix, 'error.log')} warn;
events { worker_connections 128; }
http {
  access_log off;
  client_body_temp_path ${path.join(prefix, 'tmp_client_body')};
  proxy_temp_path ${path.join(prefix, 'tmp_proxy')};
  fastcgi_temp_path ${path.join(prefix, 'tmp_fastcgi')};
  uwsgi_temp_path ${path.join(prefix, 'tmp_uwsgi')};
  scgi_temp_path ${path.join(prefix, 'tmp_scgi')};
  include ${workspaceConfig};
}
`
  );
  return conf;
}

export async function startStack({
  workspace,
  mode = modeFromEnv(),
  slowEvery = 0,
  slowLatencyMs = SLOW_LATENCY_MS,
  withClient = false,
  logDir,
} = {}) {
  const logs = logDir || fs.mkdtempSync(path.join(tmpRootFromEnv(), 'stack-'));
  fs.mkdirSync(logs, { recursive: true });
  const ports = await allocatePorts();
  const procs = [];
  const stack = {
    workspace,
    mode,
    logs,
    ports,
    async stop() {
      for (const child of procs.reverse()) {
        // eslint-disable-next-line no-await-in-loop
        await killGroup(child);
      }
      await Promise.all(
        [ports.api, ports.client, ports.proxy].map((p) => waitPortClosed(p, 3000))
      );
    },
  };

  try {
    // 1) Node API（PORT 覆盖为空闲端口）
    const serverLog = path.join(logs, 'server.log');
    const server = spawnDetached(process.execPath, [path.join(workspace, 'server/app.js')], {
      cwd: path.join(workspace, 'server'),
      env: {
        PORT: String(ports.api),
        HOST: '127.0.0.1',
        SLOW_EVERY: String(slowEvery),
        SLOW_LATENCY_MS: String(slowLatencyMs),
      },
      logFile: serverLog,
    });
    procs.push(server);
    const health = await waitHttp(`http://127.0.0.1:${ports.api}/health`, {
      timeoutMs: 8000,
      predicate: (r) => r.status === 200,
    });
    if (!health || health.status !== 200) {
      throw new Error(`server did not become healthy: ${tail(serverLog)}`);
    }

    // 2) Vite dev server（可选）
    if (withClient) {
      const clientLog = path.join(logs, 'client.log');
      const viteBin = path.join(workspace, 'client/node_modules/vite/bin/vite.js');
      if (!fs.existsSync(viteBin)) {
        throw new Error(`vite not installed: ${viteBin}`);
      }
      const client = spawnDetached(
        process.execPath,
        [viteBin, path.join(workspace, 'client'), '--host', '127.0.0.1', '--port', String(ports.client), '--strictPort'],
        { cwd: path.join(workspace, 'client'), logFile: clientLog }
      );
      procs.push(client);
      const ready = await waitHttp(`http://127.0.0.1:${ports.client}/`, {
        timeoutMs: 12000,
        predicate: (r) => r.status === 200,
      });
      if (!ready || ready.status !== 200) {
        throw new Error(`client did not start: ${tail(clientLog)}`);
      }
    }

    // 3) nginx / mock proxy（候选配置渲染到本次空闲端口）
    const proxyLog = path.join(logs, 'proxy.log');
    const runtimeConf = renderRuntimeNginxConfig(
      path.join(workspace, 'nginx/default.conf'),
      ports,
      path.join(logs, 'runtime-default.conf')
    );
    let proxy;
    if (mode === 'nginx') {
      const prefix = path.join(logs, 'nginx-prefix');
      const conf = writeNginxConf(prefix, runtimeConf);
      proxy = spawnDetached('nginx', ['-p', prefix, '-c', conf, '-g', 'daemon off;'], {
        cwd: workspace,
        logFile: proxyLog,
      });
    } else {
      proxy = spawnDetached(
        process.execPath,
        [
          path.join(VERIFIER_DIR, 'mock-proxy.mjs'),
          '--config',
          runtimeConf,
          '--listen',
          String(ports.proxy),
          '--default-upstream',
          `127.0.0.1:${ports.client}`,
        ],
        { cwd: workspace, logFile: proxyLog }
      );
    }
    procs.push(proxy);
    const proxyReady = await waitHttp(`http://127.0.0.1:${ports.proxy}/api/sessions`, {
      timeoutMs: 8000,
      predicate: (r) => r.status > 0,
    });
    if (!proxyReady || proxyReady.status === 0) {
      throw new Error(`proxy did not start: ${tail(proxyLog)}`);
    }

    return stack;
  } catch (err) {
    await stack.stop();
    throw err;
  }
}

export function parseNginxConfig(configPath) {
  const text = fs.readFileSync(configPath, 'utf8');
  const apiBlock = text.match(/location\s+\/api\/\s*\{([\s\S]*?)\}/);
  const body = apiBlock ? apiBlock[1] : '';
  const pp = body.match(/proxy_pass\s+([^;]+);/);
  const timeout = body.match(/proxy_read_timeout\s+([^;]+);/);
  const parseDuration = (raw) => {
    const m = String(raw || '').trim().match(/^(\d+(?:\.\d+)?)(ms|s|m)?$/);
    if (!m) return null;
    const n = Number(m[1]);
    if ((m[2] || 's') === 'ms') return n;
    if ((m[2] || 's') === 'm') return n * 60000;
    return n * 1000;
  };
  let port = null;
  let host = null;
  if (pp) {
    try {
      const u = new URL(pp[1].trim());
      host = u.hostname;
      port = Number(u.port || (u.protocol === 'https:' ? 443 : 80));
    } catch {
      /* ignore */
    }
  }
  return {
    proxyPass: pp ? pp[1].trim() : null,
    host,
    port,
    timeoutMs: timeout ? parseDuration(timeout[1]) : null,
    timeoutRaw: timeout ? timeout[1].trim() : null,
  };
}

export async function runViteBuild(workspace, outDir) {
  const viteBin = path.join(workspace, 'client/node_modules/vite/bin/vite.js');
  return new Promise((resolve) => {
    const chunks = [];
    const child = spawn(
      process.execPath,
      [viteBin, 'build', path.join(workspace, 'client'), '--outDir', outDir, '--emptyOutDir'],
      { cwd: path.join(workspace, 'client'), env: process.env }
    );
    child.stdout.on('data', (d) => chunks.push(d));
    child.stderr.on('data', (d) => chunks.push(d));
    child.on('close', (code) => {
      resolve({ code, output: Buffer.concat(chunks).toString('utf8') });
    });
    child.on('error', (err) => resolve({ code: -1, output: String(err) }));
  });
}

export async function inspectClient(workspace) {
  const clientDir = path.join(workspace, 'client');
  const result = {
    moduleLoaded: false,
    listUri: null,
    detailUri: null,
    pagesUseSharedApi: false,
    error: null,
  };
  try {
    const viteEntry = path.join(clientDir, 'node_modules/vite/dist/node/index.js');
    const vite = await import(new URL(`file://${viteEntry}`).href);
    const server = await vite.createServer({
      root: clientDir,
      configFile: path.join(clientDir, 'vite.config.js'),
      logLevel: 'silent',
      appType: 'custom',
      cacheDir: path.join(os.tmpdir(), `vite-inspect-19007-${process.pid}`),
      optimizeDeps: { noDiscovery: true, include: [] },
      server: { middlewareMode: true, hmr: false },
    });
    try {
      let clientModule;
      try {
        clientModule = await server.ssrLoadModule('/src/api/client.js');
        result.moduleLoaded = true;
      } catch (err) {
        result.error = `src/api/client.js load failed: ${err.message}`;
      }
      if (clientModule && clientModule.default) {
        const api = clientModule.default;
        if (typeof api.getUri === 'function') {
          result.listUri = api.getUri({ url: '/sessions' });
          result.detailUri = api.getUri({ url: '/sessions/sess-001' });
        } else if (api.defaults) {
          const base = api.defaults.baseURL || '';
          result.listUri = `${base.replace(/\/$/, '')}/sessions`;
          result.detailUri = `${base.replace(/\/$/, '')}/sessions/sess-001`;
        }
      }
      // 页面必须走统一的 API 客户端，不能继续保留裸 axios 的相对请求。
      let pagesOk = true;
      for (const page of ['/src/pages/SessionsPage.jsx', '/src/pages/SessionDetail.jsx']) {
        let src;
        try {
          // eslint-disable-next-line no-await-in-loop
          const mod = await server.ssrLoadModule(page);
          if (typeof mod.default !== 'function') pagesOk = false;
          // eslint-disable-next-line no-await-in-loop
          src = fs.readFileSync(path.join(clientDir, page.replace(/^\//, '')), 'utf8');
        } catch {
          pagesOk = false;
          continue;
        }
        const importsShared = /from\s+['"]\.\.\/api\/client(?:\.js)?['"]/.test(src);
        const bareAxios = /from\s+['"]axios['"]/.test(src) || /\baxios\.(get|create|request)\s*\(/.test(src);
        if (!importsShared || bareAxios) pagesOk = false;
      }
      result.pagesUseSharedApi = pagesOk;
    } finally {
      await server.close();
    }
  } catch (err) {
    result.error = err.message;
  }
  return result;
}

export function writeJson(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify(data, null, 2));
}
