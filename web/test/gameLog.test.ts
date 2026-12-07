// 플레이 기록 (net/gameLog.ts, app/gameLog.ts, 이슈 #75) 시험.
//  - 줄 만들기·검사가 파이썬 net/game_log.py 와 같은지 (정답: golden_view/game_log.json, scripts/web_view_golden.py 가 만듦)
//  - 모아 두기 (localStorage, 사용자별, 상한), 보내기 (바로·1분 뒤·5분마다, 오프라인이면 남겨 두었다가 다시, 예전 서버, 모양이 틀린 줄만 버림)
//  - 언제 남기는지: 로그인하지 않았으면·같이 치는 기기면 아무것도 없음, 주 기기면 사기·뽑기·팔기·중복 교환·서버 기록 받기가 한 줄씩
// 진짜 서버·브라우저에는 닿지 않습니다 (가짜 서버 test/fakeServer.ts 의 log_events).
import { readFileSync } from 'node:fs'
import { beforeEach, describe, expect, it } from 'vitest'
import { webLock } from '../src/app/online'
import { Session } from '../src/app/session'
import { type Farm, newFarm } from '../src/core/farm'
import { LEVEL_BOOSTS } from '../src/core/game'
import { ServerClock } from '../src/net/clock'
import {
  GAME_LOG,
  GameLogQueue,
  QUEUE_CHARS_MAX,
  type LogRow,
  fitData,
  gachaData,
  makeEvent,
  resultEntry,
  rowProblem,
  wireRow,
} from '../src/net/gameLog'
import { MemoryStorage } from '../src/net/store'
import { VERSION } from '../src/net/version'
import { FakeAuth, FakeLocks, FakePage } from './fakeAuth'
import { FakeScheduler } from './fakeScheduler'
import { FakeServer, type Row, fail } from './fakeServer'

const T0 = Date.UTC(2027, 0, 15, 8, 0, 0)
const QUEUE = 'ssalmeok:game_log'

// ---------- 파이썬과 같은지 ----------
interface Golden {
  consts: { KINDS: string[]; DATA_MAX: number }
  results: { res: unknown; out: unknown }[]
  gacha: { results: unknown[] | null; cost: unknown; out: unknown }[]
  fit: { data: unknown; out: unknown }[]
  rows: { row: unknown; problem: string | null }[]
  make: { kind: string; data: unknown; device_id: string | null; at: number; out: unknown }[]
}
const g: Golden = JSON.parse(readFileSync(new URL('./golden_view/game_log.json', import.meta.url), 'utf-8'))

describe('줄 만들기·검사 (game_log.json)', () => {
  it('숫자·종류는 game-data.json 과 같음', () => {
    expect(GAME_LOG.KINDS).toEqual(g.consts.KINDS)
    expect(GAME_LOG.DATA_MAX).toBe(g.consts.DATA_MAX)
  })
  it('뽑기 결과 한 칸 (result_entry)', () => {
    for (const c of g.results) expect(resultEntry(c.res), JSON.stringify(c.res)).toEqual(c.out)
  })
  it('뽑기 data 묶기 (gacha_data)', () => {
    for (const c of g.gacha) expect(gachaData(c.results, c.cost), JSON.stringify(c)).toEqual(c.out)
  })
  it('data 줄이기 (fit_data)', () => {
    for (const c of g.fit) expect(fitData(c.data)).toEqual(c.out)
  })
  it('줄 검사 (row_problem)', () => {
    for (const c of g.rows) expect(rowProblem(c.row), JSON.stringify(c.row).slice(0, 200)).toBe(c.problem)
  })
  it('줄 만들기 (make_event): at 은 초 단위 UTC, 반은 짝수 쪽으로 (파이썬 round)', () => {
    const cid = (g.make.find((c) => c.out !== null)?.out as Row).cid as string
    for (const c of g.make) expect(makeEvent(c.kind, c.data, c.device_id, '2.10.1', c.at, 'u1', () => cid)).toEqual(c.out)
  })
  it('JSON 으로 쓸 수 없는 값은 {error: data}', () => {
    expect(fitData({ n: Number.NaN })).toEqual({ error: 'data' })
    expect(fitData({ n: Infinity })).toEqual({ error: 'data' })
    expect(resultEntry({ kind: 'coin', amount: Number.NaN })).toBeNull()
  })
})

