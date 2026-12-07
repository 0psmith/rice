// "흔들어!" 이벤트 띠: 화면을 열면 1~2분 안에, 그 뒤로는 3~5분마다 30초짜리 띠가 뜨고, 폰을 3번 흔들거나(또는 띠를 5번 누르면)
// 보석 1~2개를 받습니다. 화면이 숨겨진 시간은 절반만 기다림으로 세고(숨겨진 동안에는 띄우지 않음), 띠가 뜰 때 되는 기기는 진동합니다.
// 시간표·구간(3시간) 한도는 core/shake.ts 의 ShakeSchedule (순수 규칙), 여기서는 센서·누르기·그리기와 보석 보내기만 합니다.
//
// 나눈 층:
//  - detectShake: 흔들기 감지 (순수 함수). devicemotion 의 accelerationIncludingGravity 크기가 SHAKE_DELTA 보다 크게 바뀌면 1번,
//    SHAKE_DEBOUNCE_MS(0.3초) 안에는 다시 세지 않음.
//  - ShakeController: 화면 없이 도는 흐름 (시계·센서·저장소를 넣어 시험). 보이는 시간만 셈(숨김·보기 전용·입력 못 받음이면 멈춤),
//    숨겨졌다 돌아오면 숨겨진 시간(벽시계)을 schedule.away 로 넘김, 받으면 같은 동기 흐름에서 claim(배율) -> host.sendGems(n)
//    (= online.count(0, n) + online.hurryGems(), 판정 19).
//  - ShakeBand: DOM 띠 (app.slots.event 안). mountShakeBand(app) 로 붙임.
//
// 설정 화면에서 쓰는 법 (app.shake 가 ShakeBand):
//   app.shake.enabled                 // 켜 있나 (localStorage 'ssalmeok.shake.on', 기본 켜짐)
//   app.shake.setEnabled(false)       // 끄면 띠도 시간도 멈춤 (남은 시간은 그대로 남음)
//   app.shake.canAskPermission        // 아이폰처럼 흔들기 권한을 물어야 하는 브라우저인가 ('권한 다시 묻기' 버튼을 보일지)
//   await app.shake.requestPermission()  // 버튼 누름 처리 안에서 바로 부름 (사용자 동작 안이어야 아이폰이 물음). 허락이면 true
//   app.shake.mode                    // 'ask'(아직 안 물음) | 'shake'(흔들기 됨) | 'tap'(누르기로 대신)
//   app.shake.onChange(cb)            // 위 값이 바뀌면 (돌려준 함수로 그만 받음)
import type { App } from './app'
import { DATA } from '../core/data'
import { ShakeSchedule, type ShakeStore } from '../core/shake'

const S = DATA.shake

/** 흔들기 1번으로 칠 가속도 크기 변화 (m/s², 중력 포함). 실제 폰에서 맞춰 볼 값 (하나만 고치면 됨) */
export const SHAKE_DELTA = 14
/** 흔들기 1번을 센 뒤 이만큼(ms)은 다시 세지 않음 */
export const SHAKE_DEBOUNCE_MS = 300
/** 받은 뒤 "💎 +n" 을 보여 줄 시간 (ms) */
export const REWARD_SHOW_MS = 2500
/** 띠가 뜰 때 진동 모양 (ms: 진동, 쉼, 진동) */
export const VIBRATE_PATTERN: readonly number[] = [200, 100, 200]
/** 띠 시간을 셀 간격 (ms) */
export const STEP_MS = 250
/** 흔들기 켜기/끄기 저장 키 ('1' / '0', 없으면 켜짐) */
export const SHAKE_ON_KEY = 'ssalmeok.shake.on'

// ---------- 흔들기 감지 (순수) ----------

/** devicemotion 한 번: accelerationIncludingGravity 의 x·y·z (없으면 null), t = 받은 시각 (ms, 단조) */
export interface MotionSample {
  x: number | null
  y: number | null
  z: number | null
  t: number
}

/** 감지 상태: 지난 크기, 지난번 센 시각 */
export interface DetectState {
  last: number | null
  lastHit: number | null
}

