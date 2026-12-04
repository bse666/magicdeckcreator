import { type FormEvent, type ReactNode, useEffect, useState } from 'react'
import { type TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import {
  ApiError,
  type Deck,
  type DeckCard,
  type DeckInput,
  type FormatList,
  type Issue,
  getJson,
  sendJson,
} from '../api'
import { type CardImages, useCardImages } from '../cardImages'
import BudgetCheck from '../components/BudgetCheck'
import CardName from '../components/CardName'
import ExportLinks from '../components/ExportLinks'
import GamePlan from '../components/GamePlan'
import Playtest from '../components/Playtest'
import SwapCard from '../components/SwapCard'
import { createDeck } from '../createDeck'
import { forgetDeck, rememberDeck, tokenFor, tokenFromHash } from '../myDecks'
import { ManaCost } from '../components/ManaSymbols'

const EMPTY: DeckInput = {
  name: '',
  format: 'modern',
  notes: '',
  decklist: '',
}

function errorMessage(t: TFunction, error: unknown): string {
  if (error instanceof ApiError && error.detail && typeof error.detail === 'object') {
    const detail = error.detail as {
      code?: string
      cards?: string[]
      line?: number
      text?: string
    }
    if (detail.code === 'unknown_cards')
      return t('decks.errors.unknown_cards', {
        cards: detail.cards?.join(', '),
      })
    if (detail.code === 'decklist_line')
      return t('decks.errors.decklist_line', {
        line: detail.line,
        text: detail.text,
      })
    if (detail.code) return t(`decks.errors.${detail.code}`)
  }
  return t('decks.errors.generic')
}

function IssueList({ issues }: { issues: Issue[] }) {
  const { t } = useTranslation()
  return (
    <ul className="issues">
      {issues.map((issue, index) => (
        <li key={index}>{t(`decks.issues.${issue.code}`, { ...issue })}</li>
      ))}
    </ul>
  )
}

function CardTable({
  cards,
  images,
  actions,
}: {
  cards: DeckCard[]
  images: Map<string, CardImages | null>
  actions?: (card: DeckCard) => ReactNode
}) {
  return (
    <table className="cards">
      <tbody>
        {cards.map((card) => (
          <tr key={`${card.board}-${card.name}`}>
            <td>{card.quantity}</td>
            <td>
              <CardName name={card.name} images={images.get(card.name)} />
            </td>
            <td>
              <ManaCost cost={card.mana_cost} />
            </td>
            <td className="hint">{card.type_line}</td>
            {actions && <td className="actions">{actions(card)}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Prices({ cards, images }: { cards: DeckCard[]; images: Map<string, CardImages | null> }) {
  const { t, i18n } = useTranslation()
  let usd = 0
  let eur = 0
  let missing = 0
  for (const card of cards) {
    const found = images.get(card.name)
    if (!found?.usd && !found?.eur) {
      missing += card.quantity
      continue
    }
    usd += Number(found.usd ?? 0) * card.quantity
    eur += Number(found.eur ?? 0) * card.quantity
  }
  if (images.size === 0 || missing === cards.reduce((n, c) => n + c.quantity, 0)) return null
  const money = (value: number, currency: string) =>
    new Intl.NumberFormat(i18n.language, { style: 'currency', currency }).format(value)
  return (
    <p className="prices hint">
      {t(missing ? 'cards.prices' : 'cards.pricesComplete', {
        usd: money(usd, 'USD'),
        eur: money(eur, 'EUR'),
        missing,
      })}
    </p>
  )
}

function initialToken(deckId: string | undefined): string | null {
  if (deckId === undefined) return null
  const fromLink = tokenFromHash(window.location.hash)
  if (fromLink) {
    rememberDeck(deckId, fromLink)
    // Keep the secret out of the address bar once it is stored.
    window.history.replaceState(null, '', window.location.pathname)
    return fromLink
  }
  return tokenFor(deckId)
}

function DeckEditor({ deckId }: { deckId: string | undefined }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const isNew = deckId === undefined

  const [formats, setFormats] = useState<string[]>([])
  const [deck, setDeck] = useState<Deck | null>(null)
  const [form, setForm] = useState<DeckInput>(EMPTY)
  const [token] = useState<string | null>(() => initialToken(deckId))
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const location = useLocation()
  const budgetKey = `mdc.budget.${deckId ?? 'new'}`
  const [budget, setBudgetState] = useState<number | null>(() => {
    const stored = Number(localStorage.getItem(budgetKey))
    return stored > 0 ? stored : null
  })
  function setBudget(value: number | null) {
    setBudgetState(value)
    if (value === null) localStorage.removeItem(budgetKey)
    else localStorage.setItem(budgetKey, String(value))
  }
  const [notice, setNotice] = useState<string | null>(() =>
    (location.state as { created?: boolean } | null)?.created ? t('decks.created') : null,
  )

  useEffect(() => {
    getJson<FormatList>('/api/formats')
      .then((list) => setFormats(list.formats.map((f) => f.id)))
      .catch(() => setFormats([]))
  }, [])

  useEffect(() => {
    if (deckId === undefined) return
    getJson<Deck>(`/api/decks/${deckId}`)
      .then((loaded) => {
        setDeck(loaded)
        setForm({
          name: loaded.name,
          format: loaded.format,
          notes: loaded.notes,
          decklist: loaded.decklist,
        })
      })
      .catch(() => setError(t('decks.errors.deck_not_found')))
  }, [deckId, t])

  const canEdit = isNew || token !== null

  async function save(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    setNotice(null)
    try {
      if (isNew) {
        const created = await createDeck({ ...form })
        void navigate(`/decks/${created.id}`)
      } else if (token) {
        const updated = await sendJson<Deck>(`/api/decks/${deckId}`, 'PUT', form, token)
        setDeck(updated)
        setForm((current) => ({ ...current, decklist: updated.decklist }))
        setNotice(t('decks.saved'))
      }
    } catch (caught) {
      setError(errorMessage(t, caught))
    } finally {
      setSaving(false)
    }
  }

  async function swap(old: DeckCard, replacement: string) {
    if (!deck || !token) return
    setError(null)
    setNotice(null)
    const cards = deck.cards.map((c) => ({
      name: c.board === old.board && c.name === old.name ? replacement : c.name,
      quantity: c.quantity,
      board: c.board,
    }))
    try {
      const updated = await sendJson<Deck>(
        `/api/decks/${deck.id}`,
        'PUT',
        { name: deck.name, format: deck.format, notes: deck.notes, cards },
        token,
      )
      setDeck(updated)
      setForm((current) => ({ ...current, decklist: updated.decklist }))
      setNotice(t('swap.swapped', { old: old.name, card: replacement }))
    } catch (caught) {
      setError(errorMessage(t, caught))
    }
  }

  function swapActions(card: DeckCard): ReactNode {
    if (!deck || !token || deck.format === 'limited' || card.board === 'commander') return null
    if ((card.type_line ?? '').startsWith('Basic')) return null
    return (
      <SwapCard
        key={card.name}
        card={card.name}
        format={deck.format}
        deck={deck.cards.map((c) => c.name)}
        tags={deck.tags}
        colors={[]}
        cheaper={budget !== null}
        onPick={(alternative) => void swap(card, alternative.name)}
      />
    )
  }

  async function remove() {
    if (!deckId || !token || !window.confirm(t('decks.confirmDelete'))) return
    try {
      await sendJson<void>(`/api/decks/${deckId}`, 'DELETE', undefined, token)
      forgetDeck(deckId)
      void navigate('/')
    } catch (caught) {
      setError(errorMessage(t, caught))
    }
  }

  async function copy(text: string, message: string) {
    await navigator.clipboard.writeText(text)
    setNotice(message)
  }

  const origin = window.location.origin
  const viewLink = deck ? `${origin}/decks/${deck.id}` : null
  const editLink = deck && token ? `${viewLink}#edit=${encodeURIComponent(token)}` : null
  const commanders = deck?.cards.filter((c) => c.board === 'commander') ?? []
  const main = deck?.cards.filter((c) => c.board === 'main') ?? []
  const side = deck?.cards.filter((c) => c.board === 'side') ?? []
  const images = useCardImages([...new Set(deck?.cards.map((c) => c.name) ?? [])])

  return (
    <article className="deck-page">
      <h2>{isNew ? t('decks.new') : (deck?.name ?? '…')}</h2>
      {deck?.game_code && (
        <p className="hint">
          {t('games.deckInGame')}{' '}
          <Link to={`/games/${deck.game_code}`}>{deck.game_name ?? deck.game_code}</Link>
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}

      {deck && (
        <section aria-label={t('decks.contents')}>
          {deck.validation && (
            <div className={deck.validation.legal ? 'legal' : 'not-legal'}>
              <p>
                {t(deck.validation.legal ? 'decks.legal' : 'decks.notLegal', {
                  format: t(`formats.names.${deck.format}`),
                })}{' '}
                {t('decks.counts', {
                  main: deck.validation.main_count,
                  side: deck.validation.side_count,
                })}
              </p>
              {!deck.validation.legal && <IssueList issues={deck.validation.issues} />}
            </div>
          )}
          {deck.overview && <GamePlan overview={deck.overview} />}
          <ExportLinks query={`/api/decks/${encodeURIComponent(deck.id)}/export?`} />
          {commanders.length > 0 && (
            <>
              <h3>{t('decks.commander')}</h3>
              <CardTable cards={commanders} images={images} />
            </>
          )}
          <h3>{t('decks.main')}</h3>
          <CardTable cards={main} images={images} actions={swapActions} />
          <Prices cards={deck.cards} images={images} />
          <BudgetCheck cards={deck.cards} images={images} budget={budget} onBudget={setBudget} />
          {budget !== null && token && <p className="hint">{t('budget.swapHint')}</p>}
          {side.length > 0 && (
            <>
              <h3>{t('decks.sideboard')}</h3>
              <CardTable cards={side} images={images} actions={swapActions} />
            </>
          )}
          <Playtest entries={main} />
          {deck.notes && <p className="notes">{deck.notes}</p>}
          <p className="links">
            {viewLink && 'share' in navigator && (
              <>
                <button
                  type="button"
                  onClick={() =>
                    void navigator.share({ title: deck.name, url: viewLink }).catch(() => undefined)
                  }
                >
                  {t('share.share')}
                </button>{' '}
              </>
            )}
            {viewLink && (
              <button type="button" onClick={() => void copy(viewLink, t('decks.viewLinkCopied'))}>
                {t('decks.copyViewLink')}
              </button>
            )}{' '}
            {editLink && (
              <button type="button" onClick={() => void copy(editLink, t('decks.editLinkCopied'))}>
                {t('decks.copyEditLink')}
              </button>
            )}
          </p>
          {editLink && <p className="hint">{t('decks.editLinkHint')}</p>}
        </section>
      )}

      {canEdit && (
        <form className="deck-form" onSubmit={(event) => void save(event)}>
          <h3>{isNew ? t('decks.create') : t('decks.edit')}</h3>
          <label>
            {t('decks.name')}
            <input
              required
              maxLength={200}
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </label>
          <label>
            {t('formats.heading')}
            <select
              value={form.format}
              onChange={(e) => setForm({ ...form, format: e.target.value })}
            >
              {[...formats, 'limited'].map((id) => (
                <option key={id} value={id}>
                  {t(`formats.names.${id}`)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t('decks.decklist')}
            <textarea
              rows={16}
              value={form.decklist}
              placeholder={t('decks.decklistPlaceholder')}
              onChange={(e) => setForm({ ...form, decklist: e.target.value })}
            />
          </label>
          <label>
            {t('decks.notes')}
            <textarea
              rows={3}
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
            />
          </label>
          <p>
            <button type="submit" disabled={saving}>
              {t('decks.save')}
            </button>{' '}
            {!isNew && (
              <button type="button" className="danger" onClick={() => void remove()}>
                {t('decks.delete')}
              </button>
            )}
          </p>
        </form>
      )}
      {!canEdit && deck && <p className="hint">{t('decks.readOnly')}</p>}
    </article>
  )
}

export default function DeckPage() {
  const { deckId } = useParams()
  // Remount per deck so state starts fresh when switching decks.
  return <DeckEditor key={deckId ?? 'new'} deckId={deckId} />
}
