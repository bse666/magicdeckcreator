import { describe, expect, it } from 'vitest'
import {
  canPay,
  goldfish,
  handAfterMulligan,
  handProblem,
  isLand,
  keepable,
  library,
  openingHands,
  pips,
  seeded,
  shuffle,
} from './goldfish'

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
    const land = { name: 'L', mana_value: 0, land: true, pips: [], produces: [] }
    const spell = { name: 'S', mana_value: 2, land: false, pips: [], produces: [] }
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

  describe('opening hands', () => {
    const forest = { name: 'Forest', mana_value: 0, land: true, pips: [], produces: ['G'] }
    const island = { name: 'Island', mana_value: 0, land: true, pips: [], produces: ['U'] }
    const bear = { name: 'Bear', mana_value: 2, land: false, pips: ['G'], produces: [] }
    const ogre = { name: 'Ogre', mana_value: 3, land: false, pips: ['G', 'G'], produces: [] }
    const titan = { name: 'Titan', mana_value: 6, land: false, pips: ['G'], produces: [] }

    it('reads colored pips and pays them with matching lands', () => {
      expect(pips('{2}{G}{G}')).toEqual(['G', 'G'])
      expect(pips('{W/U}{B/P}{R}')).toEqual(['R'])
      expect(canPay(bear, [forest, island])).toBe(true)
      expect(canPay(ogre, [forest, island, island])).toBe(false)
      expect(canPay(ogre, [forest, forest, island])).toBe(true)
    })

    it('names why a hand is not playable', () => {
      expect(handProblem([forest, island, bear, bear, ogre, titan, titan])).toBeNull()
      expect(handProblem([forest, bear, bear, bear, ogre, titan, titan])).toBe('fewLands')
      expect(handProblem([forest, forest, forest, forest, forest, forest, bear])).toBe('manyLands')
      expect(handProblem([island, island, bear, bear, ogre, titan, titan])).toBe('colors')
      expect(handProblem([forest, forest, titan, titan, titan, titan, titan])).toBe('nothingEarly')
    })

    it('finds color problems in a two-color deck with a weak mana base', () => {
      const cards = library([
        {
          name: 'Island',
          quantity: 20,
          mana_value: 0,
          type_line: 'Basic Land — Island',
          produces: ['U'],
        },
        {
          name: 'Forest',
          quantity: 4,
          mana_value: 0,
          type_line: 'Basic Land — Forest',
          produces: ['G'],
        },
        {
          name: 'Bear',
          quantity: 36,
          mana_value: 2,
          type_line: 'Creature — Bear',
          mana_cost: '{1}{G}',
        },
      ])
      const stats = openingHands(cards, 3000, seeded(7))
      expect(stats.problems.colors).toBeGreaterThan(0.3)
      expect(stats.withMulligan).toBeGreaterThanOrEqual(stats.playable)
      const good = openingHands(
        library([
          {
            name: 'Forest',
            quantity: 24,
            mana_value: 0,
            type_line: 'Basic Land — Forest',
            produces: ['G'],
          },
          {
            name: 'Bear',
            quantity: 36,
            mana_value: 2,
            type_line: 'Creature — Bear',
            mana_cost: '{1}{G}',
          },
        ]),
        3000,
        seeded(7),
      )
      expect(good.problems.colors).toBe(0)
      expect(good.playable).toBeGreaterThan(0.75)
    })
  })
})
