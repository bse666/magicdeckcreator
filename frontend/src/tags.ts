import { useTranslation } from 'react-i18next'
import { type Tag } from './api'

export const MAX_TAGS = 5

export function sameTag(a: Tag, b: Tag) {
  return a.kind === b.kind && a.value === b.value
}

/** A function that gives a tag's name in the UI language. */
export function useTagLabel() {
  const { t } = useTranslation()
  return (tag: Tag & { label?: string }) =>
    tag.kind === 'theme'
      ? t(`themes.names.${tag.value}`, { defaultValue: tag.label ?? tag.value })
      : (tag.label ?? tag.value)
}