export const DETECT_START: DetectState = { last: null, lastHit: null }

/** 값이 다 있는 표본인가 (센서가 살아 있나) */
export function validSample(s: MotionSample): boolean {
  return [s.x, s.y, s.z].every((v) => typeof v === 'number' && Number.isFinite(v))
}

/** 표본 하나를 넣어 다음 상태와 흔들기 1번인지를 돌려줌. 값이 빠진 표본은 무시 (상태 그대로) */
export function detectShake(state: DetectState, s: MotionSample): { state: DetectState; shake: boolean } {
  if (!validSample(s)) return { state, shake: false }
  const mag = Math.hypot(s.x as number, s.y as number, s.z as number)
  const moved = state.last !== null && Math.abs(mag - state.last) > SHAKE_DELTA
  const rested = state.lastHit === null || s.t - state.lastHit >= SHAKE_DEBOUNCE_MS
  if (moved && rested) return { state: { last: mag, lastHit: s.t }, shake: true }
  return { state: { last: mag, lastHit: state.lastHit }, shake: false }
}

// ---------- 센서 ----------

/** 흔들기 센서. kind: 'ask' 권한을 물어야 함(아이폰 Safari), 'ok' 바로 들을 수 있음, 'none' 없음 */
export interface MotionSource {
  readonly kind: 'ask' | 'ok' | 'none'
  /** 권한 묻기 (사용자 동작 안에서). 허락이면 true. 'ok' 면 늘 true, 'none' 이면 늘 false */
  request(): Promise<boolean>
  /** 표본을 받기 시작. 돌려준 함수로 그만 받음 */
  listen(cb: (s: MotionSample) => void): () => void
}

type PermissionCtor = { requestPermission?: () => Promise<string> }

/** 브라우저의 devicemotion */
export function browserMotion(win: Window = window): MotionSource {
  const ctor = (win as unknown as { DeviceMotionEvent?: PermissionCtor }).DeviceMotionEvent
  const kind = ctor === undefined ? 'none' : typeof ctor.requestPermission === 'function' ? 'ask' : 'ok'
  return {
    kind,
    async request() {
      if (kind === 'none') return false
      if (kind === 'ok') return true
      try {
        return (await (ctor as PermissionCtor).requestPermission!()) === 'granted'
      } catch {
        return false // 사용자 동작 밖에서 불렀거나 막힘
      }
    },
    listen(cb) {
      if (kind === 'none') return () => {}
      const on = (e: Event) => {
        const a = (e as DeviceMotionEvent).accelerationIncludingGravity
        cb({ x: a?.x ?? null, y: a?.y ?? null, z: a?.z ?? null, t: performance.now() })
      }
      win.addEventListener('devicemotion', on)
      return () => win.removeEventListener('devicemotion', on)
    },
  }
}

// ---------- 흐름 (화면 없음) ----------

/** 띠가 묻는 앱 쪽 */
export interface ShakeHost {
  /** 입력을 받을 수 있음: 맞추는 탭(보기 전용 아님)이고 session.canInput() (판정 16) */
  active(): boolean
  /** 서버 보석 배율 (game.rates.gem) */
  gemRate(): number
  /** 받은 보석 보내기: online.count(0, n) 다음 online.hurryGems() (판정 19, game.addGems 부르지 않음) */
  sendGems(n: number): void
}

export interface ShakeEnv {
  storage: ShakeStore | null
  /** 벽시계 (epoch ms, 한국 시간 날짜용, 숨겨진 시간 재기용: 단조 시계는 절전 중 멈출 수 있어 숨긴 시간을 못 잼) */
  now(): number
  /** 단조 시계 (ms, 보이는 시간 재기) */
  mono(): number
  /** 화면이 숨겨짐 (document.hidden) */
  hidden(): boolean
  rng(): number
  motion: MotionSource
  /** 띠가 뜰 때 진동 (없으면 안 함: 아이폰 Safari 는 진동 API 가 없음) */
  vibrate?: (pattern: readonly number[]) => void
  /** 오류 기록 (없으면 console.warn) */
  log?: (message: string) => void
}

export type ShakeMode = 'ask' | 'shake' | 'tap'

