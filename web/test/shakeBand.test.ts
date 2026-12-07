// 흔들어! 띠의 흐름 시험 (화면 없음): 흔들기 감지(순수), 보이는 시간만 세기, 숨긴 시간 절반 셈, 뜰 때 진동, 판정 16·19, 권한·누르기 대신, 켜기/끄기 저장.
import { describe, expect, it } from 'vitest'
import { DATA } from '../src/core/data'
import { SHAKE_STORE_KEY, type ShakeStore } from '../src/core/shake'
import {
  DETECT_START,
  type DetectState,
  type MotionSample,
  type MotionSource,
  REWARD_SHOW_MS,
  SHAKE_DEBOUNCE_MS,
  SHAKE_DELTA,
  SHAKE_ON_KEY,
  ShakeController,
  VIBRATE_PATTERN,
  type ShakeHost,
  detectShake,
  shakeHint,
} from '../src/ui/shakeBand'

const S = DATA.shake
const G = 9.81

class MemStore implements ShakeStore {
  m = new Map<string, string>()
  getItem(k: string) {
    return this.m.get(k) ?? null
  }
  setItem(k: string, v: string) {
    this.m.set(k, v)
  }
}

/** 표본 목록을 차례로 넣어 센 흔들기 수 */
function countShakes(samples: MotionSample[]): number {
  let st: DetectState = DETECT_START
  let n = 0
  for (const s of samples) {
    const r = detectShake(st, s)
    st = r.state
    if (r.shake) n++
  }
  return n
}

const still = (t: number): MotionSample => ({ x: 0, y: 0, z: G, t })
const jolt = (t: number): MotionSample => ({ x: 2 * SHAKE_DELTA + G, y: 0, z: G, t })

describe('detectShake (순수)', () => {
  it('가만히 있거나 조금 흔들리면 0', () => {
    const samples = Array.from({ length: 100 }, (_, i) => ({ x: Math.sin(i) * 2, y: Math.cos(i) * 2, z: G, t: i * 16 }))
    expect(countShakes(samples)).toBe(0)
  })

  it('크기 변화가 문턱값을 넘으면 1번', () => {
    expect(countShakes([still(0), jolt(16)])).toBe(1)
  })

  it('문턱값 바로 아래는 세지 않음', () => {
    // 크기: G -> sqrt(x^2 + G^2). 변화가 SHAKE_DELTA 보다 조금 작게
    const target = G + SHAKE_DELTA - 0.01
    const x = Math.sqrt(target * target - G * G)
    expect(countShakes([still(0), { x, y: 0, z: G, t: 16 }])).toBe(0)
  })

  it('0.3초 안의 흔들림은 한 번만, 0.3초 뒤면 다시 셈', () => {
    expect(countShakes([still(0), jolt(16), still(50), jolt(100), still(150)])).toBe(1)
    expect(countShakes([still(0), jolt(16), still(16 + SHAKE_DEBOUNCE_MS - 10), jolt(16 + SHAKE_DEBOUNCE_MS)])).toBe(2)
  })

  it('세 번 흔들기 (0.4초 간격)', () => {
    const s: MotionSample[] = []
    for (let i = 0; i < 3; i++) s.push(still(i * 400), jolt(i * 400 + 16))
    expect(countShakes(s)).toBe(3)
  })

  it('값이 빠진 표본은 무시 (상태 그대로)', () => {
    const r = detectShake(DETECT_START, { x: null, y: 1, z: 2, t: 0 })
    expect(r).toEqual({ state: DETECT_START, shake: false })
    expect(countShakes([still(0), { x: Number.NaN, y: 0, z: 0, t: 10 }, jolt(20)])).toBe(1)
  })
})

