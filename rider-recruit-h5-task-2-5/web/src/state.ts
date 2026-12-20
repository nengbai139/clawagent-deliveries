import type { Booking, Message, Progress } from './api'

const KEY = 'clawhunt1807_state_v1'

export interface AppState {
  sourceChannel: string
  consentId: string | null
  consentVersion: string | null
  consentAt: string | null
  sessionId: string | null
  candidateId: string | null
  messages: Message[]
  progress: Progress
  booking: Booking | null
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
    const raw = localStorage.getItem(KEY)
    if (!raw) return { ...emptyState }
    const parsed = JSON.parse(raw) as Partial<AppState>
    return { ...emptyState, ...parsed }
  } catch {
    return { ...emptyState }
  }
}

export function saveState(s: AppState): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(s))
  } catch {
    /* storage may be unavailable in private mode */
  }
}

export function clearState(): void {
  try {
    localStorage.removeItem(KEY)
  } catch {
    /* ignore */
  }
}
