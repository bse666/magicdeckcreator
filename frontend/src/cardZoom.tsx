import type { CardImages } from './cardImages'
import CardPreview from './components/CardPreview'
import { useFloating } from './floating'

/**
 * Hover and keyboard-focus handlers that show a card enlarged next to the pointer,
 * for card images that are too small to read (draft packs, sample hands).
 */
export function useCardZoom(name: string, images: CardImages | null | undefined) {
  return useFloating(() => (images?.normal ? <CardPreview name={name} images={images} /> : null))
}
