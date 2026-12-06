// 정책·펫·콘텐츠·배율 확인 시간표 시험 (파이썬 ui/pet_sync.py 의 PetSync, tests/test_pet_sync.py 의 정책 확인 사례).
// 진짜 서버·시계는 쓰지 않습니다 (가짜 서버 FakeServer, 가짜 시간표 FakeScheduler).
import { beforeEach, describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables, bundled, type SkinData } from '../src/core/content'
import { DATA } from '../src/core/data'
import { newFarm } from '../src/core/farm'
import { Game } from '../src/core/game'
import { type PolicyHead } from '../src/net/policy'
import { ServerClock } from '../src/net/clock'
import { MemoryStorage } from '../src/net/store'
import { PolicySync, type PolicyListener } from '../src/app/policySync'
import { FakeLive } from './fakeLive'
import { FakeScheduler } from './fakeScheduler'
import { FakeServer } from './fakeServer'

const T0 = Date.UTC(2027, 0, 15, 8, 0, 0)
const MIN = 60_000
const { POLICY_CHECK_MS, POLICY_SEEN_MS, DUE_MAX_MS, POLICY_LIVE_MS, POLICY_BELL_SPREAD_MS } = DATA.policy

function skinData(name = '네온', price = 500): SkinData {
  const g = bundled('skin')[0].data as SkinData
  return { ...g, name, price, colors: { ...g.colors } }
}
const SKIN_FILES = { normal: { path: 'skin/neon/normal.png', sha: 'a'.repeat(16) }, mini: { path: 'skin/neon/mini.png', sha: 'b'.repeat(16) } }

class Listener implements PolicyListener {
  loggedIn = true
  seasons: number[] = []
  versions: string[] = []
  reports: number[] = []
  constructor(private readonly srv: FakeServer) {}
  async reportPolicy(version: number): Promise<PolicyHead | null> {
    if (!this.loggedIn) return null
    this.reports.push(version)
    const r = (await this.srv.api('u1').rpc('policy_seen', { p_version: version, p_app_version: '2.8.0' })) as { version: number; now: string }
    return { version: r.version, now: Date.parse(r.now) }
  }
  seasonSeen(id: number): void {
    this.seasons.push(id)
  }
  newVersion(v: string): void {
    this.versions.push(v)
  }
}

interface Ctx {
  sched: FakeScheduler
  srv: FakeServer
  clock: ServerClock
  storage: MemoryStorage
  tables: ContentTables
  game: Game
  listener: Listener
  newer: { v: string | null; calls: number }
  make(live?: FakeLive): PolicySync
  ps: PolicySync
}

function setup(): Ctx {
  const sched = new FakeScheduler(T0)
  const srv = new FakeServer({ now: () => sched.now })
  srv.addUser('u1', '쌀먹왕')
  const clock = new ServerClock(() => sched.now)
  const storage = new MemoryStorage()
  const tables = new ContentTables()
  const game = new Game(newFarm(), { tables, animals: builtinAnimals(), clock: () => sched.now / 1000 })
  const listener = new Listener(srv)
  const newer = { v: null as string | null, calls: 0 }
  const make = (live?: FakeLive) =>
    new PolicySync({
      live: live ?? null,
      rng: () => 1,
      api: srv.api(),
      tables,
      game: () => game,
      scheduler: sched,
      clock,
      storage,
      online: listener,
      checkNewer: async () => {
        newer.calls++
        return newer.v
      },
      log: () => {},
    })
  const ps = make()
  sched.settle = () => ps.idle()
  return { sched, srv, clock, storage, tables, game, listener, newer, make, ps }
}

let c: Ctx
beforeEach(() => {
  c = setup()
})

