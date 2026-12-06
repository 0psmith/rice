// 홈 화면에 앱으로 설치 안내 (이슈 #66). 규칙(기기 알아보기·언제 띠를 보일지·7일 쉬기·밖으로 여는 주소)은 app/install.ts,
// 여기서는 브라우저 값 읽기, 아래 띠, 안내 창, 설치 창(beforeinstallprompt) 띄우기만 합니다.
//
//  - 띠: 폰이고 설치한 앱으로 열린 게 아니면, 이 브라우저에서 처음 수확한 뒤(Session.onHarvest) 탭 줄 위에 작게.
//    [설치 방법] 또는 (설치 창을 띄울 수 있으면) [앱으로 설치], [닫기]면 7일 동안 안 보임.
//  - 설정 탭의 '앱으로 설치'는 늘 있고 app.install.open() 으로 같은 안내를 엽니다.
//  - Android Chrome·삼성 인터넷: beforeinstallprompt 를 막아 두었다가(preventDefault) 버튼을 누르면 prompt().
//    받지 못했으면 '메뉴 -> 홈 화면에 추가 / 앱 설치' 안내. appinstalled 가 오면 띠를 치움.
//  - iOS: 설치 창이 없어서 '공유 -> 홈 화면에 추가 -> 추가' 그림 안내.
//  - 앱 안 브라우저(카카오톡·인스타그램 등): 설치가 안 되므로 Safari·Chrome 으로 열기 안내 (+ 바로 여는 링크가 있으면 버튼, 주소 복사).
//  서비스 워커는 쓰지 않습니다 (Chrome 의 설치 조건에 없음, 새 버전 확인을 낡은 캐시가 막지 않게: docs/web.md).
import {
  type Device,
  type GuideKind,
  IN_APP_NAMES,
  type InstallState,
  detectDevice,
  externalOpenUrl,
  guideKind,
  loadInstallState,
  markHarvested,
  saveInstallState,
  shouldShowBanner,
  snooze,
} from '../app/install'
import type { App } from './app'
import { h } from './app'

/** 띠 글 */
export const BANNER_TEXT = '홈 화면에 추가하면 앱처럼 바로 켜져요'
/** 띠 글 (앱 안 브라우저) */
export const BANNER_IN_APP_TEXT = 'Safari·Chrome에서 열면 홈 화면에 앱으로 추가할 수 있어요'

/** Chrome 의 beforeinstallprompt 이벤트 (표준 lib 에 없음) */
interface InstallPromptEvent extends Event {
  prompt(): Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

const SVG_NS = 'http://www.w3.org/2000/svg'

/** 작은 선 그림 (currentColor). d: path 들 */
function icon(paths: string[], cls = 'step-icon'): SVGSVGElement {
  const svg = document.createElementNS(SVG_NS, 'svg')
  svg.setAttribute('viewBox', '0 0 24 24')
  svg.setAttribute('class', cls)
  svg.setAttribute('aria-hidden', 'true')
  for (const d of paths) {
    const p = document.createElementNS(SVG_NS, 'path')
    p.setAttribute('d', d)
    svg.append(p)
  }
  return svg
}

/** iOS 공유 버튼 (□↑) */
const shareIcon = () => icon(['M12 3v12', 'M8 7l4-4 4 4', 'M7 10H5v11h14V10h-2'])
/** 홈 화면에 추가 (⊞) */
const addIcon = () => icon(['M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z', 'M12 8v8', 'M8 12h8'])
/** 메뉴 (⋮) */
const menuIcon = () => icon(['M12 5.5v.01', 'M12 12v.01', 'M12 18.5v.01'], 'step-icon dots')
/** 더 보기 (⋯) */
const moreIcon = () => icon(['M5.5 12h.01', 'M12 12h.01', 'M18.5 12h.01'], 'step-icon dots')

/** 단계 한 줄: 번호, 그림, 글 */
function step(n: number, pic: Node | null, text: string, sub = ''): HTMLElement {
  return h(
    'li',
    { class: 'install-step' },
    h('span', { class: 'step-num', text: String(n) }),
    pic ? h('span', { class: 'step-pic' }, pic) : null,
    h('span', { class: 'step-text' }, h('span', { text }), sub ? h('small', { text: sub }) : null),
  )
}

/** iOS 화면 아래 공유 줄 흉내 (그림): Safari 아래 막대와 가운데 공유 버튼 */
function iosBarPicture(): HTMLElement {
  return h(
    'div',
    { class: 'install-pic ios-bar', 'aria-hidden': 'true' },
    h('span', { class: 'fake-url', text: 'ssalmeok.ndev.io.kr' }),
    h('span', { class: 'fake-tools' }, h('i', { text: '‹' }), h('i', { text: '›' }), h('b', {}, shareIcon()), h('i', {}, moreIcon())),
  )
}

/** iOS 공유 목록 흉내 (그림): '홈 화면에 추가' 줄이 강조됨 */
function iosSheetPicture(): HTMLElement {
  return h(
    'div',
    { class: 'install-pic ios-sheet', 'aria-hidden': 'true' },
    h('span', { class: 'sheet-row', text: '복사' }),
    h('span', { class: 'sheet-row', text: '읽기 목록에 추가' }),
    h('span', { class: 'sheet-row on' }, h('span', { text: '홈 화면에 추가' }), addIcon()),
  )
}

export class InstallGuide {
  readonly device: Device
  /** 탭 줄 위 띠 (app.slots.bottom 안) */
  readonly banner: HTMLElement
  private state: InstallState
  private promptEvent: InstallPromptEvent | null = null
  private installed = false
  private readonly changed = new Set<() => void>()

