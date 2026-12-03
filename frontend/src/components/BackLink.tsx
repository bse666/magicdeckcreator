import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate } from 'react-router'

/** A way back on every page but the start page: the previous page, or the start page. */
export default function BackLink() {
  const { t } = useTranslation()
  const location = useLocation()
  const navigate = useNavigate()
  if (location.pathname === '/') return null
  // React Router counts the entries of this app in the browser history.
  const canGoBack = ((window.history.state as { idx?: number } | null)?.idx ?? 0) > 0
  return (
    <nav className="back-link" aria-label={t('nav.label')}>
      {canGoBack ? (
        <button type="button" className="link-button" onClick={() => void navigate(-1)}>
          ← {t('nav.back')}
        </button>
      ) : (
        <Link to="/">← {t('nav.home')}</Link>
      )}
    </nav>
  )
}
