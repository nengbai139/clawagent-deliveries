import { useState } from 'react';

/**
 * Verifier 夹具：另一份独立正确前端实现（结构不同，契约一致）。
 */
const API_BASE = (import.meta.env && import.meta.env.VITE_API_BASE) || 'http://localhost:3000';
const API_TOKEN = (import.meta.env && import.meta.env.VITE_API_TOKEN) || 'dev-token';

async function apiRequest(path, options = {}) {
  return fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      Authorization: `Bearer ${API_TOKEN}`,
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {}),
    },
  });
}

export default function App() {
  const [eventId, setEventId] = useState('');
  const [userId, setUserId] = useState('');
  const [eventType, setEventType] = useState('');
  const [timestamp, setTimestamp] = useState('');
  const [lookupUser, setLookupUser] = useState('');
  const [rows, setRows] = useState([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function submitEvent(e) {
    e.preventDefault();
    setMessage('');
    setError('');
    const body = { userId, eventType, timestamp };
    if (eventId) body.eventId = eventId;
    try {
      const res = await apiRequest('/api/events', { method: 'POST', body: JSON.stringify(body) });
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(`${res.status} ${payload?.error?.code || 'error'}`);
        return;
      }
      setEventId('');
      setUserId('');
      setEventType('');
      setTimestamp('');
      setMessage(payload.idempotent ? 'duplicate accepted' : 'created');
    } catch (err) {
      setError(String(err && err.message));
    }
  }

  async function lookup(e) {
    e.preventDefault();
    setMessage('');
    setError('');
    try {
      const res = await apiRequest(`/api/trajectory/${encodeURIComponent(lookupUser.trim())}?page=1&pageSize=20`);
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) {
        setRows([]);
        setError(`${res.status} ${payload?.error?.code || 'error'}`);
        return;
      }
      setRows(Array.isArray(payload.items) ? payload.items : []);
    } catch (err) {
      setError(String(err && err.message));
    }
  }

  return (
    <div>
      <form onSubmit={submitEvent} data-testid="event-form">
        <input data-testid="event-event-id" value={eventId} onChange={(e) => setEventId(e.target.value)} />
        <input data-testid="event-user-id" value={userId} onChange={(e) => setUserId(e.target.value)} />
        <input data-testid="event-event-type" value={eventType} onChange={(e) => setEventType(e.target.value)} />
        <input data-testid="event-timestamp" value={timestamp} onChange={(e) => setTimestamp(e.target.value)} />
        <button type="submit" data-testid="submit-event">submit</button>
      </form>

      <form onSubmit={lookup} data-testid="query-form">
        <input data-testid="trajectory-user-id" value={lookupUser} onChange={(e) => setLookupUser(e.target.value)} />
        <button type="submit" data-testid="query-trajectory">query</button>
      </form>

      <ul data-testid="trajectory-results">
        {rows.map((row) => (
          <li key={row.eventId} data-testid="trajectory-item" data-event-id={row.eventId}>
            {row.eventId}:{row.eventType}
          </li>
        ))}
      </ul>

      <span data-testid="form-status">{message}</span>
      <span data-testid="error-message">{error}</span>
    </div>
  );
}