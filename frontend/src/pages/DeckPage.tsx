import { type FormEvent, useEffect, useMemo, useState } from 'react'
import { type TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import {
  ApiError,
  type Collection,
  type Deck,
  type DeckCard,
  type DeckInput,
  type EditSuggestions,
  type FormatList,
  type Issue,
  getJson,
  sendJson,
} from '../api'
import { type CardImages, useCardImages } from '../cardImages'
import BudgetCheck from '../components/BudgetCheck'
import CardName from '../components/CardName'
import CommanderTips, { type AddableCard } from '../components/CommanderTips'
import ExportLinks from '../components/ExportLinks'
import GamePlan from '../components/GamePlan'
import Playtest from '../components/Playtest'
import { type Alternative } from '../components/SwapCard'
import { EditBar, EditSuggestionsPanel, EditableCardList } from '../components/DeckEditing'
import { createDeck } from '../createDeck'
import {
  type Board,
  type DraftCard,
  addCard,
  countCards,
  missingCopies,
  moveCard,
  sameCards,
  setQuantity,
  swapCard,
} from '../deckDraft'
import { useMyCollections } from '../useMyCollections'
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
}: {
  cards: DeckCard[]
  images: Map<string, CardImages | null>
}) {
  const { t } = useTranslation()
  return (
    <table className="cards">
      <tbody>
        {cards.map((card) => {
          const missing = missingCopies(card)
          return (
            <tr key={`${card.board}-${card.name}`}>
              <td>{card.quantity}</td>
              <td>
                <CardName name={card.name} images={images.get(card.name)} />
                {missing > 0 && (
                  <span className="badge missing">
                    {card.owned === 0
                      ? t('collections.notOwned')
                      : t('collections.notOwnedCopies', { count: missing })}
                  </span>
                )}
              </td>
              <td>
                <ManaCost cost={card.mana_cost} />
              </td>
              <td className="hint">{card.type_line}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

const MAX_RECENT = 5

function draftOf(deck: Deck): DraftCard[] {
  return deck.cards.map((card) => ({ ...card }))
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
  // Card changes not saved yet, and the cards just added (for synergy suggestions).
  const [draft, setDraft] = useState<DraftCard[]>([])
  const [recent, setRecent] = useState<string[]>([])
  const [collectionId, setCollectionId] = useState<string | null>(null)
  const [suggestUnowned, setSuggestUnowned] = useState(false)
  const [targets, setTargets] = useState<EditSuggestions | null>(null)
  const [savingCards, setSavingCards] = useState(false)
  const collections = useMyCollections(deck?.collection_id ?? null)

  function loadDeck(loaded: Deck) {
    setDeck(loaded)
    setDraft(draftOf(loaded))
    setRecent([])
    setCollectionId(loaded.collection_id ?? null)
    setSuggestUnowned(loaded.suggest_unowned ?? false)
  }

  useEffect(() => {
    getJson<FormatList>('/api/formats')
      .then((list) => setFormats(list.formats.map((f) => f.id)))
      .catch(() => setFormats([]))
  }, [])

  useEffect(() => {
    if (deckId === undefined) return
    getJson<Deck>(`/api/decks/${deckId}`)
      .then((loaded) => {
        loadDeck(loaded)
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
  const editing = deck !== null && token !== null

  // Copies owned per card of the chosen collection, to mark missing cards while editing.
  const [ownedFor, setOwnedFor] = useState<{ id: string; cards: Map<string, number> } | null>(
    null,
  )
  const owned = ownedFor !== null && ownedFor.id === collectionId ? ownedFor.cards : null
  useEffect(() => {
    if (!editing || collectionId === null) return
    let current = true
    getJson<Collection>(`/api/collections/${collectionId}`)
      .then((found) => {
        if (current)
          setOwnedFor({ id: collectionId, cards: new Map(found.cards.map((c) => [c.name, c.quantity])) })
      })
      .catch(() => undefined)
    return () => {
      current = false
    }
  }, [editing, collectionId])

  const cards: DraftCard[] = useMemo(
    () =>
      draft.map((card) => ({
        ...card,
        owned: collectionId === null ? null : owned ? (owned.get(card.name) ?? 0) : card.owned,
      })),
    [draft, owned, collectionId],
  )
  const dirty =
    deck !== null &&
    (!sameCards(draft, deck.cards) ||
      collectionId !== (deck.collection_id ?? null) ||
      suggestUnowned !== (deck.suggest_unowned ?? false))

  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  function remember(name: string) {
    setRecent((current) => [name, ...current.filter((n) => n !== name)].slice(0, MAX_RECENT))
  }

  function changeQuantity(card: DraftCard, quantity: number) {
    setDraft((current) => setQuantity(current, card.name, card.board, quantity))
  }

  function swapIn(card: DraftCard, alternative: Alternative) {
    setDraft((current) =>
      swapCard(current, card.name, card.board, {
        name: alternative.name,
        mana_cost: alternative.mana_cost,
        mana_value: alternative.mana_value,
        type_line: alternative.type_line,
        scryfall_oracle_id: alternative.scryfall_oracle_id,
        produces: alternative.produces ?? [],
        owned: alternative.owned ?? null,
      }),
    )
    remember(alternative.name)
  }

  function move(card: DraftCard, to: Board) {
    setDraft((current) => moveCard(current, card.name, card.board, to))
  }

  function add(addition: AddableCard) {
    setDraft((current) =>
      addCard(current, {
        name: addition.name,
        quantity: 1,
        board: 'main',
        mana_cost: addition.mana_cost,
        mana_value: addition.mana_value,
        type_line: addition.type_line,
        scryfall_oracle_id: addition.scryfall_oracle_id,
        produces: addition.produces,
        owned: addition.owned,
      }),
    )
    remember(addition.name)
  }

  function cut(name: string) {
    setDraft((current) => {
      const found = current.find((c) => c.name === name && c.board === 'main')
      return found ? setQuantity(current, name, 'main', found.quantity - 1) : current
    })
  }

  function discard() {
    if (!deck) return
    setDraft(draftOf(deck))
    setRecent([])
    setCollectionId(deck.collection_id ?? null)
    setSuggestUnowned(deck.suggest_unowned ?? false)
  }

  async function saveCards() {
    if (!deck || !token) return
    setSavingCards(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await sendJson<Deck>(
        `/api/decks/${deck.id}`,
        'PUT',
        {
          name: deck.name,
          format: deck.format,
          notes: deck.notes,
          cards: draft.map(({ name, quantity, board }) => ({ name, quantity, board })),
          collection_id: collectionId,
          suggest_unowned: suggestUnowned,
        },
        token,
      )
      loadDeck(updated)
      setForm((current) => ({ ...current, decklist: updated.decklist }))
      setNotice(t('decks.saved'))
    } catch (caught) {
      setError(errorMessage(t, caught))
    } finally {
      setSavingCards(false)
    }
  }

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
        loadDeck(updated)
        setForm((current) => ({ ...current, decklist: updated.decklist }))
        setNotice(t('decks.saved'))
      }
    } catch (caught) {
      setError(errorMessage(t, caught))
    } finally {
      setSaving(false)
    }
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
  const shown: DeckCard[] = editing ? cards : (deck?.cards ?? [])
  const commanders = shown.filter((c) => c.board === 'commander')
  const main = shown.filter((c) => c.board === 'main')
  const side = shown.filter((c) => c.board === 'side')
  const counts = countCards(cards)
  const extraNames = [
    ...(targets?.add.map((a) => a.name) ?? []),
    ...(targets?.cut.map((c) => c.name) ?? []),
  ]
  const images = useCardImages([...new Set([...shown.map((c) => c.name), ...extraNames])])
  const swapContext =
    deck && editing
      ? {
          format: deck.format,
          tags: deck.tags,
          collection: collectionId,
          suggestUnowned,
          cheaper: budget !== null,
        }
      : null
  const deckNames = cards.map((c) => c.name)
  const listProps = {
    deckNames,
    images,
    swap: swapContext,
    onQuantity: changeQuantity,
    onSwap: swapIn,
    onMove: move,
  }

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
          {editing && (
            <div className="edit-collection">
              <label>
                {t('editing.collection')}{' '}
                <select
                  value={collectionId ?? ''}
                  onChange={(e) => setCollectionId(e.target.value || null)}
                >
                  <option value="">{t('editing.noCollection')}</option>
                  {(collections ?? []).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                  {collectionId !== null &&
                    collections !== null &&
                    !collections.some((c) => c.id === collectionId) && (
                      <option value={collectionId}>{deck.collection_name ?? collectionId}</option>
                    )}
                </select>
              </label>
              {collectionId !== null && (
                <label>
                  <input
                    type="checkbox"
                    checked={suggestUnowned}
                    onChange={(e) => setSuggestUnowned(e.target.checked)}
                  />{' '}
                  {t('collections.suggestUnowned')}
                </label>
              )}
            </div>
          )}
          {!editing && deck.collection_name && (
            <p className="hint">{t('editing.fromCollection', { name: deck.collection_name })}</p>
          )}
          {commanders.length > 0 && (
            <>
              <h3>{t('decks.commander')}</h3>
              {editing ? (
                <EditableCardList cards={commanders} board="commander" {...listProps} />
              ) : (
                <CardTable cards={commanders} images={images} />
              )}
            </>
          )}
          <h3>{t('decks.main')}</h3>
          {editing ? (
            <EditableCardList cards={main} board="main" {...listProps} />
          ) : (
            <CardTable cards={main} images={images} />
          )}
          {editing && (
            <EditSuggestionsPanel
              format={deck.format}
              cards={cards}
              tags={deck.tags}
              archetype={deck.archetype}
              changed={recent}
              collection={collectionId}
              suggestUnowned={suggestUnowned}
              images={images}
              onResult={setTargets}
              onAdd={add}
              onCut={cut}
            />
          )}
          {editing && deck.format === 'commander' && commanders.length > 0 && (
            <CommanderTips
              commanders={commanders.map((c) => c.name)}
              cards={cards}
              tags={deck.tags.length > 0 ? deck.tags : null}
              archetype={deck.archetype}
              collection={collectionId}
              suggestUnowned={suggestUnowned}
              onAdd={add}
            />
          )}
          <Prices cards={shown} images={images} />
          <BudgetCheck cards={shown} images={images} budget={budget} onBudget={setBudget} />
          {budget !== null && token && <p className="hint">{t('budget.swapHint')}</p>}
          {(side.length > 0 || editing) && (
            <>
              <h3>{t('decks.sideboard')}</h3>
              {editing ? (
                <EditableCardList cards={side} board="side" {...listProps} />
              ) : (
                <CardTable cards={side} images={images} />
              )}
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
          {editing && (
            <EditBar
              counts={counts}
              target={targets?.target_size !== undefined ? targets.target_size + counts.commander : null}
              targetLands={targets?.target_lands ?? null}
              dirty={dirty}
              saving={savingCards}
              showMissing={collectionId !== null}
              onSave={() => void saveCards()}
              onDiscard={discard}
            />
          )}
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
            <button type="submit" disabled={saving || dirty}>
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
      {dirty && <p className="hint">{t('editing.saveFirst')}</p>}
      {!canEdit && deck && <p className="hint">{t('decks.readOnly')}</p>}
    </article>
  )
}

export default function DeckPage() {
  const { deckId } = useParams()
  // Remount per deck so state starts fresh when switching decks.
  return <DeckEditor key={deckId ?? 'new'} deckId={deckId} />
}
