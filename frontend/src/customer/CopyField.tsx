import { useRef, useState } from 'react'
import { Button, Field } from '../shared/ui'

export function CopyField(props: { label: string; hint?: string; value: string; button: string; done: string }) {
  const [copied, setCopied] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  async function copy() {
    try {
      await navigator.clipboard.writeText(props.value)
      setCopied(true)
    } catch {
      // Sem permissão ou sem HTTPS: deixa o texto selecionado para copiar à mão.
      input.current?.select()
    }
  }

  return (
    <>
      <Field label={props.label} hint={props.hint}>
        <input ref={input} readOnly value={props.value} onFocus={(event) => event.target.select()} />
      </Field>
      <Button type="button" block variant="secondary" onClick={copy}>
        {copied ? props.done : props.button}
      </Button>
    </>
  )
}