  constructor(
    private readonly app: App,
    private readonly store: Storage | null = safeStorage(),
    private readonly now: () => number = () => Date.now(),
  ) {
    this.device = detectDevice({
      ua: navigator.userAgent,
      maxTouchPoints: navigator.maxTouchPoints,
      displayStandalone: ['standalone', 'fullscreen', 'minimal-ui'].some((m) => window.matchMedia?.(`(display-mode: ${m})`).matches === true),
      iosStandalone: (navigator as Navigator & { standalone?: boolean }).standalone === true,
    })
    this.state = loadInstallState(store)
    this.banner = h('div', { class: 'install-banner', role: 'region', 'aria-label': '앱으로 설치 안내', hidden: true })
    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault() // 브라우저 기본 안내 대신 우리 버튼에서 띄움
      this.promptEvent = e as InstallPromptEvent
      this.render()
    })
    window.addEventListener('appinstalled', () => {
      this.installed = true
      this.promptEvent = null
      this.render()
      this.app.toast('홈 화면에 추가했어요. 다음부터는 아이콘으로 켜 보세요')
    })
    app.session.onHarvest(() => {
      if (this.state.harvested) return
      this.state = markHarvested(this.state)
      saveInstallState(this.store, this.state)
      this.render()
    })
    this.render()
  }

  /** 지금 안내 종류 */
  get kind(): GuideKind {
    if (this.installed) return 'installed'
    return guideKind(this.device, this.promptEvent !== null)
  }

  /** 띠·설정 줄을 다시 그릴 때 (돌려준 함수로 그만 받음) */
  onChange(cb: () => void): () => void {
    this.changed.add(cb)
    return () => this.changed.delete(cb)
  }

  /** 설정 탭 '앱으로 설치' / 띠 버튼: 설치 창을 띄울 수 있으면 띄우고, 아니면 안내 창 */
  async open(): Promise<void> {
    const kind = this.kind
    if (kind === 'prompt') return this.prompt()
    await this.app.modal({ title: '앱으로 설치', body: this.guideBody(kind), buttons: [{ label: '닫기', value: null, kind: 'primary' }] })
  }

  /** 띠 [닫기]: 7일 쉬기 */
  dismiss(): void {
    this.state = snooze(this.state, this.now())
    saveInstallState(this.store, this.state)
    this.render()
  }

  private async prompt(): Promise<void> {
    const e = this.promptEvent
    if (!e) return this.open()
    this.promptEvent = null // 한 번만 쓸 수 있음
    try {
      await e.prompt()
      const choice = await e.userChoice
      if (choice.outcome === 'accepted') this.installed = true
    } catch {
      // 못 띄우면 메뉴 안내로
      await this.app.modal({ title: '앱으로 설치', body: this.guideBody('android_menu'), buttons: [{ label: '닫기', value: null, kind: 'primary' }] })
    }
    this.render()
  }

  private render(): void {
    const show = !this.installed && shouldShowBanner(this.device, this.state, this.now())
    const b = this.banner
    b.hidden = !show
    b.textContent = ''
    if (show) {
      const kind = this.kind
      b.append(
        h('img', { class: 'install-icon', src: './icon-192.png', alt: '' }),
        h('span', { class: 'install-text', text: kind === 'in_app' ? BANNER_IN_APP_TEXT : BANNER_TEXT }),
        h('button', { class: 'btn primary small install-go', type: 'button', text: kind === 'prompt' ? '앱으로 설치' : '설치 방법', onclick: () => void this.open() }),
        h('button', { class: 'close install-close', type: 'button', 'aria-label': '닫기', text: '✕', onclick: () => this.dismiss() }),
      )
    }
    for (const cb of [...this.changed]) cb()
  }

  /** 안내 창 내용 */
  guideBody(kind: GuideKind): HTMLElement {
    const d = this.device
    const box = h('div', { class: `install-guide guide-${kind}` })
    if (kind === 'installed') {
      box.append(h('p', { class: 'modal-text', text: '이미 앱으로 쓰고 있어요. 홈 화면의 쌀먹 아이콘으로 켜면 돼요.' }))
      return box
    }
    if (kind === 'in_app') {
      const name = d.inApp ? IN_APP_NAMES[d.inApp] : '앱 안 브라우저'
      const target = d.os === 'ios' ? 'Safari' : 'Chrome'
      const targetRo = d.os === 'ios' ? 'Safari로' : 'Chrome으로'
      const url = pageUrl()
      const open = externalOpenUrl(d, url)
      box.append(
        h('p', { class: 'modal-text', text: `${name} 안의 화면에서는 설치할 수 없어요. ${targetRo} 열어 주세요.` }),
        ...(open ? [h('a', { class: 'btn primary install-open', href: open, text: '브라우저로 열기' })] : []),
        h(
          'ol',
          { class: 'install-steps' },
          d.os === 'ios'
            ? step(1, moreIcon(), '오른쪽 아래(또는 위)의 ⋯ 나 공유 버튼을 눌러요')
            : step(1, menuIcon(), '오른쪽 위의 ⋮ 메뉴를 눌러요'),
          step(2, null, d.os === 'ios' ? "'Safari로 열기'(또는 '기본 브라우저로 열기')를 골라요" : "'다른 브라우저로 열기'(또는 'Chrome으로 열기')를 골라요"),
          step(3, null, `${target}에서 열리면 다시 '앱으로 설치'를 눌러요`),
        ),
        h('p', { class: 'modal-note', text: '메뉴가 없으면 주소를 복사해서 Safari·Chrome 주소창에 붙여 넣어도 돼요.' }),
        h('div', { class: 'install-copy' }, h('code', { text: url }), h('button', { class: 'btn small', type: 'button', text: '주소 복사', onclick: (e: Event) => void copyUrl(url, e.currentTarget as HTMLButtonElement) })),
      )
      return box
    }
    if (kind === 'ios') {
      const chrome = d.browser === 'chrome'
      box.append(
        h('p', { class: 'modal-text', text: '홈 화면에 추가하면 주소창 없이 앱처럼 바로 켜져요.' }),
        iosBarPicture(),
        h(
          'ol',
          { class: 'install-steps' },
          step(1, shareIcon(), chrome ? '주소창 오른쪽의 공유 버튼을 눌러요' : '화면 아래(아이패드는 위)의 공유 버튼을 눌러요', chrome ? '' : '안 보이면 ⋯ 버튼 안에 있어요'),
          step(2, addIcon(), "목록을 올려 '홈 화면에 추가'를 눌러요"),
          step(3, null, "오른쪽 위의 '추가'를 누르면 끝!"),
        ),
        iosSheetPicture(),
      )
      return box
    }
    if (kind === 'android_menu' || kind === 'prompt') {
      const samsung = d.browser === 'samsung'
      box.append(
        h('p', { class: 'modal-text', text: '홈 화면에 추가하면 주소창 없이 앱처럼 바로 켜져요.' }),
        h(
          'ol',
          { class: 'install-steps' },
          samsung ? step(1, h('b', { class: 'step-glyph', text: '≡' }), '아래 오른쪽의 메뉴(≡)를 눌러요') : step(1, menuIcon(), '오른쪽 위의 메뉴(⋮)를 눌러요'),
          samsung ? step(2, addIcon(), "'현재 페이지 추가' → '홈 화면'을 골라요") : step(2, addIcon(), "'홈 화면에 추가' 또는 '앱 설치'를 눌러요"),
          step(3, null, "'설치'(또는 '추가')를 누르면 끝!"),
        ),
      )
      return box
    }
    box.append(h('p', { class: 'modal-text', text: '폰에서 이 주소를 열면 홈 화면에 앱으로 추가할 수 있어요.' }), h('div', { class: 'install-copy' }, h('code', { text: pageUrl() })))
    return box
  }
}

/** 띠·안내에서 여는 주소 (?demo·로그인 뒤에 붙는 값은 뺌) */
function pageUrl(): string {
  return location.origin + location.pathname
}

async function copyUrl(url: string, btn: HTMLButtonElement): Promise<void> {
  let ok = false
  try {
    await navigator.clipboard.writeText(url)
    ok = true
  } catch {
    // 예전 방법
    const ta = h('textarea', { readonly: true, style: 'position:fixed;opacity:0' })
    ta.value = url
    document.body.append(ta)
    ta.select()
    try {
      ok = document.execCommand('copy')
    } catch {
      ok = false
    }
    ta.remove()
  }
  btn.textContent = ok ? '복사했어요' : '복사하지 못했어요'
}

function safeStorage(): Storage | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

/** 띠를 아래 자리에 붙이고 안내를 돌려줌 */
export function mountInstall(app: App): InstallGuide {
  const guide = new InstallGuide(app)
  app.slots.bottom.append(guide.banner)
  return guide
}
