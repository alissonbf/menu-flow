import { useEffect, useRef, useState } from 'react'
import { request } from './api'
import { Tracker, type TrackerState } from './tracker'
import { Button, Masthead, Notice } from './shared/ui'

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
    <>
      <Masthead title="Entregador" />
      <main className="page">

      {!supported && (
        <Notice tone="danger" role="alert">
          Este navegador não libera a localização aqui. Abra a página por um endereço HTTPS.
        </Notice>
      )}
      {state.geoError !== null && (
        <Notice tone="danger" role="alert">
          {GEO_ERRORS[state.geoError] ?? 'Erro de localização.'}
        </Notice>
      )}
      {state.sendError && (
        <Notice tone="danger" role="alert">
          {state.sendError}
        </Notice>
      )}

      <Notice tone={!state.active ? 'neutral' : sending ? 'success' : 'attention'}>
        {!state.active ? 'Parado' : sending ? 'Enviando localização' : 'Sem envio no momento'}
      </Notice>

      {state.active ? (
        <Button block variant="danger" onClick={() => tracker.current?.stop()}>
          Encerrar
        </Button>
      ) : (
        <Button block disabled={!supported} onClick={() => tracker.current?.start()}>
          Iniciar envio
        </Button>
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
          <p className="link-text">
            <a href={viewerUrl} target="_blank" rel="noreferrer">
              {viewerUrl}
            </a>
          </p>
          <Button block variant="secondary" onClick={copy}>
            {copied ? 'Copiado' : 'Copiar link'}
          </Button>
          <p className="muted">Quem tiver este link vê a sua localização durante o teste.</p>
        </section>
      )}
      </main>
    </>
  )
}
