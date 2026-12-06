// 정책 번호·예약 적용 시험 (파이썬 tests/test_policy.py: 서버 시각 규칙, 답 정리, 예약 판단, 예전 서버).
// 진짜 서버에는 닿지 않습니다 (가짜 서버 FakeServer).
import { describe, expect, it } from 'vitest'
import { ApiError, NetError, apiErrorFrom, missingFunction } from '../src/net/api'
import { ServerClock } from '../src/net/clock'
import {
  GameConfigError,
  PolicyError,
  cleanHead,
  cleanNext,
  cleanPolicy,
  gamePolicy,
  gameRates,
  head,
  loadPolicy,
  nextDue,
  policySeen,
  ratesAt,
} from '../src/net/policy'
import { DEFAULT_RATES } from '../src/core/rates'
import { FakeServer } from './fakeServer'

const T0 = Date.UTC(2026, 11, 4, 5, 0, 0)
const iso = (ms: number) => new Date(ms).toISOString()
const pol = (over: Record<string, unknown> = {}) => ({
  rates: { ...DEFAULT_RATES },
  next: { rates: { ...DEFAULT_RATES, exp: 2 }, at: 1_000_000 },
  ...over,
})

function setup() {
  const t = { now: T0 }
  const srv = new FakeServer({ now: () => t.now })
  const clock = new ServerClock(() => t.now)
  return { t, srv, clock, api: srv.api() }
}

describe('예약 판단 (순수)', () => {
  it('ratesAt: 예약 시각 전에는 지금 배율, 그 시각부터 예약 배율', () => {
    const p = pol()
    expect(ratesAt(p, 999_999).exp).toBe(1)
    expect(ratesAt(p, 1_000_000).exp).toBe(2) // 그 시각부터 바뀜
    expect(ratesAt(p, 5_000_000).exp).toBe(2)
    expect(ratesAt({ rates: null, next: null }, 0)).toEqual(DEFAULT_RATES)
    expect(ratesAt(undefined, 0)).toEqual(DEFAULT_RATES)
  })

  it('ratesAt 은 받은 예약을 건드리지 않고 새 객체를 줌', () => {
    const p = pol()
    const r = ratesAt(p, 2_000_000)
    r.exp = 9
    expect(p.next.rates.exp).toBe(2)
  })

  it('nextDue: 아직 오지 않은 예약 시각만', () => {
    const p = pol()
    expect(nextDue(p, 999_999)).toBe(1_000_000)
    expect(nextDue(p, 1_000_000)).toBeNull()
    expect(nextDue({ rates: DEFAULT_RATES, next: null }, 0)).toBeNull()
    expect(nextDue(undefined, 0)).toBeNull()
  })
})

describe('답 정리', () => {
  it('head: 모양이 이상하면 PolicyError', () => {
    for (const bad of [null, 'x', { version: -1, now: iso(T0) }, { version: 3 }, { version: true, now: 1 }, { version: 1.5, now: iso(T0) }, []]) {
      expect(() => cleanHead(bad), JSON.stringify(bad)).toThrow(PolicyError)
    }
  })

  it('head: 숫자 글자·정수 소수·목록 하나·여러 시각 모양을 받음', () => {
    expect(cleanHead({ version: '4', now: iso(T0) })).toEqual({ version: 4, now: T0 })
    expect(cleanHead({ version: 4.0, now: iso(T0) })).toEqual({ version: 4, now: T0 })
    expect(cleanHead([{ version: 0, now: '2026-12-04T05:00:00Z' }])).toEqual({ version: 0, now: T0 })
    expect(cleanHead({ version: 1, now: '2026-12-04T14:00:00+09:00' }).now).toBe(T0)
  })

  it('policy: 이상한 칸은 기본값, 이상한 예약은 없음', () => {
    const p = cleanPolicy([{ version: '4', now: '2026-12-04T05:00:00Z', rates: { gacha_animal: 0.5 }, next: { rates: { exp: 2 }, at: 'nope' } }])
    expect([p.version, p.rates.gacha_animal, p.next]).toEqual([4, 0.5, null])
    expect(p.rates.exp).toBe(1)
    expect(p.now).toBe(T0)
  })

  it('policy: 예약은 배율 일곱 칸과 시각(ms)으로', () => {
    const p = cleanPolicy({ version: 1, now: iso(T0), rates: {}, next: { rates: { exp: 3 }, at: iso(T0 + 600_000) } })
    expect(p.next).toEqual({ rates: { ...DEFAULT_RATES, exp: 3 }, at: T0 + 600_000 })
    expect(cleanNext({ rates: 5, at: iso(T0) })).toBeNull()
    expect(cleanNext(null)).toBeNull()
  })

  it('policy: rates 가 없으면 PolicyError (받아 둔 값을 덮지 않게)', () => {
    expect(() => cleanPolicy({ version: 1, now: iso(T0) })).toThrow(PolicyError)
    expect(() => cleanPolicy({ version: 1, now: iso(T0), rates: 'x' })).toThrow(PolicyError)
  })
})

