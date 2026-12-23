// 웹 쌀먹 화면 틀: 불러오는 중 / 로그인 / 닉네임 정하기 / 농장(상단 바 + 안내 띠 + 이벤트 자리 + 탭 + 아래 탭 줄)과 묻는 상자.
// 동작과 저장 규칙은 app/session.ts 의 Session 이 갖고, 여기서는 그리기와 연결만 합니다 (프레임워크 없이 DOM 을 직접 다룸).
//
// 다른 화면(상점·뽑기·순위·설정 탭, 흔들기 이벤트)이 붙는 법 (Task 12-13):
//   const app = startApp(root)
//   app.addTab({ id: 'shop', label: '상점', icon: '🛒', build: (app) => 요소, update: (kinds) => {...}, show, hide })
//   app.act('buy', () => app.game.buy('crop', name))     // 농장을 바꾸는 동작 (같이 치는 기기면 묻고 막음, 하면 저장·곧 올림)
//   await app.modal({ title, text, body?, buttons: [{ label, value, kind }] })   // 고른 value (닫으면 null)
//   app.toast('글')                                       // 잠깐 보이는 안내
//   app.onRefresh((kinds) => ...)                         // 다시 그릴 때 (kinds: Session 의 Refresh)
//   app.slots.event                                        // 상단 바 아래 이벤트 띠 자리 (흔들기)
//   app.online.count(0, 보석)                              // 흔들기 보석 (game.addGems 를 부르지 않음), 보석 표시는 app.online.displayGems()
import type { Game } from '../core/game'
import { makeAuth, takeLoginError } from '../net/auth'
import { makeApi, makeClient } from '../net/client'
import { supabaseLive } from '../net/live'
import { VERSION } from '../net/version'
import { OTHER_TAB_TEXT, TAKE_OVER, message, type AskInfo, type AskKind, type BlockedInfo, type ConflictInfo, helperBlockText, staleText } from '../app/online'
import { type Refresh, Session, type SessionDeps } from '../app/session'
import { FarmTab, TopBar } from './farm'
import { type ShakeBand, mountShakeBand, shakeStatus } from './shakeBand'
import { TapGems, browserStore } from '../core/tapGems'
import type { ShakeStore } from '../core/shake'
import { GachaTab } from './gacha'
import { type InstallGuide, mountInstall } from './install'
import { RankingTab } from './ranking'
import { SettingsTab } from './settings'
import { ShopTab } from './shop'
import { renderLoading, renderLogin, renderNickname, updateNickname } from './login'
import { applyFont, applySkinColors } from './theme'
import { BAND_TEXT, summaryRows } from './view'
import { movedNote } from '../view/levelDesignText'
import './style.css'

export interface TabDef {
  id: string
  label: string
  icon?: string
  /** 탭 내용 (처음 보일 때 한 번 만듦) */
  build(app: App): HTMLElement
  /** 다시 그릴 때 (보이는 동안만) */
  update?(kinds: ReadonlySet<Refresh>): void
  show?(): void
  hide?(): void
}

export interface ModalButton {
  label: string
  value: string | null
  kind?: 'primary' | 'ghost'
}
export interface ModalOptions {
  title: string
  text?: string
  body?: HTMLElement
  buttons?: ModalButton[]
}

type Screen = 'loading' | 'login' | 'nickname' | 'farm'

/** 요소 만들기 도우미 */
export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: { class?: string; text?: string; title?: string; [attr: string]: unknown } = {},
  ...children: (Node | string | null | undefined | false)[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag)
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue
    if (k === 'class') el.className = String(v)
    else if (k === 'text') el.textContent = String(v)
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v as EventListener)
    else el.setAttribute(k, v === true ? '' : String(v))
  }
  for (const c of children) if (c !== null && c !== undefined && c !== false) el.append(c)
  return el
}

interface TabState {
  def: TabDef
  el: HTMLElement | null
  button: HTMLButtonElement
}

/** localStorage 가 막혀 있을 때 쓰는 이 화면 안의 임시 저장소 */
function memoryStore(): ShakeStore {
  const m = new Map<string, string>()
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v) }
}

