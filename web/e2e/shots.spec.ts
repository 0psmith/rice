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

test('흔들어! 띠 (열림 / 진행 / 받음)', async ({ page }) => {
  // 다음 이벤트까지 남은 시간을 0 으로 적어 두면 켜자마자 띠가 열림 (ShakeSchedule 저장 모양)
  await page.addInitScript(() => {
    const day = new Date(Date.now() + 9 * 3_600_000).toISOString().slice(0, 10)
    localStorage.setItem('ssalmeok.shake.v1', JSON.stringify({ day, claimed: 0, wait: 0 }))
  })
  const { real } = await open(page, 'main')
  const gem = page.locator('.topbar .money').nth(1)
  await expect(page.locator('.crop-card')).toHaveCount(5)
  const band = page.locator('.shake-band')
  await expect(band).toBeVisible()
  await expect(band).toContainText('흔들어!')
  await expect(band).toContainText('띠를 5번 눌러요!') // 헤드리스 크롬은 센서 값이 없어 누르기로
  const before = (await gem.textContent()) ?? ''
  await page.screenshot({ path: `${OUT}/shake-open.png` })
  for (let i = 0; i < 2; i++) await band.tap()
  await expect(band.locator('.shake-bar i')).toHaveAttribute('style', /width: 40%/)
  await page.screenshot({ path: `${OUT}/shake-progress.png` })
  for (let i = 0; i < 3; i++) await band.tap()
  await expect(band).toContainText('💎 +1')
  await expect(gem).not.toHaveText(before) // displayGems 로 바로 보임
  await page.waitForTimeout(600) // 튀어나오는 움직임이 끝나게
  await page.screenshot({ path: `${OUT}/shake-reward.png` })
  await expect(band).toBeHidden({ timeout: 5000 })
  expect(real).toEqual([])
})