/** 띠에 그릴 것 */
export interface ShakeViewState {
  show: boolean
  open: boolean
  progress: number
  leftSec: number
  mode: ShakeMode
  reward: number | null
}

class MemoryShakeStore implements ShakeStore {
  private readonly m = new Map<string, string>()
  getItem(k: string) {
    return this.m.get(k) ?? null
  }
  setItem(k: string, v: string) {
    this.m.set(k, v)
  }
}

export class ShakeController {
  readonly schedule: ShakeSchedule
  private readonly host: ShakeHost
  private readonly env: ShakeEnv
  private readonly store: ShakeStore
  private on: boolean
  private permission: 'ask' | 'granted' | 'denied' | 'none'
  private sensorAlive = false
  /** 묻는 중인 권한 요청 (아이폰은 한 번 누름에 touchend·click 이 같이 와서 겹쳐 묻지 않게) */
  private asking: Promise<boolean> | null = null
  private unlisten: (() => void) | null = null
  private det: DetectState = DETECT_START
  private last: number | null = null
  /** 화면이 숨겨진 것을 처음 본 때 (벽시계 ms). 보이면 null */
  private hiddenSince: number | null = null
  private reward: { n: number; until: number } | null = null
  private readonly listeners = new Set<() => void>()

  constructor(host: ShakeHost, env: ShakeEnv) {
    this.host = host
    this.env = env
    this.store = env.storage ?? new MemoryShakeStore()
    this.schedule = new ShakeSchedule(env.rng, this.store, env.now)
    let saved: string | null = null
    try {
      saved = this.store.getItem(SHAKE_ON_KEY)
    } catch {
      saved = null
    }
    this.on = saved !== '0'
    const k = env.motion.kind
    this.permission = k === 'none' ? 'none' : k === 'ask' ? 'ask' : 'granted'
    this.syncListen()
  }

  get enabled(): boolean {
    return this.on
  }

  /** 'ask': 권한을 아직 안 물음 / 'shake': 센서 값이 들어옴 / 'tap': 센서가 없거나 거절 (띠를 눌러 대신) */
  get mode(): ShakeMode {
    if (this.permission === 'ask') return 'ask'
    if (this.permission === 'granted' && this.sensorAlive) return 'shake'
    return 'tap'
  }

  /** 아이폰처럼 권한을 물어야 하는 브라우저 */
  get canAskPermission(): boolean {
    return this.env.motion.kind === 'ask'
  }

  onChange(cb: () => void): () => void {
    this.listeners.add(cb)
    return () => this.listeners.delete(cb)
  }

  /** 흔들기 이벤트 켜기/끄기 (저장). 끄면 시간이 멈추고 띠가 사라짐 */
  setEnabled(on: boolean): void {
    if (this.on === on) return
    this.on = on
    try {
      this.store.setItem(SHAKE_ON_KEY, on ? '1' : '0')
    } catch {
      // 저장소가 막혀도 이 화면에서는 그대로
    }
    this.last = null
    this.syncListen()
    this.emit()
  }

  /** 흔들기 권한 묻기 (사용자 동작 안에서 부름). 허락이면 true, 거절·없음이면 false (누르기로 대신) */
  requestPermission(): Promise<boolean> {
    if (this.permission === 'none') return Promise.resolve(false)
    if (this.asking !== null) return this.asking // 이미 묻는 중: 같은 답을 기다림
    // motion.request() 는 지금(사용자 동작 안에서) 바로 부름
    const asked = this.env.motion.request().catch(() => false)
    this.asking = asked.then((ok) => {
      this.asking = null
      this.permission = ok ? 'granted' : 'denied'
      this.syncListen()
      this.emit()
      return ok
    })
    this.emit() // 묻는 중: 띠가 문서 터치 듣기를 뗌 (wantsFirstTouch)
    return this.asking
  }

  /** 처음 만질 때 물을 일이 있나 (켜 있고, 아직 안 물었고, 묻는 중도 아님). 띠가 문서 터치를 들을지 */
  get wantsFirstTouch(): boolean {
    return this.on && this.permission === 'ask' && this.asking === null
  }

