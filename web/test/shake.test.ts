// "흔들어!" 시간표·하루 한도 시험 (순수 규칙). 가짜 시계·가짜 난수·가짜 저장소만 씁니다.
import { describe, expect, it } from 'vitest'
import { DATA } from '../src/core/data'
import { ShakeSchedule, type ShakeStore, TICK_MAX_MS } from '../src/core/shake'

const S = DATA.shake
const GAP_MIN_MS = S.SHAKE_GAP_MIN * 1000
const GAP_MAX_MS = S.SHAKE_GAP_MAX * 1000
const WINDOW_MS = S.SHAKE_WINDOW * 1000

/** localStorage 흉내 */
class MemStore implements ShakeStore {
  m = new Map<string, string>()
  getItem(k: string) {
    return this.m.get(k) ?? null
  }
  setItem(k: string, v: string) {
    this.m.set(k, v)
  }
}

/** 이 컴퓨터 시계 흉내 (ms). 기본은 한국 시간 2026-12-05 정오 */
class Clock {
  t = Date.UTC(2026, 11, 5, 3, 0, 0)
  now = () => this.t
}

function make(rng: () => number = () => 0, opts: { store?: MemStore; clock?: Clock } = {}) {
  const store = opts.store ?? new MemStore()
  const clock = opts.clock ?? new Clock()
  const sch = new ShakeSchedule(rng, store, clock.now)
  return { sch, store, clock }
}

/** 보이는 시간 ms 를 1초씩 나눠 흘려 보냄 (tick 한 번은 TICK_MAX_MS 까지만 셈). 마지막 tick 의 결과 */
function run(sch: ShakeSchedule, ms: number): 'idle' | 'open' {
  if (!(ms > 0)) return sch.tick(ms)
  let r: 'idle' | 'open' = 'idle'
  for (let left = ms; left > 0; left -= 1000) r = sch.tick(Math.min(left, 1000))
  return r
}

/** 이벤트가 열릴 때까지 보이는 시간을 흘려 보냄 (열리면 true) */
function toOpen(sch: ShakeSchedule): boolean {
  for (let ms = 0; ms <= GAP_MAX_MS; ms += 1000) if (sch.tick(1000) === 'open') return true
  return false
}

function earn(sch: ShakeSchedule, rate: number): number {
  expect(toOpen(sch)).toBe(true)
  for (let i = 0; i < S.SHAKE_NEED; i++) sch.hit()
  return sch.claim(rate)
}

