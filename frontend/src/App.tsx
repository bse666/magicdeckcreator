import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type Health, getJson } from './api'
import FormatPicker from './components/FormatPicker'

export default function App() {
  const { t } = useTranslation()
  const [health, setHealth] = useState<Health | null>(null)
  const [failed, setFailed] = useState(false)
  const [format, setFormat] = useState<string | null>(null)

  useEffect(() => {
    getJson<Health>('/api/health')
      .then(setHealth)
      .catch(() => setFailed(true))
  }, [])

  return (
    <div className="page">
      <main>
        <h1>{t('app.title')}</h1>
        <p>{t('app.tagline')}</p>
        <FormatPicker value={format} onChange={setFormat} />
        <button type="button" disabled>
          {t('app.openGame')}
        </button>
        <p className="status">
          {health
            ? t('app.status', { status: health.status, version: health.version })
            : failed
              ? t('app.statusUnknown')
              : null}
        </p>
      </main>
      <footer>
        <p>{t('footer.fanContent')}</p>
        <p>{t('footer.sources')}</p>
      </footer>
    </div>
  )
}
