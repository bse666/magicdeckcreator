import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  CARD_TYPES,
  COLORS,
  COLOR_MATCHES,
  type ColorMatch,
  type CommanderSearch,
  EMPTY_SEARCH,
  RANGES,
  type RangeName,
  hasFilters,
  toggleColor,
} from '../commanderSearch'
import { sameTag, useTagLabel } from '../tags'
import { ManaSymbol } from './ManaSymbols'
import TagHint from './TagHint'
import TagInput from './TagInput'

interface Props {
  search: CommanderSearch
  onChange: (changes: Partial<CommanderSearch>) => void
}

/** Properties a commander must have: themes, colors, text, type and numbers. */
export default function CommanderFilters({ search, onChange }: Props) {
  const { t } = useTranslation()
  const tagLabel = useTagLabel()
  // Open at first if the kept search uses one of the fields inside.
  const [moreOpen] = useState(() => hasFilters({ ...search, colors: EMPTY_SEARCH.colors, tags: [] }))

  function setRange(name: RangeName, bound: 'min' | 'max', value: string) {
    const range = { ...search.ranges[name], [bound]: value }
    onChange({ ranges: { ...search.ranges, [name]: range } })
  }

  const colorNames = [...COLORS, 'C'].map((color) => ({
    color,
    name: color === 'C' ? t('commander.colorless') : t(`themes.colorNames.${color}`),
  }))
  return (
    <div className="commander-filters">
      <p className="hint">{t('commander.filters.tagsHint')}</p>
      <TagInput
        tags={search.tags}
        onAdd={(tag) => onChange({ tags: [...search.tags, { kind: tag.kind, value: tag.value }] })}
      />
      {search.tags.length > 0 && (
        <ul className="chips" aria-label={t('themes.selected')}>
          {search.tags.map((tag) => (
            <li key={`${tag.kind}:${tag.value}`}>
              <TagHint tag={tag} label={tagLabel(tag)}>
                {tagLabel(tag)}
              </TagHint>
              <button
                type="button"
                aria-label={t('themes.remove', { tag: tagLabel(tag) })}
                onClick={() => onChange({ tags: search.tags.filter((o) => !sameTag(o, tag)) })}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <fieldset className="colors">
        <legend>{t('commander.filters.colors')}</legend>
        {colorNames.map(({ color, name }) => (
          <label key={color} className={`color color-${color}`}>
            <input
              type="checkbox"
              checked={search.colors.includes(color)}
              onChange={() => onChange({ colors: toggleColor(search.colors, color) })}
            />
            <ManaSymbol symbol={color} decorative />
            {name}
          </label>
        ))}
        {search.colors.length > 0 && !search.colors.includes('C') && (
          <select
            aria-label={t('commander.filters.colorMatch')}
            value={search.colorMatch}
            onChange={(e) => onChange({ colorMatch: e.target.value as ColorMatch })}
          >
            {COLOR_MATCHES.map((match) => (
              <option key={match} value={match}>
                {t(`commander.filters.colorMatches.${match}`)}
              </option>
            ))}
          </select>
        )}
      </fieldset>
      <details open={moreOpen}>
        <summary>{t('commander.filters.more')}</summary>
        <label className="commander-text">
          {t('commander.filters.text')}
          <input
            type="search"
            maxLength={200}
            placeholder={t('commander.filters.textPlaceholder')}
            value={search.text}
            onChange={(e) => onChange({ text: e.target.value })}
          />
          <span className="hint">{t('commander.filters.textHint')}</span>
        </label>
        <div className="commander-numbers">
          <label>
            {t('commander.filters.cardType')}
            <select value={search.cardType} onChange={(e) => onChange({ cardType: e.target.value })}>
              <option value="">{t('commander.filters.anyType')}</option>
              {CARD_TYPES.map((type) => (
                <option key={type} value={type}>
                  {t(`commander.filters.cardTypes.${type}`)}
                </option>
              ))}
            </select>
          </label>
          {RANGES.map((name) => (
            <fieldset key={name}>
              <legend>{t(`commander.filters.ranges.${name}`)}</legend>
              {(['min', 'max'] as const).map((bound) => (
                <input
                  key={bound}
                  type="number"
                  min={0}
                  max={99}
                  inputMode="numeric"
                  aria-label={t(`commander.filters.${bound}`, {
                    property: t(`commander.filters.ranges.${name}`),
                  })}
                  placeholder={t(`commander.filters.${bound}Short`)}
                  value={search.ranges[name][bound]}
                  onChange={(e) => setRange(name, bound, e.target.value)}
                />
              ))}
            </fieldset>
          ))}
        </div>
      </details>
    </div>
  )
}