describe('켤 때와 1분 확인', () => {
  it('켜면 전체를 받아 배율·펫·콘텐츠를 넣고, 그 번호를 서버에 알림', async () => {
    c.srv.rates = { exp: 2, grow: 1, coin: 1, gem: 3 }
    c.srv.putPet('dragon', { name: '용' })
    c.srv.putContent('skin', 'neon', skinData(), SKIN_FILES)
    const kinds: string[] = []
    c.ps.onChange((k) => kinds.push(...k))
    c.ps.start()
    await c.ps.idle()
    expect(c.game.rates.exp).toBe(2)
    expect(c.game.rates.gem).toBe(3)
    expect(c.game.animals.some((a) => a.id === 'dragon')).toBe(true)
    expect(c.tables.get('skin', 'neon')).toMatchObject({ server: true })
    expect(c.ps.version).toBe(c.srv.policyVersion)
    expect(c.listener.reports).toEqual([c.srv.policyVersion])
    expect(c.listener.seasons).toEqual([1])
    expect(kinds).toEqual(expect.arrayContaining(['rates', 'animals', 'content']))
  })

  it('정책 번호가 그대로면 1분마다 번호만 묻고 다시 받지 않음', async () => {
    c.ps.start()
    await c.ps.idle()
    const full = c.srv.count('rpc', 'game_policy')
    const pets = c.srv.count('select', 'pets')
    expect(full).toBe(1)
    await c.sched.advance(3 * POLICY_CHECK_MS)
    expect(c.srv.count('rpc', 'policy_head')).toBe(3)
    expect(c.srv.count('rpc', 'game_policy')).toBe(full)
    expect(c.srv.count('select', 'pets')).toBe(pets)
  })

  it('번호가 바뀌면 다음 1분 확인에서 전체를 다시 받음', async () => {
    c.ps.start()
    await c.ps.idle()
    c.srv.putPet('dragon') // 번호가 오름
    await c.sched.advance(POLICY_CHECK_MS)
    expect(c.srv.count('rpc', 'game_policy')).toBe(2)
    expect(c.game.animals.some((a) => a.id === 'dragon')).toBe(true)
    expect(c.ps.version).toBe(c.srv.policyVersion)
  })

  it('1분 확인 때 새 웹 버전도 확인해 알려 줌', async () => {
    c.ps.start()
    await c.ps.idle()
    const before = c.newer.calls
    c.newer.v = '9.9.9'
    await c.sched.advance(POLICY_CHECK_MS)
    expect(c.newer.calls).toBeGreaterThan(before)
    expect(c.listener.versions).toEqual(['9.9.9'])
    expect(c.ps.newVersion).toBe('9.9.9')
  })

  it('오프라인이면 받아 둔 값 그대로, 다시 닿으면 받음', async () => {
    c.srv.offline = true
    c.ps.start()
    await c.ps.idle()
    expect(c.ps.version).toBeNull()
    expect(c.ps.status).toBe('서버에 연결하지 못했어요')
    c.srv.offline = false
    c.srv.rates = { exp: 2, grow: 1, coin: 1, gem: 1 }
    await c.sched.advance(POLICY_CHECK_MS) // 번호를 모르므로(null) 번호가 달라 전체
    expect(c.game.rates.exp).toBe(2)
    expect(c.ps.version).toBe(c.srv.policyVersion)
  })
})

