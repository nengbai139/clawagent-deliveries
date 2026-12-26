export const STATUSES = ['ACTIVE', 'FROZEN', 'CANCELLED']

export const STATUS_LABELS = {
  ACTIVE: '正常',
  FROZEN: '冻结',
  CANCELLED: '注销'
}

export const ALLOWED_TRANSITIONS = {
  ACTIVE: ['FROZEN', 'CANCELLED'],
  FROZEN: ['ACTIVE', 'CANCELLED'],
  CANCELLED: []
}

export function targetsFor(status) {
  return [...(ALLOWED_TRANSITIONS[status] || [])]
}

export function statusLabel(status) {
  return STATUS_LABELS[status] || status || '未知'
}

export function formatApiError(error) {
  if (error?.response?.data?.message) {
    return error.response.data.message
  }
  if (error?.response?.data?.code) {
    return `${error.response.data.code}（HTTP ${error.response.status ?? '?'}）`
  }
  if (error?.message) {
    return error.message
  }
  return '请求失败，请稍后重试'
}

export function createRequestId() {
  return `req-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}
