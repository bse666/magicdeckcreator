import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type CardImages, useCardImages } from '../cardImages'
import { useCardZoom } from '../cardZoom'
import {
  type DeckEntry,
  type GoldfishStats,
  HAND_SIZE,
  type OpeningStats,
  type SimCard,
  goldfish,
  handAfterMulligan,
  library,
  openingHands,
  shuffle,
} from '../goldfish'
import CardImage from './CardImage'

const GAMES = 1000
const HANDS = 10000

function percent(value: number, language: string): string {
  return new Intl.NumberFormat(language, { style: 'percent' }).format(value)
}

function HandCard({
  name,
  images,
  onChoose,
}: {
  name: string
  images: CardImages | null | undefined
  // Set while cards are put on the bottom after a mulligan.
  onChoose?: () => void
}) {
  const { t } = useTranslation()
  const zoom = useCardZoom(name, images)
  const image = (
    <CardImage
      src={images?.normal}
      alt={name}
      width={146}
      height={204}
      fallback={<span className="hand-card-text">{name}</span>}
    />
  )
  if (onChoose) {
    return (
      <li>
        <button
          type="button"
          {...zoom}
          aria-label={t('playtest.putOnBottom', { name })}
          onClick={onChoose}
        >
          {image}
        </button>
      </li>
    )
  }
  return (
    <li tabIndex={images?.normal ? 0 : undefined} {...zoom}>
      {image}
    </li>
  )
}

function SampleHand({ cards }: { cards: SimCard[] }) {
  const { t } = useTranslation()
  const [order, setOrder] = useState<SimCard[] | null>(null)
  const [drawn, setDrawn] = useState(HAND_SIZE)
  const [mulligans, setMulligans] = useState(0)
  // Positions in `order` of the cards put on the bottom after a mulligan.
  const [bottom, setBottom] = useState<number[]>([])
  const hand = order ? handAfterMulligan(order, drawn, bottom) : []
  const images = useCardImages([...new Set(hand.map(({ card }) => card.name))])
  const toBottom = mulligans - bottom.length

  function deal(mulligan: number) {
    setOrder(shuffle(cards))
    setDrawn(HAND_SIZE)
    setMulligans(mulligan)
    setBottom([])
  }

  const lands = hand.filter(({ card }) => card.land).length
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
              disabled={toBottom > 0 || drawn >= order.length}
              onClick={() => setDrawn(drawn + 1)}
            >
              {t('playtest.drawCard')}
            </button>
          </>
        )}
      </p>
      {order && (
        <>
          <p className="hint" role="status">
            {toBottom > 0
              ? t('playtest.chooseBottom', { count: toBottom })
              : t('playtest.handInfo', { count: hand.length, lands })}
          </p>
          <ul className={toBottom > 0 ? 'hand choosing' : 'hand'}>
            {hand.map(({ card, position }) => (
              <HandCard
                key={position}
                name={card.name}
                images={images.get(card.name)}
                onChoose={
                  toBottom > 0 && position < HAND_SIZE
                    ? () => setBottom([...bottom, position])
                    : undefined
                }
              />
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
  const [opening, setOpening] = useState<OpeningStats | null>(null)
  const pct = (value: number) => percent(value, i18n.language)
  return (
    <div className="goldfish">
      <p>
        <button
          type="button"
          onClick={() => {
            setStats(goldfish(cards, GAMES))
            setOpening(openingHands(cards, HANDS))
          }}
        >
          {t('playtest.goldfish', { count: GAMES })}
        </button>
      </p>
      <p className="hint">{t('playtest.goldfishHint')}</p>
      {opening && (
        <p className="opening">
          <strong>
            {t('playtest.playable', {
              value: pct(opening.playable),
              mulligan: pct(opening.withMulligan),
              hands: opening.hands.toLocaleString(i18n.language),
            })}
          </strong>{' '}
          {(['fewLands', 'manyLands', 'colors', 'nothingEarly'] as const)
            .filter((problem) => opening.problems[problem] >= 0.005)
            .map((problem) =>
              t(`playtest.problems.${problem}`, { value: pct(opening.problems[problem]) }),
            )
            .join(' · ')}
        </p>
      )}
      {stats && (
        <>
          <p>{t('playtest.landsInHand', { value: stats.averageLandsInHand.toFixed(1) })}</p>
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
