'use strict';

const express = require('express');
const sessionsRouter = require('./routes/sessions');

const DEFAULT_PORT = 3000;
const FALLBACK_HTML =
  '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8" />' +
  '<title>订单会话</title></head><body><div id="root"></div>' +
  '<script type="module" src="/src/main.jsx"></script></body></html>';

function createApp() {
  const app = express();
  app.disable('x-powered-by');
  app.use(express.json());

  // 健康检查放在兜底路由之前，便于运维探测进程存活。
  app.get('/health', (_req, res) => {
    res.json({ status: 'ok', service: 'deploy-debug-server' });
  });

  // BUG（部署缺陷 #1）：SPA 兜底路由注册在 API 路由之前，
  // 所有 GET 请求（含 /api/sessions）都会先被这里拦截。
  app.get('*', (_req, res) => {
    res.status(200).type('html').send(FALLBACK_HTML);
  });

  app.use('/api/sessions', sessionsRouter);

  return app;
}

if (require.main === module) {
  const port = Number(process.env.PORT || DEFAULT_PORT);
  const host = process.env.HOST || '127.0.0.1';
  const app = createApp();
  app.listen(port, host, () => {
    // eslint-disable-next-line no-console
    console.log(`[server] listening on http://${host}:${port}`);
  });
}

module.exports = { createApp };
