import { useCallback, useEffect, useState } from 'react'
import { call, type Category, type Item, type Menu } from './api'
import { formatMoney, moved } from '../shared/format'
import { ItemDialog } from './ItemDialog'
import { Dialog, ErrorText, Field, MoveButtons, useAction } from '../shared/ui'

type Editing =
  | { kind: 'category'; category?: Category }
  | { kind: 'item'; categoryId: number; item?: Item }

export function MenuPage({ isOwner, onChange }: { isOwner: boolean; onChange: () => void }) {
  const [menu, setMenu] = useState<Menu | null>(null)
  const [editing, setEditing] = useState<Editing | null>(null)
  const { busy, error, run } = useAction()

  const load = useCallback(async () => setMenu(await call<Menu>('GET', '/menu')), [])
  useEffect(() => {
    run(load)
  }, [load])

  const change = (method: string, path: string, body?: unknown) =>
    run(async () => {
      await call(method, path, body)
      await load()
      onChange()
    })

  function saved() {
    setEditing(null)
    run(load)
    onChange()
  }

  if (!menu) return error ? <ErrorText>{error}</ErrorText> : <p>Carregando…</p>
  const { categories, groups } = menu

  return (
    <>
      <div className="heading">
        <h1>Cardápio</h1>
        {isOwner && <button onClick={() => setEditing({ kind: 'category' })}>Nova categoria</button>}
      </div>
      <ErrorText>{error}</ErrorText>
      {categories.length === 0 && (
        <p className="empty">
          {isOwner
            ? 'O cardápio está vazio. Crie uma categoria, como Pratos ou Bebidas, e depois os itens.'
            : 'O dono ainda não cadastrou o cardápio.'}
        </p>
      )}

      {categories.map((category, index) => (
        <section className="card" key={category.id}>
          <div className="heading">
            <h2>{category.name}</h2>
            {isOwner && (
              <div className="tools">
                <MoveButtons
                  name={category.name}
                  index={index}
                  count={categories.length}
                  disabled={busy}
                  onMove={(step) =>
                    change('PUT', '/menu/categories/order', {
                      ids: moved(categories, index, step).map((c) => c.id),
                    })
                  }
                />
                <button className="secondary" onClick={() => setEditing({ kind: 'category', category })}>
                  Renomear
                </button>
                {category.items.length === 0 && (
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => change('DELETE', `/menu/categories/${category.id}`)}
                  >
                    Excluir
                  </button>
                )}
                <button onClick={() => setEditing({ kind: 'item', categoryId: category.id })}>
                  Novo item
                </button>
              </div>
            )}
          </div>

          {category.items.length === 0 && <p className="note">Nenhum item nesta categoria.</p>}
          <ul className="rows">
            {category.items.map((item, position) => (
              <li key={item.id}>
                {item.photo_url ? (
                  <img src={item.photo_url} alt="" loading="lazy" />
                ) : (
                  <span className="no-photo" aria-hidden="true" />
                )}
                <div className="grow">
                  <strong>{item.name}</strong>
                  {!item.visible && <span className="tag">Oculto</span>}
                  {item.sold_out && <span className="tag warn">Esgotado</span>}
                  <div className="note">
                    {formatMoney(item.price_cents)}
                    {item.group_ids.length > 0 &&
                      ` · ${item.group_ids
                        .flatMap((id) => groups.find((group) => group.id === id)?.name ?? [])
                        .join(', ')}`}
                  </div>
                </div>
                <div className="tools">
                  <button
                    className="secondary"
                    disabled={busy}
                    aria-label={`${item.sold_out ? 'Voltar a vender' : 'Marcar como esgotado'}: ${item.name}`}
                    onClick={() =>
                      change('PUT', `/menu/items/${item.id}/sold-out`, { sold_out: !item.sold_out })
                    }
                  >
                    {item.sold_out ? 'Voltar a vender' : 'Esgotou'}
                  </button>
                  {isOwner && (
                    <>
                      <MoveButtons
                        name={item.name}
                        index={position}
                        count={category.items.length}
                        disabled={busy}
                        onMove={(step) =>
                          change('PUT', `/menu/categories/${category.id}/order`, {
                            ids: moved(category.items, position, step).map((i) => i.id),
                          })
                        }
                      />
                      <button
                        className="secondary"
                        aria-label={`Editar ${item.name}`}
                        onClick={() => setEditing({ kind: 'item', categoryId: category.id, item })}
                      >
                        Editar
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}

      {editing?.kind === 'category' && (
        <CategoryDialog category={editing.category} onClose={() => setEditing(null)} onSaved={saved} />
      )}
      {editing?.kind === 'item' && (
        <ItemDialog
          item={editing.item}
          categoryId={editing.categoryId}
          categories={categories}
          groups={groups}
          onClose={() => setEditing(null)}
          onSaved={saved}
        />
      )}
    </>
  )
}

function CategoryDialog(props: { category?: Category; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(props.category?.name ?? '')
  const { busy, error, run } = useAction()

  async function save() {
    const done = await run(() =>
      props.category
        ? call('PUT', `/menu/categories/${props.category.id}`, { name })
        : call('POST', '/menu/categories', { name }),
    )
    if (done) props.onSaved()
  }

  return (
    <Dialog
      title={props.category ? 'Renomear categoria' : 'Nova categoria'}
      busy={busy}
      error={error}
      onClose={props.onClose}
      onSubmit={save}
    >
      <Field label="Nome">
        <input required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} />
      </Field>
    </Dialog>
  )
}
