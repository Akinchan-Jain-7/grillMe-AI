import path from 'node:path'

import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

const RESUME = path.join(import.meta.dirname, 'fixtures', 'resume.pdf')
const JD =
  'Backend Engineer (SDE-1). Requirements: Python, FastAPI, PostgreSQL, Docker, Kubernetes, ' +
  'system design, REST APIs. Nice to have: Redis, AWS, Kafka.'

function uniqueEmail(prefix: string): string {
  return `${prefix}-${String(Date.now())}-${String(Math.floor(Math.random() * 1e6))}@example.com`
}

async function register(page: Page, email: string): Promise<void> {
  await page.goto('/register')
  await page.getByLabel('Full name').fill('E2E Candidate')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill('e2e-test-pass-123')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(/\/app/)
}

test('register, upload resume + JD, match, interview, report', async ({ page }) => {
  await register(page, uniqueEmail('journey'))

  await page.goto('/app/setup')
  await page.getByTestId('resume-input').setInputFiles(RESUME)
  await expect(page.getByText('Resume uploaded and parsed.')).toBeVisible()
  await expect(page.getByText(/Projects we'll grill you on: CampusCart/)).toBeVisible()

  await page.getByLabel('Job description').fill(JD)
  await page.getByRole('button', { name: 'Save job' }).click()
  await expect(page.getByRole('img', { name: /match: \d+ out of 100/ })).toBeVisible()
  await expect(page.getByText('Missing: kubernetes').first()).toBeVisible()

  await page.getByRole('radio', { name: 'HR round' }).click()
  await page.getByRole('radio', { name: 'Text interview' }).click()
  await page.getByRole('button', { name: 'Start interview' }).click()
  await expect(page).toHaveURL(/\/app\/interview\//)

  // Answer until the interview finishes (5 questions, possibly a follow-up or two).
  for (let i = 0; i < 15; i++) {
    const answer = page.getByLabel('Your answer')
    await expect(answer).toBeVisible()
    await answer.fill(
      'Situation: final-year project. Task: lead the backend. Action: I designed the API, ' +
        'wrote tests and fixed a slow query. Result: the app served 300 students reliably.',
    )
    await page.getByRole('button', { name: 'Submit answer' }).click()
    await expect(page.getByRole('img', { name: /score:/ })).toBeVisible()
    const report = page.getByRole('button', { name: 'See your report' })
    if (await report.isVisible()) {
      await report.click()
      break
    }
    await page.getByRole('button', { name: 'Next question' }).click()
  }

  await expect(page.getByRole('heading', { name: 'Your interview report' })).toBeVisible()
  await expect(page.getByRole('img', { name: /overall: [\d.]+ out of 10/ })).toBeVisible()
  await expect(page.getByText('Question by question')).toBeVisible()
})

test.describe('live voice interview', () => {
  // Chromium's fake microphone beeps once a second, so an answer never falls silent by itself:
  // the journey presses "I'm done". Ending on silence is unit-tested in liveAudio.test.ts.
  test.use({ permissions: ['microphone'] })

  test('join, answer by voice and by typing, get the report', async ({ page }) => {
    await register(page, uniqueEmail('live'))
    await page.goto('/app/setup')
    await page.getByRole('radio', { name: 'Custom round' }).click()
    await page.getByLabel('Questions').fill('2')
    await expect(page.getByRole('radio', { name: 'Live voice interview' })).toBeChecked()
    await page.getByRole('button', { name: 'Start interview' }).click()

    await page.getByRole('button', { name: 'Join interview' }).click()
    await expect(page.getByText(/thanks for joining me today/)).toBeVisible()
    const status = page.getByRole('status').filter({ hasText: 'Listening to you' })

    await expect(status).toBeVisible({ timeout: 40_000 })
    await page.waitForTimeout(1500) // say something (the fake microphone beeps)
    await page.getByRole('button', { name: "I'm done" }).click()

    await expect(page.getByText(/Thanks, that makes sense/)).toBeVisible()
    await expect(page.getByText(/Question 2 of 2/)).toBeVisible()
    await expect(status).toBeVisible({ timeout: 40_000 })
    await page.getByRole('button', { name: 'Type' }).click()
    await page
      .getByLabel('Your answer')
      .fill('I would add an index, check the query plan and cache the hot rows in Redis.')
    await page.getByRole('button', { name: 'Send answer' }).click()

    // The interviewer says goodbye, the answers are scored, and the report opens by itself.
    await expect(page.getByRole('heading', { name: 'Your interview report' })).toBeVisible({
      timeout: 40_000,
    })
    await expect(page.getByText('Question by question')).toBeVisible()
  })
})

test('practice: try the demo and answer a daily question', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Try the demo' }).click()
  await expect(page.getByRole('heading', { name: /ready to get grilled/ })).toBeVisible()
  await expect(page.getByText('Score trend')).toBeVisible()

  await page.getByRole('link', { name: 'Practice', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Daily practice' })).toBeVisible()
  const unanswered = page.getByRole('button', { name: 'Check my answer' })
  if ((await unanswered.count()) > 0) {
    const before = await unanswered.count()
    await page.getByPlaceholder('Your answer…').first().fill('A clear answer with an example.')
    await unanswered.first().click()
    await expect(unanswered).toHaveCount(before - 1)
  }
  await expect(page.getByRole('img', { name: /score:/ }).first()).toBeVisible()
})

test('delete account removes access', async ({ page }) => {
  const email = uniqueEmail('delete')
  await register(page, email)
  await page.goto('/app/settings')
  await page.getByRole('button', { name: 'Delete my account' }).click()
  const confirm = page.getByRole('button', { name: 'Delete forever' })
  await expect(confirm).toBeDisabled()
  await page.getByLabel('Type DELETE').fill('DELETE')
  await confirm.click()
  await expect(page).toHaveURL('/')

  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill('e2e-test-pass-123')
  await page.getByRole('button', { name: 'Log in' }).click()
  await expect(page.getByRole('alert')).toHaveText('Invalid email or password')
})

test('key screens have no serious accessibility violations', async ({ page }) => {
  const check = async (url: string) => {
    await page.goto(url)
    await page.waitForLoadState('networkidle')
    const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze()
    const serious = results.violations.filter((v) =>
      ['serious', 'critical'].includes(v.impact ?? ''),
    )
    expect(
      serious.map(
        (v) => `${v.id}: ${v.help} -> ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`,
      ),
      url,
    ).toEqual([])
  }
  await check('/')
  await check('/login')
  await page.getByRole('link', { name: 'GrillMe AI home' }).click()
  await page.getByRole('button', { name: 'Try the demo' }).click()
  await expect(page.getByText('Score trend')).toBeVisible()
  await check('/app')
  await check('/app/practice')
  await check('/app/settings')
})

test('no horizontal scrolling at phone, tablet and laptop widths', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Try the demo' }).click()
  await expect(page.getByText('Score trend')).toBeVisible()
  for (const width of [375, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 })
    for (const url of ['/app', '/app/setup', '/app/practice', '/app/history', '/app/settings']) {
      await page.goto(url)
      await page.waitForLoadState('networkidle')
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      )
      expect(overflow, `${url} at ${String(width)}px`).toBeLessThanOrEqual(0)
    }
  }
})
