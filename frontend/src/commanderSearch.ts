import { type Tag } from './api'

export const COLORS = ['W', 'U', 'B', 'R', 'G'] as const
export const COLOR_MATCHES = ['exact', 'within', 'including'] as const
export const CARD_TYPES = ['Creature', 'Artifact', 'Enchantment', 'Planeswalker'] as const
export const RANGES = ['mana_value', 'power', 'toughness'] as const

export type ColorMatch = (typeof COLOR_MATCHES)[number]
export type RangeName = (typeof RANGES)[number]
// What the player typed: numbers stay text so a field can be empty.
export type RangeText = { min: string; max: string }

export interface CommanderSearch {
  name: string
  // Chosen colors, or ['C'] for colorless; empty means any.
  colors: string[]
  colorMatch: ColorMatch
  tags: Tag[]
  cardType: string
  text: string
  ranges: Record<RangeName, RangeText>
}

const ANY: RangeText = { min: '', max: '' }

export const EMPTY_SEARCH: CommanderSearch = {
  name: '',
  colors: [],
  colorMatch: 'exact',
  tags: [],
  cardType: '',
  text: '',
  ranges: { mana_value: ANY, power: ANY, toughness: ANY },
}

/** Turn a color on or off; colorless and colors exclude each other. */
export function toggleColor(colors: string[], color: string): string[] {
  if (colors.includes(color)) return colors.filter((c) => c !== color)
  if (color === 'C') return ['C']
  return [...colors.filter((c) => c !== 'C'), color]
}

/** Query parameters for GET /api/commanders. */
export function searchParams(search: CommanderSearch): URLSearchParams {
  const params = new URLSearchParams()
  if (search.name.trim()) params.set('q', search.name.trim())
  if (search.colors.length > 0) {
    params.set('colors', search.colors.join(''))
    if (search.colorMatch !== 'exact' && !search.colors.includes('C')) {
      params.set('color_match', search.colorMatch)
    }
  }
  for (const tag of search.tags) params.append('tag', `${tag.kind}:${tag.value}`)
  if (search.cardType) params.set('card_type', search.cardType)
  if (search.text.trim()) params.set('text', search.text.trim())
  for (const name of RANGES) {
    for (const bound of ['min', 'max'] as const) {
      const value = search.ranges[name][bound].trim()
      const number = Number(value)
      if (value && number >= 0 && number <= 99) params.set(`${name}_${bound}`, String(number))
    }
  }
  return params
}

/** Whether anything but the name limits the search. */
export function hasFilters(search: CommanderSearch): boolean {
  return searchParams({ ...search, name: '' }).size > 0
}
