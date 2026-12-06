// 홈 화면에 앱으로 설치 안내 규칙 (app/install.ts): 기기 알아보기, 안내 종류, 띠를 보일 때, 7일 쉬기, 밖으로 여는 주소.
import { describe, expect, it } from 'vitest'
import {
  type Device,
  INSTALL_KEY,
  type InstallStore,
  SNOOZE_MS,
  detectDevice,
  externalOpenUrl,
  guideKind,
  loadInstallState,
  markHarvested,
  saveInstallState,
  shouldShowBanner,
  snooze,
} from '../src/app/install'

const UA = {
  iphoneSafari:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1',
  iphoneChrome:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/138.0.7204.156 Mobile/15E148 Safari/604.1',
  ipadDesktop: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Safari/605.1.15',
  androidChrome: 'Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Mobile Safari/537.36',
  samsung:
    'Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36',
  kakaoIos:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 KAKAOTALK 25.6.0',
  kakaoAndroid:
    'Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.0.0 Mobile Safari/537.36;KAKAOTALK 2410600',
  instaIos:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 380.0.0.0.0 (iPhone15,2; iOS 18_5; ko_KR; ko; scale=3.00; 1179x2556; 0)',
  instaAndroid:
    'Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.0.0 Mobile Safari/537.36 Instagram 380.0.0.0.0 Android',
  fbIos: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 [FBAN/FBIOS;FBAV/480.0.0]',
  naverIos:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 NAVER(inapp; search; 2000; 12.10.0; 15PRO)',
  lineAndroid:
    'Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.0.0 Mobile Safari/537.36 Line/15.0.0',
  androidWebview:
    'Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.0.0 Mobile Safari/537.36',
  desktopChrome: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36',
}

class Mem implements InstallStore {
  m = new Map<string, string>()
  getItem(k: string) {
    return this.m.get(k) ?? null
  }
  setItem(k: string, v: string) {
    this.m.set(k, v)
  }
}

describe('detectDevice', () => {
  it('아이폰 Safari / Chrome', () => {
    expect(detectDevice({ ua: UA.iphoneSafari })).toEqual({ os: 'ios', browser: 'safari', inApp: null, mobile: true, standalone: false })
    expect(detectDevice({ ua: UA.iphoneChrome })).toMatchObject({ os: 'ios', browser: 'chrome', inApp: null })
  })

  it('데스크톱 모양 UA 의 아이패드는 터치 점이 있으면 iOS', () => {
    expect(detectDevice({ ua: UA.ipadDesktop, maxTouchPoints: 5 })).toMatchObject({ os: 'ios', browser: 'safari', mobile: true })
    expect(detectDevice({ ua: UA.ipadDesktop, maxTouchPoints: 0 })).toMatchObject({ os: 'other', mobile: false })
  })

  it('안드로이드 Chrome / 삼성 인터넷', () => {
    expect(detectDevice({ ua: UA.androidChrome })).toMatchObject({ os: 'android', browser: 'chrome', inApp: null, mobile: true })
    expect(detectDevice({ ua: UA.samsung })).toMatchObject({ os: 'android', browser: 'samsung', inApp: null })
  })

  it('앱 안 브라우저', () => {
    expect(detectDevice({ ua: UA.kakaoIos })).toMatchObject({ os: 'ios', inApp: 'kakaotalk', browser: 'other' })
    expect(detectDevice({ ua: UA.kakaoAndroid })).toMatchObject({ os: 'android', inApp: 'kakaotalk' })
    expect(detectDevice({ ua: UA.instaIos }).inApp).toBe('instagram')
    expect(detectDevice({ ua: UA.instaAndroid }).inApp).toBe('instagram')
    expect(detectDevice({ ua: UA.fbIos }).inApp).toBe('facebook')
    expect(detectDevice({ ua: UA.naverIos }).inApp).toBe('naver')
    expect(detectDevice({ ua: UA.lineAndroid }).inApp).toBe('line')
    expect(detectDevice({ ua: UA.androidWebview }).inApp).toBe('webview')
  })

  it('PC 는 폰이 아님', () => {
    expect(detectDevice({ ua: UA.desktopChrome })).toMatchObject({ os: 'other', browser: 'chrome', mobile: false })
  })

  it('설치한 앱으로 열림 (display-mode 또는 iOS navigator.standalone)', () => {
    expect(detectDevice({ ua: UA.androidChrome, displayStandalone: true }).standalone).toBe(true)
    expect(detectDevice({ ua: UA.iphoneSafari, iosStandalone: true }).standalone).toBe(true)
    expect(detectDevice({ ua: UA.iphoneSafari, iosStandalone: false, displayStandalone: false }).standalone).toBe(false)
  })
})

describe('guideKind', () => {
  const dev = (ua: string, extra = {}) => detectDevice({ ua, ...extra })
  it('기기마다 안내 종류', () => {
    expect(guideKind(dev(UA.iphoneSafari), false)).toBe('ios')
    expect(guideKind(dev(UA.iphoneChrome), false)).toBe('ios')
    expect(guideKind(dev(UA.androidChrome), true)).toBe('prompt')
    expect(guideKind(dev(UA.androidChrome), false)).toBe('android_menu')
    expect(guideKind(dev(UA.samsung), false)).toBe('android_menu')
    expect(guideKind(dev(UA.kakaoAndroid), true)).toBe('in_app') // 앱 안이면 설치 창보다 밖으로 열기
    expect(guideKind(dev(UA.kakaoIos), false)).toBe('in_app')
    expect(guideKind(dev(UA.desktopChrome), false)).toBe('desktop')
    expect(guideKind(dev(UA.desktopChrome), true)).toBe('prompt')
    expect(guideKind(dev(UA.iphoneSafari, { iosStandalone: true }), false)).toBe('installed')
  })
})

