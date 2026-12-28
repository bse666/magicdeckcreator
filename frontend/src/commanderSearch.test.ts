import { describe, expect, it } from 'vitest'
import { EMPTY_SEARCH, hasFilters, searchParams, toggleColor } from './commanderSearch'

describe('searchParams', () => {
  it('is empty without a search', () => {
    expect(searchParams(EMPTY_SEARCH).toString()).toBe('')
    expect(hasFilters(EMPTY_SEARCH)).toBe(false)
    expect(hasFilters({ ...EMPTY_SEARCH, name: 'Krenko', text: ' ' })).toBe(false)
  })

  it('sends every property that is set', () => {
    const search = {
      ...EMPTY_SEARCH,
      name: ' boss ',
      colors: ['U', 'R'],
      colorMatch: 'within' as const,
      tags: [
        { kind: 'type' as const, value: 'Goblin' },
        { kind: 'theme' as const, value: 'tokens' },
      ],
      cardType: 'Artifact',
      text: '"draw a card"',
      ranges: {
        mana_value: { min: '', max: '4' },
        power: { min: '0', max: '' },
        toughness: { min: 'x', max: '500' },
      },
    }
    const params = searchParams(search)
    expect(params.getAll('tag')).toEqual(['type:Goblin', 'theme:tokens'])
    params.delete('tag')
    expect(Object.fromEntries(params)).toEqual({
      q: 'boss',
      colors: 'UR',
      color_match: 'within',
      card_type: 'Artifact',
      text: '"draw a card"',
      mana_value_max: '4',
      power_min: '0',
    })
    expect(hasFilters(search)).toBe(true)
  })

  it('looks for exactly colorless commanders', () => {
    const search = { ...EMPTY_SEARCH, colors: ['C'], colorMatch: 'including' as const }
    expect(searchParams(search).toString()).toBe('colors=C')
  })
})

describe('toggleColor', () => {
  it('keeps colorless and colors apart', () => {
    expect(toggleColor(['U'], 'R')).toEqual(['U', 'R'])
    expect(toggleColor(['U', 'R'], 'U')).toEqual(['R'])
    expect(toggleColor(['U', 'R'], 'C')).toEqual(['C'])
    expect(toggleColor(['C'], 'G')).toEqual(['G'])
  })
})