export class App {
  readonly session: Session
  readonly root: HTMLElement
  /** 상단 바 아래 자리: banner 안내 띠(새 버전·같이 치기·안내·오류), event 이벤트 띠 (흔들기, Task 13). bottom: 탭 줄 바로 위 (설치 안내 띠) */
  readonly slots: { banner: HTMLElement; event: HTMLElement; bottom: HTMLElement }
  /** 흔들어! 띠 (설정 화면: shake.setEnabled / requestPermission, ui/shakeBand.ts) */
  readonly shake: ShakeBand
  /** 터치 보석 (농장 화면 터치 50~150번마다 보석 1개, core/tapGems.ts. 농장 화면이 센 터치마다 add) */
  readonly tapGems: TapGems
  /** 설정 탭 (흔들기 작업이 app.settings.shake = {...} 로 이어 붙임) */
  readonly settings: SettingsTab
  /** 홈 화면에 앱으로 설치 안내 (아래 띠·설정 탭 '앱으로 설치', ui/install.ts) */
  readonly install: InstallGuide
  private screen: Screen | null = null
  private readonly screens: Record<Screen, HTMLElement>
  private readonly topbar: TopBar
  private readonly suspectBand: HTMLElement
  private readonly overlay: HTMLElement
  private readonly content: HTMLElement
  private readonly nav: HTMLElement
  private readonly toastEl: HTMLElement
  private readonly tabs: TabState[] = []
  private current: TabState | null = null
  private readonly listeners = new Set<(kinds: ReadonlySet<Refresh>) => void>()
  private modalChain: Promise<unknown> = Promise.resolve()
  private toastTimer: ReturnType<typeof setTimeout> | null = null
  private pending = new Set<Refresh>()
  private frameQueued = false
  private look = ''

  constructor(root: HTMLElement, session: Session) {
    this.root = root
    this.session = session
    root.classList.add('ssalmeok')
    root.textContent = ''
    this.topbar = new TopBar(this)
    this.slots = { banner: h('div', { class: 'banners' }), event: h('div', { class: 'event-slot' }), bottom: h('div', { class: 'bottom-slot' }) }
    this.suspectBand = h('div', { class: 'suspect-band', role: 'status', text: BAND_TEXT })
    this.content = h('main', { class: 'tab-content' })
    this.nav = h('nav', { class: 'tabbar' })
    this.overlay = h(
      'div',
      { class: 'view-only', role: 'status' },
      h('div', { class: 'view-only-card' }, h('strong', { text: OTHER_TAB_TEXT }), h('p', { text: '이 탭에서는 보기만 할 수 있어요. 다른 탭을 닫으면 여기서 이어서 할 수 있어요.' })),
    )
    this.toastEl = h('div', { class: 'toast', role: 'status' })
    this.screens = {
      loading: h('section', { class: 'screen screen-loading' }),
      login: h('section', { class: 'screen screen-login' }),
      nickname: h('section', { class: 'screen screen-nickname' }),
      farm: h('section', { class: 'screen screen-farm' }, this.topbar.el, this.slots.banner, this.suspectBand, this.slots.event, this.content, this.slots.bottom, this.nav, this.overlay),
    }
    root.append(this.toastEl)
    session.onRefresh((kinds) => this.queue(kinds))
    session.online.onAsk((kind, info) => this.ask(kind, info))
    this.tapGems = new TapGems(Math.random, browserStore() ?? memoryStore(), () => Date.now())
    this.addTab(new FarmTab(this))
    this.addTab(new ShopTab(this))
    this.addTab(new GachaTab(this))
    this.addTab(new RankingTab(this))
    this.settings = new SettingsTab(this)
    this.addTab(this.settings)
    this.shake = mountShakeBand(this)
    this.install = mountInstall(this)
    // 설정 탭의 흔들기 스위치·권한 버튼을 흔들기 띠에 잇기 (켜기·모드·권한 물을 수 있는지가 바뀔 때만 다시 그림)
    const shake = this.shake
    this.settings.shake = {
      isOn: () => shake.enabled,
      onShakeToggle: async (on) => {
        shake.setEnabled(on)
        if (on && shake.canAskPermission) await shake.requestPermission() // iOS: 누른 그 순간에 물음
      },
      askPermission: async () => {
        await shake.requestPermission()
      },
      statusText: () => shakeStatus(shake.mode),
    }
    let shakeSig = ''
    shake.onChange(() => {
      const sig = `${shake.enabled}|${shake.mode}|${shake.canAskPermission}`
      if (sig === shakeSig) return
      shakeSig = sig
      this.settings.shake = this.settings.shake
    })
  }