describe('예약 적용', () => {
  it('예약 시각에 서버를 부르지 않고 배율이 바뀜', async () => {
    const at = T0 + 10 * MIN + 500
    c.srv.rateSchedule.push({ rates: { exp: 3 }, at })
    c.ps.start()
    await c.ps.idle()
    expect(c.game.rates.exp).toBe(1)
    expect(c.ps.dueAt).toBe(at)
    // 1분 확인은 끄고 (번호만 묻는 것도 서버 부름) 예약 타이머만 보려고 서버를 끊음: 그래도 바뀜
    c.srv.offline = true
    const calls = c.srv.requests.length
    await c.sched.advance(10 * MIN)
    expect(c.game.rates.exp).toBe(1) // 아직 (500ms 남음)
    await c.sched.advance(1000)
    expect(c.game.rates.exp).toBe(3)
    // 그 사이 서버를 부른 것은 1분 확인(policy_head)과 5분 알리기(policy_seen)뿐
    expect(c.srv.requests.slice(calls).every((r) => r.name === 'policy_head' || r.name === 'policy_seen')).toBe(true)
  })

  it('예약이 멀면 최대 1시간마다 다시 계산', async () => {
    const at = T0 + 3 * DUE_MAX_MS
    c.srv.rateSchedule.push({ rates: { exp: 4 }, at })
    c.ps.start()
    await c.ps.idle()
    expect(c.ps.dueAt).toBe(at)
    await c.sched.advance(DUE_MAX_MS + 100)
    expect(c.ps.dueAt).toBe(at) // 다시 걸림
    await c.sched.advance(2 * DUE_MAX_MS)
    expect(c.game.rates.exp).toBe(4)
  })

  it('예약된 콘텐츠도 그 시각에 나타남', async () => {
    const at = T0 + 5 * MIN
    c.srv.putContent('skin', 'later', skinData('나중 스킨'), { normal: 'skin/later/normal.png', mini: 'skin/later/mini.png' }, { at })
    c.ps.start()
    await c.ps.idle()
    expect(c.tables.get('skin', 'later')).toBeUndefined()
    c.srv.offline = true
    await c.sched.advance(5 * MIN + 100)
    expect(c.tables.get('skin', 'later')).toMatchObject({ server: true })
  })
})

describe('받았다고 알리기', () => {
  it('로그인했으면 5분마다 알리고, 서버 번호가 더 크면 바로 다시 받음', async () => {
    c.ps.start()
    await c.ps.idle()
    expect(c.listener.reports).toHaveLength(1)
    c.srv.policyVersion += 1 // head 를 거치지 않고 번호만 오름 (알리기가 먼저 알게)
    c.srv.rates = { exp: 5, grow: 1, coin: 1, gem: 1 }
    // 1분 확인보다 먼저 보이도록 head 를 막음
    c.srv.rpcs.set('policy_head', () => ({ version: c.ps.version, now: c.srv.iso() }))
    await c.sched.advance(POLICY_SEEN_MS)
    expect(c.listener.reports.length).toBeGreaterThanOrEqual(2)
    expect(c.game.rates.exp).toBe(5)
  })

  it('로그인하지 않았으면 아무것도 보내지 않음', async () => {
    c.listener.loggedIn = false
    c.ps.start()
    await c.ps.idle()
    await c.sched.advance(POLICY_SEEN_MS)
    expect(c.srv.count('rpc', 'policy_seen')).toBe(0)
  })
})

describe('예전 서버', () => {
  it('정책 함수가 없으면 game_rates 로 받고 5분마다 전체', async () => {
    c.srv.dropPolicy()
    c.srv.rates = { exp: 2, grow: 1, coin: 1, gem: 1 }
    c.ps.start()
    await c.ps.idle()
    expect(c.ps.mode).toBe('legacy')
    expect(c.game.rates.exp).toBe(2)
    expect(c.ps.version).toBeNull()
    const pets = c.srv.count('select', 'pets')
    await c.sched.advance(4 * POLICY_CHECK_MS)
    expect(c.srv.count('select', 'pets')).toBe(pets) // 5분이 안 됨
    await c.sched.advance(POLICY_CHECK_MS)
    expect(c.srv.count('select', 'pets')).toBe(pets + 1)
  })

  it('policy_head 만 없어도 예전 서버로 보고 전체를 받음', async () => {
    c.ps.start()
    await c.ps.idle()
    c.srv.rpcs.delete('policy_head')
    c.srv.rpcs.delete('game_policy')
    await c.sched.advance(POLICY_CHECK_MS)
    expect(c.ps.mode).toBe('legacy')
  })
})

