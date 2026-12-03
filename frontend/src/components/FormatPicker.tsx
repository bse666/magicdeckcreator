import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type FormatDetails, type FormatList, getJson } from '../api'

function RuleList({ format }: { format: FormatDetails }) {
  const { t } = useTranslation()
  if (format.commander) {
    return (
      <ul className="rules">
        <li>{t('formats.commanderDeck', { count: format.min_main_deck })}</li>
        <li>{t('formats.commanderSingleton')}</li>
        <li>{t('formats.commanderIdentity')}</li>
      </ul>
    )
  }
  return (
    <ul className="rules">
      <li>{t('formats.minMainDeck', { count: format.min_main_deck })}</li>
      <li>{t('formats.maxSideboard', { count: format.max_sideboard })}</li>
      <li>{t('formats.maxCopies', { count: format.max_copies })}</li>
      {format.rarity && <li>{t(`formats.rarity_${format.rarity}`)}</li>}
      <li>{t(format.rotating ? 'formats.rotating' : 'formats.nonRotating')}</li>
    </ul>
  )
}

function CardNames({ names }: { names: string[] }) {
  const { t } = useTranslation()
  if (names.length === 0) return <p>{t('formats.none')}</p>
  return (
    <ul className="card-names">
      {names.map((name) => (
        <li key={name}>{name}</li>
      ))}
    </ul>
  )
}

interface Props {
  value: string | null
  onChange: (formatId: string) => void
}

export default function FormatPicker({ value, onChange }: Props) {
  const { t, i18n } = useTranslation()
  const [data, setData] = useState<FormatList | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    getJson<FormatList>('/api/formats')
      .then(setData)
      .catch(() => setFailed(true))
  }, [])

  if (failed) return <p role="alert">{t('formats.error')}</p>
  if (!data) return <p>{t('formats.loading')}</p>

  const selected = data.formats.find((f) => f.id === value) ?? null
  const hasCardData = data.formats.some((f) => f.legal_card_count > 0)
  const updated = new Date(data.rules_updated).toLocaleDateString(i18n.language)

  return (
    <section className="formats" aria-labelledby="formats-heading">
      <h2 id="formats-heading">{t('formats.heading')}</h2>
      <div className="format-options" role="radiogroup" aria-labelledby="formats-heading">
        {data.formats.map((format) => (
          <div className="format-option" key={format.id}>
            <button
              type="button"
              role="radio"
              aria-checked={format.id === value}
              aria-describedby={`format-tip-${format.id}`}
              onClick={() => onChange(format.id)}
            >
              {t(`formats.names.${format.id}`)}
            </button>
            <div className="tooltip" role="tooltip" id={`format-tip-${format.id}`}>
              <p>{t(`formats.summaries.${format.id}`)}</p>
              <RuleList format={format} />
              {hasCardData && (
                <p className="counts">
                  {t('formats.banned', { count: format.banned.length })}
                  {format.restricted.length > 0 &&
                    ` · ${t('formats.restricted', { count: format.restricted.length })}`}
                </p>
              )}
            </div>
          </div>
        ))}
      </div>

      {!hasCardData && <p className="hint">{t('formats.noCardData')}</p>}

      {selected && (
        <div className="format-details">
          <h3>{t(`formats.names.${selected.id}`)}</h3>
          <p>{t(`formats.summaries.${selected.id}`)}</p>
          <RuleList format={selected} />
          {hasCardData && (
            <>
              <p>{t('formats.legalCards', { count: selected.legal_card_count })}</p>
              <details>
                <summary>{t('formats.banned', { count: selected.banned.length })}</summary>
                <CardNames names={selected.banned} />
              </details>
              {selected.restricted.length > 0 && (
                <details>
                  <summary>
                    {t('formats.restricted', {
                      count: selected.restricted.length,
                    })}
                  </summary>
                  <CardNames names={selected.restricted} />
                </details>
              )}
            </>
          )}
          <p className="links">
            <a href={selected.official_url} target="_blank" rel="noreferrer">
              {t('formats.officialRules')}
            </a>
            {' · '}
            <a href={data.banned_list_url} target="_blank" rel="noreferrer">
              {t('formats.bannedList')}
            </a>
            {' · '}
            <a href={data.tournament_rules_url} target="_blank" rel="noreferrer">
              {t('formats.tournamentRules')}
            </a>
          </p>
        </div>
      )}
      <p className="hint">{t('formats.rulesUpdated', { date: updated })}</p>
    </section>
  )
}