  // ---------- 읽기 ----------
  get game(): Game {
    return this.session.game
  }
  get online() {
    return this.session.online
  }
  get tables() {
    return this.session.tables
  }

  // ---------- 탭 ----------
  /** 아래 탭 줄에 탭을 더합니다 (처음 더한 탭이 처음 보임) */
  addTab(def: TabDef): void {
    const button = h('button', { class: 'tab', type: 'button' }, def.icon ? h('span', { class: 'tab-icon', text: def.icon }) : null, h('span', { text: def.label }))
    button.addEventListener('click', () => this.showTab(def.id))
    const st: TabState = { def, el: null, button }
    this.tabs.push(st)
    this.nav.append(button)
    if (this.current === null) this.showTab(def.id)
  }

  showTab(id: string): void {
    const st = this.tabs.find((t) => t.def.id === id)
    if (!st || st === this.current) return
    if (this.current) {
      this.current.def.hide?.()
      this.current.el?.remove()
      this.current.button.classList.remove('on')
    }
    this.current = st
    st.el ??= st.def.build(this)
    this.content.append(st.el)
    st.button.classList.add('on')
    st.def.show?.()
    st.def.update?.(new Set<Refresh>(['all']))
  }

  // ---------- 다시 그리기 ----------
  /** 다시 그릴 때 부를 함수 (돌려준 함수로 그만 받음) */
  onRefresh(cb: (kinds: ReadonlySet<Refresh>) => void): () => void {
    this.listeners.add(cb)
    return () => this.listeners.delete(cb)
  }

  /** 다시 그리기를 다음 화면 그리기 때 한 번에 (터치마다 바로 그리지 않음) */
  refresh(...kinds: Refresh[]): void {
    this.queue(new Set(kinds.length ? kinds : ['all']))
  }

  private queue(kinds: ReadonlySet<Refresh>): void {
    for (const k of kinds) this.pending.add(k)
    if (this.frameQueued) return
    this.frameQueued = true
    requestAnimationFrame(() => {
      this.frameQueued = false
      const set = this.pending
      this.pending = new Set()
      this.render(set)
    })
  }

  private render(kinds: ReadonlySet<Refresh>): void {
    const s = this.session
    const o = s.online
    const screen: Screen = !s.authKnown ? 'loading' : o.user === null ? 'login' : o.needProfile ? 'nickname' : 'farm'
    const all = kinds.has('all') || screen !== this.screen
    if (screen !== this.screen) this.show(screen)
    if (screen === 'farm') {
      const g = this.game
      const look = `${g.skinId()}|${g.farm.font}|${this.tables.generation}`
      if (all || kinds.has('look') || look !== this.look) {
        this.look = look
        applySkinColors(this.root, this.tables, g.skinId())
        applyFont(this.root, this.tables, g.farm.font)
      }
      const k: ReadonlySet<Refresh> = all ? new Set<Refresh>(['all']) : kinds
      this.topbar.update(k)
      if (all || k.has('online')) this.renderBanners()
      this.suspectBand.classList.toggle('on', g.suspect)
      this.overlay.classList.toggle('on', s.viewOnly)
      this.current?.def.update?.(k)
      for (const cb of [...this.listeners]) cb(k)
      if (g.tableMoved) {
        // 레벨디자인 v1 기록을 v2 로 옮겼으면 한 번 안내 (이슈 #153, 파이썬 Controller 의 note 와 같은 글)
        const note = movedNote(g.tableMoved)
        g.tableMoved = null
        if (note) this.toast(note, 8000)
      }
    } else if (screen === 'login' && (all || kinds.has('online'))) {
      renderLogin(this.screens.login, this)
    } else if (screen === 'nickname' && all) {
      renderNickname(this.screens.nickname, this)
    } else if (screen === 'nickname' && kinds.has('online')) {
      updateNickname(this.screens.nickname, this) // 입력한 닉네임은 두고 온라인 오류 글만 고침
    }
  }

