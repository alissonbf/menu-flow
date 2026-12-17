import { useCallback, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import '../../design-system/components.css'
import { ApiError, isApp, parseServer, request, savedServer, saveServer } from './api'
import { DeliveriesPage } from './DeliveriesPage'
import type { Account } from './delivery'
import './styles.css'
import { loadSession, TestPage } from './TestPage'

const ACCOUNT_KEY = 'menu-flow:account'

function LoginPage(props: { onSignIn: (account: Account) => void; onTest: () => void }) {
  const [address, setAddress] = useState(savedServer)
  const [login, setLogin] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function signIn(event: FormEvent) {
    event.preventDefault()
    const server = parseServer(address)
    if (!server) {
      setError('Endereço inválido. Confira com o restaurante.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const { token } = await request<{ token: string }>('POST', `${server}/api/delivery/session`, {
        login,
        password,
      })
      saveServer(server)
      props.onSignIn({ server, token })
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'Algo deu errado. Tente de novo.')
      setBusy(false)
    }
  }

  return (
    <>
      <header className="masthead">
        <div>
          <h1>Entregador</h1>
        </div>
      </header>
      <main className="page">
        <form onSubmit={signIn}>
          <label className="field">
            <span>Endereço do restaurante</span>
            <input
              required
              value={address}
              onChange={(event) => setAddress(event.target.value)}
              inputMode="url"
              autoCapitalize="none"
              autoCorrect="off"
            />
            <small>O mesmo do site. Quem cuida do restaurante informa.</small>
          </label>
          <label className="field">
            <span>Usuário</span>
            <input
              required
              value={login}
              onChange={(event) => setLogin(event.target.value)}
              autoComplete="username"
              autoCapitalize="none"
              autoCorrect="off"
            />
          </label>
          <label className="field">
            <span>Senha</span>
            <input
              required
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
            />
          </label>
          {error && (
            <p className="notice notice-danger" role="alert">
              {error}
            </p>
          )}
          <button className="btn btn-primary btn-block" disabled={busy}>
            Entrar
          </button>
        </form>
        {isApp && (
          <button className="btn btn-secondary btn-block" onClick={props.onTest}>
            Testar a localização
          </button>
        )}
      </main>
    </>
  )
}

function App() {
  const [account, setAccount] = useState<Account | null>(() =>
    JSON.parse(localStorage.getItem(ACCOUNT_KEY) ?? 'null'),
  )
  // Um teste aberto continua depois de o Android encerrar o aplicativo.
  const [testing, setTesting] = useState(() => !account && loadSession() !== null)

  const signedOut = useCallback(() => {
    localStorage.removeItem(ACCOUNT_KEY)
    setAccount(null)
  }, [])

  if (account) return <DeliveriesPage account={account} onSignedOut={signedOut} />
  if (testing) return <TestPage onLeave={() => setTesting(false)} />
  return (
    <LoginPage
      onTest={() => setTesting(true)}
      onSignIn={(next) => {
        localStorage.setItem(ACCOUNT_KEY, JSON.stringify(next))
        setAccount(next)
      }}
    />
  )
}

createRoot(document.getElementById('root')!).render(<App />)
