import { useState } from 'react'
import { request, type TestTokens } from './api'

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
    <main className="page">
      <h1>Teste de localização</h1>
      <p>
        Abra esta página no celular do entregador. O teste envia a posição a cada 5 segundos e mostra
        onde o envio falhou.
      </p>
      {failed && (
        <p className="alert" role="alert">
          Não foi possível criar o teste. Tente de novo.
        </p>
      )}
      <button disabled={busy} onClick={create}>
        Criar teste
      </button>
    </main>
  )
}