  private show(screen: Screen): void {
    if (this.screen) this.screens[this.screen].remove()
    this.screen = screen
    const el = this.screens[screen]
    if (screen === 'loading') renderLoading(el)
    this.root.insertBefore(el, this.toastEl)
  }

  // ---------- 안내 띠 ----------
  private renderBanners(): void {
    const o = this.online
    const box = this.slots.banner
    box.textContent = ''
    // 새 버전 띠가 맨 위, 그 아래에 같이 치기·오류·안내 띠 (새 버전이어도 다른 띠를 가리지 않음)
    const stale = o.status === 'stale_web'
    if (stale) {
      box.append(
        h(
          'div',
          { class: 'banner gold' },
          h('span', { text: o.notice || staleText(o.staleVersion) }),
          h('button', { class: 'btn primary small', type: 'button', text: '새로 고침', onclick: () => location.reload() }),
        ),
      )
    }
    if (o.helping) {
      box.append(
        h(
          'div',
          { class: 'banner hot' },
          h('span', { text: `같이 치는 중이에요 · 주 기기: ${o.otherName || '이름 모름'}` }),
          h('button', { class: 'btn ghost small', type: 'button', text: '여기를 주 기기로', onclick: () => void this.takeOver() }),
        ),
      )
    }
    const notes: [string, string, () => void][] = []
    if (o.error) notes.push(['bad', o.error, () => (o.error = '')])
    if (o.notice && o.notice !== OTHER_TAB_TEXT && !stale) notes.push(['info', o.notice, () => (o.notice = '')])
    for (const [cls, text, clear] of notes) {
      box.append(
        h(
          'div',
          { class: `banner ${cls}` },
          h('span', { text }),
          h('button', {
            class: 'close',
            type: 'button',
            'aria-label': '닫기',
            text: '✕',
            onclick: () => {
              clear()
              this.renderBanners()
            },
          }),
        ),
      )
    }
  }

  private async takeOver(): Promise<void> {
    const o = this.online
    const v = await this.askBlocked({ text: helperBlockText(o.otherName), otherName: o.otherName, action: 'take_over' })
    if (v === TAKE_OVER) o.takeOver()
  }

  // ---------- 묻기 ----------
  /** 상자를 띄우고 고른 값을 돌려줍니다 (닫으면 null). 한 번에 하나씩 */
  modal(opts: ModalOptions): Promise<string | null> {
    const run = () =>
      new Promise<string | null>((resolve) => {
        const buttons = opts.buttons?.length ? opts.buttons : [{ label: '확인', value: 'ok', kind: 'primary' as const }]
        const back = h('div', { class: 'modal-back' })
        const done = (v: string | null) => {
          back.remove()
          resolve(v)
        }
        const card = h(
          'div',
          { class: 'modal', role: 'dialog', 'aria-modal': 'true' },
          h('h2', { text: opts.title }),
          opts.text ? h('p', { class: 'modal-text', text: opts.text }) : null,
          opts.body ?? null,
          h('div', { class: 'modal-buttons' }, ...buttons.map((b) => h('button', { class: `btn ${b.kind ?? 'ghost'}`, type: 'button', text: b.label, onclick: () => done(b.value) }))),
        )
        back.append(card)
        back.addEventListener('click', (e) => {
          if (e.target === back) done(null)
        })
        this.root.append(back)
      })
    const p = this.modalChain.then(run, run)
    this.modalChain = p
    return p
  }

  /** 잠깐 보이는 안내 */
  toast(text: string, ms = 3200): void {
    if (!text) return
    this.toastEl.textContent = text
    this.toastEl.classList.add('on')
    if (this.toastTimer !== null) clearTimeout(this.toastTimer)
    this.toastTimer = setTimeout(() => this.toastEl.classList.remove('on'), ms)
  }

