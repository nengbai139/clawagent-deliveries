import React, { useCallback, useEffect, useRef, useState } from 'react';

// Alternative correct implementation: imperative FormData + window.innerWidth resize listener.
function useNarrowViewport() {
  const [narrow, setNarrow] = useState(() => (typeof window === 'undefined' ? false : window.innerWidth < 768));
  useEffect(() => {
    const onResize = () => setNarrow(window.innerWidth < 768);
    onResize();
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);
  return narrow;
}

async function api(pathname, options) {
  const res = await fetch(pathname, options);
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    throw new Error(data?.error?.message || data?.error?.code || `HTTP ${res.status}`);
  }
  return data;
}

const STATUS_TEXT = { planned: '计划中', in_progress: '进行中', done: '已完成' };

export default function App() {
  const narrow = useNarrowViewport();
  const [sessions, setSessions] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [tracks, setTracks] = useState([]);
  const [errors, setErrors] = useState({ load: '', form: '' });
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const formEl = useRef(null);
  const trackReq = useRef(0);

  useEffect(() => {
    let cancelled = false;
    api('/api/sessions')
      .then((data) => {
        if (cancelled) return;
        const list = Array.isArray(data?.items) ? data.items : [];
        setSessions(list);
        setActiveId(list.length ? list[0].id : null);
        setErrors((current) => ({ ...current, load: '' }));
      })
      .catch((err) => {
        if (!cancelled) setErrors((current) => ({ ...current, load: `会话加载失败：${err.message}` }));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (activeId === null) {
      setTracks([]);
      return undefined;
    }
    const seq = ++trackReq.current;
    api(`/api/tracks?session_id=${activeId}`)
      .then((data) => {
        if (seq !== trackReq.current) return;
        setTracks(Array.isArray(data?.items) ? data.items : []);
      })
      .catch((err) => {
        if (seq !== trackReq.current) return;
        setErrors((current) => ({ ...current, load: `轨迹加载失败：${err.message}` }));
      });
    return undefined;
  }, [activeId]);

  useEffect(() => {
    if (!narrow) setOpen(false);
  }, [narrow]);

  useEffect(() => {
    if (!open) return undefined;
    const handler = (event) => {
      if (event.key === 'Escape') setOpen(false);
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [open]);

  const pickSession = useCallback((id) => {
    setActiveId(id);
    setOpen(false);
    setErrors((current) => ({ ...current, form: '' }));
  }, []);

  const submit = async (event) => {
    event.preventDefault();
    if (activeId === null) {
      setErrors((current) => ({ ...current, form: '请先选择会话' }));
      return;
    }
    const fd = new FormData(event.currentTarget);
    const rawDuration = String(fd.get('duration_min') ?? '').trim();
    const body = {
      session_id: activeId,
      title: String(fd.get('title') ?? ''),
      status: String(fd.get('status') ?? 'planned'),
      duration_min: rawDuration === '' ? 0 : Number(rawDuration),
    };
    setBusy(true);
    setErrors((current) => ({ ...current, form: '' }));
    try {
      const created = await api('/api/tracks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      setTracks((prev) => [...prev, created].sort((a, b) => a.track_id - b.track_id));
      const titleInput = formEl.current?.querySelector('input[name="title"]');
      if (titleInput) titleInput.value = '';
    } catch (err) {
      setErrors((current) => ({ ...current, form: `保存失败：${err.message}` }));
    } finally {
      setBusy(false);
    }
  };

  const sessionButtons = (variant) =>
    sessions.map((session) => (
      <button
        key={session.id}
        type="button"
        className={`alt-nav-btn${session.id === activeId ? ' active' : ''}`}
        data-testid={variant === 'drawer' ? 'drawer-session-item' : undefined}
        data-session-id={variant === 'drawer' ? session.id : undefined}
        aria-current={session.id === activeId ? 'page' : undefined}
        onClick={() => pickSession(session.id)}
      >
        <span>{session.title}</span>
        <small>{session.owner}</small>
      </button>
    ));

  const selected = sessions.find((s) => s.id === activeId) || null;

  return (
    <div className="alt-shell" data-testid="app-shell">
      <header className="alt-header">
        {narrow ? (
          <button
            type="button"
            className="alt-burger"
            data-testid="menu-toggle"
            aria-label="打开导航"
            aria-expanded={open}
            aria-controls="alt-drawer"
            onClick={() => setOpen((v) => !v)}
          >
            ☰
          </button>
        ) : null}
        <h1>跨端学习轨迹看板</h1>
        <span className="alt-mode">{narrow ? '移动' : '桌面'}</span>
      </header>

      {!narrow ? (
        <aside className="alt-side" data-testid="sidebar">
          <nav aria-label="主导航">
            <h2>会话</h2>
            {sessionButtons('side')}
          </nav>
        </aside>
      ) : null}

      {narrow && open ? (
        <div className="alt-layer">
          <div
            className="alt-backdrop"
            data-testid="drawer-overlay"
            aria-hidden="true"
            onClick={() => setOpen(false)}
          />
          <div
            className="alt-drawer"
            id="alt-drawer"
            data-testid="drawer"
            role="dialog"
            aria-modal="true"
            aria-label="移动导航"
          >
            <div className="alt-drawer-top">
              <strong>导航</strong>
              <button type="button" aria-label="关闭导航" onClick={() => setOpen(false)}>
                ×
              </button>
            </div>
            <nav aria-label="移动导航">{sessionButtons('drawer')}</nav>
          </div>
        </div>
      ) : null}

      <main className="alt-main">
        {errors.load ? (
          <p className="alt-error" role="alert" data-testid="load-error">
            {errors.load}
          </p>
        ) : null}

        <section className="alt-card">
          <header className="alt-card-head">
            <h2>会话</h2>
            <span>{sessions.length} 条</span>
          </header>
          <div className="alt-session-grid" data-testid="session-list">
            {sessions.map((session) => (
              <button
                key={session.id}
                type="button"
                className={`alt-session-btn${session.id === activeId ? ' active' : ''}`}
                data-testid="session-item"
                data-session-id={session.id}
                aria-pressed={session.id === activeId}
                onClick={() => pickSession(session.id)}
              >
                <strong>{session.title}</strong>
                <small>
                  #{session.id} · {session.owner} · {STATUS_TEXT[session.status] || session.status}
                </small>
              </button>
            ))}
          </div>
        </section>

        <section className="alt-card">
          <header className="alt-card-head">
            <h2>轨迹{selected ? ` · ${selected.title}` : ''}</h2>
            <span>{tracks.length} 条</span>
          </header>
          <ul className="alt-tracks" data-testid="track-list">
            {tracks.map((track) => (
              <li key={track.track_id} data-testid="track-item" data-track-id={track.track_id}>
                <div>
                  <span>{track.title}</span>
                  <small>#{track.track_id}</small>
                </div>
                <div>
                  <span className={`alt-status alt-status-${track.status}`}>
                    {STATUS_TEXT[track.status] || track.status}
                  </span>
                  <small>{track.duration_min} 分钟</small>
                </div>
              </li>
            ))}
          </ul>
          {tracks.length === 0 ? <p className="alt-muted">暂无轨迹</p> : null}

          <form ref={formEl} className="alt-form" data-testid="track-form" onSubmit={submit}>
            <h3>新增轨迹</h3>
            <div className="alt-fields">
              <label className="alt-field alt-field-wide">
                <span>轨迹标题</span>
                <input type="text" name="title" aria-label="轨迹标题" defaultValue="" required />
              </label>
              <label className="alt-field">
                <span>时长（分钟）</span>
                <input type="number" name="duration_min" aria-label="时长（分钟）" min="0" defaultValue="30" />
              </label>
              <label className="alt-field">
                <span>状态</span>
                <select name="status" aria-label="状态" defaultValue="planned">
                  <option value="planned">计划中</option>
                  <option value="in_progress">进行中</option>
                  <option value="done">已完成</option>
                </select>
              </label>
            </div>
            {errors.form ? (
              <p className="alt-error" role="alert" data-testid="form-error">
                {errors.form}
              </p>
            ) : null}
            <button type="submit" className="alt-submit" disabled={busy}>
              {busy ? '提交中…' : '添加轨迹'}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
