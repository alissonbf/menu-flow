# Design system: fazenda italiana

Cores, letras e componentes do menu-flow, usados pelo `frontend` e pelo
`courier-app`. O tema vem da casa de fazenda: veneziana verde, parede caiada,
tijolo vazado do celeiro, trigo e tomate.

Para ver tudo na tela, rode o servidor e abra http://localhost:8000/#/design.

## Arquivos

- `tokens.css`: cores, letras e medidas. É o único lugar com cores escritas
  direto; só o fundo branco das fotos enviadas e o `theme-color` do HTML ficam
  fora, porque não aceitam variáveis.
- `components.css`: base da página e classes dos componentes. Importa os tokens.
- `fonts/`: Young Serif e Alegreya Sans, com a licença (SIL OFL 1.1) de cada uma.
- `check-contrast.mjs`: confere o contraste das combinações de cor.

Os componentes React (`Button`, `Notice`, `Tag`, `Masthead`, `Field`, `Dialog`)
ficam em `frontend/src/shared/ui.tsx`. O `courier-app` usa as classes direto.

## Regras

- **Cores**: use os nomes de função (`--color-danger`), não os da paleta
  (`--pomodoro-600`). Trigo é o que espera resposta; vermelho, erro ou ação sem
  volta; oliva, o que deu certo. A cor nunca informa sozinha.
- **Letras**: Young Serif só em títulos e no nome do restaurante. Todo o resto
  em Alegreya Sans, inclusive preços.
- **Botões**: uma ação principal por grupo. O texto diz o que acontece.
- **Gelosia**: a faixa de tijolos é a assinatura do tema. Uma por tela, abaixo do
  cabeçalho, nunca atrás de texto. A treliça clara (`--lattice`) ocupa o lugar da
  foto que falta.
- **Toque**: nenhum botão ou campo com menos de 44 px de altura.

## Mudar uma cor

Altere `tokens.css` e, na raiz do repositório, rode:

```bash
node design-system/check-contrast.mjs
```

Se criar uma combinação nova de texto e fundo, acrescente-a à lista do arquivo.
A faixa de gelosia repete as cores dentro de um SVG, que não lê variáveis: mude-a
junto com `--tijolo-600`, `--tijolo-300` e `--persiana-900`. O mesmo vale para o
`theme-color` dos dois `index.html`, que segue `--persiana-900`.
