import { useEffect, useState } from 'react'
import { View, Text, Button, Input } from '@tarojs/components'
import Taro from '@tarojs/taro'
import { exportMe, getMe, patchMe, revokeMe, type Candidate } from '../../api/client'
import { clearState, loadState, saveState } from '../../utils/store'

const FIELDS: Array<{ key: keyof Candidate; label: string }> = [
  { key: 'name_token', label: '姓名' },
  { key: 'phone_token', label: '手机号' },
  { key: 'birth_ym', label: '出生年月' },
  { key: 'area_text', label: '所在区域' },
  { key: 'job_type', label: '工作类型' },
  { key: 'has_ebike', label: '是否有电动车' },
  { key: 'start_text', label: '可开始时间' },
]

function displayValue(key: string, v: unknown): string {
  if (v === null || v === undefined || v === '') return '未填写'
  if (key === 'has_ebike') return v === true ? '是' : '否'
  if (key === 'job_type') {
    const m: Record<string, string> = { fulltime: '全职', parttime: '兼职', undecided: '待定' }
    return m[String(v)] || String(v)
  }
  if (key === 'name_token' || key === 'phone_token') return `${String(v)}（已脱敏）`
  return String(v)
}

export default function Me() {
  const [cand, setCand] = useState<Candidate | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [editValue, setEditValue] = useState('')
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    const s = loadState()
    if (!s.sessionId) return
    getMe(s.sessionId)
      .then((r) => setCand(r.candidate))
      .catch(() => setError('读取个人信息失败'))
  }, [])

  async function saveEdit(field: string) {
    const s = loadState()
    if (!s.sessionId) return
    try {
      const r = await patchMe(s.sessionId, field, editValue)
      setCand(r.candidate)
      setEditing(null)
      setEditValue('')
      setMsg('已更正')
    } catch (e) {
      setError(e instanceof Error ? e.message : '更正失败')
    }
  }

  async function downloadCopy() {
    const s = loadState()
    if (!s.sessionId) return
    try {
      const data = await exportMe(s.sessionId)
      Taro.setClipboardData({ data: JSON.stringify(data, null, 2) })
      setMsg('信息副本已复制到剪贴板')
    } catch (e) {
      setError(e instanceof Error ? e.message : '下载失败')
    }
  }

  async function revoke() {
    const s = loadState()
    if (!s.sessionId) return
    try {
      await revokeMe(s.sessionId)
      clearState()
      Taro.reLaunch({ url: '/pages/home/index' })
    } catch (e) {
      setError(e instanceof Error ? e.message : '撤回失败')
    }
  }

  return (
    <View className="page">
      <View className="ai-banner">
        <Text className="ai-badge">AI</Text>
        <Text>本服务由 AI 提供</Text>
      </View>
      <View className="card">
        <Text className="title">我的信息</Text>
        {error ? <Text className="error">{error}</Text> : null}
        {msg ? <Text className="ok">{msg}</Text> : null}
        {FIELDS.map(({ key, label }) => (
          <View className="me-row" key={key}>
            <Text className="label">{label}</Text>
            {editing === key ? (
              <View className="value">
                <Input
                  value={editValue}
                  placeholder={`更正${label}`}
                  onInput={(e) => setEditValue(e.detail.value)}
                />
                <Button size="mini" onClick={() => void saveEdit(key)}>
                  保存
                </Button>
              </View>
            ) : (
              <Text className="value">{displayValue(key, cand ? cand[key] : null)}</Text>
            )}
            {editing !== key ? (
              <Text
                className="handoff"
                onClick={() => {
                  setEditing(key)
                  setEditValue('')
                }}
              >
                更正
              </Text>
            ) : null}
          </View>
        ))}
        <Button className="primary" onClick={() => void downloadCopy()}>
          下载信息副本
        </Button>
        <Button className="danger" onClick={() => void revoke()}>
          撤回授权并删除
        </Button>
        <Button className="secondary" onClick={() => Taro.makePhoneCall({ phoneNumber: '4000000000' })}>
          联系人工
        </Button>
      </View>
    </View>
  )
}
