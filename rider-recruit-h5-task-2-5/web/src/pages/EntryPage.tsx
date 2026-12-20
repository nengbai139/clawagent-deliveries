import type { Ctx } from '../App'

export default function EntryPage({ ctx }: { ctx: Ctx }) {
  const { state, navigate } = ctx
  const resumed = Boolean(state.consentId && state.sessionId)
  return (
    <section className="card" data-testid="entry-page">
      <h1>骑手报名 · AI 招聘助手</h1>
      <p className="muted">
        扫码或通过渠道链接进入，AI 招聘助手会在 1-2 分钟内帮你完成报名，并可预约到站面试。
      </p>
      <p className="channel" data-testid="source-channel">
        来源渠道：{state.sourceChannel}
      </p>
      <ul className="bullets">
        <li>只需 7 项基本信息，随时可查、可改、可撤回</li>
        <li>政策问答带出处，录用与淘汰始终由人确认</li>
        <li>不满意可随时转人工</li>
      </ul>
      {resumed ? (
        <button
          type="button"
          className="primary"
          data-testid="continue-btn"
          onClick={() => navigate('/chat')}
        >
          继续上次报名
        </button>
      ) : (
        <button
          type="button"
          className="primary"
          data-testid="start-btn"
          onClick={() => navigate('/consent')}
        >
          开始报名
        </button>
      )}
    </section>
  )
}
