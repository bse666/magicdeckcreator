import { type KeyboardEvent, useEffect, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type Suggestion, type Tag, getJson } from '../api'
import { useFloating } from '../floating'
import { useTagDescription } from '../tagHint'
import { MAX_TAGS, sameTag, useTagLabel } from '../tags'
import { TagHintContent } from './TagHint'

const MIN_QUERY = 2

function SuggestionOption({
  suggestion,
  id,
  selected,
  onChoose,
}: {
  suggestion: Suggestion
  id: string
  selected: boolean
  onChoose: () => void
}) {
  const { t } = useTranslation()
  const label = useTagLabel()
  const hint = useFloating(() => <TagHintContent tag={suggestion} label={label(suggestion)} />)
  return (
    <li
      id={id}
      role="option"
      aria-selected={selected}
      {...hint}
      onMouseDown={(event) => {
        event.preventDefault()
        onChoose()
      }}
    >
      <span>{label(suggestion)}</span>{' '}
      <span className="hint">
        {t(`themes.kinds.${suggestion.kind}`)}
        {suggestion.card_count !== null &&
          ` · ${t('themes.cardCount', { count: suggestion.card_count })}`}
      </span>
    </li>
  )
}

/** The description of the option chosen with the arrow keys, below the list. */
function ActiveDescription({ tag }: { tag: Tag }) {
  const description = useTagDescription(tag)
  return description ? <p className="hint suggestion-description">{description}</p> : null
}

interface TagInputProps {
  tags: Tag[]
  onAdd: (tag: Suggestion) => void
}

/** A search field with typo-tolerant suggestions for themes, card types and keywords. */
export default function TagInput({ tags, onAdd }: TagInputProps) {
  const { t } = useTranslation()
  const listId = useId()
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<{
    query: string
    items: Suggestion[]
  }>({
    query: '',
    items: [],
  })
  const [active, setActive] = useState(0)

  const term = query.trim()
  useEffect(() => {
    if (term.length < MIN_QUERY) return
    const timer = window.setTimeout(() => {
      getJson<Suggestion[]>(`/api/themes/suggest?q=${encodeURIComponent(term)}&limit=8`)
        .then((items) => setResults({ query: term, items }))
        .catch(() => setResults({ query: term, items: [] }))
    }, 200)
    return () => window.clearTimeout(timer)
  }, [term])

  const open = term.length >= MIN_QUERY && results.query === term
  const options = open ? results.items.filter((s) => !tags.some((tag) => sameTag(tag, s))) : []
  const full = tags.length >= MAX_TAGS

  function choose(suggestion: Suggestion) {
    onAdd(suggestion)
    setQuery('')
    setActive(0)
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (options.length === 0) return
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive((active + 1) % options.length)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((active - 1 + options.length) % options.length)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      choose(options[Math.min(active, options.length - 1)])
    } else if (event.key === 'Escape') {
      setQuery('')
    }
  }

  return (
    <div className="tag-input">
      <input
        type="search"
        role="combobox"
        aria-label={t('themes.inputLabel')}
        aria-expanded={options.length > 0}
        aria-controls={listId}
        aria-activedescendant={options.length > 0 ? `${listId}-${active}` : undefined}
        placeholder={full ? t('themes.maxTags', { count: MAX_TAGS }) : t('themes.placeholder')}
        disabled={full}
        value={query}
        onChange={(event) => {
          setQuery(event.target.value)
          setActive(0)
        }}
        onKeyDown={onKeyDown}
      />
      {options.length > 0 && (
        <ul className="suggestions" role="listbox" id={listId}>
          {options.map((s, i) => (
            <SuggestionOption
              key={`${s.kind}:${s.value}`}
              suggestion={s}
              id={`${listId}-${i}`}
              selected={i === active}
              onChoose={() => choose(s)}
            />
          ))}
        </ul>
      )}
      {options.length > 0 && (
        <ActiveDescription tag={options[Math.min(active, options.length - 1)]} />
      )}
      {open && results.items.length === 0 && <p className="hint">{t('themes.noSuggestions')}</p>}
    </div>
  )
}
