// 터치 보석 규칙 시험 (순수 규칙): 가짜 시계·가짜 난수·가짜 저장소만 씁니다.
import { describe, expect, it } from 'vitest'
import { DATA } from '../src/core/data'
import type { ShakeStore } from '../src/core/shake'
import { TAP_GEM_STORE_KEY, TapGems } from '../src/core/tapGems'

const S = DATA.shake

class MemStore implements ShakeStore {
  m = new Map<string, string>()
  getItem(k: string) {
    return this.m.get(k) ?? null
  }
  setItem(k: string, v: string) {
    this.m.set(k, v)
  }
}

class Clock {
  t = Date.UTC(2026, 11, 5, 3, 0, 0) // 한국 시간 2026-12-05 정오
  now = () => this.t
}

function make(rng: () => number = () => 0, opts: { store?: MemStore; clock?: Clock } = {}) {
  const store = opts.store ?? new MemStore()
  const clock = opts.clock ?? new Clock()
  return { tg: new TapGems(rng, store, clock.now), store, clock }
}

/** 터치를 한 번씩 n번 */
function tapN(tg: TapGems, n: number): number {
  let gems = 0
  for (let i = 0; i < n; i++) gems += tg.add(1)
  return gems
}

describe('TapGems 숫자', () => {
  it('50~150번, 3시간에 30개 (흔들기 10개와 따로)', () => {
    expect(S.TAP_GEM_MIN).toBe(50)
    expect(S.TAP_GEM_MAX).toBe(150)
    expect(S.TAP_GEM_PERIOD_MAX).toBe(30)
    expect(S.GEM_PERIOD_HOURS).toBe(3)
    expect(S.TAP_GEM_PERIOD_MAX).not.toBe(S.SHAKE_PERIOD_MAX)
  })
})

describe('TapGems 횟수', () => {
  it('난수 0이면 50번째 터치에 1개, 49번째까지는 0', () => {
    const { tg } = make(() => 0)
    expect(tg.target()).toBe(S.TAP_GEM_MIN)
    expect(tapN(tg, S.TAP_GEM_MIN - 1)).toBe(0)
    expect(tg.progress()).toBe(S.TAP_GEM_MIN - 1)
    expect(tg.add(1)).toBe(1)
    expect(tg.progress()).toBe(0)
  })

  it('난수가 1에 가까우면 150번째 터치에 1개 (양 끝 포함)', () => {
    const { tg } = make(() => 0.999999)
    expect(tg.target()).toBe(S.TAP_GEM_MAX)
    expect(tapN(tg, S.TAP_GEM_MAX - 1)).toBe(0)
    expect(tg.add(1)).toBe(1)
  })

  it('채울 횟수는 늘 50~150 사이 정수, 받을 때마다 새로 뽑음', () => {
    let i = 0
    const seq = [0, 0.5, 0.999999, 0.25]
    const { tg } = make(() => seq[i++ % seq.length]!)
    const seen: number[] = [tg.target()]
    for (let k = 0; k < 3; k++) {
      expect(tapN(tg, tg.target())).toBe(1)
      seen.push(tg.target())
    }
    for (const n of seen) {
      expect(Number.isInteger(n)).toBe(true)
      expect(n).toBeGreaterThanOrEqual(S.TAP_GEM_MIN)
      expect(n).toBeLessThanOrEqual(S.TAP_GEM_MAX)
    }
    expect(new Set(seen).size).toBeGreaterThan(1)
  })

  it('난수가 NaN 이면 가운데 값', () => {
    const { tg } = make(() => Number.NaN)
    expect(tg.target()).toBe(S.TAP_GEM_MIN + Math.floor((S.TAP_GEM_MAX - S.TAP_GEM_MIN + 1) / 2))
  })

  it('한 번에 여러 번(n)을 넘기면 채울 횟수마다 1개씩', () => {
    const { tg } = make(() => 0) // 늘 50
    expect(tg.add(49)).toBe(0)
    expect(tg.add(1 + 50 + 50 + 3)).toBe(3)
    expect(tg.progress()).toBe(3)
  })

  it('0·음수·NaN 은 무시', () => {
    const { tg } = make(() => 0)
    expect(tg.add(0)).toBe(0)
    expect(tg.add(-5)).toBe(0)
    expect(tg.add(Number.NaN)).toBe(0)
    expect(tg.progress()).toBe(0)
  })

  it('보석은 늘 1개씩 (배율 없음)', () => {
    const { tg } = make(() => 0)
    for (let i = 0; i < 5; i++) expect(tapN(tg, S.TAP_GEM_MIN)).toBe(1)
  })
})

