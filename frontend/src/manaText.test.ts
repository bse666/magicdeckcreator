import { describe, expect, it } from 'vitest'
import i18n from 'i18next'
import en from './locales/en.json'
import { splitMana, symbolFile, symbolLabel } from './manaText'

await i18n.init({ lng: 'en', resources: { en: { translation: en } } })
const t = i18n.t.bind(i18n)

describe('splitMana', () => {
  it('splits costs and text into symbols', () => {
    expect(splitMana('{2}{W/U}: Draw a card.')).toEqual([
      { symbol: '2' },
      { symbol: 'W/U' },
      ': Draw a card.',
    ])
    expect(splitMana('{1}{U} // {3}{U}')).toEqual([
      { symbol: '1' },
      { symbol: 'U' },
      ' // ',
      { symbol: '3' },
      { symbol: 'U' },
    ])
  })

  it('keeps unknown tokens and plain text', () => {
    expect(splitMana('{CHAOS} and {g/p}')).toEqual(['{CHAOS} and ', { symbol: 'G/P' }])
    expect(splitMana('no symbols')).toEqual(['no symbols'])
  })
})

describe('symbolFile', () => {
  it('drops slashes', () => {
    expect(symbolFile('W/U/P')).toBe('WUP')
    expect(symbolFile('½')).toBe('half')
    expect(symbolFile('T')).toBe('T')
  })
})

describe('symbolLabel', () => {
  it('names every kind of symbol', () => {
    expect(symbolLabel(t, '3')).toBe('3 generic mana')
    expect(symbolLabel(t, 'B')).toBe('black mana')
    expect(symbolLabel(t, 'X')).toBe('X generic mana')
    expect(symbolLabel(t, 'T')).toBe('tap')
    expect(symbolLabel(t, 'W/U')).toBe('white mana or blue mana')
    expect(symbolLabel(t, '2/R')).toBe('two generic mana or red mana')
    expect(symbolLabel(t, 'G/P')).toBe('green mana (Phyrexian: or 2 life)')
    expect(symbolLabel(t, 'B/G/P')).toBe('black mana or green mana (Phyrexian: or 2 life)')
  })
})
