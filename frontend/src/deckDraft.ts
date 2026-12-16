// Unsaved changes to a deck while it is edited by hand.

export type Board = 'main' | 'side' | 'commander'

export interface DraftCard {
  name: string
  quantity: number
  board: Board
  mana_cost: string | null
  mana_value: number | null
  type_line: string | null
  scryfall_oracle_id: string | null
  produces?: string[]
  // Copies the deck's collection holds (null without a collection).
  owned?: number | null
}

export const MAX_QUANTITY = 250

export function isBasicLand(card: Pick<DraftCard, 'type_line'>): boolean {
  return /^Basic (Snow )?Land/.test(card.type_line ?? '')
}

export function isLand(card: Pick<DraftCard, 'type_line'>): boolean {
  return /\bLand\b/.test((card.type_line ?? '').split(' // ')[0])
}

function same(card: DraftCard, name: string, board: Board): boolean {
  return card.name === name && card.board === board
}

/** Set the copies of a card; zero removes it. */
export function setQuantity(
  cards: DraftCard[],
  name: string,
  board: Board,
  quantity: number,
): DraftCard[] {
  const clamped = Math.min(Math.max(Math.round(quantity), 0), MAX_QUANTITY)
  if (clamped === 0) return cards.filter((c) => !same(c, name, board))
  return cards.map((c) => (same(c, name, board) ? { ...c, quantity: clamped } : c))
}

/** Add copies of a card (a new entry at the end, or more copies of an existing one). */
export function addCard(cards: DraftCard[], card: DraftCard): DraftCard[] {
  const existing = cards.find((c) => same(c, card.name, card.board))
  if (existing) return setQuantity(cards, card.name, card.board, existing.quantity + card.quantity)
  return [...cards, card]
}

/** Replace a card with another one, keeping its place, count and board. */
export function swapCard(
  cards: DraftCard[],
  name: string,
  board: Board,
  replacement: Omit<DraftCard, 'quantity' | 'board'>,
): DraftCard[] {
  const old = cards.find((c) => same(c, name, board))
  if (!old) return cards
  const merged = cards.find((c) => same(c, replacement.name, board))
  if (merged) {
    // The replacement is already in the deck: add the copies to it.
    return setQuantity(
      cards.filter((c) => !same(c, name, board)),
      replacement.name,
      board,
      merged.quantity + old.quantity,
    )
  }
  return cards.map((c) => (same(c, name, board) ? { ...replacement, quantity: c.quantity, board } : c))
}

/** Move a card between main deck and sideboard. */
export function moveCard(cards: DraftCard[], name: string, from: Board, to: Board): DraftCard[] {
  const card = cards.find((c) => same(c, name, from))
  if (!card || from === to) return cards
  return addCard(
    cards.filter((c) => !same(c, name, from)),
    { ...card, board: to },
  )
}

export interface DraftCounts {
  main: number
  side: number
  commander: number
  lands: number
  // Copies that the deck's collection lacks.
  missing: number
}

export function countCards(cards: DraftCard[]): DraftCounts {
  const counts: DraftCounts = { main: 0, side: 0, commander: 0, lands: 0, missing: 0 }
  for (const card of cards) {
    counts[card.board] += card.quantity
    if (card.board === 'main' && isLand(card)) counts.lands += card.quantity
    if (card.owned != null && !isBasicLand(card))
      counts.missing += Math.max(card.quantity - card.owned, 0)
  }
  return counts
}

function key(cards: DraftCard[]): string {
  return cards
    .map((c) => `${c.board}|${c.name}|${c.quantity}`)
    .sort()
    .join('\n')
}

/** Whether two card lists hold the same cards (order does not matter). */
export function sameCards(a: DraftCard[], b: DraftCard[]): boolean {
  return key(a) === key(b)
}

/** Copies of a card the collection lacks (0 without a collection and for basic lands). */
export function missingCopies(card: DraftCard): number {
  if (card.owned == null || isBasicLand(card)) return 0
  return Math.max(card.quantity - card.owned, 0)
}