/** 가짜 센서 */
class FakeMotion implements MotionSource {
  cb: ((s: MotionSample) => void) | null = null
  asked = 0
  constructor(
    readonly kind: 'ask' | 'ok' | 'none',
    public answer = true,
  ) {}
  async request() {
    this.asked++
    if (this.kind === 'none') return false
    return this.kind === 'ok' ? true : this.answer
  }
  listen(cb: (s: MotionSample) => void) {
    this.cb = cb
    return () => {
      this.cb = null
    }
  }
  emit(s: MotionSample) {
    this.cb?.(s)
  }
}

function setup(
  o: {
    kind?: 'ask' | 'ok' | 'none'
    store?: MemStore
    active?: boolean
    rate?: number
    log?: (m: string) => void
    wait?: number
    vibrate?: 'ok' | 'none' | 'throws'
  } = {},
) {
  const store = o.store ?? new MemStore()
  store.setItem(SHAKE_STORE_KEY, JSON.stringify({ period: '2026-12-05T12', claimed: 0, wait: o.wait ?? 0 })) // 기본은 다음 tick 에 바로 열림
  const motion = new FakeMotion(o.kind ?? 'ok')
  const env = {
    t: 0,
    wall: Date.UTC(2026, 11, 5, 3, 0, 0),
    hide: false,
  }
  const vibrated: (readonly number[])[] = []
  const sent: number[] = []
  const calls: string[] = []
  const host: ShakeHost & { on: boolean; rate: number } = {
    on: o.active ?? true,
    rate: o.rate ?? 1,
    active() {
      return this.on
    },
    gemRate() {
      return this.rate
    },
    sendGems(n) {
      sent.push(n)
      calls.push('send')
    },
  }
  const ctl = new ShakeController(host, {
    storage: store,
    now: () => env.wall,
    mono: () => env.t,
    hidden: () => env.hide,
    rng: () => 0,
    motion,
    log: o.log,
    vibrate:
      o.vibrate === 'none'
        ? undefined
        : (p) => {
            vibrated.push(p)
            if (o.vibrate === 'throws') throw new Error('vibrate blocked')
          },
  })
  const step = (ms: number) => {
    env.t += ms
    env.wall += ms
    ctl.step()
  }
  return { ctl, store, motion, env, host, sent, calls, step, vibrated }
}

/** 띠를 엶 (첫 step 은 시작점만 잡고, 다음 step 이 시간을 넘김) */
function openBand(x: ReturnType<typeof setup>): void {
  x.step(0)
  x.step(250)
  expect(x.ctl.view().open).toBe(true)
}