  /** 화면을 처음 만졌을 때: 아직 안 물었으면 그때 묻기 (아이폰은 사용자 동작 안에서만 물을 수 있음) */
  firstTouch(): void {
    if (this.on && this.permission === 'ask' && this.asking === null) void this.requestPermission()
  }

  /** STEP_MS 마다(그리고 화면이 숨겨지거나 다시 보일 때): 보이는 동안 흐른 시간만 시간표에 넘김 (숨김·보기 전용·꺼짐 동안은 재지 않음).
   * 숨겨져 있던 시간은 돌아왔을 때 켜 있고 입력을 받을 수 있으면 schedule.away 로 넘김 (그 동안에는 띠를 열지 않음). */
  step(): void {
    const t = this.env.mono()
    if (this.reward !== null && t >= this.reward.until) this.reward = null
    this.trackHidden()
    if (!this.live()) {
      this.last = null
      this.emit()
      return
    }
    if (this.last !== null) {
      const wasOpen = this.schedule.open()
      this.schedule.tick(t - this.last)
      if (!wasOpen && this.schedule.open()) this.buzz()
    }
    this.last = t
    this.emit()
  }

  /** 흔들기 1번 (센서가 부름). 받은 보석 수 (아직이면 0) */
  hit(): number {
    if (!this.live() || !this.schedule.open()) return 0
    this.schedule.hit()
    return this.tryClaim()
  }

  /** 띠 누르기 1번 (센서 대신). 받은 보석 수 (아직이면 0) */
  tap(): number {
    if (!this.live() || !this.schedule.open()) return 0
    this.schedule.tap()
    return this.tryClaim()
  }

  /** 센서 표본 하나 */
  feed(s: MotionSample): void {
    if (!this.sensorAlive && validSample(s)) {
      this.sensorAlive = true
      this.emit()
    }
    const r = detectShake(this.det, s)
    this.det = r.state
    if (r.shake) this.hit()
  }

  view(): ShakeViewState {
    const live = this.live()
    const open = live && this.schedule.open()
    const reward = live && this.reward !== null ? this.reward.n : null
    return {
      show: open || reward !== null,
      open,
      progress: open ? this.schedule.progress() : 0,
      leftSec: Math.ceil(this.schedule.windowLeft() / 1000),
      mode: this.mode,
      reward,
    }
  }

  dispose(): void {
    this.unlisten?.()
    this.unlisten = null
    this.listeners.clear()
  }

  // ---- 안쪽 ----

  /** 숨겨진 때를 적어 두고, 다시 보이면 숨겨진 시간을 시간표에 넘김 */
  private trackHidden(): void {
    if (this.env.hidden()) {
      if (this.hiddenSince === null) this.hiddenSince = this.env.now()
      return
    }
    if (this.hiddenSince === null) return
    const away = this.env.now() - this.hiddenSince
    this.hiddenSince = null
    if (this.on && this.host.active()) this.schedule.away(away)
  }

  /** 띠가 뜰 때 진동 (되는 기기만, 실패해도 무시) */
  private buzz(): void {
    try {
      this.env.vibrate?.(VIBRATE_PATTERN)
    } catch {
      // 진동이 막혀 있어도 띠는 그대로
    }
  }

  private live(): boolean {
    return this.on && !this.env.hidden() && this.host.active()
  }

  /** 채웠으면 받기: claim 과 보내기를 같은 동기 흐름에서 (사이에 다른 일이 끼지 않게) */
  private tryClaim(): number {
    let n = 0
    if (this.schedule.progress() >= 1) {
      n = this.schedule.claim(this.host.gemRate())
      if (n > 0) {
        try {
          this.host.sendGems(n)
        } catch (e) {
          ;(this.env.log ?? ((m: string) => console.warn(m)))(`[흔들기] 보석을 보내지 못했어요: ${String(e)}`)
        }
        this.reward = { n, until: this.env.mono() + REWARD_SHOW_MS }
      }
    }
    this.emit()
    return n
  }

