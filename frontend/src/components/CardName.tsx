import type { CardImages } from '../cardImages'
import { useFloating } from '../floating'
import CardPreview from './CardPreview'

/**
 * A card name that shows the card (both faces for double-faced cards) next to the
 * pointer on hover, on keyboard focus, or on tap.
 */
export default function CardName({ name, images }: { name: string; images?: CardImages | null }) {
  const floating = useFloating(
    () => (images ? <CardPreview name={name} images={images} /> : null),
    {
      tap: true,
    },
  )
  const local = images?.local_name && images.local_name !== name ? images.local_name : null
  const label = local ? <span title={name}>{local}</span> : name
  if (!images?.normal) return <>{label}</>
  return (
    <span className="card-name" tabIndex={0} {...floating}>
      {local ?? name}
    </span>
  )
}
