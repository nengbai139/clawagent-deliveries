import React, { useEffect, useState } from 'react';

const OPTIONS = ['silver', 'gold', 'family', 'student', 'corporate'];

// 另一组正确前端实现：不拆分 LegacyBadge 组件、不同 DOM 结构，但满足 README 的可访问性/文本契约。
export default function MemberEdit({ memberId = 'm-1001' }) {
  const [state, setState] = useState({ member: null, roles: [], history: [] });
  const [selected, setSelected] = useState([]);
  const [notice, setNotice] = useState('');

  const refresh = async () => {
    const data = await (await fetch(`/api/members/${memberId}`)).json();
    setState({ member: data.member, roles: data.member_roles || [], history: data.history || [] });
    setSelected(data.member_roles || []);
  };

  useEffect(() => { refresh(); }, [memberId]);

  const legacyRow = state.history.find((h) => h.field === 'member_role');

  const toggle = (role) =>
    setSelected((cur) => (cur.includes(role) ? cur.filter((r) => r !== role) : [...cur, role]));

  const submit = async () => {
    const resp = await fetch(`/api/members/${memberId}/roles`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ member_id: memberId, member_roles: selected }),
    });
    const json = await resp.json();
    if (resp.ok) {
      setNotice(json.duplicate ? '保存成功（重复）' : '保存成功');
      await refresh();
    } else {
      setNotice(`失败: ${json.error}`);
    }
  };

  if (!state.member) return <p>loading</p>;
  return (
    <div className="variant-b">
      <h1>{state.member.name}</h1>
      {legacyRow && (
        <p className="legacy-note">Legacy 标记：原单值会籍 {legacyRow.new_value} 仍保留</p>
      )}
      <fieldset>
        <legend>多值会籍</legend>
        {OPTIONS.map((role) => (
          <button
            key={role}
            type="button"
            aria-label={`会籍选项 ${role}`}
            aria-pressed={selected.includes(role)}
            onClick={() => toggle(role)}
          >
            {role}
          </button>
        ))}
      </fieldset>
      <p>已选：{selected.join(', ') || '无'}</p>
      <button type="button" onClick={submit}>保存会籍</button>
      {notice && <p>{notice}</p>}
      <ul>
        {state.history.map((h) => (
          <li key={h.id}>{h.field}: {h.old_value ?? '∅'} → {h.new_value}</li>
        ))}
      </ul>
    </div>
  );
}
