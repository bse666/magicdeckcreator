// The open game this browser currently builds decks for (decks saved are added to it).
const KEY = 'mdc.activeGame'

export interface ActiveGame {
  code: string
  name: string
}

export function loadActiveGame(): ActiveGame | null {
  try {
    const parsed = JSON.parse(localStorage.getItem(KEY) ?? 'null') as ActiveGame | null
    return parsed && typeof parsed.code === 'string' ? parsed : null
  } catch {
    return null
  }
}

export function setActiveGame(game: ActiveGame | null): void {
  if (game) localStorage.setItem(KEY, JSON.stringify(game))
  else localStorage.removeItem(KEY)
}
