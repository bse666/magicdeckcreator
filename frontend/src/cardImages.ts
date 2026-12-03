import i18n from 'i18next'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getJson } from './api'

export interface CardImages {
  small: string | null
  normal: string | null
  back: string | null
  scryfall_uri: string | null
  usd: string | null
  eur: string | null
  tix: string | null
  // The printed name in the UI language, if it is not English.
  local_name?: string | null
}

// Names requested within a short window are fetched together; results are cached per
// UI language (keys are "<language>|<name>").
const cache = new Map<string, CardImages | null>()
const waiting = new Map<string, ((images: CardImages | null) => void)[]>()
let timer: number | undefined
const BATCH = 100

function language(): string {
  return (i18n.resolvedLanguage ?? i18n.language ?? 'en').split('-')[0]
}

async function flush() {
  timer = undefined
  const keys = [...waiting.keys()]
  const byLanguage = new Map<string, string[]>()
  for (const key of keys) {
    const [lang, ...rest] = key.split('|')
    byLanguage.set(lang, [...(byLanguage.get(lang) ?? []), rest.join('|')])
  }
  for (const [lang, names] of byLanguage) {
    for (let start = 0; start < names.length; start += BATCH) {
      const chunk = names.slice(start, start + BATCH)
      const query = chunk.map((n) => `names=${encodeURIComponent(n)}`).join('&')
      const extra = lang === 'en' ? '' : `&lang=${encodeURIComponent(lang)}`
      let found: Record<string, CardImages> = {}
      try {
        found = await getJson<Record<string, CardImages>>(`/api/cards/images?${query}${extra}`)
      } catch {
        // Images are optional; show names only.
      }
      for (const name of chunk) {
        const key = `${lang}|${name}`
        const images = found[name] ?? null
        cache.set(key, images)
        for (const resolve of waiting.get(key) ?? []) resolve(images)
        waiting.delete(key)
      }
    }
  }
}

export function requestImages(name: string): Promise<CardImages | null> {
  const key = `${language()}|${name}`
  if (cache.has(key)) return Promise.resolve(cache.get(key) ?? null)
  return new Promise((resolve) => {
    waiting.set(key, [...(waiting.get(key) ?? []), resolve])
    timer ??= window.setTimeout(() => void flush(), 30)
  })
}

/** Images and prices for several cards, keyed by name (missing until loaded). */
export function useCardImages(names: string[]): Map<string, CardImages | null> {
  const { i18n: current } = useTranslation()
  const key = `${current.resolvedLanguage ?? current.language}\n${names.join('\n')}`
  const [images, setImages] = useState(new Map<string, CardImages | null>())
  useEffect(() => {
    let current = true
    const list = key.split('\n').slice(1).filter(Boolean)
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
