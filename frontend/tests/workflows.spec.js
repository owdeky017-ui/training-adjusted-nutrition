import { test, expect } from '@playwright/test'
import path from 'node:path'

async function shot(page, name) {
  if (process.env.EVIDENCE_DIR) {
    await page.screenshot({path:path.join(process.env.EVIDENCE_DIR, name + '.png'), fullPage:true})
  }
}
async function foodShot(record, name) {
  const directory = process.env.FOOD_EVIDENCE_DIR || process.env.EVIDENCE_DIR
  if (directory) {
    await record.screenshot({path:path.join(directory, name + '.png')})
  }
}

async function signIn(page) {
  await page.goto('/')
  await expect(page).toHaveURL(/\/ui\/$/)
  await page.getByLabel('Email address').fill('demo@example.org')
  await page.getByLabel('Password', { exact:true }).fill('browser fixture only')
  await page.getByRole('button', { name:'Sign in' }).click()
  await expect(page.locator('.status-bar')).toBeVisible()
}

test('demo compares with Jinja and keeps the selected day during slow requests', async ({page}) => {
  await page.route('https://cdn.jsdelivr.net/**', route => route.abort())
  await signIn(page)
  await page.getByRole('button',{name:'Heavy (Nov 21)'}).click()
  await expect(page.locator('.status-bar')).toContainText('2026-11-21')
  await expect(page.locator('.notice')).toContainText('fixed target')
  const values = await page.locator('.grid-4 .big').allTextContents()
  const legacy = await page.context().newPage()
  // Use the locally installed Chart.js so the comparison also works offline.
  await legacy.route('https://cdn.jsdelivr.net/**', route => route.fulfill({
    path: path.resolve('node_modules/chart.js/dist/chart.umd.min.js'),
    contentType: 'application/javascript'
  }))
  await legacy.goto('/legacy?on_date=2026-11-21')
  await expect(legacy.locator('#proteinVal')).toHaveText(values[2])
  await expect(legacy.locator('#energyVal')).toHaveText(values[1])
  await expect(legacy.locator('#carbVal')).toHaveText(values[3])
  await expect(legacy.locator('#falseGreenAlert')).toBeVisible()
  await expect(legacy.locator('#trendChart')).toBeVisible()
  await legacy.waitForFunction(() => window.Chart?.getChart('trendChart')?.width > 0)
  await legacy.evaluate(() => window.Chart.getChart('trendChart').update('none'))
  await shot(legacy,'07-jinja-heavy-day')
  await legacy.locator('#foodInput').fill('1 can of oats')
  await legacy.getByRole('button',{name:'Add Food'}).click()
  await expect(legacy.locator('#foodFeedback')).toContainText('No usable weight for this portion')
  await legacy.locator('#cancelFood').click()
  await legacy.locator('#foodInput').fill('100g chiken breast')
  await legacy.locator('form').first().getByRole('button').click()
  await expect(legacy.locator('#matches')).toBeVisible()
  await legacy.locator('#cancelFood').click()
  await legacy.locator('#foodInput').fill('200g chicken breast')
  await legacy.getByRole('button',{name:'Add Food'}).click()
  await expect(legacy.locator('#foodFeedback')).toContainText('Saved')
  const addedFood = legacy.locator('.food-record').filter({hasText:'200g chicken breast'})
  await expect(addedFood).toContainText('Alias')
  await expect(addedFood).toContainText('Entered weight')
  await expect(addedFood).not.toContainText('available')
  await expect(addedFood).not.toContainText('%')
  await legacy.getByText('My profile').click()
  await legacy.getByText('← Dashboard').click()
  await expect(legacy).toHaveURL(/\/legacy$/)
  await legacy.getByText('My profile').click()
  await legacy.locator('a.brand').click()
  await expect(legacy).toHaveURL(/\/legacy$/)
  await legacy.goto('/login')
  await expect(legacy).toHaveURL(/\/ui\/$/)
  await legacy.close()
  await shot(page,'01-heavy-day')
  await page.getByRole('button',{name:'Carbohydrate'}).click()
  await expect(page.getByRole('img',{name:'carb trend'})).toBeVisible()
  let release, finish
  const completed = new Promise(resolve => { finish = resolve })
  const pause = new Promise(resolve => { release = resolve })
  await page.route('**/api/summary?on_date=2026-11-14', async route => {
    const response = await route.fetch()
    await pause
    await route.fulfill({response}).catch(() => {})
    finish()
  })
  const slow = page.waitForRequest('**/api/summary?on_date=2026-11-14')
  await page.getByText('Normal (Nov 14)').click()
  await slow
  await page.getByText('Deload (Nov 28)').click()
  await expect(page.locator('.status-bar')).toContainText('2026-11-28')
  release()
  await completed
  await expect(page.locator('.status-bar')).toContainText('2026-11-28')
  const profile = await page.context().newPage()
  await profile.goto('/ui/#profile')
  await expect(profile.getByLabel('Weight (kg)')).toBeVisible()
  await profile.reload()
  await expect(profile.getByLabel('Weight (kg)')).toBeVisible()
  await page.getByText('Sign out').click()
  await expect(profile.getByText('Welcome back')).toBeVisible()
  await expect(profile.getByLabel('Weight (kg)')).toHaveCount(0)
  await profile.close()
  await expect(page.getByText('Welcome back')).toBeVisible()
  await expect(page.locator('.status-bar')).toHaveCount(0)
})

