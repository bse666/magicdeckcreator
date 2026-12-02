import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { type BuildResult, type Tag, type Variant } from '../api'
import { createDeck } from '../createDeck'
import CardGroups from './CardGroups'
import GamePlan, { Curve } from './GamePlan'

function VariantView({ variant, tagLabel, format, tags }: Props & { variant: Variant }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)
  const stats = variant.stats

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
        cards: variant.cards.map(({ name, quantity, board }) => ({
          name,
          quantity,
          board,
        })),
        tags,
        archetype: variant.archetype,
      })
      void navigate(`/decks/${created.id}`)
    } catch {
      setFailed(true)
      setSaving(false)
    }
  }

  return (
    <div className="variant">
      <p>{t(`builder.descriptions.${variant.archetype}`)}</p>
      <ul className="stats">
        <li>
          {t('builder.colors', {
            colors: variant.colors.map((c) => t(`themes.colorNames.${c}`)).join(', '),
          })}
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
        <li>
          {Object.entries(stats.functions)
            .filter(([role]) => role !== 'creature')
            .map(([role, count]) => t(`builder.functions.${role}`, { count }))
            .join(' · ')}
        </li>
      </ul>
      <Curve curve={stats.curve} />
      <GamePlan overview={variant.overview} showCurve={false} />
      {variant.validation && !variant.validation.legal && (
        <p className="not-legal">{t('builder.notLegal')}</p>
      )}
      <CardGroups cards={variant.cards.map((c) => ({ ...c, highlight: c.theme.length > 0 }))} />
      <p className="hint">{t('builder.themeHint')}</p>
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
}

export default function DeckVariants({ result, ...props }: Props & { result: BuildResult }) {
  const { t } = useTranslation()
  const [active, setActive] = useState(0)
  const variant = result.variants[Math.min(active, result.variants.length - 1)]
  return (
    <section className="variants" aria-labelledby="variants-heading">
      <h3 id="variants-heading">{t('builder.variantsHeading')}</h3>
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
        <VariantView key={variant.archetype} variant={variant} {...props} />
      </div>
    </section>
  )
}
