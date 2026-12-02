import { useTranslation } from 'react-i18next'
import type { Overview, Tag } from '../api'

export function Curve({ curve }: { curve: Record<string, number> }) {
  const { t } = useTranslation()
  const max = Math.max(1, ...Object.values(curve))
  return (
    <div className="curve" role="img" aria-label={t('builder.curveLabel')}>
      {Object.entries(curve).map(([mv, count]) => (
        <div key={mv} className="curve-bar">
          <span className="curve-count">{count}</span>
          <span className="curve-fill" style={{ height: `${(count / max) * 4}rem` }} />
          <span className="curve-mv">{mv === '6' ? '6+' : mv}</span>
        </div>
      ))}
    </div>
  )
}

function list(names: string[], locale: string) {
  return new Intl.ListFormat(locale, { style: 'long', type: 'conjunction' }).format(names)
}

export default function GamePlan({
  overview,
  showCurve = true,
}: {
  overview: Overview
  showCurve?: boolean
}) {
  const { t, i18n } = useTranslation()
  const tagLabel = (tag: Tag) =>
    tag.kind === 'theme' ? t(`themes.names.${tag.value}`, { defaultValue: tag.value }) : tag.value
  const phases = [
    ['early', overview.early],
    ['mid', overview.mid],
    ['late', overview.late],
  ] as const
  const interaction = Object.entries(overview.interaction).filter(([, count]) => count > 0)

  return (
    <section className="game-plan" aria-labelledby="game-plan-heading">
      <h3 id="game-plan-heading">{t('plan.heading')}</h3>
      <p>
        <strong>{t(`builder.archetypes.${overview.archetype}`)}</strong>
        {overview.archetype_inferred && ` (${t('plan.inferred')})`}:{' '}
        {t(`builder.descriptions.${overview.archetype}`)}
      </p>
      <dl>
        {phases.map(([phase, names]) =>
          names.length > 0 ? (
            <div key={phase} style={{ display: 'contents' }}>
              <dt>{t(`plan.phases.${phase}`)}</dt>
              <dd>
                {t(`plan.phaseText.${overview.archetype}.${phase}`, {
                  cards: list(names, i18n.language),
                })}
              </dd>
            </div>
          ) : null,
        )}
        {overview.key_cards.length > 0 && (
          <>
            <dt>{t('plan.keyCards')}</dt>
            <dd>{list(overview.key_cards, i18n.language)}</dd>
          </>
        )}
        {interaction.length > 0 && (
          <>
            <dt>{t('plan.interaction')}</dt>
            <dd>
              {interaction
                .map(([kind, count]) => t(`builder.functions.${kind}`, { count }))
                .join(' · ')}
            </dd>
          </>
        )}
        <dt>{t('plan.mulligan')}</dt>
        <dd>
          {t('plan.mulliganText', {
            min: overview.keep_lands_min,
            max: overview.keep_lands_max,
            lands: overview.lands,
          })}
        </dd>
      </dl>
      {overview.synergies.length > 0 && (
        <>
          <h4>{t('plan.synergies')}</h4>
          <ul>
            {overview.synergies.map((synergy) => (
              <li key={`${synergy.kind}:${synergy.value}`}>
                <strong>{tagLabel(synergy)}:</strong>{' '}
                {[
                  synergy.members.length > 0 &&
                    t('plan.members', { cards: list(synergy.members, i18n.language) }),
                  synergy.enablers.length > 0 &&
                    t('plan.enablers', { cards: list(synergy.enablers, i18n.language) }),
                  synergy.payoffs.length > 0 &&
                    t('plan.payoffs', { cards: list(synergy.payoffs, i18n.language) }),
                ]
                  .filter(Boolean)
                  .join(' ')}
              </li>
            ))}
          </ul>
        </>
      )}
      {showCurve && <Curve curve={overview.curve} />}
    </section>
  )
}
