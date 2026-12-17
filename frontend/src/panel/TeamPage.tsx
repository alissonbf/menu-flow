import { useCallback, useEffect, useState } from 'react'
import { call, type Role, type User } from './api'
import { Button, Dialog, ErrorText, Field, Tag, useAction } from '../shared/ui'

const ROLES: Record<Role, string> = { owner: 'Dono', attendant: 'Atendente', courier: 'Entregador' }

export function TeamPage({ me, onMyRoleChange }: { me: User; onMyRoleChange: () => void }) {
  const [team, setTeam] = useState<User[] | null>(null)
  const [editing, setEditing] = useState<User | 'new' | null>(null)
  const { error, run } = useAction()

  const load = useCallback(
    () => run(async () => setTeam(await call<User[]>('GET', '/team'))),
    [],
  )
  useEffect(() => {
    load()
  }, [load])

  return (
    <>
      <div className="heading">
        <h1>Equipe</h1>
        <Button onClick={() => setEditing('new')}>Novo acesso</Button>
      </div>
      <p className="muted">
        O atendente cuida dos pedidos, pausa o restaurante e marca itens esgotados. Só o dono muda o
        cardápio, as configurações e a equipe. O entregador entra só no aplicativo, com o usuário
        e a senha criados aqui.
      </p>
      <ErrorText>{error}</ErrorText>
      <ul className="rows card">
        {team?.map((user) => (
          <li key={user.id}>
            <div className="grow">
              <strong>{user.name}</strong>
              {user.id === me.id && <Tag>Você</Tag>}
              {!user.active && <Tag tone="attention">Desativado</Tag>}
              <div className="muted">
                {ROLES[user.role]} · {user.login}
              </div>
            </div>
            <Button variant="secondary" aria-label={`Editar ${user.name}`} onClick={() => setEditing(user)}>
              Editar
            </Button>
          </li>
        ))}
      </ul>
      {editing && (
        <UserDialog
          user={editing === 'new' ? undefined : editing}
          isMe={editing !== 'new' && editing.id === me.id}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            setEditing(null)
            // Mudar o próprio papel encerra a sessão no servidor.
            if (saved.id === me.id && saved.role !== me.role) onMyRoleChange()
            else load()
          }}
        />
      )}
    </>
  )
}

function UserDialog(props: {
  user?: User
  isMe: boolean
  onClose: () => void
  onSaved: (user: User) => void
}) {
  const { user } = props
  const [name, setName] = useState(user?.name ?? '')
  const [login, setLogin] = useState(user?.login ?? '')
  const [role, setRole] = useState<Role>(user?.role ?? 'attendant')
  const [active, setActive] = useState(user?.active ?? true)
  const [password, setPassword] = useState('')
  const { busy, error, run } = useAction()

  const save = () =>
    run(async () =>
      props.onSaved(
        user
          ? await call<User>('PUT', `/team/${user.id}`, { name, role, active, password: password || null })
          : await call<User>('POST', '/team', { name, login, role, password }),
      ),
    )

  return (
    <Dialog
      title={user ? 'Editar acesso' : 'Novo acesso'}
      busy={busy}
      error={error}
      onClose={props.onClose}
      onSubmit={save}
    >
      <Field label="Nome">
        <input required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} />
      </Field>
      {!user && (
        <Field label="Usuário" hint="De 3 a 40 letras sem acento, números, ponto, traço ou sublinhado.">
          <input
            required
            pattern="[A-Za-z0-9._\-]{3,40}"
            autoCapitalize="none"
            autoComplete="off"
            value={login}
            onChange={(event) => setLogin(event.target.value)}
          />
        </Field>
      )}
      <Field label="Tipo de acesso">
        <select value={role} onChange={(event) => setRole(event.target.value as Role)}>
          {Object.entries(ROLES).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      {!props.isMe && (
        <Field
          label={user ? 'Nova senha' : 'Senha'}
          hint={
            user
              ? 'Deixe em branco para manter a atual. Trocar desconecta a pessoa.'
              : 'No mínimo 8 caracteres. A pessoa pode trocá-la depois.'
          }
        >
          <input
            type="password"
            required={!user}
            minLength={8}
            maxLength={128}
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </Field>
      )}
      {user && !props.isMe && (
        <label className="check">
          <input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} />
          Acesso ativo
        </label>
      )}
    </Dialog>
  )
}
