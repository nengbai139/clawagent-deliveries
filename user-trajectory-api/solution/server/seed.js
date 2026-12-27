'use strict';

/**
 * 虚构种子数据脚本：所有用户与事件均为测试虚构，不含真实生产数据。
 * 可重复执行（event_id 主键 + INSERT OR IGNORE，不会产生重复记录）。
 */

const { openDatabase } = require('./db');

const SEED_EVENTS = [
  { eventId: 'seed-u1-001', userId: 'seed-user-1', eventType: 'page_view', timestamp: '2026-01-01T00:00:01.000Z' },
  { eventId: 'seed-u1-002', userId: 'seed-user-1', eventType: 'button_click', timestamp: '2026-01-01T00:00:05.000Z' },
  { eventId: 'seed-u1-003', userId: 'seed-user-1', eventType: 'page_view', timestamp: '2026-01-01T00:00:12.000Z' },
  { eventId: 'seed-u2-001', userId: 'seed-user-2', eventType: 'login', timestamp: '2026-01-02T08:30:00.000Z' },
  { eventId: 'seed-u2-002', userId: 'seed-user-2', eventType: 'form_submit', timestamp: '2026-01-02T08:31:00.000Z' },
  { eventId: 'seed-u3-001', userId: 'seed-user-3', eventType: 'page_view', timestamp: '2026-01-03T12:00:00.000Z' },
];

async function seed() {
  const database = await openDatabase();
  const receivedAt = '2026-01-04T00:00:00.000Z';
  let inserted = 0;
  for (const event of SEED_EVENTS) {
    const existing = database.get('SELECT event_id FROM events WHERE event_id = ?', [event.eventId]);
    if (existing) continue;
    database.run(
      'INSERT INTO events (event_id, user_id, event_type, timestamp, received_at) VALUES (?, ?, ?, ?, ?)',
      [event.eventId, event.userId, event.eventType, event.timestamp, receivedAt],
    );
    inserted += 1;
  }
  const total = Number(database.get('SELECT COUNT(*) AS total FROM events').total);
  console.log(`seed complete: inserted=${inserted} total=${total} database=${database.databasePath}`);
  database.close();
}

seed().catch((err) => {
  console.error(err);
  process.exit(1);
});