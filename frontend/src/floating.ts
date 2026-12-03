import {
  type FocusEvent,
  type MouseEvent,
  type PointerEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from 'react'

/** Where a floating box opens: next to the mouse pointer, or next to an element. */
export interface Anchor {
  x: number
  y: number
  // Set when opened from the keyboard or by touch: the element's box.
  rect?: { left: number; top: number; right: number; bottom: number }
}

export interface Box {
  width: number
  height: number
}

const OFFSET = 16
const MARGIN = 8
const SHOW_DELAY = 120

/**
 * Top-left corner for a box of `size` near `anchor`, kept fully inside the viewport.
 * It opens right of and below the pointer, flips to the other side where there is
 * no room, and is clamped to the screen edges as a last resort.
 */
export function place(anchor: Anchor, size: Box, viewport: Box): { left: number; top: number } {
  const right = anchor.rect ? anchor.rect.right + MARGIN : anchor.x + OFFSET
  const leftSide = anchor.rect ? anchor.rect.left - MARGIN : anchor.x - OFFSET
  const below = anchor.rect ? anchor.rect.top : anchor.y + OFFSET
  const above = anchor.rect ? anchor.rect.bottom : anchor.y - OFFSET

  let left = right
  if (left + size.width > viewport.width - MARGIN) left = leftSide - size.width
  if (left < MARGIN) left = viewport.width - MARGIN - size.width
  left = Math.max(MARGIN, left)

  let top = below
  if (top + size.height > viewport.height - MARGIN) top = above - size.height
  if (top < MARGIN) top = viewport.height - MARGIN - size.height
  top = Math.max(MARGIN, top)
  return { left, top }
}

export interface Shown {
  owner: object
  content: ReactNode
  anchor: Anchor
}

let shown: Shown | null = null

export function currentFloating(): Shown | null {
  return shown
}
const listeners = new Set<() => void>()

function publish(next: Shown | null) {
  shown = next
  for (const listener of listeners) listener()
}

export function subscribeFloating(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function hideFloating() {
  if (shown) publish(null)
}

function fromElement(element: Element): Anchor {
  const { left, top, right, bottom } = element.getBoundingClientRect()
  return { x: right, y: top, rect: { left, top, right, bottom } }
}

/**
 * Event handlers that show `content` in the floating box: after a short delay on
 * hover (following the pointer), at once on keyboard focus, and on tap for touch.
 * The box never takes pointer events, so whatever lies below stays clickable.
 */
export function useFloating(content: () => ReactNode, { tap = false } = {}) {
  const [owner] = useState(() => ({}))
  const timer = useRef<number | undefined>(undefined)
  const pointer = useRef<Anchor>({ x: 0, y: 0 })
  const touched = useRef(false)

  useEffect(
    () => () => {
      window.clearTimeout(timer.current)
      if (shown?.owner === owner) hideFloating()
    },
    [owner],
  )

  function show(anchor: Anchor) {
    publish({ owner, content: content(), anchor })
  }

  function hide() {
    window.clearTimeout(timer.current)
    if (shown?.owner === owner) hideFloating()
  }

  return {
    onPointerEnter(event: PointerEvent) {
      if (event.pointerType !== 'mouse') return
      pointer.current = { x: event.clientX, y: event.clientY }
      window.clearTimeout(timer.current)
      timer.current = window.setTimeout(() => show(pointer.current), SHOW_DELAY)
    },
    onPointerMove(event: PointerEvent) {
      if (event.pointerType !== 'mouse') return
      pointer.current = { x: event.clientX, y: event.clientY }
      if (shown?.owner === owner) show(pointer.current)
    },
    onPointerLeave(event: PointerEvent) {
      if (event.pointerType === 'mouse') hide()
    },
    onPointerDown(event: PointerEvent) {
      touched.current = event.pointerType !== 'mouse'
    },
    onFocus(event: FocusEvent) {
      // Keyboard focus only; a click also focuses, but hover or tap handle that.
      if (event.target.matches(':focus-visible')) show(fromElement(event.currentTarget))
    },
    onBlur: hide,
    onClick(event: MouseEvent) {
      if (!tap || !touched.current) return
      if (shown?.owner === owner) hide()
      else show(fromElement(event.currentTarget))
    },
  }
}
