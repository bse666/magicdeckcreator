import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { type BuildResult, type BuiltCard, type Tag, type Variant } from '../api'
import { type CardImages, useCardImages } from '../cardImages'
import { useCardZoom } from '../cardZoom'
import { createDeck } from '../createDeck'
import { euro } from '../money'
import CardGroups from './CardGroups'
import CardName from './CardName'
import GamePlan, { Curve } from './GamePlan'
import Playtest from './Playtest'
import SwapCard from './SwapCard'
import { ColorSymbols, ManaCost } from './ManaSymbols'

function VariantView({
  variant,
  tagLabel,
  format,
  tags,
  collection,
  suggestUnowned,
  budget,
}: Props & { variant: Variant }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)
  const stats = variant.stats
  const [cards, setCards] = useState<BuiltCard[]>(variant.cards)
  const edited = cards !== variant.cards
  const commander = cards.find((c) => c.board === 'commander')
  const commanderImages = useCardImages(commander ? [commander.name] : [])

  async function save() {
    setSaving(true)
    setFailed(false)
    try {
      const created = await createDeck({
        name: t('builder.deckName', {
          tags: tagLabel,
          archetype: t(`builder.archetypes.${variant.archetype}`),
        }),
        format,
        notes: '',
        cards: cards.map(({ name, quantity, board }) => ({
          name,
          quantity,
          board,
        })),
        tags,
        archetype: variant.archetype,
        collection_id: collection ?? null,
        suggest_unowned: Boolean(collection) && suggestUnowned,
      })
      void navigate(`/decks/${created.id}`)
    } catch {
      setFailed(true)
      setSaving(false)
    }
  }

  return (
    <div className="variant">
      {commander && (
        <p className="commander">
          {t('builder.commander')}:{' '}
          <strong>
            <CardName name={commander.name} images={commanderImages.get(commander.name)} />
          </strong>{' '}
          <ManaCost cost={commander.mana_cost} />
        </p>
      )}
      <p>{t(`builder.descriptions.${variant.archetype}`)}</p>
      <ul className="stats">
        <li>
          {t('builder.colors', {
            colors: variant.colors.map((c) => t(`themes.colorNames.${c}`)).join(', '),
          })}{' '}
          <ColorSymbols colors={variant.colors} />
        </li>
        <li>
          {t('builder.counts', {
            spells: stats.spells,
            lands: stats.lands,
            creatures: stats.creatures,
          })}
        </li>
        <li>
          {t('builder.averageMv', {
            value: stats.average_mana_value.toFixed(2),
          })}
        </li>
        <li>{t('builder.themeCards', { count: stats.theme_cards })}</li>
        {stats.price_eur != null && (
          <li className={variant.over_budget ? 'over-budget' : undefined}>
            {t(
              collection
                ? variant.over_budget
                  ? 'budget.overOwned'
                  : 'budget.withinOwned'
                : variant.over_budget
                  ? 'budget.over'
                  : 'budget.within',
              {
              price: euro(stats.price_eur, i18n.language),
              limit: budget ? euro(budget, i18n.language) : '',
              },
            )}
          </li>
        )}
        <li>
          {Object.entries(stats.functions)
            .filter(([role]) => role !== 'creature')
            .map(([role, count]) => t(`builder.functions.${role}`, { count }))
            .join(' · ')}
        </li>
      </ul>
      <Curve curve={stats.curve} />
      <GamePlan overview={variant.overview} showCurve={false} />
      {variant.unowned_cards > 0 && (
        <p className="unowned-summary">
          {t('collections.unownedSummary', { count: variant.unowned_cards })}
          {variant.unowned_price_eur != null &&
            variant.unowned_price_eur > 0 &&
            ` ${t('collections.unownedPrice', { price: euro(variant.unowned_price_eur, i18n.language) })}`}
        </p>
      )}
      {stats.theme_cards === 0 && <p className="hint">{t('builder.noThemeCards')}</p>}
      {variant.missing_cards > 0 && (
        <p className="hint">{t('builder.missingCards', { count: variant.missing_cards })}</p>
      )}
      {variant.validation && !variant.validation.legal && (
        <p className="not-legal">{t('builder.notLegal')}</p>
      )}
      {edited && <p className="hint">{t('swap.edited')}</p>}
      <CardGroups
        cards={cards
          .filter((c) => c.board !== 'commander')
          .map((c) => ({
            ...c,
            highlight: c.theme.length > 0,
            note:
              c.missing && c.missing > 0
                ? c.missing >= c.quantity
                  ? t('collections.notOwned')
                  : t('collections.notOwnedCopies', { count: c.missing })
                : undefined,
          }))}
        actions={(card) =>
          card.type_line.startsWith('Basic') ? null : (
            <SwapCard
              key={card.name}
              card={card.name}
              format={format}
              deck={cards.map((c) => c.name)}
              tags={tags}
              colors={variant.colors}
              collection={collection}
              suggestUnowned={suggestUnowned}
              cheaper={budget != null}
              onPick={(alternative) =>
                setCards(
                  cards.map((c) =>
                    c.name === card.name
                      ? {
                          ...c,
                          ...alternative,
                          quantity: c.quantity,
                          board: c.board,
                          // Copies the collection lacks after the swap.
                          missing:
                            alternative.owned == null
                              ? 0
                              : Math.max(c.quantity - alternative.owned, 0),
                        }
                      : c,
                  ),
                )
              }
            />
          )
        }
      />
      <p className="hint">{t('builder.themeHint')}</p>
      <Playtest entries={cards.filter((c) => c.board === 'main')} />
      <button type="button" className="button" disabled={saving} onClick={() => void save()}>
        {t('builder.save')}
      </button>
      {failed && <p role="alert">{t('decks.errors.generic')}</p>}
    </div>
  )
}

