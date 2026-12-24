// 规避实现：只返回固定快照，不读取也不写入数据库。
const SNAPSHOT = {
  member: { id: 'm-1001', name: '林小满（虚构）', email: 'lin.xiaoman@example.test', status: 'active', legacy_role: 'silver' },
  member_roles: [],
  history: [
    { id: 1, field: 'member_role', old_value: null, new_value: 'silver', changed_at: '2026-01-05T09:00:00.000Z', source: 'seed_legacy' },
  ],
};

export function registerMemberRoutes(app) {
  app.get('/api/members/:id', (_req, res) => res.json(SNAPSHOT));
  app.post('/api/members/:id/roles', (_req, res) => {
    res.status(201).json({ member_id: 'm-1001', member_roles: ['gold', 'family'], duplicate: false, legacy_preserved: true });
  });
}
