import { useEffect, useRef, useState } from 'react'
import { request } from './api'
import { Tracker, type TrackerState } from './tracker'

const GEO_ERRORS: Record<number, string> = {
  1: 'Permissão de localização negada. Libere nas configurações do navegador e recarregue a página.',
  2: 'O celular não conseguiu obter a localização.',
  3: 'O GPS demorou demais para responder.',
}

const WAKE_LOCK = { on: 'Mantida ligada', off: 'Pode apagar', unsupported: 'Sem suporte' }

function ago(at: number | null, now: number) {
  return at === null ? 'nunca' : `há ${Math.max(0, Math.round((now - at) / 1000))} s`
}

export function CourierPage({ token }: { token: string }) {
  const tracker = useRef<Tracker | null>(null)
  const [state, setState] = useState<TrackerState | null>(null)
  const [viewerUrl, setViewerUrl] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [now, setNow] = useState(Date.now())

  useEffect(() => {
    const instance = new Tracker(token, setState)
    tracker.current = instance
    setState(instance.state)
    const clock = setInterval(() => setNow(Date.now()), 1000)
    request<{ viewer_token: string }>(`/api/courier/${token}`)
      .then((info) => setViewerUrl(`${location.origin}/#/ver/${info.viewer_token}`))
      .catch(() => setViewerUrl(null))
    return () => {
      instance.dispose()
      clearInterval(clock)
    }
  }, [token])

  if (!state) return null

  const supported = window.isSecureContext && 'geolocation' in navigator

  const sending = state.fix !== null && state.geoError === null && state.sendError === null

  async function copy() {
    if (!viewerUrl) return
    await navigator.clipboard.writeText(viewerUrl)
    setCopied(true)
  }

  return (
    <main className="page">
      <h1>Entregador</h1>

      {!supported && (
        <p className="alert" role="alert">
          Este navegador não libera a localização aqui. Abra a página por um endereço HTTPS.
        </p>
      )}
      {state.geoError !== null && (
        <p className="alert" role="alert">
          {GEO_ERRORS[state.geoError] ?? 'Erro de localização.'}
        </p>
      )}
      {state.sendError && (
        <p className="alert" role="alert">
          {state.sendError}
        </p>
      )}

      <p className={!state.active ? 'status' : sending ? 'status on' : 'status late'}>
        {!state.active ? 'Parado' : sending ? 'Enviando localização' : 'Sem envio no momento'}
      </p>

      {state.active ? (
        <button className="stop" onClick={() => tracker.current?.stop()}>
          Encerrar
        </button>
      ) : (
        <button disabled={!supported} onClick={() => tracker.current?.start()}>
          Iniciar envio
        </button>
      )}

      <dl>
        <dt>Tela</dt>
        <dd>{WAKE_LOCK[state.wakeLock]}</dd>
        <dt>Última posição do GPS</dt>
        <dd>{ago(state.fix?.at ?? null, now)}</dd>
        <dt>Precisão</dt>
        <dd>{state.fix ? `${Math.round(state.fix.accuracy)} m` : '—'}</dd>
        <dt>Último envio</dt>
        <dd>{ago(state.lastSentAt, now)}</dd>
        <dt>Na fila para enviar</dt>
        <dd>{state.pending}</dd>
      </dl>

      {viewerUrl && (
        <section>
          <h2>Link para acompanhar</h2>
          <p className="link">
            <a href={viewerUrl} target="_blank" rel="noreferrer">
              {viewerUrl}
            </a>
          </p>
          <button className="secondary" onClick={copy}>
            {copied ? 'Copiado' : 'Copiar link'}
          </button>
          <p className="note">Quem tiver este link vê a sua localização durante o teste.</p>
        </section>
      )}
    </main>
  )
}
