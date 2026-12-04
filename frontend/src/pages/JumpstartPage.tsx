import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import {
  type DealtHand,
  type JumpstartCombined,
  type JumpstartPack,
  type JumpstartProduct,
  errorCode,
  getJson,
  sendJson,
} from '../api'
import CardGroups from '../components/CardGroups'
import ExportLinks from '../components/ExportLinks'
import GamePlan from '../components/GamePlan'
import { ColorSymbols } from '../components/ManaSymbols'

const MAX_PACKS = 3
const MAX_PLAYERS = 16

function packQuery(ids: number[]) {
  return ids.map((id) => `packs=${id}`).join('&')
}

function Colors({ colors }: { colors: string[] }) {
  const { t } = useTranslation()
  return (
    <span className="hint">
      <ColorSymbols colors={colors} />{' '}
      {colors.map((c) => t(`themes.colorNames.${c}`)).join(', ') || t('jumpstart.colorless')}
    </span>
  )
}

function Combined({ ids }: { ids: number[] }) {
  const { t } = useTranslation()
  const query = packQuery(ids)
  const heading = useRef<HTMLHeadingElement>(null)
  const [result, setResult] = useState<{
    query: string
    data: JumpstartCombined | null
  } | null>(null)

  useEffect(() => {
    let current = true
    getJson<JumpstartCombined>(`/api/jumpstart/combined?${query}`)
      .then((data) => current && setResult({ query, data }))
      .catch(() => current && setResult({ query, data: null }))
    return () => {
      current = false
    }
  }, [query])

  const loaded = result?.query === query && result.data !== null
  useEffect(() => {
    if (loaded) heading.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [loaded, query])

  if (result?.query !== query) return <p className="hint">{t('jumpstart.loading')}</p>
  if (result.data === null) return <p role="alert">{t('decks.errors.generic')}</p>
  const deck = result.data
  const total = deck.cards.reduce((sum, c) => sum + c.quantity, 0)
  return (
    <section className="jumpstart-deck" aria-labelledby="jumpstart-deck-heading">
      <h3 id="jumpstart-deck-heading" ref={heading}>
        {deck.name}
      </h3>
      <p>
        {t('jumpstart.deckSummary', { count: total })} <Colors colors={deck.overview.colors} />
      </p>
      <GamePlan overview={deck.overview} />
      <CardGroups cards={deck.cards} />
      <ExportLinks query={`/api/jumpstart/export?${query}&`} />
    </section>
  )
}

function Deal({ products, onShow }: { products: string[]; onShow: (ids: number[]) => void }) {
  const { t } = useTranslation()
  const [names, setNames] = useState('')
  const [perPlayer, setPerPlayer] = useState(2)
  const [hands, setHands] = useState<DealtHand[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const players = names
    .split('\n')
    .map((n) => n.trim())
    .filter(Boolean)
    .slice(0, MAX_PLAYERS)

  async function deal() {
    setError(null)
    try {
      setHands(
        await sendJson<DealtHand[]>('/api/jumpstart/deal', 'POST', {
          players: players.length > 0 ? players : [t('jumpstart.defaultPlayer')],
          products,
          packs_per_player: perPlayer,
        }),
      )
    } catch (failure) {
      setError(errorCode(failure))
    }
  }

  return (
    <div className="jumpstart-deal">
      <label>
        {t('jumpstart.players')}
        <textarea
          rows={4}
          value={names}
          placeholder={t('jumpstart.playersPlaceholder')}
          onChange={(event) => setNames(event.target.value)}
        />
      </label>
      <label>
        {t('jumpstart.perPlayer')}{' '}
        <select value={perPlayer} onChange={(event) => setPerPlayer(Number(event.target.value))}>
          {[1, 2, 3].map((n) => (
            <option key={n} value={n}>
              {n}
            </option>
          ))}
        </select>
      </label>
      <p>
        <button
          type="button"
          className="button"
          disabled={products.length === 0}
          onClick={() => void deal()}
        >
          {t('jumpstart.deal')}
        </button>
      </p>
      {error && (
        <p role="alert">
          {t(`jumpstart.errors.${error}`, { defaultValue: t('decks.errors.generic') })}
        </p>
      )}
      {hands && (
        <ul className="hands">
          {hands.map((hand, i) => (
            <li key={i}>
              <strong>{hand.player}:</strong> {hand.packs.map((pack) => pack.name).join(' + ')}{' '}
              <Colors colors={[...new Set(hand.packs.flatMap((p) => p.colors))]} />{' '}
              <button
                type="button"
                className="link-button"
                onClick={() => onShow(hand.packs.map((p) => p.id))}
              >
                {t('jumpstart.show')}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Choose({ products, onShow }: { products: string[]; onShow: (ids: number[]) => void }) {
  const { t } = useTranslation()
  const [packs, setPacks] = useState<JumpstartPack[] | null>(null)
  const [chosen, setChosen] = useState<number[]>([])

  useEffect(() => {
    let current = true
    getJson<JumpstartPack[]>('/api/jumpstart/packs')
      .then((data) => current && setPacks(data))
      .catch(() => current && setPacks([]))
    return () => {
      current = false
    }
  }, [])

  const themes = useMemo(() => {
    const byTheme = new Map<string, JumpstartPack[]>()
    for (const pack of packs ?? []) {
      if (!products.includes(pack.product_code)) continue
      byTheme.set(pack.theme, [...(byTheme.get(pack.theme) ?? []), pack])
    }
    return [...byTheme.entries()]
  }, [packs, products])

  function toggle(id: number) {
    setChosen(
      chosen.includes(id)
        ? chosen.filter((other) => other !== id)
        : [...chosen, id].slice(-MAX_PACKS),
    )
  }

  if (packs === null) return <p className="hint">{t('jumpstart.loading')}</p>
  return (
    <div className="jumpstart-choose">
      <p className="hint">{t('jumpstart.chooseHint', { count: MAX_PACKS })}</p>
      <p>
        <button
          type="button"
          className="button"
          disabled={chosen.length === 0}
          onClick={() => onShow(chosen)}
        >
          {t('jumpstart.showChosen', { count: chosen.length })}
        </button>
      </p>
      <ul className="pack-list">
        {themes.map(([theme, themePacks]) => (
          <li key={theme}>
            <strong>{theme}</strong>{' '}
            {themePacks.map((pack) => (
              <label key={pack.id} className="pack">
                <input
                  type="checkbox"
                  checked={chosen.includes(pack.id)}
                  onChange={() => toggle(pack.id)}
                />
                {pack.name} <span className="hint">{pack.product_code}</span>{' '}
                <Colors colors={pack.colors} />
              </label>
            ))}
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function JumpstartPage() {
  const { t, i18n } = useTranslation()
  const [params, setParams] = useSearchParams()
  const shown = params
    .getAll('packs')
    .map(Number)
    .filter((id) => Number.isInteger(id) && id > 0)
    .slice(0, MAX_PACKS)
  const [products, setProducts] = useState<JumpstartProduct[] | null>(null)
  const [selected, setSelected] = useState<string[] | null>(null)
  const [mode, setMode] = useState<'deal' | 'choose'>('deal')

  useEffect(() => {
    getJson<JumpstartProduct[]>('/api/jumpstart/products')
      .then(setProducts)
      .catch(() => setProducts([]))
  }, [])

  const chosenProducts = selected ?? products?.map((p) => p.code) ?? []

  function show(ids: number[]) {
    setParams(ids.map((id): [string, string] => ['packs', String(id)]))
  }

  function toggleProduct(code: string) {
    setSelected(
      chosenProducts.includes(code)
        ? chosenProducts.filter((other) => other !== code)
        : [...chosenProducts, code],
    )
  }

  return (
    <section className="jumpstart" aria-labelledby="jumpstart-heading">
      <p>
        <Link to="/">{t('jumpstart.back')}</Link>
      </p>
      <h2 id="jumpstart-heading">{t('jumpstart.heading')}</h2>
      <p className="hint">{t('jumpstart.intro')}</p>
      {products === null ? (
        <p className="hint">{t('jumpstart.loading')}</p>
      ) : products.length === 0 ? (
        <p>{t('jumpstart.noPacks')}</p>
      ) : (
        <>
          <fieldset className="products">
            <legend>{t('jumpstart.products')}</legend>
            {products.map((product) => (
              <label key={product.code}>
                <input
                  type="checkbox"
                  checked={chosenProducts.includes(product.code)}
                  onChange={() => toggleProduct(product.code)}
                />
                {product.name}{' '}
                <span className="hint">
                  {t('jumpstart.productInfo', {
                    count: product.pack_count,
                    themes: product.theme_count,
                    year: product.release_date
                      ? new Date(product.release_date).toLocaleDateString(i18n.language, {
                          year: 'numeric',
                        })
                      : '',
                  })}
                </span>
              </label>
            ))}
          </fieldset>
          <div role="tablist" className="tabs">
            {(['deal', 'choose'] as const).map((id) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={mode === id}
                onClick={() => setMode(id)}
              >
                {t(`jumpstart.modes.${id}`)}
              </button>
            ))}
          </div>
          <div role="tabpanel">
            {mode === 'deal' ? (
              <Deal products={chosenProducts} onShow={show} />
            ) : (
              <Choose products={chosenProducts} onShow={show} />
            )}
          </div>
        </>
      )}
      {shown.length > 0 && <Combined ids={shown} />}
    </section>
  )
}
