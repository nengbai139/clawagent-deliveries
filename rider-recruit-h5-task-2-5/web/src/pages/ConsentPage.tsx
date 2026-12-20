import { useState } from 'react'
import type { Ctx } from '../App'
import { createConsent } from '../api'

const CONSENT_VERSION = 'v1.0'

export default function ConsentPage({ ctx }: { ctx: Ctx }) {
  const { state, update, navigate } = ctx
  const [checked, setChecked] = useState(false)
  const [declined, setDeclined] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function agree() {
    if (!checked || busy) return
    setBusy(true)
    setError('')
    try {
      const at = new Date().toISOString()
      const rec = await createConsent(CONSENT_VERSION, at, state.sourceChannel)
      update({ consentId: rec.consent_id, consentVersion: rec.version, consentAt: rec.at })
      navigate('/chat')
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '同意记录提交失败，请重试')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card" data-testid="consent-page">
      <h1>个人信息告知同意书</h1>
      <div className="consent-body">
        <h2>我们收集什么</h2>
        <p>报名所需的 7 项信息：姓名、手机号、出生年月、所在区域（到街道级）、工作类型、是否有电动车、可开始时间。</p>
        <h2>我们不收集什么</h2>
        <p>不收集身份证号、银行卡号、详细住址、健康证原件等敏感信息；后续需要时另行告知并征得同意。</p>
        <h2>用途</h2>
        <p>仅用于骑手报名、面试预约与招聘专员联系，不用于其他目的。</p>
        <h2>保存期限</h2>
        <p>未录用默认 90 天，对话原文 30 天；到期自动删除或匿名化。</p>
        <h2>你的权利</h2>
        <p>可随时查看、更正、下载信息副本，或撤回授权并要求删除。</p>
      </div>
      <label className="consent-check">
        <input
          type="checkbox"
          data-testid="consent-checkbox"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
        />
        <span>
          我已阅读并同意《个人信息告知同意书》{CONSENT_VERSION}
        </span>
      </label>
      {error && (
        <p className="error" role="alert" data-testid="consent-error">
          {error}
        </p>
      )}
      <button
        type="button"
        className="primary"
        data-testid="consent-agree"
        disabled={!checked || busy}
        onClick={agree}
      >
        {busy ? '提交中…' : '同意并开始'}
      </button>
      <button
        type="button"
        className="secondary"
        data-testid="consent-decline"
        onClick={() => setDeclined(true)}
      >
        不同意，电话咨询
      </button>
      {declined && (
        <div className="notice" data-testid="consent-decline-outlet">
          <p>已为你转电话咨询出口：招聘热线 400-000-0000（工作日 9:00-18:00）。</p>
          <a href="tel:4000000000" className="link" data-testid="consent-phone-link">
            拨打 400-000-0000
          </a>
        </div>
      )}
    </section>
  )
}
