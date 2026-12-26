'use strict';

const fs = require('node:fs');
const path = require('node:path');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

const {
  B5_ROOT,
  assert,
  loadSeedRows,
  readText,
  makeTempDir,
  removeTempDir,
  openDb,
  seedLegacyDatabase,
  runUpSql,
  withServer,
  httpJson,
  postJson,
  projectLegacy,
} = require('../lib/common');
const { createLegacyApp } = require('../../workspace/server/app');
const { createSolutionApp } = require('../../solution/server/app');

function makeSeededDb(name = 'db.sqlite') {
  const dir = makeTempDir('b5-functional-');
  const dbPath = path.join(dir, name);
  const seedRows = loadSeedRows();
  const db = seedLegacyDatabase(dbPath, { rows: seedRows });
  return { dir, dbPath, db, seedRows };
}

async function functional_legacy_api_contract() {
  const { dir, db, seedRows } = makeSeededDb();
  try {
    const app = createLegacyApp({ db });
    await withServer(app, async (baseUrl) => {
      const health = await httpJson(`${baseUrl}/api/health`);
      assert.equal(health.status, 200);
      assert.equal(health.body.status, 'ok');
      assert.equal(health.body.mode, 'legacy');
      assert.equal(health.body.members, 100);

      const list = await httpJson(`${baseUrl}/api/members`);
      assert.equal(list.status, 200);
      assert.equal(list.body.meta.source, 'legacy');
      assert.equal(list.body.meta.count, 100);
      assert.equal(list.body.members.length, 100);
      assert.deepEqual(list.body.members, seedRows.map(projectLegacy));

      for (const member of list.body.members) {
        assert.ok(!Object.prototype.hasOwnProperty.call(member, 'tierCode'));
        assert.ok(!Object.prototype.hasOwnProperty.call(member, 'statusCode'));
      }
      const missing = list.body.members.filter((m) => m.email === null).map((m) => m.id);
      assert.deepEqual(missing, [7, 42, 88]);
      for (const id of [7, 42, 88]) {
        const row = list.body.members.find((m) => m.id === id);
        assert.equal(row.email, null);
        assert.equal(row.remark, null);
      }

      const one = await httpJson(`${baseUrl}/api/members/1`);
      assert.equal(one.status, 200);
      assert.deepEqual(one.body.member, projectLegacy(seedRows[0]));
      assert.equal((await httpJson(`${baseUrl}/api/members/9999`)).status, 404);
      assert.equal((await httpJson(`${baseUrl}/api/members/abc`)).status, 400);
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function functional_migrated_api_contract() {
  const { dir, db, seedRows } = makeSeededDb();
  try {
    runUpSql(db);
    const app = createSolutionApp({ db });
    await withServer(app, async (baseUrl) => {
      const health = await httpJson(`${baseUrl}/api/health`);
      assert.equal(health.status, 200);
      assert.equal(health.body.mode, 'migrated');
      assert.equal(health.body.migrationApplied, true);

      const list = await httpJson(`${baseUrl}/api/members`);
      assert.equal(list.status, 200);
      assert.equal(list.body.meta.source, 'migrated');
      assert.equal(list.body.meta.count, 100);
      assert.equal(list.body.meta.legacyCount, 100);
      assert.equal(list.body.meta.unmigratedCount, 0);
      assert.equal(list.body.meta.migrationApplied, true);
      assert.equal(list.body.members.length, 100);

      for (let i = 0; i < seedRows.length; i += 1) {
        const seedRow = seedRows[i];
        const member = list.body.members[i];
        assert.deepEqual(projectLegacy(member), projectLegacy(seedRow));
        assert.equal(member.tierCode, seedRow.tier.toUpperCase());
        assert.equal(member.statusCode, seedRow.status.toUpperCase());
        assert.equal(member.legacyTier, seedRow.tier);
        assert.equal(member.legacyStatus, seedRow.status);
      }
      for (const id of [7, 42, 88]) {
        const row = list.body.members.find((m) => m.id === id);
        assert.equal(row.email, null);
        assert.equal(row.remark, null);
        assert.notEqual(row.email, '');
        assert.notEqual(row.remark, '');
      }

      const compare = await httpJson(`${baseUrl}/api/members/compare`);
      assert.equal(compare.status, 200);
      assert.equal(compare.body.beforeCount, 100);
      assert.equal(compare.body.afterCount, 100);
      assert.equal(compare.body.matchedRows, 100);
      assert.equal(compare.body.ratio, 1);
      assert.deepEqual(compare.body.mismatches, []);

      const status = await httpJson(`${baseUrl}/api/migrations/status`);
      assert.equal(status.status, 200);
      assert.equal(status.body.applied, true);
      assert.deepEqual(status.body.tables, { membership_tier: true, membership_status: true });
      assert.equal(status.body.legacyRows, 100);
      assert.equal(status.body.tierRows, 100);
      assert.equal(status.body.statusRows, 100);

      const one = await httpJson(`${baseUrl}/api/members/7`);
      assert.equal(one.status, 200);
      assert.equal(one.body.member.tierCode, 'GOLD');
      assert.equal(one.body.member.email, null);
      assert.equal((await httpJson(`${baseUrl}/api/members/9999`)).status, 404);
      assert.equal((await httpJson(`${baseUrl}/api/members/abc`)).status, 400);
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function functional_create_member_persists_migrated_fields() {
  const { dir, db, seedRows } = makeSeededDb();
  try {
    runUpSql(db);
    const app = createSolutionApp({ db });
    await withServer(app, async (baseUrl) => {
      const first = await postJson(`${baseUrl}/api/members`, {
        memberNo: 'M-9001',
        name: '新建会员甲',
        tier: 'gold',
        status: 'paused',
        joinedAt: '2026-02-03',
        email: 'new.member@example.test',
        remark: 'created by controlled form',
      });
      assert.equal(first.status, 201);
      assert.equal(first.body.member.id, 101);
      assert.equal(first.body.member.memberNo, 'M-9001');
      assert.equal(first.body.member.tier, 'gold');
      assert.equal(first.body.member.tierCode, 'GOLD');
      assert.equal(first.body.member.status, 'paused');
      assert.equal(first.body.member.statusCode, 'PAUSED');
      assert.equal(first.body.member.email, 'new.member@example.test');
      assert.equal(first.body.member.remark, 'created by controlled form');

      const second = await postJson(`${baseUrl}/api/members`, {
        memberNo: 'M-9002',
        name: '无邮箱会员乙',
        tier: 'silver',
        status: 'active',
        joinedAt: '2026-02-04',
      });
      assert.equal(second.status, 201);
      assert.equal(second.body.member.id, 102);
      assert.equal(second.body.member.email, null);
      assert.equal(second.body.member.remark, null);
      assert.equal(second.body.member.tierCode, 'SILVER');
      assert.equal(second.body.member.statusCode, 'ACTIVE');

      const list = await httpJson(`${baseUrl}/api/members`);
      assert.equal(list.body.members.length, 102);
      assert.equal(list.body.meta.legacyCount, 102);
      assert.equal(list.body.meta.unmigratedCount, 0);

      const compare = await httpJson(`${baseUrl}/api/members/compare`);
      assert.equal(compare.body.beforeCount, 102);
      assert.equal(compare.body.afterCount, 102);
      assert.equal(compare.body.matchedRows, 102);
      assert.equal(compare.body.ratio, 1);

      const tierRows = db.prepare('SELECT * FROM membership_tier ORDER BY member_id').all();
      const statusRows = db.prepare('SELECT * FROM membership_status ORDER BY member_id').all();
      assert.equal(tierRows.length, seedRows.length + 2);
      assert.equal(statusRows.length, seedRows.length + 2);
      assert.equal(new Set(tierRows.map((r) => r.member_id)).size, seedRows.length + 2);
      assert.equal(new Set(statusRows.map((r) => r.member_id)).size, seedRows.length + 2);
      assert.equal(tierRows[100].member_id, 101);
      assert.equal(tierRows[100].tier_code, 'GOLD');
      assert.equal(tierRows[101].snapshot_email, null);
      assert.equal(statusRows[101].snapshot_remark, null);

      const invalidCases = [
        [{ name: 'x', tier: 'gold', status: 'active', joinedAt: '2026-02-05' }, 400],
        [{ memberNo: 'M-9003', tier: 'gold', status: 'active', joinedAt: '2026-02-05' }, 400],
        [{ memberNo: 'M-9003', name: 'x', tier: 'diamond', status: 'active', joinedAt: '2026-02-05' }, 400],
        [{ memberNo: 'M-9003', name: 'x', tier: 'gold', status: 'frozen', joinedAt: '2026-02-05' }, 400],
        [{ memberNo: 'M-9003', name: 'x', tier: 'gold', status: 'active', joinedAt: '2026-02-30' }, 400],
        [{ memberNo: 'M-9003', name: 'x', tier: 'gold', status: 'active', joinedAt: '2026-02-05', email: 'not-an-email' }, 400],
      ];
      for (const [payload, expectedStatus] of invalidCases) {
        const res = await postJson(`${baseUrl}/api/members`, payload);
        assert.equal(res.status, expectedStatus, `invalid payload should be ${expectedStatus}: ${JSON.stringify(payload)}`);
      }

      const duplicate = await postJson(`${baseUrl}/api/members`, {
        memberNo: 'M-9001',
        name: '重复编号',
        tier: 'bronze',
        status: 'active',
        joinedAt: '2026-02-05',
      });
      assert.equal(duplicate.status, 409);
      assert.equal(duplicate.body.error, 'member_no_exists');

      const malformed = await httpJson(`${baseUrl}/api/members`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{"memberNo":',
      });
      assert.equal(malformed.status, 400);
      assert.equal(malformed.body.error, 'invalid_json');

      assert.equal(db.prepare('SELECT COUNT(*) AS c FROM members').get().c, seedRows.length + 2);
      assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, seedRows.length + 2);
      assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, seedRows.length + 2);
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function functional_migration_endpoint_is_idempotent() {
  const { dir, db } = makeSeededDb();
  try {
    const app = createSolutionApp({ db });
    await withServer(app, async (baseUrl) => {
      const before = await httpJson(`${baseUrl}/api/members`);
      assert.equal(before.status, 200);
      assert.equal(before.body.members.length, 0);
      assert.equal(before.body.meta.migrationApplied, false);
      assert.equal(before.body.meta.legacyCount, 100);
      assert.equal(before.body.meta.unmigratedCount, 100);

      const compareBefore = await httpJson(`${baseUrl}/api/members/compare`);
      assert.equal(compareBefore.status, 200);
      assert.equal(compareBefore.body.beforeCount, 100);
      assert.equal(compareBefore.body.afterCount, 0);
      assert.equal(compareBefore.body.matchedRows, 0);
      assert.equal(compareBefore.body.ratio, 0);
      assert.equal(compareBefore.body.mismatches.length, 100);

      const statusBefore = await httpJson(`${baseUrl}/api/migrations/status`);
      assert.equal(statusBefore.body.applied, false);
      assert.deepEqual(statusBefore.body.tables, { membership_tier: false, membership_status: false });
      assert.equal(statusBefore.body.legacyRows, 100);

      const createBefore = await postJson(`${baseUrl}/api/members`, {
        memberNo: 'M-9100',
        name: '未迁移时创建',
        tier: 'gold',
        status: 'active',
        joinedAt: '2026-03-01',
      });
      assert.equal(createBefore.status, 409);
      assert.equal(createBefore.body.error, 'migration_not_applied');

      const run1 = await postJson(`${baseUrl}/api/migrations/run`, {});
      assert.equal(run1.status, 200);
      assert.equal(run1.body.ok, true);
      assert.equal(run1.body.applied, true);
      assert.equal(run1.body.legacyRows, 100);
      assert.equal(run1.body.tierRows, 100);
      assert.equal(run1.body.statusRows, 100);
      assert.equal(run1.body.compare.ratio, 1);
      assert.equal(run1.body.compare.matchedRows, 100);

      const run2 = await postJson(`${baseUrl}/api/migrations/run`, {});
      assert.equal(run2.status, 200);
      assert.equal(run2.body.applied, true);
      assert.equal(run2.body.tierRows, 100);
      assert.equal(run2.body.statusRows, 100);
      assert.equal(run2.body.compare.ratio, 1);

      const after = await httpJson(`${baseUrl}/api/members`);
      assert.equal(after.body.members.length, 100);
      assert.equal(after.body.meta.migrationApplied, true);
      assert.equal(after.body.meta.unmigratedCount, 0);

      const statusAfter = await httpJson(`${baseUrl}/api/migrations/status`);
      assert.equal(statusAfter.body.applied, true);
      assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 100);
      assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 100);
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function functional_client_controlled_form_ssr() {
  const { SolutionMemberConsole } = require('../../solution/client/App.js');
  const { LegacyMemberList } = require('../../workspace/client/App.js');

  const solutionMarkup = renderToStaticMarkup(React.createElement(SolutionMemberConsole));
  assert.match(solutionMarkup, /<form/);
  for (const name of ['memberNo', 'name', 'tier', 'status', 'joinedAt', 'email', 'remark']) {
    assert.ok(
      solutionMarkup.includes(`name="${name}"`),
      `受控表单缺少字段 ${name}`
    );
  }
  assert.ok(solutionMarkup.includes('id="field-memberNo"'));
  assert.ok(solutionMarkup.includes('value=""'), 'memberNo 输入框应受控（value=空串）');
  assert.ok(solutionMarkup.includes('type="submit"'));
  assert.ok(solutionMarkup.includes('迁移前后对比'));

  const solutionSource = readText('solution/client/App.js');
  assert.match(solutionSource, /onChange:\s*handleChange/);
  assert.match(solutionSource, /value:\s*form\[name\]/);
  assert.match(solutionSource, /\/api\/migrations\/run/);
  assert.match(solutionSource, /\/api\/members\/compare/);

  const legacyMarkup = renderToStaticMarkup(React.createElement(LegacyMemberList));
  assert.ok(legacyMarkup.includes('会籍列表（旧实现）'));
  assert.ok(!legacyMarkup.includes('<form'));
  assert.ok(!legacyMarkup.includes('<input'));
  const legacySource = readText('workspace/client/App.js');
  assert.ok(!legacySource.includes('tierCode'));
  assert.ok(!legacySource.includes('statusCode'));
  assert.ok(!legacySource.includes('onChange'));

  const { dir, db } = makeSeededDb();
  try {
    runUpSql(db);
    const app = createSolutionApp({ db });
    await withServer(app, async (baseUrl) => {
      const html = await httpJson(`${baseUrl}/`);
      assert.equal(html.status, 200);
      assert.ok(html.text.includes('/vendor/react.js'));
      assert.ok(html.text.includes('/App.js'));
      const appJs = await httpJson(`${baseUrl}/App.js`);
      assert.equal(appJs.status, 200);
      assert.ok(appJs.text.includes('SolutionMemberConsole'));
      const vendor = await fetch(`${baseUrl}/vendor/react.js`);
      assert.equal(vendor.status, 200);
      assert.ok((await vendor.text()).length > 1000);
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function functional_performance_baseline() {
  const { dir, db, dbPath } = makeSeededDb();
  try {
    const migrationStart = performance.now();
    runUpSql(db);
    const migrationMs = performance.now() - migrationStart;
    assert.ok(migrationMs < 1000, `100 行迁移耗时过高：${migrationMs.toFixed(2)}ms`);

    const app = createSolutionApp({ db });
    await withServer(app, async (baseUrl) => {
      for (let i = 0; i < 3; i += 1) {
        const warm = await httpJson(`${baseUrl}/api/members`);
        assert.equal(warm.status, 200);
      }
      const durations = [];
      for (let i = 0; i < 20; i += 1) {
        const started = performance.now();
        const res = await httpJson(`${baseUrl}/api/members`);
        const elapsed = performance.now() - started;
        assert.equal(res.status, 200);
        assert.equal(res.body.members.length, 100);
        durations.push(elapsed);
      }
      durations.sort((a, b) => a - b);
      const median = durations[Math.floor(durations.length / 2)];
      const p95 = durations[Math.ceil(durations.length * 0.95) - 1];
      assert.ok(median < 500, `GET /api/members 中位耗时过高：${median.toFixed(2)}ms`);
      console.log(
        `    [perf] GET /api/members n=20 median=${median.toFixed(2)}ms p95=${p95.toFixed(2)}ms; migration(100 rows)=${migrationMs.toFixed(2)}ms (db=${path.basename(dbPath)})`
      );
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

function walkFiles(root, skipDirs) {
  const out = [];
  for (const entry of fs.readdirSync(root, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      if (skipDirs.has(entry.name)) continue;
      out.push(...walkFiles(path.join(root, entry.name), skipDirs));
    } else if (entry.isFile()) {
      out.push(path.relative(B5_ROOT, path.join(root, entry.name)).split(path.sep).join('/'));
    }
  }
  return out;
}

async function functional_deliverable_layout_and_license_coverage() {
  const requiredFiles = [
    'README.md',
    'LICENSE.sources.md',
    'package.json',
    'package-lock.json',
    '.gitignore',
    'Dockerfile',
    'docker-compose.yml',
    'seed/legacy_schema.sql',
    'seed/members.seed.json',
    'seed/seed.js',
    'seed/generate-seed-data.js',
    'workspace/package.json',
    'workspace/server/app.js',
    'workspace/server/db.js',
    'workspace/server/index.js',
    'workspace/server/legacy-queries.js',
    'workspace/client/App.js',
    'workspace/client/index.html',
    'workspace/client/index.js',
    'solution/package.json',
    'solution/server/app.js',
    'solution/server/db.js',
    'solution/server/index.js',
    'solution/server/member-service.js',
    'solution/client/App.js',
    'solution/client/index.html',
    'solution/client/index.js',
    'solution/migrations/up.sql',
    'solution/migrations/down.sql',
    'solution/migrations/run.js',
    'verifier/verify.js',
    'verifier/checks/functional.js',
    'verifier/checks/regression.js',
    'verifier/checks/migration.js',
    'verifier/checks/correctness.js',
    'verifier/lib/common.js',
    'verifier/lib/validator.js',
    'verifier/lib/implementations.js',
  ];
  for (const rel of requiredFiles) {
    assert.ok(fs.existsSync(path.join(B5_ROOT, rel)), `缺少交付物文件：${rel}`);
  }

  const readme = readText('README.md');
  for (const keyword of ['任务说明', '快速开始', '验收', '迁移判据', '4101', '4102', 'npm run verify']) {
    assert.ok(readme.includes(keyword), `README.md 缺少内容：${keyword}`);
  }

  const license = readText('LICENSE.sources.md');
  for (const keyword of ['训练', '改写', '虚构', 'MIT', '来源']) {
    assert.ok(license.includes(keyword), `LICENSE.sources.md 缺少说明：${keyword}`);
  }
  const deliverableFiles = walkFiles(B5_ROOT, new Set(['node_modules', 'data', '.git']));
  for (const rel of deliverableFiles) {
    assert.ok(
      license.includes(rel),
      `LICENSE.sources.md 未列出来源/许可证：${rel}`
    );
  }

  const seedRows = loadSeedRows();
  assert.equal(seedRows.length, 100);
  assert.equal(seedRows.filter((r) => r.email === null && r.remark === null).length, 3);
  for (const row of seedRows) {
    assert.ok(row.name.startsWith('虚构会员'), `种子数据必须为虚构姓名：${row.name}`);
    if (row.email !== null) {
      assert.ok(row.email.endsWith('@example.test'), `种子邮箱必须为虚构域名：${row.email}`);
    }
  }
}

module.exports = {
  functional_legacy_api_contract,
  functional_migrated_api_contract,
  functional_create_member_persists_migrated_fields,
  functional_migration_endpoint_is_idempotent,
  functional_client_controlled_form_ssr,
  functional_performance_baseline,
  functional_deliverable_layout_and_license_coverage,
};
