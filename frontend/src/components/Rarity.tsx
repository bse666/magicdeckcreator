import { useTranslation } from 'react-i18next'
import { type Rarity, rarityKey } from '../rarity'

/** A small colored badge with the rarity's initial; the full name is shown on hover and read aloud. */
export function RarityBadge({ rarity }: { rarity: string | null | undefined }) {
  const { t } = useTranslation()
  const key = rarityKey(rarity)
  const name = t(`draft.rarity.${key}`)
  return (
    <span className={`rarity-badge rarity-${key}`} title={name}>
      <span aria-hidden="true">{t(`draft.rarityShort.${key}`)}</span>
      <span className="visually-hidden">{name}</span>
    </span>
  )
}

/** Explains the rarity colors of the cards on screen. */
export function RarityLegend({ rarities }: { rarities: Rarity[] }) {
  const { t } = useTranslation()
  if (rarities.length === 0) return null
  return (
    <ul className="rarity-legend" aria-label={t('draft.rarityLegend')}>
      {rarities.map((rarity) => (
        <li key={rarity} className={`rarity-${rarity}`}>
          <span className="rarity-swatch" aria-hidden="true" />
          {t(`draft.rarity.${rarity}`)}
        </li>
      ))}
    </ul>
  )
}
