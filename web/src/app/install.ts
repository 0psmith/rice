// 홈 화면에 앱으로 설치 안내 (이슈 #66): 어떤 기기·브라우저인지, 이미 설치한 앱으로 열렸는지, 띠를 언제 보일지, [닫기] 뒤 7일 쉬기.
// DOM·navigator 를 직접 읽지 않는 순수 규칙입니다 (화면은 ui/install.ts, 값은 그쪽이 navigator 에서 읽어 넣음).
//
// 띠를 보이는 때: 폰(iOS·Android)이고, 설치한 앱으로 열린 게 아니고, 이 브라우저에서 처음 수확한 뒤이고, [닫기]에서 7일이 지났을 때.
// 설정 탭의 '앱으로 설치'는 늘 있고 같은 안내 창을 엽니다 (설치한 앱이면 '이미 앱으로 쓰고 있어요').

/** 운영체제 (아이패드의 데스크톱 모양 UA 도 iOS 로 봄) */
export type Os = 'ios' | 'android' | 'other'
/** 브라우저: 안드로이드는 Chrome·삼성 인터넷만 설치 창(beforeinstallprompt)을 기대함 */
export type Browser = 'safari' | 'chrome' | 'samsung' | 'other'
/** 앱 안 브라우저 (설치가 안 되는 곳). webview = 이름을 모르는 안드로이드 웹뷰 */
export type InApp = 'kakaotalk' | 'instagram' | 'facebook' | 'naver' | 'line' | 'daum' | 'band' | 'everytime' | 'webview'

export interface Device {
  os: Os
  browser: Browser
  inApp: InApp | null
  /** 폰·태블릿 (띠를 보일 수 있는 기기) */
  mobile: boolean
  /** 이미 홈 화면 앱으로 열림 */
  standalone: boolean
}

/** navigator 에서 읽어 넣는 값 */
export interface DeviceEnv {
  ua: string
  /** navigator.maxTouchPoints (아이패드 데스크톱 모양 UA 를 알아보려고) */
  maxTouchPoints?: number
  /** matchMedia('(display-mode: standalone)').matches (또는 fullscreen·minimal-ui) */
  displayStandalone?: boolean
  /** iOS Safari 의 navigator.standalone */
  iosStandalone?: boolean
}

/** 앱 안 브라우저 이름 (안내 글에 씀) */
export const IN_APP_NAMES: Record<InApp, string> = {
  kakaotalk: '카카오톡',
  instagram: '인스타그램',
  facebook: '페이스북',
  naver: '네이버 앱',
  line: '라인',
  daum: '다음 앱',
  band: '밴드',
  everytime: '에브리타임',
  webview: '앱 안 브라우저',
}

