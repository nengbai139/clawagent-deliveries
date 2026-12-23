import React, { useState } from 'react';

export default function App() {
  const [legacyId, setLegacyId] = useState('1');
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  async function lookup(event) {
    event.preventDefault();
    setError('');
    setResult(null);
    try {
      const res = await fetch(
        `/api/v1/membership/points?legacy_id=${encodeURIComponent(legacyId)}`
      );
      const body = await res.json();
      if (!res.ok) {
        setError(`${res.status} ${body.error || 'request_failed'}`);
        return;
      }
      setResult(body);
    } catch (err) {
      setError(String(err));
    }
  }

  return (
    <main className="page">
      <h1>会籍积分查询</h1>
      <p className="hint">输入 legacy_id 查询单个会员积分（数据来自后端接口）。</p>
      <form onSubmit={lookup} className="row">
        <label htmlFor="legacy-id">legacy_id</label>
        <input
          id="legacy-id"
          value={legacyId}
          onChange={(e) => setLegacyId(e.target.value)}
          inputMode="numeric"
        />
        <button type="submit">查询</button>
      </form>
      {error && <p className="error">{error}</p>}
      {result && (
        <section className="card">
          <div>legacy_id: {result.legacy_id}</div>
          <div>total_points: {result.total_points}</div>
        </section>
      )}
    </main>
  );
}
