#!/usr/bin/env node
'use strict';

/**
 * 确定性生成 seed/members.seed.json（100 条虚构会籍记录，其中 3 条缺失可选字段）。
 * 复跑：node seed/generate-seed-data.js
 */

const fs = require('node:fs');
const path = require('node:path');

const TIERS = ['bronze', 'silver', 'gold', 'platinum'];
const STATUSES = ['active', 'paused', 'cancelled'];
const MISSING_OPTIONAL_IDS = new Set([7, 42, 88]); // 缺失 email / remark 的旧记录

function generateSeedRows(count = 100) {
  const rows = [];
  for (let i = 1; i <= count; i += 1) {
    const missing = MISSING_OPTIONAL_IDS.has(i);
    const joinedMs = Date.UTC(2023, 0, 1) + (i - 1) * 11 * 24 * 60 * 60 * 1000;
    rows.push({
      id: i,
      memberNo: `M-${String(i).padStart(4, '0')}`,
      name: `虚构会员${String(i).padStart(3, '0')}`,
      tier: TIERS[(i - 1) % TIERS.length],
      status: STATUSES[Math.floor((i - 1) / 2) % STATUSES.length],
      joinedAt: new Date(joinedMs).toISOString().slice(0, 10),
      email: missing ? null : `member${String(i).padStart(3, '0')}@example.test`,
      remark: missing ? null : `legacy note ${i}`,
    });
  }
  return rows;
}

if (require.main === module) {
  const out = path.join(__dirname, 'members.seed.json');
  fs.writeFileSync(out, `${JSON.stringify(generateSeedRows(), null, 2)}\n`);
  console.log(`wrote ${out}`);
}

module.exports = { generateSeedRows, MISSING_OPTIONAL_IDS };
