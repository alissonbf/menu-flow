import { LiveMap } from '../shared/LiveMap'
import { Notice } from '../shared/ui'
import type { CustomerOrder } from './api'

const STALE_SECONDS = 60

function age(seconds: number) {
  const minutes = Math.floor(seconds / 60)
  return minutes > 0 ? `${minutes} min` : `${seconds} s`
}

/** Só a posição atual: nem o trajeto, nem as outras paradas. */
export function DeliveryMap({ delivery }: { delivery: NonNullable<CustomerOrder['delivery']> }) {
  const { courier, stops_before: before, position } = delivery
  const stale = position !== null && position.age_seconds > STALE_SECONDS
  return (
    <section aria-label="Entrega">
      <Notice tone={stale ? 'attention' : 'success'} role="status">
        <strong>
          {before === 0
            ? `${courier} está a caminho: a sua entrega é a próxima.`
            : `${courier} saiu para entregar. ${before === 1 ? 'Há 1 entrega' : `Há ${before} entregas`} antes da sua.`}
        </strong>
        {!position && <div>O mapa aparece quando a localização chegar.</div>}
        {stale && <div>Sem sinal do entregador. Esta é a posição de {age(position.age_seconds)} atrás.</div>}
      </Notice>
      {position && <LiveMap position={position} />}
    </section>
  )
}
