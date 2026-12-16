import { describe, expect, it } from 'vitest'
import {
  type DraftCard,
  addCard,
  countCards,
  missingCopies,
  moveCard,
  sameCards,
  setQuantity,
  swapCard,
} from './deckDraft'

function card(name: string, quantity: number, extra: Partial<DraftCard> = {}): DraftCard {
  return {
    name,
    quantity,
    board: 'main',
    mana_cost: '{R}',
    mana_value: 1,
    type_line: 'Instant',
    scryfall_oracle_id: null,
    ...extra,
  }
}

const MOUNTAIN = card('Mountain', 20, { type_line: 'Basic Land — Mountain', mana_cost: null })

describe('deck draft', () => {
  it('changes counts and removes cards at zero', () => {
    const cards = [card('Shock', 4), MOUNTAIN]
    expect(setQuantity(cards, 'Shock', 'main', 2)[0].quantity).toBe(2)
    expect(setQuantity(cards, 'Shock', 'main', 0).map((c) => c.name)).toEqual(['Mountain'])
    expect(setQuantity(cards, 'Shock', 'main', -3)).toHaveLength(1)
  })

  it('adds new cards and more copies of existing ones', () => {
    const cards = addCard([card('Shock', 2)], card('Shock', 1))
    expect(cards).toEqual([card('Shock', 3)])
    expect(addCard(cards, card('Bolt', 1)).map((c) => c.name)).toEqual(['Shock', 'Bolt'])
  })

  it('swaps a card in place and merges with an existing entry', () => {
    const cards = [card('Shock', 4), card('Bolt', 2), MOUNTAIN]
    const swapped = swapCard(cards, 'Shock', 'main', { ...card('Burst', 1) })
    expect(swapped.map((c) => [c.name, c.quantity])).toEqual([
      ['Burst', 4],
      ['Bolt', 2],
      ['Mountain', 20],
    ])
    const merged = swapCard(cards, 'Shock', 'main', card('Bolt', 1))
    expect(merged.map((c) => [c.name, c.quantity])).toEqual([
      ['Bolt', 6],
      ['Mountain', 20],
    ])
  })

  it('moves cards to the sideboard', () => {
    const moved = moveCard([card('Shock', 4), card('Shock', 1, { board: 'side' })], 'Shock', 'main', 'side')
    expect(moved).toEqual([card('Shock', 5, { board: 'side' })])
  })

  it('counts boards, lands and missing copies', () => {
    const cards = [
      card('Shock', 4, { owned: 1 }),
      card('Bolt', 2, { board: 'side', owned: 0 }),
      { ...MOUNTAIN, owned: 0 },
    ]
    expect(countCards(cards)).toEqual({ main: 24, side: 2, commander: 0, lands: 20, missing: 5 })
    expect(missingCopies(cards[0])).toBe(3)
    expect(missingCopies(cards[2])).toBe(0)
  })

  it('compares card lists regardless of order', () => {
    expect(sameCards([card('A', 1), card('B', 2)], [card('B', 2), card('A', 1)])).toBe(true)
    expect(sameCards([card('A', 1)], [card('A', 2)])).toBe(false)
  })
})
