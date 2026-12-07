// 설정 탭: 스킨·글꼴 고르기, 흔들기 켜기·끄기와 움직임 권한 다시 묻기, 앱으로 설치(ui/install.ts 안내), 계정(로그아웃), 버전.
// 스킨·글꼴은 가진 것만 보이고(파이썬 view/cosmetics.py 의 owned_skins·owned_fonts, 사는 것은 상점) 그중에서 고릅니다.
// 고르기는 app.act 를 거칩니다 (같은 농장이라 PC 에도 그대로 바뀜). 파일을 못 받은 글꼴은 '글꼴 파일이 없어요'로 꺼 둡니다.
// 흔들기 화면·규칙은 다른 작업(흔들기 띠)이 만들고, 여기에는 그쪽이 넣어 주는 ShakeControl 로만 이어집니다:
//   app.settings.shake = { isOn, onShakeToggle, askPermission, statusText? }   // 넣으면 설정 탭이 다시 그려짐
import type { Refresh } from '../app/session'
import type { App, TabDef } from './app'
import { h } from './app'
import { fontLook, loadFont } from './theme'
import { setText } from './widgets'
import { OWNED_EMPTY, fontState, ownedFonts, ownedSkins, rentDesc, skinState, skinSwatch } from '../view/shopRows'

/** 설정 화면의 한 줄 안내 */
export const SHARED_NOTE = 'PC와 같이 쓰면 스킨·동물도 같이 바뀌어요'

/** 흔들기 작업이 넣어 주는 연결 (없으면 설정 탭에 '준비 중'으로 보임) */
export interface ShakeControl {
  /** 지금 흔들기가 켜져 있는지 */
  isOn(): boolean
  /** 스위치를 바꿈 (켤 때 움직임 권한을 물을 수 있음: iOS 는 누른 그 순간에만 물을 수 있어서 버튼 안에서 바로 부름) */
  onShakeToggle(on: boolean): void | Promise<void>
  /** 움직임 권한을 다시 묻기 */
  askPermission(): void | Promise<void>
  /** 지금 상태 한 줄 (권한을 거절함 등, 없으면 '') */
  statusText?(): string
}

export class SettingsTab implements TabDef {
  readonly id = 'settings'
  readonly label = '설정'
  readonly icon = '⚙️'
  private readonly skins = h('div', { class: 'pick-list' })
  private readonly fonts = h('div', { class: 'pick-list' })
  private readonly shakeBox = h('div', { class: 'shake-box' })
  private readonly account = h('p', { class: 'muted small' })
  private readonly installBox = h('div', { class: 'install-box' })
  private installSub: (() => void) | null = null
  private control: ShakeControl | null = null
  private sig = ''

  constructor(private readonly app: App) {}

  /** 흔들기 연결 (흔들기 작업이 넣음) */
  get shake(): ShakeControl | null {
    return this.control
  }
  set shake(c: ShakeControl | null) {
    this.control = c
    this.renderShake()
  }

  build(): HTMLElement {
    const app = this.app
    return h(
      'div',
      { class: 'page settings scroll' },
      h('section', { class: 'card' }, h('strong', { text: '스킨' }), h('p', { class: 'muted small', text: '산 스킨 중에서 골라요. 새 스킨은 상점에서 살 수 있어요.' }), this.skins),
      h('section', { class: 'card' }, h('strong', { text: '글꼴' }), this.fonts),
      h('section', { class: 'card' }, h('strong', { text: '흔들기' }), this.shakeBox),
      h('section', { class: 'card install-card' }, h('strong', { text: '앱으로 설치' }), this.installBox),
      h(
        'section',
        { class: 'card' },
        h('strong', { text: '계정' }),
        this.account,
        h('button', { class: 'btn', type: 'button', text: '로그아웃', onclick: () => void this.logout() }),
      ),
      h('section', { class: 'card' }, h('strong', { text: '정보' }), h('p', { class: 'shared-note', text: SHARED_NOTE }), h('p', { class: 'muted small version', text: `쌀먹 v${app.version}` })),
    )
  }

  show(): void {
    this.renderShake()
    this.renderInstall()
    this.installSub ??= this.app.install.onChange(() => this.renderInstall())
  }

  hide(): void {
    this.installSub?.()
    this.installSub = null
  }

  /** '앱으로 설치': 이미 앱이면 안내만, 아니면 설치 창(받아 둔 게 있으면) 또는 안내 창 */
  private renderInstall(): void {
    const box = this.installBox
    box.textContent = ''
    const kind = this.app.install.kind
    if (kind === 'installed') {
      box.append(h('p', { class: 'muted small', text: '이미 앱으로 쓰고 있어요' }))
      return
    }
    box.append(
      h('p', { class: 'muted small', text: '홈 화면에 추가하면 주소창 없이 앱처럼 바로 켜져요.' }),
      h('button', { class: 'btn small install-open-guide', type: 'button', text: kind === 'prompt' ? '앱으로 설치' : '설치 방법 보기', onclick: () => void this.app.install.open() }),
    )
  }

