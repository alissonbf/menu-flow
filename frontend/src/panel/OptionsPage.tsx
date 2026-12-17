import { useCallback, useEffect, useRef, useState } from 'react'
import { call, type Group, type Menu } from './api'
import { formatMoney, moneyInput, moved, parseMoney } from '../shared/format'
import { Button, Dialog, ErrorText, Field, MoneyField, MoveButtons, Tag, useAction } from '../shared/ui'

function rule({ min_choices: min, max_choices: max }: Group): string {
  if (min === max) return min === 1 ? 'Escolha 1, obrigatório' : `Escolha ${min}, obrigatório`
  return min === 0 ? `Opcional, até ${max}` : `De ${min} a ${max}`
}

export function OptionsPage({ isOwner }: { isOwner: boolean }) {
  const [menu, setMenu] = useState<Menu | null>(null)
  const [editing, setEditing] = useState<Group | 'new' | null>(null)
  const { busy, error, run } = useAction()

  const load = useCallback(async () => setMenu(await call<Menu>('GET', '/menu')), [])
  useEffect(() => {
    run(load)
  }, [load])

  if (!menu) return error ? <ErrorText>{error}</ErrorText> : <p>Carregando…</p>
  const items = menu.categories.flatMap((category) => category.items)
  const uses = (group: Group) => items.filter((item) => item.group_ids.includes(group.id)).length

  return (
    <>
      <div className="heading">
        <h1>Opções e adicionais</h1>
        {isOwner && <Button onClick={() => setEditing('new')}>Novo grupo</Button>}
      </div>
      <p className="muted">
        Um grupo, como Tamanho ou Adicionais, pode servir a vários itens do cardápio.
      </p>
      <ErrorText>{error}</ErrorText>
      {menu.groups.length === 0 && <p className="empty">Nenhum grupo cadastrado.</p>}

      {menu.groups.map((group) => (
        <section className="card" key={group.id}>
          <div className="heading">
            <div>
              <h2>{group.name}</h2>
              <div className="muted">
                {rule(group)} · {uses(group) === 1 ? 'usado em 1 item' : `usado em ${uses(group)} itens`}
              </div>
            </div>
            {isOwner && (
              <Button
                variant="secondary"
                aria-label={`Editar ${group.name}`}
                onClick={() => setEditing(group)}
              >
                Editar
              </Button>
            )}
          </div>
          <ul className="rows">
            {group.options.map((option) => (
              <li key={option.id}>
                <div className="grow">
                  {option.name}
                  {option.sold_out && <Tag tone="attention">Esgotado</Tag>}
                  <div className="muted">
                    {option.price_cents ? `+ ${formatMoney(option.price_cents)}` : 'Sem acréscimo'}
                  </div>
                </div>
                <Button
                  variant="secondary"
                  disabled={busy}
                  aria-label={`${option.sold_out ? 'Voltar a vender' : 'Marcar como esgotado'}: ${option.name}`}
                  onClick={() =>
                    run(async () => {
                      const body = { sold_out: !option.sold_out }
                      await call('PUT', `/menu/options/${option.id}/sold-out`, body)
                      await load()
                    })
                  }
                >
                  {option.sold_out ? 'Voltar a vender' : 'Esgotou'}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ))}

      {editing && (
        <GroupDialog
          group={editing === 'new' ? undefined : editing}
          uses={editing === 'new' ? 0 : uses(editing)}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            run(load)
          }}
        />
      )}
    </>
  )
}

interface Draft {
  key: number
  id?: number
  name: string
  price: string
}

function GroupDialog(props: {
  group?: Group
  uses: number
  onClose: () => void
  onSaved: () => void
}) {
  const { group } = props
  const nextKey = useRef(0)
  const draft = (id?: number, name = '', price = ''): Draft => ({ key: nextKey.current++, id, name, price })
  const [name, setName] = useState(group?.name ?? '')
  const [min, setMin] = useState(String(group?.min_choices ?? 0))
  const [max, setMax] = useState(String(group?.max_choices ?? 1))
  const [options, setOptions] = useState<Draft[]>(
    () => group?.options.map((o) => draft(o.id, o.name, moneyInput(o.price_cents))) ?? [draft()],
  )
  const [confirming, setConfirming] = useState(false)
  const { busy, error, run } = useAction()

  const update = (key: number, change: Partial<Draft>) =>
    setOptions(options.map((option) => (option.key === key ? { ...option, ...change } : option)))

  async function save() {
    const body = {
      name,
      min_choices: Number(min),
      max_choices: Number(max),
      options: options.map((option) => ({
        id: option.id ?? null,
        name: option.name,
        price_cents: parseMoney(option.price || '0'),
      })),
    }
    const done = await run(() =>
      group ? call('PUT', `/menu/groups/${group.id}`, body) : call('POST', '/menu/groups', body),
    )
    if (done) props.onSaved()
  }

  async function remove() {
    if (!confirming) return setConfirming(true)
    if (await run(() => call('DELETE', `/menu/groups/${group!.id}`))) props.onSaved()
  }

  return (
    <Dialog
      title={group ? 'Editar grupo' : 'Novo grupo'}
      busy={busy}
      error={error}
      onClose={props.onClose}
      onSubmit={save}
    >
      {props.uses > 1 && <p className="muted">A mudança vale para os {props.uses} itens que usam o grupo.</p>}
      <Field label="Nome do grupo">
        <input
          required
          maxLength={80}
          placeholder="Tamanho"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <div className="pair">
        <Field label="Mínimo de escolhas" hint="Zero deixa opcional.">
          <input
            required
            type="number"
            min={0}
            max={options.length}
            value={min}
            onChange={(event) => setMin(event.target.value)}
          />
        </Field>
        <Field label="Máximo de escolhas">
          <input
            required
            type="number"
            min={Math.max(1, Number(min))}
            max={options.length}
            value={max}
            onChange={(event) => setMax(event.target.value)}
          />
        </Field>
      </div>

      <fieldset>
        <legend>Opções</legend>
        {options.map((option, index) => (
          <div className="option" key={option.key}>
            <Field label={`Opção ${index + 1}`}>
              <input
                required
                maxLength={80}
                value={option.name}
                onChange={(event) => update(option.key, { name: event.target.value })}
              />
            </Field>
            <MoneyField
              label="Acréscimo (R$)"
              value={option.price}
              onChange={(price) => update(option.key, { price })}
            />
            <div className="tools">
              <MoveButtons
                name={`opção ${index + 1}`}
                index={index}
                count={options.length}
                onMove={(step) => setOptions(moved(options, index, step))}
              />
              <Button
                type="button"
                variant="secondary"
                aria-label={`Tirar opção ${index + 1}`}
                disabled={options.length === 1}
                onClick={() => setOptions(options.filter((other) => other.key !== option.key))}
              >
                Tirar
              </Button>
            </div>
          </div>
        ))}
        <Button
          type="button"
          variant="secondary"
          disabled={options.length >= 50}
          onClick={() => setOptions([...options, draft()])}
        >
          Adicionar opção
        </Button>
      </fieldset>
      {group && (
        <Button type="button" variant={confirming ? 'danger' : 'secondary'} disabled={busy} onClick={remove}>
          {confirming
            ? props.uses
              ? `Excluir e tirar de ${props.uses === 1 ? '1 item' : `${props.uses} itens`}?`
              : 'Excluir de vez?'
            : 'Excluir grupo'}
        </Button>
      )}
    </Dialog>
  )
}
