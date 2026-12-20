import { useCallback, useEffect, useRef, useState } from 'react'
import type { Ctx } from '../App'
import {
  createBooking,
  createSession,
  getSession,
  sendMessage,
  type Card,
  type PolicyAnswerCard,
  type StationListCard,
  type Message,
} from '../api'

const FIELD_LABELS: Record<string, string> = {
  name: '姓名',
  phone: '手机号',
  birth_ym: '出生年月',
  area_text: '所在区域',
  job_type: '工作类型',
  has_ebike: '电动车',
  start_text: '可开始时间',
}

interface SpeechRecognitionLike {
  lang: string
  interimResults: boolean
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onerror: (() => void) | null
  start: () => void
}

function getSpeechRecognition(): (new () => SpeechRecognitionLike) | null {
  const w = window as unknown as {
    SpeechRecognition?: new () => SpeechRecognitionLike
    webkitSpeechRecognition?: new () => SpeechRecognitionLike
  }
  return w.SpeechRecognition || w.webkitSpeechRecognition || null
}

function formatSlot(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}月${d.getDate()}日 ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export default function ChatPage({ ctx }: { ctx: Ctx }) {
  const { state, update, navigate } = ctx
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [offline, setOffline] = useState(typeof navigator !== 'undefined' && navigator.onLine === false)
  const [quickReplies, setQuickReplies] = useState<string[]>([])
  const [actions, setActions] = useState<string[]>([])
  const [error, setError] = useState('')
  const [voiceHint, setVoiceHint] = useState('')
  const [booting, setBooting] = useState(true)
  const listRef = useRef<HTMLDivElement | null>(null)

  const appendAssistant = useCallback(
    (text: string, card?: Card) => {
      update({ messages: [...state.messages, { role: 'assistant', text, card }] })
    },
    [state.messages, update],
  )

  // 进入对话页：没有同意 ⇒ 回同意页；没有会话 ⇒ 建会话；有会话 ⇒ 恢复。
  useEffect(() => {
    let cancelled = false
    async function boot() {
      if (!state.consentId) {
        navigate('/consent')
        return
      }
      if (state.sessionId) {
        try {
          const s = await getSession(state.sessionId)
          if (cancelled) return
          update({
            messages: s.messages as Message[],
            progress: s.progress,
            candidateId: s.candidate_id,
          })
          setBooting(false)
          return
        } catch {
          /* 会话丢了 ⇒ 重建 */
        }
      }
      try {
        const r = await createSession(state.sourceChannel, state.consentId)
        if (cancelled) return
        update({
          sessionId: r.session_id,
          messages: [{ role: 'assistant', text: r.reply }],
          progress: r.progress,
        })
        setBooting(false)
      } catch (e: unknown) {
        if (!cancelled) setError(e instanceof Error ? e.message : '会话创建失败')
      }
    }
    void boot()
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const onOff = () => setOffline(true)
    const onOn = () => setOffline(false)
    window.addEventListener('offline', onOff)
    window.addEventListener('online', onOn)
    return () => {
      window.removeEventListener('offline', onOff)
      window.removeEventListener('online', onOn)
    }
  }, [])

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight
    }
  }, [state.messages])

  const send = useCallback(
    async (raw: string) => {
      const text = raw.trim()
      if (!text || sending || !state.sessionId) return
      setError('')
      setSending(true)
      const withUser: Message[] = [...state.messages, { role: 'user', text }]
      update({ messages: withUser })
      setInput('')
      try {
        const r = await sendMessage(state.sessionId, text)
        const withReply: Message[] = [...withUser, { role: 'assistant', text: r.reply, card: r.card }]
        update({ messages: withReply, progress: r.progress, pendingText: null })
        setQuickReplies(r.quick_replies || [])
        setActions(r.actions || [])
        if ((r.actions || []).includes('end_minor')) {
          setQuickReplies([])
        }
      } catch (e: unknown) {
        // 断网：回滚乐观气泡，把待发消息存下来，恢复后自动重发（会话与进度不丢）
        update({ messages: state.messages, pendingText: text })
        setError(offline ? '网络已断开，消息已保存，恢复后自动发送' : e instanceof Error ? e.message : '发送失败')
      } finally {
        setSending(false)
      }
    },
    [offline, sending, state.messages, state.sessionId, update],
  )

  // 恢复联网后：重发待发消息
  useEffect(() => {
    if (!offline && state.pendingText && state.sessionId && !sending) {
      const pending = state.pendingText
      update({ pendingText: null })
      void send(pending)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offline, state.pendingText])

  // 顶部横幅的「转人工」按钮
  useEffect(() => {
    const onHandoff = () => void send('转人工')
    window.addEventListener('clawhunt:handoff', onHandoff)
    return () => window.removeEventListener('clawhunt:handoff', onHandoff)
  }, [send])

  function startVoice() {
    const SR = getSpeechRecognition()
    if (!SR) {
      setVoiceHint('当前浏览器不支持语音输入，请使用文字输入')
      return
    }
    setVoiceHint('正在聆听…')
    try {
      const rec = new SR()
      rec.lang = 'zh-CN'
      rec.interimResults = false
      rec.onresult = (ev) => {
        const transcript = ev.results[0][0].transcript
        setInput(transcript)
        setVoiceHint('语音识别完成，可修改后发送')
      }
      rec.onerror = () => setVoiceHint('语音识别失败，已回退到文字输入')
      rec.start()
    } catch {
      setVoiceHint('语音识别失败，已回退到文字输入')
    }
  }

  async function book(stationId: string, slotStart: string) {
    if (!state.sessionId) return
    let candidateId = state.candidateId
    if (!candidateId) {
      try {
        const s = await getSession(state.sessionId)
        candidateId = s.candidate_id
        update({ candidateId })
      } catch {
        /* ignore */
      }
    }
    if (!candidateId) {
      setError('尚未生成候选人档案，请先完成 7 项报名信息')
      return
    }
    try {
      const b = await createBooking(candidateId, stationId, slotStart)
      update({ booking: b, stationId })
      navigate('/result')
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '预约失败')
    }
  }

  const showStations = actions.includes('show_stations')

  return (
    <section className="chat-page" data-testid="chat-page">
      <div className="progress" data-testid="progress">
        <div className="progress-label">
          报名进度：<span data-testid="progress-count">{state.progress.done}</span>/{state.progress.total}
        </div>
        <div className="bar">
          <div
            className="bar-fill"
            style={{ width: `${Math.round((state.progress.done / Math.max(1, state.progress.total)) * 100)}%` }}
          />
        </div>
        <div className="chips">
          {state.progress.fields.map((f) => (
            <span className="chip" key={f}>
              {FIELD_LABELS[f] || f}
            </span>
          ))}
        </div>
      </div>

      {offline && (
        <div className="offline-banner" data-testid="offline-banner" role="alert">
          网络已断开，已保存当前进度；恢复后会自动继续。
        </div>
      )}

      <div className="messages" ref={listRef} data-testid="messages">
        {booting && <p className="muted">正在连接 AI 招聘助手…</p>}
        {state.messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`} data-testid={`msg-${m.role}`}>
            <p>{m.text}</p>
            {m.card && m.card.type === 'policy_answer' && <PolicyCard card={m.card} />}
            {m.card && m.card.type === 'station_list' && (
              <StationCard card={m.card} onBook={book} />
            )}
          </div>
        ))}
        {showStations && (
          <p className="muted" data-testid="stations-hint">
            请在上方站点推荐卡中选择可约时段完成预约。
          </p>
        )}
      </div>

      {quickReplies.length > 0 && (
        <div className="quick-replies" data-testid="quick-replies">
          {quickReplies.map((q) => (
            <button
              key={q}
              type="button"
              className="quick"
              data-testid={`quick-${q}`}
              onClick={() => void send(q)}
            >
              {q}
            </button>
          ))}
        </div>
      )}

      {error && (
        <p className="error" role="alert" data-testid="chat-error">
          {error}
        </p>
      )}
      {voiceHint && (
        <p className="muted" data-testid="voice-hint">
          {voiceHint}
        </p>
      )}

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault()
          void send(input)
        }}
      >
        <input
          type="text"
          data-testid="chat-input"
          placeholder="输入内容，或点右侧语音"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          aria-label="输入消息"
        />
        <button type="button" className="icon-btn" data-testid="voice-btn" onClick={startVoice} aria-label="语音输入">
          🎤
        </button>
        <button type="submit" className="primary" data-testid="send-btn" disabled={sending || !input.trim()}>
          发送
        </button>
      </form>
      <div className="chat-actions">
        <button type="button" className="secondary" data-testid="handoff-btn" onClick={() => void send('转人工')}>
          转人工
        </button>
        <button type="button" className="secondary" data-testid="go-me" onClick={() => navigate('/me')}>
          个人信息自助
        </button>
      </div>
    </section>
  )
}

function PolicyCard({ card }: { card: PolicyAnswerCard }) {
  return (
    <div className="card-inline" data-testid="policy-card">
      <div className="card-title">{card.title}</div>
      <p>{card.text}</p>
      <div className="citation" data-testid="policy-citation">
        出处：{card.citation.title}（{card.citation.source}）
      </div>
      <div className="disclaimer" data-testid="policy-disclaimer">
        {card.disclaimer}
      </div>
    </div>
  )
}

function StationCard({ card, onBook }: { card: StationListCard; onBook: (stationId: string, slot: string) => void }) {
  return (
    <div className="card-inline" data-testid="station-card">
      <div className="card-title">推荐站点</div>
      {card.stations.map((s) => (
        <div key={s.id} className="station" data-testid={`station-${s.id}`}>
          <div className="station-head">
            <strong>{s.name}</strong>
            <span className="muted">
              距离 {(s.distance_m / 1000).toFixed(1)} km · 在招 {s.open_quota} 人
            </span>
          </div>
          <div className="slots">
            {s.slots.map((slot) => (
              <button
                key={slot.slot_start}
                type="button"
                className="slot-btn"
                data-testid={`slot-${s.id}-${slot.slot_start}`}
                disabled={slot.remaining <= 0}
                onClick={() => onBook(s.id, slot.slot_start)}
              >
                {formatSlot(slot.slot_start)}（余 {slot.remaining}）
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