test('phone registration, profile conflicts, meal review, training and CSV', async ({page}) => {
  await page.setViewportSize({width:390,height:844})
  await page.goto('/ui/#register')
  await expect(page.getByRole('heading', {name:'Create your account'})).toBeVisible()
  await shot(page,'02-registration')
  await page.getByLabel('Email address').fill('runner@example.org')
  await page.getByLabel('Password',{exact:true}).fill('second synthetic fixture')
  await page.getByLabel('Confirm password').fill('second synthetic fixture')
  await page.getByRole('button',{name:'Create account'}).click()
  await page.getByLabel('Weight (kg)').fill('75')
  await page.getByLabel('Height (cm)').fill('175')
  await page.getByLabel('Age (years)').fill('24')
  await page.getByLabel('Sex for BMR').selectOption('female')
  await page.getByLabel('Usual activity level').selectOption('1.55')
  await page.getByText('Open dashboard').click()
  await expect(page.locator('.status-bar')).toContainText('75 kg')
  await page.getByLabel('Food entry').fill('200g chicken breast grilled')
  await page.getByRole('button',{name:'Add Food'}).click()
  const foodRecord = page.locator('.food-record').first()
  await expect(foodRecord).toContainText('Standard name')
  await expect(foodRecord).toContainText('Entered weight')
  await expect(foodRecord).not.toContainText('available')
  await expect(foodRecord).toContainText('Carbs 0 g')
  await expect(foodRecord).not.toContainText('%')
  await foodShot(foodRecord, '08-entered-weight')
  await expect(page.getByLabel('Grams')).toHaveCount(0)
  await page.getByLabel(/^Delete food/).click()
  await expect(page.getByLabel(/^Delete food/)).toHaveCount(0)
  await page.getByLabel('Food entry').fill('100g chiken breast')
  await page.getByText('Add Food').click()
  await expect(page.getByLabel('Grams')).toHaveValue('100')
  await shot(page,'03-review-food')
  await page.getByText('Cancel',{exact:true}).click()
  await expect(page.getByText('No entries for this day.')).toHaveCount(2)
  await page.getByText('Add Food').click()
  await page.getByLabel('Grams').fill('200')
  await page.getByText('Confirm food').click()
  await expect(page.locator('.grid-4 .big').nth(2)).toContainText('62 /')
  await page.reload()
  await expect(foodRecord).toContainText('User confirmed')
  await expect(foodRecord).toContainText('Edited weight')
  await expect(foodRecord).toContainText('200 g')
  await foodShot(foodRecord, '09-edited-weight')
  await page.getByLabel(/^Delete food/).click()
  await expect(page.locator('.grid-4 .big').nth(2)).toContainText('0 /')
  await page.getByLabel('Food entry').fill('zzunlistedxyz')
  await page.getByText('Add Food').click()
  await page.getByText('Keep unresolved').click()
  await expect(foodRecord).toContainText('Unresolved')
  await expect(foodRecord).not.toContainText(/available|No weight|Missing|Weight source/)
  await expect(page.locator('.notice')).toContainText('1 incomplete food entry')
  await foodShot(foodRecord, '10-unresolved')
  await page.getByLabel(/^Delete food/).click()
  await expect(foodRecord).toHaveCount(0)
  await page.getByText('Add Session').click()
  await expect(page.getByText(/Enter 5–600/)).toBeVisible()
  await page.getByLabel('Minutes').fill('60')
  await page.getByLabel('RPE',{exact:true}).fill('7')
  await page.getByText('Add Session').click()
  await expect(page.getByText(/Acute 420/)).toBeVisible()
  await page.getByLabel(/^Delete exercise/).click()
  await expect(page.getByText(/Acute 0/)).toBeVisible()
  await page.getByText('My profile').click()
  await page.getByLabel('Weight (kg)').fill('76')
  const other = await page.context().newPage()
  await other.goto('/ui/#profile')
  await other.getByLabel('Weight (kg)').fill('77')
  await page.getByText('Save changes').click()
  await expect(page.getByText('Profile saved.')).toBeVisible()
  await expect(page.getByRole('img',{name:/Weight by saved profile/})).toBeVisible()
  await page.locator('#entries summary').first().click()
  await shot(page,'04-saved-history')
  await other.getByText('Save changes').click()
  await expect(other.getByText(/Profile changed/)).toBeVisible()
  await shot(other,'05-stale-tab')
  await other.close()
  await page.getByText('← Dashboard').click()
  await expect(page.locator('.status-bar')).toContainText('76 kg')
  await page.getByText('Import or export CSV').click()
  const csv = Buffer.from('import_id,date,type,food,duration_min,rpe\na1,2026-11-28,food,oats,,\n')
  const file = {name:'fixture.csv',mimeType:'text/csv',buffer:csv}
  await page.getByLabel('Import CSV').setInputFiles(file)
  await page.getByText('Import 1 row').click()
  await expect(page.getByText('Imported 1 row.')).toBeVisible()
  await page.getByLabel('Import CSV').setInputFiles(file)
  await expect(page.getByText(/previously imported/)).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByText('Export 28 days').click()
  expect((await download).suggestedFilename()).toBe('personal-logs.csv')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await shot(page,'06-csv-retry')
})