  private syncListen(): void {
    const want = this.on && this.permission === 'granted'
    if (want && this.unlisten === null) this.unlisten = this.env.motion.listen((s) => this.feed(s))
    if (!want && this.unlisten !== null) {
      this.unlisten()
      this.unlisten = null
      this.det = DETECT_START
    }
  }

  private emit(): void {
    for (const cb of [...this.listeners]) cb()
  }
}

// ---------- 띠 (DOM) ----------

const STYLE = `
.shake-band{display:flex;flex-direction:column;gap:6px;padding:10px 14px;background:linear-gradient(90deg,#ffd761,#f4a93a);
  color:#3b2500;border-bottom:2px solid #c97f12;box-shadow:0 2px 6px rgba(0,0,0,.25);cursor:pointer;user-select:none;-webkit-user-select:none;touch-action:manipulation}
.shake-band .shake-top{display:flex;align-items:center;gap:8px}
.shake-band .shake-title{font-weight:700;font-size:1.15em}
.shake-band .shake-title.wiggle{animation:shake-wiggle .6s ease-in-out infinite}
.shake-band .shake-left{margin-left:auto;font-size:.9em;font-weight:700}
.shake-band .shake-sub{font-size:.88em}
.shake-band .shake-bar{height:8px;border-radius:4px;background:rgba(59,37,0,.2);overflow:hidden}
.shake-band .shake-bar i{display:block;height:100%;background:#b8431f;transition:width .15s}
.shake-band.reward{flex-direction:row;align-items:center;justify-content:center;font-size:1.3em;font-weight:700}
.shake-band.reward .shake-gem{animation:shake-pop .5s ease-out}
@keyframes shake-wiggle{0%,100%{transform:rotate(0)}25%{transform:rotate(-8deg)}75%{transform:rotate(8deg)}}
@keyframes shake-pop{0%{transform:scale(.4);opacity:0}70%{transform:scale(1.2);opacity:1}100%{transform:scale(1)}}
`

function addStyle(): void {
  if (document.getElementById('shake-band-style')) return
  const st = document.createElement('style')
  st.id = 'shake-band-style'
  st.textContent = STYLE
  document.head.append(st)
}

function localStore(): ShakeStore | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

export function browserEnv(): ShakeEnv {
  return {
    storage: localStore(),
    now: () => Date.now(),
    mono: () => performance.now(),
    hidden: () => document.hidden,
    rng: Math.random,
    motion: browserMotion(),
    vibrate: (pattern) => {
      // 안드로이드 Chrome 등. 아이폰 Safari 는 navigator.vibrate 가 없어 아무 일도 안 함 (화면을 만진 뒤에만 허용되는 브라우저도 있음)
      if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') navigator.vibrate([...pattern])
    },
  }
}

/** 안내 글 (모드별) */
export function shakeHint(mode: ShakeMode): string {
  return mode === 'shake'
    ? `폰을 ${S.SHAKE_NEED}번 흔들어요! (안 되면 띠를 ${S.SHAKE_TAP_NEED}번 눌러요)`
    : `띠를 ${S.SHAKE_TAP_NEED}번 눌러요!`
}

/** 설정 화면에 보일 상태 한 줄 (모드별) */
export function shakeStatus(mode: ShakeMode): string {
  if (mode === 'shake') return '폰을 흔들어 받아요. 띠를 눌러도 돼요.'
  if (mode === 'ask') return '처음 화면을 누를 때 움직임 권한을 물어요.'
  return '움직임을 쓸 수 없어 띠를 눌러 받아요.'
}

export class ShakeBand {
  readonly ctl: ShakeController
  readonly el: HTMLElement
  private readonly slot: HTMLElement
  private readonly timer: ReturnType<typeof setInterval>
  private readonly first = () => this.ctl.firstTouch()
  /** 숨겨지거나 다시 보이는 순간 바로 시간을 맞춤 (타이머가 멈춰 있어도 숨긴 시간을 잴 수 있게) */
  private readonly visible = () => this.ctl.step()
  private touching = false
  private drawn = ''

