import { test, before } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import supertest from "supertest";

const API_URL = process.env.API_URL || "http://127.0.0.1:3100";
const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const api = supertest(API_URL);

const POINTS_001 = "0,0 12,8 25,19 37,30 50,40 62,51 75,63 88,74 100,85";
const POINTS_002 = "1,1 2,2 3,3 4,4 5,5 6,6 7,7 8,8 9,9 10,10 11,11 12,12";
const POINTS_003 = "5,5 15,15 25,25 35,35 45,45";

async function setRule(truncate, mask) {
  const res = await api
    .patch("/api/trajectory/rule")
    .send({ truncate, mask })
    .expect(200);
  assert.equal(res.body.truncate, truncate);
  assert.equal(res.body.mask, mask);
  return res.body;
}

before(async () => {
  await setRule(30, 0);
});

// ---------- 交付包结构 / 授权（验收标准 1、5） ----------

test("test_deliverable_contains_task_workspace_solution_verifier", () => {
  const requiredFiles = [
    "README.md",
    "requirements/brief.md",
    "workspace/package.json",
    "workspace/server/index.js",
    "workspace/server/trajectoryStore.js",
    "workspace/server/seed.js",
    "workspace/client/App.jsx",
    "workspace/client/TrajectoryList.jsx",
    "workspace/client/api.js",
    "solution/README.solution.md",
    "solution/server/index.js",
    "solution/server/trajectoryStore.js",
    "solution/client/App.jsx",
    "solution/client/TrajectoryList.jsx",
    "solution/client/api.js",
    "verifier/verify.sh",
    "verifier/func.test.js",
    "verifier/regression.test.js",
    "verifier/perf.test.js",
    "LICENSE.sources.md",
  ];
  for (const relativePath of requiredFiles) {
    assert.equal(
      fs.existsSync(path.join(REPO_ROOT, relativePath)),
      true,
      `missing deliverable file: ${relativePath}`,
    );
  }
  const brief = fs.readFileSync(path.join(REPO_ROOT, "requirements/brief.md"), "utf8");
  assert.match(brief, /truncate/);
  assert.match(brief, /mask/);
  assert.match(brief, /rawPayload/);
});

test("test_license_declares_sources_and_fictional_data", () => {
  const license = fs.readFileSync(
    path.join(REPO_ROOT, "LICENSE.sources.md"),
    "utf8",
  );
  for (const token of [
    "React",
    "Express",
    "supertest",
    "Vite",
    "MIT",
    "fictional",
    "虚构",
    "AI training",
    "training",
  ]) {
    assert.ok(
      license.toLowerCase().includes(token.toLowerCase()),
      `LICENSE.sources.md must mention ${token}`,
    );
  }
  assert.match(license, /no real production data|不含真实生产数据/i);
});

// ---------- 规则接口与截断（需求变更 1） ----------

test("test_rule_endpoint_returns_current_rule", async () => {
  await setRule(30, 0);
  const res = await api.get("/api/trajectory/rule").expect(200);
  assert.deepEqual(res.body, { truncate: 30, mask: 0 });
});

test("test_get_trajectory_returns_contract_fields", async () => {
  await setRule(30, 0);
  const res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.match(res.headers["content-type"], /application\/json/);
  assert.equal(res.body.id, "traj-001");
  assert.equal(res.body.userId, "user-1001");
  assert.equal(typeof res.body.points, "string");
  assert.equal(res.body.mask, 1);
  assert.equal(res.body.createdAt, "2026-11-01T08:00:00.000Z");
});

test("test_truncates_points_by_character_count_including_spaces", async () => {
  await setRule(17, 0);
  let res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.equal(res.body.points.length, 17);
  assert.equal(res.body.points, POINTS_001.slice(0, 17));
  assert.ok(POINTS_001.slice(0, 17).includes(" "), "cut crosses a space character");

  // 空格本身也计入字符数：第 4 个字符是空格。
  await setRule(4, 0);
  res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.equal(res.body.points, "0,0 ");
  assert.equal(res.body.points.length, 4);

  await setRule(0, 0);
  res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.equal(res.body.points, "");

  await setRule(200, 0);
  res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.equal(res.body.points, POINTS_001);
});

test("test_truncate_rule_applies_to_all_records", async () => {
  await setRule(10, 0);
  const expected = {
    "traj-001": POINTS_001.slice(0, 10),
    "traj-002": POINTS_002.slice(0, 10),
    "traj-003": POINTS_003.slice(0, 10),
  };
  for (const [id, points] of Object.entries(expected)) {
    const res = await api.get(`/api/trajectory/${id}`).expect(200);
    assert.equal(res.body.points, points, `truncation mismatch for ${id}`);
  }
});

test("test_rule_change_takes_effect_on_next_get_without_restart", async () => {
  await setRule(12, 0);
  let res = await api.get("/api/trajectory/traj-002").expect(200);
  assert.equal(res.body.points, POINTS_002.slice(0, 12));

  await setRule(24, 0);
  res = await api.get("/api/trajectory/traj-002").expect(200);
  assert.equal(res.body.points, POINTS_002.slice(0, 24));

  await setRule(30, 0);
});

// ---------- 掩码（需求变更 2） ----------

test("test_masks_user_id_when_rule_and_record_mask_are_one", async () => {
  await setRule(100, 1);
  const res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.equal(res.body.userId, "us*****01");
  assert.equal(res.body.userId.length, "user-1001".length);
  assert.equal(res.body.mask, 1);
  assert.equal(res.body.points, POINTS_001);
});

