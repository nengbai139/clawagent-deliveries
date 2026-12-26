import axios from 'axios'

// TODO: 按 requirements/brief.md 实现接口调用，统一 baseURL 为 /api（或 VITE_API_BASE）。
const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 10000,
  headers: { 'Content-Type': 'application/json' }
})

export async function listRecords() {
  throw new Error('TODO: 调用 GET /api/membership/records')
}

export async function listLogs() {
  throw new Error('TODO: 调用 GET /api/membership/records/{id}/logs')
}

export async function submitTransition() {
  throw new Error('TODO: 调用 POST /api/membership/transition')
}

export { http }
