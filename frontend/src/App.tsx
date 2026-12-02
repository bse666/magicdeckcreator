import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

interface Health {
  status: string
  version: string
  llm_enabled: boolean
}

export default function App() {
  const { t } = useTranslation()
  const [health, setHealth] = useState<Health | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    fetch('/api/health')
      .then((r) => (r.ok ? (r.json() as Promise<Health>) : Promise.reject(new Error(r.statusText))))
      .then(setHealth)
      .catch(() => setFailed(true))
  }, [])

  return (
    <div className="page">
      <main>
        <h1>{t('app.title')}</h1>
        <p>{t('app.tagline')}</p>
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
