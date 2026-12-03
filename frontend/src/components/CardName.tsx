import { useTranslation } from 'react-i18next'
import type { CardImages } from '../cardImages'
import { useFloating } from '../floating'
import CardImage from './CardImage'

function Preview({ name, images }: { name: string; images: CardImages }) {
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

/**
 * A card name that shows the card (both faces for double-faced cards) next to the
 * pointer on hover, on keyboard focus, or on tap.
 */
export default function CardName({ name, images }: { name: string; images?: CardImages | null }) {
  const floating = useFloating(() => (images ? <Preview name={name} images={images} /> : null), {
    tap: true,
  })
  const local = images?.local_name && images.local_name !== name ? images.local_name : null
  const label = local ? <span title={name}>{local}</span> : name
  if (!images?.normal) return <>{label}</>
  return (
    <span className="card-name" tabIndex={0} {...floating}>
      {local ?? name}
    </span>
  )
}
