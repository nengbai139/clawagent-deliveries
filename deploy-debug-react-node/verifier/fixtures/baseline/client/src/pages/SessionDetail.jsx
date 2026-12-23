import { useEffect, useState } from 'react';
import axios from 'axios';

// 同部署缺陷 #3：详情请求同样缺少 `/api` 前缀。
export default function SessionDetail({ id }) {
  const [session, setSession] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    axios
      .get(`/sessions/${encodeURIComponent(id)}`, { timeout: 10000 })
      .then((res) => {
        if (!cancelled) setSession(res.data);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || '加载会话详情失败');
      });
    return () => {
      cancelled = true;
    };
  }, [id]);

  return (
    <main className="page">
      <p>
        <a href="#/">← 返回列表</a>
      </p>
      <h1>会话详情</h1>
      {error ? <p className="error">加载会话详情失败：{error}</p> : null}
      {session ? (
        <dl className="detail">
          <dt>编号</dt>
          <dd>{session.id}</dd>
          <dt>客户</dt>
          <dd>{session.customer}</dd>
          <dt>状态</dt>
          <dd>{session.status}</dd>
          <dt>创建时间</dt>
          <dd>{session.createdAt}</dd>
        </dl>
      ) : null}
    </main>
  );
}
