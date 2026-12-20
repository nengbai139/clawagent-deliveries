import { useEffect, useState } from 'react'
import { View, Text, Button } from '@tarojs/components'
import Taro from '@tarojs/taro'
import { cancelBooking, listStations, rescheduleBooking, type Station } from '../../api/client'
import { loadState, saveState } from '../../utils/store'

function formatSlot(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}月${d.getDate()}日 ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export default function Result() {
  const [booking, setBooking] = useState(loadState().booking)
  const [stations, setStations] = useState<Station[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    listStations()
      .then((r) => setStations(r.stations || []))
      .catch(() => undefined)
  }, [])

  if (!booking) {
    return (
      <View className="page">
        <View className="ai-banner">
          <Text className="ai-badge">AI</Text>
          <Text>本服务由 AI 提供</Text>
        </View>
        <View className="card">
          <Text className="title">预约结果</Text>
          <Text className="muted">还没有预约。请先完成 7 项信息并选择站点时段。</Text>
          <Button className="primary" onClick={() => Taro.redirectTo({ url: '/pages/chat/index' })}>
            去报名对话
          </Button>
        </View>
      </View>
    )
  }

  const station = stations.find((s) => s.id === booking.station_id)

  async function onCancel() {
    try {
      const b = await cancelBooking(booking!.id)
      setBooking(b)
      const s = loadState()
      saveState({ ...s, booking: b })
    } catch (e) {
      setError(e instanceof Error ? e.message : '取消失败')
    }
  }

  async function onReschedule(slotStart: string) {
    try {
      const b = await rescheduleBooking(booking!.id, slotStart)
      setBooking(b)
      const s = loadState()
      saveState({ ...s, booking: b })
    } catch (e) {
      setError(e instanceof Error ? e.message : '改约失败')
    }
  }

  return (
    <View className="page">
      <View className="ai-banner">
        <Text className="ai-badge">AI</Text>
        <Text>本服务由 AI 提供</Text>
      </View>
      <View className="card">
        <Text className="title">预约结果</Text>
        <Text>预约状态：{booking.status === 'booked' ? '已预约' : '已取消'}</Text>
        <Text>站点：{station ? station.name : booking.station_id}</Text>
        <Text>时段：{formatSlot(booking.slot_start)}</Text>
        <Text className="muted">预约编号：{booking.id}</Text>
        {error ? <Text className="error">{error}</Text> : null}
        {booking.status === 'booked' ? (
          <View>
            <Button className="primary" onClick={() => Taro.showToast({ title: '导航到站点' })}>
              导航到站点
            </Button>
            <Button className="secondary" onClick={() => Taro.makePhoneCall({ phoneNumber: '4000000000' })}>
              拨打站长虚拟号
            </Button>
            <View className="card-inline">
              <Text>到站须知</Text>
              <Text>请提前 10 分钟到站，携带本人手机以便核验。</Text>
              <Text>到站后在前台说明「AI 报名预约」并出示预约编号。</Text>
              <Text>如需改约或取消，请至少提前 2 小时操作。</Text>
            </View>
            {station && station.slots.length > 0 ? (
              <View>
                <Text className="title">改约</Text>
                {station.slots
                  .filter((s) => s.slot_start !== booking.slot_start && s.remaining > 0)
                  .map((s) => (
                    <View
                      className="slot-btn"
                      key={s.slot_start}
                      onClick={() => void onReschedule(s.slot_start)}
                    >
                      改到 {formatSlot(s.slot_start)}
                    </View>
                  ))}
              </View>
            ) : null}
            <Button className="danger" onClick={() => void onCancel()}>
              取消预约
            </Button>
          </View>
        ) : null}
      </View>
    </View>
  )
}
