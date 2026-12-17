export class RequestError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

async function errorMessage(response: Response): Promise<string> {
  const detail = await response
    .json()
    .then((body) => body.detail)
    .catch(() => null)
  if (typeof detail === 'string') return detail
  // As mensagens próprias da API chegam com este prefixo; as demais são técnicas.
  const own = Array.isArray(detail) && String(detail[0]?.msg).match(/^Value error, (.+\.)$/)
  if (own) return own[1]
  if (response.status === 422) return 'Confira os campos: há um valor inválido.'
  return 'O servidor não respondeu como esperado. Tente de novo.'
}

export async function send<T = void>(method: string, path: string, body?: unknown): Promise<T> {
  const isFile = body instanceof Blob
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined || isFile ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : isFile ? body : JSON.stringify(body),
      cache: 'no-store',
      signal: AbortSignal.timeout(isFile ? 60_000 : 15_000),
    })
  } catch {
    throw new RequestError(0, 'Sem conexão com o servidor. Tente de novo.')
  }
  if (!response.ok) throw new RequestError(response.status, await errorMessage(response))
  return (response.status === 204 ? undefined : await response.json()) as T
}
