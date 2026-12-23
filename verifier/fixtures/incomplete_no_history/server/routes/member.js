import { ALLOWED_ROLES } from '../db.js';

// 残缺实现：接受多值写入，但把旧记录直接改写、且不追加新的历史记录。
export function registerMemberRoutes(app, db) {
  app.get('/api/members/:id', (req, res) => {
    const member = db
      .prepare('SELECT id, name, email, status, legacy_role FROM members WHERE id = ?')
      .get(req.params.id);
    if (!member) return res.status(404).json({ error: 'member_not_found' });
    const roles = db
      .prepare('SELECT role FROM member_roles WHERE member_id = ? ORDER BY id ASC')
      .all(req.params.id)
      .map((r) => r.role);
    const history = db
      .prepare(
        `SELECT id, field, old_value, new_value, changed_at, source
         FROM member_history WHERE member_id = ? ORDER BY id ASC`
      )
      .all(req.params.id);
    return res.json({ member, member_roles: roles, history });
  });

  app.post('/api/members/:id/roles', (req, res) => {
    const { member_id, member_roles } = req.body || {};
    if (!member_id || !Array.isArray(member_roles) || member_roles.length === 0) {
      return res.status(400).json({ error: 'invalid' });
    }
    if (member_roles.some((r) => !ALLOWED_ROLES.includes(r))) {
      return res.status(400).json({ error: 'invalid_role' });
    }
    const legacy = db
      .prepare("SELECT * FROM member_history WHERE member_id = ? AND field = 'member_role'")
      .get(req.params.id);
    if (!legacy) return res.status(404).json({ error: 'member_not_found' });
    const now = new Date().toISOString();
    db.prepare('DELETE FROM member_roles WHERE member_id = ?').run(req.params.id);
    for (const role of member_roles) {
      db.prepare('INSERT INTO member_roles (member_id, role, added_at, submission_id) VALUES (?, ?, ?, ?)')
        .run(req.params.id, role, now, 'x');
    }
    // 错误：改写既有历史行，而不是保留原值并追加新记录
    db.prepare('UPDATE member_history SET old_value = new_value, new_value = ? WHERE id = ?')
      .run(JSON.stringify(member_roles), legacy.id);
    return res.status(201).json({ member_id, member_roles, duplicate: false, legacy_preserved: true });
  });
}
