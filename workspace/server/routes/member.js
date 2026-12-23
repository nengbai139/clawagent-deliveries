/**
 * 候选实现（当前 workspace 为旧版单值会籍实现，功能不完整）：
 * - GET /api/members/:id 返回单值会籍
 * - POST /api/members/:id/roles 仅接受单个 role 字段，直接覆盖 members.legacy_role
 * 需求变更后需改造为 member_roles 多值数组，并保留 member_history 原值。
 */
export function registerMemberRoutes(app, db) {
  app.get('/api/members/:id', (req, res) => {
    const member = db
      .prepare('SELECT id, name, email, status, legacy_role FROM members WHERE id = ?')
      .get(req.params.id);
    if (!member) return res.status(404).json({ error: 'member_not_found' });
    return res.json({
      member,
      member_roles: member.legacy_role ? [member.legacy_role] : [],
      history: [],
    });
  });

  app.post('/api/members/:id/roles', (req, res) => {
    const { role } = req.body || {};
    if (typeof role !== 'string' || !role.trim()) {
      return res.status(400).json({ error: 'role_required' });
    }
    const member = db.prepare('SELECT id FROM members WHERE id = ?').get(req.params.id);
    if (!member) return res.status(404).json({ error: 'member_not_found' });
    db.prepare('UPDATE members SET legacy_role = ? WHERE id = ?').run(role.trim(), req.params.id);
    return res.status(200).json({ member_id: req.params.id, role: role.trim() });
  });
}
