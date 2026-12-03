import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { currentFloating, hideFloating, place, subscribeFloating } from '../floating'

/** Renders the one floating box of the page. Mount once, near the root. */
export default function FloatingLayer() {
  const current = useSyncExternalStore(subscribeFloating, currentFloating)
  const ref = useRef<HTMLDivElement>(null)
  const [position, setPosition] = useState<{ left: number; top: number } | null>(null)

  useLayoutEffect(() => {
    const element = ref.current
    if (!current || !element) return
    const update = () => {
      const box = element.getBoundingClientRect()
      setPosition(
        place(
          current.anchor,
          { width: box.width, height: box.height },
          { width: window.innerWidth, height: window.innerHeight },
        ),
      )
    }
    update()
    // Images can change the size once they have loaded.
    const observer = new ResizeObserver(update)
    observer.observe(element)
    return () => observer.disconnect()
  }, [current])

  useEffect(() => {
    if (!current) return
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && hideFloating()
    const onScroll = () => hideFloating()
    window.addEventListener('keydown', onKey)
    window.addEventListener('scroll', onScroll, { passive: true, capture: true })
    window.addEventListener('resize', onScroll)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('scroll', onScroll, { capture: true })
      window.removeEventListener('resize', onScroll)
    }
  }, [current])

  if (!current) return null
  return (
    <div
      ref={ref}
      className="floating"
      role="tooltip"
      style={
        position
          ? { left: position.left, top: position.top }
          : { left: 0, top: 0, visibility: 'hidden' }
      }
    >
      {current.content}
    </div>
  )
}
