import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { type Tag, type TagMatch, sendJson } from '../api'
import { type CardImages, useCardImages } from '../cardImages'
import { useFloating } from '../floating'
import { euro } from '../money'
import CardPreview from './CardPreview'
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

/** One suggestion: its (localized) name picks it; hovering or focusing shows the card. */
function SwapOption({
  option,
  images,
  onPick,
}: {
  option: Alternative
  images: CardImages | null | undefined
  onPick: () => void
}) {
  const { t, i18n } = useTranslation()
  const preview = useFloating(() =>
    images ? <CardPreview name={option.name} images={images} /> : null,
  )
  const local = images?.local_name && images.local_name !== option.name ? images.local_name : null
  return (
    <li>
      <button type="button" title={local ? option.name : undefined} {...preview} onClick={onPick}>
        {local ?? option.name}
      </button>
      <span className="hint">
        <ManaCost cost={option.mana_cost} /> {option.type_line}
        {option.price_eur != null && ` · ${euro(option.price_eur, i18n.language)}`}
        {option.owned === 0 && ` · ${t('collections.notOwned')}`}
      </span>
    </li>
  )
}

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
  const { t } = useTranslation()
  const [options, setOptions] = useState<Alternative[] | null>(null)
  const [open, setOpen] = useState(false)
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const toggleRef = useRef<HTMLButtonElement>(null)
  const panelRef = useRef<HTMLUListElement>(null)
  const [position, setPosition] = useState<{ left: number; top: number } | null>(null)
  const images = useCardImages(open && options ? options.map((o) => o.name) : [])

  // The list floats above the page (outside the card columns, which would clip it),
  // next to the button and inside the viewport.
  useLayoutEffect(() => {
    if (!open || !toggleRef.current || !panelRef.current) return
    const update = () => {
      if (!toggleRef.current || !panelRef.current) return
      const button = toggleRef.current.getBoundingClientRect()
      const panel = panelRef.current.getBoundingClientRect()
      const margin = 8
      // Below the button, right-aligned with it; above it when there is no room below.
      let top = button.bottom + 4
      if (top + panel.height > window.innerHeight - margin) {
        top = Math.max(margin, button.top - 4 - panel.height)
      }
      const left = Math.min(
        Math.max(margin, button.right - panel.width),
        window.innerWidth - margin - panel.width,
      )
      setPosition({ left: Math.max(margin, left), top })
    }
    update()
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, true)
    return () => {
      window.removeEventListener('resize', update)
      window.removeEventListener('scroll', update, true)
    }
  }, [open, options, images])

  // Close on Escape or a click elsewhere.
  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false)
        toggleRef.current?.focus()
      }
    }
    const onPointer = (event: PointerEvent) => {
      const target = event.target as Node
      if (!panelRef.current?.contains(target) && !toggleRef.current?.contains(target)) {
        setOpen(false)
      }
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onPointer)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onPointer)
    }
  }, [open])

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
        ref={toggleRef}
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
      {open &&
        options &&
        createPortal(
          <ul
            ref={panelRef}
            className="swap-options"
            aria-label={t('swap.choose', { card })}
            style={
              position
                ? { left: position.left, top: position.top }
                : { left: 0, top: 0, visibility: 'hidden' }
            }
          >
            {options.length === 0 && <li>{t('swap.none')}</li>}
            {options.map((option) => (
              <SwapOption
                key={option.name}
                option={option}
                images={images.get(option.name)}
                onPick={() => {
                  setOpen(false)
                  onPick(option)
                }}
              />
            ))}
          </ul>,
          document.body,
        )}
    </span>
  )
}
