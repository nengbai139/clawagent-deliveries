import { test, before } from "node:test";
import assert from "node:assert/strict";
import { performance } from "node:perf_hooks";
import supertest from "supertest";

const API_URL = process.env.API_URL || "http://127.0.0.1:3100";
const api = supertest(API_URL);

const P95_THRESHOLD_MS = Number(process.env.PERF_P95_MS || 250);
const REQUESTS_PER_ROUND = Number(process.env.PERF_REQUESTS || 200);
const CONCURRENCY = Number(process.env.PERF_CONCURRENCY || 10);
const ROUNDS = Number(process.env.PERF_ROUNDS || 3);
const IDS = ["traj-001", "traj-002", "traj-003"];

async function runRound(roundIndex) {
  const durations = [];
  let errors = 0;
  let next = 0;

  async function worker() {
    for (;;) {
      const i = next;
      next += 1;
      if (i >= REQUESTS_PER_ROUND) return;
      const id = IDS[(i + roundIndex) % IDS.length];
      const started = performance.now();
      let status = 0;
      try {
        const res = await api.get(`/api/trajectory/${id}`);
        status = res.status;
      } catch {
        status = 0;
      }
      durations.push(performance.now() - started);
      if (status < 200 || status >= 300) errors += 1;
    }
  }

  await Promise.all(
    Array.from({ length: Math.min(CONCURRENCY, REQUESTS_PER_ROUND) }, worker),
  );

  durations.sort((a, b) => a - b);
  // P95 口径：升序排列后第 ceil(0.95 * N) 个（1-based）响应时间。
  const p95Index = Math.min(
    durations.length - 1,
    Math.ceil(0.95 * durations.length) - 1,
  );
  const p95 = durations[p95Index];
  return {
    p95,
    errorRate: errors / durations.length,
    errors,
    total: durations.length,
  };
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
}

before(async () => {
  await api
    .patch("/api/trajectory/rule")
    .send({ truncate: 30, mask: 0 })
    .expect(200);
});

test("test_get_p95_within_threshold_with_zero_errors_across_three_rounds", async () => {
  const roundResults = [];
  for (let round = 0; round < ROUNDS; round += 1) {
    roundResults.push(await runRound(round));
  }

  const p95s = roundResults.map((r) => r.p95);
  const medianP95 = median(p95s);
  const totalErrors = roundResults.reduce((sum, r) => sum + r.errors, 0);
  const totalRequests = roundResults.reduce((sum, r) => sum + r.total, 0);

  console.log(
    `[perf] rounds=${ROUNDS} requestsPerRound=${REQUESTS_PER_ROUND} concurrency=${CONCURRENCY} ` +
      `p95Ms=[${p95s.map((v) => v.toFixed(2)).join(", ")}] medianP95Ms=${medianP95.toFixed(2)} ` +
      `thresholdMs=${P95_THRESHOLD_MS} errors=${totalErrors}/${totalRequests} ` +
      `errorRate=${(totalErrors / totalRequests).toFixed(6)}`,
  );

  for (const result of roundResults) {
    assert.equal(result.errorRate, 0, `non-2xx responses observed: ${result.errors}`);
  }
  assert.ok(
    medianP95 <= P95_THRESHOLD_MS,
    `median P95 ${medianP95.toFixed(2)}ms exceeds threshold ${P95_THRESHOLD_MS}ms`,
  );
});
