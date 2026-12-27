import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  type Archetype,
  type CommanderAdvice,
  type CommanderTip,
  type CommanderTipsResult,
  type Tag,
  type TipReason,
  errorCode,
  sendJson,
} from '../api'
import { assistantLanguage, useAssistantEnabled } from '../assistant'
import { type CardImages, useCardImages } from '../cardImages'
import { euro } from '../money'
import { useTagLabel } from '../tags'
import CardName from './CardName'
import { ManaCost, ManaText } from './ManaSymbols'

/** The card fields a deck needs to take a suggested card in. */
export type AddableCard = Pick<
  CommanderTip,
  | 'name'
  | 'mana_cost'
  | 'mana_value'
  | 'type_line'
  | 'scryfall_oracle_id'
  | 'produces'
  | 'owned'
>

interface Props {
  commanders: string[]
  // The deck so far, with changes that are not saved yet.
  cards: { name: string; quantity: number; board: 'main' | 'side' | 'commander' }[]
  // Themes to give tips for; null takes them from the commanders' texts.
  tags: Tag[] | null
  archetype?: Archetype | null
  collection: string | null
  suggestUnowned: boolean
  onAdd: (card: AddableCard) => void
  onResult?: (result: CommanderTipsResult) => void
}

const DEBOUNCE_MS = 400
const CARDS_PER_GROUP = 8
// Groups shown open at first; the others only show their heading.
const OPEN_GROUPS = 2

function TipRow({
  card,
  images,
  explanation,
  onAdd,
}: {
  card: CommanderTip
  images: CardImages | null | undefined
  explanation?: string
  onAdd: () => void
}) {
  const { t, i18n } = useTranslation()
  const tagLabel = useTagLabel()
  const label = images?.local_name ?? card.name
  function reason({ code, kind, value, role }: TipReason): string {
    if (code === 'role') return t('editing.reasons.role', { role: t(`editing.roles.${role}`) })
    const tag = kind && value ? tagLabel({ kind, value }) : ''
    return t(`commander.tips.reasons.${code}`, { tag })
  }
  return (
    <li className="suggestion">
      <button
        type="button"
        className="suggestion-action"
        aria-label={t('commander.tips.add', { card: label })}
        onClick={onAdd}
      >
        +
      </button>
      <span className="suggestion-text">
        <CardName name={card.name} images={images} /> <ManaCost cost={card.mana_cost} />
        <span className="hint">
          {' '}
          {card.type_line}
          {card.price_eur != null && ` · ${euro(card.price_eur, i18n.language)}`}
        </span>
        {explanation && (
          <span className="suggestion-reasons">
            <ManaText text={explanation} />
          </span>
        )}
        {card.reasons.length > 0 && (
          <span className="hint suggestion-reasons">{card.reasons.map(reason).join(' · ')}</span>
        )}
        {card.owned === 0 && <span className="badge missing">{t('collections.notOwned')}</span>}
      </span>
    </li>
  )
}

/** Claude's choice from the tips (and beyond), when the server has an API key. */
function ClaudePicks({
  body,
  inDeck,
  onAdd,
}: {
  body: string
  inDeck: Set<string>
  onAdd: (card: AddableCard) => void
}) {
  const { t, i18n } = useTranslation()
  const enabled = useAssistantEnabled()
  const [state, setState] = useState<{
    loading?: boolean
    advice?: CommanderAdvice
    error?: string
  }>({})
  const images = useCardImages(state.advice?.picks.map((p) => p.name) ?? [])
  if (!enabled) return null

  async function ask() {
    setState((current) => ({ advice: current.advice, loading: true }))
    try {
      const advice = await sendJson<CommanderAdvice>('/api/assistant/commander-tips', 'POST', {
        ...(JSON.parse(body) as object),
        language: assistantLanguage(i18n.language),
      })
      setState({ advice })
    } catch (error) {
      setState((current) => ({ advice: current.advice, error: errorCode(error) }))
    }
  }

  const picks = state.advice?.picks.filter((p) => !inDeck.has(p.name)) ?? []
  return (
    <div className="claude-picks">
      <button type="button" className="button" disabled={state.loading} onClick={() => void ask()}>
        {state.loading
          ? t('assistant.working')
          : t(state.advice ? 'commander.claude.again' : 'commander.claude.ask')}
      </button>
      {!state.advice && <p className="hint">{t('commander.claude.hint')}</p>}
      {state.error && (
        <p role="alert">
          {t(`assistant.errors.${state.error}`, { defaultValue: t('assistant.errors.generic') })}
        </p>
      )}
      {state.advice && (
        <>
          <h4>{t('commander.claude.heading')}</h4>
          <p>
            <ManaText text={state.advice.strategy} />
          </p>
          {state.advice.picks.length === 0 && (
            <p className="hint">{t('commander.claude.empty')}</p>
          )}
          <ul className="suggestion-list">
            {picks.map((pick) => (
              <TipRow
                key={pick.name}
                card={pick}
                images={images.get(pick.name)}
                explanation={pick.explanation}
                onAdd={() => onAdd(pick)}
              />
            ))}
          </ul>
          <p className="hint">{t('commander.claude.note')}</p>
        </>
      )}
    </div>
  )
}

