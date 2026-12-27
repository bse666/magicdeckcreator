import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type Overview, type PlanText, type Tag, errorCode, sendJson } from '../api'
import { assistantLanguage, useAssistantEnabled } from '../assistant'
import ManaCheck from './ManaCheck'
import { ManaText } from './ManaSymbols'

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

function ClaudePlan({ overview }: { overview: Overview }) {
  const { t, i18n } = useTranslation()
  const enabled = useAssistantEnabled()
  const [state, setState] = useState<{
    loading?: boolean
    paragraphs?: string[]
    error?: string
  }>({})
  if (!enabled) return null

  async function explain() {
    setState({ loading: true })
    try {
      const result = await sendJson<PlanText>('/api/assistant/game-plan', 'POST', {
        overview,
        language: assistantLanguage(i18n.language),
      })
      setState({ paragraphs: result.paragraphs })
    } catch (error) {
      setState({ error: errorCode(error) })
    }
  }

  return (
    <div className="claude-plan">
      {state.paragraphs ? (
        <>
          {state.paragraphs.map((paragraph, i) => (
            <p key={i}>
              <ManaText text={paragraph} />
            </p>
          ))}
          <p className="hint">{t('assistant.generated')}</p>
        </>
      ) : (
        <button
          type="button"
          className="button"
          disabled={state.loading}
          onClick={() => void explain()}
        >
          {state.loading ? t('assistant.working') : t('assistant.explainPlan')}
        </button>
      )}
      {state.error && (
        <p role="alert">
          {t(`assistant.errors.${state.error}`, { defaultValue: t('assistant.errors.generic') })}
        </p>
      )}
    </div>
  )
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
        {overview.commanders?.map((note) => (
          <div key={note.name} style={{ display: 'contents' }}>
            <dt>{t('builder.commander')}</dt>
            <dd>
              {t('plan.commander', { name: note.name, mana: note.mana_value })}{' '}
              {note.themes.length > 0 &&
                t('plan.commanderThemes', { themes: list(note.themes.map(tagLabel), i18n.language) })}{' '}
              {note.support.length > 0 &&
                t('plan.commanderSupport', { cards: list(note.support, i18n.language) })}
            </dd>
          </div>
        ))}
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
      <ClaudePlan key={JSON.stringify(overview)} overview={overview} />
      {showCurve && <Curve curve={overview.curve} />}
      {overview.mana && <ManaCheck check={overview.mana} />}
    </section>
  )
}