// ---------- 모아 두기 ----------
function row(i: number, uid = 'u1', data: Record<string, unknown> = { i }): LogRow {
  const hex = i.toString(16).padStart(12, '0')
  return { uid, cid: `00000000-0000-4000-8000-${hex}`, device_id: 'dev', app_version: VERSION, at: '2027-01-15T08:00:00+00:00', kind: 'buy', data }
}

describe('모아 두기 (GameLogQueue)', () => {
  it('저장소에 남고 다시 읽으면 그대로 (사용자별로 꺼냄, 같은 cid·틀린 줄은 뺌)', () => {
    const st = new MemoryStorage()
    const q = new GameLogQueue(st)
    expect(q.add([row(1), row(2, 'u2'), { ...row(3), cid: 'nope' }])).toBe(2)
    const raw = JSON.parse(st.getItem(QUEUE) as string)
    raw.rows.push(row(1), { junk: true })
    st.setItem(QUEUE, JSON.stringify(raw))
    const q2 = new GameLogQueue(st)
    expect(q2.rows.map((r) => r.cid)).toEqual([row(1).cid, row(2).cid])
    expect(q2.pending('u1').map((r) => r.uid)).toEqual(['u1'])
    expect(q2.countFor('u2')).toBe(1)
    q2.drop([row(1)])
    expect(new GameLogQueue(st).countFor('u1')).toBe(0)
    q2.drop([row(2)])
    expect(st.getItem(QUEUE)).toBeNull() // 다 보내면 칸을 지움
  })

  it(`줄은 ${GAME_LOG.QUEUE_MAX}개까지 (넘으면 오래된 것부터 버림)`, () => {
    const st = new MemoryStorage()
    const q = new GameLogQueue(st)
    for (let i = 0; i < GAME_LOG.QUEUE_MAX + 5; i++) q.add([row(i)])
    expect(q.length).toBe(GAME_LOG.QUEUE_MAX)
    expect(q.rows[0].cid).toBe(row(5).cid)
    expect(new GameLogQueue(st).length).toBe(GAME_LOG.QUEUE_MAX)
  })

  it('글자 수도 상한 (localStorage 를 다 쓰지 않게, 넘으면 오래된 것부터)', () => {
    const st = new MemoryStorage()
    const q = new GameLogQueue(st)
    const big = { s: '가'.repeat(1400) }
    for (let i = 0; i < 400; i++) q.add([row(i, 'u1', big)])
    const text = st.getItem(QUEUE) as string
    expect(text.length).toBeLessThanOrEqual(QUEUE_CHARS_MAX)
    expect(q.length).toBeLessThan(400)
    expect(q.rows[q.length - 1].cid).toBe(row(399).cid) // 새 줄은 남음
  })

  it('저장소에 쓰지 못해도 이 페이지에서는 메모리에 남음', () => {
    const st = new MemoryStorage()
    st.setItem = () => {
      throw new Error('QuotaExceededError')
    }
    const q = new GameLogQueue(st)
    expect(q.add([row(1)])).toBe(1)
    expect(q.length).toBe(1)
  })
})

// ---------- 언제 남기고 보내는지 ----------
interface Tab {
  s: Session
}

interface Ctx {
  sched: FakeScheduler
  srv: FakeServer
  auth: FakeAuth
  storage: MemoryStorage
  locks: FakeLocks
  tabs: Tab[]
  makeTab(): Tab
}

