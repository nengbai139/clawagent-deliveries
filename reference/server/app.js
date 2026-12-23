import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { PROJECT_ROOT } from './db.js';
import { createOrdersRouter } from './routes/orders.js';
import { createTtlCache } from './cache.js';

export function createApp({ db, tracer = null, cache = null, projectRoot = PROJECT_ROOT }) {
  const effectiveCache = cache === null ? createTtlCache() : cache;
  const app = express();
  app.disable('x-powered-by');
  app.use(express.json({ limit: '16kb' }));

  app.get('/api/health', (req, res) => {
    res.json({ status: 'ok' });
  });

  app.get('/api/_diag', (req, res) => {
    const base = tracer ? tracer.diag() : { totalQueries: null, lastRequest: null };
    res.json({ ...base, cache: effectiveCache && effectiveCache.stats ? effectiveCache.stats() : null });
  });

  // Record how many SQL statements each /api request executes.
  app.use('/api', (req, res, next) => {
    if (!tracer || req.path === '/_diag' || req.path === '/health') return next();
    tracer.reset();
    next();
    tracer.setLastRequest({
      method: req.method,
      path: req.originalUrl.split('?')[0],
      query: req.query,
      ...tracer.snapshot()
    });
  });

  app.use('/api/orders', createOrdersRouter({ db, cache: effectiveCache }));

  const distDir = path.join(projectRoot, 'dist');
  if (fs.existsSync(path.join(distDir, 'index.html'))) {
    app.use(express.static(distDir));
    app.get('*', (req, res, next) => {
      if (req.path.startsWith('/api/')) return next();
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  app.use((req, res) => {
    res.status(404).json({ error: 'not_found' });
  });

  // eslint-disable-next-line no-unused-vars
  app.use((err, req, res, next) => {
    if (err && err.type === 'entity.parse.failed') {
      return res.status(400).json({ error: 'invalid_json' });
    }
    console.error('[server] unhandled error:', err);
    res.status(500).json({ error: 'internal_error' });
  });

  return app;
}
