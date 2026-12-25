import { chromium } from 'playwright'
import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const shots = path.join(root, 'screenshots')
await mkdir(shots, { recursive: true })

const browser = await chromium.launch({ channel: 'msedge', headless: true })
const baseUrl = process.env.YP_URL || 'http://127.0.0.1:5173/'
const errors = []

async function makePage(width, height, url = baseUrl) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(`console: ${message.text()}`)
  })
  page.on('pageerror', (error) => errors.push(`pageerror: ${error.message}`))
  await page.goto(url, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('.app-shell', { timeout: 15000 })
  await page.waitForTimeout(1300)
  return page
}

// Main demo state at 1440 x 900
const desktop = await makePage(1440, 900)
await desktop.screenshot({ path: path.join(shots, 'desktop-1440-demo.png') })

// Contextual workflow tabs
await desktop.getByRole('tab', { name: /构图/ }).click()
await desktop.waitForTimeout(220)
await desktop.screenshot({ path: path.join(shots, 'desktop-1440-layout.png') })
await desktop.getByRole('tab', { name: /成品/ }).click()
await desktop.waitForTimeout(220)
await desktop.screenshot({ path: path.join(shots, 'desktop-1440-export.png') })
await desktop.getByRole('tab', { name: /年份/ }).click()
await desktop.waitForTimeout(220)

// Open candidates tray
await desktop.getByRole('button', { name: '重排候选' }).click()
await desktop.waitForTimeout(550)
await desktop.screenshot({ path: path.join(shots, 'desktop-1440-candidates.png') })
await desktop.keyboard.press('Escape')

// Select a thumbnail to enter crop mode
await desktop.locator('.thumb-item').nth(12).click()
await desktop.waitForTimeout(450)
await desktop.screenshot({ path: path.join(shots, 'desktop-1440-crop.png') })
await desktop.keyboard.press('Escape')

// Collapsed workflow rail
await desktop.getByRole('button', { name: '收起设置面板' }).click()
await desktop.waitForTimeout(240)
await desktop.screenshot({ path: path.join(shots, 'desktop-1440-collapsed.png') })
await desktop.getByRole('button', { name: '展开设置面板' }).click()

// Narrow viewport
const narrow = await makePage(1024, 768)
await narrow.screenshot({ path: path.join(shots, 'desktop-1024-demo.png') })

// Empty state
const empty = await makePage(1440, 900, `${baseUrl}?empty=1`)
await empty.screenshot({ path: path.join(shots, 'desktop-1440-empty.png') })

// Report basic geometry and overflows
const report = []
for (const [name, page] of [
  ['1440', desktop],
  ['1024', narrow],
  ['empty', empty],
]) {
  const metrics = await page.evaluate(() => ({
    width: innerWidth,
    height: innerHeight,
    scrollWidth: document.documentElement.scrollWidth,
    scrollHeight: document.documentElement.scrollHeight,
    bodyWidth: document.body.getBoundingClientRect().width,
    poster: document.querySelector('.poster-stage')?.getBoundingClientRect().toJSON() || null,
    inspector: document.querySelector('.inspector')?.getBoundingClientRect().toJSON() || null,
  }))
  report.push({ name, ...metrics })
}
console.log(JSON.stringify({ report, errors }, null, 2))
await browser.close()
if (errors.length) process.exitCode = 1
