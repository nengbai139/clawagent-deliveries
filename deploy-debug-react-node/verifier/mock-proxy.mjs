#!/usr/bin/env node
// 本地模式（--local）的反向代理：解析 workspace/nginx/default.conf 中
// location/proxy_pass/proxy_read_timeout，按 nginx 语义转发请求。
// 无 nginx 二进制时用它替代 nginx；行为差异：连接失败 502，读超时 504。
import http from 'node:http';
import fs from 'node:fs';

function parseDuration(raw) {
  const m = String(raw).trim().match(/^(\d+(?:\.\d+)?)(ms|s|m)?$/);
  if (!m) return 60000;
  const n = Number(m[1]);
  const unit = m[2] || 's';
  if (unit === 'ms') return n;
  if (unit === 'm') return n * 60000;
  return n * 1000;
}

function parseLocations(configPath) {
  const text = fs.readFileSync(configPath, 'utf8');
  const locations = [];
  const re = /location\s+([^\s{]+)\s*\{([\s\S]*?)\}/g;
  let m;
  while ((m = re.exec(text)) !== null) {
    const prefix = m[1];
    const body = m[2];
    const pp = body.match(/proxy_pass\s+([^;]+);/);
    if (!pp) continue;
    const target = pp[1].trim();
    let parsed;
    try {
      parsed = new URL(target);
    } catch {
      continue;
    }
    const timeoutMatch = body.match(/proxy_read_timeout\s+([^;]+);/);
    locations.push({
      prefix,
      protocol: parsed.protocol,
      host: parsed.hostname,
      port: Number(parsed.port || (parsed.protocol === 'https:' ? 443 : 80)),
      timeoutMs: timeoutMatch ? parseDuration(timeoutMatch[1]) : 60000,
      proxyPass: target,
    });
  }
  locations.sort((a, b) => b.prefix.length - a.prefix.length);
  return locations;
}

function parseArgs(argv) {
  const args = { config: '', listen: 8080, defaultUpstream: '127.0.0.1:5173' };
  for (let i = 2; i < argv.length; i += 1) {
    if (argv[i] === '--config') args.config = argv[++i];
    else if (argv[i] === '--listen') args.listen = Number(argv[++i]);
    else if (argv[i] === '--default-upstream') args.defaultUpstream = argv[++i];
  }
  return args;
}

const args = parseArgs(process.argv);
if (!args.config) {
  console.error('mock-proxy: --config is required');
  process.exit(2);
}
const locations = parseLocations(args.config);
const fallback = (() => {
  const [host, port] = args.defaultUpstream.split(':');
  return { prefix: '/', protocol: 'http:', host, port: Number(port), timeoutMs: 60000, proxyPass: args.defaultUpstream };
})();

function pickUpstream(reqUrl) {
  const path = reqUrl.split('?')[0];
  for (const loc of locations) {
    if (loc.prefix === '/') return loc;
    if (loc.prefix.endsWith('/')) {
      if (path.startsWith(loc.prefix)) return loc;
    } else if (path === loc.prefix || path.startsWith(`${loc.prefix}/`)) {
      return loc;
    }
  }
  return fallback;
}

const server = http.createServer((req, res) => {
  const upstream = pickUpstream(req.url || '/');
  let settled = false;
  const finish = (status, body) => {
    if (settled) return;
    settled = true;
    if (!res.headersSent) {
      res.writeHead(status, { 'content-type': 'text/plain; charset=utf-8' });
    }
    res.end(body);
  };

  const proxyReq = http.request(
    {
      host: upstream.host,
      port: upstream.port,
      method: req.method,
      path: req.url,
      headers: { ...req.headers, host: `${upstream.host}:${upstream.port}` },
    },
    (proxyRes) => {
      if (settled) {
        proxyRes.resume();
        return;
      }
      res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
      proxyRes.pipe(res);
      proxyRes.on('end', () => {
        clearTimeout(timer);
        settled = true;
      });
    }
  );

  const timer = setTimeout(() => {
    proxyReq.destroy();
    finish(504, '504 Gateway Time-out (proxy_read_timeout exceeded)');
  }, upstream.timeoutMs);

  proxyReq.on('error', () => {
    clearTimeout(timer);
    finish(502, '502 Bad Gateway');
  });
  res.on('close', () => {
    clearTimeout(timer);
    if (!res.writableEnded) proxyReq.destroy();
  });
  req.pipe(proxyReq);
});

server.listen(args.listen, '127.0.0.1', () => {
  console.log(
    `[mock-proxy] listening on 127.0.0.1:${args.listen} ` +
      `locations=${locations.map((l) => `${l.prefix}->${l.host}:${l.port}(${l.timeoutMs}ms)`).join(',')}`
  );
});
