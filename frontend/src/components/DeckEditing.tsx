import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  type Archetype,
  type EditAddition,
  type EditReason,
  type EditSuggestions,
  type Tag,
  sendJson,
} from '../api'
import { type CardImages } from '../cardImages'
import { type Board, type DraftCard, type DraftCounts, isBasicLand, missingCopies } from '../deckDraft'
import { euro } from '../money'
import CardName from './CardName'
import { ManaCost } from './ManaSymbols'
import SwapCard, { type Alternative } from './SwapCard'

export interface SwapContext {
  format: string
  tags: Tag[]
  collection: string | null
  suggestUnowned: boolean
  cheaper: boolean
}

interface ListProps {
  cards: DraftCard[]
  board: Board
  // Names of every card in the deck (not suggested as swaps).
  deckNames: string[]
  images: Map<string, CardImages | null>
  swap: SwapContext | null
  onQuantity: (card: DraftCard, quantity: number) => void
  onSwap: (card: DraftCard, alternative: Alternative) => void
  onMove: (card: DraftCard, to: Board) => void
}

/** Card rows with touch-friendly buttons to change counts, swap, move and remove cards. */
export function EditableCardList({
  cards,
  board,
  deckNames,
  images,
  swap,
  onQuantity,
  onSwap,
  onMove,
}: ListProps) {
  const { t } = useTranslation()
  if (cards.length === 0) return <p className="hint">{t('editing.empty')}</p>
  return (
    <ul className="edit-list">
      {cards.map((card) => {
        const missing = missingCopies(card)
        const label = images.get(card.name)?.local_name ?? card.name
        const canSwap =
          swap !== null && board !== 'commander' && !isBasicLand(card) && swap.format !== 'limited'
        return (
          <li key={`${card.board}-${card.name}`} className="edit-row">
            <div className="edit-card">
              <span className="edit-name">
                <CardName name={card.name} images={images.get(card.name)} />
              </span>{' '}
              <ManaCost cost={card.mana_cost} />
              <span className="hint edit-type">{card.type_line}</span>
              {missing > 0 && (
                <span className="badge missing">
                  {card.owned === 0
                    ? t('collections.notOwned')
                    : t('collections.notOwnedCopies', { count: missing })}
                </span>
              )}
            </div>
            <div className="edit-controls">
              {board !== 'commander' && (
                <span className="stepper" role="group" aria-label={t('editing.count', { card: label })}>
                  <button
                    type="button"
                    aria-label={t('editing.less', { card: label })}
                    onClick={() => onQuantity(card, card.quantity - 1)}
                  >
                    −
                  </button>
                  <output aria-live="polite">{card.quantity}</output>
                  <button
                    type="button"
                    aria-label={t('editing.more', { card: label })}
                    onClick={() => onQuantity(card, card.quantity + 1)}
                  >
                    +
                  </button>
                </span>
              )}
              {canSwap && (
                <SwapCard
                  card={card.name}
                  format={swap.format}
                  deck={deckNames}
                  tags={swap.tags}
                  colors={[]}
                  collection={swap.collection}
                  suggestUnowned={swap.suggestUnowned}
                  cheaper={swap.cheaper}
                  onPick={(alternative) => onSwap(card, alternative)}
                />
              )}
              {board !== 'commander' && (
                <button
                  type="button"
                  className="edit-move"
                  aria-label={t(board === 'main' ? 'editing.toSide' : 'editing.toMain', {
                    card: label,
                  })}
                  title={t(board === 'main' ? 'editing.toSide' : 'editing.toMain', { card: label })}
                  onClick={() => onMove(card, board === 'main' ? 'side' : 'main')}
                >
                  {board === 'main' ? '↓' : '↑'}
                </button>
              )}
              <button
                type="button"
                className="edit-remove"
                aria-label={t('editing.remove', { card: label })}
                title={t('editing.remove', { card: label })}
                onClick={() => onQuantity(card, 0)}
              >
                ✕
              </button>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

interface BarProps {
  counts: DraftCounts
  target: number | null
  targetLands: number | null
  dirty: boolean
  saving: boolean
  showMissing: boolean
  onSave: () => void
  onDiscard: () => void
}

/** Sticky bar at the bottom of the screen: live counts, save and discard. */
export function EditBar({
  counts,
  target,
  targetLands,
  dirty,
  saving,
  showMissing,
  onSave,
  onDiscard,
}: BarProps) {
  const { t } = useTranslation()
  const main = counts.main + counts.commander
  return (
    <div className={`edit-bar${dirty ? ' dirty' : ''}`} role="region" aria-label={t('editing.bar')}>
      <p className="edit-counts">
        <span className={target !== null && main !== target ? 'off' : undefined}>
          {target !== null
            ? t('editing.mainOf', { count: main, target })
            : t('editing.main', { count: main })}
        </span>
        <span>
          {targetLands !== null
            ? t('editing.landsOf', { count: counts.lands, target: targetLands })
            : t('editing.lands', { count: counts.lands })}
        </span>
        {counts.side > 0 && <span>{t('editing.side', { count: counts.side })}</span>}
        {showMissing && counts.missing > 0 && (
          <span className="off">{t('editing.missing', { count: counts.missing })}</span>
        )}
      </p>
      {dirty && (
        <p className="edit-actions">
          <button type="button" onClick={onDiscard} disabled={saving}>
            {t('editing.discard')}
          </button>
          <button type="button" className="primary" onClick={onSave} disabled={saving}>
            {saving ? t('editing.saving') : t('editing.save')}
          </button>
        </p>
      )}
    </div>
  )
}

interface SuggestionProps {
  format: string
  cards: DraftCard[]
  tags: Tag[]
  archetype: Archetype | null
  // Cards just added or swapped in, newest first.
  changed: string[]
  collection: string | null
  suggestUnowned: boolean
  images: Map<string, CardImages | null>
  onResult: (result: EditSuggestions | null) => void
  onAdd: (card: EditAddition) => void
  onCut: (name: string) => void
}

const DEBOUNCE_MS = 500
const SUGGESTION_LIMIT = 8

function reasonText(t: ReturnType<typeof useTranslation>['t'], reason: EditReason): string {
  if (reason.code === 'role' && reason.value)
    return t('editing.reasons.role', { role: t(`editing.roles.${reason.value}`) })
  return t(`editing.reasons.${reason.code}`, { card: reason.value })
}

/** Cards to add or cut, fetched again shortly after every change. */
export function EditSuggestionsPanel({
  format,
  cards,
  tags,
  archetype,
  changed,
  collection,
  suggestUnowned,
  images,
  onResult,
  onAdd,
  onCut,
}: SuggestionProps) {
  const { t, i18n } = useTranslation()
  const [result, setResult] = useState<EditSuggestions | null>(null)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const request = useRef(0)
  const body = JSON.stringify({
    format,
    cards: cards.map(({ name, quantity, board }) => ({ name, quantity, board })),
    tags,
    archetype,
    changed,
    limit: SUGGESTION_LIMIT,
    collection,
    suggest_unowned: Boolean(collection) && suggestUnowned,
  })
  useEffect(() => {
    if (format === 'limited') return
    const id = ++request.current
    const timer = window.setTimeout(() => {
      setLoading(true)
      sendJson<EditSuggestions>('/api/builder/edit-suggestions', 'POST', JSON.parse(body))
        .then((found) => {
          if (id !== request.current) return
          setResult(found)
          setFailed(false)
          onResult(found)
        })
        .catch(() => {
          if (id !== request.current) return
          setFailed(true)
          onResult(null)
        })
        .finally(() => {
          if (id === request.current) setLoading(false)
        })
    }, DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [body, format, onResult])

  if (format === 'limited') return null
  return (
    <section id="edit-suggestions" className="edit-suggestions" aria-busy={loading} aria-labelledby="edit-suggestions-heading">
      <h3 id="edit-suggestions-heading">
        {t('editing.suggestions')} {loading && <span className="hint">{t('editing.updating')}</span>}
      </h3>
      {failed && <p role="alert">{t('decks.errors.generic')}</p>}
      {result && result.needs.length > 0 && (
        <ul className="needs">
          {result.needs.map((need) => (
            <li key={`${need.code}-${need.role ?? ''}`}>
              {t(`editing.needs.${need.code}`, {
                have: need.have,
                need: need.need,
                role: need.role ? t(`editing.roles.${need.role}`) : '',
              })}
            </li>
          ))}
        </ul>
      )}
      {result && result.needs.length === 0 && <p className="hint">{t('editing.balanced')}</p>}
      {result && result.cut.length > 0 && (
        <>
          <h4>{t('editing.cutHeading')}</h4>
          <ul className="suggestion-list">
            {result.cut.map((cut) => (
              <li key={cut.name} className="suggestion">
                <button
                  type="button"
                  className="suggestion-action"
                  aria-label={t('editing.cutOne', { card: cut.name })}
                  onClick={() => onCut(cut.name)}
                >
                  −{cut.quantity}
                </button>
                <span className="suggestion-text">
                  <CardName name={cut.name} images={images.get(cut.name)} />
                  {cut.reasons.length > 0 && (
                    <span className="hint"> · {cut.reasons.map((r) => reasonText(t, r)).join(', ')}</span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      {result && result.add.length > 0 && (
        <>
          <h4>{t('editing.addHeading')}</h4>
          <ul className="suggestion-list">
            {result.add.map((card) => (
              <li key={card.name} className="suggestion">
                <button
                  type="button"
                  className="suggestion-action"
                  aria-label={t('editing.addOne', { card: card.name })}
                  onClick={() => onAdd(card)}
                >
                  +1
                </button>
                <span className="suggestion-text">
                  <CardName name={card.name} images={images.get(card.name)} />{' '}
                  <ManaCost cost={card.mana_cost} />
                  <span className="hint">
                    {' '}
                    {card.type_line}
                    {card.price_eur != null && ` · ${euro(card.price_eur, i18n.language)}`}
                  </span>
                  <span className="hint suggestion-reasons">
                    {card.reasons.map((r) => reasonText(t, r)).join(' · ')}
                  </span>
                  {card.owned === 0 && <span className="badge missing">{t('collections.notOwned')}</span>}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      {result && result.add.length === 0 && <p className="hint">{t('editing.noAdditions')}</p>}
    </section>
  )
}
