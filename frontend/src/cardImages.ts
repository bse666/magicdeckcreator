import { useEffect, useState } from 'react'
import { getJson } from './api'

export interface CardImages {
  small: string | null
  normal: string | null
  back: string | null
  scryfall_uri: string | null
  usd: string | null
  eur: string | null
  tix: string | null
}

// Names requested within a short window are fetched together; results are cached.
const cache = new Map<string, CardImages | null>()
const waiting = new Map<string, ((images: CardImages | null) => void)[]>()
let timer: number | undefined
const BATCH = 100

async function flush() {
  timer = undefined
  const names = [...waiting.keys()]
  for (let start = 0; start < names.length; start += BATCH) {
    const chunk = names.slice(start, start + BATCH)
    const query = chunk.map((n) => `names=${encodeURIComponent(n)}`).join('&')
    let found: Record<string, CardImages> = {}
    try {
      found = await getJson<Record<string, CardImages>>(`/api/cards/images?${query}`)
    } catch {
      // Images are optional; show names only.
    }
    for (const name of chunk) {
      const images = found[name] ?? null
      cache.set(name, images)
      for (const resolve of waiting.get(name) ?? []) resolve(images)
      waiting.delete(name)
    }
  }
}

export function requestImages(name: string): Promise<CardImages | null> {
  if (cache.has(name)) return Promise.resolve(cache.get(name) ?? null)
  return new Promise((resolve) => {
    waiting.set(name, [...(waiting.get(name) ?? []), resolve])
    timer ??= window.setTimeout(() => void flush(), 30)
  })
}

/** Images and prices for several cards, keyed by name (missing until loaded). */
export function useCardImages(names: string[]): Map<string, CardImages | null> {
  const key = names.join('\n')
  const [images, setImages] = useState(new Map<string, CardImages | null>())
  useEffect(() => {
    let current = true
    const list = key ? key.split('\n') : []
    void Promise.all(list.map(async (n) => [n, await requestImages(n)] as const)).then(
      (entries) => {
        if (current) setImages(new Map(entries))
      },
    )
    return () => {
      current = false
    }
  }, [key])
  return images
}
