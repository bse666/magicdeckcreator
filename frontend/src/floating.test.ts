import { describe, expect, it } from 'vitest'
import { place } from './floating'

const viewport = { width: 1000, height: 800 }
const card = { width: 250, height: 350 }

describe('place', () => {
  it('opens right of and below the pointer', () => {
    expect(place({ x: 100, y: 100 }, card, viewport)).toEqual({ left: 116, top: 116 })
  })

  it('flips to the left and above near the right and bottom edges', () => {
    expect(place({ x: 900, y: 700 }, card, viewport)).toEqual({ left: 634, top: 334 })
  })

  it('stays fully on screen when neither side has room', () => {
    const wide = { width: 900, height: 780 }
    const { left, top } = place({ x: 500, y: 400 }, wide, viewport)
    expect(left).toBeGreaterThanOrEqual(8)
    expect(left + wide.width).toBeLessThanOrEqual(992)
    expect(top).toBeGreaterThanOrEqual(8)
    expect(top + wide.height).toBeLessThanOrEqual(792)
  })

  it('opens beside an element from the keyboard', () => {
    const rect = { left: 50, top: 200, right: 150, bottom: 220 }
    expect(place({ x: 150, y: 200, rect }, card, viewport)).toEqual({ left: 158, top: 200 })
  })
})
