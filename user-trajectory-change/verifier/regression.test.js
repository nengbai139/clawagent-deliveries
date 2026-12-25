import { test, before } from "node:test";
import assert from "node:assert/strict";
import supertest from "supertest";

const API_URL = process.env.API_URL || "http://127.0.0.1:3100";
const api = supertest(API_URL);

const POINTS_001 = "0,0 12,8 25,19 37,30 50,40 62,51 75,63 88,74 100,85";
const POINTS_002 = "1,1 2,2 3,3 4,4 5,5 6,6 7,7 8,8 9,9 10,10 11,11 12,12";
const POINTS_003 = "5,5 15,15 25,25 35,35 45,45";
const LEGACY_KEYS = ["id", "userId", "points", "mask", "createdAt"];

async function setRule(truncate, mask) {
  const res = await api
    .patch("/api/trajectory/rule")
    .send({ truncate, mask })
    .expect(200);
  assert.deepEqual(res.body, { truncate, mask });
}

function assertLegacyShape(body, id) {
  assert.equal(body.id, id);
  for (const key of LEGACY_KEYS) {
    assert.equal(
      Object.prototype.hasOwnProperty.call(body, key),
      true,
      `${id} response must keep legacy field ${key}`,
    );
  }
}

before(async () => {
  await setRule(30, 0);
});

test("test_legacy_get_fields_and_status_codes_unchanged", async () => {
  const ok = await api.get("/api/trajectory/traj-001").expect(200);
  assertLegacyShape(ok.body, "traj-001");
  assert.equal(ok.body.userId, "user-1001");
  assert.equal(ok.body.points, POINTS_001.slice(0, 30));

  const missing = await api.get("/api/trajectory/traj-999").expect(404);
  assert.equal(missing.body.error, "not_found");

  const bad = await api.get("/api/trajectory/not-an-id").expect(400);
  assert.equal(bad.body.error, "invalid_id");
});

test("test_legacy_truncate_only_patch_keeps_response_shape", async () => {
  await setRule(30, 0);
  const patched = await api
    .patch("/api/trajectory/rule")
    .send({ truncate: 20 })
    .expect(200);
  assert.deepEqual(patched.body, { truncate: 20, mask: 0 });

  const res = await api.get("/api/trajectory/traj-001").expect(200);
  assertLegacyShape(res.body, "traj-001");
  assert.equal(res.body.points, POINTS_001.slice(0, 20));
  assert.equal(res.body.userId, "user-1001");
});

test("test_truncate_update_preserves_existing_mask_rule", async () => {
  await setRule(30, 1);
  const patched = await api
    .patch("/api/trajectory/rule")
    .send({ truncate: 18 })
    .expect(200);
  assert.deepEqual(patched.body, { truncate: 18, mask: 1 });

  const res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.equal(res.body.points, POINTS_001.slice(0, 18));
  assert.equal(res.body.userId, "us*****01");
});

test("test_rule_change_does_not_mutate_stored_records", async () => {
  await setRule(30, 0);
  const baseline = (await api.get("/api/trajectory/traj-001").expect(200)).body;

  await setRule(8, 1);
  const changed = (await api.get("/api/trajectory/traj-001").expect(200)).body;
  assert.equal(changed.points, POINTS_001.slice(0, 8));
  assert.equal(changed.userId, "us*****01");

  // 切回初始规则后，记录内容应完全恢复（说明规则变更没有回写原始记录）。
  await setRule(30, 0);
  const restored = (await api.get("/api/trajectory/traj-001").expect(200)).body;
  assert.deepEqual(restored, baseline);
  assert.equal(restored.points, POINTS_001.slice(0, 30));

  // 历史 mask 原值在所有规则切换后保持不变。
  for (const rule of [
    { truncate: 30, mask: 0 },
    { truncate: 10, mask: 1 },
    { truncate: 200, mask: 1 },
  ]) {
    await setRule(rule.truncate, rule.mask);
    const legacy = await api.get("/api/trajectory/traj-003").expect(200);
    assert.equal(legacy.body.mask, "legacy");
    assert.equal(legacy.body.userId, "user-3003");
  }
});

test("test_old_records_use_current_rule_without_backfill", async () => {
  await setRule(12, 1);

  const earlier = await api.get("/api/trajectory/traj-002").expect(200);
  assert.equal(earlier.body.points, POINTS_002.slice(0, 12));
  assert.equal(earlier.body.userId, "user-2002");
  assert.equal(earlier.body.mask, 0);

  const third = await api.get("/api/trajectory/traj-003").expect(200);
  assert.equal(third.body.points, POINTS_003.slice(0, 12));
  assert.equal(third.body.mask, "legacy");

  // 规则变更不补造新记录。
  for (const id of ["traj-000", "traj-004", "traj-005"]) {
    const res = await api.get(`/api/trajectory/${id}`).expect(404);
    assert.equal(res.body.error, "not_found");
  }
});

test("test_repeated_rule_changes_are_idempotent", async () => {
  const sequence = [
    [15, 0],
    [15, 1],
    [45, 1],
    [45, 0],
    [30, 0],
  ];
  for (const [truncate, mask] of sequence) {
    await setRule(truncate, mask);
    const res = await api.get("/api/trajectory/traj-001").expect(200);
    assert.equal(res.body.points, POINTS_001.slice(0, truncate));
    assert.equal(
      res.body.userId,
      mask === 1 ? "us*****01" : "user-1001",
      `mask=${mask}`,
    );
  }
});

test("test_rule_route_is_not_shadowed_by_trajectory_id_route", async () => {
  const res = await api.get("/api/trajectory/rule").expect(200);
  assert.equal(typeof res.body.truncate, "number");
  assert.equal(typeof res.body.mask, "number");
  assert.equal(res.body.id, undefined);
});

test("test_invalid_patch_does_not_break_following_legacy_request", async () => {
  await setRule(30, 0);
  await api.patch("/api/trajectory/rule").send({ truncate: -5 }).expect(400);
  const res = await api.get("/api/trajectory/traj-002").expect(200);
  assert.equal(res.body.points, POINTS_002.slice(0, 30));
});
