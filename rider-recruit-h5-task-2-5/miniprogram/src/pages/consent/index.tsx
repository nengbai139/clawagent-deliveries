import { useState } from 'react'
import { View, Text, Button, Checkbox } from '@tarojs/components'
import Taro from '@tarojs/taro'
import { createConsent } from '../../api/client'
import { loadState, saveState } from '../../utils/store'

const CONSENT_VERSION = 'v1.0'

export default function Consent() {
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [declined, setDeclined] = useState(false)

  async function agree() {
    if (!checked || busy) return
    setBusy(true)
    setError('')
    try {
      const s = loadState()
      const at = new Date().toISOString()
      const rec = await createConsent(CONSENT_VERSION, at, s.sourceChannel)
      saveState({
        ...s,
        consentId: rec.consent_id,
        consentVersion: rec.version,
        consentAt: rec.at,
      })
      Taro.redirectTo({ url: '/pages/chat/index' })
    } catch (e) {
      setError(e instanceof Error ? e.message : '同意记录提交失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <View className="page">
      <View className="ai-banner">
        <Text className="ai-badge">AI</Text>
        <Text>本服务由 AI 提供 · 可随时转人工</Text>
      </View>
      <View className="card">
        <Text className="title">个人信息告知同意书</Text>
        <Text className="muted">我们收集什么：姓名、手机号、出生年月、所在区域、工作类型、是否有电动车、可开始时间（7 项）。</Text>
        <Text className="muted">我们不收集什么：身份证号、银行卡号、详细住址、健康证原件。</Text>
        <Text className="muted">用途：仅用于报名、面试预约与招聘专员联系。</Text>
        <Text className="muted">保存期限：未录用默认 90 天，对话原文 30 天。</Text>
        <Text className="muted">你的权利：随时查看、更正、下载副本，或撤回授权并要求删除。</Text>
        <View className="consent-check">
          <Checkbox
            checked={checked}
            onChange={(e) => setChecked(e.detail.value.length > 0)}
          />
          <Text>我已阅读并同意《个人信息告知同意书》{CONSENT_VERSION}</Text>
        </View>
        {error ? <Text className="error">{error}</Text> : null}
        <Button className="primary" disabled={!checked || busy} onClick={agree}>
          {busy ? '提交中…' : '同意并开始'}
        </Button>
        <Button className="secondary" onClick={() => setDeclined(true)}>
          不同意，电话咨询
        </Button>
        {declined ? (
          <View className="card-inline">
            <Text>已为你转电话咨询出口：招聘热线 400-000-0000（工作日 9:00-18:00）。</Text>
          </View>
        ) : null}
      </View>
    </View>
  )
}
