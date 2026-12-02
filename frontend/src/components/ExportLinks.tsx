import { useTranslation } from 'react-i18next'

const FORMATS = [
  'arena',
  'txt',
  'mtgo',
  'dec',
  'cockatrice',
  'moxfield',
  'archidekt',
  'csv',
] as const

export default function ExportLinks({ deckId }: { deckId: string }) {
  const { t } = useTranslation()
  const base = `/api/decks/${encodeURIComponent(deckId)}/export?format=`
  return (
    <section className="exports" aria-labelledby="export-heading">
      <h3 id="export-heading">{t('exports.heading')}</h3>
      <ul>
        {FORMATS.map((id) => (
          <li key={id}>
            <a href={base + id} download>
              {t(`exports.formats.${id}`)}
            </a>{' '}
            <span className="hint">{t(`exports.hints.${id}`)}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