describe('가짜 서버에 묻기', () => {
  it('head: 번호와 시각, 서버 시계를 맞춤', async () => {
    const { srv, clock, api } = setup()
    srv.timeShift = 7200_000
    const h = await head(api, clock)
    expect(h).toEqual({ version: srv.policyVersion, now: srv.serverTime() })
    expect(clock.offset).toBe(7200_000)
    expect(srv.heads).toBe(1)
  })

  it('gamePolicy: 지금 배율, 예약, 시각', async () => {
    const { srv, clock, api } = setup()
    srv.rates = { exp: 2 }
    srv.rateSchedule = [{ rates: { ...DEFAULT_RATES, exp: 3, gacha_cost: 2 }, at: srv.serverTime() + 600_000 }]
    srv.bump()
    const p = await gamePolicy(api, clock)
    expect(p.version).toBe(srv.policyVersion)
    expect(p.rates.exp).toBe(2)
    expect(p.next).toEqual({ rates: { ...DEFAULT_RATES, exp: 3, gacha_cost: 2 }, at: srv.serverTime() + 600_000 })
    expect(ratesAt(p, srv.serverTime()).exp).toBe(2) // 예약 전
    expect(ratesAt(p, srv.serverTime() + 600_000).exp).toBe(3) // 예약 시각
    expect(ratesAt(p, srv.serverTime() + 600_000).gacha_cost).toBe(2)
    expect(nextDue(p, srv.serverTime())).toBe(srv.serverTime() + 600_000)
  })

  it('지난 예약은 서버가 지금 배율로 줌 (예약 칸 없음)', async () => {
    const { srv, api } = setup()
    srv.rateSchedule = [{ rates: { ...DEFAULT_RATES, coin: 4 }, at: srv.serverTime() - 1 }]
    const p = await gamePolicy(api)
    expect([p.rates.coin, p.next]).toEqual([4, null])
  })

  it('서버 시계가 컴퓨터 시계와 달라도 예약은 서버 시각으로 (시간 한참 뒤에 바뀜)', async () => {
    const { t, srv, clock, api } = setup()
    srv.timeShift = -3600_000 // 컴퓨터 시계가 1시간 빠름
    srv.rateSchedule = [{ rates: { ...DEFAULT_RATES, exp: 5 }, at: srv.serverTime() + 600_000 }]
    const p = await gamePolicy(api, clock)
    expect(ratesAt(p, clock.now()).exp).toBe(1)
    t.now += 599_000
    expect(ratesAt(p, clock.now()).exp).toBe(1)
    t.now += 2000
    expect(ratesAt(p, clock.now()).exp).toBe(5)
  })

  it('policySeen: 로그인한 사람만, 앱 버전은 20자까지, 서버의 지금 번호를 돌려줌', async () => {
    const { srv, clock } = setup()
    srv.addUser('u1', '쌀먹왕')
    srv.bump()
    const got = await policySeen(srv.api('u1'), srv.policyVersion, '2.8.0', clock)
    expect(got.version).toBe(srv.policyVersion)
    expect(srv.seen.get('u1')).toMatchObject({ version: srv.policyVersion, app_version: '2.8.0' })
    await policySeen(srv.api('u1'), 1, 'x'.repeat(30), clock)
    expect(srv.seen.get('u1')?.app_version).toBe('x'.repeat(20))
    await policySeen(srv.api('u1'), 1, '', clock)
    expect(srv.seen.get('u1')?.app_version).toBeNull()
    expect(srv.requests.find((r) => r.name === 'policy_seen')?.args).toEqual({ p_version: srv.policyVersion, p_app_version: '2.8.0' })
  })

  it('policySeen: 로그인하지 않으면 not_logged_in, 서버 번호보다 크면 policy_invalid', async () => {
    const { srv } = setup()
    srv.addUser('u1', '쌀먹왕')
    const e1 = await policySeen(srv.api(), 1, '2.8.0').catch((e) => e)
    expect(e1).toBeInstanceOf(ApiError)
    expect((e1 as ApiError).matches('not_logged_in')).toBe(true)
    const e2 = await policySeen(srv.api('u1'), srv.policyVersion + 5, '2.8.0').catch((e) => e)
    expect((e2 as ApiError).matches('policy_invalid')).toBe(true)
  })

  it('서버 번호가 바뀌면 head 가 다른 번호를 줌', async () => {
    const { srv, api } = setup()
    const a = await head(api)
    srv.bump()
    const b = await head(api)
    expect(b.version).toBe(a.version + 1)
  })
})

