import { type ReactNode, useState } from 'react'

interface Props {
  src: string | null | undefined
  alt: string
  width: number
  height: number
  // Shown instead of the image when there is none or it fails to load.
  fallback: ReactNode
}

/** A lazily loaded card image that falls back to text when it cannot be shown. */
export default function CardImage({ src, alt, width, height, fallback }: Props) {
  const [failed, setFailed] = useState<string | null>(null)
  if (!src || failed === src) return <>{fallback}</>
  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      width={width}
      height={height}
      onError={() => setFailed(src)}
    />
  )
}
