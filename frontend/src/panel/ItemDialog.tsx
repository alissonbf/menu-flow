import { useEffect, useState } from 'react'
import { call, type Category, type Group, type Item } from './api'
import { RequestError } from '../shared/http'
import { moneyInput, moved, parseMoney } from '../shared/format'
import { preparePhoto } from './photo'
import { Button, Dialog, Field, MoneyField, MoveButtons, useAction } from '../shared/ui'

export function ItemDialog(props: {
  item?: Item
  categoryId: number
  categories: Category[]
  groups: Group[]
  onClose: () => void
  onSaved: () => void
}) {
  const { item, groups } = props
  const [id, setId] = useState(item?.id)
  const [name, setName] = useState(item?.name ?? '')
  const [description, setDescription] = useState(item?.description ?? '')
  const [price, setPrice] = useState(item ? moneyInput(item.price_cents) : '')
  const [categoryId, setCategoryId] = useState(props.categoryId)
  const [visible, setVisible] = useState(item?.visible ?? true)
  const [groupIds, setGroupIds] = useState(item?.group_ids ?? [])
  // undefined mantém a foto atual; null remove.
  const [photo, setPhoto] = useState<Blob | null>()
  const [preview, setPreview] = useState(item?.photo_url ?? null)
  const [confirming, setConfirming] = useState(false)
  const { busy, error, run } = useAction()

  useEffect(() => {
    if (!photo) return
    const url = URL.createObjectURL(photo)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [photo])

  async function save() {
    const done = await run(async () => {
      const body = {
        category_id: categoryId,
        name,
        description,
        price_cents: parseMoney(price),
        visible,
        group_ids: groupIds,
      }
      let saved = id
      if (saved) await call('PUT', `/menu/items/${saved}`, body)
      else {
        saved = (await call<{ id: number }>('POST', '/menu/items', body)).id
        // Se a foto falhar, tentar de novo não pode criar outro item.
        setId(saved)
      }
      try {
        if (photo) await call('PUT', `/menu/items/${saved}/photo`, photo)
        else if (photo === null) await call('DELETE', `/menu/items/${saved}/photo`)
      } catch (cause) {
        if (!(cause instanceof RequestError)) throw cause
        throw new RequestError(cause.status, `O item foi salvo, mas a foto não. ${cause.message}`)
      }
    })
    if (done) props.onSaved()
  }

  async function remove() {
    if (!confirming) return setConfirming(true)
    if (await run(() => call('DELETE', `/menu/items/${id}`))) props.onSaved()
  }

  const chosen = groupIds.flatMap((groupId) => groups.find((group) => group.id === groupId) ?? [])
  const available = groups.filter((group) => !groupIds.includes(group.id))

  return (
    <Dialog
      title={item ? 'Editar item' : 'Novo item'}
      busy={busy}
      error={error}
      // Um item criado cuja foto falhou já existe: ao fechar, a lista precisa mostrá-lo.
      onClose={id === item?.id ? props.onClose : props.onSaved}
      onSubmit={save}
    >
      <Field label="Nome">
        <input required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} />
      </Field>
      <Field label="Descrição">
        <textarea
          rows={2}
          maxLength={500}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </Field>
      <MoneyField label="Preço (R$)" required value={price} onChange={setPrice} />
      <Field label="Categoria">
        <select value={categoryId} onChange={(event) => setCategoryId(Number(event.target.value))}>
          {props.categories.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </select>
      </Field>

      <fieldset>
        <legend>Opções e adicionais</legend>
        {groups.length === 0 && (
          <p className="muted">Crie os grupos na aba Opções, como Tamanho ou Adicionais.</p>
        )}
        <ul className="rows">
          {chosen.map((group, index) => (
            <li key={group.id}>
              <span className="grow">{group.name}</span>
              <span className="tools">
                <MoveButtons
                  name={group.name}
                  index={index}
                  count={chosen.length}
                  onMove={(step) => setGroupIds(moved(groupIds, index, step))}
                />
                <Button
                  type="button"
                  variant="secondary"
                  aria-label={`Tirar ${group.name}`}
                  onClick={() => setGroupIds(groupIds.filter((other) => other !== group.id))}
                >
                  Tirar
                </Button>
              </span>
            </li>
          ))}
        </ul>
        {available.length > 0 && (
          <select
            aria-label="Adicionar grupo de opções"
            value=""
            onChange={(event) => setGroupIds([...groupIds, Number(event.target.value)])}
          >
            <option value="" disabled>
              Adicionar grupo…
            </option>
            {available.map((group) => (
              <option key={group.id} value={group.id}>
                {group.name}
              </option>
            ))}
          </select>
        )}
      </fieldset>

      <fieldset>
        <legend>Foto</legend>
        {preview && <img className="preview" src={preview} alt="Foto do item" />}
        <input
          type="file"
          aria-label="Escolher foto"
          accept="image/jpeg,image/png,image/webp"
          onChange={(event) => {
            const file = event.target.files?.[0]
            event.target.value = ''
            if (file) run(async () => setPhoto(await preparePhoto(file)))
          }}
        />
        {preview && (
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              setPhoto(item?.photo_url ? null : undefined)
              setPreview(null)
            }}
          >
            Remover foto
          </Button>
        )}
      </fieldset>

      <label className="check">
        <input type="checkbox" checked={visible} onChange={(event) => setVisible(event.target.checked)} />
        Mostrar no cardápio
      </label>
      {item && (
        <Button type="button" variant={confirming ? 'danger' : 'secondary'} disabled={busy} onClick={remove}>
          {confirming ? 'Excluir de vez?' : 'Excluir item'}
        </Button>
      )}
    </Dialog>
  )
}
