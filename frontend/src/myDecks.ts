// The browser remembers the decks it created, with their secret edit tokens.
const KEY = "mdc.myDecks";

export interface StoredDeck {
  id: string;
  token: string;
}

export function loadMyDecks(): StoredDeck[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(parsed) ? (parsed as StoredDeck[]) : [];
  } catch {
    return [];
  }
}

export function rememberDeck(id: string, token: string): void {
  const decks = loadMyDecks().filter((d) => d.id !== id);
  localStorage.setItem(KEY, JSON.stringify([{ id, token }, ...decks]));
}

export function forgetDeck(id: string): void {
  localStorage.setItem(
    KEY,
    JSON.stringify(loadMyDecks().filter((d) => d.id !== id)),
  );
}

export function tokenFor(id: string): string | null {
  return loadMyDecks().find((d) => d.id === id)?.token ?? null;
}

/** Read an edit token from a link like /decks/<id>#edit=<token>. */
export function tokenFromHash(hash: string): string | null {
  const match = /(?:^#|&)edit=([^&]+)/.exec(hash);
  return match ? decodeURIComponent(match[1]) : null;
}
