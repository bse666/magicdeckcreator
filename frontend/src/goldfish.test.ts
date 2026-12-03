import { describe, expect, it } from 'vitest'
import { goldfish, handAfterMulligan, isLand, keepable, library, seeded, shuffle } from './goldfish'

const deck = library([
  { name: 'Mountain', quantity: 24, mana_value: 0, type_line: 'Basic Land — Mountain' },
  { name: 'Bear', quantity: 20, mana_value: 2, type_line: 'Creature — Bear' },
  { name: 'Shock', quantity: 16, mana_value: 1, type_line: 'Instant' },
])

describe('goldfish', () => {
  it('reads lands from type lines, modal lands by their front face', () => {
    expect(isLand('Basic Land — Forest')).toBe(true)
    expect(isLand('Land // Sorcery')).toBe(true)
    expect(isLand('Sorcery // Land')).toBe(false)
    expect(isLand('Land Creature — Forest Dryad')).toBe(false)
    expect(deck).toHaveLength(60)
  })

  it('shuffles repeatably with a seed and keeps every card', () => {
    const a = shuffle(deck, seeded(1))
    expect(shuffle(deck, seeded(1))).toEqual(a)
    expect(a.map((c) => c.name).sort()).toEqual(deck.map((c) => c.name).sort())
  })

  it('keeps hands with two to five lands and a spell', () => {
    const land = { name: 'L', mana_value: 0, land: true }
    const spell = { name: 'S', mana_value: 2, land: false }
    expect(keepable([land, land, spell, spell, spell, spell, spell])).toBe(true)
    expect(keepable([land, spell, spell, spell, spell, spell, spell])).toBe(false)
    expect(keepable(Array(7).fill(land))).toBe(false)
  })

  it('plays games with sensible statistics', () => {
    const stats = goldfish(deck, 2000, seeded(42))
    expect(stats.games).toBe(2000)
    // 24 of 60 lands: about 2.8 lands in the opening hand.
    expect(stats.averageLandsInHand).toBeGreaterThan(2.5)
    expect(stats.averageLandsInHand).toBeLessThan(3.1)
    expect(stats.keepRate).toBeGreaterThan(0.7)
    expect(stats.turns[0].onCurve).toBeGreaterThan(0.9)
    expect(stats.turns[3].onCurve).toBeLessThan(stats.turns[1].onCurve)
    for (const turn of stats.turns) {
      expect(turn.manaUsed).toBeLessThanOrEqual(turn.manaAvailable + 1e-9)
    }
    expect(goldfish(deck, 0).keepRate).toBe(0)
  })

  it('puts chosen cards on the bottom after a London mulligan', () => {
    const order = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i']
    const names = (drawn: number, bottom: number[]) =>
      handAfterMulligan(order, drawn, bottom).map(({ card }) => card)
    expect(names(7, [])).toHaveLength(7)
    expect(names(7, [1, 4])).toEqual(['a', 'c', 'd', 'f', 'g'])
    expect(names(8, [1, 4])).toEqual(['a', 'c', 'd', 'f', 'g', 'h'])
    expect(handAfterMulligan(order, 7, [2])[2].position).toBe(3)
  })
})
