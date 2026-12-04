import { useTranslation } from 'react-i18next'
import { type ManaCheck as Check, type ManaIssue } from '../api'
import { ManaSymbol } from './ManaSymbols'

const COLORS = 'WUBRG'

function Suggestion({ issue }: { issue: ManaIssue }) {
  const { t } = useTranslation()
  const diff = Math.abs(Math.round(issue.need - issue.have))
  const color = issue.color ? t(`themes.colorNames.${issue.color}`) : ''
  const problem = t(`mana.issues.${issue.code}`, {
    have: issue.have,
    need: issue.need,
    color,
  })
  let fix: string
  if (issue.code === 'too_few_sources') {
    fix = issue.swap_from
      ? t('mana.fixes.swap', {
          count: diff,
          from: t(`mana.basics.${issue.swap_from}`),
          to: t(`mana.basics.${issue.color}`),
        })
      : t('mana.fixes.fixing', { color })
  } else {
    fix = t(`mana.fixes.${issue.code}`, { count: diff })
  }
  return (
    <li>
      {problem} <span className="hint">{fix}</span>
    </li>
  )
}

/** Land count, color sources and curve warnings, each with a suggestion. */
export default function ManaCheck({ check }: { check: Check }) {
  const { t } = useTranslation()
  const colors = [...COLORS].filter((c) => c in check.required_sources)
  return (
    <div className="mana-check">
      <h4>{t('mana.heading')}</h4>
      <p>
        {t('mana.lands', { count: check.lands, recommended: check.recommended_lands })}
        {colors.length > 0 && ' · '}
        {colors.map((c, i) => (
          <span key={c} className="mana-source">
            {i > 0 && ' · '}
            <ManaSymbol symbol={c} decorative />
            {t('mana.sources', {
              color: t(`themes.colorNames.${c}`),
              have: check.sources[c] ?? 0,
              need: check.required_sources[c] ?? 0,
            })}
          </span>
        ))}
      </p>
      {check.issues.length === 0 ? (
        <p className="hint">{t('mana.ok')}</p>
      ) : (
        <ul className="mana-issues">
          {check.issues.map((issue) => (
            <Suggestion key={`${issue.code}-${issue.color ?? ''}`} issue={issue} />
          ))}
        </ul>
      )}
    </div>
  )
}
