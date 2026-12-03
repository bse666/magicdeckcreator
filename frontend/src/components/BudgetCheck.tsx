import { useTranslation } from 'react-i18next'
import { type DeckCard } from '../api'
import { type CardImages } from '../cardImages'
import { euro } from '../money'

const PRICIEST = 3

/** Budget mode for a deck: a EUR limit, the total and the cards that cost the most. */
export default function BudgetCheck({
  cards,
  images,
  budget,
  onBudget,
}: {
  cards: DeckCard[]
  images: Map<string, CardImages | null>
  budget: number | null
  onBudget: (value: number | null) => void
}) {
  const { t, i18n } = useTranslation()
  const priced = cards
    .filter((c) => !(c.type_line ?? '').startsWith('Basic'))
    .map((c) => ({ card: c, price: Number(images.get(c.name)?.eur ?? 0) }))
    .filter((p) => p.price > 0)
  const total = priced.reduce((sum, p) => sum + p.price * p.card.quantity, 0)
  const over = budget !== null && total > budget
  const priciest = [...priced]
    .sort((a, b) => b.price * b.card.quantity - a.price * a.card.quantity)
    .slice(0, PRICIEST)
  return (
    <div className="budget-check">
      <label>
        {t('budget.limit')}{' '}
        <input
          type="number"
          min={1}
          step={5}
          inputMode="decimal"
          value={budget ?? ''}
          placeholder={t('budget.none')}
          onChange={(e) => onBudget(Number(e.target.value) > 0 ? Number(e.target.value) : null)}
        />{' '}
        €
      </label>
      {budget !== null && priced.length > 0 && (
        <p className={over ? 'over-budget' : 'hint'}>
          {t(over ? 'budget.over' : 'budget.within', {
            price: euro(total, i18n.language),
            limit: euro(budget, i18n.language),
          })}
          {over &&
            priciest.length > 0 &&
            ` ${t('budget.priciest', {
              cards: priciest
                .map((p) => `${p.card.name} (${euro(p.price * p.card.quantity, i18n.language)})`)
                .join(', '),
            })}`}
        </p>
      )}
    </div>
  )
}
