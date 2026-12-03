import { useTranslation } from 'react-i18next'
import type { CardImages } from '../cardImages'
import CardImage from './CardImage'

/** The enlarged card for the floating preview: both faces of double-faced cards. */
export default function CardPreview({ name, images }: { name: string; images: CardImages }) {
  const { t } = useTranslation()
  const faces = images.back ? 2 : 1
  return (
    <span className="card-preview" style={{ ['--faces' as string]: faces }}>
      <CardImage
        src={images.normal}
        alt={name}
        width={244}
        height={340}
        fallback={<span className="tag-hint">{name}</span>}
      />
      <CardImage
        src={images.back}
        alt={t('cards.backFace', { name })}
        width={244}
        height={340}
        fallback={null}
      />
    </span>
  )
}
