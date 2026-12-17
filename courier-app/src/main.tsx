import { useEffect, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { post } from './api'
import '../../design-system/components.css'
import './styles.css'
import { BackgroundGeolocation, Tracker, type Session, type TrackerState } from './tracker'

const SESSION_KEY = 'menu-flow:session'
const SERVER_KEY = 'menu-flow:server'

function loadSession(): Session | null {
  return JSON.parse(localStorage.getItem(SESSION_KEY) ?? 'null')
}

function parseServer(value: string): string | null {
  const text = value.trim()
  try {
    const url = new URL(/^https?:\/\//i.test(text) ? text : `http://${text}`)
    return url.origin
  } catch {
    return null
  }
}

function ago(at: number | null, now: number) {
  return at === null ? 'nunca' : `há ${Math.max(0, Math.round((now - at) / 1000))} s`
}

function Setup({ onCreate }: { onCreate: (session: Session) => void }) {
  const [address, setAddress] = useState(localStorage.getItem(SERVER_KEY) ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function create(event: FormEvent) {
    event.preventDefault()
    const server = parseServer(address)
    if (!server) {
      setError('Endereço inválido. Exemplo: 192.168.0.10:8000')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const tokens = await post<{ courier_token: string; viewer_token: string }>(`${server}/api/tests`, {})
      localStorage.setItem(SERVER_KEY, server)
      onCreate({ server, courierToken: tokens.courier_token, viewerToken: tokens.viewer_token })
    } catch {
      setError('O servidor não respondeu. Confira o endereço e a rede.')
      setBusy(false)
    }
  }

  return (
    <form onSubmit={create}>
      <label className="field">
        <span>Endereço do servidor</span>
        <input
          value={address}
          onChange={(event) => setAddress(event.target.value)}
          placeholder="192.168.0.10:8000"
          inputMode="url"
          autoCapitalize="none"
          autoCorrect="off"
        />
      </label>
      {error && (
        <p className="notice notice-danger" role="alert">
          {error}
        </p>
      )}
      <button className="btn btn-primary btn-block" disabled={busy}>Criar teste</button>
    </form>
  )
}

function Tracking({ session, onNew }: { session: Session; onNew: () => void }) {
  const [state, setState] = useState<TrackerState | null>(null)
  const [tracker, setTracker] = useState<Tracker | null>(null)
  const [now, setNow] = useState(Date.now())
  const [copied, setCopied] = useState(false)
  const viewerUrl = `${session.server}/#/ver/${session.viewerToken}`

  useEffect(() => {
    // Um por sessão: criar outro teste recarrega o aplicativo.
    const instance = new Tracker(session, setState)
    setTracker(instance)
    setState(instance.state)
    const clock = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(clock)
  }, [session])

  if (!state || !tracker) return null
  const sending = state.fixAt !== null && !state.geoError && !state.sendError

  async function copy() {
    await navigator.clipboard.writeText(viewerUrl)
    setCopied(true)
  }

  return (
    <>
      {state.geoError && (
        <p className="notice notice-danger" role="alert">
          {state.geoError}
        </p>
      )}
      {state.sendError && (
        <p className="notice notice-danger" role="alert">
          {state.sendError}
        </p>
      )}
      <p className={`notice notice-${!state.active ? 'neutral' : sending ? 'success' : 'attention'}`}>
        {!state.active ? 'Parado' : sending ? 'Enviando localização' : 'Sem envio no momento'}
      </p>
      {state.active ? (
        <button className="btn btn-danger btn-block" onClick={() => void tracker.stop()}>
          Encerrar
        </button>
      ) : (
        <button className="btn btn-primary btn-block" onClick={() => void tracker.start()}>Iniciar envio</button>
      )}

      <dl>
        <dt>Última posição do GPS</dt>
        <dd>{ago(state.fixAt, now)}</dd>
        <dt>Precisão</dt>
        <dd>{state.accuracy === null ? '—' : `${Math.round(state.accuracy)} m`}</dd>
        <dt>Último envio</dt>
        <dd>{ago(state.lastSentAt, now)}</dd>
        <dt>Na fila para enviar</dt>
        <dd>{state.pending}</dd>
      </dl>

      <h2>Link para acompanhar</h2>
      <p className="link-text">{viewerUrl}</p>
      <button className="btn btn-secondary btn-block" onClick={() => void copy()}>
        {copied ? 'Copiado' : 'Copiar link'}
      </button>
      <p className="muted">Quem tiver este link vê a sua localização durante o teste.</p>

      <h2>Se o envio parar em segundo plano</h2>
      <p className="muted">
        Nas configurações do aplicativo, deixe a bateria sem restrições. Não feche o aplicativo pela
        lista de recentes durante o envio.
      </p>
      <button className="btn btn-secondary btn-block" onClick={() => void BackgroundGeolocation.openSettings()}>
        Abrir configurações
      </button>

      {!state.active && state.pending === 0 && (
        <button className="btn btn-secondary btn-block" onClick={onNew}>
          Fazer outro teste
        </button>
      )}
    </>
  )
}

function App() {
  const [session, setSession] = useState(loadSession)

  function create(next: Session) {
    localStorage.setItem(SESSION_KEY, JSON.stringify(next))
    setSession(next)
  }

  function reset() {
    localStorage.removeItem(SESSION_KEY)
    location.reload()
  }

  return (
    <>
      <header className="masthead">
        <div>
          <h1>Entregador</h1>
        </div>
      </header>
      <main className="page">
        {session ? <Tracking session={session} onNew={reset} /> : <Setup onCreate={create} />}
      </main>
    </>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
