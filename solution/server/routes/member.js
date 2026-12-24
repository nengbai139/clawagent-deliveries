import crypto from 'node:crypto';
import { ALLOWED_ROLES } from '../db.js';

function fingerprintOf(memberId, roles) {
  return crypto
    .createHash('sha256')
    .update(JSON.stringify({ member_id: memberId, member_roles: roles }))
    .digest('hex');
}

export function registerMemberRoutes(app, db) {
  app.get('/api/members/:id', (req, res) => {
    const member = db
      .prepare('SELECT id, name, email, status, legacy_role FROM members WHERE id = ?')
      .get(req.params.id);
    if (!member) return res.status(404).json({ error: 'member_not_found' });
    const roles = db
      .prepare('SELECT role FROM member_roles WHERE member_id = ? ORDER BY id ASC')
      .all(req.params.id)
      .map((row) => row.role);
    const history = db
      .prepare(
        `SELECT id, field, old_value, new_value, changed_at, source
         FROM member_history WHERE member_id = ? ORDER BY id ASC`
      )
      .all(req.params.id);
    return res.json({ member, member_roles: roles, history });
  });

  app.post('/api/members/:id/roles', (req, res) => {
    const body = req.body;
    if (!body || typeof body !== 'object') {
      return res.status(400).json({ error: 'invalid_body' });
    }
    const { member_id: bodyMemberId, member_roles: memberRoles } = body;
    if (typeof bodyMemberId !== 'string' || !bodyMemberId.trim()) {
      return res.status(400).json({ error: 'member_id_required' });
    }
    if (!Array.isArray(memberRoles) || memberRoles.length === 0) {
      return res.status(400).json({ error: 'member_roles_required' });
    }
    if (bodyMemberId !== req.params.id) {
      return res.status(400).json({ error: 'member_id_mismatch' });
    }
    if (memberRoles.some((r) => typeof r !== 'string' || !ALLOWED_ROLES.includes(r))) {
      return res.status(400).json({ error: 'invalid_role', allowed: ALLOWED_ROLES });
    }
    if (new Set(memberRoles).size !== memberRoles.length) {
      return res.status(400).json({ error: 'duplicate_role' });
    }

    const member = db.prepare('SELECT id FROM members WHERE id = ?').get(req.params.id);
    if (!member) return res.status(404).json({ error: 'member_not_found' });

    const fingerprint = fingerprintOf(req.params.id, memberRoles);
    const apply = db.transaction(() => {
      // 需求口径：旧记录原值必须一直保留在 member_history 里，绝不复写/补造。
      const legacy = db
        .prepare(
          `SELECT id, new_value FROM member_history
           WHERE member_id = ? AND field = 'member_role' ORDER BY id ASC LIMIT 1`
        )
        .get(req.params.id);
      if (!legacy) {
        return { status: 409, payload: { error: 'legacy_history_missing' } };
      }
      const latest = db
        .prepare(
          `SELECT id, new_value, request_fingerprint FROM member_history
           WHERE member_id = ? ORDER BY id DESC LIMIT 1`
        )
        .get(req.params.id);
      if (latest && latest.request_fingerprint === fingerprint) {
        return {
          status: 200,
          payload: {
            member_id: req.params.id,
            member_roles: memberRoles,
            duplicate: true,
            history_id: latest.id,
            legacy_preserved: true,
          },
        };
      }

      const now = new Date().toISOString();
      const submissionId = fingerprint.slice(0, 16);
      db.prepare('DELETE FROM member_roles WHERE member_id = ?').run(req.params.id);
      const insertRole = db.prepare(
        `INSERT INTO member_roles (member_id, role, added_at, submission_id) VALUES (?, ?, ?, ?)`
      );
      for (const role of memberRoles) {
        insertRole.run(req.params.id, role, now, submissionId);
      }
      const oldValue = latest ? latest.new_value : legacy.new_value;
      const newValue = JSON.stringify(memberRoles);
      const info = db
        .prepare(
          `INSERT INTO member_history
             (member_id, field, old_value, new_value, changed_at, source, request_fingerprint)
           VALUES (?, 'member_roles', ?, ?, ?, 'api', ?)`
        )
        .run(req.params.id, oldValue, newValue, now, fingerprint);
      return {
        status: 201,
        payload: {
          member_id: req.params.id,
          member_roles: memberRoles,
          duplicate: false,
          history_id: Number(info.lastInsertRowid),
          legacy_preserved: true,
        },
      };
    });

    const result = apply.immediate();
    return res.status(result.status).json(result.payload);
  });
}
