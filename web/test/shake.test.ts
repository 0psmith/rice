// "흔들어!" 시간표·구간(3시간) 한도 시험 (순수 규칙). 가짜 시계·가짜 난수·가짜 저장소만 씁니다.
import { describe, expect, it } from 'vitest'
import { DATA } from '../src/core/data'
import { ShakeSchedule, type ShakeStore, TICK_MAX_MS, gemPeriod, gemPeriodLeftMs } from '../src/core/shake'

const S = DATA.shake
const FIRST_MIN_MS = S.SHAKE_FIRST_MIN * 1000
const FIRST_MAX_MS = S.SHAKE_FIRST_MAX * 1000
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
  it('들어오고 보이는 시간 1분(처음 기다림 최소) 전엔 안 열림', () => {
    const { sch } = make(() => 0)
    expect(run(sch, FIRST_MIN_MS - 1)).toBe('idle')
    expect(sch.open()).toBe(false)
    expect(run(sch, 1)).toBe('open')
    expect(sch.open()).toBe(true)
  })

  it('처음엔 2분(처음 기다림 최대) 안에 늘 열림, 시간은 난수로 1~2분 사이', () => {
    const { sch } = make(() => 0.999999)
    expect(run(sch, FIRST_MAX_MS - 1000)).toBe('idle') // 난수가 거의 1이면 2분 가까이 기다림
    expect(run(sch, 1000)).toBe('open') // 2분 안에는 열림
    const mid = make(() => 0.5)
    expect(run(mid.sch, (FIRST_MIN_MS + FIRST_MAX_MS) / 2 - 1)).toBe('idle')
    expect(run(mid.sch, 1)).toBe('open')
  })

  it('숫자: 처음 1~2분, 간격 3~5분 (처음 기다림이 간격보다 짧음)', () => {
    expect(FIRST_MIN_MS).toBe(60_000)
    expect(FIRST_MAX_MS).toBe(120_000)
    expect(GAP_MIN_MS).toBe(180_000)
    expect(GAP_MAX_MS).toBe(300_000)
    expect(FIRST_MAX_MS).toBeLessThan(GAP_MIN_MS)
  })

  it('숨긴 시간은 tick 으로는 안 셈: 시계가 가도 tick 에 안 넘기면 그대로', () => {
    const { sch, clock } = make(() => 0)
    run(sch, FIRST_MIN_MS - 1000)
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
    expect(run(sch, FIRST_MIN_MS - 1)).toBe('idle')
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
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX)
  })

  it('닫힌 뒤 다음 이벤트는 3~5분 뒤 (난수로)', () => {
    const { sch } = make(() => 0)
    run(sch, FIRST_MIN_MS) // 열림
    run(sch, WINDOW_MS) // 닫힘
    expect(run(sch, GAP_MIN_MS - 1)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
    const hi = make(() => 0.999999)
    run(hi.sch, FIRST_MAX_MS) // 열림
    run(hi.sch, WINDOW_MS) // 닫힘
    expect(run(hi.sch, GAP_MAX_MS - 1000)).toBe('idle')
    expect(run(hi.sch, 1000)).toBe('open')
  })

  it('나눠 흘려 보내면 처음 기다림과 창을 차례로 지남 (창이 이미 지났으면 닫힘)', () => {
    const { sch } = make(() => 0)
    expect(run(sch, FIRST_MIN_MS + WINDOW_MS + 1)).toBe('idle')
    expect(sch.open()).toBe(false)
    const b = make(() => 0)
    expect(run(b.sch, FIRST_MIN_MS + WINDOW_MS - 1)).toBe('open')
  })

  it('tick 한 번은 TICK_MAX_MS 까지만 셈: 절전에서 깨어나 큰 값이 와도 창이 끝까지 보임', () => {
    const { sch } = make(() => 0)
    expect(sch.tick(FIRST_MIN_MS + WINDOW_MS + 1)).toBe('idle') // 5초만 셈
    expect(run(sch, FIRST_MIN_MS - TICK_MAX_MS - 1)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
    // 열린 뒤 한 시간짜리 tick 이 와도 5초만 줄어듦
    expect(sch.tick(3_600_000)).toBe('open')
    expect(run(sch, WINDOW_MS - TICK_MAX_MS - 1)).toBe('open')
    expect(run(sch, 1)).toBe('idle')
  })

  it('windowLeft: 열린 창의 남은 시간, 닫혀 있으면 0', () => {
    const { sch } = make(() => 0)
    expect(sch.windowLeft()).toBe(0)
    run(sch, FIRST_MIN_MS)
    expect(sch.windowLeft()).toBe(WINDOW_MS)
    run(sch, 4000)
    expect(sch.windowLeft()).toBe(WINDOW_MS - 4000)
    run(sch, WINDOW_MS)
    expect(sch.windowLeft()).toBe(0)
  })

  it('난수가 NaN 이면 가운데(0.5) 시간', () => {
    const { sch } = make(() => Number.NaN)
    const mid = (FIRST_MIN_MS + FIRST_MAX_MS) / 2
    expect(run(sch, mid - 1)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
  })

  it('한국 시간 자정을 걸친 창: 받은 순간의 날짜(새 날)에 기록되고 새 날 한도로 셈', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 30, 0) // 한국 시간 12/5 23:30
    const { sch } = make(() => 0, { clock })
    for (let i = 0; i < S.SHAKE_PERIOD_MAX - 1; i++) earn(sch, 1) // 어제 9개
    expect(sch.periodLeft()).toBe(1)
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 50) // 23:59:50 에 창이 열림
    expect(toOpen(sch)).toBe(true)
    for (let i = 0; i < S.SHAKE_NEED; i++) sch.hit()
    clock.t = Date.UTC(2026, 11, 5, 15, 0, 5) // 창이 열린 채 자정을 지남
    expect(run(sch, 5000)).toBe('open')
    expect(sch.claim(2)).toBe(2) // 어제 남은 1개가 아니라 새 날 한도로
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 2)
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
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX)
    sch.hit()
    expect(sch.progress()).toBe(1)
    expect(sch.claim(1)).toBe(1)
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 1)
    expect(sch.open()).toBe(false) // 받으면 닫힘
    expect(sch.claim(1)).toBe(0) // 두 번 받을 수 없음
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 1)
  })

  it('배율 2.0이면 2개, 1.5면 2개(반올림), 1.49면 1개, 1보다 작아도 1개', () => {
    expect(earn(make().sch, 2.0)).toBe(2)
    expect(earn(make().sch, 1.5)).toBe(2)
    expect(earn(make().sch, 1.49)).toBe(1)
    expect(earn(make().sch, 0.1)).toBe(1)
    expect(earn(make().sch, Number.NaN)).toBe(1)
    expect(earn(make().sch, 3)).toBe(3)
  })

  it('기본 보석 수는 1~2개 무작위, 배율을 곱함', () => {
    let x = 0
    const { sch } = make(() => x)
    expect(earn(sch, 1)).toBe(1) // 난수 0 -> 1개
    x = 0.4999
    expect(earn(sch, 1)).toBe(1)
    x = 0.5
    expect(earn(sch, 1)).toBe(2)
    x = 0.999999
    expect(earn(sch, 1)).toBe(2)
    expect(earn(sch, 1.5)).toBe(3) // 2 * 1.5
    expect(S.SHAKE_GEMS_MIN).toBe(1)
    expect(S.SHAKE_GEMS_MAX).toBe(2)
  })

  it('보석 수를 뽑는 난수가 NaN 이어도 1~2개', () => {
    const { sch } = make(() => Number.NaN)
    const n = earn(sch, 1)
    expect(n).toBeGreaterThanOrEqual(1)
    expect(n).toBeLessThanOrEqual(2)
  })

  it('구간 한도: 2개씩 받아도 10개를 넘지 않음 (마지막은 남은 만큼만)', () => {
    const { sch } = make(() => 0.999999) // 늘 2개
    let total = 0
    for (let i = 0; i < 5; i++) total += earn(sch, 1)
    expect(total).toBe(S.SHAKE_PERIOD_MAX)
    expect(sch.periodLeft()).toBe(0)
    const nine = make(() => 0.999999)
    for (let i = 0; i < 4; i++) earn(nine.sch, 1) // 8개
    expect(nine.sch.periodLeft()).toBe(2)
    expect(earn(nine.sch, 1.5)).toBe(2) // 2 * 1.5 = 3 이지만 남은 2개만
    expect(nine.sch.periodLeft()).toBe(0)
    const odd = make(() => 0.999999)
    for (let i = 0; i < 4; i++) earn(odd.sch, 1) // 8개
    earn(odd.sch, 0.1) // 2 * 0.1 -> 최소 1개
    expect(odd.sch.periodLeft()).toBe(1)
  })

  it('이번 구간에 9개 받은 뒤 배율 2.0이면 남은 1개만', () => {
    const { sch } = make()
    for (let i = 0; i < S.SHAKE_PERIOD_MAX - 1; i++) expect(earn(sch, 1)).toBe(1)
    expect(sch.periodLeft()).toBe(1)
    expect(earn(sch, 2.0)).toBe(1)
    expect(sch.periodLeft()).toBe(0)
  })

  it('10개를 받은 뒤엔 그 구간에는 안 열림', () => {
    const { sch } = make()
    for (let i = 0; i < S.SHAKE_PERIOD_MAX; i++) expect(earn(sch, 1)).toBe(1)
    expect(sch.periodLeft()).toBe(0)
    for (let i = 0; i < 5; i++) expect(run(sch, GAP_MAX_MS)).toBe('idle')
    expect(sch.open()).toBe(false)
    expect(sch.claim(5)).toBe(0)
  })

  it('한국 시간 자정이 지나면 다시 10개로 열림', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 0) // 한국 시간 12/5 23:59
    const { sch } = make(() => 0, { clock })
    for (let i = 0; i < S.SHAKE_PERIOD_MAX; i++) earn(sch, 1)
    expect(sch.periodLeft()).toBe(0)
    expect(run(sch, GAP_MAX_MS)).toBe('idle')
    clock.t = Date.UTC(2026, 11, 5, 15, 0, 0) // 한국 시간 12/6 00:00
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX)
    expect(toOpen(sch)).toBe(true)
    for (let i = 0; i < S.SHAKE_NEED; i++) sch.hit()
    expect(sch.claim(1)).toBe(1)
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 1)
  })

  it('3시간 구간: 한국 시간 0·3·6…21시에 바뀜', () => {
    expect(S.GEM_PERIOD_HOURS).toBe(3)
    expect(gemPeriod(Date.UTC(2026, 11, 5, 3, 0, 0))).toBe('2026-12-05T12') // 한국 시간 12:00
    expect(gemPeriod(Date.UTC(2026, 11, 5, 5, 59, 59, 999))).toBe('2026-12-05T12') // 14:59:59.999
    expect(gemPeriod(Date.UTC(2026, 11, 5, 6, 0, 0))).toBe('2026-12-05T15') // 15:00
    expect(gemPeriod(Date.UTC(2026, 11, 5, 14, 59, 59))).toBe('2026-12-05T21') // 23:59:59
    expect(gemPeriod(Date.UTC(2026, 11, 5, 15, 0, 0))).toBe('2026-12-06T00') // 다음 날 00:00
  })

  it('gemPeriodLeftMs: 구간이 끝나기까지 남은 시간', () => {
    const H = 3_600_000
    expect(gemPeriodLeftMs(Date.UTC(2026, 11, 5, 3, 0, 0))).toBe(3 * H) // 12:00 정각: 3시간
    expect(gemPeriodLeftMs(Date.UTC(2026, 11, 5, 4, 30, 0))).toBe(1.5 * H) // 13:30
    expect(gemPeriodLeftMs(Date.UTC(2026, 11, 5, 5, 59, 59, 999))).toBe(1) // 14:59:59.999
    expect(gemPeriodLeftMs(Date.UTC(2026, 11, 5, 14, 0, 0))).toBe(H) // 23:00: 자정까지 1시간
  })

  it('periodClaimed: 이번 구간에 받은 수, 구간이 바뀌면 0', () => {
    const clock = new Clock()
    const { sch } = make(() => 0.999999, { clock }) // 늘 2개
    expect(sch.periodClaimed()).toBe(0)
    earn(sch, 1)
    earn(sch, 1)
    expect(sch.periodClaimed()).toBe(4)
    expect(sch.periodClaimed() + sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX)
    clock.t = Date.UTC(2026, 11, 5, 6, 0, 0) // 다음 구간
    expect(sch.periodClaimed()).toBe(0)
  })

  it('3시간 구간이 바뀌면 같은 날에도 다시 10개로 열림 (바뀌기 전엔 그대로)', () => {
    const clock = new Clock() // 한국 시간 12:00
    const { sch } = make(() => 0, { clock })
    for (let i = 0; i < S.SHAKE_PERIOD_MAX; i++) earn(sch, 1)
    expect(sch.periodLeft()).toBe(0)
    clock.t = Date.UTC(2026, 11, 5, 5, 59, 59, 999) // 14:59:59.999 (같은 구간)
    expect(sch.periodLeft()).toBe(0)
    expect(run(sch, GAP_MAX_MS)).toBe('idle')
    clock.t = Date.UTC(2026, 11, 5, 6, 0, 0) // 15:00 (다음 구간)
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX)
    expect(earn(sch, 1)).toBe(1)
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 1)
  })

  it('한국 시간 자정 직전(UTC 14:59)엔 같은 구간', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 59)
    const { sch } = make(() => 0, { clock })
    earn(sch, 1)
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 59, 999)
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 1)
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
    expect(run(sch, FIRST_MIN_MS)).toBe('open')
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
    expect(a.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 3)
    const b = make(() => 0, { store, clock }).sch
    expect(b.periodLeft()).toBe(S.SHAKE_PERIOD_MAX - 3)
  })

  it('예전 기록(하루 한도 때의 day)은 받은 수 0부터, 남은 시간은 그대로 씀', () => {
    const store = new MemStore()
    store.setItem('ssalmeok.shake.v1', JSON.stringify({ day: '2026-12-05', claimed: 10, wait: 5000 }))
    const { sch } = make(() => 0, { store })
    expect(sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX)
    expect(run(sch, 4999)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
    expect(JSON.parse(store.getItem('ssalmeok.shake.v1')!)).toMatchObject({ period: '2026-12-05T12', claimed: 0 })
  })

  it('구간이 바뀐 뒤 불러오면 다시 10개', () => {
    const store = new MemStore()
    const clock = new Clock()
    earn(make(() => 0, { store, clock }).sch, 1)
    clock.t += S.GEM_PERIOD_HOURS * 3_600_000
    expect(make(() => 0, { store, clock }).sch.periodLeft()).toBe(S.SHAKE_PERIOD_MAX)
  })

  it('날짜가 바뀐 뒤 불러오면 다시 10개', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    earn(a, 1)
    clock.t += 24 * 3_600_000
    const b = make(() => 0, { store, clock }).sch
    expect(b.periodLeft()).toBe(S.SHAKE_PERIOD_MAX)
  })

  it('다음 이벤트까지 남은 시간도 남음: 처음 기다림보다 짧게 남았으면 새로 고쳐도 그대로 (다시 시작되지 않음)', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    run(a, FIRST_MIN_MS) // 열림
    run(a, WINDOW_MS) // 닫힘 -> 간격(3분) 시작
    run(a, GAP_MIN_MS - 10_000) // 10초 남김
    const b = make(() => 0.999999, { store, clock }).sch // 난수가 달라도 저장한 시간을 씀
    expect(run(b, 9999)).toBe('idle')
    expect(run(b, 1)).toBe('open')
  })

  it('길게 남은 시간은 새로 고치면 처음 기다림(1~2분)으로 줄어듦', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    run(a, FIRST_MIN_MS)
    run(a, WINDOW_MS) // 3분 남음
    const b = make(() => 0, { store, clock }).sch // 처음 기다림 1분
    expect(run(b, FIRST_MIN_MS - 1)).toBe('idle')
    expect(run(b, 1)).toBe('open')
    const c = make(() => 0.999999, { store, clock }).sch // 열린 채 새로 고침 -> 간격 남음 -> 처음 기다림 2분으로
    expect(run(c, FIRST_MAX_MS - 1000)).toBe('idle')
    expect(run(c, 1000)).toBe('open')
  })

  it('열려 있을 때 새로 고치면 창은 사라지고, 바로 다시 열리지도 않음 (1~2분 뒤에 다시)', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    run(a, FIRST_MIN_MS)
    expect(a.open()).toBe(true)
    const b = make(() => 0, { store, clock }).sch
    expect(b.open()).toBe(false)
    expect(run(b, 0)).toBe('idle')
    expect(run(b, FIRST_MIN_MS - 1)).toBe('idle')
    expect(run(b, 1)).toBe('open')
  })

  it('받은 직후 새로 고쳐도 바로 열리지 않음', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    earn(a, 1)
    const b = make(() => 0, { store, clock }).sch
    expect(b.open()).toBe(false)
    expect(run(b, FIRST_MIN_MS - 1)).toBe('idle')
  })

  it('저장 글이 깨졌거나 이상한 값이면 기본값으로 시작', () => {
    for (const bad of ['', '{', 'null', '[]', '{"day":5,"claimed":"x","wait":-1}', '{"day":"2026-12-05","claimed":2,"wait":1e99}']) {
      const store = new MemStore()
      store.setItem('ssalmeok.shake.v1', bad)
      const { sch } = make(() => 0, { store })
      expect(sch.periodLeft()).toBeGreaterThanOrEqual(0)
      expect(sch.periodLeft()).toBeLessThanOrEqual(S.SHAKE_PERIOD_MAX)
      // 이상한 남은 시간은 새로 뽑고, 들어온 뒤 처음 기다림(1분)이 됨
      expect(run(sch, FIRST_MIN_MS - 1)).toBe('idle')
      expect(run(sch, 1)).toBe('open')
    }
    // 받은 수가 한도를 넘게 적혀 있으면 한도로 봄 (그 구간은 안 열림)
    const store = new MemStore()
    store.setItem('ssalmeok.shake.v1', JSON.stringify({ period: '2026-12-05T12', claimed: 99999, wait: 0 }))
    expect(make(() => 0, { store }).sch.periodLeft()).toBe(0)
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
    expect(run(sch, FIRST_MIN_MS)).toBe('open')
    for (let i = 0; i < S.SHAKE_NEED; i++) sch.hit()
    expect(sch.claim(1)).toBe(1)
  })
})

