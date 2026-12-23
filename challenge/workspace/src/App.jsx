import React, { useEffect, useState } from 'react';

// 初始 workspace：只有桌面态的最小骨架。
// TODO(任务):
//   1. 实现 >=768px 桌面 / <768px 移动的跨端布局（侧栏、顶栏、主内容）。
//   2. 移动端提供汉堡按钮 + 抽屉导航，支持关闭与 Esc。
//   3. 点击会话加载 /api/tracks?session_id=，并展示轨迹列表。
//   4. 实现新增轨迹表单：POST /api/tracks，201 后更新列表。
//   5. 处理加载中 / 空态 / 接口错误提示。

export default function App() {
  const [sessions, setSessions] = useState([]);
  const [error, setError] = useState('');

  useEffect(() => {
    fetch('/api/sessions')
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => setSessions(data.items || []))
      .catch((err) => setError(err.message));
  }, []);

  return (
    <div className="app-shell">
      <aside className="sidebar" data-testid="sidebar">
        <h2>会话</h2>
        <ul>
          {sessions.map((session) => (
            <li key={session.id}>{session.title}</li>
          ))}
        </ul>
      </aside>
      <main className="content">
        <header className="topbar">
          <h1>跨端学习轨迹看板</h1>
        </header>
        {error ? <p className="error">{error}</p> : null}
        <section className="panel">
          <h2>会话列表</h2>
          <ul data-testid="session-list">
            {sessions.map((session) => (
              <li key={session.id} data-testid="session-item" data-session-id={session.id}>
                {session.title}
              </li>
            ))}
          </ul>
        </section>
        <section className="panel">
          <h2>轨迹</h2>
          <p className="muted">TODO：选择会话后加载轨迹，并支持新增轨迹。</p>
        </section>
      </main>
    </div>
  );
}
