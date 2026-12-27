import axios from 'axios'

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 10000,
  headers: { 'Content-Type': 'application/json' }
})

function unwrap(response, fallbackMessage) {
  const body = response.data
  if (!body || body.code !== 'ok') {
    throw new Error(body?.message || fallbackMessage)
  }
  return body.data
}

export async function listRecords(params = {}) {
  const response = await http.get('/membership/records', { params })
  return unwrap(response, '查询会籍失败')
}

export async function listLogs(membershipId) {
  const response = await http.get(`/membership/records/${membershipId}/logs`)
  return unwrap(response, '查询操作日志失败')
}

export async function submitTransition(payload) {
  const response = await http.post('/membership/transition', payload)
  return unwrap(response, '状态流转失败')
}

export { http }
