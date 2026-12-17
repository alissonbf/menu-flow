import { useEffect, useRef, useState, type ComponentProps, type FormEvent, type ReactNode } from 'react'
import { RequestError } from './http'
import { parseMoney } from './format'

type ButtonProps = Omit<ComponentProps<'button'>, 'className'> & {
  variant?: 'primary' | 'secondary' | 'danger'
  /** Ocupa a largura toda: ação principal em telas de celular. */
  block?: boolean
  /** Quadrado, para um símbolo só. Exige aria-label. */
  icon?: boolean
}

export function Button({ variant = 'primary', block, icon, ...rest }: ButtonProps) {
  const classes = ['btn', `btn-${variant}`, block && 'btn-block', icon && 'btn-icon']
  return <button className={classes.filter(Boolean).join(' ')} {...rest} />
}

export type Tone = 'neutral' | 'success' | 'attention' | 'danger'

export function Notice(props: { tone?: Tone; role?: 'alert' | 'status'; children: ReactNode }) {
  return (
    <div className={`notice notice-${props.tone ?? 'neutral'}`} role={props.role}>
      {props.children}
    </div>
  )
}

export function Tag({ tone = 'neutral', children }: { tone?: 'neutral' | 'attention'; children: ReactNode }) {
  return <span className={`tag tag-${tone}`}>{children}</span>
}

/** Topo das telas do cliente, com a faixa de gelosia. */
export function Masthead({ title, wide, children }: { title: string; wide?: boolean; children?: ReactNode }) {
  return (
    <header className={wide ? 'masthead wide' : 'masthead'}>
      <div>
        <h1>{title}</h1>
        {children}
      </div>
    </header>
  )
}

/** Executa uma ação por vez e guarda a mensagem de erro para a tela. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const running = useRef(false)

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    if (running.current) return false
    running.current = true
    setBusy(true)
    setError(null)
    try {
      await action()
      return true
    } catch (cause) {
      if (!(cause instanceof RequestError)) console.error(cause)
      setError(cause instanceof RequestError ? cause.message : 'Algo deu errado. Tente de novo.')
      return false
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  return { busy, error, run, setError }
}

export function ErrorText({ children }: { children: string | null }) {
  return children ? (
    <Notice tone="danger" role="alert">
      {children}
    </Notice>
  ) : null
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  )
}

export function MoneyField(props: {
  label: string
  hint?: string
  value: string
  onChange: (value: string) => void
  required?: boolean
}) {
  const input = useRef<HTMLInputElement>(null)
  const invalid = props.value.trim() !== '' && parseMoney(props.value) === null
  useEffect(() => input.current?.setCustomValidity(invalid ? 'Use um valor como 12,50.' : ''), [invalid])
  return (
    <Field label={props.label} hint={props.hint}>
      <input
        ref={input}
        inputMode="decimal"
        placeholder="0,00"
        required={props.required}
        value={props.value}
        onChange={(event) => props.onChange(event.target.value)}
      />
    </Field>
  )
}

export function Dialog(props: {
  title: string
  busy: boolean
  error: string | null
  submitLabel?: string
  closeLabel?: string
  onSubmit: () => void
  onClose: () => void
  children: ReactNode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  function submit(event: FormEvent) {
    event.preventDefault()
    props.onSubmit()
  }

  return (
    <dialog
      ref={dialog}
      aria-label={props.title}
      onCancel={(event) => {
        event.preventDefault()
        if (!props.busy) props.onClose()
      }}
    >
      <form onSubmit={submit}>
        <h2>{props.title}</h2>
        {props.children}
        <ErrorText>{props.error}</ErrorText>
        <div className="actions">
          <Button type="button" variant="secondary" disabled={props.busy} onClick={props.onClose}>
            {props.closeLabel ?? 'Cancelar'}
          </Button>
          <Button disabled={props.busy}>{props.submitLabel ?? 'Salvar'}</Button>
        </div>
      </form>
    </dialog>
  )
}

export function MoveButtons(props: {
  name: string
  index: number
  count: number
  disabled?: boolean
  onMove: (step: -1 | 1) => void
}) {
  return (
    <>
      <Button
        type="button"
        variant="secondary" icon
        aria-label={`Subir ${props.name}`}
        disabled={props.disabled || props.index === 0}
        onClick={() => props.onMove(-1)}
      >
        ↑
      </Button>
      <Button
        type="button"
        variant="secondary" icon
        aria-label={`Descer ${props.name}`}
        disabled={props.disabled || props.index === props.count - 1}
        onClick={() => props.onMove(1)}
      >
        ↓
      </Button>
    </>
  )
}