describe('띠를 보일 때', () => {
  const now = Date.UTC(2026, 11, 6, 3)
  const phone: Device = detectDevice({ ua: UA.iphoneSafari })
  const first = { harvested: false, snoozeUntil: 0 }

  it('처음 수확하기 전에는 안 보임, 수확하면 보임', () => {
    expect(shouldShowBanner(phone, first, now)).toBe(false)
    expect(shouldShowBanner(phone, markHarvested(first), now)).toBe(true)
  })

  it('PC·설치한 앱에서는 안 보임', () => {
    const s = markHarvested(first)
    expect(shouldShowBanner(detectDevice({ ua: UA.desktopChrome }), s, now)).toBe(false)
    expect(shouldShowBanner(detectDevice({ ua: UA.androidChrome, displayStandalone: true }), s, now)).toBe(false)
  })

  it('앱 안 브라우저에서도 보임 (밖으로 열기 안내)', () => {
    expect(shouldShowBanner(detectDevice({ ua: UA.kakaoIos }), markHarvested(first), now)).toBe(true)
  })

  it('[닫기] 뒤 7일 동안 안 보이고, 7일이 지나면 다시', () => {
    const s = snooze(markHarvested(first), now)
    expect(s.snoozeUntil).toBe(now + SNOOZE_MS)
    expect(shouldShowBanner(phone, s, now)).toBe(false)
    expect(shouldShowBanner(phone, s, now + SNOOZE_MS - 1)).toBe(false)
    expect(shouldShowBanner(phone, s, now + SNOOZE_MS)).toBe(true)
  })

  it('쉬는 시각이 7일보다 먼 미래면 (시계를 되돌림) 믿지 않음', () => {
    const s = snooze(markHarvested(first), now)
    expect(shouldShowBanner(phone, s, now - 3 * SNOOZE_MS)).toBe(true)
  })
})

describe('저장', () => {
  it('없거나 깨진 값은 처음 상태', () => {
    const st = new Mem()
    expect(loadInstallState(st)).toEqual({ harvested: false, snoozeUntil: 0 })
    st.setItem(INSTALL_KEY, '{oops')
    expect(loadInstallState(st)).toEqual({ harvested: false, snoozeUntil: 0 })
    st.setItem(INSTALL_KEY, JSON.stringify({ harvested: 'yes', snoozeUntil: 'later' }))
    expect(loadInstallState(st)).toEqual({ harvested: false, snoozeUntil: 0 })
    expect(loadInstallState(null)).toEqual({ harvested: false, snoozeUntil: 0 })
  })

  it('저장한 그대로 읽음', () => {
    const st = new Mem()
    saveInstallState(st, { harvested: true, snoozeUntil: 123 })
    expect(loadInstallState(st)).toEqual({ harvested: true, snoozeUntil: 123 })
  })

  it('저장소가 오류를 내도 넘어감', () => {
    const bad: InstallStore = {
      getItem: () => {
        throw new Error('막힘')
      },
      setItem: () => {
        throw new Error('막힘')
      },
    }
    expect(loadInstallState(bad)).toEqual({ harvested: false, snoozeUntil: 0 })
    expect(() => saveInstallState(bad, { harvested: true, snoozeUntil: 0 })).not.toThrow()
  })
})

describe('externalOpenUrl', () => {
  const url = 'https://ssalmeok.ndev.io.kr/'
  it('카카오톡: openExternal (iOS·Android)', () => {
    const want = 'kakaotalk://web/openExternal?url=https%3A%2F%2Fssalmeok.ndev.io.kr%2F'
    expect(externalOpenUrl(detectDevice({ ua: UA.kakaoIos }), url)).toBe(want)
    expect(externalOpenUrl(detectDevice({ ua: UA.kakaoAndroid }), url)).toBe(want)
  })
  it('라인: openExternalBrowser=1', () => {
    expect(externalOpenUrl(detectDevice({ ua: UA.lineAndroid }), url)).toBe('https://ssalmeok.ndev.io.kr/?openExternalBrowser=1')
  })
  it('그 밖의 안드로이드 앱 안: Chrome intent', () => {
    expect(externalOpenUrl(detectDevice({ ua: UA.instaAndroid }), url)).toBe('intent://ssalmeok.ndev.io.kr/#Intent;scheme=https;package=com.android.chrome;end')
    expect(externalOpenUrl(detectDevice({ ua: UA.androidWebview }), 'https://a.b/rice/')).toBe('intent://a.b/rice/#Intent;scheme=https;package=com.android.chrome;end')
  })
  it('iOS 의 다른 앱 안·보통 브라우저·이상한 주소: 없음', () => {
    expect(externalOpenUrl(detectDevice({ ua: UA.instaIos }), url)).toBeNull()
    expect(externalOpenUrl(detectDevice({ ua: UA.androidChrome }), url)).toBeNull()
    expect(externalOpenUrl(detectDevice({ ua: UA.kakaoIos }), 'javascript:alert(1)')).toBeNull()
    expect(externalOpenUrl(detectDevice({ ua: UA.kakaoIos }), 'not a url')).toBeNull()
  })
})
