import { useState } from 'react'
import { useTranslation } from 'react-i18next'

const FORMATS = ['arena', 'txt', 'mtgo', 'dec', 'cockatrice', 'moxfield', 'archidekt', 'csv']

export default function ExportLinks({ deckId }: { deckId: string }) {
  const { t } = useTranslation()
  const [format, setFormat] = useState(FORMATS[0])
  return (
    <section className="exports" aria-labelledby="export-heading">
      <h3 id="export-heading">{t('exports.heading')}</h3>
      <label>
        {t('exports.format')}{' '}
        <select value={format} onChange={(event) => setFormat(event.target.value)}>
          {FORMATS.map((id) => (
            <option key={id} value={id}>
              {t(`exports.formats.${id}`)}
            </option>
          ))}
        </select>
      </label>{' '}
      <a
        className="button"
        href={`/api/decks/${encodeURIComponent(deckId)}/export?format=${format}`}
        download
      >
        {t('exports.download')}
      </a>
      <p className="hint">{t(`exports.hints.${format}`)}</p>
    </section>
  )
}
