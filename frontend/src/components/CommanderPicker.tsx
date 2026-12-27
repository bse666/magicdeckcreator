import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type CommanderFound, getJson } from '../api'
import { type CardImages, useCardImages } from '../cardImages'
import { useCardZoom } from '../cardZoom'
import { ColorSymbols } from './ManaSymbols'

const DEBOUNCE_MS = 250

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
    </button>
  )
}

interface Props {
  // Only commanders of this collection.
  collection: string | null
  onPick: (name: string) => void
}

/** Search for a commander by name; without a name the most played ones are shown. */
export default function CommanderPicker({ collection, onPick }: Props) {
  const { t } = useTranslation()
  const [query, setQuery] = useState('')
  const [result, setResult] = useState<{ url: string; found: CommanderFound[] | null } | null>(null)
  const term = query.trim()
  const params = new URLSearchParams()
  if (term) params.set('q', term)
  if (collection) params.set('collection', collection)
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
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
      <p className="hint" role="status">
        {searching
          ? t('commander.searching')
          : result.found === null
            ? t('decks.errors.generic')
            : found.length === 0
              ? t(collection && !term ? 'commander.noneOwned' : 'commander.none')
              : !term && t('commander.popular')}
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
    </div>
  )
}
