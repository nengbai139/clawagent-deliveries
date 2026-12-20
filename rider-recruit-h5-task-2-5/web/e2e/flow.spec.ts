import { test, expect, type Page } from '@playwright/test'
import path from 'node:path'
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'

const SHOT_DIR = fileURLToPath(new URL('../../docs/screenshots', import.meta.url))

async function sendText(page: Page, text: string): Promise<void> {
  const before = await page.getByTestId('msg-assistant').count()
  await page.getByTestId('chat-input').fill(text)
  await page.getByTestId('send-btn').click()
  await expect(page.getByTestId('msg-assistant')).toHaveCount(before + 1)
}

async function clickQuick(page: Page, label: string): Promise<void> {
  const before = await page.getByTestId('msg-assistant').count()
  await page.getByTestId(`quick-${label}`).click()
  await expect(page.getByTestId('msg-assistant')).toHaveCount(before + 1)
}

async function consentAndEnterChat(page: Page, channel = 'poster_001'): Promise<void> {
  await page.goto(`/?source_channel=${channel}`)
  await page.getByTestId('start-btn').click()
  await expect(page.getByTestId('consent-page')).toBeVisible()
  await page.getByTestId('consent-checkbox').check()
  await page.getByTestId('consent-agree').click()
  await expect(page.getByTestId('chat-page')).toBeVisible()
  await expect(page.getByTestId('msg-assistant').first()).toBeVisible()
}

async function fillAllSeven(page: Page): Promise<void> {
  await sendText(page, '张三')
  await sendText(page, '13800138000')
  await sendText(page, '1998-05')
  await sendText(page, '朝阳区望京街道')
  await clickQuick(page, '全职')
  await clickQuick(page, '是')
  await sendText(page, '随时')
  await expect(page.getByTestId('progress-count')).toHaveText('7')
  await expect(page.getByTestId('station-card')).toBeVisible()
}

async function bookFirstStation(page: Page): Promise<void> {
  await page.locator('[data-testid^="slot-st-001-"]').first().click()
  await expect(page.getByTestId('result-page')).toBeVisible()
}

test('AC1: 一条命令启动 H5+mock，可走完 渠道入口→同意→7 项报名→政策问答→选站点→预约→结果页', async ({ page }) => {
  await page.goto('/?source_channel=poster_001')
  await expect(page.getByTestId('source-channel')).toContainText('poster_001')
  await page.getByTestId('start-btn').click()
  await expect(page.getByTestId('consent-page')).toBeVisible()
  await page.getByTestId('consent-checkbox').check()
  await page.getByTestId('consent-agree').click()
  await expect(page.getByTestId('chat-page')).toBeVisible()
  await expect(page.getByTestId('msg-assistant').first()).toBeVisible()

  await fillAllSeven(page)

  // 政策问答卡：带出处标签 + 免责声明
  await sendText(page, '保险怎么算')
  await expect(page.getByTestId('policy-card').last()).toBeVisible()
  await expect(page.getByTestId('policy-citation').last()).toContainText('出处：')
  await expect(page.getByTestId('policy-disclaimer').last()).toContainText('AI 摘要')

  // 选站点时段 → 预约 → 结果页
  await bookFirstStation(page)
  await expect(page.getByTestId('booking-status')).toHaveText('已预约')
  await expect(page.getByTestId('booking-station')).toHaveText('朝阳站')
  await expect(page.getByTestId('booking-slot')).toContainText('12月22日 09:00')
  await expect(page.getByTestId('arrival-notes')).toBeVisible()
})

test('AC2: 不勾选同意无法开始；拒绝出口可用；同意版本与时间按契约提交', async ({ page }) => {
  await page.goto('/?source_channel=poster_001')
  await page.getByTestId('start-btn').click()
  await expect(page.getByTestId('consent-page')).toBeVisible()

  // 不勾选 ⇒ 按钮禁用
  await expect(page.getByTestId('consent-agree')).toBeDisabled()

  // 拒绝同意的出口
  await page.getByTestId('consent-decline').click()
  await expect(page.getByTestId('consent-decline-outlet')).toBeVisible()
  await expect(page.getByTestId('consent-phone-link')).toHaveAttribute('href', 'tel:4000000000')

  // 勾选后提交：拦截请求核对契约字段
  await page.getByTestId('consent-checkbox').check()
  await expect(page.getByTestId('consent-agree')).toBeEnabled()
  const [req] = await Promise.all([
    page.waitForRequest((r) => r.url().includes('/api/v1/consents') && r.method() === 'POST'),
    page.getByTestId('consent-agree').click(),
  ])
  const body = req.postDataJSON() as { version: string; at: string; source_channel: string }
  expect(body.version).toBe('v1.0')
  expect(body.at).toMatch(/^\d{4}-\d{2}-\d{2}T/)
  expect(body.source_channel).toBe('poster_001')
  await expect(page.getByTestId('chat-page')).toBeVisible()
})

