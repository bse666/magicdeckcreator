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

/** Download links; `query` is the export URL up to its parameters, ending in "?" or "&". */
export default function ExportLinks({ query }: { query: string }) {
  const { t } = useTranslation()
  const base = `${query}format=`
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