function setup(uid: string | null = 'u1'): Ctx {
  const sched = new FakeScheduler(T0)
  const srv = new FakeServer({ now: () => sched.now })
  srv.addUser('u1', '쌀먹왕')
  const auth = new FakeAuth(srv, uid)
  const storage = new MemoryStorage()
  const locks = new FakeLocks()
  const tabs: Tab[] = []
  let mono = 0
  const makeTab = (): Tab => {
    const tab = {} as Tab
    tab.s = new Session({
      api: auth.api(),
      auth,
      storage,
      scheduler: sched,
      clock: new ServerClock(() => sched.now),
      page: new FakePage(),
      lock: webLock(locks),
      checkNewer: async () => null,
      reload: () => {},
      onStorage: null,
      notes: null,
      gameClock: { clock: () => sched.now / 1000, mono: () => (mono += 0.25) },
      log: () => {},
    })
    tab.s.online.onAsk(async () => null)
    tabs.push(tab)
    return tab
  }
  sched.settle = async () => {
    for (const t of tabs) {
      await t.s.online.idle()
      await t.s.policy.idle()
      await t.s.playLog.idle()
    }
  }
  return { sched, srv, auth, storage, locks, tabs, makeTab }
}

async function started(t: Tab): Promise<void> {
  await t.s.start()
  await c.sched.advance(0)
}

function pcRow(total: number, farm: Farm, updatedAt: number): Row {
  return {
    user_id: 'u1',
    total,
    farm: structuredClone(farm),
    level: 1,
    app_version: VERSION,
    device_id: 'pc',
    device_name: '거실 PC',
    updated_at: new Date(updatedAt).toISOString(),
    absorbed: {},
    absorbed_gems: {},
    season: 1,
  }
}

const logs = () => c.srv.logRows('u1')
const logCalls = () => c.srv.count('rpc', 'log_events')

let c: Ctx
beforeEach(() => {
  c = setup()
})

describe('로그인하지 않았으면', () => {
  it('아무것도 모으지 않고 서버에 묻지 않음', async () => {
    c = setup(null)
    const t = c.makeTab()
    await started(t)
    t.s.game.gems = 1000
    expect(t.s.pull(1)).toBeNull() // 입력을 받지 않음
    expect(t.s.playLog.record('buy', { item: 'auto' })).toBe(false)
    await c.sched.advance(GAME_LOG.EVERY_MS * 2)
    expect(logCalls()).toBe(0)
    expect(c.storage.getItem(QUEUE)).toBeNull()
  })
})

describe('같이 치는 기기면', () => {
  it('아무것도 모으지 않음 (동작은 막히고, 직접 불러도 남기지 않음)', async () => {
    c.srv.users.get('u1')!.save = pcRow(500, { ...newFarm(), coins: 70, gems: 900 }, T0 - 10_000)
    const t = c.makeTab()
    await started(t)
    expect(t.s.online.helping).toBe(true)
    expect(t.s.pull(1)).toBeNull()
    expect(t.s.buy('slot', null)).toBe(false)
    expect(t.s.playLog.record('buy', { item: 'auto' })).toBe(false)
    await c.sched.advance(30_000) // 주 기기(PC)가 아직 켜 있음 (2분이 지나 이어 받으면 그때 받은 기록은 sync 줄로 남음: PC 와 같음)
    expect(t.s.online.helping).toBe(true)
    expect(logCalls()).toBe(0)
    expect(c.storage.getItem(QUEUE)).toBeNull()
  })
})