  update(kinds: ReadonlySet<Refresh>): void {
    if (kinds.has('all') || kinds.has('look') || kinds.has('online')) this.render()
  }

  private render(): void {
    const g = this.app.game
    const t = this.app.tables
    const o = this.app.online
    setText(this.account, o.user ? `로그인한 닉네임: ${String(o.profile?.nickname ?? '')}` : '로그인하지 않았어요')
    const now = g.wall() // 기간제 스킨(이슈 #159)은 기간 중에만 가진 것
    const skins = ownedSkins(g.farm, t, null, null, now)
    const fonts = ownedFonts(g.farm, t)
    /** 기간제로 쓰는 스킨이면 '기간제 · 3일 남음', 아니면 '' */
    const rentText = (sid: string): string => (g.rented('skin', sid) ? rentDesc(g.rentLeft('skin', sid)) : '')
    const sig = JSON.stringify([
      g.skinId(),
      g.farm.font,
      skins.map((s) => [s.id, rentText(s.id)]),
      fonts.map((f) => [f.id, t.fontOk(f.id)]),
      t.generation,
    ])
    if (sig === this.sig) return
    this.sig = sig
    this.skins.textContent = ''
    if (!skins.length) this.skins.append(h('p', { class: 'muted small', text: OWNED_EMPTY }))
    for (const s of skins) {
      const using = skinState(g.farm, s.id, now) === 'using'
      this.skins.append(
        h(
          'button',
          { class: `pick${using ? ' on' : ''}`, type: 'button', 'aria-pressed': String(using), onclick: () => this.pick('skin', s.id) },
          h('span', { class: 'swatch' }, ...skinSwatch(s).map((c) => h('i', { style: `background:${c}` }))),
          h('span', { class: 'pick-name', text: s.data.name }),
          h('span', { class: 'pick-state', text: [using ? '사용 중' : '', rentText(s.id)].filter((x) => x).join(' · ') }),
        ),
      )
    }
    this.fonts.textContent = ''
    if (!fonts.length) this.fonts.append(h('p', { class: 'muted small', text: OWNED_EMPTY }))
    for (const f of fonts) {
      const state = fontState(g.farm, t, f.id)
      const name = h('span', { class: 'pick-name', text: f.data.name })
      name.style.fontFamily = fontLook(t, f.id).family
      void loadFont(t, f.id)
      this.fonts.append(
        h(
          'button',
          { class: `pick${state === 'using' ? ' on' : ''}`, type: 'button', disabled: state === 'missing', 'aria-pressed': String(state === 'using'), onclick: () => this.pick('font', f.id) },
          name,
          h('span', { class: 'pick-state', text: state === 'using' ? '사용 중' : state === 'missing' ? '글꼴 파일이 없어요' : '' }),
        ),
      )
    }
  }

  private pick(kind: 'skin' | 'font', id: string): void {
    const g = this.app.game
    this.app.act(kind, () => (kind === 'skin' ? g.selectSkin(id) : g.selectFont(id)) === true)
  }

  private renderShake(): void {
    const box = this.shakeBox
    box.textContent = ''
    const c = this.control
    if (!c) {
      box.append(h('p', { class: 'muted small', text: '폰을 흔들어 보석을 받는 기능이에요. 아직 준비 중이에요.' }))
      return
    }
    const on = c.isOn()
    const sw = h('button', { class: `switch${on ? ' on' : ''}`, type: 'button', role: 'switch', 'aria-checked': String(on), 'aria-label': '흔들기 켜기' }, h('span', { class: 'knob' }))
    sw.addEventListener('click', () => {
      // 권한 묻기는 누른 그 순간에 (iOS)
      void Promise.resolve(c.onShakeToggle(!c.isOn())).finally(() => this.renderShake())
    })
    const status = c.statusText?.() ?? ''
    box.append(
      h('div', { class: 'switch-row' }, h('span', { text: '이벤트가 오면 폰을 흔들어 보석 받기' }), sw),
      h('p', { class: 'muted small', text: status, hidden: !status }),
      h('button', {
        class: 'btn small',
        type: 'button',
        text: '움직임 권한 다시 묻기',
        onclick: () => void Promise.resolve(c.askPermission()).finally(() => this.renderShake()),
      }),
    )
  }

  private async logout(): Promise<void> {
    const v = await this.app.modal({
      title: '로그아웃',
      text: '로그아웃할까요? 이 기기의 기록은 그대로 남고, 다시 로그인하면 이어서 할 수 있어요.',
      buttons: [
        { label: '취소', value: null },
        { label: '로그아웃', value: 'ok', kind: 'primary' },
      ],
    })
    if (v === 'ok') await this.app.logout()
  }
}
