import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'
import { type Game, errorCode, sendJson } from '../api'
import { loadActiveGame, setActiveGame } from '../activeGame'

export default function OpenGame() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [active, setActive] = useState(loadActiveGame)
  const [gameName, setGameName] = useState('')
  const [hostName, setHostName] = useState('')
  const [code, setCode] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function open(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const game = await sendJson<Game>('/api/games', 'POST', {
        name: gameName,
        display_name: hostName,
      })
      setActiveGame({ code: game.code, name: game.name })
      void navigate(`/games/${game.code}`)
    } catch (caught) {
      setError(errorCode(caught))
      setBusy(false)
    }
  }

  function join(event: FormEvent) {
    event.preventDefault()
    const cleaned = code.trim().toUpperCase()
    if (cleaned) void navigate(`/games/${encodeURIComponent(cleaned)}`)
  }

  if (active) {
    return (
      <section className="open-game" aria-labelledby="game-heading">
        <h2 id="game-heading">{t('games.heading')}</h2>
        <p>
          {t('games.activeHint')}{' '}
          <Link to={`/games/${active.code}`}>
            {active.name} ({active.code})
          </Link>
        </p>
        <button
          type="button"
          className="link-button"
          onClick={() => {
            setActiveGame(null)
            setActive(null)
          }}
        >
          {t('games.stopBuildingForGame')}
        </button>
      </section>
    )
  }

  return (
    <section className="open-game" aria-labelledby="game-heading">
      <h2 id="game-heading">{t('games.heading')}</h2>
      <p className="hint">{t('games.intro')}</p>
      <div className="game-forms">
        <form onSubmit={(event) => void open(event)} className="deck-form">
          <h3>{t('games.open')}</h3>
          <label>
            {t('games.gameName')}
            <input
              value={gameName}
              maxLength={100}
              required
              onChange={(e) => setGameName(e.target.value)}
            />
          </label>
          <label>
            {t('games.displayName')}
            <input
              value={hostName}
              maxLength={40}
              required
              onChange={(e) => setHostName(e.target.value)}
            />
          </label>
          <button type="submit" disabled={busy}>
            {t('games.open')}
          </button>
        </form>
        <form onSubmit={join} className="deck-form">
          <h3>{t('games.join')}</h3>
          <label>
            {t('games.code')}
            <input
              value={code}
              maxLength={8}
              required
              autoCapitalize="characters"
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
          <button type="submit">{t('games.continue')}</button>
        </form>
      </div>
      {error && (
        <p role="alert">
          {t(`games.errors.${error}`, { defaultValue: t('games.errors.generic') })}
        </p>
      )}
    </section>
  )
}
