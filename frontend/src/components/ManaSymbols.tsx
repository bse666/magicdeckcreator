import { useTranslation } from 'react-i18next'
import { splitMana, symbolFile, symbolLabel } from '../manaText'

const BASE = import.meta.env.BASE_URL

/**
 * One mana symbol as an image. With `decorative`, the image has no text
 * alternative because a color name is shown next to it.
 */
export function ManaSymbol({
  symbol,
  decorative = false,
}: {
  symbol: string
  decorative?: boolean
}) {
  const { t } = useTranslation()
  const label = symbolLabel(t, symbol)
  return (
    <img
      className="mana-symbol"
      src={`${BASE}mana/${symbolFile(symbol)}.svg`}
      alt={decorative ? '' : label}
      title={decorative ? undefined : label}
      width={16}
      height={16}
      draggable={false}
    />
  )
}

/** Text with {W}, {2/U}, {T} and other mana tokens shown as colored symbols. */
export function ManaText({ text }: { text: string | null | undefined }) {
  if (!text) return null
  return (
    <>
      {splitMana(text).map((part, i) =>
        typeof part === 'string' ? part : <ManaSymbol key={i} symbol={part.symbol} />,
      )}
    </>
  )
}

/** A mana cost such as "{1}{B}{B}" as a row of symbols that does not wrap. */
export function ManaCost({ cost }: { cost: string | null | undefined }) {
  if (!cost) return null
  return (
    <span className="mana-cost">
      <ManaText text={cost} />
    </span>
  )
}

/** Color symbols for color names shown next to them (decorative). */
export function ColorSymbols({ colors }: { colors: string[] }) {
  if (colors.length === 0) return null
  return (
    <span className="mana-cost" aria-hidden="true">
      {colors.map((c) => (
        <ManaSymbol key={c} symbol={c} decorative />
      ))}
    </span>
  )
}
