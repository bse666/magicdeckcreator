import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type Tag, type TagMatch, sendJson } from '../api'
import { euro } from '../money'
import { ManaCost } from './ManaSymbols'

export interface Alternative {
  name: string
  mana_cost: string | null
  mana_value: number
  type_line: string
  scryfall_oracle_id: string | null
  functions: string[]
  theme: TagMatch[]
  score: number
  price_eur?: number | null
  produces?: string[]
  // Copies in the collection (null without a collection).
  owned?: number | null
}

interface Props {
  card: string
  format: string
  deck: string[]
  tags: Tag[]
  colors: string[]
  collection?: string | null
  // Also suggest cards the collection lacks.
  suggestUnowned?: boolean
  // Budget mode: only suggest cards cheaper than this one.
  cheaper?: boolean
  onPick: (alternative: Alternative) => void
}

const REROLL_FROM = 5

/** Buttons to swap a card for a similar one (chosen from a list) or a random good fit. */
export default function SwapCard({
  card,
  format,
  deck,
  tags,
  colors,
  collection,
  suggestUnowned = false,
  cheaper = false,
  onPick,
}: Props) {
  const { t, i18n } = useTranslation()
  const [options, setOptions] = useState<Alternative[] | null>(null)
  const [open, setOpen] = useState(false)
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState(false)

  async function load(): Promise<Alternative[]> {
    if (options) return options
    setBusy(true)
    setFailed(false)
    try {
      const result = await sendJson<{ alternatives: Alternative[] }>(
        '/api/builder/alternatives',
        'POST',
        {
          format,
          card,
          deck,
          tags,
          colors,
          collection: collection ?? null,
          suggest_unowned: Boolean(collection) && suggestUnowned,
          cheaper,
        },
      )
      setOptions(result.alternatives)
      return result.alternatives
    } catch {
      setFailed(true)
      return []
    } finally {
      setBusy(false)
    }
  }

  async function reroll() {
    const found = await load()
    if (found.length === 0) return
    onPick(found[Math.floor(Math.random() * Math.min(REROLL_FROM, found.length))])
  }

  async function toggle() {
    if (!open) await load()
    setOpen(!open)
  }

  return (
    <span className="swap">
      <button
        type="button"
        className="icon"
        disabled={busy}
        aria-expanded={open}
        aria-label={t('swap.choose', { card })}
        title={t('swap.choose', { card })}
        onClick={() => void toggle()}
      >
        ⇄
      </button>
      <button
        type="button"
        className="icon"
        disabled={busy}
        aria-label={t('swap.reroll', { card })}
        title={t('swap.reroll', { card })}
        onClick={() => void reroll()}
      >
        🎲
      </button>
      {failed && <span role="alert">{t('decks.errors.generic')}</span>}
      {open && options && (
        <ul className="swap-options">
          {options.length === 0 && <li>{t('swap.none')}</li>}
          {options.map((option) => (
            <li key={option.name}>
              <button
                type="button"
                onClick={() => {
                  setOpen(false)
                  onPick(option)
                }}
              >
                {option.name}
              </button>{' '}
              <span className="hint">
                <ManaCost cost={option.mana_cost} /> {option.type_line}
                {option.price_eur != null && ` · ${euro(option.price_eur, i18n.language)}`}
                {option.owned === 0 && ` · ${t('collections.notOwned')}`}
              </span>
            </li>
          ))}
        </ul>
      )}
    </span>
  )
}
