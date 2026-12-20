export interface PolicyAnswerCard {
  type: 'policy_answer'
  title: string
  text: string
  citation: { title: string; source: string }
  disclaimer: string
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

export interface StationListCard {
  type: 'station_list'
  stations: Station[]
}

export type Card = PolicyAnswerCard | StationListCard

export interface Message {
  role: 'assistant' | 'user'
  text: string
  card?: Card
}

export interface Progress {
  done: number
  total: number
  fields: string[]
}

export interface SessionReply {
  reply: string
  quick_replies: string[]
  progress: Progress
  actions: string[]
  card?: Card
}

export interface SessionState {
  session_id: string
  source_channel: string
  state: string
  messages: Message[]
  progress: Progress
  candidate_id: string | null
  consent_id: string | null
}

export interface ConsentRecord {
  consent_id: string
  version: string
  at: string
  source_channel: string
  revoked: boolean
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

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const j = (await res.json()) as { detail?: string }
      if (j.detail) detail = j.detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return (await res.json()) as T
}

export function createConsent(version: string, at: string, sourceChannel: string): Promise<ConsentRecord> {
  return req<ConsentRecord>('/api/v1/consents', {
    method: 'POST',
    body: JSON.stringify({ version, at, source_channel: sourceChannel }),
  })
}

export function createSession(sourceChannel: string, consentId: string): Promise<SessionState & { reply: string; quick_replies: string[] }> {
  return req('/api/v1/agent/sessions', {
    method: 'POST',
    body: JSON.stringify({ source_channel: sourceChannel, consent_id: consentId }),
  })
}

export function getSession(sessionId: string): Promise<SessionState> {
  return req<SessionState>(`/api/v1/agent/sessions/${encodeURIComponent(sessionId)}`)
}

export function sendMessage(sessionId: string, text: string): Promise<SessionReply> {
  return req<SessionReply>(`/api/v1/agent/sessions/${encodeURIComponent(sessionId)}/messages`, {
    method: 'POST',
    body: JSON.stringify({ text }),
  })
}

export function getMe(sessionId: string): Promise<{ candidate: Candidate | null; progress: Progress; session_id: string }> {
  return req(`/api/v1/me?session_id=${encodeURIComponent(sessionId)}`)
}

export function patchMe(sessionId: string, field: string, value: string): Promise<{ candidate: Candidate; progress: Progress }> {
  return req(`/api/v1/me?session_id=${encodeURIComponent(sessionId)}`, {
    method: 'PATCH',
    body: JSON.stringify({ field, value }),
  })
}

export function exportMe(sessionId: string): Promise<{ exported_at: string; candidate: Candidate | null }> {
  return req(`/api/v1/me/export?session_id=${encodeURIComponent(sessionId)}`)
}

export function revokeMe(sessionId: string): Promise<{ ok: boolean; revoked: boolean }> {
  return req(`/api/v1/me/revoke?session_id=${encodeURIComponent(sessionId)}`, { method: 'POST' })
}

export function createBooking(candidateId: string, stationId: string, slotStart: string): Promise<Booking> {
  return req<Booking>('/api/v1/bookings', {
    method: 'POST',
    body: JSON.stringify({ candidate_id: candidateId, station_id: stationId, slot_start: slotStart }),
  })
}

export function rescheduleBooking(bookingId: string, slotStart: string): Promise<Booking> {
  return req<Booking>(`/api/v1/bookings/${encodeURIComponent(bookingId)}/reschedule`, {
    method: 'POST',
    body: JSON.stringify({ slot_start: slotStart }),
  })
}

export function cancelBooking(bookingId: string): Promise<Booking> {
  return req<Booking>(`/api/v1/bookings/${encodeURIComponent(bookingId)}/cancel`, { method: 'POST' })
}
