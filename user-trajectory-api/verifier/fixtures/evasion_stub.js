#!/usr/bin/env node
/**
 * 规避测试夹具（硬编码 stub 服务）：只对 /health 返回 200，其余接口一律返回
 * 固定 200 JSON —— 用来证明 verifier 不会放过「不实现契约、写死响应」的实现。
 *
 * 用法（在 user-trajectory-api/ 下）：
 *   node verifier/run_cases.mjs --server-dir verifier/fixtures --server-entry evasion_stub.js \
 *     --client-dir workspace/client --deps-client workspace/client \
 *     --target-label evasion-stub --report /tmp/evasion-stub.report.md
 */
const http = require('node:http');

const port = Number(process.env.PORT || 0);
const server = http.createServer((req, res) => {
  res.setHeader('Content-Type', 'application/json');
  if ((req.url || '').startsWith('/health')) {
    res.writeHead(200);
    res.end(JSON.stringify({ status: 'ok' }));
    return;
  }
  res.writeHead(200);
  res.end(JSON.stringify({ ok: true }));
});
server.listen(port, '127.0.0.1', () => {
  process.stdout.write(`evasion_stub listening on ${port}\n`);
});
