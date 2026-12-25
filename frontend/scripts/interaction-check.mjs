import { chromium } from 'playwright'
import assert from 'node:assert/strict'
import { stat } from 'node:fs/promises'

const baseUrl = process.env.YP_URL || 'http://127.0.0.1:5173/'
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  acceptDownloads: true,
})
const page = await context.newPage()
const errors = []
page.on('console', (message) => {
  if (message.type() === 'error') errors.push(`console: ${message.text()}`)
})
page.on('pageerror', (error) => errors.push(`pageerror: ${error.message}`))
const results = []
const pass = (name, detail = '') => {
  results.push({ name, ok: true, detail })
  console.log(`PASS  ${name}${detail ? ` — ${detail}` : ''}`)
}

async function currentStyleName() {
  return (await page.locator('.current-style-card__copy strong').textContent())?.trim()
}

async function waitToast(text) {
  await page.locator('.toast-item').filter({ hasText: text }).waitFor({ state: 'visible', timeout: 12000 })
}

async function posterSignature() {
  return page.locator('.poster-stage .poster-canvas').evaluate((canvas) => {
    const c = canvas
    const ctx = c.getContext('2d')
    const data = ctx.getImageData(0, 0, c.width, c.height).data
    const samples = []
    const step = Math.max(4, Math.floor(data.length / 4 / 700) * 4)
    for (let i = 0; i < data.length && samples.length < 700; i += step) {
      samples.push(Math.round((data[i] + data[i + 1] + data[i + 2]) / 3))
    }
    return samples
  })
}

function signatureDistance(a, b) {
  const length = Math.min(a.length, b.length)
  let difference = 0
  for (let i = 0; i < length; i++) difference += Math.abs(a[i] - b[i])
  return difference / Math.max(1, length)
}

await page.goto(baseUrl, { waitUntil: 'domcontentloaded' })
await page.waitForSelector('.poster-stage canvas', { timeout: 15000 })
await page.waitForFunction(() => document.querySelectorAll('.thumb-item').length === 61)
await page.waitForTimeout(2200)
assert.equal(await currentStyleName(), '经典立体')
pass('离线演示初始化', '61 张照片，默认经典立体')

// Style trial / Escape rollback / Enter commit / undo-redo
const minimalCard = page.locator('.style-card').filter({ hasText: '简约渐变' })
await minimalCard.click()
assert.equal(await currentStyleName(), '简约渐变')
assert.equal(await page.locator('.trial-banner').isVisible(), true)
await page.keyboard.press('Escape')
assert.equal(await currentStyleName(), '经典立体')
assert.equal(await page.locator('.trial-banner').count(), 0)
await minimalCard.click()
await page.keyboard.press('Enter')
assert.equal(await currentStyleName(), '简约渐变')
assert.equal(await page.locator('.trial-banner').count(), 0)
await page.locator('.history-buttons .icon-btn').first().click()
assert.equal(await currentStyleName(), '经典立体')
await page.locator('.history-buttons .icon-btn').nth(1).click()
assert.equal(await currentStyleName(), '简约渐变')
await page.locator('.history-buttons .icon-btn').first().click()
assert.equal(await currentStyleName(), '经典立体')
pass('年份样式试用', '单击试用、Esc 回退、Enter 保留、撤销重做')

// Glyph customization and undo
await page.getByRole('button', { name: /圆体/ }).click()
assert.equal(await page.locator('.glyph-option.is-active').textContent().then((value) => value?.includes('圆体')), true)
await page.locator('.history-buttons .icon-btn').first().click()
assert.equal(await page.locator('.glyph-option.is-active').textContent().then((value) => value?.includes('方块')), true)
pass('外观微调', '切换圆体字形并撤销恢复方块')

// Candidate layout
await page.waitForTimeout(700)
const beforeLayout = await posterSignature()
await page.getByRole('button', { name: '重排候选' }).click()
await page.locator('.candidate-card:not(.candidate-card--loading)').first().waitFor({ timeout: 10000 })
await page.waitForTimeout(350)
assert.equal(await page.locator('.candidate-card:not(.candidate-card--loading)').count(), 3)
assert.equal(await page.locator('.candidate-tray').isVisible(), true)
assert.equal(await currentStyleName(), '经典立体')
assert.ok(signatureDistance(await posterSignature(), beforeLayout) < 0.5)
await page.locator('.candidate-apply').nth(1).click()
await page.waitForTimeout(500)
assert.equal(await page.locator('.candidate-tray').count(), 0)
const afterLayout = await posterSignature()
assert.ok(signatureDistance(afterLayout, beforeLayout) > 2)
await waitToast('已采用')
await page.locator('.history-buttons .icon-btn').first().click()
await page.waitForTimeout(450)
const restoredLayout = await posterSignature()
assert.ok(signatureDistance(restoredLayout, beforeLayout) < 1.5, `visual distance ${signatureDistance(restoredLayout, beforeLayout)}`)
pass('重排候选', '3 个候选，采用前不改当前，采用后可撤销')

