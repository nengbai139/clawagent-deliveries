import { useEffect, useState } from 'react'
import { View, Text, Button } from '@tarojs/components'
import Taro from '@tarojs/taro'
import { loadState, saveState } from '../../utils/store'

export default function Home() {
  const [channel, setChannel] = useState('direct')
  const [resumed, setResumed] = useState(false)

  useEffect(() => {
    const s = loadState()
    const params = Taro.getCurrentInstance()?.router?.params ?? {}
    const ch = params.source_channel || s.sourceChannel
    setChannel(ch)
    setResumed(Boolean(s.consentId && s.sessionId))
    saveState({ ...s, sourceChannel: ch })
  }, [])

  function start() {
    Taro.navigateTo({ url: '/pages/consent/index' })
  }

  function continueRun() {
    Taro.navigateTo({ url: '/pages/chat/index' })
  }

  return (
    <View className="page">
      <View className="ai-banner">
        <Text className="ai-badge">AI</Text>
        <Text>本服务由 AI 提供 · 可随时转人工</Text>
      </View>
      <View className="card">
        <Text className="title">骑手报名 · AI 招聘助手</Text>
        <Text className="muted">1-2 分钟完成报名，并可预约到站面试。</Text>
        <Text className="muted">来源渠道：{channel}</Text>
        {resumed ? (
          <Button className="primary" onClick={continueRun}>
            继续上次报名
          </Button>
        ) : (
          <Button className="primary" onClick={start}>
            开始报名
          </Button>
        )}
      </View>
    </View>
  )
}
