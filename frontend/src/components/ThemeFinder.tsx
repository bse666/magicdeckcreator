import { type KeyboardEvent, useEffect, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import {
  type BuildResult,
  type Interpretation,
  type MatchResult,
  type RelatedTag,
  type Suggestion,
  type Tag,
  ApiError,
  errorCode,
  getJson,
  sendJson,
} from '../api'
import { assistantLanguage, useAssistantEnabled } from '../assistant'
import { useCardImages } from '../cardImages'
import CardName from './CardName'
import TagHint, { TagHintContent } from './TagHint'
import { useFloating } from '../floating'
import { useTagDescription } from '../tagHint'
import { useMyCollections } from '../useMyCollections'
import DeckVariants from './DeckVariants'
import { ManaCost, ManaSymbol } from './ManaSymbols'

const COLORS = ['W', 'U', 'B', 'R', 'G'] as const
const MAX_TAGS = 5
const MIN_QUERY = 2

function sameTag(a: Tag, b: Tag) {
  return a.kind === b.kind && a.value === b.value
}

const TAG_KINDS = new Set(['theme', 'type', 'keyword'])

/** Tags from a shared link: ?tags=type:Goblin,theme:lifegain */
function tagsFromLink(value: string | null): Suggestion[] {
  return (value ?? '')
    .split(',')
    .map((part) => {
      const index = part.indexOf(':')
      return { kind: part.slice(0, index), value: part.slice(index + 1).trim() }
    })
    .filter((tag) => TAG_KINDS.has(tag.kind) && tag.value && tag.value.length <= 60)
    .slice(0, MAX_TAGS)
    .map((tag) => ({
      kind: tag.kind as Suggestion['kind'],
      value: tag.value,
      label: tag.value,
      matched: '',
      card_count: null,
    }))
}

function colorsFromLink(value: string | null): string[] {
  return [...new Set((value ?? '').toUpperCase().split(''))].filter((c) =>
    (COLORS as readonly string[]).includes(c),
  )
}

function useTagLabel() {
  const { t } = useTranslation()
  return (tag: Tag & { label?: string }) =>
    tag.kind === 'theme'
      ? t(`themes.names.${tag.value}`, { defaultValue: tag.label ?? tag.value })
      : (tag.label ?? tag.value)
}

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
  tags: Suggestion[]
  onAdd: (tag: Suggestion) => void
}