describe('ShakeSchedule 숨긴 시간 (away)', () => {
  it('숨긴 시간의 절반을 기다림에서 뺌', () => {
    const { sch } = make(() => 0) // 처음 기다림 60초
    expect(S.SHAKE_AWAY_RATE).toBe(0.5)
    sch.away(40_000) // 20초만 셈 -> 40초 남음
    expect(run(sch, 39_999)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
  })

  it('숨긴 시간만으로는 열리지 않음: 아무리 길어도 열기는 tick 에서', () => {
    const { sch } = make(() => 0)
    sch.away(10 * 3_600_000)
    expect(sch.open()).toBe(false)
    expect(sch.progress()).toBe(0)
    expect(sch.windowLeft()).toBe(0)
    expect(run(sch, 0)).toBe('open') // 다음 tick 에 열림 (기다림 0)
    expect(sch.windowLeft()).toBe(WINDOW_MS)
  })

  it('간격(3~5분) 중에도 절반만 셈: 4분 숨었다 오면 2분 줄어듦', () => {
    const { sch } = make(() => 0)
    run(sch, FIRST_MIN_MS) // 열림
    run(sch, WINDOW_MS) // 닫힘, 간격 3분
    sch.away(4 * 60_000) // 2분 -> 1분 남음
    expect(run(sch, 59_999)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
  })

  it('열려 있는 동안엔 아무것도 안 바꿈 (창 시간도, 닫힌 뒤 간격도)', () => {
    const { sch } = make(() => 0)
    run(sch, FIRST_MIN_MS)
    run(sch, 4000)
    const left = sch.windowLeft()
    sch.away(600_000)
    expect(sch.open()).toBe(true)
    expect(sch.windowLeft()).toBe(left)
    run(sch, left) // 닫힘
    expect(run(sch, GAP_MIN_MS - 1)).toBe('idle') // 간격은 그대로 3분
    expect(run(sch, 1)).toBe('open')
  })

  it('음수·NaN·0 은 무시', () => {
    const { sch } = make(() => 0)
    sch.away(-1000)
    sch.away(Number.NaN)
    sch.away(0)
    expect(run(sch, FIRST_MIN_MS - 1)).toBe('idle')
    expect(run(sch, 1)).toBe('open')
  })

  it('새로 고쳐도 줄어든 시간이 남음', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).sch
    a.away(100_000) // 50초 -> 10초 남음
    const b = make(() => 0.999999, { store, clock }).sch
    expect(run(b, 9999)).toBe('idle')
    expect(run(b, 1)).toBe('open')
  })

  it('구간 한도를 다 받았으면 숨긴 시간을 채워도 안 열림', () => {
    const { sch } = make(() => 0)
    for (let i = 0; i < S.SHAKE_PERIOD_MAX; i++) earn(sch, 1)
    sch.away(10 * 3_600_000)
    expect(run(sch, 1000)).toBe('idle')
    expect(sch.open()).toBe(false)
  })
})
