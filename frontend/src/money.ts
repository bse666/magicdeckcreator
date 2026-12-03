/** A price in euros, formatted for the language. */
export function euro(value: number, language: string): string {
  return new Intl.NumberFormat(language, { style: 'currency', currency: 'EUR' }).format(value)
}
