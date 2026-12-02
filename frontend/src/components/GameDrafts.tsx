import { type FormEvent, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'
import {
  type Draft,
  type DraftSetInfo,
  type DraftSummary,
  errorCode,
  getJson,
  sendJson,
} from '../api'

/** Drafts of a game: list them and open a new draft lobby. */
export default function GameDrafts({ code }: { code: string }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [drafts, setDrafts] = useState<DraftSummary[] | null>(null)
  const [sets, setSets] = useState<DraftSetInfo[]>([])
  const [setCode, setSetCode] = useState('')
  const [seats, setSeats] = useState(8)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getJson<DraftSummary[]>(`/api/games/${encodeURIComponent(code)}/drafts`)
      .then(setDrafts)
      .catch(() => setDrafts([]))
    getJson<DraftSetInfo[]>('/api/drafts/sets')
      .then((list) => {
        setSets(list)
        if (list.length > 0) setSetCode((current) => current || list[0].code)
      })
      .catch(() => setSets([]))
  }, [code])

  async function create(event: FormEvent) {
    event.preventDefault()
    setError(null)
    try {
      const draft = await sendJson<Draft>(`/api/games/${encodeURIComponent(code)}/drafts`, 'POST', {
        set_code: setCode,
        seats,
      })
      void navigate(`/drafts/${draft.id}`)
    } catch (caught) {
      setError(errorCode(caught))
    }
  }

  return (
    <section aria-labelledby="drafts-heading">
      <h3 id="drafts-heading">{t('draft.heading')}</h3>
      {drafts && drafts.length > 0 ? (
        <ul className="deck-list">
          {drafts.map((draft) => (
            <li key={draft.id}>
              <Link to={`/drafts/${draft.id}`}>{draft.set_name}</Link>{' '}
              <span className="hint">
                {t(`draft.status.${draft.status}`)} ·{' '}
                {t('draft.seated', { count: draft.seated, seats: draft.seat_count })}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="hint">{t('draft.none')}</p>
      )}
      {sets.length === 0 ? (
        <p className="hint">{t('draft.noSets')}</p>
      ) : (
        <form className="deck-form" onSubmit={(event) => void create(event)}>
          <label>
            {t('draft.set')}
            <select value={setCode} onChange={(event) => setSetCode(event.target.value)}>
              {sets.map((set) => (
                <option key={set.code} value={set.code}>
                  {set.name} ({set.code}
                  {set.release_date ? `, ${set.release_date.slice(0, 4)}` : ''})
                </option>
              ))}
            </select>
          </label>
          <label>
            {t('draft.seats')}
            <select value={seats} onChange={(event) => setSeats(Number(event.target.value))}>
              {[2, 3, 4, 5, 6, 7, 8].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <p className="hint">{t('draft.botsHint')}</p>
          <button type="submit" className="button">
            {t('draft.open')}
          </button>
          {error && (
            <p role="alert">
              {t(`draft.errors.${error}`, { defaultValue: t('decks.errors.generic') })}
            </p>
          )}
        </form>
      )}
    </section>
  )
}
