/** Rarity tiers that get their own color in the draft, in order from lowest to highest. */
export const RARITIES = ['common', 'uncommon', 'rare', 'mythic', 'special', 'bonus'] as const
export type Rarity = (typeof RARITIES)[number]

/** Maps a rarity from the card data to a known tier; unknown values count as common. */
export function rarityKey(rarity: string | null | undefined): Rarity {
  const value = (rarity ?? '').toLowerCase()
  return (RARITIES as readonly string[]).includes(value) ? (value as Rarity) : 'common'
}

/** The tiers present in a list of cards, in tier order (for a compact legend). */
export function raritiesIn(cards: { rarity: string | null | undefined }[]): Rarity[] {
  const present = new Set(cards.map((card) => rarityKey(card.rarity)))
  return RARITIES.filter((rarity) => present.has(rarity))
}