test('one bowl and one cup use the selected food reference and survive reload', async ({page}) => {
  await signIn(page)
  await page.getByLabel('Dashboard date').fill('2026-12-19')
  await expect(page.locator('.status-bar')).toContainText('2026-12-19')
  const records = page.locator('.food-record')
  for (const [text, grams, energy] of [
    ['1 bowl of rice', '180 g', '234 kcal'],
    ['1 cup of broccoli', '100 g', '35 kcal']
  ]) {
    await page.getByLabel('Food entry').fill(text)
    await page.getByRole('button', {name:'Add Food'}).click()
    const row = records.filter({hasText:text})
    await expect(row.locator('.food-title')).toContainText(grams)
    await expect(row).toContainText(energy)
    await expect(row).toContainText('Food-specific portion')
    await expect(row).not.toContainText(/available|Missing/)
  }
  await page.reload()
  await expect(records).toHaveCount(2)
  await expect(page.locator('.grid-4 .big').nth(1)).toContainText('269 /')
  await expect(page.locator('.food-missing')).toHaveCount(0)
  await foodShot(records.filter({hasText:'1 bowl of rice'}), '11-rice')
  await page.setViewportSize({width:390,height:844})
  await foodShot(records.filter({hasText:'1 cup of broccoli'}), '12-broccoli')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('invalid weight, missing portion and unknown name give distinct guidance', async ({page}) => {
  await page.setViewportSize({width:390,height:844})
  await signIn(page)
  await page.getByLabel('Dashboard date').fill('2026-12-23')
  await expect(page.locator('.status-bar')).toContainText('2026-12-23')
  const input = page.getByLabel('Food entry')
  const add = page.getByRole('button',{name:'Add Food'})
  const form = page.locator('section').filter({has:input})
  for (const [text, message, filename] of [
    ['0g oats', 'Enter a weight from 0.1 to 100,000 g.', '01-out-of-range'],
    ['1 can of oats', 'No usable weight for this portion.', '02-no-portion'],
    ['1 can of zzunlistedxyz', 'Try a more specific food name', '04-no-name-for-portion'],
    ['zzunlistedxyz', 'No food identified.', '03-unknown']
  ]) {
    await input.fill(text)
    await add.click()
    await expect(form.locator('.review')).toContainText(message)
    await expect(form.getByText('Keep unresolved')).toBeVisible()
    await expect(form.getByLabel('Grams')).toHaveCount(0)
    await expect(page.locator('.food-record')).toHaveCount(0)
    if (process.env.WEIGHT_EVIDENCE_DIR) {
      await form.screenshot({path:path.join(process.env.WEIGHT_EVIDENCE_DIR, filename + '.png')})
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
    await form.getByText('Cancel').click()
  }
  await input.fill('40g oats')
  await add.click()
  await expect(page.locator('.food-record')).toContainText('Entered weight')
  await expect(page.locator('.food-title')).toContainText('40 g')
})

test('retry a failed read and avoid a duplicate write on a double click', async ({page}) => {
  await signIn(page)
  await page.route('**/api/summary?on_date=2026-11-27', route => route.fulfill({
    status:503, json:{detail:'Temporary read failure'}
  }), {times:1})
  await page.getByText('← Prev').click()
  await expect(page.getByRole('alert')).toContainText('Temporary read failure')
  await page.getByRole('button',{name:'Retry'}).click()
  await expect(page.locator('.status-bar')).toContainText('2026-11-27')
  await page.getByText('Next →').click()
  await expect(page.locator('.status-bar')).toContainText('2026-11-28')
  await page.getByText('My profile').click()
  await expect(page.getByLabel('Weight (kg)')).toBeVisible()
  await page.goBack()
  await expect(page.locator('.status-bar')).toContainText('2026-11-28')

  let release
  const gate = new Promise(resolve => { release = resolve })
  let writes = 0
  await page.route('**/api/exercise', async route => {
    writes++
    await gate
    await route.continue()
  })
  await page.getByLabel('Minutes').fill('35')
  await page.getByLabel('RPE',{exact:true}).fill('5')
  const saved = page.waitForResponse('**/api/exercise')
  const button = page.getByText('Add Session')
  await button.dblclick()
  await expect(button).toBeDisabled()
  release()
  expect((await saved).ok()).toBe(true)
  await expect(button).toBeEnabled()
  expect(writes).toBe(1)
})

test('find an exercise, reload two sessions and delete only the linked log', async ({page}) => {
  const capture = async (target, filename) => {
    if (process.env.LIBRARY_EVIDENCE_DIR) {
      await target.screenshot({path:path.join(process.env.LIBRARY_EVIDENCE_DIR, filename + '.png')})
    }
  }
  await signIn(page)
  await page.getByLabel('Dashboard date').fill('2026-12-17')
  await expect(page.locator('.status-bar')).toContainText('2026-12-17')
  await expect(page).toHaveURL(/on_date=2026-12-17/)
  const form = page.locator('.training-form')
  const log = page.locator('section').filter({has:page.getByRole('heading', {name:'Training Log (Selected Day)'})})
  const add = page.getByText('Add Session')
  const fill = async (mins, rpe) => {
    await page.getByLabel('Minutes').fill(mins)
    await page.getByLabel('RPE',{exact:true}).fill(rpe)
    await add.click()
  }
  await fill('60','7')
  await expect(log).toContainText('General session')
  await expect(page.getByText(/Acute 420/)).toBeVisible()
  await page.getByText('Browse exercises').click()
  const search = page.getByLabel('Search exercises')
  await search.fill('zzunknown')
  await expect(form).toContainText('No exercises found')
  await expect(add).toBeDisabled()
  await search.fill('barbell')
  await expect(page.locator('.exercise-results button')).toHaveCount(4)
  await expect(form).not.toContainText('Session saved')
  await capture(form,'01-search')
  await page.getByRole('button',{name:/Barbell Squat/}).click()
  await expect(form).toContainText('Quadriceps, Glutes')
  await form.getByText('Clear',{exact:true}).click()
  await expect(form).not.toContainText('Barbell Squat')
  await page.getByText('Browse exercises').click()
  await search.fill('squat')
  await page.getByRole('button',{name:/Barbell Squat/}).click()
  await page.getByText('Change exercise').click()
  await form.getByText('Cancel').click()
  await expect(form).toContainText('Barbell Squat')
  await page.getByLabel('Minutes').fill('30')
  await page.getByLabel('RPE',{exact:true}).fill('6')
  await capture(form,'02-selected')
  await add.click()
  await expect(page.getByText(/Acute 600/)).toBeVisible()
  await page.reload()
  const linked = log.locator('.training-record').filter({hasText:'Barbell Squat'})
  await expect(linked).toContainText('Load 180')
  await expect(log).toContainText('Load 420')
  await expect(log.locator('.training-record')).toHaveCount(2)
  await capture(log,'03-reloaded')
  await page.setViewportSize({width:390,height:844})
  await expect(linked).toContainText('Barbell · Quadriceps, Glutes')
  await capture(log,'04-phone')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await linked.getByRole('button',{name:/Delete exercise/}).click()
  await expect(page.getByText(/Acute 420/)).toBeVisible()
  await expect(linked).toHaveCount(0)
  await expect(log.locator('.training-record')).toHaveCount(1)
  await capture(log,'05-after-delete')
  await page.getByText('Browse exercises').click()
  await search.fill('squat')
  await expect(page.getByRole('button',{name:/Barbell Squat/})).toBeVisible()
  await search.press('Escape')
  await expect(add).toBeEnabled()
})

test('combine exercise terms without reloading on spaces or selecting stale rows', async ({page}) => {
  await signIn(page)
  await page.clock.install()
  const requests = []
  let release
  const gate = new Promise(resolve => { release = resolve })
  await page.route('**/api/exercises?*', async route => {
    const term = new URL(route.request().url()).searchParams.get('q')
    requests.push(term)
    if (term === 'barbell glutes') await gate
    if (term === 'bench barbell' && requests.filter(t => t === term).length === 1) {
      return route.fulfill({status:503, json:{detail:'Try the search again.'}})
    }
    await route.continue()
  })
  await page.getByText('Browse exercises').click()
  const input = page.getByLabel('Search exercises')
  const list = page.getByRole('group', {name:'Exercise results'})
  const buttons = list.getByRole('button')
  await expect(buttons).toHaveCount(10)
  await input.fill('barbell')
  await expect(buttons).toHaveCount(4)
  const height = (await list.boundingBox()).height
  await input.fill('  barbell  ')
  await page.clock.fastForward(500)
  await expect(buttons.first()).toBeEnabled()
  expect(requests).toEqual(['', 'barbell'])

  await input.fill('barbell  glutes')
  try {
    await expect.poll(() => requests.at(-1)).toBe('barbell glutes')
    await expect(buttons).toHaveCount(4)
    await expect(buttons.first()).toBeDisabled()
    expect((await list.boundingBox()).height).toBe(height)
  } finally { release() }
  await expect(buttons).toHaveCount(1)
  await expect(buttons).toContainText('Barbell Squat')
  await expect(buttons).toBeEnabled()
  if (process.env.SEARCH_EVIDENCE_DIR) {
    await page.locator('.training-form').screenshot({
      path:path.join(process.env.SEARCH_EVIDENCE_DIR, '01-barbell-glutes.png')
    })
  }
  await input.fill('bench barbell')
  await expect(page.getByRole('alert')).toContainText('Try the search again.')
  await page.getByRole('button', {name:'Retry search'}).click()
  await expect(buttons).toHaveCount(1)
  await expect(buttons).toContainText('Barbell Bench Press')
})