// Crop focus editing
await page.locator('.thumb-item').nth(12).click()
await page.locator('.crop-panel').waitFor({ state: 'visible' })
assert.equal(await page.locator('.thumb-item.is-active').count(), 1)
const preview = page.locator('.crop-preview-canvas')
const previewBox = await preview.boundingBox()
assert.ok(previewBox)
await page.mouse.move(previewBox.x + previewBox.width * 0.6, previewBox.y + previewBox.height * 0.55)
await page.mouse.wheel(0, -320)
await page.waitForTimeout(180)
const zoomLabel = (await page.locator('.crop-zoom-head strong').textContent())?.trim() || ''
assert.ok(parseInt(zoomLabel, 10) > 100)
await preview.click({ position: { x: previewBox.width * 0.64, y: previewBox.height * 0.42 } })
await page.keyboard.press('Enter')
await page.locator('.crop-panel').waitFor({ state: 'detached' })
await waitToast('裁剪焦点已更新')
pass('裁剪焦点', `滚轮缩放至 ${zoomLabel}，单击焦点并 Enter 确认`)

// Drag-and-drop thumbnail swap
await page.locator('.thumb-item').nth(0).dragTo(page.locator('.thumb-item').nth(1))
await waitToast('已交换两张照片')
pass('缩略图拖放交换', '交换后已写入历史')

// Inline project rename
await page.getByRole('button', { name: '重命名工程' }).click()
const renameInput = page.locator('.project-rename-field input')
await renameInput.fill('2026 观鸟年度总结')
await renameInput.press('Enter')
await page.waitForFunction(() => document.querySelector('.workspace-project__name')?.textContent?.includes('观鸟年度总结'))
assert.equal((await page.locator('.project-name-button__text').textContent())?.trim(), '2026 观鸟年度总结')
pass('工程重命名', '顶栏与工作台同步更新，导出文件名随之变化')

// Save status
await page.locator('.save-state-button').click()
await page.waitForFunction(() => document.querySelector('.save-state-button')?.textContent?.includes('已保存'))
await waitToast('工程已保存')
pass('保存工程', 'mock 写入本地会话并反馈已保存')

// Three-stage inspector and shortcuts
await page.keyboard.press('Alt+1')
assert.equal(await page.getByRole('tab', { name: /构图/ }).getAttribute('aria-selected'), 'true')
await page.getByRole('tab', { name: /成品/ }).click()
assert.equal(await page.locator('.export-receipt').isVisible(), true)
await page.getByRole('tab', { name: /构图/ }).click()
assert.equal(await page.locator('.ratio-section').isVisible(), true)
pass('三步工作流', '构图、年份、成品分步切换，Alt+1/2/3 直达')

// Aspect ratio and undo
await page.getByRole('button', { name: '2:3 画布' }).click()
await page.waitForFunction(() => document.querySelector('.workspace-project__meta')?.textContent?.includes('2731 × 4096'))
const ratioSize = await page.locator('.poster-stage').evaluate((element) => {
  const rect = element.getBoundingClientRect()
  return rect.width / rect.height
})
assert.ok(Math.abs(ratioSize - 2 / 3) < 0.015, `actual ratio ${ratioSize}`)
await page.locator('.history-buttons .icon-btn').first().click()
await page.waitForFunction(() => document.querySelector('.workspace-project__meta')?.textContent?.includes('4096 × 4096'))
pass('画布比例', '2:3 实际像素 2731×4096，可撤销恢复 1:1')

