import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type Tag, type TagInfo, getJson } from './api'

const infos = new Map<string, Promise<TagInfo | null>>()

function loadInfo(tag: Tag): Promise<TagInfo | null> {
  const key = `${tag.kind}:${tag.value}`
  let found = infos.get(key)
  if (!found) {
    const query = new URLSearchParams({ kind: tag.kind, value: tag.value })
    found = getJson<TagInfo>(`/api/themes/info?${query}`).catch(() => null)
    infos.set(key, found)
  }
  return found
}

export function useTagInfo(tag: Tag): TagInfo | null | undefined {
  const key = `${tag.kind}:${tag.value}`
  const [state, setState] = useState<{ key: string; info: TagInfo | null }>()
  const { kind, value } = tag
  useEffect(() => {
    let current = true
    void loadInfo({ kind, value }).then(
      (info) => current && setState({ key: `${kind}:${value}`, info }),
    )
    return () => {
      current = false
    }
  }, [kind, value])
  return state?.key === key ? state.info : undefined
}

/** One sentence on what a theme, card type or keyword is. */
export function useTagDescription(tag: Tag): string | null {
  const { t } = useTranslation()
  const info = useTagInfo(tag)
  if (tag.kind === 'theme')
    return t(`themes.descriptions.${tag.value}`, { defaultValue: '' }) || null
  if (tag.kind === 'keyword') {
    const curated = t(`themes.keywordInfo.${tag.value}`, { defaultValue: '' })
    return curated || info?.reminder || null
  }
  if (!info) return null
  return t(info.creature_share >= 0.5 ? 'themes.hint.creatureType' : 'themes.hint.otherType', {
    count: info.card_count,
  })
}
