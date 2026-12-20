/** 小程序侧的会话状态持久化（与 H5 同样的键名，便于两端共用一份契约）。 */

const KEY = 'clawhunt1807_state_v1'

export interface AppState {
  sourceChannel: string
  consentId: string | null
  consentVersion: string | null
  consentAt: string | null
  sessionId: string | null
  candidateId: string | null
  messages: Array<{ role: 'assistant' | 'user'; text: string; card?: unknown }>
  progress: { done: number; total: number; fields: string[] }
  booking: {
    id: string
    candidate_id: string
    station_id: string
    slot_start: string
    status: string
  } | null
  stationId: string | null
  pendingText: string | null
}

export const emptyState: AppState = {
  sourceChannel: 'direct',
  consentId: null,
  consentVersion: null,
  consentAt: null,
  sessionId: null,
  candidateId: null,
  messages: [],
  progress: { done: 0, total: 7, fields: [] },
  booking: null,
  stationId: null,
  pendingText: null,
}

export function loadState(): AppState {
  try {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const Taro = require('@tarojs/taro')
    const raw = Taro.getStorageSync(KEY)
    if (!raw) return { ...emptyState }
    return { ...emptyState, ...(JSON.parse(raw) as Partial<AppState>) }
  } catch {
    return { ...emptyState }
  }
}

export function saveState(s: AppState): void {
  try {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const Taro = require('@tarojs/taro')
    Taro.setStorageSync(KEY, JSON.stringify(s))
  } catch {
    /* ignore */
  }
}

export function clearState(): void {
  try {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const Taro = require('@tarojs/taro')
    Taro.removeStorageSync(KEY)
  } catch {
    /* ignore */
  }
}
