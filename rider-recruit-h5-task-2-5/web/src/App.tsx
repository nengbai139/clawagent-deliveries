import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { clearState, emptyState, loadState, saveState, type AppState } from './state'
import EntryPage from './pages/EntryPage'
import ConsentPage from './pages/ConsentPage'
import ChatPage from './pages/ChatPage'
import ResultPage from './pages/ResultPage'
import MePage from './pages/MePage'

export type Route = '/' | '/consent' | '/chat' | '/result' | '/me'

const ROUTES: Route[] = ['/', '/consent', '/chat', '/result', '/me']

function currentRoute(): Route {
  const p = window.location.pathname
  return (ROUTES.includes(p as Route) ? p : '/') as Route
}

export interface Ctx {
  state: AppState
  update: (patch: Partial<AppState>) => void
  reset: () => void
  navigate: (to: Route) => void
}

export default function App() {
  const [route, setRoute] = useState<Route>(currentRoute)
  const [state, setState] = useState<AppState>(() => {
    const s = loadState()
    const params = new URLSearchParams(window.location.search)
    const ch = params.get('source_channel')
    return ch ? { ...s, sourceChannel: ch } : s
  })

  useEffect(() => {
    const onPop = () => setRoute(currentRoute())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const skipSave = useRef(false)

  useEffect(() => {
    if (skipSave.current) {
      skipSave.current = false
      return
    }
    saveState(state)
  }, [state])

  const navigate = useCallback((to: Route) => {
    if (window.location.pathname !== to) {
      window.history.pushState({}, '', to)
    }
    setRoute(to)
  }, [])

  const update = useCallback((patch: Partial<AppState>) => {
    setState((prev) => ({ ...prev, ...patch }))
  }, [])

  const reset = useCallback(() => {
    skipSave.current = true
    clearState()
    setState({ ...emptyState })
    navigate('/')
  }, [navigate])

  const ctx = useMemo<Ctx>(() => ({ state, update, reset, navigate }), [state, update, reset, navigate])

  return (
    <div className="app">
      <AiBanner ctx={ctx} />
      <main className="page">
        {route === '/' && <EntryPage ctx={ctx} />}
        {route === '/consent' && <ConsentPage ctx={ctx} />}
        {route === '/chat' && <ChatPage ctx={ctx} />}
        {route === '/result' && <ResultPage ctx={ctx} />}
        {route === '/me' && <MePage ctx={ctx} />}
      </main>
      <Nav route={route} ctx={ctx} />
    </div>
  )
}

function AiBanner({ ctx }: { ctx: Ctx }) {
  return (
    <div className="ai-banner" data-testid="ai-banner" role="status">
      <span className="ai-badge">AI</span>
      <span>本服务由 AI 提供 · 可随时转人工</span>
      <button
        type="button"
        className="link-btn"
        data-testid="handoff-banner"
        onClick={() => {
          ctx.navigate('/chat')
          window.dispatchEvent(new CustomEvent('clawhunt:handoff'))
        }}
      >
        转人工
      </button>
    </div>
  )
}

function Nav({ route, ctx }: { route: Route; ctx: Ctx }) {
  const item = (to: Route, label: string) => (
    <button
      type="button"
      className={route === to ? 'nav-item active' : 'nav-item'}
      data-testid={`nav-${to === '/' ? 'home' : to.slice(1)}`}
      onClick={() => ctx.navigate(to)}
    >
      {label}
    </button>
  )
  return (
    <nav className="nav" aria-label="主导航">
      {item('/', '首页')}
      {item('/chat', '报名对话')}
      {item('/result', '预约结果')}
      {item('/me', '我的信息')}
    </nav>
  )
}
