import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { isApp } from './api'
import { call, type Account, type Stop } from './delivery'
import { BackgroundGeolocation } from './location'
import { useDeliveries } from './useDeliveries'

const REASONS = ['Cliente ausente', 'Endereço não encontrado', 'Cliente recusou o pedido']
const OTHER = 'Outro motivo'

const street = (stop: Stop) => `${stop.street}, ${stop.street_number}`
// O Android abre a escolha entre os aplicativos de mapa instalados. Na simulação, usa o mapa do site.
const mapLink = (server: string, stop: Stop) =>
  stop.map_point
    ? `${server}/#/mapa/${stop.map_point.join(',')}`
    : `geo:0,0?q=${encodeURIComponent(`${street(stop)}, ${stop.neighborhood}`)}`
const phoneLink = (stop: Stop) => `tel:${stop.customer_phone.replace(/[^\d+]/g, '')}`

function waiting(seconds: number) {
  const minutes = Math.round(seconds / 60)
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

function StopInfo({ stop }: { stop: Stop }) {
  return (
    <>
      <h3>Pedido {stop.number}</h3>
      <p className="address">
        <strong>{street(stop)}</strong>
        {stop.complement && <span>{stop.complement}</span>}
        <span>{stop.neighborhood}</span>
      </p>
      <p className="muted">
        {stop.customer_name} · espera há {waiting(stop.waiting_seconds)}
      </p>
    </>
  )
}

function Items({ stop }: { stop: Stop }) {
  return (
    <details>
      <summary>Conferir itens ({stop.lines.reduce((sum, line) => sum + line.quantity, 0)})</summary>
      <ul>
        {stop.lines.map((line, index) => (
          <li key={index}>
            {line.quantity}× {line.name}
            {line.note && <div className="muted">Obs.: {line.note}</div>}
          </li>
        ))}
      </ul>
    </details>
  )
}

function StopList({ title, stops, hint }: { title: string; stops: Stop[]; hint?: string }) {
  if (stops.length === 0) return null
  return (
    <section>
      <h2>{title}</h2>
      {hint && <p className="muted">{hint}</p>}
      {stops.map((stop) => (
        <article className="card" key={stop.id}>
          <StopInfo stop={stop} />
          <Items stop={stop} />
        </article>
      ))}
    </section>
  )
}

export function DeliveriesPage({ account, onSignedOut }: { account: Account; onSignedOut: () => void }) {
  const { state, sharing, offline, busy, error, removed, act, dismissRemoved, retryLocation } =
    useDeliveries(account, onSignedOut)
  const [closing, setClosing] = useState<{ stop: Stop; failed: boolean } | null>(null)
  // Guarda os desmarcados, para um pedido que acabou de chegar já vir marcado.
  const [left, setLeft] = useState<number[]>([])

  // A cada parada nova, mostra o endereço dela no topo.
  const nextId = state?.stops[0]?.id
  useEffect(() => {
    scrollTo(0, 0)
  }, [nextId])

  async function signOut() {
    await call(account, 'DELETE', '/session').catch(() => undefined)
    onSignedOut()
  }

  function move(index: number, step: -1 | 1) {
    const ids = state!.stops.map((stop) => stop.id)
    ids.splice(index + step, 0, ...ids.splice(index, 1))
    void act('PUT', '/trip/stops', { order_ids: ids })
  }

  let content: ReactNode = <p>Carregando…</p>
  if (state) {
    const { stops, ready, preparing } = state
    const [next, ...others] = stops
    const chosen = ready.filter((stop) => !left.includes(stop.id))
    content = (
      <>
        {next ? (
          <>
            <section>
              <h2>Próxima parada</h2>
              <article className="card">
                <StopInfo stop={next} />
                <div className="pair-buttons">
                  <a className="btn btn-secondary" href={mapLink(account.server, next)} target="_blank" rel="noreferrer">
                    Abrir no mapa
                  </a>
                  <a className="btn btn-secondary" href={phoneLink(next)}>
                    Ligar
                  </a>
                </div>
                <Items stop={next} />
                <button
                  className="btn btn-primary btn-block"
                  disabled={busy}
                  onClick={() => setClosing({ stop: next, failed: false })}
                >
                  Entregue
                </button>
                <button
                  className="btn btn-secondary btn-block"
                  disabled={busy}
                  onClick={() => setClosing({ stop: next, failed: true })}
                >
                  Não consegui entregar
                </button>
              </article>
            </section>
            {others.length > 0 && (
              <section>
                <h2>Depois desta ({others.length})</h2>
                {others.map((stop, index) => (
                  <article className="card" key={stop.id}>
                    <StopInfo stop={stop} />
                    <div className="tools">
                      <button
                        className="btn btn-secondary"
                        disabled={busy}
                        aria-label={`Adiantar o pedido ${stop.number}`}
                        onClick={() => move(index + 1, -1)}
                      >
                        ↑ Adiantar
                      </button>
                      <button
                        className="btn btn-secondary"
                        disabled={busy || index === others.length - 1}
                        aria-label={`Adiar o pedido ${stop.number}`}
                        onClick={() => move(index + 1, 1)}
                      >
                        ↓ Adiar
                      </button>
                    </div>
                  </article>
                ))}
              </section>
            )}
            <StopList title="Para a próxima saída" stops={ready} />
          </>
        ) : (
          ready.length > 0 && (
            <section>
              <h2>Prontos para levar</h2>
              {ready.map((stop) => (
                <article className="card" key={stop.id}>
                  <label className="check">
                    <input
                      type="checkbox"
                      aria-label={`Levar o pedido ${stop.number} nesta saída`}
                      checked={!left.includes(stop.id)}
                      onChange={(event) =>
                        setLeft(
                          event.target.checked ? left.filter((id) => id !== stop.id) : [...left, stop.id],
                        )
                      }
                    />
                    Levar nesta saída
                  </label>
                  <StopInfo stop={stop} />
                  <Items stop={stop} />
                </article>
              ))}
              <button
                className="btn btn-primary btn-block"
                disabled={busy || chosen.length === 0}
                onClick={() => void act('POST', '/trip', { order_ids: chosen.map((stop) => stop.id) })}
              >
                Sair para entrega ({chosen.length})
              </button>
              <p className="muted">
                Os clientes desta saída veem a sua localização até você terminar. A ordem das paradas pode
                mudar depois.
              </p>
            </section>
          )
        )}
        <StopList title="Em preparo" stops={preparing} hint="Já são seus, mas ainda não estão prontos." />
        {stops.length + ready.length + preparing.length === 0 && (
          <p className="empty">Nenhum pedido com você agora.</p>
        )}
        {stops.length === 0 && (
          <footer>
            {isApp && (
              <>
                <h2>Antes de sair</h2>
                <p className="muted">
                  Nas configurações do aplicativo, permita a localização e deixe a bateria sem restrições. Na
                  rua, não feche o aplicativo pela lista de recentes.
                </p>
                <button
                  className="btn btn-secondary btn-block"
                  onClick={() => void BackgroundGeolocation.openSettings()}
                >
                  Abrir configurações
                </button>
              </>
            )}
            <button className="btn btn-secondary btn-block" onClick={() => void signOut()}>
              Sair da conta
            </button>
          </footer>
        )}
      </>
    )
  }

  return (
    <>
      <header className="masthead">
        <div>
          <h1>Entregas</h1>
          {state?.name}
        </div>
      </header>
      <main className="page">
        {removed && (
          <div className="notice notice-danger" role="alert">
            <p>{removed}</p>
            <button className="btn btn-secondary" onClick={dismissRemoved}>
              Entendi
            </button>
          </div>
        )}
        {offline && !sharing?.error && (
          <p className="notice notice-danger" role="alert">
            Sem conexão com o servidor. A lista pode estar desatualizada.
          </p>
        )}
        {state?.simulated_location && state.stops.length > 0 && (
          <p className="notice notice-attention" role="status">
            Demonstração: a sua localização é simulada.
          </p>
        )}
        {sharing?.active &&
          (sharing.error ? (
            <div className="notice notice-danger" role="alert">
              <p>{sharing.error}</p>
              <button className="btn btn-secondary" onClick={retryLocation}>
                Tentar de novo
              </button>
            </div>
          ) : (
            <p className={`notice notice-${sharing.lastSentAt ? 'success' : 'attention'}`} role="status">
              {sharing.lastSentAt ? 'Enviando a sua localização.' : 'Procurando a sua localização…'}
              {!isApp && ' Deixe esta página aberta e a tela ligada.'}
            </p>
          ))}
        {error && !closing && (
          <p className="notice notice-danger" role="alert">
            {error}
          </p>
        )}
        {content}
      </main>
      {closing && (
        <CloseDialog
          {...closing}
          busy={busy}
          error={error}
          onClose={() => setClosing(null)}
          onConfirm={async (reason) => {
            const { id } = closing.stop
            const done = reason
              ? await act('POST', `/orders/${id}/fail`, { reason }, id)
              : await act('POST', `/orders/${id}/deliver`, undefined, id)
            if (done) setClosing(null)
          }}
        />
      )}
    </>
  )
}

function CloseDialog(props: {
  stop: Stop
  failed: boolean
  busy: boolean
  error: string | null
  onClose: () => void
  onConfirm: (reason: string | null) => void
}) {
  const { stop, failed, busy } = props
  const dialog = useRef<HTMLDialogElement>(null)
  const [reason, setReason] = useState('')
  const [other, setOther] = useState('')

  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  function submit(event: FormEvent) {
    event.preventDefault()
    props.onConfirm(failed ? (reason === OTHER ? other : reason) : null)
  }

  return (
    <dialog
      ref={dialog}
      aria-label={failed ? 'Não consegui entregar' : 'Confirmar entrega'}
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) props.onClose()
      }}
    >
      <form onSubmit={submit}>
        <h2>{failed ? 'Não consegui entregar' : 'Confirmar entrega'}</h2>
        <p>
          Pedido {stop.number}, {stop.customer_name}
          <br />
          {street(stop)}
        </p>
        {failed && (
          <>
            <fieldset>
              <legend>O que aconteceu?</legend>
              {[...REASONS, OTHER].map((option) => (
                <label className="check" key={option}>
                  <input
                    type="radio"
                    name="reason"
                    required
                    checked={reason === option}
                    onChange={() => setReason(option)}
                  />
                  {option}
                </label>
              ))}
            </fieldset>
            {reason === OTHER && (
              <label className="field">
                <span>Conte em poucas palavras</span>
                <input
                  required
                  pattern=".*\S.*"
                  maxLength={200}
                  value={other}
                  onChange={(event) => setOther(event.target.value)}
                />
              </label>
            )}
            <p className="muted">Traga o pedido de volta. O restaurante decide o que fazer.</p>
          </>
        )}
        {props.error && (
          <p className="notice notice-danger" role="alert">
            {props.error}
          </p>
        )}
        <div className="actions">
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={props.onClose}>
            Voltar
          </button>
          <button className={`btn ${failed ? 'btn-danger' : 'btn-primary'}`} disabled={busy}>
            {failed ? 'Registrar' : 'Confirmar'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
