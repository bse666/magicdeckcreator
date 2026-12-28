import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type CommanderFound, getJson } from '../api'
import { type CardImages, useCardImages } from '../cardImages'
import { useCardZoom } from '../cardZoom'
import { type CommanderSearch, EMPTY_SEARCH, hasFilters, searchParams } from '../commanderSearch'
import { useTagLabel } from '../tags'
import CommanderFilters from './CommanderFilters'
import { ColorSymbols } from './ManaSymbols'

const DEBOUNCE_MS = 250
const PAGE = 12
const MAX_SHOWN = 60
// The most telling role is shown: what the commander rewards says more than what it is.
const ROLES = ['payoff', 'enabler', 'member'] as const

function Choice({
  commander,
  images,
  onPick,
}: {
  commander: CommanderFound
  images: CardImages | null | undefined
  onPick: () => void
}) {
  const { t } = useTranslation()
  const tagLabel = useTagLabel()
  const zoom = useCardZoom(commander.name, images)
  const label = images?.local_name ?? commander.name
  return (
    <button
      type="button"
      {...zoom}
      aria-label={t('commander.choose', { name: label })}
      onClick={onPick}
    >
      {images?.small && <img src={images.small} alt="" loading="lazy" width={146} height={204} />}
      <span className="commander-name">{label}</span>
      <ColorSymbols colors={commander.color_identity} />
      {commander.matches.map((match) => {
        const role = ROLES.find((r) => match.roles.includes(r))
        return (
          <span key={`${match.kind}:${match.value}`} className="hint">
            {tagLabel(match)}
            {role && `: ${t(`themes.roles.${role}`)}`}
          </span>
        )
      })}
    </button>
  )
}

interface Props {
  // Only commanders of this collection.
  collection: string | null
  // Kept by the page, so the search is still there after looking at a commander.
  search: CommanderSearch
  onSearch: (search: CommanderSearch) => void
  onPick: (name: string) => void
}

/** Search for a commander by name and properties; without a search the most played ones
    are shown. */
export default function CommanderPicker({ collection, search, onSearch, onPick }: Props) {
  const { t } = useTranslation()
  const [more, setMore] = useState({ base: '', limit: PAGE })
  const [result, setResult] = useState<{ url: string; found: CommanderFound[] | null } | null>(null)
  const filtered = hasFilters(search)
  const term = search.name.trim()
  const params = searchParams(search)
  if (collection) params.set('collection', collection)
  const base = params.toString()
  // A changed search starts with the first commanders again.
  const limit = more.base === base ? more.limit : PAGE
  params.set('limit', String(limit))
  const url = `/api/commanders?${params.toString()}`

  useEffect(() => {
    let current = true
    const timer = window.setTimeout(() => {
      getJson<CommanderFound[]>(url)
        .then((found) => current && setResult({ url, found }))
        .catch(() => current && setResult({ url, found: null }))
    }, DEBOUNCE_MS)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [url])

  const found = result?.found ?? []
  const images = useCardImages(found.map((c) => c.name))
  const searching = result?.url !== url
  return (
    <div className="commander-picker">
      <input
        type="search"
        aria-label={t('commander.search')}
        placeholder={t('commander.placeholder')}
        maxLength={100}
        value={search.name}
        onChange={(event) => onSearch({ ...search, name: event.target.value })}
      />
      <CommanderFilters
        search={search}
        onChange={(changes) => onSearch({ ...search, ...changes })}
      />
      {(filtered || term) && (
        <button type="button" className="link-button" onClick={() => onSearch(EMPTY_SEARCH)}>
          {t('commander.filters.reset')}
        </button>
      )}
      <p className="hint" role="status">
        {searching
          ? t('commander.searching')
          : result.found === null
            ? t('decks.errors.generic')
            : found.length === 0
              ? t(
                  filtered
                    ? 'commander.noneFiltered'
                    : collection && !term
                      ? 'commander.noneOwned'
                      : 'commander.none',
                )
              : !term && !filtered && t('commander.popular')}
      </p>
      <ul className="commander-grid" aria-busy={searching}>
        {found.map((commander) => (
          <li key={commander.name}>
            <Choice
              commander={commander}
              images={images.get(commander.name)}
              onPick={() => onPick(commander.name)}
            />
          </li>
        ))}
      </ul>
      {found.length >= limit && limit < MAX_SHOWN && (
        <p>
          <button
            type="button"
            className="button"
            disabled={searching}
            onClick={() => setMore({ base, limit: Math.min(limit + PAGE, MAX_SHOWN) })}
          >
            {t('commander.showMore')}
          </button>
        </p>
      )}
    </div>
  )
}