  /** 온라인 서비스가 묻는 것 (충돌 고르기 / 전체 초기화 안내 / 같이 치는 중 막힌 동작) */
  private ask(kind: AskKind, info: AskInfo): Promise<string | null> {
    if (kind === 'conflict') return this.askConflict(info as ConflictInfo)
    if (kind === 'blocked') return this.askBlocked(info as BlockedInfo)
    return this.modal({ title: '기록 초기화', text: (info as { text: string }).text, buttons: [{ label: '확인', value: 'ok', kind: 'primary' }] })
  }

  private askConflict(info: ConflictInfo): Promise<string | null> {
    const card = (title: string, rows: [string, string][]) =>
      h('div', { class: 'summary' }, h('strong', { text: title }), ...rows.map(([k, v]) => h('div', { class: 'summary-row' }, h('span', { text: k }), h('span', { text: v }))))
    const body = h(
      'div',
      {},
      h('div', { class: 'summary-pair' }, card('이 기기 기록', summaryRows(info.local)), card('서버 기록', summaryRows(info.server))),
      h('p', { class: 'modal-note', text: '고르지 않은 기록도 지우지 않고 이 브라우저에 따로 남겨 둬요.' }),
    )
    return this.modal({
      title: '어느 기록을 쓸까요?',
      text: '이 기기와 서버에 서로 다른 기록이 있어요. 계속할 기록을 골라 주세요.',
      body,
      buttons: [
        { label: '나중에', value: null },
        { label: '이 기기 기록', value: 'local', kind: 'primary' },
        { label: '서버 기록', value: 'server', kind: 'primary' },
      ],
    })
  }

  private askBlocked(info: BlockedInfo): Promise<string | null> {
    return this.modal({
      title: '같이 치는 중이에요',
      text: `${info.text}\n이 기기를 주 기기로 바꾸면 지금 주 기기는 같이 치는 기기가 되고, 그동안 누른 횟수는 그대로 더해져요.`,
      buttons: [
        { label: '닫기', value: null },
        { label: '여기를 주 기기로', value: TAKE_OVER, kind: 'primary' },
      ],
    })
  }

  // ---------- 동작 (Session 그대로) ----------
  /** 농장을 바꾸는 동작: 막히면 false (같이 치는 기기면 묻기). 하면 저장하고 곧 올림 */
  act(action: string, fn: () => boolean): boolean {
    return this.session.act(action, fn)
  }

  /** 로그아웃 (저장 → 로그아웃 → 다시 불러오기). dropNew: 닉네임을 정하기 전이면 방금 만든 빈 계정도 지움 */
  logout(dropNew = false): Promise<void> {
    return this.session.logout(dropNew)
  }

  /** 켜기(session.start)가 실패함: 오류를 화면에 보이고 새로 고치게 안내 */
  startFailed(e: unknown): void {
    const text = `쌀먹을 켜지 못했어요. 새로 고쳐 주세요. (${message(e)})`
    console.error(e)
    this.online.error = text
    if (this.screen === 'loading') {
      this.screens.loading.querySelector('.center-box')?.append(
        h('p', { class: 'error', role: 'alert', text }),
        h('button', { class: 'btn primary', type: 'button', text: '새로 고침', onclick: () => location.reload() }),
      )
    } else {
      this.toast(text)
    }
    this.refresh('online')
  }

  /** 앱 버전 (PC 와 같은 숫자) */
  get version(): string {
    return VERSION
  }
}

/** 화면을 띄웁니다. deps 를 주지 않으면 진짜 서버(supabase-js)를 씀 */
export function startApp(root: HTMLElement, deps?: SessionDeps): App {
  let d = deps
  let loginError = ''
  if (!d) {
    loginError = takeLoginError() // supabase-js 가 주소를 읽기 전에
    const client = makeClient()
    const api = makeApi(client)
    d = { api, auth: makeAuth(client, api), live: supabaseLive(client) }
  }
  const session = new Session(d)
  if (loginError) session.online.error = loginError
  const app = new App(root, session)
  session.start().then(
    () => app.refresh('online'),
    (e: unknown) => app.startFailed(e),
  )
  app.refresh('all')
  return app
}
