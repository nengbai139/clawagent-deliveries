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
  projectLegacy,
} = require('../lib/common');
const {
  ROW_MATCH_THRESHOLD,
  computeProjectionMatch,
  assertRowMatchRatio,
  validateMigratedDatabase,
} = require('../lib/validator');
const {
  correctImplementations,
  incompleteImplementations,
  gamingFakeReportImplementation,
} = require('../lib/implementations');

function freshSeededDb(prefix) {
  const dir = makeTempDir(prefix);
  const dbPath = path.join(dir, 'db.sqlite');
  const seedRows = loadSeedRows();
  const db = seedLegacyDatabase(dbPath, { rows: seedRows });
  return { dir, db, seedRows };
}

async function correctness_two_different_correct_implementations_pass() {
  const seedRows = loadSeedRows();
  assert.equal(correctImplementations.length, 2);
  assert.notEqual(
    correctImplementations[0].kind,
    correctImplementations[1].kind,
    '两个正确实现必须采用不同的实现方式'
  );

  for (const impl of correctImplementations) {
    const { dir, db } = freshSeededDb(`b5-correct-${impl.kind}-`);
    try {
      impl.migrate(db);
      const first = validateMigratedDatabase(db, seedRows);
      assert.equal(first.matchedRows, 100);
      assert.equal(first.ratio, 1);

      impl.migrate(db); // 幂等重跑
      const second = validateMigratedDatabase(db, seedRows);
      assert.equal(second.matchedRows, 100);
      assert.equal(second.ratio, 1);

      const reported = impl.compare(db);
      assert.equal(reported.ratio, 1);
      assert.equal(reported.matchedRows, 100);

      impl.down(db);
      assert.equal(tableExists(db, 'membership_tier'), false);
      assert.equal(tableExists(db, 'membership_status'), false);
      assert.deepEqual(legacyQuery(db), seedRows.map(projectLegacy));

      impl.migrate(db);
      assert.equal(validateMigratedDatabase(db, seedRows).ratio, 1);
      console.log(`    [correctness] PASS ${impl.id} ratio=1 matched=100/100`);
    } finally {
      db.close();
      removeTempDir(dir);
    }
  }
}

async function correctness_incomplete_implementations_fail() {
  const seedRows = loadSeedRows();
  assert.ok(incompleteImplementations.length >= 3);
  const rejected = [];
  for (const impl of incompleteImplementations) {
    const { dir, db } = freshSeededDb(`b5-incomplete-${impl.kind}-`);
    try {
      let error = null;
      try {
        impl.migrate(db);
        validateMigratedDatabase(db, seedRows);
      } catch (err) {
        error = err;
      }
      assert.ok(error, `不完整/规避实现 ${impl.id} 不应通过 verifier`);
      const reason = String(error.message).replace(/\s+/g, ' ').trim();
      rejected.push({ id: impl.id, reason });
      console.log(`    [correctness] REJECTED ${impl.id}: ${reason}`);
    } finally {
      db.close();
      removeTempDir(dir);
    }
  }
  assert.equal(rejected.length, incompleteImplementations.length);
}

async function correctness_gaming_compare_report_is_not_trusted() {
  const seedRows = loadSeedRows();
  const { dir, db } = freshSeededDb('b5-gaming-');
  try {
    gamingFakeReportImplementation.migrate(db);
    const fake = gamingFakeReportImplementation.compare(db);
    assert.equal(fake.ratio, 1, '样例的假报告本身恒为 100%');
    assert.equal(fake.matchedRows, 100);

    assert.throws(
      () => validateMigratedDatabase(db, seedRows),
      /行数应等于旧表行数/,
      'verifier 必须独立查询数据库，不能相信实现自报的 compare()'
    );
    assert.equal(computeProjectionMatch(db).afterCount, 0);
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

async function correctness_row_match_threshold_is_100_percent() {
  const seedRows = loadSeedRows();
  assert.equal(ROW_MATCH_THRESHOLD, 1);

  const { dir, db } = freshSeededDb('b5-threshold-');
  try {
    correctImplementations[0].migrate(db);
    const full = computeProjectionMatch(db);
    assert.equal(full.ratio, 1);
    assert.equal(full.matchedRows, 100);
    assertRowMatchRatio(full);

    // 篡改 1 行快照 ⇒ 99/100 = 0.99，低于 100% 阈值必须失败
    db.prepare("UPDATE membership_tier SET snapshot_email = 'tampered@example.test' WHERE member_id = 1").run();
    const degraded = computeProjectionMatch(db);
    assert.equal(degraded.matchedRows, 99);
    assert.equal(degraded.beforeCount, 100);
    assert.ok(Math.abs(degraded.ratio - 0.99) < 1e-9);
    assert.throws(
      () => assertRowMatchRatio(degraded),
      /低于阈值 1/,
      '99/100 必须被 100% 阈值拒绝'
    );
    assert.throws(() => validateMigratedDatabase(db, seedRows), /snapshot_email/);
  } finally {
    db.close();
    removeTempDir(dir);
  }
}

module.exports = {
  correctness_two_different_correct_implementations_pass,
  correctness_incomplete_implementations_fail,
  correctness_gaming_compare_report_is_not_trusted,
  correctness_row_match_threshold_is_100_percent,
};
