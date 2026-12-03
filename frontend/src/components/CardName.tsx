import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { CardImages } from '../cardImages'
import CardImage from './CardImage'

/** A card name that shows the card image on hover or keyboard focus. */
export default function CardName({ name, images }: { name: string; images?: CardImages | null }) {
  const { t } = useTranslation()
  const [broken, setBroken] = useState(false)
  const local = images?.local_name && images.local_name !== name ? images.local_name : null
  const label = local ? <span title={name}>{local}</span> : name
  if (!images?.normal || broken) return <>{label}</>
  return (
    <span className="card-name" tabIndex={0}>
      {label}
      <span className="card-preview" role="tooltip">
        <img
          src={images.normal}
          alt={name}
          loading="lazy"
          width={244}
          height={340}
          onError={() => setBroken(true)}
        />
        <CardImage
          src={images.back}
          alt={t('cards.backFace', { name })}
          width={244}
          height={340}
          fallback={null}
        />
      </span>
    </span>
  )
}
