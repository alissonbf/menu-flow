import { useState, type ReactNode } from 'react'
import { Button, Dialog, ErrorText, Field, Masthead, MoneyField, Notice, Tag } from '../shared/ui'
import './design.css'

const PALETTE = [
  { name: 'Persiana', use: 'Marca, cabeçalho, ações e links', shades: ['persiana-900', 'persiana-700', 'persiana-100'] },
  { name: 'Calce', use: 'Fundo, cartões e linhas', shades: ['calce-0', 'calce-50', 'calce-200', 'calce-500'] },
  { name: 'Terra', use: 'Textos', shades: ['terra-900', 'terra-700'] },
  { name: 'Tijolo', use: 'Gelosia, foco e etapa atual', shades: ['tijolo-600', 'tijolo-300'] },
  { name: 'Trigo', use: 'O que espera uma resposta', shades: ['trigo-900', 'trigo-500', 'trigo-100'] },
  { name: 'Pomodoro', use: 'Erros e ações que não têm volta', shades: ['pomodoro-900', 'pomodoro-600', 'pomodoro-100'] },
  { name: 'Oliva', use: 'O que deu certo', shades: ['oliva-900', 'oliva-600', 'oliva-100'] },
]

const SIZES = [
  { token: 'text-2xl', family: 'display', sample: 'Cantina da colina' },
  { token: 'text-xl', family: 'display', sample: 'Título da página' },
  { token: 'text-lg', family: 'display', sample: 'Título de seção' },
  { token: 'text-md', family: 'text', sample: 'Texto corrido: massa fresca feita todos os dias.' },
  { token: 'text-sm', family: 'text', sample: 'Texto de apoio: sem cebola, R$ 1.234,50' },
]

const SPACES = ['space-1', 'space-2', 'space-3', 'space-4', 'space-5', 'space-6']

export function DesignPage() {
  const [price, setPrice] = useState('12,50')
  const [open, setOpen] = useState(false)

  return (
    <>
      <Masthead title="Fazenda italiana">Design system do menu-flow</Masthead>
      <main className="page design">
        <Section title="Cores" rule="As telas usam os nomes de função, como --color-danger, nunca a cor direta.">
          {PALETTE.map(({ name, use, shades }) => (
            <div className="swatches" key={name}>
              <div>
                <strong>{name}</strong>
                <div className="muted">{use}</div>
              </div>
              {shades.map((shade) => (
                <figure key={shade}>
                  <div style={{ background: `var(--${shade})` }} />
                  <figcaption>{shade}</figcaption>
                </figure>
              ))}
            </div>
          ))}
        </Section>

        <Section
          title="Letras"
          rule="Young Serif só em títulos e no nome do restaurante. Todo o resto, inclusive preços, em Alegreya Sans."
        >
          {SIZES.map(({ token, family, sample }) => (
            <div className="sample" key={token}>
              <code>{token}</code>
              <span style={{ fontFamily: `var(--font-${family})`, fontSize: `var(--${token})` }}>{sample}</span>
            </div>
          ))}
        </Section>

        <Section title="Espaços">
          {SPACES.map((space) => (
            <div className="sample" key={space}>
              <code>{space}</code>
              <div className="bar-sample" style={{ width: `var(--${space})` }} />
            </div>
          ))}
        </Section>

        <Section title="Gelosia" rule="A parede de tijolos vazados do celeiro. Uma faixa por tela, abaixo do cabeçalho.">
          <div className="gelosia-sample" />
        </Section>

        <Section
          title="Botões"
          rule="Uma ação principal por grupo. Vermelho só para o que não tem volta. O texto diz o que acontece: Aceitar, Salvar horário."
        >
          <div className="tools">
            <Button>Aceitar</Button>
            <Button variant="secondary">Editar</Button>
            <Button variant="danger">Excluir de vez?</Button>
            <Button variant="secondary" icon aria-label="Subir">
              ↑
            </Button>
            <Button disabled>Indisponível</Button>
          </div>
          <p>Em telas de celular, a ação principal ocupa a largura toda:</p>
          <Button block>Ir para o pagamento</Button>
        </Section>

        <Section title="Campos" rule="O nome fica sempre visível acima do campo; a dica, abaixo.">
          <Field label="Nome do restaurante" hint="Aparece no topo do cardápio.">
            <input defaultValue="Cantina da colina" />
          </Field>
          <MoneyField label="Taxa de entrega (R$)" value={price} onChange={setPrice} />
          <Field label="Bairro">
            <select defaultValue="Centro">
              <option>Centro</option>
              <option>São José</option>
            </select>
          </Field>
          <fieldset>
            <legend>
              Tamanho <small>Escolha 1</small>
            </legend>
            <label className="check">
              <input type="radio" name="size" defaultChecked /> Média
            </label>
            <label className="check">
              <input type="radio" name="size" /> Grande
            </label>
          </fieldset>
          <label className="check">
            <input type="checkbox" defaultChecked /> Mostrar no cardápio
          </label>
        </Section>

        <Section title="Avisos" rule="A cor reforça o texto, mas nunca informa sozinha.">
          <Notice>Teste encerrado.</Notice>
          <Notice tone="success">Aberto.</Notice>
          <Notice tone="attention">Fechado agora. Abre hoje às 18:00.</Notice>
          <ErrorText>Sem conexão com o servidor. Tente de novo.</ErrorText>
        </Section>

        <Section title="Cartão, lista e etiqueta">
          <ul className="rows card">
            <li>
              <span className="grow">
                <strong>Margherita</strong>
                <Tag>Oculto</Tag>
              </span>
              <Button variant="secondary">Editar</Button>
            </li>
            <li>
              <span className="grow">
                <strong>Calabresa</strong>
                <Tag tone="attention">Esgotado</Tag>
              </span>
              <Button variant="secondary">Editar</Button>
            </li>
          </ul>
        </Section>

        <Section title="Janela e estado vazio" rule="O estado vazio diz qual é o próximo passo.">
          <p className="empty">O cardápio está vazio. Crie uma categoria, como Pratos ou Bebidas.</p>
          <Button onClick={() => setOpen(true)}>Abrir janela</Button>
        </Section>
      </main>
      {open && (
        <Dialog
          title="Nova categoria"
          busy={false}
          error={null}
          onClose={() => setOpen(false)}
          onSubmit={() => setOpen(false)}
        >
          <Field label="Nome">
            <input required />
          </Field>
        </Dialog>
      )}
    </>
  )
}

function Section({ title, rule, children }: { title: string; rule?: string; children: ReactNode }) {
  return (
    <section>
      <h2>{title}</h2>
      {rule && <p className="muted">{rule}</p>}
      {children}
    </section>
  )
}
