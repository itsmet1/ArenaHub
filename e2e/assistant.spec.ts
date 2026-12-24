import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

// The AI assistant through the real API, with a stand-in for Ollama (e2e/start-api.mjs). Read-only.
test('ask about a tournament, see the answer, and retry after a failure', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email').fill('viewer@arenahub.dev')
  await page.getByLabel('Password', { exact: true }).fill('arena123')
  await page.getByRole('button', { name: /^sign in$/i }).click()
  await page.waitForURL(/\/tournaments$/)
  await page.getByRole('link', { name: 'Assistant' }).first().click()

  await expect(page.getByLabel('My tournaments')).toHaveCount(0) // organizers only
  const picker = page.getByLabel('Ask about a tournament')
  await expect(picker.locator('option', { hasText: 'Campus Cup' })).toHaveCount(1)
  await picker.selectOption({ label: 'Campus Cup' })
  await page.getByRole('button', { name: 'Who is in the lead' }).click()
  await page.getByRole('button', { name: 'Send' }).click()

  const log = page.getByRole('log')
  await expect(log.getByText(/^Leader: (?!nobody).+\. Public: \d+\.$/)).toBeVisible()
  await expect(log.getByText('Data sent: Campus Cup, Public tournaments')).toBeVisible()

  await page.getByLabel('Your question').fill('Please fail')
  await page.keyboard.press('Enter')
  await expect(log.getByRole('alert')).toContainText('unavailable right now')
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(result.violations.map((v) => v.id)).toEqual([])
  await log.getByRole('button', { name: 'Retry' }).click()
  await expect(log.getByRole('alert')).toContainText('unavailable right now')
})

test('visitors are asked to sign in and see no menu link', async ({ page }) => {
  await page.goto('/assistant')
  await expect(page.getByRole('link', { name: 'Assistant' })).toHaveCount(0)
  await expect(page.getByLabel('Your question')).toHaveCount(0)
})