describe('주 기기면', () => {
  it('사기·뽑기·팔기·중복 교환을 한 줄씩 바로 보냄 (PC 와 같은 data)', async () => {
    const t = c.makeTab()
    await started(t)
    expect(t.s.online.helping).toBe(false)
    const g = t.s.game
    g.farm.coins = 1_000_000
    g.gems = 1000
    // 사기: 코인 (자동 수확), 보석 (레벨 부스터, 동물 칸)
    expect(t.s.buy('auto', null)).toBe(true)
    const lb = LEVEL_BOOSTS[0]
    expect(t.s.buy('lboost', lb.mult)).toBe(true)
    expect(t.s.buy('slot', null)).toBe(true)
    // 뽑기 1회, 10연속
    const one = t.s.pull(1)
    const ten = t.s.pull(10)
    expect(one).not.toBeNull()
    expect(ten?.length).toBe(10)
    // 팔기: 하나, 모두 (작물마다 한 줄)
    g.farm.crops.push({ id: '쌀', level: 1, stage: 0, progress: 0.0 }) // 레벨디자인 v2: 처음 작물은 데이지뿐이라 쌀을 더함
    const [a, b] = g.crops()
    for (const st of [a, b, a]) {
      st.stage = 3
      expect(typeof t.s.harvest(st.id)).toBe('number')
    }
    const names = Object.keys(g.farm.basket.crops)
    expect(names.length).toBe(2)
    const sold = t.s.sell(names[0])
    expect(sold).not.toBeNull()
    expect(t.s.sellAll()).not.toBeNull()
    // 중복 교환
    const aid = g.animals[0].id
    for (const k of Object.keys(g.farm.animals)) g.farm.animals[k] = 1 // 뽑기(난수)로 생긴 다른 중복은 지워 늘 2마리만 바꾸게
    g.farm.animals[aid] = 3
    const got = t.s.exchange()
    expect(got).toBeGreaterThan(0)
    await c.sched.advance(0)

    const rows = logs()
    expect(rows.map((r) => r.kind)).toEqual(['buy', 'buy', 'buy', 'gacha', 'gacha', 'sell', 'sell', 'exchange'])
    const dev = t.s.online.store.deviceId()
    for (const r of rows) {
      expect(Object.keys(r).sort()).toEqual(['app_version', 'at', 'cid', 'created_at', 'data', 'device_id', 'kind'])
      expect(r.device_id).toBe(dev)
      expect(r.app_version).toBe(VERSION)
      expect(r.at).toMatch(/^2027-01-15T08:00:\d\d\+00:00$/)
      expect(rowProblem(r)).toBeNull()
    }
    expect(new Set(rows.map((r) => r.cid)).size).toBe(rows.length)
    expect(rows[0].data).toEqual({ item: 'auto', id: null, price: expect.any(Number), cur: 'coin', gems: [1000, 1000], coins: [1_000_000, expect.any(Number)] })
    expect(rows[1].data).toMatchObject({ item: 'lboost', id: String(lb.mult), cur: 'gem', price: lb.gems })
    expect(rows[2].data).toMatchObject({ item: 'slot', id: '', cur: 'gem' })
    expect(rows[3].data).toMatchObject({ batch: 1, cost: g.gachaCost() })
    expect((rows[3].data as Row).results).toHaveLength(1)
    expect(rows[4].data).toMatchObject({ batch: 10, cost: g.gachaCost() * 10 })
    expect(rows[5].data).toEqual({ crop: names[0], count: 2, coins: sold, bal: [expect.any(Number), expect.any(Number)] })
    expect(rows[6].data).toMatchObject({ crop: names[1], count: 1 })
    const ex = rows[7].data as Row
    expect(ex).toMatchObject({ dups: 2, gems: got })
    expect((ex.pets as number[])[0] - (ex.pets as number[])[1]).toBe(2)
    expect(c.storage.getItem(QUEUE)).toBeNull() // 다 보냄
  })

  it('서버 기록을 받으면 sync 줄 (바뀌기 전후 요약, 새로 생긴 동물)', async () => {
    const farm = { ...newFarm(), coins: 70, gems: 9 }
    c.srv.users.get('u1')!.save = pcRow(500, farm, T0 - 10 * 60_000) // 주 기기가 꺼진 지 오래: 받기
    const t = c.makeTab()
    const aid = t.s.game.animals[0].id
    ;(c.srv.users.get('u1')!.save!.farm as Farm).animals[aid] = 2
    await started(t)
    expect(t.s.online.helping).toBe(false)
    expect(t.s.game.total).toBe(500)
    const rows = logs()
    expect(rows.map((r) => r.kind)).toEqual(['sync'])
    const d = rows[0].data as Row
    expect(d.before).toMatchObject({ total: 0, coins: 0, animals: 0, pets: 0, season: 1 })
    expect(d.after).toMatchObject({ total: 500, coins: 70, gems: 9, animals: 1, pets: 2, basket: 0, season: 1 })
    expect(d.pets_new).toEqual([aid])
    expect(d.pets_lost).toEqual([])
  })

  it('오프라인이면 이 브라우저에 두었다가 5분마다 다시 보냄 (다음에 켤 때도)', async () => {
    const t = c.makeTab()
    await started(t)
    t.s.game.farm.coins = 1_000_000
    c.srv.offline = true
    expect(t.s.buy('auto', null)).toBe(true)
    await c.sched.advance(0)
    expect(logs()).toEqual([])
    expect(new GameLogQueue(c.storage).countFor('u1')).toBe(1)
    await c.sched.advance(GAME_LOG.EVERY_MS)
    expect(new GameLogQueue(c.storage).countFor('u1')).toBe(1) // 아직 오프라인
    c.srv.offline = false
    await c.sched.advance(GAME_LOG.EVERY_MS)
    expect(logs().map((r) => r.kind)).toEqual(['buy'])
    expect(c.storage.getItem(QUEUE)).toBeNull()
  })

  it('지난 페이지에서 못 보낸 줄은 켠 지 1분 뒤 보냄 (다른 사용자의 줄은 그대로)', async () => {
    const q = new GameLogQueue(c.storage)
    q.add([row(1), row(2), row(3, 'someone')])
    const t = c.makeTab()
    await started(t)
    expect(logs()).toEqual([])
    await c.sched.advance(GAME_LOG.FIRST_MS)
    expect(logs().map((r) => r.cid)).toEqual([row(1).cid, row(2).cid])
    expect(new GameLogQueue(c.storage).rows.map((r) => r.uid)).toEqual(['someone'])
  })

  it('20줄씩 나눠 보냄', async () => {
    new GameLogQueue(c.storage).add(Array.from({ length: 45 }, (_, i) => row(i)))
    const t = c.makeTab()
    await started(t)
    await c.sched.advance(GAME_LOG.FIRST_MS)
    expect(logs()).toHaveLength(45)
    expect(logCalls()).toBe(3)
  })

  it('예전 서버(log_events 없음)면 줄은 두고 이 페이지에서는 더 묻지 않음', async () => {
    c.srv.rpcs.delete('log_events')
    const t = c.makeTab()
    await started(t)
    t.s.game.farm.coins = 1_000_000
    t.s.buy('auto', null)
    await c.sched.advance(0)
    expect(logCalls()).toBe(1)
    t.s.buy('slot', null)
    await c.sched.advance(GAME_LOG.EVERY_MS * 2)
    expect(logCalls()).toBe(1)
    expect(t.s.playLog.pending()).toBeGreaterThanOrEqual(1)
  })

  it('서버가 모양이 틀렸다고 거절하면 하나씩 다시 보내 그 줄만 버림, 하루 상한이면 남겨 둠', async () => {
    c.srv.rpcs.set('log_events', (a, uid) => {
      if ((a.p_rows as Row[]).some((r) => (r.data as Row).bad)) fail('game_log_invalid')
      const rows = c.srv.gameLog.get(uid as string) ?? []
      c.srv.gameLog.set(uid as string, [...rows, ...(a.p_rows as Row[])])
      return (a.p_rows as Row[]).length
    })
    new GameLogQueue(c.storage).add([row(1), row(2, 'u1', { bad: true }), row(3)])
    const t = c.makeTab()
    await started(t)
    await c.sched.advance(GAME_LOG.FIRST_MS)
    expect(logs().map((r) => r.cid)).toEqual([row(1).cid, row(3).cid])
    expect(t.s.playLog.pending()).toBe(0)

    c.srv.rpcs.set('log_events', () => fail('game_log_limit'))
    new GameLogQueue(c.storage).add([row(9)])
    t.s.playLog.reload()
    await c.sched.advance(GAME_LOG.EVERY_MS)
    expect(t.s.playLog.pending()).toBe(1)
  })

  it('같은 줄을 다시 보내도 서버에는 한 번만 (cid)', async () => {
    const t = c.makeTab()
    await started(t)
    await c.srv.api('u1').rpc('log_events', { p_rows: [wireRow(row(1))] })
    new GameLogQueue(c.storage).add([row(1), row(2)])
    t.s.playLog.reload()
    t.s.playLog.flush()
    await c.sched.advance(0)
    expect(logs().map((r) => r.cid)).toEqual([row(1).cid, row(2).cid])
    expect(t.s.playLog.pending()).toBe(0)
  })
})
