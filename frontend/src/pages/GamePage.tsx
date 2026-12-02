import { type FormEvent, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { type Game, errorCode, getJson, sendJson } from '../api'
import { loadActiveGame, setActiveGame } from '../activeGame'
import GameDrafts from '../components/GameDrafts'

function GameView({ code }: { code: string }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [game, setGame] = useState<Game | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    getJson<Game>(`/api/games/${encodeURIComponent(code)}`)
      .then((loaded) => {
        setGame(loaded)
        if (loaded.me) setActiveGame({ code: loaded.code, name: loaded.name })
      })
      .catch(() => setError('game_not_found'))
  }, [code])

  async function join(event: FormEvent) {
    event.preventDefault()
    setError(null)
    try {
      const joined = await sendJson<Game>(
        `/api/games/${encodeURIComponent(code)}/players`,
        'POST',
        { display_name: name },
      )
      setGame(joined)
      setActiveGame({ code: joined.code, name: joined.name })
    } catch (caught) {
      setError(errorCode(caught))
    }
  }

  async function leave() {
    await sendJson<undefined>(`/api/games/${encodeURIComponent(code)}/players/me`, 'DELETE')
    if (loadActiveGame()?.code === game?.code) setActiveGame(null)
    void navigate('/')
  }

  if (!game) {
    return error ? <p role="alert">{t(`games.errors.${error}`)}</p> : <p>…</p>
  }

  const link = `${window.location.origin}/games/${game.code}`
  return (
    <section className="game-page">
      <h2>{game.name}</h2>
      <p className="game-code">
        {t('games.code')}: <strong>{game.code}</strong>
      </p>
      <p>
        <button
          type="button"
          onClick={() => {
            void navigator.clipboard.writeText(link).then(() => setCopied(true))
          }}
        >
          {t('games.copyLink')}
        </button>{' '}
        {copied && <span className="hint">{t('games.linkCopied')}</span>}
      </p>
      <h3>{t('games.players', { count: game.players.length })}</h3>
      <ul>
        {game.players.map((player) => (
          <li key={player.id}>
            {player.display_name}
            {player.is_host && ` (${t('games.host')})`}
            {player.id === game.me?.id && ` · ${t('games.you')}`}
          </li>
        ))}
      </ul>
      {game.me ? (
        <>
          <h3>{t('games.decks')}</h3>
          {game.decks && game.decks.length > 0 ? (
            <ul className="deck-list">
              {game.decks.map((deck) => (
                <li key={deck.id}>
                  <Link to={`/decks/${deck.id}`}>{deck.name}</Link>{' '}
                  <span className="hint">
                    {t(`formats.names.${deck.format}`)}
                    {deck.player && ` · ${deck.player}`} ·{' '}
                    {new Date(deck.updated_at).toLocaleDateString(i18n.language)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="hint">{t('games.noDecks')}</p>
          )}
          <GameDrafts code={game.code} />
          <p>
            <Link className="button" to="/">
              {t('games.buildDeck')}
            </Link>{' '}
            <button type="button" className="link-button" onClick={() => void leave()}>
              {t('games.leave')}
            </button>
          </p>
        </>
      ) : (
        <form className="deck-form" onSubmit={(event) => void join(event)}>
          <h3>{t('games.joinThis')}</h3>
          <label>
            {t('games.displayName')}
            <input value={name} maxLength={40} required onChange={(e) => setName(e.target.value)} />
          </label>
          <button type="submit">{t('games.join')}</button>
          {error && (
            <p role="alert">
              {t(`games.errors.${error}`, { defaultValue: t('games.errors.generic') })}
            </p>
          )}
        </form>
      )}
    </section>
  )
}

export default function GamePage() {
  const { code = '' } = useParams()
  return <GameView key={code} code={code} />
}
