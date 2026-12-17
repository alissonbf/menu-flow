import { useRef, useState } from 'react'
import { call, type Settings } from './api'
import { formatTime, moneyInput, parseMoney, parseTime } from '../shared/format'
import { Button, ErrorText, Field, MoneyField, useAction } from '../shared/ui'

const WEEKDAYS = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']

const TIMEZONES = {
  'America/Sao_Paulo': 'Brasília',
  'America/Manaus': 'Amazonas (Manaus)',
  'America/Cuiaba': 'Mato Grosso (Cuiabá)',
  'America/Rio_Branco': 'Acre (Rio Branco)',
  'America/Noronha': 'Fernando de Noronha',
}

interface Props {
  settings: Settings
  onChange: (settings: Settings) => void
}

export function SettingsPage(props: Props) {
  return (
    <>
      <h1>Restaurante</h1>
      <RestaurantForm {...props} />
      <HoursForm {...props} />
      <NeighborhoodsForm {...props} />
    </>
  )
}

function Saved({ show }: { show: boolean }) {
  return (
    <span className="saved" role="status">
      {show && 'Salvo.'}
    </span>
  )
}

function RestaurantForm({ settings, onChange }: Props) {
  const fee = settings.delivery_fee_cents
  const [form, setForm] = useState({
    name: settings.name,
    phone: settings.phone,
    timezone: settings.timezone,
    fee: fee === null ? '' : moneyInput(fee),
    minimum: moneyInput(settings.minimum_order_cents),
  })
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()

  function set(change: Partial<typeof form>) {
    setForm({ ...form, ...change })
    setSaved(false)
  }

  async function save() {
    setSaved(
      await run(async () =>
        onChange(
          await call<Settings>('PUT', '/settings', {
            name: form.name,
            phone: form.phone,
            timezone: form.timezone,
            delivery_fee_cents: form.fee.trim() ? parseMoney(form.fee) : null,
            minimum_order_cents: parseMoney(form.minimum || '0'),
          }),
        ),
      ),
    )
  }

  return (
    <form
      className="card"
      onSubmit={(event) => {
        event.preventDefault()
        save()
      }}
    >
      <h2>Dados e valores</h2>
      <Field label="Nome do restaurante">
        <input
          required
          maxLength={80}
          value={form.name}
          onChange={(event) => set({ name: event.target.value })}
        />
      </Field>
      <Field label="Telefone com DDD" hint="O cliente verá este número para resolver problemas.">
        <input
          required
          type="tel"
          maxLength={20}
          value={form.phone}
          onChange={(event) => set({ phone: event.target.value })}
        />
      </Field>
      <div className="pair">
        <MoneyField
          label="Taxa de entrega (R$)"
          hint="Zero deixa a entrega grátis."
          value={form.fee}
          onChange={(value) => set({ fee: value })}
        />
        <MoneyField
          label="Pedido mínimo (R$)"
          hint="Sem contar a taxa. Zero libera qualquer valor."
          value={form.minimum}
          onChange={(value) => set({ minimum: value })}
        />
      </div>
      <Field label="Fuso horário">
        <select value={form.timezone} onChange={(event) => set({ timezone: event.target.value })}>
          {Object.entries(TIMEZONES).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <ErrorText>{error}</ErrorText>
      <Button disabled={busy}>Salvar dados</Button>
      <Saved show={saved} />
    </form>
  )
}

interface PeriodDraft {
  key: number
  weekday: number
  opens: string
  closes: string
}

function HoursForm({ settings, onChange }: Props) {
  const nextKey = useRef(0)
  const draft = (weekday: number, opens: string, closes: string): PeriodDraft => ({
    key: nextKey.current++,
    weekday,
    opens,
    closes,
  })
  const [periods, setPeriods] = useState<PeriodDraft[]>(() =>
    settings.hours.map((p) => draft(p.weekday, formatTime(p.opens), formatTime(p.closes))),
  )
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()

  function set(next: PeriodDraft[]) {
    setPeriods(next)
    setSaved(false)
  }
  const update = (key: number, change: Partial<PeriodDraft>) =>
    set(periods.map((period) => (period.key === key ? { ...period, ...change } : period)))

  async function save() {
    const body = periods.map((period) => ({
      weekday: period.weekday,
      opens: parseTime(period.opens),
      closes: parseTime(period.closes),
    }))
    setSaved(await run(async () => onChange(await call<Settings>('PUT', '/settings/hours', body))))
  }

  return (
    <form
      className="card"
      onSubmit={(event) => {
        event.preventDefault()
        save()
      }}
    >
      <h2>Horário de funcionamento</h2>
      <p className="muted">
        Um dia pode ter mais de um período, como almoço e jantar. Se fechar depois da meia-noite, use a
        hora do dia seguinte: 18:00 às 02:00.
      </p>
      {WEEKDAYS.map((label, weekday) => {
        const day = periods.filter((period) => period.weekday === weekday)
        return (
          <div className="day" key={weekday}>
            <strong>{label}</strong>
            <div className="grow">
              {day.length === 0 && <span className="muted">Fechado</span>}
              {day.map((period) => (
                <div className="period" key={period.key}>
                  <input
                    required
                    type="time"
                    aria-label={`${label}, abre às`}
                    value={period.opens}
                    onChange={(event) => update(period.key, { opens: event.target.value })}
                  />
                  às
                  <input
                    required
                    type="time"
                    aria-label={`${label}, fecha às`}
                    value={period.closes}
                    onChange={(event) => update(period.key, { closes: event.target.value })}
                  />
                  <Button
                    type="button"
                    variant="secondary" icon
                    aria-label={`Tirar período de ${label}`}
                    onClick={() => set(periods.filter((other) => other.key !== period.key))}
                  >
                    ×
                  </Button>
                </div>
              ))}
            </div>
            <Button
              type="button"
              variant="secondary"
              aria-label={`Adicionar período em ${label}`}
              disabled={day.length >= 4}
              onClick={() => set([...periods, draft(weekday, '18:00', '23:00')])}
            >
              Adicionar
            </Button>
          </div>
        )
      })}
      <ErrorText>{error}</ErrorText>
      <Button disabled={busy}>Salvar horário</Button>
      <Saved show={saved} />
    </form>
  )
}

function NeighborhoodsForm({ settings, onChange }: Props) {
  const [name, setName] = useState('')
  const { busy, error, run } = useAction()

  return (
    <section className="card">
      <h2>Bairros atendidos</h2>
      {settings.neighborhoods.length === 0 && <p className="muted">Nenhum bairro cadastrado.</p>}
      <ul className="chips">
        {settings.neighborhoods.map((neighborhood) => (
          <li key={neighborhood.id}>
            {neighborhood.name}
            <Button
              variant="secondary" icon
              disabled={busy}
              aria-label={`Tirar ${neighborhood.name}`}
              onClick={() =>
                run(async () => {
                  await call('DELETE', `/settings/neighborhoods/${neighborhood.id}`)
                  onChange(await call<Settings>('GET', '/settings'))
                })
              }
            >
              ×
            </Button>
          </li>
        ))}
      </ul>
      <form
        className="inline"
        onSubmit={(event) => {
          event.preventDefault()
          run(async () => {
            onChange(await call<Settings>('POST', '/settings/neighborhoods', { name }))
            setName('')
          })
        }}
      >
        <Field label="Novo bairro">
          <input required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
        <Button disabled={busy}>Adicionar bairro</Button>
      </form>
      <ErrorText>{error}</ErrorText>
    </section>
  )
}