/** Cards that fit the commander, grouped by why; fetched again after deck changes. */
export default function CommanderTips({
  commanders,
  cards,
  tags,
  archetype,
  collection,
  suggestUnowned,
  onAdd,
  onResult,
}: Props) {
  const { t } = useTranslation()
  const tagLabel = useTagLabel()
  const [state, setState] = useState<{
    body: string
    result: CommanderTipsResult | null
    error?: string
  }>()
  const body = JSON.stringify({
    commanders,
    cards: cards
      .filter((c) => c.board === 'main')
      .map(({ name, quantity }) => ({ name, quantity })),
    tags,
    archetype: archetype ?? null,
    limit: CARDS_PER_GROUP,
    collection,
    suggest_unowned: Boolean(collection) && suggestUnowned,
  })
  useEffect(() => {
    let current = true
    const timer = window.setTimeout(() => {
      sendJson<CommanderTipsResult>('/api/commanders/tips', 'POST', JSON.parse(body))
        .then((result) => {
          if (!current) return
          setState({ body, result })
          onResult?.(result)
        })
        .catch(
          (error: unknown) => current && setState({ body, result: null, error: errorCode(error) }),
        )
    }, DEBOUNCE_MS)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [body, onResult])

  const inDeck = new Set(cards.map((c) => c.name))
  const groups = (state?.result?.groups ?? [])
    .map((group) => ({ ...group, cards: group.cards.filter((c) => !inDeck.has(c.name)) }))
    .filter((group) => group.cards.length > 0)
  const images = useCardImages([
    ...commanders,
    ...groups.flatMap((group) => group.cards.map((c) => c.name)),
  ])
  const loading = state?.body !== body
  const names = commanders.map((name) => images.get(name)?.local_name ?? name).join(' + ')
  return (
    <section
      className="commander-tips edit-suggestions"
      aria-busy={loading}
      aria-labelledby="commander-tips-heading"
    >
      <h3 id="commander-tips-heading">
        {t('commander.tips.heading', { name: names })}{' '}
        {loading && state && <span className="hint">{t('editing.updating')}</span>}
      </h3>
      <p className="hint">{t('commander.tips.intro')}</p>
      {!state && <p className="hint">{t('commander.tips.loading')}</p>}
      {state?.error && (
        <p role="alert">
          {t(state.error === 'unknown_commander' ? 'commander.unknown' : 'decks.errors.generic', {
            name: names,
          })}
        </p>
      )}
      {state?.result && (
        <ClaudePicks key={commanders.join('|')} body={body} inDeck={inDeck} onAdd={onAdd} />
      )}
      {state?.result && groups.length === 0 && (
        <p className="hint">{t('commander.tips.empty')}</p>
      )}
      {groups.map((group, i) => (
        <details
          key={group.tag ? `${group.tag.kind}:${group.tag.value}` : group.id}
          open={i < OPEN_GROUPS}
        >
          <summary>
            {t(`commander.tips.groups.${group.id}`, { tag: group.tag ? tagLabel(group.tag) : '' })}
            {group.have !== null && group.need !== null && (
              <span className="hint">
                {' '}
                · {t('commander.tips.haveNeed', { have: group.have, need: group.need })}
              </span>
            )}
          </summary>
          <ul className="suggestion-list">
            {group.cards.map((card) => (
              <TipRow
                key={card.name}
                card={card}
                images={images.get(card.name)}
                onAdd={() => onAdd(card)}
              />
            ))}
          </ul>
        </details>
      ))}
    </section>
  )
}
