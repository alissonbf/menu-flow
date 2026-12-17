import { useState } from 'react'
import { call, type User } from './api'
import { ErrorText, Field, useAction } from '../shared/ui'

export function LoginPage({ onSignIn }: { onSignIn: (user: User) => void }) {
  const [login, setLogin] = useState('')
  const [password, setPassword] = useState('')
  const { busy, error, run } = useAction()

  return (
    <main className="page">
      <h1>Painel do restaurante</h1>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          run(async () => onSignIn(await call<User>('POST', '/session', { login, password })))
        }}
      >
        <Field label="Usuário">
          <input
            required
            autoFocus
            autoComplete="username"
            autoCapitalize="none"
            value={login}
            onChange={(event) => setLogin(event.target.value)}
          />
        </Field>
        <Field label="Senha">
          <input
            required
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </Field>
        <ErrorText>{error}</ErrorText>
        <button disabled={busy}>Entrar</button>
      </form>
    </main>
  )
}
