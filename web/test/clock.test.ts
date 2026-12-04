// 서버 시각 맞추기 시험 (파이썬 tests/test_policy.py 의 ServerClockTest 를 옮김). 진짜 서버에는 닿지 않습니다 (가짜 서버와 가짜 시계).
import { describe, expect, it } from 'vitest'
import { ServerClock, CLOCK } from '../src/net/clock'
import { head } from '../src/net/policy'
import { FakeServer } from './fakeServer'

/** 이 컴퓨터 시계 흉내 (ms) */
class FakeTime {
  t = Date.UTC(2026, 11, 5, 3, 0, 0)
  now = () => this.t
  advance(ms: number) {
    this.t += ms
  }
}
const iso = (ms: number) => new Date(ms).toISOString()

describe('ServerClock', () => {
  it('서버가 5분 빠르면 now() 가 5분 빠름 (왕복의 한가운데를 서버 시각으로 봄)', () => {
    const local = new FakeTime()
    const c = new ServerClock(local.now)
    expect([c.offset, c.known]).toEqual([0, false])
    expect(c.now()).toBe(local.t) // 모르면 이 컴퓨터 시계 그대로
    const sent = local.t
    const serverAtMiddle = sent + 300_000 + 1000 // 서버는 5분 빠름, 왕복 2초
    local.advance(2000)
    expect(c.observe(iso(serverAtMiddle), sent, local.t)).toBe(300_000)
    expect(c.known).toBe(true)
    expect(c.offset).toBe(300_000)
    expect(c.now()).toBe(local.t + 300_000)
    local.advance(10_000) // 시계가 가면 서버 시각도 같이
    expect(c.now()).toBe(local.t + 300_000)
  })

  it('보낸 때·받은 때를 주지 않으면 지금 (왕복 0)', () => {
    const local = new FakeTime()
    const c = new ServerClock(local.now)
    c.observe(iso(local.t - 90_000))
    expect(c.offset).toBe(-90_000)
  })

  it('now 가 없거나 읽을 수 없는 답은 무시', () => {
    const c = new ServerClock(new FakeTime().now)
    c.observe(iso(new FakeTime().t + 5000))
    const before = c.offset
    for (const bad of [null, undefined, '어제', '', true, {}]) expect(c.observe(bad), String(bad)).toBe(before)
    expect(c.offset).toBe(before)
  })

  it('Date 와 UTC 가 아닌 시간대 글자도 읽음', () => {
    const local = new FakeTime()
    const c = new ServerClock(local.now)
    c.observe(new Date(local.t + 1000))
    expect(c.offset).toBe(1000)
    c.observe(iso(local.t + 7000).replace('Z', '+00:00'))
    expect(c.offset).toBe(7000)
    c.observe('2026-12-05T12:00:03+09:00') // 한국 시각으로 쓴 03:00:03 UTC (이 시험의 이 컴퓨터 시계는 03:00:00 UTC)
    expect(c.offset).toBe(3000)
  })

  it('숫자로 주면 epoch ms (policy.ts 가 정리한 now 를 그대로 넘김)', () => {
    const local = new FakeTime()
    const c = new ServerClock(local.now)
    c.observe(local.t + 300_000)
    expect(c.offset).toBe(300_000)
    c.observe(Number.NaN)
    c.observe(Number.POSITIVE_INFINITY)
    expect(c.offset).toBe(300_000)
  })

  it('받아 둔 값은 서버 답을 받기 전에만 씀', () => {
    const local = new FakeTime()
    const c = new ServerClock(local.now)
    for (const bad of [true, '5', Number.NaN, null, Number.POSITIVE_INFINITY]) expect(c.restore(bad), String(bad)).toBe(false)
    expect(c.restore(-120_000)).toBe(true)
    expect([c.offset, c.known]).toEqual([-120_000, false])
    c.observe(iso(local.t + 30_000))
    expect(c.restore(999)).toBe(false) // 서버 답으로 맞춘 뒤에는 받아 둔 값을 쓰지 않음
    expect(c.offset).toBe(30_000)
  })

  it('전역 CLOCK 은 하나', () => {
    expect(CLOCK).toBeInstanceOf(ServerClock)
    expect(CLOCK.known).toBe(false) // 이 시험 파일은 전역 CLOCK 으로 서버를 부르지 않음
  })
})

describe('가짜 서버와 맞추기', () => {
  it('policy_head 로 서버 시계가 1시간 30분 앞서 있음을 알아 냄 (왕복 2초)', async () => {
    const local = new FakeTime()
    const srv = new FakeServer({ now: local.now })
    srv.timeShift = 5400_000
    srv.latency = 2000
    srv.tick = (ms) => local.advance(ms)
    const c = new ServerClock(local.now)
    const got = await head(srv.api(), c)
    expect(got.version).toBe(srv.policyVersion)
    expect(c.offset).toBe(5400_000) // 서버가 답을 만든 한가운데를 서버 시각으로 보므로 딱 맞음
    expect(c.now()).toBe(srv.serverTime())
  })

  it('컴퓨터 시계가 1시간 빠르면 offset 이 음수', async () => {
    const local = new FakeTime()
    const srv = new FakeServer({ now: local.now })
    srv.timeShift = -3600_000
    const c = new ServerClock(local.now)
    await head(srv.api(), c)
    expect(c.offset).toBe(-3600_000)
  })
})
