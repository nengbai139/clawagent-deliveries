import { useEffect, useState } from 'react'
import type { Ctx } from '../App'
import { cancelBooking, rescheduleBooking, type Station } from '../api'

function formatSlot(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}月${d.getDate()}日 ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export default function ResultPage({ ctx }: { ctx: Ctx }) {
  const { state, update, navigate } = ctx
  const [stations, setStations] = useState<Station[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    fetch('/api/v1/stations')
      .then((r) => r.json())
      .then((j: { stations: Station[] }) => {
        if (!cancelled) setStations(j.stations || [])
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [])

  if (!state.booking) {
    return (
      <section className="card" data-testid="result-empty">
        <h1>预约结果</h1>
        <p className="muted">还没有预约。请先在报名对话中完成 7 项信息并选择站点时段。</p>
        <button type="button" className="primary" onClick={() => navigate('/chat')}>
          去报名对话
        </button>
      </section>
    )
  }

  const booking = state.booking
  const station = stations.find((s) => s.id === booking.station_id)
  const stationName = station?.name || booking.station_id

  async function onCancel() {
    if (!state.booking || busy) return
    setBusy(true)
    setError('')
    try {
      const b = await cancelBooking(state.booking.id)
      update({ booking: b })
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '取消失败')
    } finally {
      setBusy(false)
    }
  }

  async function onReschedule(slotStart: string) {
    if (!state.booking || busy) return
    setBusy(true)
    setError('')
    try {
      const b = await rescheduleBooking(state.booking.id, slotStart)
      update({ booking: b })
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '改约失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card" data-testid="result-page">
      <h1>预约结果</h1>
      <div className="booking-summary" data-testid="booking-summary">
        <p>
          预约状态：
          <strong data-testid="booking-status">{booking.status === 'booked' ? '已预约' : '已取消'}</strong>
        </p>
        <p>
          站点：<strong data-testid="booking-station">{stationName}</strong>
        </p>
        <p>
          时段：<strong data-testid="booking-slot">{formatSlot(booking.slot_start)}</strong>
        </p>
        <p className="muted">预约编号：{booking.id}</p>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {booking.status === 'booked' && (
        <>
          <div className="actions">
            <a
              className="primary link-btn-block"
              data-testid="navigate-btn"
              href={`https://maps.example.com/?q=${encodeURIComponent(stationName)}`}
              target="_blank"
              rel="noreferrer"
            >
              导航到站点
            </a>
            <a className="secondary link-btn-block" data-testid="call-station" href="tel:4000000000">
              拨打站长虚拟号
            </a>
          </div>

          <div className="arrival-notes" data-testid="arrival-notes">
            <h2>到站须知</h2>
            <ul>
              <li>请提前 10 分钟到站，携带本人手机以便核验。</li>
              <li>到站后在前台说明「AI 报名预约」并出示预约编号。</li>
              <li>如需改约或取消，请至少提前 2 小时操作。</li>
            </ul>
          </div>

          {station && station.slots.length > 0 && (
            <div className="reschedule" data-testid="reschedule-block">
              <h2>改约</h2>
              <div className="slots">
                {station.slots
                  .filter((s) => s.slot_start !== booking.slot_start && s.remaining > 0)
                  .map((s) => (
                    <button
                      key={s.slot_start}
                      type="button"
                      className="slot-btn"
                      data-testid={`reschedule-${s.slot_start}`}
                      disabled={busy}
                      onClick={() => void onReschedule(s.slot_start)}
                    >
                      改到 {formatSlot(s.slot_start)}
                    </button>
                  ))}
              </div>
            </div>
          )}

          <button type="button" className="danger" data-testid="cancel-btn" disabled={busy} onClick={() => void onCancel()}>
            取消预约
          </button>
        </>
      )}
    </section>
  )
}
