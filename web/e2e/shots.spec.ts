// 폰 크기 화면 그림: 로그인, 닉네임, 가짜 농장(주 기기 / 같이 치는 기기 / 다른 탭이 열림), 같이 치는 중 막힌 동작 상자,
// 바구니 판(펼친 줄, 판매, 모두 팔기), 상점·뽑기(10연속 결과)·순위·설정 탭.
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
  const input = page.locator('.screen-nickname input')
  const go = page.locator('.screen-nickname .btn.primary')
  await expect(input).toBeVisible()
  await expect(page.locator('.screen-nickname .nick-count')).toHaveText('0/12자')
  await expect(go).toBeDisabled() // 빈 칸: 글 없이 막음
  await page.screenshot({ path: `${OUT}/nickname.png` })
  await input.fill('가나다라마바사아자차카타파') // 13자: 글자 수·안내 글, 버튼 꺼짐 (PC 계정 창과 같음)
  await expect(page.locator('.screen-nickname .nick-count')).toHaveText('13/12자')
  await expect(page.locator('.screen-nickname .card .error')).toHaveText('닉네임은 12자까지예요 (지금 13자).')
  await expect(go).toBeDisabled()
  await page.screenshot({ path: `${OUT}/nickname-long.png` })
  await input.fill('  쌀먹왕  ')
  await expect(page.locator('.screen-nickname .nick-count')).toHaveText('3/12자')
  await expect(go).toBeEnabled()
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

test('농장: 보석을 누르면 3시간 한도 안내', async ({ page }) => {
  const { real } = await open(page, 'main')
  await expect(page.locator('.crop-card')).toHaveCount(5)
  await page.locator('.money-btn').tap()
  const toast = page.locator('.toast.on')
  await expect(toast).toContainText('3시간마다 받을 수 있는 보석')
  await expect(toast).toContainText(/터치 \d+ \/ 30 · 흔들기 \d+ \/ 10/)
  await expect(toast).toContainText('뒤에 다시 차요')
  await page.waitForTimeout(400) // 안내가 다 떠오를 때까지
  await page.screenshot({ path: `${OUT}/farm-gem-limit.png` })
  expect(real).toEqual([])
})

