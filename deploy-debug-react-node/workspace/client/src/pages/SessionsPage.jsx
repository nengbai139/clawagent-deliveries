import { useEffect, useState } from 'react';
import axios from 'axios';

// 部署缺陷 #3（前端）：请求没有统一的 API 前缀，
// `/sessions` 会按当前页面 origin（Vite 5173）拼接，得到 404。
export default function SessionsPage() {
  const [sessions, setSessions] = useState([]);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    axios
      .get('/sessions', { timeout: 10000 })
      .then((res) => {
        if (!cancelled) setSessions(Array.isArray(res.data) ? res.data : []);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || '加载会话失败');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="page">
      <h1>订单会话</h1>
      {error ? <p className="error">加载会话失败：{error}</p> : null}
      <ul className="session-list">
        {sessions.map((item) => (
          <li key={item.id}>
            <a href={`#/sessions/${encodeURIComponent(item.id)}`}>
              {item.customer} · {item.status}
            </a>
            <span className="meta">{item.id}</span>
          </li>
        ))}
      </ul>
    </main>
  );
}
