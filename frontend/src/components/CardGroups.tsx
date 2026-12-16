import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useCardImages } from '../cardImages'
import CardName from './CardName'
import { ManaCost } from './ManaSymbols'

const GROUPS = ['creature', 'spell', 'other', 'land'] as const
type Group = (typeof GROUPS)[number]

export interface GroupedCard {
  name: string
  quantity: number
  mana_cost: string | null
  type_line: string | null
  highlight?: boolean
  // Short marker shown next to the card, e.g. "not in your collection".
  note?: string
}

function groupOf(card: GroupedCard): Group {
  const front = (card.type_line ?? '').split(' // ')[0]
  if (front.includes('Land') && !front.includes('Creature')) return 'land'
  if (front.includes('Creature')) return 'creature'
  if (front.includes('Instant') || front.includes('Sorcery')) return 'spell'
  return 'other'
}

/** Cards in columns by creatures, instants and sorceries, other spells and lands. */
export default function CardGroups<T extends GroupedCard>({
  cards,
  actions,
}: {
  cards: T[]
  // Extra controls per card, e.g. swap buttons.
  actions?: (card: T) => ReactNode
}) {
  const { t } = useTranslation()
  const images = useCardImages(cards.map((c) => c.name))
  return (
    <div className="variant-groups">
      {GROUPS.map((group) => {
        const shown = cards.filter((c) => groupOf(c) === group)
        if (shown.length === 0) return null
        const total = shown.reduce((sum, c) => sum + c.quantity, 0)
        return (
          <section key={group}>
            <h4>{t(`builder.groups.${group}`, { count: total })}</h4>
            <table className="cards">
              <tbody>
                {shown.map((card) => (
                  <tr
                    key={card.name}
                    className={
                      [card.highlight && 'theme-card', card.note && 'not-owned']
                        .filter(Boolean)
                        .join(' ') || undefined
                    }
                  >
                    <td>{card.quantity}</td>
                    <td>
                      <CardName name={card.name} images={images.get(card.name)} />
                      {card.note && <span className="owned-note">{card.note}</span>}
                    </td>
                    <td>
                      <ManaCost cost={card.mana_cost} />
                    </td>
                    {actions && <td className="actions">{actions(card)}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )
      })}
    </div>
  )
}