test('바구니 (열기 / 펼치기 / 판매 / 모두 팔기)', async ({ page }) => {
  const { real } = await open(page, 'main')
  const bar = page.locator('.basket-bar')
  await expect(bar.locator('.basket-bar-count')).toHaveText('83/300')
  await bar.tap()
  const sheet = page.locator('.basket-sheet')
  await expect(sheet).toBeVisible()
  await expect(sheet.locator('.basket-count')).toHaveText('바구니 83/300')
  const daisy = sheet.locator('.basket-row').first()
  await expect(daisy.locator('.basket-top')).toContainText('데이지  Lv5  ')
  await daisy.tap({ position: { x: 60, y: 20 } })
  await expect(daisy.locator('.basket-detail')).toHaveText('Lv5 40개, Lv4 12개 소지중')
  await expect(sheet.locator('.basket-row.locked').first()).toBeVisible() // 아직 사지 않은 작물은 흐리게
  await page.screenshot({ path: `${OUT}/basket.png` })
  const coins = page.locator('.money-num').first()
  await daisy.locator('.sell-btn').tap()
  await expect(sheet.locator('.basket-note')).toHaveText('데이지를 팔아 1,300코인을 받았어요')
  await expect(sheet.locator('.basket-count')).toHaveText('바구니 31/300')
  await sheet.locator('.sell-all').tap()
  await expect(sheet.locator('.basket-note')).toHaveText('모두 팔아 2,934코인을 받았어요')
  await expect(sheet.locator('.basket-count')).toHaveText('바구니 0/300')
  await expect(sheet.locator('.sell-all')).toBeDisabled()
  await expect(coins).toHaveText('16.58K') // 12,345 + 1,300 + 2,934
  await page.screenshot({ path: `${OUT}/basket-sold.png` })
  await sheet.locator('.basket-close').tap()
  await expect(sheet).toBeHidden()
  // 다 자란 데이지를 수확하면 바구니로 (코인은 그대로)
  await page.locator('.crop-card .harvest:visible').first().tap()
  await expect(bar.locator('.basket-bar-count')).toHaveText('1/300')
  await expect(coins).toHaveText('16.58K')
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

async function tab(page: Page, label: string): Promise<void> {
  await page.locator('.tabbar .tab', { hasText: label }).tap()
}

test('상점 탭', async ({ page }) => {
  const { real } = await open(page, 'main')
  await expect(page.locator('.crop-card').first()).toBeVisible()
  await tab(page, '상점')
  await expect(page.locator('.shop-row').first()).toBeVisible()
  await page.screenshot({ path: `${OUT}/shop.png` })
  await page.locator('.shop-tabs .seg', { hasText: '배경' }).tap()
  await expect(page.locator('.shop-row').first()).toBeVisible()
  await page.screenshot({ path: `${OUT}/shop-skins.png` })
  await page.locator('.shop-tabs .seg', { hasText: '글꼴' }).tap()
  await page.waitForTimeout(500) // 글꼴 파일을 읽을 때까지
  await page.screenshot({ path: `${OUT}/shop-fonts.png` })
  expect(real).toEqual([])
})

test('뽑기 탭 (10연속 결과)', async ({ page }) => {
  const { real } = await open(page, 'main')
  await expect(page.locator('.crop-card').first()).toBeVisible()
  await tab(page, '뽑기')
  await expect(page.locator('.gacha-odds')).toContainText('동물')
  await page.waitForTimeout(800)
  await page.screenshot({ path: `${OUT}/gacha.png` })
  const gems = Number((await page.locator('.gacha-top .money span').first().textContent())?.replace(/,/g, ''))
  await page.locator('.gacha-buttons .btn').nth(1).tap()
  await expect(page.locator('.pull-grid .pull-cell')).toHaveCount(10)
  await expect(page.locator('.gacha-top .money span').first()).not.toHaveText(String(gems))
  await page.waitForTimeout(800) // 동물 그림
  await page.screenshot({ path: `${OUT}/gacha-10pull.png` })
  await page.locator('.dex').scrollIntoViewIfNeeded()
  await page.screenshot({ path: `${OUT}/gacha-dex.png` })
  expect(real).toEqual([])
})

test('순위 탭', async ({ page }) => {
  const { real } = await open(page, 'main')
  await expect(page.locator('.crop-card').first()).toBeVisible()
  await tab(page, '순위')
  await expect(page.locator('.rank-row')).toHaveCount(8)
  await expect(page.locator('.rank-row.me')).toHaveCount(1)
  await page.screenshot({ path: `${OUT}/ranking.png` })
  await page.locator('.segs .seg', { hasText: '이번 주' }).tap()
  await expect(page.locator('.rank-info')).toContainText('내 기록')
  await expect(page.locator('.rank-row')).toHaveCount(8)
  await page.screenshot({ path: `${OUT}/ranking-week.png` })
  await page.locator('.segs .seg', { hasText: '친구' }).tap()
  await page.locator('.segs .seg', { hasText: '오늘' }).tap()
  await expect(page.locator('.rank-row')).toHaveCount(3)
  await page.screenshot({ path: `${OUT}/ranking-friends-day.png` })
  expect(real).toEqual([])
})

test('설정 탭', async ({ page }) => {
  const { real } = await open(page, 'main')
  await expect(page.locator('.crop-card').first()).toBeVisible()
  await tab(page, '설정')
  await expect(page.locator('.pick-list').first().locator('.pick')).toHaveCount(3)
  await expect(page.locator('.shared-note')).toHaveText('PC와 같이 쓰면 스킨·동물도 같이 바뀌어요')
  await page.waitForTimeout(500) // 글꼴 파일을 읽을 때까지
  await page.screenshot({ path: `${OUT}/settings.png` })
  await page.locator('.page.settings').evaluate((el) => el.scrollTo(0, el.scrollHeight))
  await page.screenshot({ path: `${OUT}/settings-bottom.png` })
  await page.locator('.page.settings').evaluate((el) => el.scrollTo(0, 0))
  await page.locator('.pick', { hasText: '바다 파랑' }).tap()
  await expect(page.locator('.pick.on', { hasText: '바다 파랑' })).toBeVisible()
  await page.screenshot({ path: `${OUT}/settings-blue.png` })
  expect(real).toEqual([])
})