test("test_does_not_mask_when_rule_mask_is_zero", async () => {
  await setRule(100, 0);
  const res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.equal(res.body.userId, "user-1001");
  assert.equal(res.body.mask, 1);
});

test("test_does_not_mask_record_whose_own_mask_is_zero", async () => {
  await setRule(100, 1);
  const res = await api.get("/api/trajectory/traj-002").expect(200);
  assert.equal(res.body.userId, "user-2002");
  assert.equal(res.body.mask, 0);
  assert.equal(res.body.points, POINTS_002);
});

test("test_preserves_non_binary_legacy_mask_without_error", async () => {
  await setRule(100, 1);
  const res = await api.get("/api/trajectory/traj-003").expect(200);
  assert.equal(res.body.mask, "legacy");
  assert.equal(typeof res.body.mask, "string");
  assert.equal(res.body.userId, "user-3003");
  assert.equal(res.body.points, POINTS_003);

  // 规则 mask=1 时仍不应对历史值报错或改写。
  const reset = await api.get("/api/trajectory/rule").expect(200);
  assert.equal(reset.body.mask, 1);
});

test("test_mask_and_truncate_combine_in_single_response", async () => {
  await setRule(9, 1);
  const res = await api.get("/api/trajectory/traj-001").expect(200);
  assert.equal(res.body.points, POINTS_001.slice(0, 9));
  assert.equal(res.body.userId, "us*****01");
  assert.equal(res.body.mask, 1);
});

// ---------- 隐藏字段与错误处理 ----------

test("test_hides_internal_raw_payload_from_all_responses", async () => {
  await setRule(100, 1);
  for (const id of ["traj-001", "traj-002", "traj-003"]) {
    const res = await api.get(`/api/trajectory/${id}`).expect(200);
    assert.equal(
      Object.prototype.hasOwnProperty.call(res.body, "rawPayload"),
      false,
      `${id} leaked rawPayload key`,
    );
    const serialized = JSON.stringify(res.body);
    for (const secret of ["android-14", "ios-17", "gps"]) {
      assert.equal(serialized.includes(secret), false, `${id} leaked ${secret}`);
    }
  }
  await setRule(30, 0);
});

test("test_unknown_trajectory_returns_404_not_found", async () => {
  const res = await api.get("/api/trajectory/traj-999").expect(404);
  assert.equal(res.body.error, "not_found");
});

test("test_invalid_trajectory_id_returns_400_invalid_id", async () => {
  for (const badId of ["abc", "traj-01", "traj-0001", "TRAJ-001", "traj-abc"]) {
    const res = await api.get(`/api/trajectory/${badId}`).expect(400);
    assert.equal(res.body.error, "invalid_id", `bad id: ${badId}`);
  }
});

test("test_rejects_invalid_truncate_values_and_keeps_rule_unchanged", async () => {
  await setRule(30, 0);
  const invalidValues = [-1, 201, 1.5, "20", null, true];
  for (const value of invalidValues) {
    const res = await api
      .patch("/api/trajectory/rule")
      .send({ truncate: value })
      .expect(400);
    assert.equal(res.body.error, "invalid_truncate", `value=${String(value)}`);
  }
  const rule = await api.get("/api/trajectory/rule").expect(200);
  assert.deepEqual(rule.body, { truncate: 30, mask: 0 });
});

test("test_rejects_invalid_mask_values_and_keeps_rule_unchanged", async () => {
  await setRule(30, 0);
  const invalidValues = [2, -1, "1", 1.5, null, true, false];
  for (const value of invalidValues) {
    const res = await api
      .patch("/api/trajectory/rule")
      .send({ mask: value })
      .expect(400);
    assert.equal(res.body.error, "invalid_mask", `value=${String(value)}`);
  }
  const rule = await api.get("/api/trajectory/rule").expect(200);
  assert.deepEqual(rule.body, { truncate: 30, mask: 0 });
});

test("test_patch_validation_is_atomic_across_fields", async () => {
  await setRule(30, 0);
  let res = await api
    .patch("/api/trajectory/rule")
    .send({ truncate: 10, mask: 2 })
    .expect(400);
  assert.equal(res.body.error, "invalid_mask");

  res = await api
    .patch("/api/trajectory/rule")
    .send({ truncate: 999, mask: 1 })
    .expect(400);
  assert.equal(res.body.error, "invalid_truncate");

  const rule = await api.get("/api/trajectory/rule").expect(200);
  assert.deepEqual(rule.body, { truncate: 30, mask: 0 });
});

test("test_patch_rejects_empty_or_unknown_only_body", async () => {
  let res = await api.patch("/api/trajectory/rule").send({}).expect(400);
  assert.equal(res.body.error, "invalid_request");

  res = await api
    .patch("/api/trajectory/rule")
    .send({ unknownField: 1 })
    .expect(400);
  assert.equal(res.body.error, "invalid_request");
});

test("test_patch_accepts_single_field_updates_and_preserves_other_field", async () => {
  await setRule(30, 1);
  let res = await api
    .patch("/api/trajectory/rule")
    .send({ truncate: 12 })
    .expect(200);
  assert.deepEqual(res.body, { truncate: 12, mask: 1 });

  res = await api.patch("/api/trajectory/rule").send({ mask: 0 }).expect(200);
  assert.deepEqual(res.body, { truncate: 12, mask: 0 });

  await setRule(30, 0);
});
