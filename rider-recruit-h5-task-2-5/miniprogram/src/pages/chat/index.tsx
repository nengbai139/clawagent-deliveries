import { useEffect, useState } from 'react'
import { View, Text, Button, Input, ScrollView } from '@tarojs/components'
import Taro from '@tarojs/taro'
import {
  createBooking,
  createSession,
  getSession,
  sendMessage,
  type Card,
  type Message,
  type StationListCard,
} from '../../api/client'
import { loadState, saveState } from '../../utils/store'

const FIELD_LABELS: Record<string, string> = {
  name: '姓名',
  phone: '手机号',
  birth_ym: '出生年月',
  area_text: '所在区域',
  job_type: '工作类型',
  has_ebike: '电动车',
  start_text: '可开始时间',
}

function formatSlot(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}月${d.getDate()}日 ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export default function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [progress, setProgress] = useState({ done: 0, total: 7, fields: [] as string[] })
  const [quickReplies, setQuickReplies] = useState<string[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [candidateId, setCandidateId] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function boot() {
      const s = loadState()
      if (!s.consentId) {
        Taro.redirectTo({ url: '/pages/consent/index' })
        return
      }
      if (s.sessionId) {
        try {
          const got = await getSession(s.sessionId)
          if (cancelled) return
          setSessionId(got.session_id)
          setMessages(got.messages)
          setProgress(got.progress)
          setCandidateId(got.candidate_id)
          return
        } catch {
          /* 会话失效 ⇒ 重建 */
        }
      }
      try {
        const r = await createSession(s.sourceChannel, s.consentId)
        if (cancelled) return
        setSessionId(r.session_id)
        setMessages([{ role: 'assistant', text: r.reply }])
        setProgress(r.progress)
        saveState({ ...s, sessionId: r.session_id })
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : '会话创建失败')
      }
    }
    void boot()
    return () => {
      cancelled = true
    }
  }, [])

  async function send(text: string) {
    const t = text.trim()
    if (!t || sending || !sessionId) return
    setError('')
    setSending(true)
    const withUser: Message[] = [...messages, { role: 'user', text: t }]
    setMessages(withUser)
    setInput('')
    try {
      const r = await sendMessage(sessionId, t)
      const withReply: Message[] = [...withUser, { role: 'assistant', text: r.reply, card: r.card }]
      setMessages(withReply)
      setProgress(r.progress)
      setQuickReplies(r.quick_replies || [])
      const s = loadState()
      saveState({ ...s, messages: withReply, progress: r.progress, pendingText: null })
    } catch (e) {
      // 断网：回滚乐观气泡，待发消息落盘，恢复后自动补发
      setMessages(messages)
      const s = loadState()
      saveState({ ...s, pendingText: t })
      setError(e instanceof Error ? e.message : '发送失败')
    } finally {
      setSending(false)
    }
  }

  async function book(stationId: string, slotStart: string) {
    if (!sessionId) return
    let cid = candidateId
    if (!cid) {
      try {
        const got = await getSession(sessionId)
        cid = got.candidate_id
        setCandidateId(cid)
      } catch {
        /* ignore */
      }
    }
    if (!cid) {
      setError('尚未生成候选人档案，请先完成 7 项报名信息')
      return
    }
    try {
      const b = await createBooking(cid, stationId, slotStart)
      const s = loadState()
      saveState({ ...s, booking: b, stationId })
      Taro.redirectTo({ url: '/pages/result/index' })
    } catch (e) {
      setError(e instanceof Error ? e.message : '预约失败')
    }
  }

  return (
    <View className="page">
      <View className="ai-banner">
        <Text className="ai-badge">AI</Text>
        <Text>本服务由 AI 提供</Text>
        <Text className="handoff" onClick={() => void send('转人工')}>
          转人工
        </Text>
      </View>
      <View className="progress">
        <Text>报名进度：{progress.done}/{progress.total}</Text>
        <View className="progress-bar">
          <View
            className="fill"
            style={{ width: `${Math.round((progress.done / Math.max(1, progress.total)) * 100)}%` }}
          />
        </View>
      </View>
      <ScrollView className="messages" scrollY scrollIntoView="bottom">
        {messages.map((m, i) => (
          <View className={`bubble ${m.role}`} key={i}>
            <Text>{m.text}</Text>
            {m.card && m.card.type === 'policy_answer' ? (
              <View className="card-inline">
                <Text>{(m.card as { title: string }).title}</Text>
                <Text>{(m.card as { text: string }).text}</Text>
                <Text className="citation">
                  出处：{(m.card as { citation: { title: string } }).citation.title}
                </Text>
                <Text className="disclaimer">{(m.card as { disclaimer: string }).disclaimer}</Text>
              </View>
            ) : null}
            {m.card && m.card.type === 'station_list' ? (
              <View className="card-inline">
                <Text>推荐站点</Text>
                {(m.card as StationListCard).stations.map((s) => (
                  <View key={s.id}>
                    <Text>
                      {s.name} · 距离 {(s.distance_m / 1000).toFixed(1)} km · 在招 {s.open_quota} 人
                    </Text>
                    <View>
                      {s.slots.map((slot) => (
                        <View
                          className="slot-btn"
                          key={slot.slot_start}
                          onClick={() => void book(s.id, slot.slot_start)}
                        >
                          {formatSlot(slot.slot_start)}（余 {slot.remaining}）
                        </View>
                      ))}
                    </View>
                  </View>
                ))}
              </View>
            ) : null}
          </View>
        ))}
      </ScrollView>
      {quickReplies.length > 0 ? (
        <View className="quick-replies">
          {quickReplies.map((q) => (
            <View className="quick" key={q} onClick={() => void send(q)}>
              {q}
            </View>
          ))}
        </View>
      ) : null}
      {error ? <Text className="error">{error}</Text> : null}
      <View className="composer">
        <Input
          className="input"
          value={input}
          placeholder="输入内容"
          onInput={(e) => setInput(e.detail.value)}
        />
        <Button className="primary" disabled={sending || !input.trim()} onClick={() => void send(input)}>
          发送
        </Button>
      </View>
      <Button className="secondary" onClick={() => Taro.navigateTo({ url: '/pages/me/index' })}>
        个人信息自助
      </Button>
    </View>
  )
}
