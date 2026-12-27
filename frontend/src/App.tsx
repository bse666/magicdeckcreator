import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { BrowserRouter, Link, Route, Routes } from 'react-router'
import { type Health, getJson } from './api'
import BackLink from './components/BackLink'
import FloatingLayer from './components/FloatingLayer'
import CollectionPage from './pages/CollectionPage'
import CommanderPage from './pages/CommanderPage'
import DeckPage from './pages/DeckPage'
import DraftPage from './pages/DraftPage'
import GamePage from './pages/GamePage'
import HomePage from './pages/HomePage'
import JumpstartPage from './pages/JumpstartPage'

export default function App() {
  const { t } = useTranslation()
  const [health, setHealth] = useState<Health | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    getJson<Health>('/api/health')
      .then(setHealth)
      .catch(() => setFailed(true))
  }, [])

  return (
    <BrowserRouter>
      <div className="page">
        <main>
          <h1>
            <Link to="/" className="home-link">
              {t('app.title')}
            </Link>
          </h1>
          <BackLink />
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/commander" element={<CommanderPage />} />
            <Route path="/decks/new" element={<DeckPage />} />
            <Route path="/decks/:deckId" element={<DeckPage />} />
            <Route path="/games/:code" element={<GamePage />} />
            <Route path="/jumpstart" element={<JumpstartPage />} />
            <Route path="/drafts/:draftId" element={<DraftPage />} />
            <Route path="/collections/new" element={<CollectionPage />} />
            <Route path="/collections/:collectionId" element={<CollectionPage />} />
          </Routes>
          <p className="status">
            {health
              ? t('app.status', {
                  status: health.status,
                  version: health.version,
                })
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
      <FloatingLayer />
    </BrowserRouter>
  )
}
