import crypto from 'node:crypto';
import { ALLOWED_ROLES } from '../db.js';

const ALLOWED = new Set(ALLOWED_ROLES);
const hashOf = (memberId, roles) =>
  crypto.createHash('sha256').update(`${memberId}|${roles.join(',')}`).digest('hex');

// 另一组正确实现：不同的哈希口径与 SQL 组织方式，但遵循同一 HTTP 契约与数据口径。
export function registerMemberRoutes(app, db) {
  const getMember = db.prepare('SELECT id, name, email, status, legacy_role FROM members WHERE id = ?');
  const getRoles = db.prepare('SELECT role FROM member_roles WHERE member_id = ? ORDER BY id');
  const getHistory = db.prepare(
    `SELECT id, field, old_value, new_value, changed_at, source FROM member_history
     WHERE member_id = ? ORDER BY id`
  );

  app.get('/api/members/:id', (req, res) => {
    const member = getMember.get(req.params.id);
    if (!member) return res.status(404).json({ error: 'member_not_found' });
    res.json({
      member,
      member_roles: getRoles.all(req.params.id).map((r) => r.role),
      history: getHistory.all(req.params.id),
    });
  });

  app.post('/api/members/:id/roles', (req, res) => {
    const { member_id: memberId, member_roles: roles } = req.body || {};
    const bad =
      typeof memberId !== 'string' ||
      memberId.length === 0 ||
      memberId !== req.params.id ||
      !Array.isArray(roles) ||
      roles.length === 0 ||
      roles.some((r) => typeof r !== 'string' || !ALLOWED.has(r)) ||
      new Set(roles).size !== roles.length;
    if (bad) return res.status(400).json({ error: 'bad_request' });
    if (!getMember.get(memberId)) return res.status(404).json({ error: 'member_not_found' });

    const fp = hashOf(memberId, roles);
    const run = db.transaction(() => {
      const legacy = db
        .prepare("SELECT new_value FROM member_history WHERE member_id = ? AND field = 'member_role' ORDER BY id LIMIT 1")
        .get(memberId);
      if (!legacy) return { code: 409, body: { error: 'legacy_missing' } };
      const prev = db
        .prepare('SELECT id, new_value, request_fingerprint FROM member_history WHERE member_id = ? ORDER BY id DESC LIMIT 1')
        .get(memberId);
      if (prev && prev.request_fingerprint === fp) {
        return {
          code: 200,
          body: { member_id: memberId, member_roles: roles, duplicate: true, history_id: prev.id, legacy_preserved: true },
        };
      }
      const now = new Date().toISOString();
      db.prepare('DELETE FROM member_roles WHERE member_id = ?').run(memberId);
      const ins = db.prepare('INSERT INTO member_roles (member_id, role, added_at, submission_id) VALUES (?, ?, ?, ?)');
      roles.forEach((role) => ins.run(memberId, role, now, fp.slice(0, 12)));
      const h = db
        .prepare(
          `INSERT INTO member_history (member_id, field, old_value, new_value, changed_at, source, request_fingerprint)
           VALUES (?, 'member_roles', ?, ?, ?, 'api', ?)`
        )
        .run(memberId, prev ? prev.new_value : legacy.new_value, JSON.stringify(roles), now, fp);
      return {
        code: 201,
        body: { member_id: memberId, member_roles: roles, duplicate: false, history_id: Number(h.lastInsertRowid), legacy_preserved: true },
      };
    });
    const out = run.immediate();
    res.status(out.code).json(out.body);
  });
}
