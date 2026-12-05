// 폰 크기 화면 그림: 로그인, 닉네임, 가짜 농장(주 기기 / 같이 치는 기기 / 다른 탭이 열림), 같이 치는 중 막힌 동작 상자.
// 가짜 서버로만 켬 (?demo=..., src/ui/demo.ts). 진짜 서버에는 닿지 않습니다: supabase 주소로 가는 요청은 막고 세어서 0인지 봅니다.
import { type Page, expect, test } from '@playwright/test'

const OUT = '../.ai/web-shots'

async function open(page: Page, demo: string): Promise<{ real: string[] }> {
  const real: string[] = []
  await page.route(/supabase\.co/, (route) => {
    real.push(route.request().url())
    return route.abort()
  })
  await page.goto(`/?demo=${demo}`)
  return { real }
}

test('로그인 화면', async ({ page }) => {
  const { real } = await open(page, 'login')
  await expect(page.locator('.screen-login .btn.login')).toHaveCount(3)
  await page.screenshot({ path: `${OUT}/login.png` })
  expect(real).toEqual([])
})

test('닉네임 정하기', async ({ page }) => {
  const { real } = await open(page, 'nick')
  await expect(page.locator('.screen-nickname input')).toBeVisible()
  await page.screenshot({ path: `${OUT}/nickname.png` })
  expect(real).toEqual([])
})

test('농장 (이 폰이 주 기기)', async ({ page }) => {
  const { real } = await open(page, 'main')
  await expect(page.locator('.crop-card')).toHaveCount(5)
  await expect(page.locator('.sync-dot')).toHaveAttribute('data-color', 'HOT')
  const before = Number((await page.locator('.touch-total').textContent())?.replace(/,/g, ''))
  for (let i = 0; i < 5; i++) await page.locator('.touch').tap({ position: { x: 120 + i * 30, y: 120 } })
  await expect(page.locator('.touch-total')).toHaveText((before + 5).toLocaleString('en-US'))
  await page.waitForTimeout(1200) // 동물이 그려질 때까지
  await page.screenshot({ path: `${OUT}/farm-main.png` })
  expect(real).toEqual([])
})

test('농장 (PC 가 켜 있어 같이 치는 기기)', async ({ page }) => {
  const { real } = await open(page, 'helper')
  await expect(page.locator('.banner.hot')).toBeVisible()
  await expect(page.locator('.touch-total')).toHaveText('30,000')
  await page.locator('.touch').tap({ position: { x: 200, y: 120 } })
  await expect(page.locator('.touch-total')).toHaveText('30,001')
  await page.waitForTimeout(800)
  await page.screenshot({ path: `${OUT}/farm-helper.png` })
  await page.locator('.crop-card .harvest:visible').first().tap()
  await expect(page.locator('.modal')).toBeVisible()
  await page.screenshot({ path: `${OUT}/farm-helper-blocked.png` })
  expect(real).toEqual([])
})

test('다른 탭이 열려 있으면 보기만', async ({ page }) => {
  const { real } = await open(page, 'other')
  await expect(page.locator('.view-only.on')).toBeVisible()
  const before = await page.locator('.touch-total').textContent()
  await page.mouse.click(200, 700)
  await expect(page.locator('.touch-total')).toHaveText(before ?? '')
  await page.screenshot({ path: `${OUT}/farm-other-tab.png` })
  expect(real).toEqual([])
})
