import { type Page, devices, expect, test } from '@playwright/test'
import { mockApi } from './mockApi.ts'

// Phones must never need horizontal scrolling or zooming out: every page has to fit
// an iPhone 13 (390 px) and the smallest common phone width (320 px).
// Chromium with the iPhone 13's touch and screen settings (the WebKit choice is dropped).
const { defaultBrowserType: _webkit, ...iPhone13 } = devices['iPhone 13']

const PAGES: { name: string; path: string; prepare?: (page: Page) => Promise<void> }[] = [
  {
    name: 'home with built decks',
    path: '/?format=commander&tags=theme:spellslinger,keyword:Flying',
    prepare: async (page) => {
      await page.locator('.theme-finder button.button').last().click()
      await expect(page.locator('.variants')).toBeVisible()
      // Opens the rules tooltip of a format on the right.
      await page.locator('.format-option button').nth(5).focus()
    },
  },
  { name: 'commander search', path: '/commander', prepare: (page) => page.locator('.commander-grid li').first().waitFor() },
  {
    name: 'commander tips and decks',
    path: '/commander?name=Asmoranomardicadaistinaculdacar&collection=c1&unowned=1',
    prepare: async (page) => {
      await page.locator('.claude-picks button').first().click()
      await page.locator('.claude-picks .suggestion-action').click()
      await page.locator('.commander-build').click()
      await expect(page.locator('.variants')).toBeVisible()
    },
  },
  { name: 'deck editor', path: '/decks/d1', prepare: (page) => page.locator('.edit-row').first().waitFor() },
  { name: 'new deck', path: '/decks/new' },
  { name: 'game', path: '/games/ABCD12' },
  { name: 'draft picks', path: '/drafts/dr1', prepare: (page) => page.locator('.draft-pack').waitFor() },
  { name: 'draft deck building', path: '/drafts/dr2', prepare: (page) => page.locator('.draft-build').waitFor() },
  { name: 'jumpstart', path: '/jumpstart?packs=1&packs=2' },
  { name: 'collection', path: '/collections/c1' },
  { name: 'new collection', path: '/collections/new' },
]

for (const width of [390, 320]) {
  test.describe(`${width} px wide`, () => {
    test.use({ ...iPhone13, viewport: { width, height: 800 }, locale: 'de-DE' })

    test.beforeEach(async ({ page }) => {
      await page.addInitScript(() => {
        localStorage.setItem('mdc.myDecks', JSON.stringify([{ id: 'd1', token: 'token' }]))
        localStorage.setItem('mdc.myCollections', JSON.stringify([{ id: 'c1', token: 'token' }]))
      })
      await page.route('**/api/**', async (route) => {
        const url = new URL(route.request().url())
        const body = mockApi(url.pathname + url.search, route.request().method())
        if (body === undefined) await route.fulfill({ status: 404, json: {} })
        else await route.fulfill({ json: body })
      })
    })

    for (const { name, path, prepare } of PAGES) {
      test(`${name} fits without horizontal scrolling`, async ({ page }) => {
        await page.goto(path)
        await page.locator('.status').filter({ hasText: /\S/ }).waitFor()
        await prepare?.(page)
        const overflow = await page.evaluate(() => {
          const width = document.documentElement.clientWidth
          const wide = [...document.querySelectorAll<HTMLElement>('main *')]
            .filter((el) => {
              const box = el.getBoundingClientRect()
              return box.width > 0 && (box.right > width + 1 || box.left < -1)
            })
            .slice(0, 5)
            .map((el) => `${el.tagName.toLowerCase()}.${el.className}: ${el.textContent?.slice(0, 40)}`)
          return { scrollWidth: document.documentElement.scrollWidth, width, wide }
        })
        expect(overflow.wide).toEqual([])
        expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.width)
      })
    }
  })
}