function TagInput({ tags, onAdd }: TagInputProps) {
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

function IdeaInput({ onTags }: { onTags: (tags: Suggestion[]) => void }) {
  const { t, i18n } = useTranslation()
  const enabled = useAssistantEnabled()
  const [idea, setIdea] = useState('')
  const [state, setState] = useState<{
    loading?: boolean
    explanation?: string
    error?: string
  }>({})
  if (!enabled) return null

  async function interpret() {
    setState({ loading: true })
    try {
      const result = await sendJson<Interpretation>('/api/assistant/interpret', 'POST', {
        idea: idea.trim(),
        language: assistantLanguage(i18n.language),
      })
      onTags(result.tags)
      setState(result.tags.length > 0 ? { explanation: result.explanation } : { error: 'no_tags' })
    } catch (error) {
      setState({ error: errorCode(error) })
    }
  }

  return (
    <form
      className="idea-input"
      onSubmit={(event) => {
        event.preventDefault()
        void interpret()
      }}
    >
      <label>
        {t('assistant.ideaLabel')}
        <textarea
          rows={2}
          maxLength={500}
          placeholder={t('assistant.ideaPlaceholder')}
          value={idea}
          onChange={(event) => setIdea(event.target.value)}
        />
      </label>
      <button type="submit" className="button" disabled={state.loading || idea.trim().length < 3}>
        {state.loading ? t('assistant.working') : t('assistant.interpret')}
      </button>
      {state.explanation && <p className="hint">{state.explanation}</p>}
      {state.error && (
        <p role="alert">
          {t(`assistant.errors.${state.error}`, { defaultValue: t('assistant.errors.generic') })}
        </p>
      )}
    </form>
  )
}

function RelatedOption({ tag, onAdd }: { tag: RelatedTag; onAdd: () => void }) {
  const { t } = useTranslation()
  const label = useTagLabel()
  const hint = useFloating(() => <TagHintContent tag={tag} label={label(tag)} />)
  return (
    <li>
      <button
        type="button"
        aria-label={t('themes.hint.add', { tag: label(tag) })}
        title={t('themes.hint.shared', { count: tag.shared })}
        {...hint}
        onClick={onAdd}
      >
        + {label(tag)} <span className="hint">({tag.shared})</span>
      </button>
    </li>
  )
}

/** Follow-up tags that many of the best-fitting cards share, to narrow the deck down. */
function RelatedTags({
  requestKey,
  onAdd,
}: {
  requestKey: string
  onAdd: (tag: RelatedTag) => void
}) {
  const { t } = useTranslation()
  const [related, setRelated] = useState<{ key: string; tags: RelatedTag[] }>()
  useEffect(() => {
    let current = true
    const timer = window.setTimeout(() => {
      sendJson<RelatedTag[]>('/api/themes/related', 'POST', {
        ...JSON.parse(requestKey),
        limit: 8,
      })
        .then((tags) => current && setRelated({ key: requestKey, tags }))
        .catch(() => current && setRelated({ key: requestKey, tags: [] }))
    }, 250)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [requestKey])
  const tags = related?.key === requestKey ? related.tags : []
  if (tags.length === 0) return null
  return (
    <div className="related-tags">
      <p className="hint">
        {t('themes.hint.related')} <span>{t('themes.hint.relatedHint')}</span>
      </p>
      <ul className="chips">
        {tags.map((tag) => (
          <RelatedOption key={`${tag.kind}:${tag.value}`} tag={tag} onAdd={() => onAdd(tag)} />
        ))}
      </ul>
    </div>
  )
}

interface Props {
  format: string | null
}

export default function ThemeFinder({ format }: Props) {
  const { t } = useTranslation()
  const [searchParams, setSearchParams] = useSearchParams()
  const linked = searchParams.get('collection')
  const collections = useMyCollections(linked)
  const [chosenCollection, setCollection] = useState<string>(linked ?? '')
  // With a collection: also suggest cards that are not in it (marked in the deck).
  const [suggestUnowned, setSuggestUnowned] = useState(() => searchParams.get('unowned') === '1')
  // Ignore a collection that no longer exists (deleted, or from an old link).
  const collection =
    collections && !collections.some((c) => c.id === chosenCollection) ? '' : chosenCollection
  const [copied, setCopied] = useState(false)
  // Budget mode: price limit in EUR per deck (empty for no limit).
  const [budget, setBudget] = useState('')
  const budgetEur = Number(budget) > 0 ? Number(budget) : null
  const label = useTagLabel()
  const [tags, setTags] = useState<Suggestion[]>(() => tagsFromLink(searchParams.get('tags')))
  const [colors, setColors] = useState<string[]>(() => colorsFromLink(searchParams.get('colors')))
  const [result, setResult] = useState<{
    key: string
    data: MatchResult | null
  } | null>(null)

  const request = {
    tags: tags.map(({ kind, value }) => ({ kind, value })),
    format,
    colors: colors.length > 0 ? colors : null,
    limit: 60,
    // Matches and follow-up tags come from the collection's cards only.
    collection: collection && !suggestUnowned ? collection : null,
  }
  const key = JSON.stringify(request)

  // Keep the search in the address, so it can be shared or bookmarked.
  const linkState = new URLSearchParams()
  if (format) linkState.set('format', format)
  if (tags.length > 0)
    linkState.set('tags', tags.map((tag) => `${tag.kind}:${tag.value}`).join(','))
  if (colors.length > 0) linkState.set('colors', colors.join(''))
  if (collection) linkState.set('collection', collection)
  if (collection && suggestUnowned) linkState.set('unowned', '1')
  const linkQuery = linkState.toString()
  useEffect(() => {
    if (linkQuery !== searchParams.toString()) {
      setSearchParams(new URLSearchParams(linkQuery), { replace: true })
    }
  }, [linkQuery, searchParams, setSearchParams])

  async function copySearchLink() {
    await navigator.clipboard.writeText(`${window.location.origin}/?${linkQuery}`)
    setCopied(true)
  }

  useEffect(() => {
    if (tags.length === 0) return
    let current = true
    sendJson<MatchResult>('/api/themes/match', 'POST', JSON.parse(key))
      .then((data) => current && setResult({ key, data }))
      .catch(() => current && setResult({ key, data: null }))
    return () => {
      current = false
    }
  }, [key, tags.length])

  const shown = tags.length > 0 && result?.key === key ? result : null
  const images = useCardImages(shown?.data?.cards.map((c) => c.name) ?? [])
  const [build, setBuild] = useState<{
    key: string
    data: BuildResult | null
    error?: string
  }>()
  const [building, setBuilding] = useState(false)
  const buildKey = `${key}|${budgetEur ?? ''}|${collection}|${suggestUnowned}`
  const builtShown = build?.key === buildKey ? build : null
  const tagLabel = tags.map((tag) => label(tag)).join(', ')

  async function buildDecks(commander?: string) {
    setBuilding(true)
    try {
      const data = await sendJson<BuildResult>('/api/builder/decks', 'POST', {
        tags: request.tags,
        format,
        colors: request.colors,
        commander: commander ?? null,
        collection: collection || null,
        suggest_unowned: Boolean(collection) && suggestUnowned,
        budget_eur: budgetEur,
      })
      setBuild({ key: buildKey, data })
    } catch (error) {
      const code =
        error instanceof ApiError && error.detail && typeof error.detail === 'object'
          ? String((error.detail as { code?: string }).code ?? 'generic')
          : 'generic'
      setBuild({ key: buildKey, data: null, error: code })
    } finally {
      setBuilding(false)
    }
  }

  function toggleColor(color: string) {
    setColors(colors.includes(color) ? colors.filter((c) => c !== color) : [...colors, color])
  }

  return (
    <section className="theme-finder" aria-labelledby="themes-heading">
      <h2 id="themes-heading">{t('themes.heading')}</h2>
      <p className="hint">{t('themes.intro')}</p>
      <TagInput tags={tags} onAdd={(tag) => setTags([...tags, tag])} />
      <IdeaInput
        onTags={(found) =>
          setTags(
            [...tags, ...found.filter((tag) => !tags.some((other) => sameTag(other, tag)))].slice(
              0,
              MAX_TAGS,
            ),
          )
        }
      />
      {tags.length > 0 && (
        <ul className="chips" aria-label={t('themes.selected')}>
          {tags.map((tag) => (
            <li key={`${tag.kind}:${tag.value}`}>
              <TagHint tag={tag} label={label(tag)}>
                {label(tag)}
              </TagHint>
              <button
                type="button"
                aria-label={t('themes.remove', { tag: label(tag) })}
                onClick={() => setTags(tags.filter((other) => !sameTag(other, tag)))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      {tags.length > 0 && tags.length < MAX_TAGS && (
        <RelatedTags requestKey={key} onAdd={(tag) => setTags([...tags, tag])} />
      )}
      <fieldset className="colors">
        <legend>{t('themes.colors')}</legend>
        {COLORS.map((color) => (
          <label key={color} className={`color color-${color}`}>
            <input
              type="checkbox"
              checked={colors.includes(color)}
              onChange={() => toggleColor(color)}
            />
            <ManaSymbol symbol={color} decorative />
            {t(`themes.colorNames.${color}`)}
          </label>
        ))}
        <span className="hint">{t('themes.colorsHint')}</span>
      </fieldset>
      {collections && collections.length > 0 && (
        <label className="collection-choice">
          {t('collections.buildWith')}{' '}
          <select value={collection} onChange={(e) => setCollection(e.target.value)}>
            <option value="">{t('collections.allCards')}</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      )}
      {collection && (
        <label className="unowned-choice">
          <input
            type="checkbox"
            checked={suggestUnowned}
            onChange={(e) => setSuggestUnowned(e.target.checked)}
          />{' '}
          {t('collections.suggestUnowned')}
          <span className="hint"> {t('collections.suggestUnownedHint')}</span>
        </label>
      )}
      <label className="budget-choice">
        {t('budget.limit')}{' '}
        <input
          type="number"
          min={1}
          step={5}
          inputMode="decimal"
          value={budget}
          placeholder={t('budget.none')}
          onChange={(e) => setBudget(e.target.value)}
        />{' '}
        €<span className="hint"> {t('budget.hint')}</span>
      </label>
      {!format && (tags.length > 0 || collection) && (
        <p className="hint">{t('themes.noFormatBuild')}</p>
      )}
      {tags.length === 0 && collection && <p className="hint">{t('themes.noTags')}</p>}
      {(tags.length > 0 || collection) && (
        <p>
          <button
            type="button"
            className="button"
            disabled={!format || tags.length === 0 || building}
            onClick={() => void buildDecks()}
          >
            {building ? t('builder.building') : t('builder.build')}
          </button>{' '}
          <button type="button" onClick={() => void copySearchLink()}>
            {t('share.copySearch')}
          </button>
          {copied && (
            <span role="status" className="hint">
              {' '}
              {t('share.copied')}
            </span>
          )}
        </p>
      )}
      {builtShown?.error && (
        <p role="alert">
          {t(`builder.errors.${builtShown.error}`, {
            defaultValue: t('decks.errors.generic'),
          })}
        </p>
      )}
      {builtShown?.data && format && (
        <DeckVariants
          result={builtShown.data}
          tagLabel={tagLabel}
          format={format}
          tags={request.tags}
          busy={building}
          collection={collection || null}
          suggestUnowned={Boolean(collection) && suggestUnowned}
          budget={budgetEur}
          onCommander={(name) => void buildDecks(name)}
        />
      )}
      {shown?.data === null && <p role="alert">{t('decks.errors.generic')}</p>}
      {shown?.data && (
        <>
          <p>
            {t('themes.resultCount', {
              count: shown.data.total,
              shown: shown.data.cards.length,
            })}
          </p>
          <table className="matches">
            <thead>
              <tr>
                <th>{t('themes.card')}</th>
                <th>{t('themes.cost')}</th>
                <th>{t('themes.type')}</th>
                <th>{t('themes.fit')}</th>
              </tr>
            </thead>
            <tbody>
              {shown.data.cards.map((card) => (
                <tr key={card.name}>
                  <td>
                    <CardName name={card.name} images={images.get(card.name)} />
                  </td>
                  <td>
                    <ManaCost cost={card.mana_cost} />
                  </td>
                  <td>{card.type_line}</td>
                  <td>
                    {card.matches.map((m) => (
                      <span key={`${m.kind}:${m.value}`} className="fit">
                        {label(tags.find((tag) => sameTag(tag, m)) ?? m)}:{' '}
                        {m.roles.map((role) => t(`themes.roles.${role}`)).join(', ')}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  )
}
