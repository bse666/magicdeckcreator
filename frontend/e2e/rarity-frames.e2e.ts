import { expect, test } from '@playwright/test'
import { mockApi } from './mockApi.ts'

// Draft cards get a rarity-colored frame plus a written label and a legend,
// in both color schemes.
for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`${colorScheme} scheme`, () => {
    test.use({ colorScheme, locale: 'de-DE' })

    test.beforeEach(async ({ page }) => {
      await page.route('**/api/**', async (route) => {
        const url = new URL(route.request().url())
        const body = mockApi(url.pathname + url.search, route.request().method())
        if (body === undefined) await route.fulfill({ status: 404, json: {} })
        else await route.fulfill({ json: body })
      })
    })

    test('draft cards show their rarity as a colored frame, label and legend', async ({ page }) => {
      await page.goto('/drafts/dr1')
      const pack = page.locator('.draft-pack')
      await pack.waitFor()
      const borders: Record<string, string> = {}
      for (const rarity of ['common', 'uncommon', 'rare', 'mythic']) {
        const frame = pack.locator(`.rarity-frame.rarity-${rarity}`).first()
        await expect(frame.locator('.rarity')).not.toBeEmpty()
        borders[rarity] = await frame.evaluate((el) => getComputedStyle(el).borderTopColor)
      }
      expect(new Set(Object.values(borders)).size).toBe(4)
      await expect(page.locator('.rarity-legend li')).toHaveCount(4)
      await expect(page.locator('#pool-heading + ul .rarity-badge').first()).toHaveAttribute('title', /\S/)
    })
  })
}
