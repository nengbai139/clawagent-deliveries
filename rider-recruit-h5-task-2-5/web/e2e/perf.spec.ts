import { test, expect } from '@playwright/test'

// AC（性能）：4G 下首屏 ≤ 2 秒。
// 用生产构建（vite preview :4173）+ CDP 网络节流（4G：下行 4Mbps、上行 3Mbps、RTT 20ms）量首屏。
//
// ⚠️ 取「paint」条目而不是 CDP 的 FirstContentfulPaint：
//	headless Chromium 只报 first-paint / first-contentful-paint（Performance Timeline），
//	CDP 的 Performance.getMetrics 里那个叫 FirstMeaningfulPaint（值恒为 0）⇒ 不能用。
test('perf: 4G 下首屏 ≤ 2 秒（生产构建）', async ({ page, context }) => {
  const cdp = await context.newCDPSession(page)
  await cdp.send('Network.enable')
  await cdp.send('Network.emulateNetworkConditions', {
    offline: false,
    latency: 20,
    downloadThroughput: (4 * 1024 * 1024) / 8,
    uploadThroughput: (3 * 1024 * 1024) / 8,
  })

  await page.goto('http://127.0.0.1:4173/?source_channel=perf_4g', { waitUntil: 'load' })
  await expect(page.getByTestId('entry-page')).toBeVisible()

  const paint = await page.evaluate(() =>
    performance.getEntriesByType('paint').map((e) => ({ name: e.name, t: e.startTime })),
  )
  const fcp = paint.find((p) => p.name === 'first-contentful-paint')?.t ?? paint.find((p) => p.name === 'first-paint')?.t ?? -1
  expect(fcp, `没有拿到 paint 条目：${JSON.stringify(paint)}`).toBeGreaterThan(0)
  expect(fcp, `4G 首屏=${fcp.toFixed(0)}ms`).toBeLessThanOrEqual(2000)
})
