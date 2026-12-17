import { useState } from 'react'
import { formatMoney } from '../shared/format'
import { Button, Dialog, Field } from '../shared/ui'
import type { MenuGroup, MenuItem, PublicMenu } from './api'
import { groupsOf, randomKey, type CartLine } from './cart'

function rule({ min_choices: min, max_choices: max }: MenuGroup): string {
  if (min === 0) return max === 1 ? 'Opcional' : `Opcional, até ${max}`
  return min === max ? `Escolha ${min}` : `Escolha de ${min} a ${max}`
}

export function ItemDialog(props: {
  item: MenuItem
  menu: PublicMenu
  onClose: () => void
  onAdd: (line: CartLine) => void
}) {
  const { item } = props
  const groups = groupsOf(props.menu, item)
  const [chosen, setChosen] = useState<number[]>([])
  const [quantity, setQuantity] = useState(1)
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)

  const picked = (group: MenuGroup) => group.options.filter((option) => chosen.includes(option.id))
  const unit = groups
    .flatMap(picked)
    .reduce((sum, option) => sum + option.price_cents, item.price_cents)

  function toggle(group: MenuGroup, id: number) {
    setError(null)
    if (chosen.includes(id)) return setChosen(chosen.filter((other) => other !== id))
    // Com uma escolha só, a nova substitui a anterior.
    const kept = group.max_choices === 1 ? chosen.filter((c) => !group.options.some((o) => o.id === c)) : chosen
    setChosen([...kept, id])
  }

  function add() {
    const incomplete = groups.find((group) => picked(group).length < group.min_choices)
    if (incomplete) return setError(`Falta escolher: ${incomplete.name}.`)
    const ids = groups.flatMap(picked).map((option) => option.id)
    props.onAdd({ key: randomKey(), item_id: item.id, name: item.name, option_ids: ids, quantity, note })
  }

  return (
    <Dialog
      title={item.name}
      busy={false}
      error={error}
      submitLabel={`Adicionar ${formatMoney(unit * quantity)}`}
      onClose={props.onClose}
      onSubmit={add}
    >
      {item.photo_url && <img className="photo" src={item.photo_url} alt="" />}
      {item.description && <p>{item.description}</p>}
      {groups.map((group) => {
        const full = picked(group).length >= group.max_choices
        const single = group.min_choices === 1 && group.max_choices === 1
        return (
          <fieldset key={group.id}>
            <legend>
              {group.name} <small>{rule(group)}</small>
            </legend>
            {group.options.map((option) => {
              const checked = chosen.includes(option.id)
              return (
                <label className="check" key={option.id}>
                  <input
                    type={single ? 'radio' : 'checkbox'}
                    name={`group-${group.id}`}
                    checked={checked}
                    disabled={!option.available || (!checked && full && group.max_choices > 1)}
                    onChange={() => toggle(group, option.id)}
                  />
                  <span className="grow">{option.name}</span>
                  <span className="muted">
                    {!option.available
                      ? 'Esgotado'
                      : option.price_cents > 0 && `+ ${formatMoney(option.price_cents)}`}
                  </span>
                </label>
              )
            })}
          </fieldset>
        )
      })}
      <Field label="Observação">
        <input
          maxLength={200}
          placeholder="Sem cebola, por exemplo"
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </Field>
      <Quantity name={item.name} value={quantity} onChange={setQuantity} />
    </Dialog>
  )
}

export function Quantity(props: { name: string; value: number; onChange: (value: number) => void }) {
  return (
    <div className="quantity">
      <Button
        type="button"
        variant="secondary" icon
        aria-label={`Diminuir ${props.name}`}
        disabled={props.value <= 1}
        onClick={() => props.onChange(props.value - 1)}
      >
        −
      </Button>
      <output aria-label={`Quantidade de ${props.name}`}>{props.value}</output>
      <Button
        type="button"
        variant="secondary" icon
        aria-label={`Aumentar ${props.name}`}
        disabled={props.value >= 50}
        onClick={() => props.onChange(props.value + 1)}
      >
        +
      </Button>
    </div>
  )
}