/** UA 에서 앱 안 브라우저 찾기 (앞에서부터 먼저 맞는 것) */
const IN_APP_RULES: [InApp, RegExp][] = [
  ['kakaotalk', /KAKAOTALK/i],
  ['instagram', /Instagram/],
  ['facebook', /FBAN|FBAV|FB_IAB|FBIOS/],
  ['naver', /NAVER\(inapp|\bNAVER\//],
  ['line', /\bLine\//],
  ['daum', /DaumApps/i],
  ['band', /\bBAND\//],
  ['everytime', /everytimeApp/i],
]

export function detectDevice(env: DeviceEnv): Device {
  const ua = env.ua || ''
  const ipadDesktop = /Macintosh/.test(ua) && (env.maxTouchPoints ?? 0) > 1
  const os: Os = /iPhone|iPad|iPod/.test(ua) || ipadDesktop ? 'ios' : /Android/.test(ua) ? 'android' : 'other'
  let inApp: InApp | null = null
  for (const [id, re] of IN_APP_RULES) {
    if (re.test(ua)) {
      inApp = id
      break
    }
  }
  // 이름 모르는 안드로이드 웹뷰 ('; wv)' 표시)
  if (inApp === null && os === 'android' && /;\s*wv\)/.test(ua)) inApp = 'webview'
  let browser: Browser = 'other'
  if (os === 'ios') {
    // iOS 의 다른 브라우저는 CriOS·FxiOS·EdgiOS 등 표시가 붙음
    if (/CriOS/.test(ua)) browser = 'chrome'
    else if (inApp === null && !/FxiOS|EdgiOS|OPiOS|Whale|YaBrowser/.test(ua) && /Safari\//.test(ua)) browser = 'safari'
  } else if (/SamsungBrowser/.test(ua)) {
    browser = 'samsung'
  } else if (/Chrome\//.test(ua) && !/Edg|OPR|Whale|YaBrowser|Firefox|UCBrowser|MiuiBrowser|HeyTap|Vivaldi/.test(ua)) {
    browser = 'chrome'
  }
  return {
    os,
    browser,
    inApp,
    mobile: os !== 'other',
    standalone: env.displayStandalone === true || env.iosStandalone === true,
  }
}

/** 안내 창의 종류
 *  - installed: 이미 앱으로 쓰는 중
 *  - in_app: 앱 안 브라우저라 설치 못 함 -> Safari·Chrome 으로 열기
 *  - ios: 공유 -> 홈 화면에 추가 단계
 *  - prompt: 브라우저 설치 창을 바로 띄울 수 있음 (beforeinstallprompt 를 받아 둠)
 *  - android_menu: 메뉴 -> 홈 화면에 추가 / 앱 설치
 *  - desktop: 폰에서 열면 설치할 수 있어요 */
export type GuideKind = 'installed' | 'in_app' | 'ios' | 'prompt' | 'android_menu' | 'desktop'

export function guideKind(d: Device, hasPrompt: boolean): GuideKind {
  if (d.standalone) return 'installed'
  if (d.inApp !== null) return 'in_app'
  if (hasPrompt) return 'prompt'
  if (d.os === 'ios') return 'ios'
  if (d.os === 'android') return 'android_menu'
  return 'desktop'
}

// ---------- 띠: 첫 수확·7일 쉬기 ----------

/** 저장 키 (localStorage) */
export const INSTALL_KEY = 'ssalmeok.install.v1'
/** [닫기] 뒤 쉬는 시간 (7일) */
export const SNOOZE_MS = 7 * 24 * 3_600_000

/** 이 브라우저에 남기는 것: 처음 수확했는지, 언제까지 띠를 쉬는지 (ms, 0 = 안 쉼) */
export interface InstallState {
  harvested: boolean
  snoozeUntil: number
}

/** localStorage 와 같은 모양 (getItem/setItem 만) */
export interface InstallStore {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
}

export function loadInstallState(store: InstallStore | null): InstallState {
  const out: InstallState = { harvested: false, snoozeUntil: 0 }
  try {
    const raw = store?.getItem(INSTALL_KEY)
    if (!raw) return out
    const v: unknown = JSON.parse(raw)
    if (v && typeof v === 'object') {
      const o = v as Record<string, unknown>
      out.harvested = o.harvested === true
      if (typeof o.snoozeUntil === 'number' && Number.isFinite(o.snoozeUntil) && o.snoozeUntil > 0) out.snoozeUntil = o.snoozeUntil
    }
  } catch {
    // 못 읽으면 처음 상태
  }
  return out
}

export function saveInstallState(store: InstallStore | null, s: InstallState): void {
  try {
    store?.setItem(INSTALL_KEY, JSON.stringify({ harvested: s.harvested, snoozeUntil: s.snoozeUntil }))
  } catch {
    // 저장 못 하면 이번에만 기억 (사생활 모드 등)
  }
}

/** 처음 수확함 */
export function markHarvested(s: InstallState): InstallState {
  return s.harvested ? s : { ...s, harvested: true }
}

/** [닫기]: 지금부터 7일 쉬기 */
export function snooze(s: InstallState, now: number): InstallState {
  return { ...s, snoozeUntil: now + SNOOZE_MS }
}

/** 띠를 보일지. 쉬는 시각이 7일보다 먼 미래면(시계를 되돌림 등) 믿지 않고 보임 */
export function shouldShowBanner(d: Device, s: InstallState, now: number): boolean {
  if (!d.mobile || d.standalone || !s.harvested) return false
  if (s.snoozeUntil > now && s.snoozeUntil - now <= SNOOZE_MS) return false
  return true
}

// ---------- 앱 안 브라우저에서 밖으로 열기 ----------

/** 앱 안 브라우저에서 Safari·Chrome 으로 여는 주소 (없으면 null: 안내 글과 주소 복사만)
 *  - 카카오톡: kakaotalk://web/openExternal?url=<주소> (카카오톡 인앱 브라우저가 기본 브라우저로 엶, iOS·Android)
 *  - 라인: 주소 뒤 openExternalBrowser=1 (라인 문서에 있는 방법)
 *  - 그 밖의 안드로이드 앱 안 브라우저: intent://<호스트·경로>#Intent;scheme=https;package=com.android.chrome;end (Chrome 으로)
 *  - 그 밖의 iOS 앱 안 브라우저: 바로 여는 방법이 없음 */
export function externalOpenUrl(d: Device, url: string): string | null {
  if (d.inApp === null) return null
  let u: URL
  try {
    u = new URL(url)
  } catch {
    return null
  }
  if (u.protocol !== 'https:' && u.protocol !== 'http:') return null
  if (d.inApp === 'kakaotalk') return `kakaotalk://web/openExternal?url=${encodeURIComponent(u.href)}`
  if (d.inApp === 'line') {
    u.searchParams.set('openExternalBrowser', '1')
    return u.href
  }
  if (d.os === 'android') {
    const scheme = u.protocol.slice(0, -1)
    return `intent://${u.host}${u.pathname}${u.search}#Intent;scheme=${scheme};package=com.android.chrome;end`
  }
  return null
}
