import React, { useEffect, useState } from 'react';
import LegacyBadge from '../components/LegacyBadge.jsx';

const ALLOWED_ROLES = ['silver', 'gold', 'family', 'student', 'corporate'];

export default function MemberEdit({ memberId = 'm-1001' }) {
  const [data, setData] = useState(null);
  const [roles, setRoles] = useState([]);
  const [tagInput, setTagInput] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  async function load() {
    const resp = await fetch(`/api/members/${memberId}`);
    const json = await resp.json();
    setData(json);
    setRoles(json.member_roles || []);
  }

  useEffect(() => {
    load().catch(() => setError('加载失败'));
  }, [memberId]);

  function toggleRole(role) {
    setRoles((prev) =>
      prev.includes(role) ? prev.filter((r) => r !== role) : [...prev, role]
    );
    setMessage('');
  }

  function addTag() {
    const role = tagInput.trim();
    if (!role) return;
    if (!ALLOWED_ROLES.includes(role)) {
      setError(`未知会籍标签：${role}`);
      return;
    }
    if (!roles.includes(role)) setRoles((prev) => [...prev, role]);
    setTagInput('');
    setError('');
  }

  async function save() {
    setSaving(true);
    setError('');
    setMessage('');
    try {
      const resp = await fetch(`/api/members/${memberId}/roles`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ member_id: memberId, member_roles: roles }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        setError(json.error || '保存失败');
        return;
      }
      setMessage(json.duplicate ? '保存成功（重复提交未重复写入）' : '保存成功');
      await load();
    } catch {
      setError('保存失败');
    } finally {
      setSaving(false);
    }
  }

  if (!data) return <div>加载中…</div>;
  return (
    <main>
      <h1>{data.member.name}</h1>
      <LegacyBadge history={data.history} />
      <section aria-label="多值会籍编辑">
        <h2>多值会籍</h2>
        <div>
          {ALLOWED_ROLES.map((role) => (
            <label key={role}>
              <input
                type="checkbox"
                aria-label={`会籍选项 ${role}`}
                checked={roles.includes(role)}
                onChange={() => toggleRole(role)}
              />
              {role}
            </label>
          ))}
        </div>
        <input
          aria-label="会籍标签"
          placeholder="输入会籍标签"
          value={tagInput}
          onChange={(e) => setTagInput(e.target.value)}
        />
        <button type="button" onClick={addTag}>添加会籍</button>
        <ul aria-label="当前会籍">
          {roles.map((role) => (
            <li key={role}>
              {role}
              <button type="button" aria-label={`移除 ${role}`} onClick={() => toggleRole(role)}>
                移除
              </button>
            </li>
          ))}
        </ul>
        <button type="button" onClick={save} disabled={saving || roles.length === 0}>
          {saving ? '保存中…' : '保存会籍'}
        </button>
        {message && <div role="status">{message}</div>}
        {error && <div role="alert">{error}</div>}
      </section>
      <section aria-label="会籍变更历史">
        <h2>会籍变更历史</h2>
        <ol>
          {data.history.map((row) => (
            <li key={row.id}>
              {row.field}: {row.old_value ?? '∅'} → {row.new_value}
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
