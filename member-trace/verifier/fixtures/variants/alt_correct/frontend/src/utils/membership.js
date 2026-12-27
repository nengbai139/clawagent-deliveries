const TRANSITION_TABLE = Object.freeze({
  ACTIVE: Object.freeze(['FROZEN', 'CANCELLED']),
  FROZEN: Object.freeze(['ACTIVE', 'CANCELLED']),
  CANCELLED: Object.freeze([])
})

const LABEL_TABLE = new Map([
  ['ACTIVE', '正常'],
  ['FROZEN', '冻结'],
  ['CANCELLED', '注销']
])

export function targetsFor(status) {
  const list = TRANSITION_TABLE[status]
  return list ? Array.from(list) : []
}

export function statusLabel(status) {
  if (LABEL_TABLE.has(status)) {
    return LABEL_TABLE.get(status)
  }
  return status == null || status === '' ? '未知' : status
}

export function formatApiError(error) {
  const payload = error && error.response && error.response.data
  if (payload && payload.message) {
    return payload.message
  }
  if (payload && payload.code) {
    return `${payload.code}（HTTP ${(error.response && error.response.status) ?? '?'}）`
  }
  if (error && error.message) {
    return error.message
  }
  return '请求失败，请稍后重试'
}

export function createRequestId() {
  const stamp = Date.now().toString(36)
  const suffix = Math.random().toString(36).slice(2, 10)
  return `req-${stamp}-${suffix}`
}