describe('ShakeSchedule 시간표', () => {
  it('보이는 시간 8분(최소 간격) 전엔 안 열림', () => {
    const { sch } = make(() => 0)
    expect(run(sch, GAP_MIN_MS - 1)).toBe('idle')
    expect(sch.open()).toBe(false)
    expect(run(sch, 1)).toBe('open')
    expect(sch.open()).toBe(true)
  })

  it('12분(최대 간격) 안엔 늘 열림, 간격은 난수로 8~12분 사이', () => {
    const { sch } = make(() => 0.999999)
    expect(run(sch, GAP_MAX_MS - 1000)).toBe('idle') // 난수가 거의 1이면 12분 가까이 기다림
    expect(run(sch, 1000)).toBe('open') // 12분 안에는 열림
    const mid = make(() => 0.5)
    expect(run(mid.sch, (GAP_MIN_MS + GAP_MAX_MS) / 2 - 1)).toBe('idle')
    expect(run(mid.sch, 1)).toBe('open')
  })

  it('숨긴 시간은 안 셈: 시계가 가도 tick 에 안 넘기면 그대로', () => {
    const { sch, clock } = make(() => 0)
    run(sch, GAP_MIN_MS - 1000)
    clock.t += 3_600_000 // 화면이 숨겨진 한 시간 (tick 을 부르지 않음)
    expect(sch.open()).toBe(false)
    expect(run(sch, 0)).toBe('idle')
    expect(run(sch, 999)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
  })

  it('음수·NaN 시간은 0 으로 봄', () => {
    const { sch } = make(() => 0)
    expect(run(sch, -5000)).toBe('idle')
    expect(run(sch, Number.NaN)).toBe('idle')
    expect(run(sch, GAP_MIN_MS - 1)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
  })

  it('30초 지나면 닫히고 받아도 보석 0', () => {
    const { sch } = make(() => 0)
    expect(toOpen(sch)).toBe(true)
    expect(run(sch, WINDOW_MS - 1)).toBe('open')
    for (let i = 0; i < S.SHAKE_NEED; i++) sch.hit()
    expect(run(sch, 1)).toBe('idle')
    expect(sch.open()).toBe(false)
    expect(sch.claim(1)).toBe(0)
    expect(sch.todayLeft()).toBe(S.SHAKE_DAY_MAX)
  })

  it('닫힌 뒤 다음 이벤트는 다시 8~12분 뒤', () => {
    const { sch } = make(() => 0)
    run(sch, GAP_MIN_MS) // 열림
    run(sch, WINDOW_MS) // 닫힘
    expect(run(sch, GAP_MIN_MS - 1)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
  })

  it('나눠 흘려 보내면 간격과 창을 차례로 지남 (창이 이미 지났으면 닫힘)', () => {
    const { sch } = make(() => 0)
    expect(run(sch, GAP_MIN_MS + WINDOW_MS + 1)).toBe('idle')
    expect(sch.open()).toBe(false)
    const b = make(() => 0)
    expect(run(b.sch, GAP_MIN_MS + WINDOW_MS - 1)).toBe('open')
  })

  it('tick 한 번은 TICK_MAX_MS 까지만 셈: 절전에서 깨어나 큰 값이 와도 창이 끝까지 보임', () => {
    const { sch } = make(() => 0)
    expect(sch.tick(GAP_MIN_MS + WINDOW_MS + 1)).toBe('idle') // 5초만 셈
    expect(run(sch, GAP_MIN_MS - TICK_MAX_MS - 1)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
    // 열린 뒤 한 시간짜리 tick 이 와도 5초만 줄어듦
    expect(sch.tick(3_600_000)).toBe('open')
    expect(run(sch, WINDOW_MS - TICK_MAX_MS - 1)).toBe('open')
    expect(run(sch, 1)).toBe('idle')
  })

  it('windowLeft: 열린 창의 남은 시간, 닫혀 있으면 0', () => {
    const { sch } = make(() => 0)
    expect(sch.windowLeft()).toBe(0)
    run(sch, GAP_MIN_MS)
    expect(sch.windowLeft()).toBe(WINDOW_MS)
    run(sch, 4000)
    expect(sch.windowLeft()).toBe(WINDOW_MS - 4000)
    run(sch, WINDOW_MS)
    expect(sch.windowLeft()).toBe(0)
  })

  it('난수가 NaN 이면 가운데(0.5) 간격', () => {
    const { sch } = make(() => Number.NaN)
    const mid = (GAP_MIN_MS + GAP_MAX_MS) / 2
    expect(run(sch, mid - 1)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
  })

  it('한국 시간 자정을 걸친 창: 받은 순간의 날짜(새 날)에 기록되고 새 날 한도로 셈', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 30, 0) // 한국 시간 12/5 23:30
    const { sch } = make(() => 0, { clock })
    for (let i = 0; i < S.SHAKE_DAY_MAX - 1; i++) earn(sch, 1) // 어제 9개
    expect(sch.todayLeft()).toBe(1)
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 50) // 23:59:50 에 창이 열림
    expect(toOpen(sch)).toBe(true)
    for (let i = 0; i < S.SHAKE_NEED; i++) sch.hit()
    clock.t = Date.UTC(2026, 11, 5, 15, 0, 5) // 창이 열린 채 자정을 지남
    expect(run(sch, 5000)).toBe('open')
    expect(sch.claim(2)).toBe(2) // 어제 남은 1개가 아니라 새 날 한도로
    expect(sch.todayLeft()).toBe(S.SHAKE_DAY_MAX - 2)
  })
})

describe('ShakeSchedule 받기와 보석', () => {
  it('3번 흔들면 보석 1개 (2번이면 아직 0이고 열려 있음)', () => {
    const { sch } = make()
    toOpen(sch)
    sch.hit()
    sch.hit()
    expect(sch.progress()).toBeCloseTo(2 / S.SHAKE_NEED)
    expect(sch.claim(1)).toBe(0)
    expect(sch.open()).toBe(true)
    expect(sch.todayLeft()).toBe(S.SHAKE_DAY_MAX)
    sch.hit()
    expect(sch.progress()).toBe(1)
    expect(sch.claim(1)).toBe(1)
    expect(sch.todayLeft()).toBe(S.SHAKE_DAY_MAX - 1)
    expect(sch.open()).toBe(false) // 받으면 닫힘
    expect(sch.claim(1)).toBe(0) // 두 번 받을 수 없음
    expect(sch.todayLeft()).toBe(S.SHAKE_DAY_MAX - 1)
  })

  it('배율 2.0이면 2개, 1.5면 2개(반올림), 1.49면 1개, 1보다 작아도 1개', () => {
    expect(earn(make().sch, 2.0)).toBe(2)
    expect(earn(make().sch, 1.5)).toBe(2)
    expect(earn(make().sch, 1.49)).toBe(1)
    expect(earn(make().sch, 0.1)).toBe(1)
    expect(earn(make().sch, Number.NaN)).toBe(1)
    expect(earn(make().sch, 3)).toBe(3)
  })

  it('오늘 9개 받은 뒤 배율 2.0이면 남은 1개만', () => {
    const { sch } = make()
    for (let i = 0; i < S.SHAKE_DAY_MAX - 1; i++) expect(earn(sch, 1)).toBe(1)
    expect(sch.todayLeft()).toBe(1)
    expect(earn(sch, 2.0)).toBe(1)
    expect(sch.todayLeft()).toBe(0)
  })

  it('10개를 받은 뒤엔 그날 안 열림', () => {
    const { sch } = make()
    for (let i = 0; i < S.SHAKE_DAY_MAX; i++) expect(earn(sch, 1)).toBe(1)
    expect(sch.todayLeft()).toBe(0)
    for (let i = 0; i < 5; i++) expect(run(sch, GAP_MAX_MS)).toBe('idle')
    expect(sch.open()).toBe(false)
    expect(sch.claim(5)).toBe(0)
  })

  it('한국 시간 자정이 지나면 다시 10개로 열림', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 0) // 한국 시간 12/5 23:59
    const { sch } = make(() => 0, { clock })
    for (let i = 0; i < S.SHAKE_DAY_MAX; i++) earn(sch, 1)
    expect(sch.todayLeft()).toBe(0)
    expect(run(sch, GAP_MAX_MS)).toBe('idle')
    clock.t = Date.UTC(2026, 11, 5, 15, 0, 0) // 한국 시간 12/6 00:00
    expect(sch.todayLeft()).toBe(S.SHAKE_DAY_MAX)
    expect(toOpen(sch)).toBe(true)
    for (let i = 0; i < S.SHAKE_NEED; i++) sch.hit()
    expect(sch.claim(1)).toBe(1)
    expect(sch.todayLeft()).toBe(S.SHAKE_DAY_MAX - 1)
  })

  it('한국 시간 자정 직전(UTC 14:59)엔 같은 날', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 59)
    const { sch } = make(() => 0, { clock })
    earn(sch, 1)
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 59, 999)
    expect(sch.todayLeft()).toBe(S.SHAKE_DAY_MAX - 1)
  })

  it('누르기 5번으로도 받음 (4번이면 아직)', () => {
    const { sch } = make()
    toOpen(sch)
    for (let i = 0; i < S.SHAKE_TAP_NEED - 1; i++) sch.tap()
    expect(sch.progress()).toBeCloseTo((S.SHAKE_TAP_NEED - 1) / S.SHAKE_TAP_NEED)
    expect(sch.claim(1)).toBe(0)
    sch.tap()
    expect(sch.progress()).toBe(1)
    expect(sch.claim(2)).toBe(2)
  })

  it('이벤트가 아닐 때 hit·tap·claim 은 아무것도 안 바꿈', () => {
    const { sch } = make()
    for (let i = 0; i < 10; i++) {
      sch.hit()
      sch.tap()
    }
    expect(sch.progress()).toBe(0)
    expect(sch.claim(1)).toBe(0)
    expect(run(sch, GAP_MIN_MS)).toBe('open')
    expect(sch.progress()).toBe(0) // 앞의 흔들기는 이번 이벤트에 안 셈
  })

  it('흔들기와 누르기는 섞어 세지 않음', () => {
    const { sch } = make()
    toOpen(sch)
    sch.hit()
    sch.hit()
    sch.tap()
    sch.tap()
    sch.tap()
    sch.tap()
    expect(sch.claim(1)).toBe(0)
  })

  it('진행은 열 때마다 0부터 다시', () => {
    const { sch } = make()
    toOpen(sch)
    sch.hit()
    run(sch, WINDOW_MS) // 놓침
    toOpen(sch)
    expect(sch.progress()).toBe(0)
  })
})

