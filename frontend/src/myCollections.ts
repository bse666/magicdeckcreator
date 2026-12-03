// The browser remembers the collections it imported, with their secret edit tokens.
const KEY = 'mdc.myCollections'

export interface StoredCollection {
  id: string
  token: string
}

export function loadMyCollections(): StoredCollection[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(parsed) ? (parsed as StoredCollection[]) : []
  } catch {
    return []
  }
}

export function rememberCollection(id: string, token: string): void {
  const kept = loadMyCollections().filter((c) => c.id !== id)
  localStorage.setItem(KEY, JSON.stringify([{ id, token }, ...kept]))
}

export function forgetCollection(id: string): void {
  localStorage.setItem(KEY, JSON.stringify(loadMyCollections().filter((c) => c.id !== id)))
}

export function collectionToken(id: string): string | null {
  return loadMyCollections().find((c) => c.id === id)?.token ?? null
}
