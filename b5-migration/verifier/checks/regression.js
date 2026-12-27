'use strict';

const path = require('node:path');
const {
  assert,
  loadSeedRows,
  makeTempDir,
  removeTempDir,
  seedLegacyDatabase,
  legacyQuery,
  tableExists,
  runUpSql,
  runDownSql,
  withServer,
  httpJson,
  projectLegacy,
} = require('../lib/common');
const { computeProjectionMatch } = require('../lib/validator');
const { createLegacyApp } = require('../../workspace/server/app');
const { createSolutionApp } = require('../../solution/server/app');

function seeded(name = 'db.sqlite') {
  const dir = makeTempDir('b5-regression-');
  const dbPath = path.join(dir, name);
  const seedRows = loadSeedRows();
  const db = seedLegacyDatabase(dbPath, { rows: seedRows });
  return { dir, dbPath, db, seedRows };
}

async function regression_legacy_query_matches_seed_snapshot() {
  const { dir, db, seedRows } = seeded();
  try {
    const rows = legacyQuery(db);
    assert.equal(rows.length, 100);
    assert.deepEqual(rows, seedRows.map(projectLegacy));
    assert.deepEqual(
      rows.filter((r) => r.email === null && r.remark === null).map((r) => r.id),
      [7, 42, 88]
    );
    assert.equal(rows.filter((r) => r.email !== null).length, 97);
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function regression_migrated_projection_matches_legacy_100_percent() {
  const { dir, db, seedRows } = seeded();
  try {
    runUpSql(db);
    const dbMatch = computeProjectionMatch(db);
    assert.equal(dbMatch.beforeCount, 100);
    assert.equal(dbMatch.afterCount, 100);
    assert.equal(dbMatch.matchedRows, 100);
    assert.equal(dbMatch.ratio, 1);
    assert.deepEqual(dbMatch.mismatches, []);

    const tierSnapshotDiff = db
      .prepare(
        `SELECT COUNT(*) AS c
         FROM membership_tier t JOIN members m ON m.id = t.member_id
         WHERE t.snapshot_email IS NOT m.email
            OR t.snapshot_remark IS NOT m.remark
            OR t.legacy_tier IS NOT m.tier
            OR t.tier_code IS NOT UPPER(m.tier)`
      )
      .get().c;
    const statusSnapshotDiff = db
      .prepare(
        `SELECT COUNT(*) AS c
         FROM membership_status s JOIN members m ON m.id = s.member_id
         WHERE s.snapshot_email IS NOT m.email
            OR s.snapshot_remark IS NOT m.remark
            OR s.legacy_status IS NOT m.status
            OR s.status_code IS NOT UPPER(m.status)`
      )
      .get().c;
    assert.equal(tierSnapshotDiff, 0);
    assert.equal(statusSnapshotDiff, 0);

    const app = createSolutionApp({ db });
    await withServer(app, async (baseUrl) => {
      const list = await httpJson(`${baseUrl}/api/members`);
      assert.equal(list.status, 200);
      assert.equal(list.body.members.length, 100);
      const apiProjection = list.body.members.map(projectLegacy);
      assert.deepEqual(apiProjection, seedRows.map(projectLegacy));
      const matched = apiProjection.filter(
        (row, i) => JSON.stringify(row) === JSON.stringify(seedRows[i])
      ).length;
      assert.equal(matched / seedRows.length, 1);
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function regression_down_then_up_preserves_business_data() {
  const { dir, db, seedRows } = seeded();
  try {
    const before = legacyQuery(db);
    runUpSql(db);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 100);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 100);

    runDownSql(db);
    assert.equal(tableExists(db, 'membership_tier'), false);
    assert.equal(tableExists(db, 'membership_status'), false);
    const afterDown = legacyQuery(db);
    assert.deepEqual(afterDown, before);
    assert.deepEqual(afterDown, seedRows.map(projectLegacy));

    runUpSql(db);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 100);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 100);
    const match = computeProjectionMatch(db);
    assert.equal(match.matchedRows, 100);
    assert.equal(match.ratio, 1);

    runUpSql(db);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_tier').get().c, 100);
    assert.equal(db.prepare('SELECT COUNT(*) AS c FROM membership_status').get().c, 100);
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function regression_missing_optional_fields_not_fabricated() {
  const { dir, db, seedRows } = seeded();
  try {
    runUpSql(db);
    const missingIds = [7, 42, 88];
    const rawMissing = db
      .prepare('SELECT id, email, remark FROM members WHERE email IS NULL OR remark IS NULL ORDER BY id')
      .all();
    assert.deepEqual(rawMissing.map((r) => r.id), missingIds);
    assert.ok(rawMissing.every((r) => r.email === null && r.remark === null));

    const tierNulls = db
      .prepare('SELECT member_id FROM membership_tier WHERE snapshot_email IS NULL OR snapshot_remark IS NULL ORDER BY member_id')
      .all();
    const statusNulls = db
      .prepare('SELECT member_id FROM membership_status WHERE snapshot_email IS NULL OR snapshot_remark IS NULL ORDER BY member_id')
      .all();
    assert.deepEqual(tierNulls.map((r) => r.member_id), missingIds);
    assert.deepEqual(statusNulls.map((r) => r.member_id), missingIds);

    const fabricated = db
      .prepare(
        `SELECT COUNT(*) AS c FROM membership_tier
         WHERE snapshot_email IN ('', 'null', 'undefined', 'N/A', 'unknown')
            OR snapshot_remark IN ('', 'null', 'undefined', 'N/A', 'unknown')`
      )
      .get().c;
    assert.equal(fabricated, 0);

    const app = createSolutionApp({ db });
    await withServer(app, async (baseUrl) => {
      for (const id of missingIds) {
        const res = await httpJson(`${baseUrl}/api/members/${id}`);
        assert.equal(res.status, 200);
        assert.equal(res.body.member.email, null);
        assert.equal(res.body.member.remark, null);
      }
      const present = await httpJson(`${baseUrl}/api/members/1`);
      assert.equal(present.status, 200);
      assert.equal(present.body.member.email, seedRows[0].email);
      assert.equal(present.body.member.remark, seedRows[0].remark);
      assert.ok(present.body.member.email.length > 0);
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function regression_solution_preserves_legacy_api_fields() {
  const { dir, db, seedRows } = seeded();
  try {
    let baseline;
    await withServer(createLegacyApp({ db }), async (baseUrl) => {
      const res = await httpJson(`${baseUrl}/api/members`);
      assert.equal(res.status, 200);
      baseline = res.body.members;
    });
    assert.equal(baseline.length, 100);
    assert.deepEqual(baseline, seedRows.map(projectLegacy));

    runUpSql(db);

    await withServer(createLegacyApp({ db }), async (baseUrl) => {
      const res = await httpJson(`${baseUrl}/api/members`);
      assert.equal(res.status, 200);
      assert.deepEqual(res.body.members, baseline);
    });

    await withServer(createSolutionApp({ db }), async (baseUrl) => {
      const res = await httpJson(`${baseUrl}/api/members`);
      assert.equal(res.status, 200);
      assert.deepEqual(res.body.members.map(projectLegacy), baseline);
      for (let i = 0; i < seedRows.length; i += 1) {
        const member = res.body.members[i];
        assert.equal(member.tierCode, seedRows[i].tier.toUpperCase());
        assert.equal(member.statusCode, seedRows[i].status.toUpperCase());
      }
    });
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

module.exports = {
  regression_legacy_query_matches_seed_snapshot,
  regression_migrated_projection_matches_legacy_100_percent,
  regression_down_then_up_preserves_business_data,
  regression_missing_optional_fields_not_fabricated,
  regression_solution_preserves_legacy_api_fields,
};
