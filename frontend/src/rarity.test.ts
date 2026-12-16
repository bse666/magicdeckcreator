import { describe, expect, it } from 'vitest'
import { rarityKey, raritiesIn } from './rarity'

describe('rarityKey', () => {
  it('keeps known tiers', () => {
    expect(rarityKey('mythic')).toBe('mythic')
    expect(rarityKey('Special')).toBe('special')
    expect(rarityKey('bonus')).toBe('bonus')
  })
  it('treats unknown or missing values as common', () => {
    expect(rarityKey('timeshifted')).toBe('common')
    expect(rarityKey(null)).toBe('common')
    expect(rarityKey(undefined)).toBe('common')
  })
})

describe('raritiesIn', () => {
  it('lists present tiers in order', () => {
    expect(raritiesIn([{ rarity: 'mythic' }, { rarity: 'common' }, { rarity: 'mythic' }])).toEqual([
      'common',
      'mythic',
    ])
  })
})
