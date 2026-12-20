import { useEffect, useState } from 'react'
import type { Ctx } from '../App'
import { exportMe, getMe, patchMe, revokeMe, type Candidate } from '../api'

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

export default function MePage({ ctx }: { ctx: Ctx }) {
  const { state, reset } = ctx
  const [cand, setCand] = useState<Candidate | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [editValue, setEditValue] = useState('')
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!state.sessionId) return
    getMe(state.sessionId)
      .then((r) => setCand(r.candidate))
      .catch(() => setError('读取个人信息失败'))
  }, [state.sessionId])

  if (!state.sessionId) {
    return (
      <section className="card" data-testid="me-empty">
        <h1>我的信息</h1>
        <p className="muted">还没有报名会话。请先同意告知并开始报名。</p>
      </section>
    )
  }

  async function saveEdit(field: string) {
    if (!state.sessionId) return
    setError('')
    setMsg('')
    try {
      const r = await patchMe(state.sessionId, field, editValue)
      setCand(r.candidate)
      setEditing(null)
      setEditValue('')
      setMsg('已更正')
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '更正失败')
    }
  }

  async function downloadCopy() {
    if (!state.sessionId) return
    setError('')
    try {
      const data = await exportMe(state.sessionId)
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `my-info-${state.sessionId}.json`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
      setMsg('信息副本已下载')
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '下载失败')
    }
  }

  async function revoke() {
    if (!state.sessionId) return
    setError('')
    try {
      await revokeMe(state.sessionId)
      reset()
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '撤回失败')
    }
  }

  return (
    <section className="card" data-testid="me-page">
      <h1>我的信息</h1>
      {state.consentVersion && (
        <p className="muted" data-testid="consent-meta">
          已同意《个人信息告知同意书》{state.consentVersion} · {state.consentAt}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {msg && (
        <p className="ok" data-testid="me-msg">
          {msg}
        </p>
      )}
      <div className="me-list" data-testid="me-list">
        {FIELDS.map(({ key, label }) => {
          const val = cand ? cand[key] : null
          const isEditing = editing === key
          return (
            <div className="me-row" key={key} data-testid={`me-row-${key}`}>
              <span className="me-label">{label}</span>
              {isEditing ? (
                <span className="me-edit">
                  <input
                    data-testid={`me-input-${key}`}
                    value={editValue}
                    onChange={(e) => setEditValue(e.target.value)}
                    aria-label={`更正${label}`}
                  />
                  <button
                    type="button"
                    className="primary small"
                    data-testid={`me-save-${key}`}
                    onClick={() => void saveEdit(key)}
                  >
                    保存
                  </button>
                </span>
              ) : (
                <span className="me-value" data-testid={`me-value-${key}`}>
                  {displayValue(key, val)}
                </span>
              )}
              {!isEditing && (
                <button
                  type="button"
                  className="link-btn"
                  data-testid={`me-edit-${key}`}
                  onClick={() => {
                    setEditing(key)
                    setEditValue('')
                  }}
                >
                  更正
                </button>
              )}
            </div>
          )
        })}
      </div>

      <div className="me-actions">
        <button type="button" className="primary" data-testid="me-download" onClick={() => void downloadCopy()}>
          下载信息副本
        </button>
        <button type="button" className="danger" data-testid="me-revoke" onClick={() => void revoke()}>
          撤回授权并删除
        </button>
        <a className="secondary link-btn-block" data-testid="me-contact-human" href="tel:4000000000">
          联系人工
        </a>
      </div>
      <p className="muted">
        当前会话：{state.sessionId}
        {cand ? ` · 状态：${cand.status}` : ''}
      </p>
    </section>
  )
}