describe('받아 둔 값', () => {
  it('다시 켜면 받아 둔 배율·펫·콘텐츠를 서버에 묻기 전에 씀', async () => {
    c.srv.rates = { exp: 2, grow: 1, coin: 1, gem: 1 }
    c.srv.putPet('dragon')
    c.srv.putContent('skin', 'neon', skinData(), SKIN_FILES)
    c.ps.start()
    await c.ps.idle()
    c.ps.stop()
    // 새로 켠 앱 (같은 저장소, 새 표·게임)
    const tables = new ContentTables()
    const game = new Game(newFarm(), { tables, animals: builtinAnimals(), clock: () => c.sched.now / 1000 })
    c.srv.offline = true
    const ps = new PolicySync({ api: c.srv.api(), tables, game: () => game, scheduler: c.sched, clock: new ServerClock(() => c.sched.now), storage: c.storage, log: () => {} })
    ps.applyCached()
    expect(game.rates.exp).toBe(2)
    expect(game.animals.some((a) => a.id === 'dragon')).toBe(true)
    expect(ps.animals.some((a) => a.id === 'dragon')).toBe(true)
    expect(tables.get('skin', 'neon')).toMatchObject({ server: true })
  })
})

describe('실시간 초인종 (ADR 0006)', () => {
  function liveSync(): FakeLive {
    const live = new FakeLive()
    c.ps = c.make(live)
    c.sched.settle = () => c.ps.idle()
    return live
  }

  it('로그인 없이 policy 채널에 들어가고, 알림이 오면 흔들기 뒤 번호를 물음', async () => {
    const live = liveSync()
    c.ps.start()
    await c.ps.idle()
    const ch = live.channel('policy')!
    expect(ch.spec).toMatchObject({ name: 'policy', events: ['policy'] })
    expect(ch.spec.tables ?? []).toEqual([])
    live.status('policy', 'joined')
    await c.sched.advance(POLICY_BELL_SPREAD_MS) // 들어가며 한 번 물음
    const heads = c.srv.count('rpc', 'policy_head')
    live.broadcast('policy', 'policy', { version: c.ps.version }) // 이미 다 받은 번호: 묻지 않음
    await c.sched.advance(POLICY_BELL_SPREAD_MS)
    expect(c.srv.count('rpc', 'policy_head')).toBe(heads)
    c.srv.putPet('dragon') // 번호가 오름
    live.broadcast('policy', 'policy', { version: c.srv.policyVersion })
    await c.sched.advance(POLICY_BELL_SPREAD_MS - 1)
    expect(c.srv.count('rpc', 'policy_head')).toBe(heads) // 흔들기: 아직
    await c.sched.advance(1)
    expect(c.srv.count('rpc', 'policy_head')).toBe(heads + 1)
    expect(c.game.animals.some((a) => a.id === 'dragon')).toBe(true)
    expect(c.ps.version).toBe(c.srv.policyVersion)
  })

  it('들어가 있는 동안은 10분에 한 번만 묻고, 끊기면 1분마다', async () => {
    const live = liveSync()
    c.ps.start()
    await c.ps.idle()
    live.status('policy', 'joined')
    await c.sched.advance(POLICY_BELL_SPREAD_MS)
    const heads = c.srv.count('rpc', 'policy_head')
    await c.sched.advance(5 * POLICY_CHECK_MS)
    expect(c.srv.count('rpc', 'policy_head')).toBe(heads)
    await c.sched.advance(POLICY_LIVE_MS)
    expect(c.srv.count('rpc', 'policy_head')).toBe(heads + 1)
    live.status('policy', 'off')
    await c.sched.advance(2 * POLICY_CHECK_MS)
    expect(c.srv.count('rpc', 'policy_head')).toBe(heads + 3)
  })

  it('멈추면 채널에서 나옴', async () => {
    const live = liveSync()
    c.ps.start()
    await c.ps.idle()
    c.ps.stop()
    expect(live.channel('policy')).toBeUndefined()
  })
})