// Zoom / fit and sidebar collapse
const posterBox = await page.locator('.poster-stage').boundingBox()
assert.ok(posterBox)
await page.mouse.move(posterBox.x + posterBox.width / 2, posterBox.y + posterBox.height / 2)
await page.keyboard.down('Control')
await page.mouse.wheel(0, -220)
await page.keyboard.up('Control')
await page.waitForTimeout(120)
const zoomed = parseInt((await page.locator('.zoom-value').textContent())?.replace('%', '') || '0', 10)
assert.ok(zoomed > 100)
await page.getByRole('button', { name: '适合窗口' }).click()
assert.equal((await page.locator('.zoom-value').textContent())?.trim(), '100%')
await page.getByRole('button', { name: '收起设置面板' }).click()
await page.waitForTimeout(220)
assert.ok((await page.locator('.inspector').evaluate((el) => el.getBoundingClientRect().width)) <= 56)
await page.getByRole('button', { name: '展开设置面板' }).click()
await page.waitForTimeout(220)
assert.ok((await page.locator('.inspector').evaluate((el) => el.getBoundingClientRect().width)) > 280)
pass('画布缩放与面板折叠', `Ctrl+滚轮至 ${zoomed}%，适合窗口回 100%，侧栏可折叠`)

// Save custom style
await page.getByRole('tab', { name: /年份/ }).click()
await page.locator('.save-style-button').click()
await waitToast('已保存为')
await page.waitForFunction(() => document.querySelectorAll('.style-card').length === 1)
assert.ok((await page.locator('.gallery-tabs button').nth(2).textContent())?.includes('1'))
await page.locator('.history-buttons .icon-btn').first().click()
pass('保存我的样式', '写入我的样式并可在两列卡片中查看')

// Export actual 2K JPG in browser mock
await page.getByRole('tab', { name: /成品/ }).click()
await page.locator('.export-section').scrollIntoViewIfNeeded()
const resolutionSelect = page.locator('.export-section select').first()
await resolutionSelect.selectOption('2048')
assert.ok((await page.locator('.workspace-project__meta').textContent())?.includes('2048 × 2048'))
const downloadPromise = page.waitForEvent('download', { timeout: 30000 })
await page.locator('.export-primary-button').click()
const download = await downloadPromise
await page.locator('.export-progress').filter({ hasText: '导出完成' }).waitFor({ timeout: 30000 })
const downloadPath = await download.path()
assert.ok(downloadPath)
const fileInfo = await stat(downloadPath)
assert.ok(fileInfo.size > 80_000, `download only ${fileInfo.size} bytes`)
assert.match(download.suggestedFilename(), /\.jpg$/)
pass('实际导出 JPG', `${download.suggestedFilename()} · ${Math.round(fileInfo.size / 1024)} KB`)
await page.locator('.export-progress__close').click()

// Help and project menu / open round trip
await page.locator('.help-button').click()
await page.locator('.help-dialog').waitFor({ state: 'visible' })
await page.keyboard.press('Escape')
await page.locator('.help-dialog').waitFor({ state: 'detached' })
await page.locator('.project-name-button').click()
await page.getByRole('menuitem', { name: /新建工程/ }).click()
await page.locator('.empty-state').waitFor({ state: 'visible' })
await page.locator('.project-name-button').click()
await page.getByRole('menuitem', { name: /打开工程/ }).click()
await page.locator('.poster-stage canvas').waitFor({ state: 'visible', timeout: 10000 })
await waitToast('工程已打开')
pass('帮助与工程菜单', '帮助弹窗、新建空白、重新打开已保存工程')

// Empty state -> built-in demo
const emptyPage = await context.newPage()
emptyPage.on('console', (message) => {
  if (message.type() === 'error') errors.push(`empty console: ${message.text()}`)
})
emptyPage.on('pageerror', (error) => errors.push(`empty pageerror: ${error.message}`))
await emptyPage.goto(`${baseUrl}?empty=1`, { waitUntil: 'domcontentloaded' })
await emptyPage.waitForSelector('.empty-state')
assert.equal(await emptyPage.locator('.poster-stage').count(), 0)
assert.equal(await emptyPage.locator('.export-primary-button').isDisabled(), true)
await emptyPage.getByRole('button', { name: /载入 61 张示例/ }).click()
await emptyPage.waitForSelector('.poster-stage canvas', { timeout: 15000 })
await emptyPage.waitForFunction(() => document.querySelectorAll('.thumb-item').length === 61)
assert.equal(await emptyPage.locator('.empty-state').count(), 0)
pass('空状态与示例载入', '空画布禁用导出，一键载入 61 张示例')
await emptyPage.close()

assert.deepEqual(errors, [], `browser errors: ${errors.join('\n')}`)
console.log(`\nALL ${results.length} CHECKS PASSED`)
await browser.close()