test('AC3: AI 身份标识在每一屏都可见', async ({ page }) => {
  await page.goto('/?source_channel=poster_001')
  for (const route of ['/', '/consent', '/chat', '/result', '/me']) {
    await page.goto(route)
    await expect(page.getByTestId('ai-banner')).toBeVisible()
    await expect(page.getByTestId('ai-banner')).toContainText('本服务由 AI 提供')
  }
})

test('AC4: 个人信息自助四项功能可用；撤回授权后前端清空本地缓存与会话', async ({ page }) => {
  await consentAndEnterChat(page)
  await fillAllSeven(page)
  await bookFirstStation(page)

  await page.getByTestId('nav-me').click()
  await expect(page.getByTestId('me-page')).toBeVisible()
  await expect(page.getByTestId('me-value-birth_ym')).toHaveText('1998-05')

  // 更正
  await page.getByTestId('me-edit-birth_ym').click()
  await page.getByTestId('me-input-birth_ym').fill('1997-06')
  await page.getByTestId('me-save-birth_ym').click()
  await expect(page.getByTestId('me-value-birth_ym')).toHaveText('1997-06')

  // 下载副本
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByTestId('me-download').click(),
  ])
  expect(download.suggestedFilename()).toMatch(/^my-info-.*\.json$/)

  // 联系人工
  await expect(page.getByTestId('me-contact-human')).toHaveAttribute('href', 'tel:4000000000')

  // 撤回授权并删除 ⇒ 本地缓存清空、回到首页
  await page.getByTestId('me-revoke').click()
  await expect(page.getByTestId('entry-page')).toBeVisible()
  const stored = await page.evaluate(() => localStorage.getItem('clawhunt1807_state_v1'))
  expect(stored).toBeNull()
})

test('AC5: 375/390/414 三种宽度无错位；系统字体 150% 不溢出（附截图）', async ({ page }) => {
  fs.mkdirSync(SHOT_DIR, { recursive: true })
  await consentAndEnterChat(page)
  await fillAllSeven(page)

  for (const width of [375, 390, 414]) {
    await page.setViewportSize({ width, height: 812 })
    await page.waitForTimeout(100)
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    )
    expect(overflow, `width=${width} 水平溢出 ${overflow}px`).toBeLessThanOrEqual(0)
    await page.screenshot({ path: path.join(SHOT_DIR, `ac5-width-${width}.png`), fullPage: true })
  }

  // 系统字体 150%（16px → 24px）
  await page.setViewportSize({ width: 375, height: 812 })
  await page.evaluate(() => {
    document.documentElement.style.fontSize = '24px'
  })
  await page.waitForTimeout(100)
  const overflow150 = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  )
  expect(overflow150, `字体 150% 水平溢出 ${overflow150}px`).toBeLessThanOrEqual(0)
  await page.screenshot({ path: path.join(SHOT_DIR, 'ac5-font150-375.png'), fullPage: true })
})

test('AC6: 断网 10 秒后恢复，会话与进度不丢失', async ({ page, context }) => {
  await consentAndEnterChat(page)
  await sendText(page, '张三')
  await sendText(page, '13800138000')
  await sendText(page, '1998-05')
  await expect(page.getByTestId('progress-count')).toHaveText('3')

  await context.setOffline(true)
  await expect(page.getByTestId('offline-banner')).toBeVisible()
  await page.getByTestId('chat-input').fill('朝阳区望京街道')
  await page.getByTestId('send-btn').click()
  await expect(page.getByTestId('chat-error')).toBeVisible()

  // 断网持续 10 秒
  await page.waitForTimeout(10_000)
  await context.setOffline(false)
  await expect(page.getByTestId('offline-banner')).toBeHidden()

  // 恢复后待发消息自动补发，进度到 4
  await expect(page.getByTestId('progress-count')).toHaveText('4')
  await expect(page.getByTestId('chat-error')).toBeHidden()

  // 刷新页面 ⇒ 会话与进度从服务端恢复
  await page.reload()
  await expect(page.getByTestId('chat-page')).toBeVisible()
  await expect(page.getByTestId('progress-count')).toHaveText('4')
  await expect(page.getByTestId('msg-user')).toHaveCount(4)
})
