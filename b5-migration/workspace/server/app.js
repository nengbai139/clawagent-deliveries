'use strict';

const path = require('node:path');
const express = require('express');
const { listMembers, getMember, countMembers } = require('./legacy-queries');

function vendorFile(pkg, file) {
  const pkgDir = path.dirname(require.resolve(`${pkg}/package.json`));
  return path.join(pkgDir, 'umd', file);
}

function createLegacyApp({ db }) {
  const app = express();
  app.disable('x-powered-by');
  app.use(express.json());

  app.get('/api/health', (req, res) => {
    res.json({ status: 'ok', mode: 'legacy', members: countMembers(db) });
  });

  app.get('/api/members', (req, res) => {
    const members = listMembers(db);
    res.json({ members, meta: { count: members.length, source: 'legacy' } });
  });

  app.get('/api/members/:id', (req, res) => {
    const id = Number.parseInt(req.params.id, 10);
    if (!Number.isInteger(id) || id <= 0) {
      return res.status(400).json({ error: 'invalid_member_id' });
    }
    const member = getMember(db, id);
    if (!member) return res.status(404).json({ error: 'member_not_found' });
    return res.json({ member });
  });

  app.use('/vendor', express.static(path.join(__dirname, '..', 'vendor')));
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
    res.status(500).json({ error: 'internal_error', message: err.message });
  });

  return app;
}

module.exports = { createLegacyApp };
