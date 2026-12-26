'use strict';

const path = require('node:path');
const express = require('express');
const {
  ServiceError,
  listMigratedMembers,
  getMigratedMember,
  countLegacyMembers,
  compareBeforeAfter,
  createMember,
  runMigration,
  migrationStatus,
  migrationTablesExist,
} = require('./member-service');

function vendorFile(pkg, file) {
  const pkgDir = path.dirname(require.resolve(`${pkg}/package.json`));
  return path.join(pkgDir, 'umd', file);
}

function createSolutionApp({ db, migrationsDir }) {
  const app = express();
  app.disable('x-powered-by');
  app.use(express.json());

  app.get('/api/health', (req, res) => {
    res.json({
      status: 'ok',
      mode: 'migrated',
      migrationApplied: migrationStatus(db).applied,
    });
  });

  app.get('/api/members', (req, res) => {
    const legacyCount = countLegacyMembers(db);
    if (!migrationTablesExist(db)) {
      return res.json({
        members: [],
        meta: {
          count: 0,
          source: 'migrated',
          legacyCount,
          unmigratedCount: legacyCount,
          migrationApplied: false,
        },
      });
    }
    const members = listMigratedMembers(db);
    return res.json({
      members,
      meta: {
        count: members.length,
        source: 'migrated',
        legacyCount,
        unmigratedCount: legacyCount - members.length,
        migrationApplied: true,
      },
    });
  });

  app.get('/api/members/compare', (req, res) => {
    res.json(compareBeforeAfter(db));
  });

  app.get('/api/members/:id', (req, res) => {
    const id = Number.parseInt(req.params.id, 10);
    if (!Number.isInteger(id) || id <= 0) {
      return res.status(400).json({ error: 'invalid_member_id' });
    }
    if (!migrationTablesExist(db)) {
      return res.status(409).json({ error: 'migration_not_applied' });
    }
    const member = getMigratedMember(db, id);
    if (!member) return res.status(404).json({ error: 'member_not_found' });
    return res.json({ member });
  });

  app.post('/api/members', (req, res, next) => {
    try {
      if (!migrationTablesExist(db)) {
        throw new ServiceError(409, 'migration_not_applied', '请先执行 POST /api/migrations/run');
      }
      const member = createMember(db, req.body);
      return res.status(201).json({ member });
    } catch (err) {
      return next(err);
    }
  });

  app.get('/api/migrations/status', (req, res) => {
    res.json(migrationStatus(db));
  });

  app.post('/api/migrations/run', (req, res, next) => {
    try {
      const result = runMigration(db, migrationsDir);
      return res.json({ ok: true, ...result });
    } catch (err) {
      return next(err);
    }
  });

  app.get('/vendor/react.js', (req, res) =>
    res.sendFile(vendorFile('react', 'react.production.min.js'))
  );
  app.get('/vendor/react-dom.js', (req, res) =>
    res.sendFile(vendorFile('react-dom', 'react-dom.production.min.js'))
  );

  const clientDir = path.join(__dirname, '..', 'client');
  app.use(express.static(clientDir));
  app.get('/', (req, res) => res.sendFile(path.join(clientDir, 'index.html')));

  // eslint-disable-next-line no-unused-vars
  app.use((err, req, res, next) => {
    if (err instanceof ServiceError) {
      return res.status(err.status).json({ error: err.code, message: err.message });
    }
    if (err.type === 'entity.parse.failed') {
      return res.status(400).json({ error: 'invalid_json', message: '请求体不是合法 JSON' });
    }
    if (err.code && String(err.code).startsWith('SQLITE_CONSTRAINT')) {
      return res.status(422).json({ error: 'migration_failed', message: err.message });
    }
    return res.status(500).json({ error: 'internal_error', message: err.message });
  });

  return app;
}

module.exports = { createSolutionApp };
