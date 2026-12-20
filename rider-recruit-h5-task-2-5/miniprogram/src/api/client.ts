/**
 * 契约 v1 客户端（Taro / 小程序侧）。
 *
 * ⚠️ 与 H5 侧 `web/src/api.ts` 同源：字段与路径完全一致，只把 fetch 换成 Taro 的 request。
 */

const BASE_URL = 'http://127.0.0.1:8000'

export interface Progress {
  done: number
  total: number
  fields: string[]
}

export interface StationSlot {
  slot_start: string
  remaining: number
}

export interface Station {
  id: string
  name: string
  distance_m: number
  open_quota: number
  slots: StationSlot[]
}

export interface PolicyCard {
  type: 'policy_answer'
  title: string
  text: string
  citation: { title: string; source: string }
  disclaimer: string
}

export interface StationCard {
  type: 'station_list'
  stations: Station[]
}

export type Card = PolicyCard | StationCard

export interface Message {
  role: 'assistant' | 'user'
  text: string
  card?: Card
}

export interface SessionReply {
  reply: string
  quick_replies: string[]
  progress: Progress
  actions: string[]
  card?: Card
}

export interface Candidate {
  id: string
  name_token: string | null
  phone_token: string | null
  birth_ym: string | null
  area_text: string | null
  job_type: string | null
  has_ebike: boolean | null
  start_text: string | null
  status: string
  source_channel: string
  station_id: string | null
}

export interface Booking {
  id: string
  candidate_id: string
  station_id: string
  slot_start: string
  status: 'booked' | 'cancelled' | 'done' | 'no_show'
}

interface Envelope<T> {
  success: boolean
  data?: T
  error?: string | null
}

function request<T>(path: string, method: 'GET' | 'POST' | 'PATCH', body?: unknown): Promise<T> {
  return new Promise((resolve, reject) => {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const Taro = require('@tarojs/taro')
    Taro.request({
      url: `${BASE_URL}${path}`,
      method,
      header: { 'Content-Type': 'application/json' },
      data: body,
      success: (res: { statusCode: number; data: Envelope<T> }) => {
        if (res.statusCode >= 200 && res.statusCode < 300 && res.data && res.data.success) {
          resolve(res.data.data as T)
          return
        }
        reject(new Error(res.data?.error || `HTTP ${res.statusCode}`))
      },
      fail: (err: { errMsg: string }) => reject(new Error(err.errMsg)),
    })
  })
}

export function createConsent(version: string, at: string, sourceChannel: string) {
  return request<{ consent_id: string; version: string; at: string }>(
    '/api/v1/consents',
    'POST',
    { version, at, source_channel: sourceChannel },
  )
}

export function createSession(sourceChannel: string, consentId: string) {
  return request<{ session_id: string; reply: string; quick_replies: string[]; progress: Progress }>(
    '/api/v1/agent/sessions',
    'POST',
    { source_channel: sourceChannel, consent_id: consentId },
  )
}

export function getSession(sessionId: string) {
  return request<{
    session_id: string
    state: string
    messages: Message[]
    progress: Progress
    candidate_id: string | null
    consent_id: string | null
  }>(`/api/v1/agent/sessions/${encodeURIComponent(sessionId)}`, 'GET')
}

export function sendMessage(sessionId: string, text: string) {
  return request<SessionReply>(
    `/api/v1/agent/sessions/${encodeURIComponent(sessionId)}/messages`,
    'POST',
    { text },
  )
}

export function getMe(sessionId: string) {
  return request<{ candidate: Candidate | null; progress: Progress }>(
    `/api/v1/me?session_id=${encodeURIComponent(sessionId)}`,
    'GET',
  )
}

export function patchMe(sessionId: string, field: string, value: string) {
  return request<{ candidate: Candidate; progress: Progress }>(
    `/api/v1/me?session_id=${encodeURIComponent(sessionId)}`,
    'PATCH',
    { field, value },
  )
}

export function exportMe(sessionId: string) {
  return request<{ exported_at: string; candidate: Candidate | null }>(
    `/api/v1/me/export?session_id=${encodeURIComponent(sessionId)}`,
    'GET',
  )
}

export function revokeMe(sessionId: string) {
  return request<{ ok: boolean; revoked: boolean }>(
    `/api/v1/me/revoke?session_id=${encodeURIComponent(sessionId)}`,
    'POST',
  )
}

export function listStations() {
  return request<{ stations: Station[] }>('/api/v1/stations', 'GET')
}

export function createBooking(candidateId: string, stationId: string, slotStart: string) {
  return request<Booking>('/api/v1/bookings', 'POST', {
    candidate_id: candidateId,
    station_id: stationId,
    slot_start: slotStart,
  })
}

export function rescheduleBooking(bookingId: string, slotStart: string) {
  return request<Booking>(`/api/v1/bookings/${encodeURIComponent(bookingId)}/reschedule`, 'POST', {
    slot_start: slotStart,
  })
}

export function cancelBooking(bookingId: string) {
  return request<Booking>(`/api/v1/bookings/${encodeURIComponent(bookingId)}/cancel`, 'POST')
}
