import { useState } from 'react';

const env = import.meta.env || {};
const API_BASE = env.VITE_API_BASE || 'http://localhost:3000';
const API_TOKEN = env.VITE_API_TOKEN || 'dev-token';

const EMPTY_EVENT_FORM = { eventId: '', userId: '', eventType: '', timestamp: '' };

function buildHeaders() {
  return {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${API_TOKEN}`,
  };
}

/**
 * 参考解前端：
 *  - 事件上报表单：POST /api/events，成功后清空输入框
 *  - 轨迹查询：GET /api/trajectory/:userId?page=1&pageSize=20，分页渲染结果
 *  - 错误态：展示 HTTP 状态码（401/429 等）
 */
export default function App() {
  const [eventForm, setEventForm] = useState(EMPTY_EVENT_FORM);
  const [queryUserId, setQueryUserId] = useState('');
  const [items, setItems] = useState([]);
  const [pagination, setPagination] = useState(null);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');

  const updateField = (field) => (event) => {
    setEventForm((prev) => ({ ...prev, [field]: event.target.value }));
  };

  const handleEventSubmit = async (event) => {
    event.preventDefault();
    setStatus('');
    setError('');
    const payload = {
      userId: eventForm.userId.trim(),
      eventType: eventForm.eventType.trim(),
      timestamp: eventForm.timestamp.trim(),
    };
    if (eventForm.eventId.trim() !== '') payload.eventId = eventForm.eventId.trim();

    try {
      const response = await fetch(`${API_BASE}/api/events`, {
        method: 'POST',
        headers: buildHeaders(),
        body: JSON.stringify(payload),
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) {
        setError(`上报失败（${response.status}）：${body?.error?.code || 'unknown_error'}`);
        return;
      }
      setEventForm(EMPTY_EVENT_FORM);
      setStatus(body.idempotent ? '事件已存在（幂等返回）' : '事件上报成功');
    } catch (err) {
      setError(`上报请求异常：${err.message}`);
    }
  };

  const handleQuery = async (event) => {
    event.preventDefault();
    setStatus('');
    setError('');
    const userId = queryUserId.trim();
    try {
      const response = await fetch(
        `${API_BASE}/api/trajectory/${encodeURIComponent(userId)}?page=1&pageSize=20`,
        { method: 'GET', headers: buildHeaders() },
      );
      const body = await response.json().catch(() => ({}));
      if (!response.ok) {
        setItems([]);
        setPagination(null);
        setError(`查询失败（${response.status}）：${body?.error?.code || 'unknown_error'}`);
        return;
      }
      setItems(Array.isArray(body.items) ? body.items : []);
      setPagination(body.pagination || null);
    } catch (err) {
      setError(`查询请求异常：${err.message}`);
    }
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
            <input data-testid="event-event-id" value={eventForm.eventId} onChange={updateField('eventId')} />
          </label>
          <label>
            User ID
            <input data-testid="event-user-id" value={eventForm.userId} onChange={updateField('userId')} />
          </label>
          <label>
            Event Type
            <input data-testid="event-event-type" value={eventForm.eventType} onChange={updateField('eventType')} />
          </label>
          <label>
            Timestamp
            <input data-testid="event-timestamp" value={eventForm.timestamp} onChange={updateField('timestamp')} />
          </label>
          <button type="submit" data-testid="submit-event">提交事件</button>
        </form>
        <div data-testid="form-status">{status}</div>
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
        {pagination && (
          <p data-testid="pagination-summary">
            page {pagination.page} / {pagination.totalPages || 1} · total {pagination.total}
          </p>
        )}
      </section>

      <div data-testid="error-message" role="alert">{error}</div>
    </main>
  );
}