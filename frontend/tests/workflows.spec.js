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

for (const legacy of [false, true]) {
  const ui = legacy ? 'legacy' : 'react'
  test(ui + ' requires a USDA portion choice and keeps the selected source after reload', async ({page}) => {
    await signIn(page)
    if (legacy) {
      await page.route('https://cdn.jsdelivr.net/**', route => route.fulfill({
        path: path.resolve('node_modules/chart.js/dist/chart.umd.min.js'), contentType: 'application/javascript'
      }))
      await page.goto('/legacy?on_date=2026-12-29')
    } else {
      await page.setViewportSize({width:390, height:844})
      await page.getByLabel('Dashboard date').fill('2026-12-29')
      await expect(page.locator('.status-bar')).toContainText('2026-12-29')
    }
    const input = legacy ? page.locator('#foodInput') : page.getByLabel('Food entry')
    const confirm = page.getByRole('button', {name:legacy ? 'Confirm' : 'Confirm food', exact:true})
    const choices = page.getByLabel('Suggested foods')
    await input.fill('1 cup of bananas raw')
    await page.getByRole('button', {name:'Add Food'}).click()
    await expect(confirm).toBeDisabled()
    await expect(choices.locator('option')).toHaveCount(3)
    await choices.selectOption({index:1})
    await expect(page.getByLabel('Grams')).toHaveValue('225')
    await choices.selectOption({index:2})
    await expect(page.getByLabel('Grams')).toHaveValue('150')
    await expect(page.locator(legacy ? '#portionDetail' : '.portion-detail')).toContainText('cup, sliced')
    if (!legacy) expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
    await foodShot(page.locator(legacy ? '#reviewFood' : '.review'), ui + '-review')
    await confirm.click()
    const saved = page.locator('.food-record').filter({hasText:'portion 93512'})
    await expect(saved).toContainText('USDA portion estimate')
    await page.reload()
    await expect(saved).toContainText('150 g')
    await expect(saved).toContainText('FDC 173944')
    await foodShot(saved, ui + '-saved')
    await saved.getByRole('button').click()
    await expect(saved).toHaveCount(0)
  })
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
  await expect(legacy.getByLabel('Suggested foods')).toBeVisible()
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
  await expect(page.getByText(/Minutes must be 5–600/)).toBeVisible()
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
  await form.getByLabel('Session type').selectOption('basketball')
  await fill('60','7')
  await expect(log).toContainText('Basketball')
  await expect(log).toContainText('Manual entry')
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
  await form.getByLabel('Session type').selectOption('strength')
  await capture(form,'02-selected')
  await add.click()
  await expect(page.getByText(/Acute 600/)).toBeVisible()
  await page.reload()
  const linked = log.locator('.training-record').filter({hasText:'Barbell Squat'})
  await expect(linked).toContainText('Strength')
  await expect(linked).toContainText('Manual entry')
  await expect(linked).toContainText('2026-12-17')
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

test('CSV sessions show their source and count once after reload', async ({page}) => {
  await signIn(page)
  const day = '2026-12-09'
  await page.getByLabel('Dashboard date').fill(day)
  await expect(page.locator('.status-bar')).toContainText(day)
  await page.getByText('Import or export CSV').click()
  const csv = Buffer.from('import_id,date,type,food,duration_min,rpe\ntraining-1,' + day + ',exercise,,25,4\n')
  await page.getByLabel('Import CSV').setInputFiles({name:'training.csv', mimeType:'text/csv', buffer:csv})
  await page.getByText('Import 1 row').click()
  await expect(page.getByText('Imported 1 row.')).toBeVisible()
  await page.reload()
  const record = page.locator('.training-record')
  await expect(record).toHaveCount(1)
  await expect(record).toContainText('CSV import')
  await expect(record).toContainText('General session')
  await expect(record).toContainText('Load 100')
  await expect(page.getByText(/Acute 100/)).toBeVisible()
  if (process.env.LIBRARY_EVIDENCE_DIR) {
    await record.screenshot({path:path.join(process.env.LIBRARY_EVIDENCE_DIR, '06-csv.png')})
  }
})

test('strength volume, distance and reported kcal stay separate from session load', async ({page}) => {
  const capture = async (target, name) => {
    if (process.env.DETAILS_EVIDENCE_DIR) {
      await target.screenshot({path:path.join(process.env.DETAILS_EVIDENCE_DIR, name + '.png')})
    }
  }
  await signIn(page)
  const day = '2026-12-31'
  await page.getByLabel('Dashboard date').fill(day)
  await expect(page.locator('.status-bar')).toContainText(day)
  const form = page.locator('.training-form')
  const type = form.getByLabel('Session type')
  const submit = form.getByText('Add Session')
  const log = page.locator('section').filter({has:page.getByRole('heading', {name:'Training Log (Selected Day)'})})
  const rows = log.locator('.training-record')
  await type.selectOption('strength')
  await form.getByText('Browse exercises').click()
  await form.getByLabel('Search exercises').fill('squat')
  await form.getByRole('button', {name:/Barbell Squat/}).click()
  await form.getByLabel('Minutes').fill('30')
  await form.getByLabel('RPE', {exact:true}).fill('6')
  await form.getByLabel('Sets', {exact:true}).fill('4')
  await form.getByLabel('Reps per set').fill('8')
  await form.getByLabel('Weight (kg)').fill('80')
  await form.getByLabel('Workout energy').fill('225')
  await capture(form, '01-strength')
  await submit.click()
  await expect(rows).toContainText('Volume 2560 kg')
  await expect(rows).toContainText('Reported workout energy 225 kcal')
  await expect(rows).toContainText('Load 180')
  await expect(page.getByText(/Acute 180/)).toBeVisible()
  await capture(log, '02-strength-log')

  await page.setViewportSize({width:390,height:844})
  await type.selectOption('strength')
  await form.getByLabel('Sets', {exact:true}).fill('3')
  await type.selectOption('running')
  await expect(form.getByLabel('Sets', {exact:true})).toHaveCount(0)
  await form.getByLabel('Minutes').fill('25')
  await form.getByLabel('RPE', {exact:true}).fill('5')
  await form.getByLabel('Distance (km)').fill('0')
  await submit.click()
  await expect(form.getByRole('status')).toContainText('Distance (km)')
  await expect(rows).toHaveCount(1)
  await capture(form, '03-distance-validation')
  await form.getByLabel('Distance (km)').fill('5.125')
  await capture(form, '04-running')
  await submit.click()
  await expect(page.getByText(/Acute 305/)).toBeVisible()
  await page.reload()
  const run = rows.filter({hasText:'Running'})
  await expect(run).toContainText('5.125 km')
  await expect(run).toContainText('Load 125')
  await expect(run).not.toContainText(/Volume|kcal|sets/)
  await expect(rows.filter({hasText:'Barbell Squat'})).toContainText('Volume 2560 kg')
  await expect(rows).toHaveCount(2)
  await capture(log, '05-reloaded')
  await run.getByRole('button', {name:/Delete exercise/}).click()
  await expect(page.getByText(/Acute 180/)).toBeVisible()
  await type.selectOption('cycling')
  await form.getByLabel('Minutes').fill('45')
  await form.getByLabel('RPE', {exact:true}).fill('4')
  await form.getByLabel('Distance (km)').fill('18.75')
  await submit.click()
  await expect(rows.filter({hasText:'Cycling'})).toContainText('18.75 km')
  await expect(page.getByText(/Acute 360/)).toBeVisible()
  await capture(log, '06-cycling')
  for (const card of [form, log]) {
    expect(await card.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true)
  }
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

async function reviewShot(target, name) {
  if (process.env.REVIEW_EVIDENCE_DIR) {
    await target.screenshot({path:path.join(process.env.REVIEW_EVIDENCE_DIR, name + '.png')})
  }
}

test('invalid calendar links recover while leap days remain selectable', async ({page}) => {
  await signIn(page)
  const days = []
  page.on('request', request => {
    const url = new URL(request.url())
    if (url.pathname === '/api/summary') days.push(url.searchParams.get('on_date'))
  })
  for (const day of ['2026-11-31', '2026-02-29', '0001-01-01', '2028-02-29']) {
    const expected = day === '2028-02-29' ? day : '2026-11-28'
    await page.goto('/ui/?on_date=' + day)
    await expect(page.locator('.status-bar')).toContainText(expected)
    await expect(page.getByLabel('Dashboard date')).toHaveValue(expected)
    expect(new URL(page.url()).searchParams.get('on_date')).toBe(expected)
    await expect(page.getByRole('alert')).toHaveCount(0)
  }
  expect(days.every(day => ['2026-11-28', '2028-02-29'].includes(day))).toBe(true)
})

test('24-minute run survives reload and a successful delete clears the previous failure', async ({page}) => {
  await signIn(page)
  await page.getByLabel('Dashboard date').fill('2027-01-03')
  await expect(page.locator('.status-bar')).toContainText('2027-01-03')
  const form = page.locator('.training-form')
  await form.getByLabel('Session type').selectOption('running')
  const minutes = form.getByLabel('Minutes')
  await form.getByLabel('RPE',{exact:true}).fill('6')
  await form.getByLabel('Distance (km)').fill('5.1')
  for (const invalid of ['4','24.5','601']) {
    await minutes.fill(invalid)
    await form.getByText('Add Session').click()
    await expect(form.locator('.feedback')).toContainText('Minutes must be 5–600')
  }
  await minutes.fill('24')
  await form.getByText('Add Session').click()
  const record = page.locator('.training-record')
  await expect(record).toContainText('Load 144')
  await page.reload()
  await expect(record).toContainText('5.1 km')
  await expect(record).toContainText('24 min')
  await expect(record).toContainText('Load 144')
  await reviewShot(page.locator('section').filter({has:record}), '01-running-log')
  await page.route('**/api/exercise/*', route =>
    route.fulfill({status:503, json:{detail:'Temporary deletion error.'}}), {times:1})
  await record.getByRole('button').click()
  await expect(page.getByRole('alert')).toHaveText('Temporary deletion error.')
  await record.getByRole('button').click()
  await expect(record).toHaveCount(0)
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('item counts use a per-item reference or ask for a total weight', async ({page}) => {
  await page.setViewportSize({width:390,height:844})
  await signIn(page)
  await page.getByLabel('Dashboard date').fill('2027-01-04')
  await expect(page.locator('.status-bar')).toContainText('2027-01-04')
  const input = page.getByLabel('Food entry')
  const form = page.locator('section').filter({has:input})
  const add = form.getByText('Add Food')
  for (const [i, text] of ['2 bananas', '2 eggs', '2 apples'].entries()) {
    await input.fill(text)
    await add.click()
    await expect(page.locator('.food-record')).toHaveCount(i+1)
  }
  await page.reload()
  const rows = page.locator('.food-record')
  await expect(rows).toHaveCount(3)
  for (const [text,grams] of [['2 bananas','240 g'],['2 eggs','100 g'],['2 apples','300 g']]) {
    const row = rows.filter({hasText:text})
    await expect(row.locator('.food-title')).toContainText(grams)
    await expect(row).toContainText('Estimated by item count')
  }
  await reviewShot(rows.filter({hasText:'2 bananas'}), '02-banana-count')
  await input.fill('2 oats')
  await add.click()
  const total = form.getByLabel('Total grams')
  await expect(total).toHaveValue('')
  await expect(form.locator('.review')).not.toContainText('null g')
  await reviewShot(form, '03-total-required')
  await form.getByText('Confirm food').click()
  await expect(rows).toHaveCount(3)
  await total.fill('65')
  await form.getByText('Confirm food').click()
  const saved = rows.filter({hasText:'2 oats'})
  await expect(saved).toContainText('65 g')
  await expect(saved).toContainText('Edited weight')
  await reviewShot(saved, '04-total-saved')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

test('the 20-result hint disappears after narrowing the search', async ({page}) => {
  await signIn(page)
  await page.route('**/api/exercises?q=', route => route.fulfill({json:
    Array.from({length:20}, (_,i) => ({id:i+1,name:'Example '+i,primary_muscles:[]}))
  }))
  await page.getByText('Browse exercises').click()
  const hint = page.getByText(/Showing up to 20 results/)
  await expect(hint).toBeVisible()
  await page.getByLabel('Search exercises').fill('barbell glutes')
  await expect(page.locator('.exercise-results button')).toHaveCount(1)
  await expect(hint).toHaveCount(0)
})

test('library filters keep the pending session and save exactly one chosen exercise', async ({page}) => {
  await signIn(page)
  const day = '2027-01-08'
  await page.getByLabel('Dashboard date').fill(day)
  await expect(page.locator('.status-bar')).toContainText(day)
  const form = page.locator('.training-form')
  await form.getByLabel('Session type').selectOption('strength')
  for (const [label,value] of [['Minutes','24'],['RPE','6'],['Sets','3'],['Reps per set','10'],['Weight (kg)','20']]) {
    await form.getByLabel(label,{exact:true}).fill(value)
  }
  let writes = 0
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().endsWith('/api/exercise')) writes++
  })
  await form.getByRole('link',{name:/Open full library/}).click()
  await expect(page).toHaveURL(/on_date=2027-01-08#exercises$/)
  const lib = page.locator('.library')
  await lib.getByLabel('Primary muscle').selectOption('chest')
  await lib.getByLabel('Equipment').selectOption('barbell')
  await lib.getByLabel('Difficulty').selectOption('intermediate')
  await lib.getByLabel('Search exercises').fill('bench')
  await expect(lib.locator('.lib-row')).toHaveCount(1)
  await lib.locator('.lib-row').click()
  const detail = lib.getByRole('region',{name:'Exercise details'})
  await expect(detail.getByRole('heading',{name:'Barbell Bench Press'})).toBeVisible()
  await expect(detail).toContainText('No instructions recorded')
  await expect(detail).toContainText('Video demonstration unavailable')
  await expect(lib.locator('img,video,iframe')).toHaveCount(0)
  await detail.getByText('Add to training').click()
  await expect(form.locator('.exercise-choice')).toContainText('Barbell Bench Press')
  await expect(form.getByLabel('Minutes')).toHaveValue('24')
  await expect(form.getByLabel('Session type')).toHaveValue('strength')
  await expect(page.getByLabel('Dashboard date')).toHaveValue(day)
  expect(writes).toBe(0)
  await form.getByText('Add Session').click()
  const row = page.locator('.training-record')
  await expect(row).toContainText('Volume 600 kg')
  await page.reload()
  await expect(row).toHaveCount(1)
  await expect(row).toContainText('Barbell Bench Press')
  await expect(row).toContainText('Load 144')
  expect(writes).toBe(1)
})

test('library mobile navigation retains filters, handles empty results and retries a missing detail', async ({page}) => {
  await page.setViewportSize({width:390,height:844})
  await signIn(page)
  await page.goto('/ui/#exercises')
  const lib = page.locator('.library')
  const search = lib.getByLabel('Search exercises')
  await search.fill('zzzz-unlisted')
  await expect(lib.getByText('No exercises found')).toBeVisible()
  await lib.getByText('Show all exercises').click()
  await expect(search).toHaveValue('')
  await lib.getByLabel('Primary muscle').selectOption('glutes')
  await search.fill('squat')
  await expect(lib.locator('.lib-row')).toHaveCount(1)
  await page.route('**/api/exercises/1', route =>
    route.fulfill({status:503, json:{detail:'Detail temporarily unavailable.'}}), {times:1})
  await lib.getByRole('button',{name:/Barbell Squat/}).click()
  const detail = lib.locator('.lib-detail')
  await expect(detail.getByRole('alert')).toContainText('temporarily unavailable')
  await expect(detail.getByText('Add to training')).toHaveCount(0)
  await detail.getByRole('button',{name:'Retry'}).click()
  await expect(detail.locator('h2')).toHaveText('Barbell Squat')
  await detail.getByText(/Back to results/).click()
  await expect(search).toHaveValue('squat')
  await expect(lib.getByLabel('Primary muscle')).toHaveValue('glutes')
  await expect(lib.locator('.lib-row')).toHaveCount(1)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await lib.getByRole('button',{name:/Barbell Squat/}).click()
  await detail.getByText('Add to training').click()
  await expect(page.locator('.exercise-choice')).toContainText('Barbell Squat')
  await page.getByRole('link',{name:'Exercise library'}).click()
  await lib.getByRole('link',{name:/Dashboard/}).click()
  await expect(page.locator('.exercise-choice')).toContainText('Barbell Squat')
})

test('only equipment uses the No equipment label', async ({page}) => {
  await signIn(page)
  const item = {id:702, name:'Fixture movement', equipment:'none', level:'none',
    category:'none', mechanic:'none', force:'none', primary_muscles:[]}
  await page.route('**/api/exercises/filters', route => route.fulfill({json:{
    equipment:['none'], levels:['none'], muscles:[]
  }}))
  await page.route('**/api/exercises/library?*', route => route.fulfill({json:{
    items:[item], total:1, page:1, page_size:12
  }}))
  await page.route('**/api/exercises/702', route => route.fulfill({json:item}))
  await page.getByRole('link',{name:'Exercise library'}).click()
  const lib = page.locator('.library')
  await expect(lib.getByLabel('Equipment').locator('option[value="none"]')).toHaveText('No equipment')
  await expect(lib.getByLabel('Difficulty').locator('option[value="none"]')).toHaveText('None')
  await expect(lib.locator('.lib-caption')).toContainText('No equipment')
  await expect(lib.locator('.lib-level')).toHaveText('None')
  const facts = lib.locator('.lib-detail dl div')
  await expect(facts.filter({hasText:'Equipment'}).locator('dd')).toHaveText('No equipment')
  for (const field of ['Difficulty', 'Category', 'Mechanics', 'Force']) {
    await expect(facts.filter({hasText:field}).locator('dd')).toHaveText('None')
  }
})

test('unavailable catalogue fields stay explicit and slow details cannot select another row', async ({page}) => {
  await signIn(page)
  let release
  const pause = new Promise(resolve => { release = resolve })
  const unknown = {id:700,name:'Same name',level:null,equipment:null,primary_muscles:[],met:null}
  const known = {...unknown,id:701,level:'expert',equipment:'barbell'}
  await page.route('**/api/exercises/library?*',route=>route.fulfill({json:{
    items:[unknown,known],total:2,page:1,page_size:12
  }}))
  await page.route('**/api/exercises/700',async route=>{
    await pause
    await route.fulfill({json:unknown})
  })
  await page.route('**/api/exercises/701',route=>route.fulfill({json:{
    ...known, instructions:['Step one','Step two'], secondary_muscles:[],
  }}))
  const waiting = page.waitForRequest('**/api/exercises/700')
  await page.getByRole('link',{name:'Exercise library'}).click()
  await waiting
  const lib = page.locator('.library')
  const detail = lib.locator('.lib-detail')
  try {
    await expect(lib.locator('.lib-row').first()).toContainText('Difficulty unknown')
    await lib.locator('.lib-row').last().click()
    await expect(detail.locator('li')).toHaveText(['Step one','Step two'])
  } finally { release() }
  await expect(detail).toContainText('#701')
  await expect(detail).toContainText('None listed')
  await lib.locator('.lib-row').first().click()
  await expect(detail).toContainText('#700')
  await expect(detail.locator('dl div').filter({hasText:'Difficulty'})).toContainText('Not recorded')
  await expect(detail).toContainText('No instructions recorded')
})

async function startEmptyDashboard(page) {
  // Keep the 28 days empty even when this test is repeated on the same disposable server.
  const headers = {'X-Requested-With':'XMLHttpRequest'}
  await page.request.post('/api/auth/register', {headers, failOnStatusCode:true,
    data:{email:`load-${crypto.randomUUID()}@example.org`, password:'synthetic test account'}})
  await page.request.post('/api/auth/setup', {headers, failOnStatusCode:true,
    data:{weight_kg:75, height_cm:175, age:24, sex:'female', activity_factor:1.55}})
  await page.goto('/ui/')
}

test('session-RPE keeps the weekly baseline when a session crosses the seven-day boundary', async ({page}) => {
  await startEmptyDashboard(page)
  const date = page.getByLabel('Dashboard date')
  const card = page.locator('section.card').filter({hasText:'Training Load (session-RPE)'})
  async function check(day, acute, chronic, ratio, name) {
    await date.fill(day)
    await expect(page.locator('.status-bar')).toContainText(day)
    await expect(card.locator('.meta')).toHaveText(`Acute ${acute} · Chronic ${chronic}`)
    await expect(card.locator('.big')).toHaveText(ratio)
    if (process.env.EVIDENCE_DIR) {
      await card.screenshot({path:path.join(process.env.EVIDENCE_DIR, name + '.png')})
    }
  }

  await check('2028-03-06', 0, 0, 'No baseline', 'no-baseline')
  async function record(day, type, minutes, rpe) {
    await date.fill(day)
    await expect(page.locator('.status-bar')).toContainText(day)
    await page.getByLabel('Session type').selectOption(type)
    await page.getByLabel('Minutes').fill(String(minutes))
    await page.getByLabel('RPE',{exact:true}).fill(String(rpe))
    await page.getByRole('button',{name:'Add Session'}).click()
    await expect(page.locator('.training-record').filter({hasText:`Load ${minutes * rpe} (session-RPE)`})).toContainText(day)
  }
  await record('2028-02-08', 'cycling', 100, 8)
  await record('2028-02-20', 'running', 75, 8)
  await check('2028-03-06', 0, 350, '0×', 'quiet-week')
  await record('2028-02-29', 'strength', 30, 6)
  await record('2028-03-06', 'basketball', 45, 8)
  await record('2028-03-06', 'running', 15, 4)
  await expect(page.locator('.training-record')).toHaveCount(2)
  await page.reload()
  await expect(date).toHaveValue('2028-03-06')
  await check('2028-03-06', 600, 500, '1.2×', 'leap-day')

  if (process.env.EVIDENCE_DIR) {
    await page.locator('section.card').filter({hasText:'Training Log (Selected Day)'})
      .screenshot({path:path.join(process.env.EVIDENCE_DIR, 'same-day.png')})
  }
  await date.fill('2028-02-29')
  const strength = page.locator('.training-record').filter({hasText:'Strength'})
  await strength.getByRole('button',{name:/Delete exercise/}).click()
  await expect(strength).toHaveCount(0)
  await record('2028-02-28', 'strength', 30, 6)
  await check('2028-03-06', 420, 500, '0.84×', 'outside-seven')
})

async function startHeartSession(page) {
  await startEmptyDashboard(page)
  const form = page.locator('.training-form')
  await form.getByLabel('Minutes').fill('30')
  await form.getByLabel('RPE',{exact:true}).fill('6')
  await form.locator('.heart-input summary').click()
  return form
}

async function heartShot(locator, name) {
  if (process.env.HEART_EVIDENCE_DIR) {
    await locator.screenshot({path:path.join(process.env.HEART_EVIDENCE_DIR, name + '.png')})
  }
}

test('heart-rate sources and the estimated maximum survive a profile correction', async ({page}) => {
  const form = await startHeartSession(page)
  await form.getByLabel('Session type').selectOption('running')
  await form.getByLabel('Average (bpm)').fill('150')
  await form.getByLabel('Average source').selectOption('device_reading')
  await form.getByLabel('Resting (bpm)').fill('55')
  await form.getByLabel('Maximum source').selectOption('estimate')
  await expect(form.locator('.heart-estimate')).toContainText('Age 24')
  await heartShot(form,'01-input')
  await form.getByRole('button',{name:'Add Session'}).click()
  await expect(page.getByText('Acute 180 · Chronic 45')).toBeVisible()
  await expect(form.locator('.heart-input summary')).toContainText('Optional')
  const row = page.locator('.training-record')
  await expect(row).toContainText('191.2 bpm · Estimated · Tanaka, age 24')
  await expect(row).toContainText('150 bpm · Copied from device')
  await expect(row).toContainText('55 bpm · Manual entry')
  await heartShot(row,'02-saved')
  await page.getByText('My profile').click()
  await page.getByLabel('Age (years)').fill('30')
  await page.getByRole('button',{name:'Save changes'}).click()
  await expect(page.getByText('Profile saved.')).toBeVisible()
  await page.getByRole('link',{name:/Dashboard/}).click()
  await page.reload()
  await expect(page.locator('.status-bar')).toContainText('30y')
  await expect(row).toContainText('191.2 bpm · Estimated · Tanaka, age 24')
  await form.locator('.heart-input summary').click()
  await form.getByLabel('Maximum source').selectOption('estimate')
  await expect(form.locator('.heart-estimate')).toContainText('Age 30')
  await form.getByLabel('Minutes').fill('30')
  await form.getByLabel('RPE',{exact:true}).fill('6')
  await form.getByLabel('Average (bpm)').fill('150')
  await form.getByLabel('Resting (bpm)').fill('55')
  await form.getByRole('button',{name:'Add Session'}).click()
  await expect(row).toHaveCount(2)
  await expect(row.first()).toContainText('187 bpm · Estimated · Tanaka, age 30')
  await expect(row.last()).toContainText('191.2 bpm · Estimated · Tanaka, age 24')
  await expect(page.getByText('Acute 360 · Chronic 90')).toBeVisible()
  await heartShot(page.locator('.training-records'),'03-history')
})

test('phone heart-rate validation retains the draft and allows missing readings', async ({page}) => {
  await page.setViewportSize({width:390,height:844})
  const form = await startHeartSession(page)
  const submit = form.getByRole('button',{name:'Add Session'})
  const rows = page.locator('.training-record')
  await form.getByLabel('Average (bpm)').fill('145')
  await form.getByLabel('Maximum (bpm)').fill('130')
  await submit.click()
  await expect(form.getByText(/Average heart rate exceeds/)).toBeVisible()
  await expect(rows).toHaveCount(0)
  await heartShot(form,'04-validation')
  await form.getByLabel('Maximum (bpm)').fill('')
  await form.getByLabel('Average (bpm)').fill('0')
  await submit.click()
  await expect(form.getByText(/needs a value/)).toBeVisible()
  await form.getByLabel('Average (bpm)').fill('145')
  await form.getByRole('link',{name:/Open full library/}).click()
  await page.getByRole('link',{name:/Dashboard/}).click()
  await expect(form.getByLabel('Average (bpm)')).toHaveValue('145')
  await submit.click()
  await expect(rows).toHaveCount(1)
  await page.reload()
  await expect(rows).toContainText('145 bpm · Manual entry')
  await expect(rows.getByText('Not recorded',{exact:true})).toHaveCount(2)
  await expect(rows).toContainText('Load 180')
  await heartShot(rows,'05-partial')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})

for (const kind of ['device source', 'bad input']) {
  test('review 3.2: a collapsed heart-rate draft flags ' + kind + ' before submission', async ({page}) => {
    const form = await startHeartSession(page)
    const summary = form.locator('.heart-input summary')
    const average = form.getByLabel('Average (bpm)')
    const source = form.getByLabel('Average source')
    const writes = []
    page.on('request', request => {
      if (request.method() === 'POST' && request.url().endsWith('/api/exercise')) writes.push(request.postDataJSON())
    })
    await expect(summary).toContainText('Optional')
    if (kind === 'device source') {
      await source.selectOption('device_reading')
    } else {
      await average.press('-')
      expect(await average.evaluate(input => input.validity.badInput)).toBe(true)
    }
    await expect(average).toHaveValue('')
    await summary.click()
    await expect(summary).toContainText('Included')
    if (kind === 'device source') await reviewShot(form, '00-device-collapsed')
    const submit = form.getByRole('button',{name:'Add Session'})
    await submit.click()
    await expect(average).toBeFocused()
    await expect(form.getByText(/Average heart rate needs a value/)).toBeVisible()
    await expect(submit).toBeEnabled()
    expect(writes).toHaveLength(0)
    if (kind === 'device source') {
      await reviewShot(form, '01-device-missing')
      await source.selectOption('manual')
    } else {
      await average.press('Backspace')
    }
    await expect(summary).toContainText('Optional')
    await submit.click()
    await expect(form.getByText(/Session saved/)).toBeVisible()
    expect(writes).toHaveLength(1)
    expect(writes[0]).not.toHaveProperty('heart_rate')
  })
}

test('review 3.2: equivalent library searches keep the selected detail without new requests', async ({page}) => {
  await signIn(page)
  await page.clock.install()
  const calls = []
  page.on('request', req => {
    const url = new URL(req.url())
    if (/\/api\/exercises\/(library|\d+)$/.test(url.pathname)) calls.push(url.pathname + url.search)
  })
  await page.getByRole('link',{name:'Exercise library'}).click()
  const lib = page.locator('.library')
  const search = lib.getByLabel('Search exercises')
  const heading = lib.locator('.lib-detail h2')
  await expect(heading).toBeVisible()
  await search.fill('barbell')
  await expect(lib.locator('.lib-row')).toHaveCount(4)
  await lib.getByRole('button',{name:/Barbell Squat/}).click()
  await expect(heading).toHaveText('Barbell Squat')
  async function unchanged(text) {
    const snapshot = [...calls]
    const original = await heading.elementHandle()
    await search.fill(text)
    await page.clock.fastForward(500)
    await expect(search).toHaveValue(text)
    expect(await original.evaluate(node => node.isConnected)).toBe(true)
    expect(calls).toEqual(snapshot)
  }
  await unchanged('  barbell ')
  await expect(heading).toHaveText('Barbell Squat')
  await reviewShot(lib, '02-library-selection')
  await search.fill('bench   press chest barbell triceps')
  await expect(heading).toHaveText('Barbell Bench Press')
  expect(new URLSearchParams(calls.filter(s => s.includes('library?')).at(-1).split('?')[1]).get('q'))
    .toBe('bench press chest barbell triceps')
  await unchanged(' bench press chest barbell triceps ignored ')
  await expect(lib.getByText('Only the first five words are used.', {exact:true})).toBeVisible()
  await reviewShot(lib, '03-library-five')
})

test('review 3.2: whitespace keeps the library page while a real search resets it', async ({page}) => {
  await signIn(page)
  await page.clock.install()
  const pages = []
  // Simulate two short pages with real fixture IDs. Details still come from the API.
  await page.route('**/api/exercises/library?*', route => {
    const params = new URL(route.request().url()).searchParams
    const id = Number(params.get('page'))
    pages.push([params.get('q'),id])
    const item = {id, name:id === 1 ? 'Barbell Squat' : 'Barbell Bench Press'}
    return route.fulfill({json:{items:[item],total:2,page:id,page_size:1}})
  })
  await page.getByRole('link',{name:'Exercise library'}).click()
  const lib = page.locator('.library')
  const search = lib.getByLabel('Search exercises')
  await lib.getByRole('button',{name:/Next/}).click()
  await expect(lib.locator('.lib-detail h2')).toHaveText('Barbell Bench Press')
  await search.fill('  ')
  await page.clock.fastForward(500)
  await expect(lib.getByText('Page 2 / 2')).toBeVisible({timeout:1500})
  await search.fill('squat')
  await expect(lib.locator('.lib-detail h2')).toHaveText('Barbell Squat')
  expect(pages).toEqual([['',1],['',2],['squat',1]])
})

async function saveTrimpSession(page, type, minutes, rpe, average) {
  const form = page.locator('.training-form')
  await form.getByLabel('Session type').selectOption(type)
  await form.getByLabel('Minutes').fill(String(minutes))
  await form.getByLabel('RPE',{exact:true}).fill(String(rpe))
  if (average !== null) {
    await form.locator('.heart-input summary').click()
    await form.getByLabel('Average (bpm)').fill(String(average))
    await form.getByLabel('Resting (bpm)').fill('60')
    await form.getByLabel('Maximum (bpm)').fill('180')
  }
  await form.getByRole('button',{name:'Add Session'}).click()
  await expect(form.locator('.feedback')).toContainText('Session saved')
}

test('TRIMP switches both windows and chart, preserves nutrition and detects a missing game', async ({page}) => {
  await startEmptyDashboard(page)
  const date = page.getByLabel('Dashboard date')
  const view = page.locator('.load-overview')
  const card = view.locator('.load-card')
  const log = page.locator('.training-records')
  const targets = view.locator('.grid-4 .card:not(.load-card)')
  const counts = view.locator('.load-coverage dd')
  await date.fill('2028-02-28')
  await expect(page.locator('.status-bar')).toContainText('2028-02-28')
  await saveTrimpSession(page,'running',60,5,120)
  await expect(log).toContainText('TRIMP 59.5 AU')
  await date.fill('2028-03-06')
  await expect(page.locator('.status-bar')).toContainText('2028-03-06')
  await saveTrimpSession(page,'cycling',30,6,150)
  await expect(log).toContainText('TRIMP 67.7 AU')
  await page.reload()
  await expect(card).toContainText('Acute 180 · Chronic 120')
  await expect(card.locator('.big')).toHaveText('1.5×')
  await expect(view.locator('.load-key')).toContainText('session-RPE ACWR')
  const before = await targets.allTextContents()
  await reviewShot(view,'01-session-rpe')
  await card.getByRole('button',{name:'TRIMP'}).click()
  await expect(card).toContainText('Acute 67.7 · Chronic 31.8')
  await expect(card.locator('.big')).toHaveText('2.13×')
  await expect(view.getByRole('img',{name:'TRIMP ACWR trend'})).toBeVisible()
  await expect(view.locator('.load-key')).toContainText('TRIMP ACWR')
  await expect(counts).toHaveText(['1 / 1','1 / 1','2 / 2'])
  expect(await targets.allTextContents()).toEqual(before)
  await reviewShot(view,'02-complete')
  await saveTrimpSession(page,'basketball',90,8,null)
  await expect(log.locator('.training-record')).toHaveCount(2)
  await expect(log).toContainText('Load 720 (session-RPE)')
  await expect(log).toContainText('No heart rate recorded for this session.')
  await expect(card).toContainText('Acute — · Chronic —')
  await expect(card.locator('.big')).toHaveText('Unavailable')
  await expect(card.locator('.badge')).toHaveText('incomplete')
  await expect(counts).toHaveText(['1 / 2','1 / 2','2 / 3'])
  await reviewShot(view,'03-mixed')
  await reviewShot(log,'04-log')
  await card.getByRole('button',{name:'session-RPE'}).click()
  await expect(card).toContainText('Acute 900 · Chronic 300')
  await expect(view.locator('.load-key')).toContainText('session-RPE ACWR')
  await card.getByRole('button',{name:'TRIMP'}).click()
  await log.locator('.training-record').filter({hasText:'Basketball'}).getByRole('button').click()
  await expect(card.locator('.big')).toHaveText('2.13×')
  await expect(counts).toHaveText(['1 / 1','1 / 1','2 / 2'])
})

test('TRIMP phone separates no sessions, a measured zero and a missed reading', async ({page}) => {
  await page.setViewportSize({width:390,height:844})
  await startEmptyDashboard(page)
  const card = page.locator('.load-card')
  const history = page.locator('.load-history')
  const coverage = history.locator('.load-coverage')
  const log = page.locator('.training-records')
  await card.getByRole('button',{name:'TRIMP'}).click()
  await expect(card.locator('.big')).toHaveText('No baseline')
  await expect(coverage).toContainText('No sessions logged')
  await expect(coverage.locator('dd')).toHaveText(['0 / 0','0 / 0','0 / 0'])
  await saveTrimpSession(page,'running',30,4,60)
  await expect(log).toContainText('TRIMP 0 AU')
  await expect(coverage).toContainText('Selected day · 0 AU')
  await expect(coverage.locator('dd')).toHaveText(['1 / 1','1 / 1','1 / 1'])
  await page.getByRole('button',{name:'Next →'}).click()
  await expect(page.locator('.status-bar')).toContainText('2026-11-29')
  await saveTrimpSession(page,'basketball',90,8,null)
  await expect(card).toContainText('Training Load (TRIMP)')
  await expect(card.locator('.big')).toHaveText('Unavailable')
  await expect(coverage.locator('dd')).toHaveText(['0 / 1','1 / 2','1 / 2'])
  await expect(coverage).toContainText('Selected day incomplete')
  await expect(history).toContainText('No ratios available')
  await reviewShot(history,'05-phone')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})
