import { expect, test } from '@playwright/test'
import { mockApi } from './mockApi.ts'

// Commander first: choose one, take tips over, build around it.
test.use({ locale: 'en-US' })

test('choose a commander, set cards and build', async ({ page }) => {
  const sent: Record<string, unknown>[] = []
  await page.route('**/api/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    if (url.pathname === '/api/builder/decks') sent.push(request.postDataJSON())
    const body = mockApi(url.pathname + url.search, request.method())
    if (body === undefined) await route.fulfill({ status: 404, json: {} })
    else await route.fulfill({ json: body })
  })
  await page.goto('/')
  await page.getByRole('link', { name: 'Choose a commander' }).click()
  await page.getByRole('button', { name: 'Choose Asmoranomardicadaistinaculdacar' }).click()

  const tips = page.locator('.commander-tips')
  await expect(tips.getByText('Sacrifice: what your commander wants').first()).toBeVisible()
  await tips.getByRole('button', { name: 'Add Sphinx of the Final Word' }).click()
  await expect(page.getByText('1 card is set for your deck')).toBeVisible()
  await expect(tips.getByText('Sphinx of the Final Word')).toHaveCount(0)

  await tips.getByRole('button', { name: 'Let Claude pick and explain cards' }).click()
  await expect(tips.getByText('Fills the hand again after discarding.')).toBeVisible()
  await tips.getByRole('button', { name: 'Add Brainstorm' }).click()

  await page.getByRole('button', { name: 'Remove Wizard' }).click()
  await page.getByRole('button', { name: 'Build decks with this commander' }).click()
  await expect(page.locator('.variants')).toBeVisible()
  expect(sent).toHaveLength(1)
  expect(sent[0]).toMatchObject({
    format: 'commander',
    commander: 'Asmoranomardicadaistinaculdacar',
    tags: [{ kind: 'theme', value: 'sacrifice' }],
    include: ['Sphinx of the Final Word', 'Brainstorm'],
  })
})

test('the deck editor adds commander tips to the deck', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('mdc.myDecks', JSON.stringify([{ id: 'd1', token: 'token' }]))
  })
  const tips = { ...(mockApi('/api/commanders/tips', 'POST') as object) } as {
    groups: { cards: { name: string }[] }[]
  }
  tips.groups = [{ ...tips.groups[0], cards: [{ ...tips.groups[0].cards[0], name: 'Goblin Bombardment' }] }]
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    const body =
      url.pathname === '/api/commanders/tips' ? tips : mockApi(url.pathname, route.request().method())
    if (body === undefined) await route.fulfill({ status: 404, json: {} })
    else await route.fulfill({ json: body })
  })
  await page.goto('/decks/d1')
  await page.getByRole('button', { name: 'Add Goblin Bombardment' }).click()
  await expect(page.locator('.edit-row', { hasText: 'Goblin Bombardment' })).toBeVisible()
  await expect(page.locator('.commander-tips').getByText('Goblin Bombardment')).toHaveCount(0)
})

test('search commanders by properties and keep the search', async ({ page }) => {
  const asked: URLSearchParams[] = []
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname === '/api/commanders') asked.push(url.searchParams)
    const goblin = { kind: 'type', value: 'Goblin', label: 'Goblin', matched: 'Goblin', card_count: 400 }
    const body =
      url.pathname === '/api/themes/suggest'
        ? [goblin]
        : mockApi(url.pathname, route.request().method())
    if (body === undefined) await route.fulfill({ status: 404, json: {} })
    else await route.fulfill({ json: body })
  })
  await page.goto('/commander')
  await page.getByRole('combobox', { name: 'Add a theme or tag' }).fill('goblin')
  await page.getByRole('option', { name: /Goblin/ }).click()
  await page.getByRole('checkbox', { name: 'Red' }).check()
  await page.getByRole('combobox', { name: 'How the colors have to match' }).selectOption('including')
  await page.getByText('More properties').click()
  await page.getByLabel('Words in the rules text').fill('token')
  await page.getByLabel('Mana value: at most').fill('4')
  await expect
    .poll(() => asked.at(-1)?.toString())
    .toBe('colors=R&color_match=including&tag=type%3AGoblin&text=token&mana_value_max=4&limit=12')
  await expect(page.getByText('Sacrifice: rewards it').first()).toBeVisible()

  await page.getByRole('button', { name: 'Choose Asmoranomardicadaistinaculdacar' }).click()
  await page.getByRole('button', { name: 'Choose another commander' }).click()
  await expect(page.getByRole('checkbox', { name: 'Red' })).toBeChecked()
  await expect(page.getByLabel('Words in the rules text')).toBeVisible()
  await page.getByRole('button', { name: 'Clear the search' }).click()
  await expect.poll(() => asked.at(-1)?.toString()).toBe('limit=12')
})
