'use strict';

const assert = require('assert');
const harness = require('../lib/harness');
const { Recorder } = require('../lib/recorder');
const { config } = require('../lib/config');

function nowMs() {
  return Number(process.hrtime.bigint()) / 1e6;
}

function callCreate(service, input) {
  return Promise.resolve().then(() => service.createMember(input));
}

async function run(candidate, seed) {
  const rec = new Recorder('concurrency');
  let store = null;
  let service = candidate.service;

  await rec.step('concurrency.setup_migration_and_bind', async () => {
    store = harness.createStore([]);
    await candidate.up(store, seed);
    await candidate.service.bindStore(store);
    return `rows=${(await store.findAll()).length}`;
  });

  store.resetConcurrencyMetric();
  const startedAt = nowMs();

  for (let round = 1; round <= config.concurrencyRounds; round += 1) {
    await rec.step(`concurrency.same_code_single_winner_round_${round}`, async () => {
      const code = `M-CONC-19995-${round}`;
      const beforeRows = (await store.findAll()).length;
      const attempts = Array.from({ length: config.concurrencyWorkers }, (_, index) =>
        callCreate(service, {
          memberCode: code,
          name: `并发样例${round}-${index}（虚构）`,
          level: 'silver',
        })
      );
      const settled = await Promise.allSettled(attempts);
      const fulfilled = settled.filter((item) => item.status === 'fulfilled');
      const rejected = settled.filter((item) => item.status === 'rejected');
      assert.strictEqual(fulfilled.length, 1, `round ${round}: expected exactly 1 success, got ${fulfilled.length}`);
      assert.strictEqual(rejected.length, config.concurrencyWorkers - 1);
      for (const item of rejected) {
        assert.strictEqual(item.reason && item.reason.code, 'DUPLICATE_CODE', 'losers must fail with DUPLICATE_CODE');
      }
      const rows = await store.findAll();
      const matching = rows.filter((row) => row.memberCode === code);
      assert.strictEqual(matching.length, 1, 'exactly one row must exist for concurrent code');
      assert.strictEqual(rows.length, beforeRows + 1);
      return `workers=${config.concurrencyWorkers} success=1 duplicate=${rejected.length} rows=${rows.length}`;
    });
  }

  await rec.step('concurrency.row_lock_serializes_same_code_writes', async () => {
    const maxConcurrent = store.metrics.maxConcurrentMutations;
    assert.strictEqual(
      maxConcurrent,
      1,
      `same-code writes must be serialized by row lock (max concurrent mutations=${maxConcurrent})`
    );
    return `max_concurrent_mutations=${maxConcurrent}`;
  });

  await rec.step('concurrency.distinct_codes_all_succeed', async () => {
    const beforeRows = (await store.findAll()).length;
    const codes = Array.from({ length: config.distinctWorkers }, (_, index) => `M-CONC-DIFF-${index}`);
    const settled = await Promise.allSettled(
      codes.map((code, index) =>
        callCreate(service, {
          memberCode: code,
          name: `不同编号${index}（虚构）`,
          level: 'gold',
        })
      )
    );
    assert.ok(settled.every((item) => item.status === 'fulfilled'), 'distinct codes must all succeed');
    const rows = await store.findAll();
    assert.strictEqual(rows.length, beforeRows + config.distinctWorkers);
    for (const code of codes) {
      assert.strictEqual(rows.filter((row) => row.memberCode === code).length, 1);
    }
    return `distinct=${codes.length} rows=${rows.length}`;
  });

  const elapsedMs = nowMs() - startedAt;

  await rec.step('concurrency.performance_budget', async () => {
    assert.ok(
      elapsedMs <= config.perfBudgetMs,
      `concurrency block took ${elapsedMs.toFixed(2)}ms > budget ${config.perfBudgetMs}ms`
    );
    return `elapsed_ms=${elapsedMs.toFixed(2)} budget_ms=${config.perfBudgetMs}`;
  });

  await rec.step('concurrency.get_members_latency', async () => {
    const latencyStart = nowMs();
    for (let i = 0; i < config.latencySamples; i += 1) {
      const result = await service.getMembers({ page: 1, pageSize: 5 });
      assert.strictEqual(result.list.length, 5);
    }
    const totalMs = nowMs() - latencyStart;
    const avgMs = totalMs / config.latencySamples;
    assert.ok(
      avgMs <= config.getAvgThresholdMs,
      `avg getMembers latency ${avgMs.toFixed(2)}ms > threshold ${config.getAvgThresholdMs}ms`
    );
    rec.metrics.avgGetMs = Number(avgMs.toFixed(2));
    return `samples=${config.latencySamples} avg_ms=${avgMs.toFixed(2)} threshold_ms=${config.getAvgThresholdMs}`;
  });

  return rec;
}

module.exports = { name: 'concurrency', run };
