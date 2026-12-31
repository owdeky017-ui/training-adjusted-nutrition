import { test, expect } from '@playwright/test'
import path from 'node:path'

// Chart.js paints tooltips on the canvas. Observe the text without changing the app.
async function checkTrend(page, label, previous, current) {
  const trend = page.locator('.trend')
  await trend.getByRole('button', {name:label}).click()
  const metric = label === 'Carbohydrate' ? 'carb' : label.toLowerCase()
  const chart = trend.getByRole('img', {name:metric + ' trend'})
  await chart.scrollIntoViewIfNeeded()
  await chart.evaluate(canvas => {
    canvas.readings = []
    const ctx = canvas.getContext('2d')
    const draw = CanvasRenderingContext2D.prototype.fillText
    ctx.fillText = function(text, ...args) {
      canvas.readings.push(String(text).replaceAll(',', ''))
      return draw.call(this, text, ...args)
    }
  })

  // At the suite's desktop width the last two categories are one day apart.
  const {width, height} = await chart.boundingBox()
  for (const [daysBack, expected] of [[1, previous], [0, current]]) {
    await chart.evaluate(canvas => { canvas.readings = [] })
    await chart.hover({position:{x:width - 20 - daysBack * width / 28, y:height / 2}})
    await expect.poll(() => chart.evaluate(canvas => canvas.readings.slice(-4))).toEqual([
      '11-' + (28 - daysBack), expect.stringMatching(/^Actual /),
      'Dynamic target: ' + expected[0], 'Fixed target: ' + expected[1],
    ])
    if (process.env.EVIDENCE_DIR) {
      await trend.screenshot({path:path.join(process.env.EVIDENCE_DIR, metric + '-' + (28 - daysBack) + '.png')})
    }
  }
  await chart.evaluate(canvas => {
    delete canvas.getContext('2d').fillText
    delete canvas.readings
  })
}

test('the 28-day chart keeps the previous day’s targets after two weight edits today', async ({page}) => {
  const headers = {'X-Requested-With':'XMLHttpRequest'}
  const post = (url, data) => page.request.post(url, {headers, data, failOnStatusCode:true})
  await post('/api/auth/register', {
    email:`dates-${crypto.randomUUID()}@example.org`, password:'synthetic test account',
  })
  await post('/api/auth/setup', {weight_kg:78, height_cm:178, age:22, sex:'male', activity_factor:1.55})
  await post('/api/exercise', {on_date:'2026-11-27', duration_min:60, rpe:7})
  await page.goto('/ui/#profile')
  for (const weight of ['80', '82']) {
    await page.getByLabel('Weight (kg)').fill(weight)
    await page.getByText('Save changes').click()
    await expect(page.locator('#entries summary').first()).toContainText(weight + ' kg')
  }
  await page.getByText('← Dashboard').click()
  await expect(page.locator('.status-bar')).toContainText('2026-11-28 · 82 kg')
  await expect(page.locator('.grid-4 .big')).toContainText(['0 / 3116 kcal', '0 / 164 g', '0 / 492 g'])
  await checkTrend(page, 'Energy', [3048, 2771], [3116, 2833])
  await checkTrend(page, 'Protein', [156, 125], [164, 131])
  await checkTrend(page, 'Carbohydrate', [468, 390], [492, 410])
  await page.getByLabel('Dashboard date').fill('2026-11-27')
  await expect(page.locator('.status-bar')).toContainText('2026-11-27 · 78 kg')
  await expect(page.locator('.grid-4 .big')).toContainText(['0 / 3048 kcal', '0 / 156 g', '0 / 468 g'])
})
