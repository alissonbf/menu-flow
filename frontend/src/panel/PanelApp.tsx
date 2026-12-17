import { useCallback, useEffect, useState } from 'react'
import { call, signedOut, type Missing, type Settings, type User } from './api'
import { RequestError } from '../shared/http'
import { LoginPage } from './LoginPage'
import { MenuPage } from './MenuPage'
import { OptionsPage } from './OptionsPage'
import { OrdersPage } from './OrdersPage'
import { PasswordDialog } from './PasswordDialog'
import { SettingsPage } from './SettingsPage'
import { SummaryPage } from './SummaryPage'
import { TeamPage } from './TeamPage'
import { useOrders } from './useOrders'
import { Button, ErrorText, Notice, type Tone, useAction } from '../shared/ui'
import './panel.css'

const STATUS = {
  open: 'Aberto',
  closed: 'Fechado pelo horário',
  paused: 'Pausado',
  incomplete: 'Configuração incompleta',
}

const TONES: Record<Settings['status'], Tone> = {
  open: 'success',
  closed: 'neutral',
  paused: 'attention',
  incomplete: 'attention',
}

const MISSING: Record<Missing, string> = {
  restaurant: 'nome e telefone',
  delivery_fee: 'taxa de entrega',
  hours: 'horário',
  neighborhoods: 'bairros atendidos',
  menu: 'um item visível no cardápio',
  payment: 'forma de pagamento',
}

export function PanelApp({ page }: { page: string | undefined }) {
  // undefined enquanto ainda não se sabe se há alguém conectado.
  const [user, setUser] = useState<User | null>()
  const { error, run } = useAction()

  const load = useCallback(
    () =>
      run(async () => {
        try {
          setUser(await call<User>('GET', '/session'))
        } catch (cause) {
          if (!(cause instanceof RequestError && cause.status === 401)) throw cause
          setUser(null)
        }
      }),
    [],
  )

  useEffect(() => {
    const leave = () => setUser(null)
    signedOut.addEventListener('signedout', leave)
    load()
    return () => signedOut.removeEventListener('signedout', leave)
  }, [load])

  if (user) return <Panel key={user.id} user={user} page={page} onSignOut={() => setUser(null)} />
  if (user === null) return <LoginPage onSignIn={setUser} />
  return (
    <main className="page">
      <ErrorText>{error}</ErrorText>
      {error ? <Button block onClick={load}>Tentar de novo</Button> : <p>Carregando…</p>}
    </main>
  )
}

function Panel(props: { user: User; page: string | undefined; onSignOut: () => void }) {
  const { user } = props
  const isOwner = user.role === 'owner'
  const [settings, setSettings] = useState<Settings | null>(null)
  const [changingPassword, setChangingPassword] = useState(false)
  const { busy, error, run } = useAction()
  const { orders, offline, muted, waiting, reload } = useOrders()

  const refresh = useCallback(
    () => run(async () => setSettings(await call<Settings>('GET', '/settings'))),
    [],
  )
  useEffect(() => {
    refresh()
    // O horário e a pausa feita em outro aparelho mudam a situação com a tela aberta.
    const timer = setInterval(() => document.visibilityState === 'visible' && refresh(), 60_000)
    return () => clearInterval(timer)
  }, [refresh])

  const tabs = [
    { id: 'pedidos', label: 'Pedidos' },
    { id: 'cardapio', label: 'Cardápio' },
    { id: 'opcoes', label: 'Opções' },
    ...(isOwner
      ? [
          { id: 'resumo', label: 'Resumo' },
          { id: 'restaurante', label: 'Restaurante' },
          { id: 'equipe', label: 'Equipe' },
        ]
      : []),
  ]
  const current = tabs.find((tab) => tab.id === props.page)?.id ?? 'pedidos'

  return (
    <div className="panel">
      <header>
        <div className="bar">
          <strong>{settings?.name || 'Painel do restaurante'}</strong>
          <span className="who">{user.name}</span>
          <button className="link-button" onClick={() => setChangingPassword(true)}>
            Minha senha
          </button>
          <button
            className="link-button"
            onClick={() =>
              run(async () => {
                await call('DELETE', '/session')
                props.onSignOut()
              })
            }
          >
            Sair
          </button>
        </div>
        <nav>
          {tabs.map((tab) => (
            <a
              key={tab.id}
              href={`#/painel/${tab.id}`}
              aria-current={tab.id === current ? 'page' : undefined}
            >
              {tab.label}
              {tab.id === 'pedidos' && waiting > 0 && <span className="badge">{waiting}</span>}
            </a>
          ))}
        </nav>
      </header>

      <main>
        <ErrorText>
          {offline ? 'Sem conexão: pedidos novos não aparecem até ela voltar.' : error}
        </ErrorText>
        {muted && (
          <Notice tone="attention">
            O aviso sonoro está desligado. <Button variant="secondary">Ativar som</Button>
          </Notice>
        )}
        {settings && (
          <section className={`state notice notice-${TONES[settings.status]}`}>
            <div>
              <strong>{STATUS[settings.status]}</strong>
              {settings.missing.length > 0 && (
                <p>Falta definir: {settings.missing.map((key) => MISSING[key]).join(', ')}.</p>
              )}
              {settings.paused && <p>Novos pedidos ficam bloqueados até alguém retomar.</p>}
            </div>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() =>
                run(async () =>
                  setSettings(
                    await call<Settings>('PUT', '/settings/paused', { paused: !settings.paused }),
                  ),
                )
              }
            >
              {settings.paused ? 'Retomar pedidos' : 'Pausar pedidos'}
            </Button>
          </section>
        )}
        {current === 'pedidos' && <OrdersPage orders={orders} isOwner={isOwner} onChange={reload} />}
        {current === 'cardapio' && <MenuPage isOwner={isOwner} onChange={refresh} />}
        {current === 'opcoes' && <OptionsPage isOwner={isOwner} />}
        {current === 'resumo' && <SummaryPage />}
        {current === 'restaurante' && settings && (
          <SettingsPage settings={settings} onChange={setSettings} />
        )}
        {current === 'equipe' && <TeamPage me={user} onMyRoleChange={props.onSignOut} />}
      </main>
      {changingPassword && <PasswordDialog onClose={() => setChangingPassword(false)} />}
    </div>
  )
}
