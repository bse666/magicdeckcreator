/**
 * Sample hands and goldfish games: play a deck alone to see how its mana works.
 *
 * A goldfish game plays one land per turn when it can and then casts the most
 * expensive spells it can afford with all its lands (colors are ignored).
 */

export interface SimCard {
  name: string
  mana_value: number
  land: boolean
}

export interface DeckEntry {
  name: string
  quantity: number
  mana_value: number | null
  type_line: string | null
}

export type Random = () => number

export const HAND_SIZE = 7
export const TURNS = 8

/** Whether a card is played as a land (front face is a land, as for modal lands). */
export function isLand(typeLine: string | null): boolean {
  const front = (typeLine ?? '').split(' // ')[0]
  return front.includes('Land') && !front.includes('Creature')
}

export function library(entries: DeckEntry[]): SimCard[] {
  return entries.flatMap((e) =>
    Array.from({ length: e.quantity }, () => ({
      name: e.name,
      mana_value: e.mana_value ?? 0,
      land: isLand(e.type_line),
    })),
  )
}

export function shuffle<T>(cards: T[], random: Random = Math.random): T[] {
  const copy = [...cards]
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1))
    ;[copy[i], copy[j]] = [copy[j], copy[i]]
  }
  return copy
}

/**
 * The cards in hand for a London mulligan: the top seven of `order`, minus the
 * positions put on the bottom, plus the cards drawn after them. Each entry keeps
 * its position in `order` so it can be chosen for the bottom.
 */
export function handAfterMulligan<T>(
  order: T[],
  drawn: number,
  bottom: number[],
): { card: T; position: number }[] {
  return order
    .slice(0, Math.min(drawn, order.length))
    .map((card, position) => ({ card, position }))
    .filter(({ position }) => !bottom.includes(position))
}

/** A seeded random number generator (mulberry32), for repeatable simulations. */
export function seeded(seed: number): Random {
  let state = seed >>> 0
  return () => {
    state = (state + 0x6d2b79f5) >>> 0
    let t = state
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Opening hands with two to five lands and at least one spell are usually kept. */
export function keepable(hand: SimCard[]): boolean {
  const lands = hand.filter((c) => c.land).length
  return lands >= 2 && lands <= 5 && hand.length - lands >= 1
}

export interface TurnStats {
  turn: number
  // Share of games with at least `turn` lands on the battlefield.
  onCurve: number
  lands: number
  manaUsed: number
  manaAvailable: number
  spellsCast: number
}

export interface GoldfishStats {
  games: number
  keepRate: number
  averageLandsInHand: number
  turns: TurnStats[]
}

/** Play `games` goldfish games on the play (no draw on turn 1) without mulligans. */
export function goldfish(
  cards: SimCard[],
  games = 1000,
  random: Random = Math.random,
  turns = TURNS,
): GoldfishStats {
  const sums = Array.from({ length: turns }, () => ({
    onCurve: 0,
    lands: 0,
    manaUsed: 0,
    spellsCast: 0,
  }))
  let kept = 0
  let landsInHand = 0
  for (let game = 0; game < games; game++) {
    const order = shuffle(cards, random)
    const hand = order.slice(0, HAND_SIZE)
    let next = HAND_SIZE
    if (keepable(hand)) kept++
    landsInHand += hand.filter((c) => c.land).length
    let lands = 0
    for (let turn = 1; turn <= turns; turn++) {
      if (turn > 1 && next < order.length) hand.push(order[next++])
      const land = hand.findIndex((c) => c.land)
      if (land >= 0) {
        hand.splice(land, 1)
        lands++
      }
      let mana = lands
      // Cast the most expensive affordable spells first.
      const spells = hand
        .map((c, i) => ({ c, i }))
        .filter(({ c }) => !c.land)
        .sort((a, b) => b.c.mana_value - a.c.mana_value)
      const cast: number[] = []
      for (const { c, i } of spells) {
        if (c.mana_value <= mana) {
          mana -= c.mana_value
          cast.push(i)
        }
      }
      for (const i of cast.sort((a, b) => b - a)) hand.splice(i, 1)
      const s = sums[turn - 1]
      s.onCurve += lands >= turn ? 1 : 0
      s.lands += lands
      s.manaUsed += lands - mana
      s.spellsCast += cast.length
    }
  }
  const n = Math.max(games, 1)
  return {
    games,
    keepRate: kept / n,
    averageLandsInHand: landsInHand / n,
    turns: sums.map((s, i) => ({
      turn: i + 1,
      onCurve: s.onCurve / n,
      lands: s.lands / n,
      manaUsed: s.manaUsed / n,
      manaAvailable: s.lands / n,
      spellsCast: s.spellsCast / n,
    })),
  }
}
