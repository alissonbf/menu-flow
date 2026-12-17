// Confere o contraste das combinações usadas nas telas: node design-system/check-contrast.mjs
import { readFileSync } from 'node:fs'

const css = readFileSync(new URL('./tokens.css', import.meta.url), 'utf8')
const tokens = Object.fromEntries([...css.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2]]))

function color(name) {
  const value = tokens[name]
  if (!value) throw new Error(`Token inexistente: ${name}`)
  const reference = value.match(/^var\(--([\w-]+)\)$/)
  return reference ? color(reference[1]) : value
}

function luminance(hex) {
  const [r, g, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a, b) {
  const [dark, light] = [luminance(color(a)), luminance(color(b))].sort((x, y) => x - y)
  return (light + 0.05) / (dark + 0.05)
}

const TEXT = 4.5 // WCAG AA para texto
const SHAPE = 3 // contornos, foco e sinais

const pairs = [
  ['color-text', 'color-background', TEXT],
  ['color-text', 'color-surface', TEXT],
  ['color-text', 'color-attention-surface', TEXT],
  ['color-text-muted', 'color-background', TEXT],
  ['color-text-muted', 'color-surface', TEXT],
  ['color-link', 'color-background', TEXT],
  ['color-link', 'color-surface', TEXT],
  ['color-on-primary', 'color-primary', TEXT],
  ['color-on-primary', 'color-primary-strong', TEXT],
  ['color-on-primary', 'color-danger', TEXT],
  ['color-on-primary', 'color-on-danger-surface', TEXT],
  ['color-on-secondary', 'color-secondary', TEXT],
  ['color-on-secondary', 'color-line', TEXT],
  ['color-on-header', 'color-header', TEXT],
  ['color-on-header-muted', 'color-header', TEXT],
  ['color-on-attention', 'color-attention', TEXT],
  ['color-on-attention', 'color-attention-surface', TEXT],
  ['color-on-danger-surface', 'color-danger-surface', TEXT],
  ['color-on-success', 'color-success-surface', TEXT],
  ['color-control-line', 'color-surface', SHAPE],
  ['color-control-line', 'color-background', SHAPE],
  ['color-success', 'color-background', SHAPE],
  ['color-primary', 'color-background', SHAPE],
  ['color-focus', 'color-background', SHAPE],
  ['color-focus', 'color-surface', SHAPE],
  ['color-attention', 'color-header', SHAPE], // foco dentro do cabeçalho
]

let failed = false
for (const [front, back, minimum] of pairs) {
  const ratio = contrast(front, back)
  if (ratio < minimum) failed = true
  console.log(`${ratio >= minimum ? 'ok   ' : 'FALHA'} ${ratio.toFixed(1)} (mín. ${minimum}) ${front} / ${back}`)
}
process.exit(failed ? 1 : 0)
