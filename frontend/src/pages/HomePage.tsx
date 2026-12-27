import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import { type DeckSummary, getJson } from '../api'
import FormatPicker from '../components/FormatPicker'
import OpenGame from '../components/OpenGame'
import ThemeFinder from '../components/ThemeFinder'
import { loadMyDecks } from '../myDecks'
import { useMyCollections } from '../useMyCollections'

function MyDecks() {
  const { t, i18n } = useTranslation()
  const [ids] = useState(() => loadMyDecks().map((d) => d.id))
  const [decks, setDecks] = useState<DeckSummary[] | null>(ids.length === 0 ? [] : null)

  useEffect(() => {
    if (ids.length === 0) return
    const query = ids.map((id) => `ids=${encodeURIComponent(id)}`).join('&')
    getJson<DeckSummary[]>(`/api/decks?${query}`)
      .then(setDecks)
      .catch(() => setDecks([]))
  }, [ids])

  return (
    <section aria-labelledby="my-decks-heading">
      <h2 id="my-decks-heading">{t('decks.myDecks')}</h2>
      <p>
        <Link className="button" to="/decks/new">
          {t('decks.new')}
        </Link>
      </p>
      {decks === null ? null : decks.length === 0 ? (
        <p className="hint">{t('decks.noDecks')}</p>
      ) : (
        <ul className="deck-list">
          {decks.map((deck) => (
            <li key={deck.id}>
              <Link to={`/decks/${deck.id}`}>{deck.name}</Link>{' '}
              <span className="hint">
                {t(`formats.names.${deck.format}`)} ·{' '}
                {t('decks.counts', {
                  main: deck.main_count,
                  side: deck.side_count,
                })}{' '}
                · {new Date(deck.updated_at).toLocaleDateString(i18n.language)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function MyCollections() {
  const { t } = useTranslation()
  const collections = useMyCollections()
  return (
    <section aria-labelledby="my-collections-heading">
      <h2 id="my-collections-heading">{t('collections.heading')}</h2>
      <p className="hint">{t('collections.teaser')}</p>
      <p>
        <Link className="button" to="/collections/new">
          {t('collections.new')}
        </Link>
      </p>
      {collections && collections.length > 0 && (
        <ul className="deck-list">
          {collections.map((c) => (
            <li key={c.id}>
              <Link to={`/collections/${c.id}`}>{c.name}</Link>{' '}
              <span className="hint">
                {t('collections.counts', { count: c.card_count, unique: c.unique_count })}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function HomePage() {
  const { t } = useTranslation()
  const [searchParams] = useSearchParams()
  const [format, setFormat] = useState<string | null>(() => searchParams.get('format'))
  return (
    <>
      <p>{t('app.tagline')}</p>
      <FormatPicker value={format} onChange={setFormat} />
      <ThemeFinder format={format} />
      <section aria-labelledby="commander-link-heading">
        <h2 id="commander-link-heading">{t('commander.heading')}</h2>
        <p className="hint">{t('commander.teaser')}</p>
        <p>
          <Link className="button" to="/commander">
            {t('commander.open')}
          </Link>
        </p>
      </section>
      <OpenGame />
      <section aria-labelledby="jumpstart-link-heading">
        <h2 id="jumpstart-link-heading">{t('jumpstart.heading')}</h2>
        <p className="hint">{t('jumpstart.teaser')}</p>
        <p>
          <Link className="button" to="/jumpstart">
            {t('jumpstart.open')}
          </Link>
        </p>
      </section>
      <MyDecks />
      <MyCollections />
    </>
  )
}