describe('ShakeController', () => {
  it('세 번 흔들면 보석을 보내고 "💎 +n" 을 잠깐 보임', () => {
    const x = setup()
    openBand(x)
    for (let i = 0; i < 3; i++) {
      x.motion.emit(still(x.env.t + i * 400))
      x.motion.emit(jolt(x.env.t + i * 400 + 16))
    }
    expect(x.sent).toEqual([1])
    const v = x.ctl.view()
    expect(v).toMatchObject({ show: true, open: false, reward: 1 })
    x.step(REWARD_SHOW_MS)
    expect(x.ctl.view().show).toBe(false)
  })

  it('누르기 5번으로도 받음, 배율 2.0 이면 2개 (game.rates.gem 을 claim 에 씀)', () => {
    const x = setup({ rate: 2 })
    openBand(x)
    for (let i = 0; i < S.SHAKE_TAP_NEED - 1; i++) expect(x.ctl.tap()).toBe(0)
    expect(x.ctl.view().progress).toBeCloseTo((S.SHAKE_TAP_NEED - 1) / S.SHAKE_TAP_NEED)
    expect(x.ctl.tap()).toBe(2)
    expect(x.sent).toEqual([2])
    expect(x.ctl.schedule.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 2) // claim 과 보내기가 같은 흐름에서
    expect(x.ctl.tap()).toBe(0) // 닫혀서 두 번 받지 않음
    expect(x.sent).toEqual([2])
  })

  it('입력을 못 받는 탭(보기 전용·로그인 전)이면 시간도 안 가고 흔들기·누르기도 안 셈 (판정 16)', () => {
    const x = setup({ active: false })
    x.step(0)
    x.step(250)
    expect(x.ctl.schedule.open()).toBe(false)
    expect(x.ctl.view().show).toBe(false)
    x.host.on = true
    openBand(x)
    x.host.on = false
    for (let i = 0; i < 10; i++) x.ctl.tap()
    expect(x.sent).toEqual([])
    expect(x.ctl.view().show).toBe(false)
  })

  it('화면이 숨겨진 동안의 시간은 안 셈 (띠가 끝까지 남음)', () => {
    const x = setup()
    openBand(x)
    const left = x.ctl.schedule.windowLeft()
    x.env.hide = true
    x.step(60_000)
    x.step(60_000)
    x.env.hide = false
    x.step(250) // 다시 보일 때 첫 step 은 시작점만
    expect(x.ctl.schedule.windowLeft()).toBe(left)
    x.step(1000)
    expect(x.ctl.schedule.windowLeft()).toBe(left - 1000)
  })

  it('숨겨진 동안엔 안 열리고, 돌아와서 기다림이 끝났으면 다음 tick 에 열림', () => {
    const x = setup({ wait: 10_000 })
    x.step(0)
    x.step(250)
    x.env.hide = true
    x.step(0) // 숨겨진 것을 처음 봄
    for (let i = 0; i < 10; i++) x.step(60_000) // 10분 숨음
    expect(x.ctl.schedule.open()).toBe(false)
    expect(x.ctl.view().show).toBe(false)
    expect(x.vibrated).toEqual([])
    x.env.hide = false
    x.step(0) // 돌아옴: 숨긴 시간(10분의 절반)을 넘김. 아직 열지 않음 (시작점만)
    expect(x.ctl.schedule.open()).toBe(false)
    x.step(250) // 다음 tick
    expect(x.ctl.schedule.open()).toBe(true)
    expect(x.ctl.view().open).toBe(true)
  })

  it('숨긴 시간은 절반만 셈: 8초 숨으면 4초 줄어듦', () => {
    const x = setup({ wait: 10_000 }) // 6초가 남게
    x.step(0)
    x.env.hide = true
    x.step(0)
    x.step(8000)
    x.env.hide = false
    x.step(0)
    x.step(5000) // 보이는 5초
    expect(x.ctl.schedule.open()).toBe(false) // 1초 남음
    x.step(1000)
    expect(x.ctl.schedule.open()).toBe(true)
  })

  it('보이는 시간과 숨긴 시간을 이중으로 세지 않음', () => {
    const x = setup({ wait: 10_000 })
    x.step(0)
    x.step(2000) // 보이는 2초 -> 8초 남음
    x.env.hide = true
    x.step(0)
    x.step(4000) // 숨긴 4초 -> 2초 줄어 6초 남음
    x.env.hide = false
    x.step(0)
    x.step(5000)
    expect(x.ctl.schedule.open()).toBe(false) // 1초 남음
    x.step(1000)
    expect(x.ctl.schedule.open()).toBe(true)
  })

  it('타이머가 멈춰 있어도(숨김 중 step 이 한 번도 안 불림) 돌아올 때 숨긴 시간을 셈', () => {
    const x = setup({ wait: 10_000 })
    x.step(0)
    x.env.hide = true
    x.step(0) // visibilitychange 가 숨겨지는 순간 한 번 부름
    x.env.t += 600_000 // 그 뒤 타이머가 멈춰 step 이 불리지 않음
    x.env.wall += 600_000
    x.env.hide = false
    x.step(0) // visibilitychange 가 돌아오는 순간 부름
    x.step(250)
    expect(x.ctl.schedule.open()).toBe(true)
  })

  it('입력을 못 받거나 꺼져 있으면 숨긴 시간을 안 셈', () => {
    const off = setup({ wait: 10_000 })
    off.step(0)
    off.env.hide = true
    off.step(0)
    off.step(100_000)
    off.ctl.setEnabled(false)
    off.env.hide = false
    off.step(0)
    off.ctl.setEnabled(true)
    off.step(0)
    off.step(250)
    expect(off.ctl.schedule.open()).toBe(false) // 10초 그대로

    const inactive = setup({ wait: 10_000 })
    inactive.step(0)
    inactive.env.hide = true
    inactive.step(0)
    inactive.step(100_000)
    inactive.host.on = false // 돌아왔을 때 보기 전용
    inactive.env.hide = false
    inactive.step(0)
    inactive.host.on = true
    inactive.step(0)
    inactive.step(250)
    expect(inactive.ctl.schedule.open()).toBe(false)
  })

  it('띠가 뜰 때 한 번 진동 (되는 기기만, 그 뒤 step 에서는 안 울림)', () => {
    const x = setup()
    expect(x.vibrated).toEqual([])
    x.step(0)
    expect(x.vibrated).toEqual([]) // 시작점만 잡음
    x.step(250)
    expect(x.ctl.view().open).toBe(true)
    expect(x.vibrated).toEqual([VIBRATE_PATTERN])
    x.step(250)
    x.step(250)
    expect(x.vibrated).toHaveLength(1)
  })

  it('진동을 쓸 수 없거나 던져도 띠는 그대로 열림', () => {
    const none = setup({ vibrate: 'none' })
    openBand(none)
    expect(none.ctl.view().open).toBe(true)
    const bad = setup({ vibrate: 'throws' })
    openBand(bad)
    expect(bad.ctl.view().open).toBe(true)
    expect(bad.vibrated).toHaveLength(1)
  })

  it('꺼져 있거나 입력을 못 받을 때는 진동하지 않음', () => {
    const off = setup()
    off.ctl.setEnabled(false)
    off.step(0)
    off.step(250)
    expect(off.vibrated).toEqual([])
    const view = setup({ active: false })
    view.step(0)
    view.step(250)
    expect(view.vibrated).toEqual([])
  })

  it('타이머가 늦게 와도 한 번에 5초까지만 셈', () => {
    const x = setup()
    openBand(x)
    const left = x.ctl.schedule.windowLeft()
    x.step(3_600_000)
    expect(x.ctl.schedule.windowLeft()).toBe(left - 5000)
  })

  it('아이폰: 처음엔 "ask", 첫 터치에 묻고 허락이면 센서를 들음', async () => {
    const x = setup({ kind: 'ask' })
    expect(x.ctl.mode).toBe('ask')
    expect(x.motion.cb).toBe(null)
    x.ctl.firstTouch()
    await Promise.resolve()
    await Promise.resolve()
    expect(x.motion.asked).toBe(1)
    expect(x.motion.cb).not.toBe(null)
    expect(x.ctl.mode).toBe('tap') // 값이 들어오기 전
    x.motion.emit(still(0))
    expect(x.ctl.mode).toBe('shake')
    x.ctl.firstTouch() // 다시 묻지 않음
    expect(x.motion.asked).toBe(1)
  })

  it('아이폰: 한 번 누름에 touchend·click 으로 두 번 불러도 한 번만 묻고, 허락이 남음', async () => {
    const x = setup({ kind: 'ask' })
    let answer: (v: boolean) => void = () => {}
    x.motion.request = () => {
      x.motion.asked++
      return new Promise<boolean>((r) => (answer = r))
    }
    expect(x.ctl.wantsFirstTouch).toBe(true)
    x.ctl.firstTouch() // touchend
    expect(x.ctl.wantsFirstTouch).toBe(false) // 묻는 중: 문서 터치를 뗌
    x.ctl.firstTouch() // click
    const again = x.ctl.requestPermission() // 설정의 '권한 다시 묻기'가 겹쳐도 같은 요청
    expect(x.motion.asked).toBe(1)
    answer(true)
    expect(await again).toBe(true)
    expect(x.motion.cb).not.toBe(null)
    x.motion.emit(still(0))
    expect(x.ctl.mode).toBe('shake')
    expect(x.ctl.wantsFirstTouch).toBe(false)
  })

  it('요청이 던지면 거절로 봄', async () => {
    const x = setup({ kind: 'ask' })
    x.motion.request = () => Promise.reject(new Error('NotAllowedError'))
    expect(await x.ctl.requestPermission()).toBe(false)
    expect(x.ctl.mode).toBe('tap')
  })

  it('꺼 둔 동안은 처음 터치에 묻지 않음 (문서 터치도 듣지 않음)', () => {
    const x = setup({ kind: 'ask' })
    x.ctl.setEnabled(false)
    expect(x.ctl.wantsFirstTouch).toBe(false)
    x.ctl.firstTouch()
    expect(x.motion.asked).toBe(0)
    x.ctl.setEnabled(true)
    expect(x.ctl.wantsFirstTouch).toBe(true)
  })

  it('보석 보내기가 던져도 띠는 그대로 (기록만 남김)', () => {
    const logs: string[] = []
    const x = setup({ log: (m) => logs.push(m) })
    x.host.sendGems = () => {
      throw new Error('boom')
    }
    openBand(x)
    for (let i = 0; i < S.SHAKE_TAP_NEED - 1; i++) x.ctl.tap()
    expect(x.ctl.tap()).toBe(1)
    expect(logs).toHaveLength(1)
    expect(logs[0]).toContain('boom')
    expect(x.ctl.view().reward).toBe(1)
  })

  it('아이폰에서 거절하면 누르기로 대신, "권한 다시 묻기"로 다시 물을 수 있음', async () => {
    const x = setup({ kind: 'ask' })
    x.motion.answer = false
    expect(await x.ctl.requestPermission()).toBe(false)
    expect(x.ctl.mode).toBe('tap')
    expect(x.motion.cb).toBe(null)
    expect(x.ctl.canAskPermission).toBe(true)
    x.motion.answer = true
    expect(await x.ctl.requestPermission()).toBe(true)
    expect(x.motion.cb).not.toBe(null)
  })

  it('센서가 없으면 누르기로', async () => {
    const x = setup({ kind: 'none' })
    expect(x.ctl.mode).toBe('tap')
    expect(x.ctl.canAskPermission).toBe(false)
    expect(await x.ctl.requestPermission()).toBe(false)
    openBand(x)
    for (let i = 0; i < S.SHAKE_TAP_NEED; i++) x.ctl.tap()
    expect(x.sent).toEqual([1])
  })

  it('끄면 띠·시간·센서가 멈추고, 켜기/끄기는 저장됨', () => {
    const store = new MemStore()
    const x = setup({ store })
    expect(x.ctl.enabled).toBe(true)
    expect(x.motion.cb).not.toBe(null)
    x.ctl.setEnabled(false)
    expect(store.getItem(SHAKE_ON_KEY)).toBe('0')
    expect(x.motion.cb).toBe(null)
    x.step(0)
    x.step(250)
    expect(x.ctl.schedule.open()).toBe(false)
    const y = setup({ store })
    expect(y.ctl.enabled).toBe(false)
    y.ctl.setEnabled(true)
    expect(store.getItem(SHAKE_ON_KEY)).toBe('1')
    openBand(y)
  })

  it('안내 글', () => {
    expect(shakeHint('shake')).toBe(`폰을 ${S.SHAKE_NEED}번 흔들어요! (안 되면 띠를 ${S.SHAKE_TAP_NEED}번 눌러요)`)
    expect(shakeHint('tap')).toBe(`띠를 ${S.SHAKE_TAP_NEED}번 눌러요!`)
    expect(shakeHint('ask')).toBe(`띠를 ${S.SHAKE_TAP_NEED}번 눌러요!`)
  })
})