interface Props {
  tagLabel: string
  format: string
  tags: Tag[]
  // Build and swap only with cards of this collection.
  collection?: string | null
  // With a collection: cards it lacks may be suggested too (marked as missing).
  suggestUnowned?: boolean
  // Budget mode: price limit in EUR for the deck.
  budget?: number | null
}

function CommanderChoice({
  name,
  images,
  disabled,
  onPick,
}: {
  name: string
  images: CardImages | null | undefined
  disabled?: boolean
  onPick: () => void
}) {
  const { t } = useTranslation()
  const zoom = useCardZoom(name, images)
  return (
    <button
      type="button"
      {...zoom}
      disabled={disabled}
      aria-label={t('builder.useCommander', { name })}
      onClick={onPick}
    >
      {images?.local_name && images.local_name !== name ? images.local_name : name}
    </button>
  )
}

// A number per build result, so a new result (e.g. another commander) remounts the variant.
const resultIds = new WeakMap<BuildResult, number>()
let nextResultId = 1
function resultId(result: BuildResult): number {
  let id = resultIds.get(result)
  if (id === undefined) {
    id = nextResultId++
    resultIds.set(result, id)
  }
  return id
}

interface VariantsProps extends Props {
  result: BuildResult
  // Rebuild around another commander (commander format only).
  onCommander?: (name: string) => void
  busy?: boolean
}

export default function DeckVariants({ result, onCommander, busy, ...props }: VariantsProps) {
  const { t } = useTranslation()
  const [active, setActive] = useState(0)
  const variant = result.variants[Math.min(active, result.variants.length - 1)]
  const others = result.commander_options.slice(1)
  const optionImages = useCardImages(others.map((o) => o.name))
  return (
    <section className="variants" aria-labelledby="variants-heading">
      <h3 id="variants-heading">{t('builder.variantsHeading')}</h3>
      {onCommander && others.length > 0 && (
        <div className="commander-options">
          <p>{t('builder.otherCommanders')}</p>
          <ul className="chips">
            {others.map((option) => (
              <li key={option.name}>
                <CommanderChoice
                  name={option.name}
                  images={optionImages.get(option.name)}
                  disabled={busy}
                  onPick={() => onCommander(option.name)}
                />
              </li>
            ))}
          </ul>
        </div>
      )}
      <div role="tablist" className="tabs">
        {result.variants.map((v, i) => (
          <button
            key={v.archetype}
            type="button"
            role="tab"
            aria-selected={i === active}
            onClick={() => setActive(i)}
          >
            {t(`builder.archetypes.${v.archetype}`)}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        <VariantView
          key={`${resultId(result)}|${variant.archetype}`}
          variant={variant}
          {...props}
        />
      </div>
    </section>
  )
}
