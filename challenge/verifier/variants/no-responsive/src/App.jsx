import React, { useCallback, useEffect, useMemo, useState } from 'react';

const MOBILE_QUERY = '(max-width: 767px)';
const STATUS_LABELS = {
  planned: '计划中',
  in_progress: '进行中',
  done: '已完成',
};

function useIsMobile() {
  const [isMobile, setIsMobile] = useState(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return false;
    return window.matchMedia(MOBILE_QUERY).matches;
  });

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined;
    const media = window.matchMedia(MOBILE_QUERY);
    const onChange = (event) => setIsMobile(event.matches);
    setIsMobile(media.matches);
    if (media.addEventListener) {
      media.addEventListener('change', onChange);
      return () => media.removeEventListener('change', onChange);
    }
    media.addListener(onChange);
    return () => media.removeListener(onChange);
  }, []);

  return isMobile;
}

async function requestJson(url, options) {
  const response = await fetch(url, options);
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const message = payload?.error?.message || payload?.error?.code || `请求失败 (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    error.code = payload?.error?.code;
    throw error;
  }
  return payload;
}

function SessionNav({ sessions, selectedId, onSelect, label, itemTestId }) {
  return (
    <nav aria-label={label} className="session-nav">
      <h2 className="nav-heading">会话</h2>
      <ul className="nav-list">
        {sessions.map((session) => (
          <li key={session.id}>
            <button
              type="button"
              className={`nav-item${session.id === selectedId ? ' is-active' : ''}`}
              aria-current={session.id === selectedId ? 'page' : undefined}
              data-testid={itemTestId}
              data-session-id={itemTestId ? session.id : undefined}
              onClick={() => onSelect(session.id)}
            >
              <span className="nav-item-title">{session.title}</span>
              <span className="nav-item-meta">{session.owner}</span>
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}

export default function App() {
  const isMobile = false; // no-responsive variant: breakpoint logic removed
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [tracks, setTracks] = useState([]);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [loadingTracks, setLoadingTracks] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [form, setForm] = useState({ title: '', duration_min: '30', status: 'planned' });
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const selectedSession = useMemo(
    () => sessions.find((session) => session.id === selectedId) || null,
    [sessions, selectedId],
  );

  useEffect(() => {
    let active = true;
    setLoadingSessions(true);
    requestJson('/api/sessions')
      .then((data) => {
        if (!active) return;
        const items = Array.isArray(data?.items) ? data.items : [];
        setSessions(items);
        setSelectedId((current) => {
          if (current !== null && items.some((item) => item.id === current)) return current;
          return items.length > 0 ? items[0].id : null;
        });
        setLoadError('');
      })
      .catch((err) => {
        if (active) setLoadError(`无法加载会话：${err.message}`);
      })
      .finally(() => {
        if (active) setLoadingSessions(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (selectedId === null) {
      setTracks([]);
      return undefined;
    }
    let active = true;
    setLoadingTracks(true);
    requestJson(`/api/tracks?session_id=${encodeURIComponent(selectedId)}`)
      .then((data) => {
        if (!active) return;
        setTracks(Array.isArray(data?.items) ? data.items : []);
      })
      .catch((err) => {
        if (active) setLoadError(`无法加载轨迹：${err.message}`);
      })
      .finally(() => {
        if (active) setLoadingTracks(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  useEffect(() => {
    if (!isMobile) setDrawerOpen(false);
  }, [isMobile]);

  useEffect(() => {
    if (!drawerOpen) return undefined;
    const onKeyDown = (event) => {
      if (event.key === 'Escape') setDrawerOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [drawerOpen]);

  const selectSession = useCallback((id) => {
    setSelectedId(id);
    setDrawerOpen(false);
    setFormError('');
  }, []);

  const onSubmit = async (event) => {
    event.preventDefault();
    if (selectedId === null) {
      setFormError('请先选择一个会话');
      return;
    }
    setSubmitting(true);
    setFormError('');
    try {
      const durationRaw = String(form.duration_min).trim();
      const payload = {
        session_id: selectedId,
        title: form.title,
        status: form.status,
        duration_min: durationRaw === '' ? 0 : Number(durationRaw),
      };
      const created = await requestJson('/api/tracks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      setTracks((current) => [...current, created].sort((a, b) => a.track_id - b.track_id));
      setForm((current) => ({ ...current, title: '' }));
    } catch (err) {
      setFormError(`保存失败：${err.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  const navSessions = (
    <SessionNav sessions={sessions} selectedId={selectedId} onSelect={selectSession} label="主导航" />
  );

  return (
    <div className="app-shell" data-testid="app-shell">
      <header className="topbar">
        <button
          type="button"
          className="menu-toggle"
          data-testid="menu-toggle"
          aria-label="打开导航"
          aria-controls="mobile-drawer"
          aria-expanded={drawerOpen}
          onClick={() => setDrawerOpen((open) => !open)}
        >
          <span aria-hidden="true">☰</span>
        </button>
        <h1 className="brand">跨端学习轨迹看板</h1>
        <span className="viewport-badge" aria-hidden="true">
          {isMobile ? '移动端' : '桌面端'}
        </span>
      </header>

      <aside className="sidebar" data-testid="sidebar">
        {navSessions}
      </aside>

      {isMobile && drawerOpen ? (
        <div className="drawer-layer">
          <div
            className="drawer-overlay"
            data-testid="drawer-overlay"
            aria-hidden="true"
            onClick={() => setDrawerOpen(false)}
          />
          <div
            className="drawer"
            id="mobile-drawer"
            data-testid="drawer"
            role="dialog"
            aria-modal="true"
            aria-label="移动导航"
          >
            <div className="drawer-header">
              <strong>导航</strong>
              <button
                type="button"
                className="drawer-close"
                aria-label="关闭导航"
                onClick={() => setDrawerOpen(false)}
              >
                ×
              </button>
            </div>
            <SessionNav
              sessions={sessions}
              selectedId={selectedId}
              onSelect={selectSession}
              label="移动导航"
              itemTestId="drawer-session-item"
            />
          </div>
        </div>
      ) : null}

      <main className="content">
        <section className="panel" aria-labelledby="sessions-heading">
          <div className="panel-head">
            <h2 id="sessions-heading">会话列表</h2>
            <span className="count">{sessions.length} 个会话</span>
          </div>
          {loadingSessions ? <p className="muted">加载中…</p> : null}
          {loadError ? (
            <p className="error" role="alert" data-testid="load-error">
              {loadError}
            </p>
          ) : null}
          <div className="session-list" data-testid="session-list">
            {sessions.map((session) => (
              <button
                key={session.id}
                type="button"
                className={`session-card${session.id === selectedId ? ' is-selected' : ''}`}
                data-testid="session-item"
                data-session-id={session.id}
                aria-pressed={session.id === selectedId}
                onClick={() => selectSession(session.id)}
              >
                <span className="session-title">{session.title}</span>
                <span className="session-meta">
                  #{session.id} · {session.owner} · {STATUS_LABELS[session.status] || session.status}
                </span>
              </button>
            ))}
          </div>
        </section>

        <section className="panel" aria-labelledby="tracks-heading">
          <div className="panel-head">
            <h2 id="tracks-heading">轨迹{selectedSession ? ` · ${selectedSession.title}` : ''}</h2>
            <span className="count">{tracks.length} 条</span>
          </div>
          {loadingTracks ? <p className="muted">加载中…</p> : null}
          {tracks.length === 0 && !loadingTracks ? (
            <p className="muted" data-testid="tracks-empty">
              该会话暂无轨迹
            </p>
          ) : null}
          <ul className="track-list" data-testid="track-list">
            {tracks.map((track) => (
              <li
                key={track.track_id}
                className="track-item"
                data-testid="track-item"
                data-track-id={track.track_id}
              >
                <div className="track-main">
                  <span className="track-title">{track.title}</span>
                  <span className="track-id">#{track.track_id}</span>
                </div>
                <div className="track-meta">
                  <span className={`status status-${track.status}`}>
                    {STATUS_LABELS[track.status] || track.status}
                  </span>
                  <span>{track.duration_min} 分钟</span>
                </div>
              </li>
            ))}
          </ul>

          <form className="track-form" data-testid="track-form" onSubmit={onSubmit}>
            <h3>新增轨迹</h3>
            <div className="field-row">
              <label className="field field-grow">
                <span>轨迹标题</span>
                <input
                  type="text"
                  name="title"
                  aria-label="轨迹标题"
                  placeholder="例如：补齐 768px 断点回归用例"
                  value={form.title}
                  onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))}
                  required
                />
              </label>
              <label className="field">
                <span>时长（分钟）</span>
                <input
                  type="number"
                  name="duration_min"
                  aria-label="时长（分钟）"
                  min="0"
                  value={form.duration_min}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, duration_min: event.target.value }))
                  }
                />
              </label>
              <label className="field">
                <span>状态</span>
                <select
                  name="status"
                  aria-label="状态"
                  value={form.status}
                  onChange={(event) => setForm((current) => ({ ...current, status: event.target.value }))}
                >
                  <option value="planned">计划中</option>
                  <option value="in_progress">进行中</option>
                  <option value="done">已完成</option>
                </select>
              </label>
            </div>
            {formError ? (
              <p className="error" role="alert" data-testid="form-error">
                {formError}
              </p>
            ) : null}
            <button type="submit" className="primary" disabled={submitting}>
              {submitting ? '提交中…' : '添加轨迹'}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
