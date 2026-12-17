import { useState } from 'react'
import { call } from './api'
import { Dialog, Field, useAction } from '../shared/ui'

export function PasswordDialog({ onClose }: { onClose: () => void }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const { busy, error, run } = useAction()

  return (
    <Dialog
      title="Trocar minha senha"
      busy={busy}
      error={error}
      onClose={onClose}
      onSubmit={async () => {
        if (await run(() => call('PUT', '/session/password', { current, new: next }))) onClose()
      }}
    >
      <Field label="Senha atual">
        <input
          required
          type="password"
          autoComplete="current-password"
          value={current}
          onChange={(event) => setCurrent(event.target.value)}
        />
      </Field>
      <Field label="Nova senha" hint="No mínimo 8 caracteres. Os outros aparelhos serão desconectados.">
        <input
          required
          type="password"
          minLength={8}
          maxLength={128}
          autoComplete="new-password"
          value={next}
          onChange={(event) => setNext(event.target.value)}
        />
      </Field>
    </Dialog>
  )
}
