import { useState } from 'react';

const env = import.meta.env || {};
const API_BASE = env.VITE_API_BASE || 'http://localhost:3000';
const API_TOKEN = env.VITE_API_TOKEN || 'dev-token';

/**
 * 初始 workspace 前端骨架（含缺口，待答题者补齐）。
 * 页面结构、data-testid 与接口路径见 requirements/brief.md。
 * TODO(frontend): 接入 POST /api/events 与 GET /api/trajectory/:userId，
 * 提交成功后清空表单，查询结果显示在 trajectory-results，错误态显示状态码。
 */
export default function App() {
  const [eventForm, setEventForm] = useState({
    eventId: '',
    userId: '',
    eventType: '',
    timestamp: '',
  });
  const [queryUserId, setQueryUserId] = useState('');
  const [items, setItems] = useState([]);
  const [error, setError] = useState('');

  const handleEventSubmit = (event) => {
    event.preventDefault();
    // TODO(frontend): fetch(`${API_BASE}/api/events`, { method: 'POST', ... })
    setError('');
  };

  const handleQuery = (event) => {
    event.preventDefault();
    // TODO(frontend): fetch(`${API_BASE}/api/trajectory/${encodeURIComponent(queryUserId)}`)
    setError('');
  };

  return (
    <main>
      <h1>用户轨迹采集与查询</h1>
      <p>API: {API_BASE}</p>

      <section>
        <h2>上报事件</h2>
        <form onSubmit={handleEventSubmit} data-testid="event-form">
          <label>
            Event ID
            <input
              data-testid="event-event-id"
              value={eventForm.eventId}
              onChange={(e) => setEventForm({ ...eventForm, eventId: e.target.value })}
            />
          </label>
          <label>
            User ID
            <input
              data-testid="event-user-id"
              value={eventForm.userId}
              onChange={(e) => setEventForm({ ...eventForm, userId: e.target.value })}
            />
          </label>
          <label>
            Event Type
            <input
              data-testid="event-event-type"
              value={eventForm.eventType}
              onChange={(e) => setEventForm({ ...eventForm, eventType: e.target.value })}
            />
          </label>
          <label>
            Timestamp
            <input
              data-testid="event-timestamp"
              value={eventForm.timestamp}
              onChange={(e) => setEventForm({ ...eventForm, timestamp: e.target.value })}
            />
          </label>
          <button type="submit" data-testid="submit-event">提交事件</button>
        </form>
      </section>

      <section>
        <h2>查询轨迹</h2>
        <form onSubmit={handleQuery} data-testid="query-form">
          <label>
            User ID
            <input
              data-testid="trajectory-user-id"
              value={queryUserId}
              onChange={(e) => setQueryUserId(e.target.value)}
            />
          </label>
          <button type="submit" data-testid="query-trajectory">查询轨迹</button>
        </form>
        <ul data-testid="trajectory-results">
          {items.map((item) => (
            <li key={item.eventId} data-testid="trajectory-item" data-event-id={item.eventId}>
              {item.eventId} / {item.eventType} / {item.timestamp}
            </li>
          ))}
        </ul>
      </section>

      <div data-testid="error-message" role="alert">{error}</div>
    </main>
  );
}