describe('TapGems 구간(3시간) 한도', () => {
  it('한 구간에 30개까지만 받고, 그 뒤엔 터치를 쌓지도 않음', () => {
    const { tg } = make(() => 0)
    let total = 0
    for (let i = 0; i < S.TAP_GEM_PERIOD_MAX + 5; i++) total += tapN(tg, S.TAP_GEM_MIN)
    expect(total).toBe(S.TAP_GEM_PERIOD_MAX)
    expect(tg.periodLeft()).toBe(0)
    expect(tg.add(1000)).toBe(0)
    expect(tg.progress()).toBe(0)
  })

  it('한 번에 많이 넘겨도 한도를 넘지 않음', () => {
    const { tg } = make(() => 0)
    expect(tg.add(100_000)).toBe(S.TAP_GEM_PERIOD_MAX)
    expect(tg.periodLeft()).toBe(0)
  })

  it('periodClaimed: 이번 구간에 받은 수, 구간이 바뀌면 0', () => {
    const clock = new Clock()
    const { tg } = make(() => 0, { clock })
    expect(tg.periodClaimed()).toBe(0)
    tapN(tg, S.TAP_GEM_MIN * 3)
    expect(tg.periodClaimed()).toBe(3)
    expect(tg.periodClaimed() + tg.periodLeft()).toBe(S.TAP_GEM_PERIOD_MAX)
    clock.t = Date.UTC(2026, 11, 5, 6, 0, 0) // 다음 구간
    expect(tg.periodClaimed()).toBe(0)
  })

  it('3시간 구간이 바뀌면 같은 날에도 다시 30개 (바뀌기 전엔 그대로)', () => {
    const clock = new Clock() // 한국 시간 12:00
    const { tg } = make(() => 0, { clock })
    expect(tg.add(100_000)).toBe(S.TAP_GEM_PERIOD_MAX)
    clock.t = Date.UTC(2026, 11, 5, 5, 59, 59, 999) // 14:59:59.999 (같은 구간)
    expect(tg.periodLeft()).toBe(0)
    expect(tg.add(1000)).toBe(0)
    clock.t = Date.UTC(2026, 11, 5, 6, 0, 0) // 15:00 (다음 구간)
    expect(tg.periodLeft()).toBe(S.TAP_GEM_PERIOD_MAX)
    expect(tapN(tg, S.TAP_GEM_MIN)).toBe(1)
    expect(tg.add(100_000)).toBe(S.TAP_GEM_PERIOD_MAX - 1)
  })

  it('한국 시간 자정이 지나면 다시 30개', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 0) // 한국 시간 12/5 23:59
    const { tg } = make(() => 0, { clock })
    expect(tg.add(100_000)).toBe(S.TAP_GEM_PERIOD_MAX)
    expect(tg.add(S.TAP_GEM_MIN)).toBe(0)
    clock.t = Date.UTC(2026, 11, 5, 15, 0, 0) // 한국 시간 12/6 00:00
    expect(tg.periodLeft()).toBe(S.TAP_GEM_PERIOD_MAX)
    expect(tapN(tg, S.TAP_GEM_MIN)).toBe(1)
    expect(tg.periodLeft()).toBe(S.TAP_GEM_PERIOD_MAX - 1)
  })

  it('한국 시간 자정 직전(UTC 14:59:59)엔 같은 구간', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 59)
    const { tg } = make(() => 0, { clock })
    tapN(tg, S.TAP_GEM_MIN)
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 59, 999)
    expect(tg.periodLeft()).toBe(S.TAP_GEM_PERIOD_MAX - 1)
  })

  it('자정을 지나도 쌓아 둔 터치는 이어서 셈', () => {
    const clock = new Clock()
    clock.t = Date.UTC(2026, 11, 5, 14, 59, 0)
    const { tg } = make(() => 0, { clock })
    tapN(tg, 30)
    clock.t = Date.UTC(2026, 11, 5, 15, 0, 1)
    expect(tapN(tg, S.TAP_GEM_MIN - 31)).toBe(0)
    expect(tg.add(1)).toBe(1)
  })
})