  constructor(slot: HTMLElement, host: ShakeHost, env: ShakeEnv = browserEnv()) {
    addStyle()
    this.slot = slot
    this.ctl = new ShakeController(host, env)
    this.el = document.createElement('div')
    this.el.className = 'shake-band'
    this.el.setAttribute('role', 'button')
    this.el.setAttribute('aria-live', 'polite')
    this.el.addEventListener('pointerdown', (e) => {
      e.preventDefault()
      this.ctl.tap()
    })
    // 아이폰: 처음 만질 때 흔들기 권한을 물음 (touchend·click 은 사용자 동작으로 쳐 줌). 물을 일이 있을 때만 듣고
    // (켜 있고 아직 안 물음), 꺼졌거나 묻기 시작하면 뗌
    this.ctl.onChange(() => {
      this.syncTouch()
      this.render()
    })
    this.syncTouch()
    this.timer = setInterval(() => this.ctl.step(), STEP_MS)
    document.addEventListener('visibilitychange', this.visible)
    this.render()
  }

  get enabled(): boolean {
    return this.ctl.enabled
  }
  setEnabled(on: boolean): void {
    this.ctl.setEnabled(on)
  }
  get canAskPermission(): boolean {
    return this.ctl.canAskPermission
  }
  requestPermission(): Promise<boolean> {
    return this.ctl.requestPermission()
  }
  get mode(): ShakeMode {
    return this.ctl.mode
  }
  onChange(cb: () => void): () => void {
    return this.ctl.onChange(cb)
  }

  dispose(): void {
    clearInterval(this.timer)
    document.removeEventListener('visibilitychange', this.visible)
    this.setTouch(false)
    this.ctl.dispose()
    this.el.remove()
  }

  private syncTouch(): void {
    this.setTouch(this.ctl.wantsFirstTouch)
  }

  private setTouch(on: boolean): void {
    if (on === this.touching) return
    this.touching = on
    const f = on ? document.addEventListener.bind(document) : document.removeEventListener.bind(document)
    f('touchend', this.first, true)
    f('click', this.first, true)
  }

  private render(): void {
    const v = this.ctl.view()
    const key = JSON.stringify(v)
    if (key === this.drawn) return
    this.drawn = key
    if (!v.show) {
      this.el.remove()
      return
    }
    if (this.el.parentElement !== this.slot) this.slot.append(this.el)
    this.el.classList.toggle('reward', v.reward !== null)
    this.el.replaceChildren()
    if (v.reward !== null) {
      const gem = document.createElement('span')
      gem.className = 'shake-gem'
      gem.textContent = `💎 +${v.reward}`
      const msg = document.createElement('span')
      msg.className = 'shake-sub'
      msg.textContent = ' 보석을 받았어요!'
      this.el.append(gem, msg)
      return
    }
    const top = document.createElement('div')
    top.className = 'shake-top'
    const title = document.createElement('span')
    title.className = 'shake-title wiggle'
    title.textContent = '📳 흔들어!'
    const left = document.createElement('span')
    left.className = 'shake-left'
    left.textContent = `${v.leftSec}초`
    top.append(title, left)
    const sub = document.createElement('div')
    sub.className = 'shake-sub'
    sub.textContent = shakeHint(v.mode)
    const bar = document.createElement('div')
    bar.className = 'shake-bar'
    const fill = document.createElement('i')
    fill.style.width = `${Math.round(v.progress * 100)}%`
    bar.append(fill)
    this.el.append(top, sub, bar)
  }
}

/** 받은 보석을 농장에 넣음 (흔들어!와 터치 보석이 같이 씀): online.count(0, n) 으로만 보냄 (판정 19, game.addGems 부르지 않음).
 * 주 기기면 바로 farm.gems, 같이 치는 기기면 우편함(press_inbox.gems) */
export function grantGems(app: App, n: number): void {
  app.online.count(0, n)
  app.online.hurryGems()
}

/** 농장 화면에 흔들어! 띠를 붙임 (app.slots.event). 보석은 grantGems 로 보냄 */
export function mountShakeBand(app: App): ShakeBand {
  return new ShakeBand(app.slots.event, {
    active: () => !app.session.viewOnly && app.session.canInput(),
    gemRate: () => app.game.rates.gem,
    sendGems: (n) => grantGems(app, n),
  })
}
