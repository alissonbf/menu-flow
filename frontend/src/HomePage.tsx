import { useState } from 'react'
import { request, type TestTokens } from './api'
import { Button, Masthead, Notice } from './shared/ui'

export function HomePage() {
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)

  async function create() {
    setBusy(true)
    setFailed(false)
    try {
      const test = await request<TestTokens>('/api/tests', {})
      location.hash = `#/entregador/${test.courier_token}`
    } catch {
      setFailed(true)
      setBusy(false)
    }
  }

  return (
    <>
      <Masthead title="Teste de localização" />
      <main className="page">
        <p>
          Abra esta página no celular do entregador. O teste envia a posição a cada 5 segundos e mostra
          onde o envio falhou.
        </p>
        {failed && (
          <Notice tone="danger" role="alert">
            Não foi possível criar o teste. Tente de novo.
          </Notice>
        )}
        <Button block disabled={busy} onClick={create}>
          Criar teste
        </Button>
      </main>
    </>
  )
}
