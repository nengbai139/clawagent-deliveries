import React, { useEffect, useState } from 'react';
import LegacyBadge from '../components/LegacyBadge.jsx';

export default function MemberEdit({ memberId = 'm-1001' }) {
  const [data, setData] = useState(null);
  const [role, setRole] = useState('silver');

  useEffect(() => {
    fetch(`/api/members/${memberId}`)
      .then((r) => r.json())
      .then(setData);
  }, [memberId]);

  async function save() {
    await fetch(`/api/members/${memberId}/roles`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role }),
    });
  }

  if (!data) return <div>加载中…</div>;
  return (
    <main>
      <h1>{data.member.name}</h1>
      <LegacyBadge history={data.history} />
      <label>
        会籍
        <input aria-label="会籍" value={role} onChange={(e) => setRole(e.target.value)} />
      </label>
      <button onClick={save}>保存会籍</button>
    </main>
  );
}
