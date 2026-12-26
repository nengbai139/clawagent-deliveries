// TODO: 按 requirements/brief.md 实现状态标签、状态机目标状态与错误信息格式化。
export const STATUSES = ['ACTIVE', 'FROZEN', 'CANCELLED']

export const STATUS_LABELS = {}

export const ALLOWED_TRANSITIONS = {}

export function targetsFor(status) {
  return ALLOWED_TRANSITIONS[status] || []
}

export function statusLabel(status) {
  return STATUS_LABELS[status] || status || '未知'
}

export function formatApiError(error) {
  return error?.message || '请求失败'
}

export function createRequestId() {
  return `req-${Date.now()}`
}
