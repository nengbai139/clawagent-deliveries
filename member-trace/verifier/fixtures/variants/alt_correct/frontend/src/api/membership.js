import axios from 'axios'

const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api'
})

function pickData(response) {
  const body = response.data
  if (!body || body.code !== 'ok') {
    const err = new Error((body && body.message) || '接口调用失败')
    err.response = response
    throw err
  }
  return body.data
}

export function listRecords(filters = {}) {
  const query = {}
  if (filters.status) query.status = filters.status
  if (filters.keyword) query.keyword = filters.keyword
  return client.get('/membership/records', { params: query }).then(pickData)
}

export function listLogs(membershipId) {
  return client.get(`/membership/records/${membershipId}/logs`).then(pickData)
}

export function submitTransition(payload) {
  return client.post('/membership/transition', payload).then(pickData)
}
