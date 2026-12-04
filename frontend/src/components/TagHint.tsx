import { type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { type Tag } from '../api'
import { useFloating } from '../floating'
import { useTagDescription, useTagInfo } from '../tagHint'
import { ColorSymbols } from './ManaSymbols'

/** What a theme, card type or keyword is, for the floating box. */
export function TagHintContent({ tag, label }: { tag: Tag; label: string }) {
  const { t } = useTranslation()
  const info = useTagInfo(tag)
  const description = useTagDescription(tag)
  const kindLine =
    info && tag.kind !== 'type' ? t(`themes.hint.${tag.kind}`, { count: info.card_count }) : null
  const colors = info?.colors.map((c) => t(`themes.colorNames.${c}`)).join(', ')
  return (
    <span className="tag-hint">
      <strong>
        {label} · {t(`themes.kinds.${tag.kind}`)}
      </strong>
      {description && <span>{description}</span>}
      {info === undefined && <span className="hint">{t('themes.hint.loading')}</span>}
      {kindLine && <span className="hint">{kindLine}</span>}
      {info && info.card_count > 0 && (
        <span className="hint">
          {colors ? t('themes.hint.colors', { colors }) : t('themes.hint.colorless')}{' '}
          <ColorSymbols colors={info.colors} />
        </span>
      )}
      {info && info.examples.length > 0 && (
        <span className="hint">
          {t('themes.hint.examples', { cards: info.examples.join(', ') })}
        </span>
      )}
    </span>
  )
}

/** Wraps children in an element that explains `tag` on hover or focus. */
export default function TagHint({
  tag,
  label,
  children,
}: {
  tag: Tag
  label: string
  children: ReactNode
}) {
  const hint = useFloating(() => <TagHintContent tag={tag} label={label} />)
  return <span {...hint}>{children}</span>
}
