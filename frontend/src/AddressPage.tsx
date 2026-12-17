import { LiveMap } from './shared/LiveMap'
import { Masthead, Notice } from './shared/ui'

/** Endereço de uma parada, aberto pelo aplicativo do entregador: #/mapa/latitude,longitude */
export function AddressPage({ point }: { point: string }) {
  const [lat, lng] = point.split(',').map(Number)
  return (
    <>
      <Masthead title="Endereço da entrega" />
      <main className="page">
        {Number.isFinite(lat) && Number.isFinite(lng) ? (
          <>
            <p>O ponto marca a rua, sem o número exato.</p>
            <LiveMap position={{ lat, lng, accuracy: 0, age_seconds: 0 }} />
          </>
        ) : (
          <Notice tone="danger">Endereço inválido.</Notice>
        )}
      </main>
    </>
  )
}
