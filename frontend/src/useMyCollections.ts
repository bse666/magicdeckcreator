import { useEffect, useState } from 'react'
import { type CollectionSummary, getJson } from './api'
import { loadMyCollections } from './myCollections'

/** Summaries of the collections this browser imported (and of an extra one from a link). */
export function useMyCollections(extra?: string | null): CollectionSummary[] | null {
  const [ids] = useState(() => {
    const stored = loadMyCollections().map((c) => c.id)
    return extra && !stored.includes(extra) ? [...stored, extra] : stored
  })
  const [found, setFound] = useState<CollectionSummary[] | null>(ids.length === 0 ? [] : null)
  useEffect(() => {
    if (ids.length === 0) return
    const query = ids.map((id) => `ids=${encodeURIComponent(id)}`).join('&')
    getJson<CollectionSummary[]>(`/api/collections?${query}`)
      .then(setFound)
      .catch(() => setFound([]))
  }, [ids])
  return found
}
