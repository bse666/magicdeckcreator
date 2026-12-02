import { ApiError, type DeckCreated, sendJson } from './api'
import { loadActiveGame, setActiveGame } from './activeGame'
import { rememberDeck } from './myDecks'

const GAME_ERRORS = new Set(['not_game_member', 'game_not_found'])

/** Create a deck (inside the active game, if any) and remember its edit token. */
export async function createDeck(body: Record<string, unknown>): Promise<DeckCreated> {
  const game = loadActiveGame()
  let created: DeckCreated
  try {
    created = await sendJson<DeckCreated>('/api/decks', 'POST', {
      ...body,
      game_code: game?.code ?? null,
    })
  } catch (error) {
    const code =
      error instanceof ApiError && error.detail && typeof error.detail === 'object'
        ? (error.detail as { code?: string }).code
        : undefined
    if (!game || !code || !GAME_ERRORS.has(code)) throw error
    // The game expired or this browser left it: save the deck on its own.
    setActiveGame(null)
    created = await sendJson<DeckCreated>('/api/decks', 'POST', body)
  }
  rememberDeck(created.id, created.edit_token)
  return created
}
