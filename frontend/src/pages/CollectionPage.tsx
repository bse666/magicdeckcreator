import { type ChangeEvent, type FormEvent, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError, type Collection, type CollectionCreated, getJson, sendJson } from '../api'
import { collectionToken, forgetCollection, rememberCollection } from '../myCollections'
import { tokenFromHash } from '../myDecks'

const SHOWN = 200
const MAX_FILE = 3_000_000

function errorCode(error: unknown): string {
  if (error instanceof ApiError && error.detail && typeof error.detail === 'object') {
    return String((error.detail as { code?: string }).code ?? 'generic')
  }
  return 'generic'
}

function initialToken(id: string | undefined): string | null {
  if (!id) return null
  const fromLink = tokenFromHash(window.location.hash)
  if (fromLink) {
    rememberCollection(id, fromLink)
    window.history.replaceState(null, '', window.location.pathname)
    return fromLink
  }
  return collectionToken(id)
}

function ImportForm({
  name,
  onSubmit,
  withMode,
  busy,
}: {
  name: string
  onSubmit: (name: string, text: string, mode: 'replace' | 'add') => void
  withMode: boolean
  busy: boolean
}) {
  const { t } = useTranslation()
  const [form, setForm] = useState({ name, text: '', mode: 'add' as 'replace' | 'add' })
  const [fileError, setFileError] = useState(false)

  function readFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    setFileError(false)
    if (!file) return
    if (file.size > MAX_FILE) {
      setFileError(true)
      return
    }
    void file.text().then((text) => setForm((f) => ({ ...f, text })))
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    onSubmit(form.name, form.text, form.mode)
  }

  return (
    <form className="deck-form" onSubmit={submit}>
      <label>
        {t('collections.name')}
        <input
          required
          maxLength={200}
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
      </label>
      <label>
        {t('collections.file')}
        <input type="file" accept=".csv,.txt,.tsv,text/*" onChange={readFile} />
      </label>
      {fileError && <p role="alert">{t('collections.errors.too_large')}</p>}
      <label>
        {t('collections.text')}
        <textarea
          rows={10}
          value={form.text}
          placeholder={t('collections.placeholder')}
          onChange={(e) => setForm({ ...form, text: e.target.value })}
        />
      </label>
      <p className="hint">{t('collections.formats')}</p>
      {withMode && (
        <fieldset>
          <label>
            <input
              type="radio"
              checked={form.mode === 'add'}
              onChange={() => setForm({ ...form, mode: 'add' })}
            />{' '}
            {t('collections.modeAdd')}
          </label>{' '}
          <label>
            <input
              type="radio"
              checked={form.mode === 'replace'}
              onChange={() => setForm({ ...form, mode: 'replace' })}
            />{' '}
            {t('collections.modeReplace')}
          </label>
        </fieldset>
      )}
      <p>
        <button type="submit" disabled={busy}>
          {busy ? t('collections.importing') : t('collections.import')}
        </button>
      </p>
    </form>
  )
}

function CollectionEditor({ id }: { id: string | undefined }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [collection, setCollection] = useState<Collection | null>(null)
  const [token] = useState(() => initialToken(id))
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [filter, setFilter] = useState('')

  useEffect(() => {
    if (!id) return
    getJson<Collection>(`/api/collections/${id}`)
      .then(setCollection)
      .catch(() => setError('collection_not_found'))
  }, [id])

  async function importCards(name: string, text: string, mode: 'replace' | 'add') {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      if (!id) {
        const created = await sendJson<CollectionCreated>('/api/collections', 'POST', {
          name,
          text,
        })
        rememberCollection(created.id, created.edit_token)
        void navigate(`/collections/${created.id}`)
      } else if (token) {
        const updated = await sendJson<Collection>(
          `/api/collections/${id}`,
          'PUT',
          { name, text: text.trim() ? text : null, mode },
          token,
        )
        setCollection(updated)
        setNotice(t('collections.saved'))
      }
    } catch (caught) {
      setError(errorCode(caught))
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    if (!id || !token || !window.confirm(t('collections.confirmDelete'))) return
    try {
      await sendJson<void>(`/api/collections/${id}`, 'DELETE', undefined, token)
      forgetCollection(id)
      void navigate('/')
    } catch (caught) {
      setError(errorCode(caught))
    }
  }

  const query = filter.trim().toLowerCase()
  const matching = collection?.cards.filter((c) => c.name.toLowerCase().includes(query)) ?? []
  const viewLink = id ? `${window.location.origin}/collections/${id}` : null

  return (
    <article className="collection-page">
      <h2>{id ? (collection?.name ?? '…') : t('collections.new')}</h2>
      <p className="hint">{t('collections.intro')}</p>
      {error && (
        <p role="alert">
          {t(`collections.errors.${error}`, { defaultValue: t('decks.errors.generic') })}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      {collection && (
        <section aria-label={t('collections.contents')}>
          <p>
            {t('collections.counts', {
              count: collection.card_count,
              unique: collection.unique_count,
            })}{' '}
            · {new Date(collection.updated_at).toLocaleDateString(i18n.language)}
          </p>
          {collection.unknown.length > 0 && (
            <details>
              <summary>{t('collections.unknown', { count: collection.unknown.length })}</summary>
              <p className="hint">{collection.unknown.join(', ')}</p>
            </details>
          )}
          <p>
            <Link className="button" to={`/?collection=${collection.id}`}>
              {t('collections.buildFrom')}
            </Link>
          </p>
          <label>
            {t('collections.filter')}
            <input type="search" value={filter} onChange={(e) => setFilter(e.target.value)} />
          </label>
          <table className="cards">
            <tbody>
              {matching.slice(0, SHOWN).map((card) => (
                <tr key={card.name}>
                  <td>{card.quantity}</td>
                  <td>{card.name}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {matching.length > SHOWN && (
            <p className="hint">{t('collections.more', { count: matching.length - SHOWN })}</p>
          )}
          {viewLink && (
            <p className="links">
              <button
                type="button"
                onClick={() =>
                  void navigator.clipboard
                    .writeText(viewLink)
                    .then(() => setNotice(t('decks.viewLinkCopied')))
                }
              >
                {t('decks.copyViewLink')}
              </button>{' '}
              {token && (
                <button
                  type="button"
                  onClick={() =>
                    void navigator.clipboard
                      .writeText(`${viewLink}#edit=${encodeURIComponent(token)}`)
                      .then(() => setNotice(t('decks.editLinkCopied')))
                  }
                >
                  {t('decks.copyEditLink')}
                </button>
              )}
            </p>
          )}
        </section>
      )}
      {(!id || token) && (
        <>
          <h3>{id ? t('collections.update') : t('collections.create')}</h3>
          <ImportForm
            key={collection?.id ?? 'new'}
            name={collection?.name ?? t('collections.defaultName')}
            withMode={Boolean(id)}
            busy={busy}
            onSubmit={(name, text, mode) => void importCards(name, text, mode)}
          />
          {id && (
            <p>
              <button type="button" className="danger" onClick={() => void remove()}>
                {t('collections.delete')}
              </button>
            </p>
          )}
        </>
      )}
      {id && !token && collection && <p className="hint">{t('collections.readOnly')}</p>}
    </article>
  )
}

export default function CollectionPage() {
  const { collectionId } = useParams()
  return <CollectionEditor key={collectionId ?? 'new'} id={collectionId} />
}