describe('예전 서버 (정책 함수가 없음)', () => {
  it('missingFunction: 404 와 PGRST202', async () => {
    const { srv, api } = setup()
    srv.dropPolicy()
    const err = await head(api).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(404)
    expect((err as ApiError).code).toBe('PGRST202')
    expect(missingFunction(err)).toBe(true)
    expect(missingFunction(apiErrorFrom(404, {}))).toBe(true)
    expect(missingFunction(apiErrorFrom(400, { code: 'PGRST202' }))).toBe(true)
    expect(missingFunction(apiErrorFrom(500, { message: 'boom' }))).toBe(false)
    expect(missingFunction(new NetError())).toBe(false)
    expect(missingFunction(new Error('x'))).toBe(false)
  })

  it('loadPolicy: 정책 함수가 없으면 game_rates 로 (번호·예약 없음)', async () => {
    const { srv, api } = setup()
    srv.dropPolicy()
    srv.rates = { exp: 2 }
    const p = await loadPolicy(api)
    expect(p.legacy).toBe(true)
    expect([p.version, p.now, p.next]).toEqual([null, null, null])
    expect(p.rates.exp).toBe(2)
    expect(srv.count('rpc', 'game_rates')).toBe(1)
    expect(ratesAt(p, 0).exp).toBe(2)
  })

  it('loadPolicy: 정책 함수가 있으면 그대로 (legacy 아님), game_rates 는 부르지 않음', async () => {
    const { srv, clock, api } = setup()
    const p = await loadPolicy(api, clock)
    expect(p.legacy).toBe(false)
    expect(p.version).toBe(srv.policyVersion)
    expect(srv.count('rpc', 'game_rates')).toBe(0)
  })

  it('loadPolicy: 정책 함수가 없는 것 말고는 오류를 그대로 (서버 오류, 닿지 않음)', async () => {
    const { srv, api } = setup()
    srv.rpcs.set('game_policy', () => {
      throw apiErrorFrom(500, { message: 'boom' })
    })
    await expect(loadPolicy(api)).rejects.toMatchObject({ status: 500 })
    srv.rpcs.delete('game_policy')
    srv.offline = true
    await expect(loadPolicy(api)).rejects.toBeInstanceOf(NetError)
  })

  it('gameRates: 이상한 답은 GameConfigError (받아 둔 배율을 1 로 덮지 않게)', async () => {
    const { srv, api } = setup()
    for (const bad of [null, 'x', [], {}, { foo: 1 }]) {
      srv.rpcs.set('game_rates', () => bad)
      await expect(gameRates(api), JSON.stringify(bad)).rejects.toBeInstanceOf(GameConfigError)
    }
    srv.rpcs.set('game_rates', () => ({ exp: 2, grow: 99 }))
    const r = await gameRates(api)
    expect([r.exp, r.grow, r.coin]).toEqual([2, 1, 1]) // 범위 밖은 기본값
  })
})
