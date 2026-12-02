import { useState } from 'react'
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
  // Keep the selected position, not the option text, so the link only ever uses
  // one of the fixed format ids above.
  const [selected, setSelected] = useState(0)
  const format = FORMATS[selected] ?? FORMATS[0]
  return (
    <section className="exports" aria-labelledby="export-heading">
      <h3 id="export-heading">{t('exports.heading')}</h3>
      <label>
        {t('exports.format')}{' '}
        <select value={selected} onChange={(event) => setSelected(event.target.selectedIndex)}>
          {FORMATS.map((id, index) => (
            <option key={id} value={index}>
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
