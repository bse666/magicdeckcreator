import { expect, test } from '@playwright/test'
import { mockApi } from './mockApi.ts'

// Form fields must stand out from the page in light and dark mode (WCAG AA):
// field borders 3:1 against the page, typed text and placeholders 4.5:1 against the field.
const PAGES = ['/?format=commander', '/decks/new', '/collections/new']

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`${colorScheme} mode`, () => {
    test.use({ colorScheme })

    test.beforeEach(async ({ page }) => {
      await page.route('**/api/**', async (route) => {
        const url = new URL(route.request().url())
        const body = mockApi(url.pathname + url.search, route.request().method())
        if (body === undefined) await route.fulfill({ status: 404, json: {} })
        else await route.fulfill({ json: body })
      })
    })

    for (const path of PAGES) {
      test(`form fields on ${path} have enough contrast`, async ({ page }) => {
        await page.goto(path)
        await page.locator('input, select, textarea').first().waitFor()
        const fields = await page.evaluate(() => {
          const rgb = (color: string) => {
            const canvas = document.createElement('canvas').getContext('2d')!
            canvas.fillStyle = color
            canvas.fillRect(0, 0, 1, 1)
            return [...canvas.getImageData(0, 0, 1, 1).data.slice(0, 3)]
          }
          const luminance = (color: string) => {
            const [r, g, b] = rgb(color).map((c) => {
              const s = c / 255
              return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
            })
            return 0.2126 * r + 0.7152 * g + 0.0722 * b
          }
          const ratio = (a: string, b: string) => {
            const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
            return Math.round(((hi + 0.05) / (lo + 0.05)) * 100) / 100
          }
          const pageBg = getComputedStyle(document.body).backgroundColor
          const selector = 'input:not([type=checkbox], [type=radio], [type=hidden], [type=file]), select, textarea'
          return [...document.querySelectorAll<HTMLElement>(selector)].map((el) => {
            const style = getComputedStyle(el)
            const placeholder = getComputedStyle(el, '::placeholder').color
            return {
              field: `${el.tagName.toLowerCase()}[name=${el.getAttribute('name') ?? ''}]`,
              border: ratio(style.borderTopColor, pageBg),
              text: ratio(style.color, style.backgroundColor),
              placeholder: el.hasAttribute('placeholder') ? ratio(placeholder, style.backgroundColor) : 99,
            }
          })
        })
        expect(fields.length).toBeGreaterThan(0)
        for (const field of fields) {
          expect.soft(field.border, `${field.field} border`).toBeGreaterThanOrEqual(3)
          expect.soft(field.text, `${field.field} text`).toBeGreaterThanOrEqual(4.5)
          expect.soft(field.placeholder, `${field.field} placeholder`).toBeGreaterThanOrEqual(4.5)
        }
      })
    }
  })
}
