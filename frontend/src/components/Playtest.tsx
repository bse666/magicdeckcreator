import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type CardImages, useCardImages } from '../cardImages'
import { useCardZoom } from '../cardZoom'
import {
  type DeckEntry,
  type GoldfishStats,
  HAND_SIZE,
  type SimCard,
  goldfish,
  library,
  shuffle,
} from '../goldfish'
import CardImage from './CardImage'

const GAMES = 1000

function HandCard({ name, images }: { name: string; images: CardImages | null | undefined }) {
  const zoom = useCardZoom(name, images)
  return (
    <li tabIndex={images?.normal ? 0 : undefined} {...zoom}>
      <CardImage
        src={images?.normal}
        alt={name}
        width={146}
        height={204}
        fallback={<span className="hand-card-text">{name}</span>}
      />
    </li>
  )
}

function percent(value: number, language: string): string {
  return new Intl.NumberFormat(language, { style: 'percent' }).format(value)
}

function SampleHand({ cards }: { cards: SimCard[] }) {
  const { t } = useTranslation()
  const [order, setOrder] = useState<SimCard[] | null>(null)
  const [drawn, setDrawn] = useState(HAND_SIZE)
  const [mulligans, setMulligans] = useState(0)
  const hand = order?.slice(0, drawn) ?? []
  const images = useCardImages([...new Set(hand.map((c) => c.name))])

  function deal(mulligan: number) {
    setOrder(shuffle(cards))
    setDrawn(HAND_SIZE)
    setMulligans(mulligan)
  }

  const lands = hand.filter((c) => c.land).length
  return (
    <div className="sample-hand">
      <p>
        <button type="button" onClick={() => deal(0)}>
          {t('playtest.draw')}
        </button>{' '}
        {order && (
          <>
            <button type="button" disabled={mulligans >= 6} onClick={() => deal(mulligans + 1)}>
              {t('playtest.mulligan', { count: HAND_SIZE - mulligans - 1 })}
            </button>{' '}
            <button
              type="button"
              disabled={drawn >= order.length}
              onClick={() => setDrawn(drawn + 1)}
            >
              {t('playtest.drawCard')}
            </button>
          </>
        )}
      </p>
      {order && (
        <>
          <p className="hint">
            {t('playtest.handInfo', { count: hand.length, lands })}
            {mulligans > 0 && ` ${t('playtest.bottom', { count: mulligans })}`}
          </p>
          <ul className="hand">
            {hand.map((card, i) => (
              <HandCard key={i} name={card.name} images={images.get(card.name)} />
            ))}
          </ul>
        </>
      )}
    </div>
  )
}

function Goldfish({ cards }: { cards: SimCard[] }) {
  const { t, i18n } = useTranslation()
  const [stats, setStats] = useState<GoldfishStats | null>(null)
  return (
    <div className="goldfish">
      <p>
        <button type="button" onClick={() => setStats(goldfish(cards, GAMES))}>
          {t('playtest.goldfish', { count: GAMES })}
        </button>
      </p>
      <p className="hint">{t('playtest.goldfishHint')}</p>
      {stats && (
        <>
          <p>
            {t('playtest.keepRate', { value: percent(stats.keepRate, i18n.language) })}{' '}
            {t('playtest.landsInHand', { value: stats.averageLandsInHand.toFixed(1) })}
          </p>
          <table className="goldfish-table">
            <thead>
              <tr>
                <th>{t('playtest.turn')}</th>
                <th>{t('playtest.onCurve')}</th>
                <th>{t('playtest.lands')}</th>
                <th>{t('playtest.manaUsed')}</th>
                <th>{t('playtest.spells')}</th>
              </tr>
            </thead>
            <tbody>
              {stats.turns.map((turn) => (
                <tr key={turn.turn}>
                  <td>{turn.turn}</td>
                  <td>{percent(turn.onCurve, i18n.language)}</td>
                  <td>{turn.lands.toFixed(1)}</td>
                  <td>
                    {turn.manaUsed.toFixed(1)} / {turn.manaAvailable.toFixed(1)}
                  </td>
                  <td>{turn.spellsCast.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  )
}

/** Sample hands and goldfish games for a deck's main deck. */
export default function Playtest({ entries }: { entries: DeckEntry[] }) {
  const { t } = useTranslation()
  const cards = library(entries)
  if (cards.length < HAND_SIZE) return null
  return (
    <section className="playtest" aria-labelledby="playtest-heading">
      <h3 id="playtest-heading">{t('playtest.heading')}</h3>
      <SampleHand cards={cards} />
      <Goldfish cards={cards} />
    </section>
  )
}