describe('TapGems 저장 (새로 고침)', () => {
  it('쌓은 터치·채울 횟수·이번 구간에 받은 수가 새로 고쳐도 남음 (난수가 달라도 저장한 값을 씀)', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).tg
    expect(tapN(a, S.TAP_GEM_MIN)).toBe(1)
    tapN(a, 20)
    const b = make(() => 0.999999, { store, clock }).tg
    expect(b.periodLeft()).toBe(S.TAP_GEM_PERIOD_MAX - 1)
    expect(b.target()).toBe(S.TAP_GEM_MIN)
    expect(b.progress()).toBe(20)
    expect(tapN(b, S.TAP_GEM_MIN - 21)).toBe(0)
    expect(b.add(1)).toBe(1)
  })

  it('새로 고침을 거듭해도 터치는 처음부터 다시 세지 않음', () => {
    const store = new MemStore()
    const clock = new Clock()
    let gems = 0
    for (let i = 0; i < 10; i++) {
      const tg = make(() => 0, { store, clock }).tg
      gems += tapN(tg, 10) // 매번 10번만 치고 새로 고침
    }
    expect(gems).toBe(2) // 100번 = 50 + 50
  })

  it('예전 기록(하루 한도 때의 day)은 받은 수 0부터, 쌓은 터치·채울 횟수는 그대로', () => {
    const store = new MemStore()
    store.setItem(TAP_GEM_STORE_KEY, JSON.stringify({ day: '2026-12-05', claimed: 20, taps: 10, need: 60 }))
    const { tg } = make(() => 0, { store })
    expect(tg.periodLeft()).toBe(S.TAP_GEM_PERIOD_MAX)
    expect(tg.target()).toBe(60)
    expect(tg.progress()).toBe(10)
    expect(JSON.parse(store.getItem(TAP_GEM_STORE_KEY)!)).toMatchObject({ period: '2026-12-05T12', claimed: 0 })
  })

  it('날짜가 바뀐 뒤 불러오면 받은 수는 0, 쌓은 터치는 그대로', () => {
    const store = new MemStore()
    const clock = new Clock()
    const a = make(() => 0, { store, clock }).tg
    tapN(a, S.TAP_GEM_MIN) // 1개
    tapN(a, 7)
    clock.t += 24 * 3_600_000
    const b = make(() => 0, { store, clock }).tg
    expect(b.periodLeft()).toBe(S.TAP_GEM_PERIOD_MAX)
    expect(b.progress()).toBe(7)
  })

  it('저장 글이 깨졌거나 이상한 값이면 기본값으로 시작', () => {
    const bad = [
      '',
      '{',
      'null',
      '[]',
      '"x"',
      '{"day":5,"claimed":"x","taps":"y","need":null}',
      '{"day":"2026-12-05","claimed":2,"taps":3,"need":10}', // 채울 횟수가 범위 밖
      '{"day":"2026-12-05","claimed":2,"taps":3,"need":1e99}',
      '{"day":"2026-12-05","claimed":2,"taps":3,"need":60.5}',
      '{"day":"2026-12-05","claimed":2,"taps":-4,"need":60}',
      '{"day":"2026-12-05","claimed":2,"taps":60,"need":60}', // 쌓은 수가 채울 횟수 이상
    ]
    for (const text of bad) {
      const store = new MemStore()
      store.setItem(TAP_GEM_STORE_KEY, text)
      const { tg } = make(() => 0, { store })
      expect(tg.target()).toBeGreaterThanOrEqual(S.TAP_GEM_MIN)
      expect(tg.target()).toBeLessThanOrEqual(S.TAP_GEM_MAX)
      expect(tg.progress()).toBe(0)
      expect(tg.periodLeft()).toBeGreaterThanOrEqual(0)
      expect(tg.periodLeft()).toBeLessThanOrEqual(S.TAP_GEM_PERIOD_MAX)
      expect(tapN(tg, tg.target())).toBe(1) // 그래도 정상으로 돎
    }
  })

  it('받은 수가 한도를 넘게 적혀 있으면 한도로 봄 (그 구간은 못 받음)', () => {
    const store = new MemStore()
    store.setItem(TAP_GEM_STORE_KEY, JSON.stringify({ period: '2026-12-05T12', claimed: 99999, taps: 10, need: 60 }))
    const { tg } = make(() => 0, { store })
    expect(tg.periodLeft()).toBe(0)
    expect(tg.add(1000)).toBe(0)
  })

  it('흔들기 저장과 따로: 다른 키를 씀', () => {
    const { store } = make()
    expect(store.getItem(TAP_GEM_STORE_KEY)).not.toBeNull()
    expect(TAP_GEM_STORE_KEY).not.toBe('ssalmeok.shake.v1')
  })

  it('저장소가 쓰기를 거부해도(사생활 보호 모드 등) 동작함', () => {
    const store: ShakeStore = {
      getItem: () => null,
      setItem: () => {
        throw new Error('quota')
      },
    }
    const clock = new Clock()
    const tg = new TapGems(() => 0, store, clock.now)
    expect(tapN(tg, S.TAP_GEM_MIN)).toBe(1)
  })
})
