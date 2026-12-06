// 홈 화면에 앱으로 설치 안내 화면 그림 (이슈 #66): 아이폰 Safari 띠·안내 창, 안드로이드 Chrome 띠(설치 창), 카카오톡 앱 안 안내,
// 설치한 앱으로 열림(설정 탭). 폰 UA 를 흉내 내고 가짜 서버(?demo=main)로만 켭니다. 그림은 .ai/web-shots/install-*.png.
import { type Page, expect, test } from '@playwright/test'

const OUT = '../.ai/web-shots'

const UA = {
  iphone:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1',
  android: 'Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Mobile Safari/537.36',
  kakao: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 KAKAOTALK 25.6.0',
}

async function open(page: Page): Promise<{ real: string[] }> {
  const real: string[] = []
  await page.route(/supabase\.co/, (route) => {
    real.push(route.request().url())
    return route.abort()
  })
  await page.goto('/?demo=main')
  await expect(page.locator('.crop-card')).toHaveCount(5)
  return { real }
}

/** 다 자란 데이지를 수확 (이 브라우저의 첫 수확) */
async function harvest(page: Page): Promise<void> {
  await page.locator('.crop-card .harvest:visible').first().tap()
  await expect(page.locator('.basket-bar .basket-bar-count')).toHaveText('84/300')
}

async function settings(page: Page): Promise<void> {
  await page.locator('.tabbar .tab', { hasText: '설정' }).tap()
  const card = page.locator('.install-card')
  await card.scrollIntoViewIfNeeded()
  await expect(card).toBeVisible()
}

test.describe('아이폰 Safari', () => {
  test.use({ userAgent: UA.iphone })

  test('첫 수확 뒤 띠, 안내 창, [닫기]면 다시 켜도 안 보임', async ({ page }) => {
    const { real } = await open(page)
    const banner = page.locator('.install-banner')
    await expect(banner).toBeHidden() // 수확 전
    await harvest(page)
    await expect(banner).toBeVisible()
    await expect(banner).toContainText('홈 화면에 추가하면 앱처럼 바로 켜져요')
    await expect(banner.locator('.install-go')).toHaveText('설치 방법')
    await page.screenshot({ path: `${OUT}/install-ios-banner.png` })
    await banner.locator('.install-go').tap()
    const modal = page.locator('.modal')
    await expect(modal.locator('.install-step')).toHaveCount(3)
    await expect(modal).toContainText("'홈 화면에 추가'")
    await page.screenshot({ path: `${OUT}/install-ios-guide.png` })
    await modal.locator('.btn', { hasText: '닫기' }).tap()
    await banner.locator('.install-close').tap()
    await expect(banner).toBeHidden()
    await page.reload()
    await expect(page.locator('.crop-card')).toHaveCount(5)
    await expect(banner).toBeHidden() // 7일 쉬기
    await settings(page) // 설정 탭에는 늘 있음
    await expect(page.locator('.install-open-guide')).toHaveText('설치 방법 보기')
    await page.screenshot({ path: `${OUT}/install-settings.png` })
    expect(real).toEqual([])
  })

  test('설치한 앱으로 열리면 띠 없음, 설정에 "이미 앱으로 쓰고 있어요"', async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(navigator, 'standalone', { value: true }))
    const { real } = await open(page)
    await harvest(page)
    await expect(page.locator('.install-banner')).toBeHidden()
    await settings(page)
    await expect(page.locator('.install-card')).toContainText('이미 앱으로 쓰고 있어요')
    expect(real).toEqual([])
  })
})

test.describe('안드로이드 Chrome', () => {
  test.use({ userAgent: UA.android })

  test('설치 창(beforeinstallprompt)을 받아 두면 [앱으로 설치]가 바로 띄움', async ({ page }) => {
    const { real } = await open(page)
    // Chrome 이 설치 조건을 채우면 보내는 이벤트를 흉내 (prompt 를 부른 횟수를 셈)
    await page.evaluate(() => {
      const w = window as unknown as { prompted: number }
      w.prompted = 0
      const e = new Event('beforeinstallprompt', { cancelable: true }) as Event & { prompt(): Promise<void>; userChoice: Promise<{ outcome: string }> }
      e.prompt = () => {
        w.prompted++
        return Promise.resolve()
      }
      e.userChoice = Promise.resolve({ outcome: 'accepted' })
      window.dispatchEvent(e)
    })
    await harvest(page)
    const banner = page.locator('.install-banner')
    await expect(banner).toBeVisible()
    await expect(banner.locator('.install-go')).toHaveText('앱으로 설치')
    await page.screenshot({ path: `${OUT}/install-android-banner.png` })
    await banner.locator('.install-go').tap()
    await expect.poll(() => page.evaluate(() => (window as unknown as { prompted: number }).prompted)).toBe(1)
    await expect(banner).toBeHidden() // 설치함
    expect(real).toEqual([])
  })

  test('설치 창이 없으면 메뉴 안내', async ({ page }) => {
    const { real } = await open(page)
    await harvest(page)
    const banner = page.locator('.install-banner')
    await expect(banner.locator('.install-go')).toHaveText('설치 방법')
    await banner.locator('.install-go').tap()
    await expect(page.locator('.modal')).toContainText('메뉴(⋮)')
    await page.screenshot({ path: `${OUT}/install-android-menu.png` })
    expect(real).toEqual([])
  })
})

test.describe('카카오톡 앱 안 브라우저', () => {
  test.use({ userAgent: UA.kakao })

  test('밖으로 열기 안내와 [브라우저로 열기]', async ({ page }) => {
    const { real } = await open(page)
    await harvest(page)
    const banner = page.locator('.install-banner')
    await expect(banner).toContainText('Safari·Chrome에서 열면')
    await page.screenshot({ path: `${OUT}/install-kakao-banner.png` })
    await banner.locator('.install-go').tap()
    const modal = page.locator('.modal')
    await expect(modal).toContainText('카카오톡 안의 화면에서는 설치할 수 없어요. Safari로 열어 주세요.')
    const href = await modal.locator('a.install-open').getAttribute('href')
    expect(href).toMatch(/^kakaotalk:\/\/web\/openExternal\?url=http%3A%2F%2Flocalhost%3A\d+%2F$/)
    await expect(modal.locator('.install-copy code')).toHaveText(/^http:\/\/localhost:\d+\/$/)
    await page.screenshot({ path: `${OUT}/install-kakao-guide.png` })
    expect(real).toEqual([])
  })
})
