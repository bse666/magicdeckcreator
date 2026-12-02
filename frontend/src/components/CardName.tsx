import { useTranslation } from 'react-i18next'
import type { CardImages } from '../cardImages'

/** A card name that shows the card image on hover or keyboard focus. */
export default function CardName({ name, images }: { name: string; images?: CardImages | null }) {
  const { t } = useTranslation()
  if (!images?.normal) return <>{name}</>
  return (
    <span className="card-name" tabIndex={0}>
      {name}
      <span className="card-preview" role="tooltip">
        <img src={images.normal} alt={name} loading="lazy" width={244} height={340} />
        {images.back && (
          <img
            src={images.back}
            alt={t('cards.backFace', { name })}
            loading="lazy"
            width={244}
            height={340}
          />
        )}
      </span>
    </span>
  )
}
