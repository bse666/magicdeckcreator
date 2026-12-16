import { useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { type Draft, type DraftCard, errorCode, getJson, sendJson } from '../api'
import { type CardImages, useCardImages } from '../cardImages'
import CardImage from '../components/CardImage'
import { useCardZoom } from '../cardZoom'
import CardName from '../components/CardName'
import { createDeck } from '../createDeck'
import { ManaCost } from '../components/ManaSymbols'
import { RarityBadge, RarityLegend } from '../components/Rarity'
import { rarityKey, raritiesIn } from '../rarity'

const COLORS = ['W', 'U', 'B', 'R', 'G'] as const
const BASICS: Record<string, string> = {
  W: 'Plains',
  U: 'Island',
  B: 'Swamp',
  R: 'Mountain',
  G: 'Forest',
}
const DECK_SIZE = 40
const LANDS = 17
const POLL_MS = 15000

function useDraft(id: string) {
  const [draft, setDraft] = useState<Draft | null>(null)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(() => {
    getJson<Draft>(`/api/drafts/${encodeURIComponent(id)}`)
      .then((loaded) => {
        setDraft(loaded)
        setError(null)
      })
      .catch(() => setError('draft_not_found'))
  }, [id])

  useEffect(() => {
    reload()
    const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
    let socket: WebSocket | null = null
    try {
      socket = new WebSocket(
        `${scheme}://${window.location.host}/api/drafts/${encodeURIComponent(id)}/live`,
      )
      socket.onmessage = () => reload()
    } catch {
      socket = null
    }
    // Polling covers lost connections and proxies without WebSocket support.
    const timer = window.setInterval(reload, POLL_MS)
    return () => {
      window.clearInterval(timer)
      socket?.close()
    }
  }, [id, reload])

  return { draft, setDraft, error, setError, reload }
}

function colorKey(card: DraftCard) {
  if (card.colors.length === 0) return card.type_line?.includes('Land') ? 'land' : 'colorless'
  return card.colors.length > 1 ? 'multi' : card.colors[0]
}

const COLOR_ORDER = ['W', 'U', 'B', 'R', 'G', 'multi', 'colorless', 'land']

function counted(cards: DraftCard[]) {
  const map = new Map<string, { card: DraftCard; count: number }>()
  for (const card of cards) {
    const entry = map.get(card.name)
    if (entry) entry.count += 1
    else map.set(card.name, { card, count: 1 })
  }
  return [...map.values()].sort(
    (a, b) =>
      COLOR_ORDER.indexOf(colorKey(a.card)) - COLOR_ORDER.indexOf(colorKey(b.card)) ||
      a.card.mana_value - b.card.mana_value ||
      a.card.name.localeCompare(b.card.name),
  )
}

function Pool({ cards }: { cards: DraftCard[] }) {
  const { t } = useTranslation()
  const images = useCardImages(cards.map((c) => c.name))
  return (
    <section aria-labelledby="pool-heading">
      <h3 id="pool-heading">{t('draft.pool', { count: cards.length })}</h3>
      <ul className="card-names">
        {counted(cards).map(({ card, count }) => (
          <li key={card.name}>
            {count > 1 && `${count} `}
            <RarityBadge rarity={card.rarity} /> <CardName name={card.name} images={images.get(card.name)} />{' '}
            <span className="hint">
              <ManaCost cost={card.mana_cost} />
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Lobby({ draft, onChange }: { draft: Draft; onChange: (d: Draft) => void }) {
  const { t } = useTranslation()
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const url = `/api/drafts/${encodeURIComponent(draft.id)}`

  async function act(path: string, method: 'POST' | 'DELETE') {
    setBusy(true)
    setError(null)
    try {
      onChange(await sendJson<Draft>(`${url}${path}`, method))
    } catch (caught) {
      setError(errorCode(caught))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <p>{t('draft.lobbyIntro', { seats: draft.seat_count })}</p>
      <ul>
        {draft.seats.map((seat, i) => (
          <li key={i}>
            {seat.name}
            {i === draft.my_seat && ` · ${t('games.you')}`}
          </li>
        ))}
      </ul>
      <p>
        {draft.my_seat === null ? (
          <button
            type="button"
            className="button"
            disabled={busy || draft.seats.length >= draft.seat_count}
            onClick={() => void act('/seats', 'POST')}
          >
            {t('draft.join')}
          </button>
        ) : (
          !draft.is_host && (
            <button
              type="button"
              className="link-button"
              disabled={busy}
              onClick={() => void act('/seats/me', 'DELETE')}
            >
              {t('draft.leave')}
            </button>
          )
        )}{' '}
        {draft.is_host && (
          <button
            type="button"
            className="button"
            disabled={busy}
            onClick={() => void act('/start', 'POST')}
          >
            {busy ? t('draft.starting') : t('draft.start')}
          </button>
        )}
      </p>
      {!draft.is_host && <p className="hint">{t('draft.waitForHost')}</p>}
      {error && (
        <p role="alert">
          {t(`draft.errors.${error}`, { defaultValue: t('decks.errors.generic') })}
        </p>
      )}
    </>
  )
}

const HINTS_KEY = 'mdc.draftHints'

/** Whether ability hints are shown under draft cards; remembered in this browser. */
function useDraftHints(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(() => localStorage.getItem(HINTS_KEY) !== 'off')
  return [
    on,
    (value: boolean) => {
      localStorage.setItem(HINTS_KEY, value ? 'on' : 'off')
      setOn(value)
    },
  ]
}

function PackCard({
  card,
  images,
  hints,
  disabled,
  onPick,
}: {
  card: DraftCard
  images: CardImages | null | undefined
  hints: boolean
  disabled: boolean
  onPick: () => void
}) {
  const { t } = useTranslation()
  const zoom = useCardZoom(card.name, images)
  const abilities = [
    ...card.roles.map((role) => t(`draft.roles.${role}`)),
    ...card.keywords.map((k) => t(`themes.keywordNames.${k}`, { defaultValue: k })),
  ]
  const rarity = rarityKey(card.rarity)
  return (
    <li>
      <button
        type="button"
        className={`rarity-frame rarity-${rarity}`}
        {...zoom}
        disabled={disabled}
        onClick={onPick}
      >
        <CardImage
          src={images?.normal}
          alt={card.name}
          width={146}
          height={204}
          fallback={
            <span className="draft-card-text">
              <strong>{card.name}</strong>
              <span>
                <ManaCost cost={card.mana_cost} />
              </span>
              <span>{card.type_line}</span>
            </span>
          }
        />
        <span className="card-meta">
          <span className="rarity">{t(`draft.rarity.${rarity}`)}</span>
          {hints && abilities.length > 0 && <> · {abilities.join(', ')}</>}
        </span>
      </button>
    </li>
  )
}

function Picking({
  draft,
  onChange,
  reload,
}: {
  draft: Draft
  onChange: (d: Draft) => void
  reload: () => void
}) {
  const { t } = useTranslation()
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const pack = draft.pack
  const images = useCardImages(pack?.cards.map((c) => c.name) ?? [])
  const [hints, setHints] = useDraftHints()

  async function pick(card: string) {
    if (!pack) return
    setBusy(true)
    setError(null)
    try {
      onChange(
        await sendJson<Draft>(`/api/drafts/${encodeURIComponent(draft.id)}/picks`, 'POST', {
          pack_id: pack.id,
          card,
        }),
      )
    } catch (caught) {
      setError(errorCode(caught))
      reload()
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <p>
        {t('draft.roundInfo', {
          round: draft.round,
          rounds: draft.rounds,
          pick: draft.pool.length + 1,
          total: draft.total_picks,
        })}
      </p>
      <p className="hint">
        {t('draft.goal', {
          total: draft.total_picks,
          size: DECK_SIZE,
          spells: DECK_SIZE - LANDS,
          lands: LANDS,
        })}
      </p>
      <ul className="draft-seats">
        {draft.seats.map((seat, i) => (
          <li key={i} className={i === draft.my_seat ? 'me' : undefined}>
            {seat.name} <span className="hint">{t('draft.seatInfo', { count: seat.waiting })}</span>
          </li>
        ))}
      </ul>
      {pack ? (
        <>
          <h3>{t('draft.choose', { count: pack.cards.length })}</h3>
          <label className="hint draft-hints-toggle">
            <input type="checkbox" checked={hints} onChange={(e) => setHints(e.target.checked)} />{' '}
            {t('draft.showHints')}
          </label>
          <RarityLegend rarities={raritiesIn(pack.cards)} />
          <ul className="draft-pack">
            {pack.cards.map((card, i) => (
              <PackCard
                key={`${card.name}-${i}`}
                card={card}
                images={images.get(card.name)}
                hints={hints}
                disabled={busy}
                onPick={() => void pick(card.name)}
              />
            ))}
          </ul>
        </>
      ) : (
        <p className="hint">{t('draft.waiting')}</p>
      )}
      {error && (
        <p role="alert">
          {t(`draft.errors.${error}`, { defaultValue: t('decks.errors.generic') })}
        </p>
      )}
      <Pool cards={draft.pool} />
    </>
  )
}

function suggestLands(cards: DraftCard[]): Record<string, number> {
  const pips: Record<string, number> = { W: 0, U: 0, B: 0, R: 0, G: 0 }
  for (const card of cards) {
    for (const color of COLORS) pips[color] += (card.mana_cost ?? '').split(`{${color}`).length - 1
  }
  const total = COLORS.reduce((sum, c) => sum + pips[c], 0)
  const lands: Record<string, number> = { W: 0, U: 0, B: 0, R: 0, G: 0 }
  if (total === 0) return lands
  let given = 0
  for (const color of COLORS) {
    lands[color] = Math.floor((pips[color] / total) * LANDS)
    given += lands[color]
  }
  const byPips = [...COLORS].sort((a, b) => pips[b] - pips[a])
  for (let i = 0; given < LANDS; i++, given++) lands[byPips[i % byPips.length]] += 1
  return lands
}

// Remembers the deck saved from a draft in this browser: key + draft id -> deck id.
const SAVED_KEY = 'mdc.draftDeck.'

function DeckBuilder({ draft }: { draft: Draft }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const pool = useMemo(() => counted(draft.pool), [draft.pool])
  const [main, setMain] = useState<Record<string, number>>({})
  const [lands, setLands] = useState<Record<string, number>>({ W: 0, U: 0, B: 0, R: 0, G: 0 })
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState<string | null>(null)
  const [savedDeck] = useState(() => localStorage.getItem(`${SAVED_KEY}${draft.id}`))
  const images = useCardImages(pool.map((e) => e.card.name))
  const mainCards = pool.flatMap(({ card }) => Array<DraftCard>(main[card.name] ?? 0).fill(card))
  const landCount = COLORS.reduce((sum, c) => sum + lands[c], 0)
  const total = mainCards.length + landCount

  function move(name: string, delta: number, max: number) {
    setMain({ ...main, [name]: Math.min(max, Math.max(0, (main[name] ?? 0) + delta)) })
  }

  async function save() {
    setSaving(true)
    setFailed(null)
    const cards = [
      ...pool
        .filter(({ card }) => (main[card.name] ?? 0) > 0)
        .map(({ card }) => ({ name: card.name, quantity: main[card.name], board: 'main' })),
      ...COLORS.filter((c) => lands[c] > 0).map((c) => ({
        name: BASICS[c],
        quantity: lands[c],
        board: 'main',
      })),
      ...pool
        .filter(({ card, count }) => count > (main[card.name] ?? 0))
        .map(({ card, count }) => ({
          name: card.name,
          quantity: count - (main[card.name] ?? 0),
          board: 'side',
        })),
    ]
    try {
      // Saved into the draft's game, so the other players see it there too.
      const created = await createDeck(
        {
          name: t('draft.deckName', { set: draft.set_name }),
          format: 'limited',
          notes: '',
          cards,
        },
        draft.game_code,
      )
      localStorage.setItem(`${SAVED_KEY}${draft.id}`, created.id)
      void navigate(`/decks/${created.id}`, { state: { created: true } })
    } catch (caught) {
      setFailed(errorCode(caught))
      setSaving(false)
    }
  }

  return (
    <section aria-labelledby="build-heading">
      <h3 id="build-heading">{t('draft.buildHeading')}</h3>
      {savedDeck && (
        <p role="status">
          {t('draft.savedDeck')} <Link to={`/decks/${savedDeck}`}>{t('draft.openDeck')}</Link>
        </p>
      )}
      <p className="hint">{t('draft.buildHint', { size: DECK_SIZE, lands: LANDS })}</p>
      <p>
        <strong>{t('draft.deckCount', { count: total, size: DECK_SIZE })}</strong>{' '}
        <span className="hint">
          {t('draft.deckParts', { spells: mainCards.length, lands: landCount })}
          {total < DECK_SIZE && ` ${t('draft.missing', { count: DECK_SIZE - total })}`}
        </span>
      </p>
      <table className="cards draft-build">
        <tbody>
          {pool.map(({ card, count }) => (
            <tr key={card.name} className={(main[card.name] ?? 0) > 0 ? 'theme-card' : undefined}>
              <td>
                {main[card.name] ?? 0}/{count}
              </td>
              <td>
                <RarityBadge rarity={card.rarity} />{' '}
                <CardName name={card.name} images={images.get(card.name)} />
              </td>
              <td>
                <ManaCost cost={card.mana_cost} />
              </td>
              <td>
                <button
                  type="button"
                  aria-label={t('draft.add', { card: card.name })}
                  disabled={(main[card.name] ?? 0) >= count}
                  onClick={() => move(card.name, 1, count)}
                >
                  +
                </button>
                <button
                  type="button"
                  aria-label={t('draft.remove', { card: card.name })}
                  disabled={(main[card.name] ?? 0) === 0}
                  onClick={() => move(card.name, -1, count)}
                >
                  −
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <fieldset className="draft-lands">
        <legend>{t('draft.basicLands', { count: landCount })}</legend>
        {COLORS.map((color) => (
          <label key={color}>
            {BASICS[color]}{' '}
            <input
              type="number"
              min={0}
              max={30}
              value={lands[color]}
              onChange={(event) =>
                setLands({ ...lands, [color]: Math.max(0, Number(event.target.value) || 0) })
              }
            />
          </label>
        ))}
        <button
          type="button"
          className="link-button"
          onClick={() => setLands(suggestLands(mainCards))}
        >
          {t('draft.suggestLands', { count: LANDS })}
        </button>
      </fieldset>
      <p>
        <button
          type="button"
          className="button"
          disabled={saving || total === 0}
          onClick={() => void save()}
        >
          {saving ? t('draft.savingDeck') : t('draft.saveDeck')}
        </button>
      </p>
      {failed && (
        <p role="alert">
          {t(`decks.errors.${failed}`, { defaultValue: t('decks.errors.generic') })}
        </p>
      )}
    </section>
  )
}

export default function DraftPage() {
  const { t } = useTranslation()
  const { draftId = '' } = useParams()
  const { draft, setDraft, error, reload } = useDraft(draftId)

  if (error && !draft) {
    return (
      <p role="alert">{t(`draft.errors.${error}`, { defaultValue: t('decks.errors.generic') })}</p>
    )
  }
  if (!draft) return <p className="hint">{t('draft.loading')}</p>
  return (
    <section className="draft" aria-labelledby="draft-heading">
      <p>
        <Link to={`/games/${draft.game_code}`}>{t('draft.backToGame')}</Link>
      </p>
      <h2 id="draft-heading">{t('draft.title', { set: draft.set_name })}</h2>
      {draft.status === 'lobby' && <Lobby draft={draft} onChange={setDraft} />}
      {draft.status === 'drafting' &&
        (draft.my_seat === null ? (
          <p className="hint">{t('draft.spectating')}</p>
        ) : (
          <Picking draft={draft} onChange={setDraft} reload={reload} />
        ))}
      {draft.status === 'done' &&
        (draft.my_seat === null ? (
          <p className="hint">{t('draft.finished')}</p>
        ) : (
          <>
            <p>{t('draft.finished')}</p>
            <DeckBuilder draft={draft} />
            <Pool cards={draft.pool} />
          </>
        ))}
    </section>
  )
}
