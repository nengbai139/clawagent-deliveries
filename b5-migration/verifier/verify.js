#!/usr/bin/env node
'use strict';

/**
 * B5 重构迁移题 verifier。
 * 四个检查组：functional / regression / migration / correctness。
 * 任一条断言失败即该组 FAIL，非零退出；全部通过输出 ALL 4 CHECKS PASSED。
 */

const functional = require('./checks/functional');
const regression = require('./checks/regression');
const migration = require('./checks/migration');
const correctness = require('./checks/correctness');

const GROUPS = [
  { name: 'functional', checks: functional },
  { name: 'regression', checks: regression },
  { name: 'migration', checks: migration },
  { name: 'correctness', checks: correctness },
];

async function main() {
  const only = process.argv.slice(2).filter((arg) => !arg.startsWith('--'));
  const selected = only.length
    ? GROUPS.filter((group) => only.includes(group.name))
    : GROUPS;
  if (selected.length === 0) {
    console.error(`unknown group(s): ${only.join(', ')}`);
    process.exit(2);
  }

  let totalChecks = 0;
  let failedGroups = 0;
  let failedChecks = 0;

  for (const group of selected) {
    const names = Object.keys(group.checks);
    let groupFailed = false;
    for (const name of names) {
      totalChecks += 1;
      try {
        await group.checks[name]();
        console.log(`  ok ${group.name}::${name}`);
      } catch (err) {
        groupFailed = true;
        failedChecks += 1;
        console.error(`  FAIL ${group.name}::${name}: ${err.message}`);
        if (process.env.B5_VERIFY_DEBUG && err.stack) console.error(err.stack);
      }
    }
    if (groupFailed) {
      failedGroups += 1;
      console.log(`FAIL ${group.name}`);
    } else {
      console.log(`PASS ${group.name}`);
    }
  }

  if (selected.length === GROUPS.length && failedGroups === 0) {
    console.log('ALL 4 CHECKS PASSED');
  } else if (failedGroups > 0) {
    console.log(`${failedGroups} CHECK GROUP(S) FAILED (${failedChecks}/${totalChecks} checks)`);
  } else {
    console.log(`${selected.length} GROUP(S) PASSED (${totalChecks} checks)`);
  }
  process.exit(failedGroups > 0 ? 1 : 0);
}

main().catch((err) => {
  console.error(`verifier crashed: ${err.stack || err.message}`);
  process.exit(1);
});