describe('ShakeSchedule 저장 (새로 고침)', () => {
  it('오늘 받은 수는 새로 고쳐도 남음', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    earn(a, 2)
    earn(a, 1)
    expect(a.todayLeft()).toBe(S.SHAKE_DAY_MAX - 3)
    const b = make(() => 0, { store, clock }).sch
    expect(b.todayLeft()).toBe(S.SHAKE_DAY_MAX - 3)
  })

  it('날짜가 바뀐 뒤 불러오면 다시 10개', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    earn(a, 1)
    clock.t += 24 * 3_600_000
    const b = make(() => 0, { store, clock }).sch
    expect(b.todayLeft()).toBe(S.SHAKE_DAY_MAX)
  })

  it('다음 이벤트까지 남은 시간도 남음: 새로 고쳐도 8분이 다시 시작되지 않음', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    run(a, GAP_MIN_MS - 60_000) // 1분 남김
    const b = make(() => 0.999999, { store, clock }).sch // 난수가 달라도 저장한 시간을 씀
    expect(run(b, 59_999)).toBe('idle')
    expect(run(b, 1)).toBe('open')
  })

  it('열려 있을 때 새로 고치면 창은 사라지고, 바로 다시 열리지도 않음', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    run(a, GAP_MIN_MS)
    expect(a.open()).toBe(true)
    const b = make(() => 0, { store, clock }).sch
    expect(b.open()).toBe(false)
    expect(run(b, 0)).toBe('idle')
    expect(run(b, GAP_MIN_MS - 1)).toBe('idle')
    expect(run(b, 1)).toBe('open')
  })

  it('받은 직후 새로 고쳐도 바로 열리지 않음', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    earn(a, 1)
    const b = make(() => 0, { store, clock }).sch
    expect(run(b, GAP_MIN_MS - 1)).toBe('idle')
  })

  it('저장 글이 깨졌거나 이상한 값이면 기본값으로 시작', () => {
    for (const bad of ['', '{', 'null', '[]', '{"day":5,"claimed":"x","wait":-1}', '{"day":"2026-12-05","claimed":2,"wait":1e99}']) {
      const store = new MemStore()
      store.setItem('ssalmeok.shake.v1', bad)
      const { sch } = make(() => 0, { store })
      expect(sch.todayLeft()).toBeGreaterThanOrEqual(0)
      expect(sch.todayLeft()).toBeLessThanOrEqual(S.SHAKE_DAY_MAX)
      // 이상한 남은 시간은 새 간격(8분)으로
      expect(run(sch, GAP_MIN_MS - 1)).toBe('idle')
      expect(run(sch, 1)).toBe('open')
    }
    // 받은 수가 한도를 넘게 적혀 있으면 한도로 봄 (그날은 안 열림)
    const store = new MemStore()
    store.setItem('ssalmeok.shake.v1', JSON.stringify({ day: '2026-12-05', claimed: 99999, wait: 0 }))
    expect(make(() => 0, { store }).sch.todayLeft()).toBe(0)
  })

  it('저장소가 쓰기를 거부해도(사생활 보호 모드 등) 동작함', () => {
    const store: ShakeStore = {
      getItem: () => null,
      setItem: () => {
        throw new Error('quota')
      },
    }
    const clock = new Clock()
    const sch = new ShakeSchedule(() => 0, store, clock.now)
    expect(run(sch, GAP_MIN_MS)).toBe('open')
    for (let i = 0; i < S.SHAKE_NEED; i++) sch.hit()
    expect(sch.claim(1)).toBe(1)
  })
})
