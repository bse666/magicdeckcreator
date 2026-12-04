import type { TFunction } from 'i18next'
import { MANA_SYMBOLS } from './manaSymbolList'

export type ManaPart = string | { symbol: string }

const TOKEN = /\{([^{}]+)\}/g
const COLORS = new Set(['W', 'U', 'B', 'R', 'G', 'C'])

/**
 * Splits text such as "{2}{W/U}: Draw a card." into plain text and the mana
 * symbols that have an SVG. Unknown tokens stay as text.
 */
export function splitMana(text: string): ManaPart[] {
  const parts: ManaPart[] = []
  let last = 0
  for (const match of text.matchAll(TOKEN)) {
    const symbol = match[1].toUpperCase()
    if (!MANA_SYMBOLS.has(symbol)) continue
    if (match.index > last) parts.push(text.slice(last, match.index))
    parts.push({ symbol })
    last = match.index + match[0].length
  }
  if (last < text.length) parts.push(text.slice(last))
  return parts
}

/** The SVG file name of a symbol: "W/U/P" -> "WUP". */
export function symbolFile(symbol: string): string {
  if (symbol === '½') return 'half'
  if (symbol === '∞') return 'infinity'
  return symbol.replaceAll('/', '')
}

/** A spoken name for a mana symbol, e.g. "white mana or blue mana". */
export function symbolLabel(t: TFunction, symbol: string): string {
  const color = (c: string) => t(`symbols.colors.${c}`)
  if (/^\d+$/.test(symbol)) return t('symbols.generic', { count: Number(symbol) })
  if (COLORS.has(symbol)) return color(symbol)
  if ('XYZ'.includes(symbol) && symbol.length === 1) return t('symbols.variable', { name: symbol })
  if (symbol === '½') return t('symbols.special.half')
  if (symbol === '∞') return t('symbols.special.infinity')
  const parts = symbol.split('/')
  if (parts.length === 1) return t(`symbols.special.${symbol}`, { defaultValue: symbol })
  if (parts.length === 3)
    return t('symbols.phyrexianHybrid', { a: color(parts[0]), b: color(parts[1]) })
  const [a, b] = parts
  if (b === 'P') return t('symbols.phyrexian', { color: color(a) })
  if (a === '2') return t('symbols.twobrid', { color: color(b) })
  return t('symbols.hybrid', { a: color(a), b: color(b) })
}
