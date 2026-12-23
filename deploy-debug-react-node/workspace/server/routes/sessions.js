'use strict';

const express = require('express');
const fs = require('fs');
const path = require('path');

const router = express.Router();
const SEED_PATH = path.resolve(__dirname, '../../seed-data/sessions.json');
const DEFAULT_SLOW_EVERY = 3;
const DEFAULT_SLOW_LATENCY_MS = 1500;

let requestCount = 0;

function loadSessions() {
  return JSON.parse(fs.readFileSync(SEED_PATH, 'utf8'));
}

// 模拟慢查询：默认每第 3 个 /api/sessions 请求延迟 1.5s。
// 通过 SLOW_EVERY=0 可关闭；SLOW_LATENCY_MS 可调整延迟。
router.use((_req, _res, next) => {
  requestCount += 1;
  const every = Number(process.env.SLOW_EVERY ?? DEFAULT_SLOW_EVERY);
  const latency = Number(process.env.SLOW_LATENCY_MS ?? DEFAULT_SLOW_LATENCY_MS);
  if (every > 0 && requestCount % every === 0) {
    setTimeout(next, latency);
    return;
  }
  next();
});

router.get('/', (_req, res) => {
  res.json(loadSessions());
});

router.get('/:id', (req, res) => {
  const session = loadSessions().find((item) => item.id === req.params.id);
  if (!session) {
    res.status(404).json({ error: 'session_not_found', id: req.params.id });
    return;
  }
  res.json(session);
});

module.exports = router;
