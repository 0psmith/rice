// 온라인 서비스 시험 (파이썬 ui/online.py 의 OnlineService, tests/test_online_service.py·test_multi_device.py 의 시간표 사례).
// 진짜 서버·시계·브라우저 탭은 쓰지 않습니다 (가짜 서버 FakeServer, 가짜 시간표 FakeScheduler, 가짜 잠금·페이지).
import { beforeEach, describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables } from '../src/core/content'
import { type Farm, isDict, newFarm } from '../src/core/farm'
import { Game } from '../src/core/game'
import { type Api } from '../src/net/api'
import { ServerClock } from '../src/net/clock'
import { MemoryStorage, SyncStore } from '../src/net/store'
import {
  ABSORB_IDLE_EVERY_MS,
  ABSORB_LIVE_EVERY_MS,
  LEASE_MS,
  MIRROR_EVERY_MS,
  MIRROR_LIVE_EVERY_MS,
  PUSH_EVERY_MS,
  UPLOAD_EVERY_MS,
} from '../src/net/syncRules'
import type { LiveTransport } from '../src/net/live'
import { VERSION } from '../src/net/version'
import { type AskKind, FAST_MS, Online, type TabLock, webLock } from '../src/app/online'
import { FakeLive } from './fakeLive'
import { FakeScheduler } from './fakeScheduler'
import { FakeAuth, FakeLocks, FakePage } from './fakeAuth'
import { FakeServer, MIN_VERSION_HINT, type Row, fail } from './fakeServer'

const T0 = Date.UTC(2027, 0, 15, 8, 0, 0)
const iso = (ms: number) => new Date(ms).toISOString()

// ---------- 가짜들 (로그인·페이지·잠금은 test/fakeAuth.ts) ----------
/** 동시에 몇 개의 요청이 서버로 가는지 세는 통로 (요청마다 진짜 매크로 한 바퀴 늦춤) */
function concurrency(inner: Api): { api: Api; max: () => number } {
  let cur = 0
  let max = 0
  const wrap =
    <A extends unknown[], R>(fn: (...a: A) => Promise<R>) =>
    async (...a: A): Promise<R> => {
      cur++
      max = Math.max(max, cur)
      try {
        await new Promise((r) => setTimeout(r, 1))
        return await fn(...a)
      } finally {
        cur--
      }
    }
  return {
    api: {
      rpc: wrap((n: string, a?: Record<string, unknown>) => inner.rpc(n, a)),
      select: wrap((t: string, c?: string, o?: Parameters<Api['select']>[2]) => inner.select(t, c, o)),
      update: wrap((t: string, v: Record<string, unknown>, f: Record<string, string>, o?: { returning?: boolean }) => inner.update(t, v, f, o)),
      upsert: wrap((t: string, r: Record<string, unknown> | Record<string, unknown>[], o?: { onConflict?: string; returning?: boolean }) =>
        inner.upsert(t, r, o),
      ),
    },
    max: () => max,
  }
}

// ---------- 준비 ----------
interface Tab {
  online: Online
  game: Game
  store: SyncStore
  saves: { gems: number; owed: number }[]
  asks: [AskKind, unknown][]
  answer: { conflict: string | null; blocked: string | null }
}

interface Ctx {
  sched: FakeScheduler
  srv: FakeServer
  clock: ServerClock
  storage: MemoryStorage
  auth: FakeAuth
  page: FakePage
  locks: FakeLocks
  tab: Tab
  makeTab(o?: { api?: Api; farm?: Farm; total?: number; page?: FakePage; lock?: TabLock; live?: LiveTransport }): Tab
  save(): Row | null
  writes(): number
}

function setup(): Ctx {
  const sched = new FakeScheduler(T0)
  const srv = new FakeServer({ now: () => sched.now })
  srv.addUser('u1', '쌀먹왕')
  const clock = new ServerClock(() => sched.now)
  const storage = new MemoryStorage()
  const auth = new FakeAuth(srv, 'u1')
  const page = new FakePage()
  const locks = new FakeLocks()
  const tabs: Tab[] = []
  const makeTab: Ctx['makeTab'] = (o = {}) => {
    const tables = new ContentTables()
    const game = new Game(o.farm ?? newFarm(), { total: o.total ?? 0, tables, animals: builtinAnimals(), clock: () => sched.now / 1000 })
    const store = new SyncStore(storage, { uuid: () => 'web-1', now: () => sched.now })
    const saves: Tab['saves'] = []
    const answer: Tab['answer'] = { conflict: null, blocked: null }
    const asks: Tab['asks'] = []
    const online: Online = new Online({
      api: o.api ?? auth.api(),
      auth,
      game,
      store,
      scheduler: sched,
      clock,
      page: o.page ?? page,
      lock: o.lock ?? webLock(locks),
      log: () => {},
      live: o.live ?? null,
      saveGame: () => {
        saves.push({ gems: game.gems, owed: online.engine?.appliedGems() ?? 0 })
        return store.saveRecord(game.total, game.farm)
      },
    })
    online.onAsk(async (kind, info) => {
      asks.push([kind, info])
      if (kind === 'conflict') return answer.conflict
      if (kind === 'blocked') return answer.blocked
      return null
    })
    const tab = { online, game, store, saves, asks, answer }
    tabs.push(tab)
    return tab
  }
  sched.settle = async () => {
    for (const t of tabs) await t.online.idle()
  }
  const tab = makeTab()
  return {
    sched,
    srv,
    clock,
    storage,
    auth,
    page,
    locks,
    tab,
    makeTab,
    save: () => srv.users.get('u1')?.save ?? null,
    writes: () => srv.count('update', 'saves') + srv.count('upsert', 'saves'),
  }
}

/** 다른 기기(PC)가 쓴 서버 기록 */
function pcRow(total: number, farm: Farm, updatedAt: number, extra: Row = {}): Row {
  return {
    user_id: 'u1',
    total,
    farm: structuredClone(farm),
    level: 1,
    app_version: VERSION,
    device_id: 'pc',
    device_name: '거실 PC',
    updated_at: iso(updatedAt),
    absorbed: {},
    absorbed_gems: {},
    season: 1,
    ...extra,
  }
}

async function started(t: Tab = c.tab): Promise<void> {
  await t.online.start()
  await t.online.idle()
}

function press(t: Tab, n: number): void {
  const counted = t.game.press(n, null, Array.from({ length: n }, (_, i) => c.sched.now / 1000 + i * 0.2))
  t.online.count(counted, 0)
}

/** 다른 기기(PC)가 2분 안에 쓴 기록이 서버에 있음: 웹은 같이 치는 기기가 됨 */
async function asHelper(): Promise<void> {
  c.srv.users.get('u1')!.save = pcRow(500, { ...newFarm(), coins: 70 }, c.sched.now - 10_000)
  await started()
  expect(c.tab.online.helping).toBe(true)
}

let c: Ctx
beforeEach(() => {
  c = setup()
})

describe('켤 때', () => {
  it('서버 기록이 없으면 올리고 주 기기가 됨, 기기 버전을 알림', async () => {
    await started()
    expect(c.tab.online.status).toBe('synced')
    expect(c.writes()).toBe(1)
    expect(c.save()?.device_id).toBe('web-1')
    expect(c.srv.devices).toHaveLength(1)
    expect(c.srv.devices[0][1]).toMatchObject({ p_os: 'web', p_edition: 'web' })
  })

  it('로그인하지 않았으면 서버에 아무것도 묻지 않음', async () => {
    c.auth.user = null
    await started()
    expect(c.tab.online.status).toBe('off')
    await c.sched.advance(5 * 60_000)
    expect(c.srv.requests).toHaveLength(0)
  })

  it('1시간마다 기기 버전을 다시 알림', async () => {
    await started()
    await c.sched.advance(60 * 60_000)
    expect(c.srv.devices).toHaveLength(2)
  })
})

describe('화면을 떠날 때', () => {
  it('숨김과 pagehide 가 같이 와도 한 번만 올림', async () => {
    await started()
    const before = c.writes()
    press(c.tab, 5)
    c.page.hide()
    c.page.fire('pagehide')
    await c.tab.online.idle()
    expect(c.writes()).toBe(before + 1)
    expect(c.save()?.total).toBe(c.tab.game.total)
    c.page.show()
    c.page.hide() // 바뀐 것이 없으면 올리지 않음
    await c.tab.online.idle()
    expect(c.writes()).toBe(before + 1)
  })

  it('같이 치는 기기는 숨길 때 밀린 횟수를 보냄 (올리지 않음)', async () => {
    await asHelper()
    const writes = c.writes()
    press(c.tab, 4)
    c.page.hide()
    c.page.fire('pagehide')
    await c.tab.online.idle()
    expect(c.writes()).toBe(writes)
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ presses: 4 })
    expect(c.srv.count('rpc', 'push_presses')).toBe(1) // 켤 때는 보내지 않고(다음 5초 일에서 알림), 숨길 때 한 번
  })
})

describe('화면을 떠날 때 (고친 것)', () => {
  it('pagehide 는 서버 일보다 먼저 이 브라우저에 바로 저장', async () => {
    await started()
    press(c.tab, 5)
    c.page.fire('pagehide')
    expect(c.tab.store.loadRecord()?.total).toBe(c.tab.game.total) // 기다리지 않고
    await c.tab.online.idle()
  })

  it('떠날 때 올리기가 같이 치기로 끝나는 판단 뒤에 섰으면 올리지 않고 밀린 몫을 보냄', async () => {
    await started()
    press(c.tab, 3) // 주 기기로 친 것 (기록에 있고, 다른 기기로 넘길 때 보낼 몫)
    c.srv.users.get('u1')!.save = pcRow(900, { ...newFarm(), coins: 70 }, c.sched.now) // PC 가 이어 받음
    const writes = c.writes()
    c.tab.online.beginSync() // 판단 (같이 치기로 끝남)
    void c.tab.online.flush() // 그 뒤에 섬 (부를 때는 아직 주 기기)
    await c.tab.online.idle()
    expect(c.tab.online.helping).toBe(true)
    expect(c.writes()).toBe(writes) // 같이 치는 기기로 올리지 않음
    expect(c.save()?.device_id).toBe('pc')
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ presses: 3 }) // 차례가 왔을 때 역할대로 보냄
  })
})

describe('고른 답 잃지 않기', () => {
  it('일이 있는 동안 고른 충돌 답은 미뤘다가 함', async () => {
    c.srv.users.get('u1')!.save = pcRow(200, { ...newFarm(), coins: 9 }, c.sched.now - LEASE_MS - 60_000)
    c.tab.game.replace(50, { ...newFarm(), coins: 3 })
    await started()
    expect(c.tab.online.status).toBe('conflict')
    ;(c.tab.online as unknown as { absorb(): void }).absorb() // 일이 있음 (우편함 읽기, 충돌은 그대로)
    expect(c.tab.online.syncBusy).toBe(true)
    c.tab.online.resolve('server')
    await c.tab.online.idle()
    expect(c.tab.online.status).toBe('synced')
    expect(c.tab.game.total).toBe(200)
  })

  it('미룬 충돌 답은, 그 사이 새 충돌로 바뀌었으면 쓰지 않고 다시 물음', async () => {
    c.srv.users.get('u1')!.save = pcRow(200, { ...newFarm(), coins: 9 }, c.sched.now - LEASE_MS - 60_000)
    c.tab.game.replace(50, { ...newFarm(), coins: 3 })
    await started()
    expect(c.tab.online.status).toBe('conflict')
    expect(c.tab.asks.map((a) => a[0])).toEqual(['conflict'])
    c.tab.online.beginSync(false) // 다시 판단 (새 충돌이 생김, 묻지 않음)
    c.tab.online.resolve('local') // 지난 충돌에 고른 답
    c.tab.answer.conflict = 'server'
    await c.tab.online.idle()
    expect(c.tab.asks.map((a) => a[0])).toEqual(['conflict', 'conflict']) // 다시 물음
    expect(c.tab.online.status).toBe('synced')
    expect(c.tab.game.total).toBe(200) // 다시 물어 고른 답(server)
    expect(c.tab.store.backups().map((b) => b.label)).toEqual(['local'])
  })

  it('"여기를 주 기기로" 를 두 번 눌러도 이어 받기는 한 번 (미룬 것은 역할이 바뀌면 버림)', async () => {
    await asHelper()
    c.tab.online.takeOver()
    c.tab.online.takeOver() // 일이 있어 미룸
    await c.tab.online.idle()
    expect(c.tab.online.helping).toBe(false)
    expect(c.save()?.device_id).toBe('web-1')
    expect(c.tab.store.backups()).toHaveLength(0) // 같이 치지 않는 길(백업하고 받기)로 다시 하지 않음
  })

  it('일이 있는 동안 고른 "여기를 주 기기로" 는 미뤘다가 함', async () => {
    await asHelper()
    press(c.tab, 2)
    c.tab.online.syncNow() // 보내기 일
    expect(c.tab.online.syncBusy).toBe(true)
    c.tab.online.takeOver()
    await c.tab.online.idle()
    expect(c.tab.online.helping).toBe(false)
    expect(c.save()?.device_id).toBe('web-1')
  })

  it('새 시즌 안내는 다른 상자(충돌 고르기) 위에 겹쳐 띄우지 않음', async () => {
    c.srv.users.get('u1')!.save = pcRow(200, { ...newFarm(), coins: 9 }, c.sched.now - LEASE_MS - 60_000)
    c.tab.game.replace(50, { ...newFarm(), coins: 3 })
    let close: (v: string | null) => void = () => {}
    let open = 0
    let most = 0
    const kinds: string[] = []
    c.tab.online.onAsk((kind) => {
      kinds.push(kind)
      open++
      most = Math.max(most, open)
      return new Promise<string | null>((r) => {
        close = (v) => {
          open--
          r(v)
        }
      })
    })
    await c.tab.online.start()
    // 충돌 상자가 떠 있음 (답을 기다림). 테스트를 한꺼번에 돌려 느릴 때도 있어 뜰 때까지 (최대 2초) 기다림
    for (let i = 0; i < 200 && kinds.length === 0; i++) await new Promise((r) => setTimeout(r, 10))
    expect(kinds).toEqual(['conflict'])
    // 그 사이 새 시즌 안내가 생김
    ;(c.tab.online as unknown as { seasonNotice(d: unknown, reset: boolean): void }).seasonNotice({ season: 2, backup: null }, true)
    expect(kinds).toEqual(['conflict'])
    expect(c.tab.online.notice).toContain('새 시즌')
    close(null)
    await c.tab.online.idle()
    expect(most).toBe(1)
  })
})

describe('시간표', () => {
  it('주 기기는 60초마다 바뀐 기록만 올리고, 농장을 바꾸면 3초 뒤 올림', async () => {
    await started()
    const w = c.writes()
    await c.sched.advance(UPLOAD_EVERY_MS)
    expect(c.writes()).toBe(w) // 바뀐 것 없음
    press(c.tab, 3)
    await c.sched.advance(UPLOAD_EVERY_MS)
    expect(c.writes()).toBe(w + 1)
    c.tab.game.farm.coins += 10 // 사기 흉내
    c.tab.online.farmChanged()
    await c.sched.advance(3000)
    expect(c.writes()).toBe(w + 2)
  })

  it('판단하는 동안 농장을 바꾸면 판단이 끝난 뒤 곧 올리기를 걸어 둠 (이슈 #178)', async () => {
    await started()
    const on = c.tab.online as unknown as { started: boolean; soon: { active: boolean } }
    on.started = false // 다시 판단 (LeaseLost·시즌 거절 뒤와 같음)
    c.tab.online.beginSync(false)
    c.tab.game.farm.coins += 10 // 사기 흉내
    c.tab.online.farmChanged()
    expect(on.soon.active).toBe(false)
    await c.tab.online.idle()
    expect(on.started).toBe(true)
    expect(on.soon.active).toBe(true)
  })

  it('같이 치는 기기는 10초마다 보내고 20초마다 서버 기록으로 맞춤', async () => {
    await asHelper()
    press(c.tab, 3)
    await c.sched.advance(PUSH_EVERY_MS)
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ presses: 3 })
    // PC 가 기록을 고침 (켜 있음)
    c.srv.users.get('u1')!.save = pcRow(900, { ...newFarm(), coins: 123 }, c.sched.now)
    await c.sched.advance(20_000)
    expect(c.tab.game.farm.coins).toBe(123)
    expect(c.tab.online.status).toBe('helper')
  })

  it('같이 치는 기기: count 는 밀린 몫을 바로 이 브라우저에 씀', async () => {
    await asHelper()
    c.tab.online.count(7, 0)
    const st = JSON.parse(c.storage.getItem('ssalmeok:sync') ?? '{}')
    expect(st.outbox).toMatchObject({ presses: 7 })
  })

  it('주 기기가 꺼져 2분이 지나면 같이 치던 기기가 이어 받음', async () => {
    await asHelper()
    c.srv.setSaveTime('u1', c.sched.now - LEASE_MS - 1000)
    await c.sched.advance(20_000)
    expect(c.tab.online.helping).toBe(false)
    expect(c.tab.online.status).toBe('synced')
    expect(c.save()?.device_id).toBe('web-1')
    expect(c.tab.online.notice).toContain('거실 PC')
  })
})

describe('같이 치는 기기에서 막기', () => {
  it('guard("buy") 는 막고 묻기, 고르지 않으면 그대로 같이 치기', async () => {
    await asHelper()
    expect(c.tab.online.guard('buy')).toBe(false)
    await c.tab.online.idle()
    expect(c.tab.asks.map((a) => a[0])).toEqual(['blocked'])
    expect(c.tab.online.helping).toBe(true)
  })

  it('"여기를 주 기기로" 고르면 이어 받음', async () => {
    await asHelper()
    c.tab.answer.blocked = 'take_over'
    expect(c.tab.online.guard('buy')).toBe(false)
    await c.tab.online.idle()
    expect(c.tab.online.helping).toBe(false)
    expect(c.save()?.device_id).toBe('web-1')
    expect(c.tab.game.total).toBe(500) // 서버 기록으로
    expect(c.tab.online.guard('buy')).toBe(true)
  })

  it('주 기기면 막지 않음', async () => {
    await started()
    expect(c.tab.online.guard('buy')).toBe(true)
    expect(c.tab.asks).toHaveLength(0)
  })
})

describe('충돌', () => {
  it('묻고, 서버 기록을 고르면 그것으로 바꾸고 이 기기 기록은 남김', async () => {
    c.srv.users.get('u1')!.save = pcRow(200, { ...newFarm(), coins: 9 }, c.sched.now - LEASE_MS - 60_000)
    c.tab.game.replace(50, { ...newFarm(), coins: 3 })
    c.tab.answer.conflict = 'server'
    await started()
    expect(c.tab.asks.map((a) => a[0])).toEqual(['conflict'])
    expect(c.tab.online.status).toBe('synced')
    expect(c.tab.game.total).toBe(200)
    expect(c.tab.store.backups().map((b) => b.label)).toEqual(['local'])
  })
})

describe('새 버전 (stale_web)', () => {
  it('서버가 최소 버전으로 거절하면 멈추고, 60초가 지나도 다시 올리지 않음', async () => {
    await started()
    c.srv.appConfig.set('min_app_version', '99.0.0')
    press(c.tab, 3)
    await c.sched.advance(UPLOAD_EVERY_MS)
    expect(c.tab.online.status).toBe('stale_web')
    expect(c.tab.online.notice).toContain('새로 고쳐')
    const tries = c.writes()
    press(c.tab, 3)
    c.tab.online.farmChanged()
    await c.sched.advance(5 * UPLOAD_EVERY_MS)
    c.page.hide()
    await c.tab.online.idle()
    expect(c.writes()).toBe(tries)
    expect(c.tab.online.status).toBe('stale_web')
  })

  it('save_version_older (확인과 쓰기 사이에 더 새 버전이 씀) 도 같음', async () => {
    // 읽기는 예전 버전으로 보이는 통로 (확인한 뒤 더 새 버전이 쓴 것 흉내)
    const inner = c.auth.api()
    const api: Api = {
      ...inner,
      select: async (t, cols, o) =>
        (await inner.select(t, cols, o)).map((r) => (isDict(r) && 'app_version' in r ? { ...r, app_version: VERSION } : r)),
    }
    const tab = c.makeTab({ api, page: new FakePage() })
    await started(tab)
    c.save()!.app_version = '99.0.0'
    press(tab, 2)
    await c.sched.advance(UPLOAD_EVERY_MS)
    expect(tab.online.status).toBe('stale_web')
    const tries = c.writes()
    press(tab, 2)
    await c.sched.advance(2 * UPLOAD_EVERY_MS)
    expect(c.writes()).toBe(tries)
  })

  it('새 웹 버전을 찾으면 (정책 확인이 알림) 올리기를 멈춤', async () => {
    await started()
    c.tab.online.newVersion('9.9.9')
    expect(c.tab.online.status).toBe('stale_web')
    expect(c.tab.online.staleVersion).toBe('9.9.9')
    const w = c.writes()
    press(c.tab, 5)
    await c.sched.advance(3 * UPLOAD_EVERY_MS)
    c.page.hide()
    await c.tab.online.idle()
    expect(c.writes()).toBe(w)
  })

  it('줄에서 기다리던 올리기도 새 버전을 알면 하지 않음', async () => {
    await started()
    const w = c.writes()
    press(c.tab, 5)
    void c.tab.online.flush() // 줄에 섬 (아직 차례가 오지 않음)
    c.tab.online.newVersion('9.9.9')
    await c.tab.online.idle()
    expect(c.writes()).toBe(w)
    expect(c.tab.online.syncBusy).toBe(false)
  })

  it('같이 치는 기기도 새 버전이면 보내지 않음 (밀린 몫은 남음)', async () => {
    await asHelper()
    c.tab.online.newVersion('9.9.9')
    const pushes = c.srv.count('rpc', 'push_presses')
    press(c.tab, 4)
    await c.sched.advance(60_000)
    c.page.hide()
    await c.tab.online.idle()
    expect(c.srv.count('rpc', 'push_presses')).toBe(pushes)
    expect(c.tab.online.engine!.unsent().presses).toBe(4)
  })
})

describe('보석 (흔들기)', () => {
  it('주 기기: 흔들기 보석도 우편함 길로 (곧 보내고, 자기 줄을 읽어 기록에 한 번)', async () => {
    await started()
    c.tab.online.count(0, 2)
    expect(c.tab.game.gems).toBe(0) // 기록에 바로 굽지 않음
    expect(c.tab.online.engine!.unsent().gems).toBe(2)
    expect(c.tab.online.displayGems()).toBe(2)
    await c.sched.advance(3000) // 3초 뒤 올리기: 보석만 우편함으로
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ gems: 2 })
    await c.sched.advance(ABSORB_IDLE_EVERY_MS + UPLOAD_EVERY_MS)
    expect(c.tab.game.gems).toBe(2)
    expect(c.tab.online.displayGems()).toBe(2)
    expect((c.save()?.farm as Farm).gems).toBe(2)
  })

  it('hurryGems (주 기기): 올린 뒤 30초를 기다리지 않고 곧 우편함을 읽어 기록에 넣음', async () => {
    await started()
    await c.sched.advance(10_000) // 켤 때 우편함을 읽은 지 조금 지남
    c.tab.online.count(0, 2)
    c.tab.online.hurryGems()
    await c.sched.advance(3000 + 2 * FAST_MS)
    expect(c.tab.game.gems).toBe(2)
    expect(c.tab.online.displayGems()).toBe(2)
  })

  it('hurryGems 표시는 그 보석을 실은 올리기만 씀 (보석 없이 먼저 돈 올리기는 표시를 지우지 않음)', async () => {
    await started()
    await c.sched.advance(10_000)
    c.tab.online.hurryGems() // 아직 보낼 보석이 없음
    c.tab.online.farmChanged()
    await c.sched.advance(3000 + 2 * FAST_MS) // 이 올리기는 보석을 싣지 않음
    c.tab.online.count(0, 2) // 이제 보석: count 가 3초 뒤 올리기를 걺
    await c.sched.advance(3000 + 2 * FAST_MS)
    expect(c.tab.game.gems).toBe(2)
  })

  it('hurryGems 표시는 멈추면 지움', async () => {
    await started()
    c.tab.online.hurryGems()
    c.tab.online.stop()
    expect((c.tab.online as unknown as { hurryPending: boolean }).hurryPending).toBe(false)
  })

  it('hurryGems 없이는 우편함 읽기가 늦음 (비교)', async () => {
    await started()
    await c.sched.advance(10_000)
    c.tab.online.count(0, 2)
    await c.sched.advance(3000 + 2 * FAST_MS)
    expect(c.tab.game.gems).toBe(0)
    expect(c.tab.online.displayGems()).toBe(2)
  })

  it('hurryGems (같이 치는 기기): 10초를 기다리지 않고 다음 5초 확인에서 보냄', async () => {
    await asHelper()
    c.tab.online.count(0, 1)
    await c.sched.advance(FAST_MS)
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ gems: 1 }) // 방금 보냄 (다음 보내기는 보통 10초 뒤)
    c.tab.online.count(0, 2)
    c.tab.online.hurryGems()
    await c.sched.advance(FAST_MS)
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ gems: 3 })
  })

  it('hurryGems: 로그인하지 않았으면 아무것도 안 함', async () => {
    c.auth.user = null
    await started()
    c.tab.online.hurryGems()
    await c.sched.advance(60_000)
    expect(c.srv.requests).toHaveLength(0)
  })

  it('우편함 반영 때 알림마다 보이는 보석이 맞음 (두 번 보이지 않음)', async () => {
    await started()
    const seen: number[] = []
    c.tab.online.onGame(() => seen.push(c.tab.online.displayGems()))
    c.tab.online.onChange(() => seen.push(c.tab.online.displayGems()))
    c.tab.online.count(0, 2)
    await c.sched.advance(3000 + ABSORB_IDLE_EVERY_MS + UPLOAD_EVERY_MS)
    expect(c.tab.game.gems).toBe(2)
    expect(seen.length).toBeGreaterThan(0)
    expect(seen.every((g) => g === 2)).toBe(true)
  })

  it('로그인하지 않았으면 흔들기 보석은 기록에 바로 더함', async () => {
    c.auth.user = null
    await started()
    c.tab.online.count(0, 2)
    expect(c.tab.game.gems).toBe(2)
    expect(c.tab.store.loadRecord()?.farm).toMatchObject({ gems: 2 })
  })

  it('켤 때 판단(checkStart)을 기다리는 사이 흔든 보석: 같이 치기로 끝나도 주 기기 기록에 정확히 한 번', async () => {
    c.srv.users.get('u1')!.save = pcRow(500, { ...newFarm(), coins: 70 }, c.sched.now - 10_000)
    let shake: (() => void) | null = null
    const inner = c.auth.api()
    const api: Api = {
      ...inner,
      select: async (t, cols, o) => {
        const r = await inner.select(t, cols, o)
        if (t === 'saves' && shake) {
          const f = shake
          shake = null
          f() // 서버 기록을 읽어 온 뒤, 판단이 끝나기 전에 흔듦
        }
        return r
      },
    }
    const t = c.makeTab({ api })
    shake = () => t.online.count(0, 3)
    await started(t)
    expect(t.online.helping).toBe(true)
    expect(shake).toBe(null) // 판단 중에 흔들었음
    expect(t.online.displayGems()).toBe(3)
    await c.sched.advance(PUSH_EVERY_MS)
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ gems: 3 })
    // PC 가 꺼져 이 기기가 이어 받고 자기 우편함 줄을 반영
    c.srv.setSaveTime('u1', c.sched.now - LEASE_MS - 1000)
    await c.sched.advance(20_000)
    expect(t.online.helping).toBe(false)
    await c.sched.advance(5 * ABSORB_IDLE_EVERY_MS + 2 * UPLOAD_EVERY_MS)
    expect(t.game.gems).toBe(3)
    expect(t.online.displayGems()).toBe(3)
    expect((c.save()?.farm as Farm).gems).toBe(3)
  })

  it('프로필을 받는 사이 흔든 보석: 같이 치기가 된 뒤 이어 받으면 서버 기록에 정확히 한 번', async () => {
    c.srv.users.get('u1')!.save = pcRow(500, { ...newFarm(), coins: 70, gems: 4 }, c.sched.now - 10_000)
    const t = c.makeTab()
    const orig = c.auth.myProfile.bind(c.auth)
    let shook = false
    c.auth.myProfile = async () => {
      const p = await orig()
      t.online.count(0, 3) // 프로필 답이 오기 직전 (아직 profile 없음)
      shook = true
      return p
    }
    await started(t)
    expect(shook).toBe(true)
    expect(t.online.helping).toBe(true)
    expect(t.online.displayGems()).toBe(7)
    await c.sched.advance(PUSH_EVERY_MS)
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ gems: 3 })
    c.srv.setSaveTime('u1', c.sched.now - LEASE_MS - 1000) // PC 가 꺼짐
    await c.sched.advance(20_000)
    expect(t.online.helping).toBe(false)
    await c.sched.advance(5 * ABSORB_IDLE_EVERY_MS + 2 * UPLOAD_EVERY_MS)
    expect((c.save()?.farm as Farm).gems).toBe(7)
    expect(t.game.gems).toBe(7)
    expect(t.online.displayGems()).toBe(7)
  })

  it('탭 잠금 결과를 알기 전에 흔든 보석: 기록에 넣지 않고 들고 있다가, 같이 치기가 돼도 정확히 한 번', async () => {
    c.srv.users.get('u1')!.save = pcRow(500, { ...newFarm(), coins: 70 }, c.sched.now - 10_000)
    let open: (v: boolean) => void = () => {}
    const lock: TabLock = {
      held: false,
      tryAcquire: () => new Promise<boolean>((r) => (open = r)),
      release: () => {},
    }
    const t = c.makeTab({ lock })
    const p = t.online.start()
    t.online.count(0, 2) // 로그인 상태·잠금 결과를 아직 모름
    await new Promise((r) => setTimeout(r, 5)) // 로그인은 알았지만 잠금은 아직
    t.online.count(0, 1)
    expect(t.game.gems).toBe(0) // 기록에 넣지 않음
    expect(t.online.displayGems()).toBe(3)
    open(true)
    await p
    await t.online.idle()
    expect(t.online.helping).toBe(true)
    expect(t.game.gems).toBe(0)
    expect(t.online.displayGems()).toBe(3)
    await c.sched.advance(PUSH_EVERY_MS)
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ gems: 3 })
  })

  it('로그아웃 상태에서 잠금 결과 전에 흔든 보석은 알게 된 뒤 기록에 더함', async () => {
    c.auth.user = null
    const p = c.tab.online.start()
    c.tab.online.count(0, 2)
    expect(c.tab.game.gems).toBe(0)
    await p
    await c.tab.online.idle()
    expect(c.tab.game.gems).toBe(2)
    expect(c.tab.online.displayGems()).toBe(2)
  })

  it('여기를 주 기기로(takeOver) 하는 사이 흔든 보석: 서버 기록으로 바꿔 끼워도 정확히 한 번', async () => {
    c.srv.users.get('u1')!.save = pcRow(200, { ...newFarm(), coins: 9, gems: 5 }, c.sched.now - LEASE_MS - 60_000)
    let shake: (() => void) | null = null
    const inner = c.auth.api()
    const api: Api = {
      ...inner,
      select: async (t, cols, o) => {
        const r = await inner.select(t, cols, o)
        if (t === 'saves' && shake) {
          const f = shake
          shake = null
          f()
        }
        return r
      },
    }
    const t = c.makeTab({ api })
    t.game.replace(50, { ...newFarm(), coins: 3 })
    await started(t)
    expect(t.online.status).toBe('conflict') // 고르지 않음
    shake = () => t.online.count(0, 3)
    t.online.takeOver()
    await t.online.idle()
    expect(shake).toBe(null)
    expect(t.online.status).toBe('synced')
    expect(t.game.total).toBe(200) // 서버 기록으로 바꿔 끼움
    expect(t.online.displayGems()).toBe(8)
    await c.sched.advance(5 * ABSORB_IDLE_EVERY_MS + 2 * UPLOAD_EVERY_MS)
    expect(t.game.gems).toBe(8)
    expect(t.online.displayGems()).toBe(8)
    expect((c.save()?.farm as Farm).gems).toBe(8)
  })

  it('같이 치는 기기: 보석은 밀린 몫으로 보내고, 화면에는 기록 위에 더해 보임', async () => {
    await asHelper()
    const base = c.tab.game.gems
    c.tab.online.count(0, 3)
    expect(c.tab.game.gems).toBe(base) // 기록에는 넣지 않음
    expect(c.tab.online.displayGems()).toBe(base + 3)
    await c.sched.advance(PUSH_EVERY_MS)
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ gems: 3 })
    expect(c.tab.online.displayGems()).toBe(base + 3) // 보냈지만 아직 주 기기가 반영하지 않음
  })

  it('주 기기 웹이 자기 우편함 줄의 보석을 정확히 한 번 반영', async () => {
    await started()
    c.tab.online.engine!.count(0, 2) // 같이 치던 때 밀린 보석이 남음
    expect(c.tab.online.displayGems()).toBe(2)
    await c.sched.advance(UPLOAD_EVERY_MS) // tick 이 보석만 우편함으로 보냄
    expect(c.srv.inbox.get('u1')?.get('web-1')).toMatchObject({ gems: 2 })
    await c.sched.advance(ABSORB_IDLE_EVERY_MS) // 우편함 읽기 (자기 줄 포함)
    expect(c.tab.game.gems).toBe(2)
    expect(c.tab.online.displayGems()).toBe(2)
    await c.sched.advance(5 * ABSORB_IDLE_EVERY_MS + UPLOAD_EVERY_MS)
    expect(c.tab.game.gems).toBe(2) // 다시 더하지 않음
    expect((c.save()?.farm as Farm).gems).toBe(2)
  })

  it('예전 서버: tick 이 기록에 넣은 보석은 더함 -> 저장 -> 알림 순서', async () => {
    c.srv.oldGems = true
    await started()
    c.tab.online.engine!.count(0, 2) // 예전 서버라 기록 길
    await c.sched.advance(UPLOAD_EVERY_MS)
    expect((c.save()?.farm as Farm).gems).toBe(2)
    expect(c.tab.game.gems).toBe(2)
    // 더한 뒤 저장할 때는 아직 알리기 전 (owed 2), 알린 뒤에는 0
    const at = c.tab.saves.findIndex((s) => s.gems === 2)
    expect(at).toBeGreaterThanOrEqual(0)
    expect(c.tab.saves[at].owed).toBe(2)
    expect(c.tab.online.engine!.appliedGems()).toBe(0)
    await c.sched.advance(3 * UPLOAD_EVERY_MS)
    expect(c.tab.game.gems).toBe(2)
    expect((c.save()?.farm as Farm).gems).toBe(2)
  })

  it('예전 서버: 같이 치던 기기가 이어 받으면 밀린 보석을 한 번 넣음 (claim)', async () => {
    c.srv.oldGems = true
    await asHelper()
    c.tab.online.count(0, 2)
    await c.sched.advance(PUSH_EVERY_MS) // 예전 서버: 보석은 못 보내고 모아 둠
    expect(c.tab.online.engine!.gemsHeld).toBe(true)
    expect(c.tab.online.notice).toContain('보석')
    c.srv.setSaveTime('u1', c.sched.now - LEASE_MS - 1000)
    await c.sched.advance(20_000) // 맞추기 -> 이어 받기
    expect(c.tab.online.helping).toBe(false)
    expect((c.save()?.farm as Farm).gems).toBe(2)
    expect(c.tab.game.gems).toBe(2)
    expect(c.tab.online.engine!.appliedGems()).toBe(0)
    const at = c.tab.saves.findIndex((s) => s.gems === 2)
    expect(c.tab.saves[at].owed).toBe(2)
  })

  it('보석 보내기 오류는 상태에 보이고, 키 입력 올리기는 그대로 함', async () => {
    await started()
    c.srv.rpcs.set('push_presses', () => fail('boom', 500))
    c.tab.online.engine!.count(0, 1)
    press(c.tab, 4)
    await c.sched.advance(UPLOAD_EVERY_MS)
    expect(c.save()?.total).toBe(c.tab.game.total)
    expect(c.tab.online.error).not.toBe('')
    expect(c.tab.online.engine!.unsent().gems).toBe(1)
  })
})

describe('한 줄로 부르기', () => {
  it('타이머·숨김·지금 동기화가 겹쳐도 엔진 일은 한 번에 하나', async () => {
    const counter = concurrency(c.auth.api())
    const tab = c.makeTab({ api: counter.api, page: new FakePage() })
    await started(tab)
    expect(tab.online.status).toBe('synced')
    tab.online.engine!.count(0, 1)
    press(tab, 3)
    tab.online.farmChanged()
    tab.online.syncNow()
    ;(tab.online as unknown as { flush(): Promise<void> }).flush()
    await c.sched.advance(2 * UPLOAD_EVERY_MS)
    await tab.online.idle()
    expect(counter.max()).toBe(1)
    expect(c.save()?.total).toBe(tab.game.total)
  })
})

describe('탭 두 개', () => {
  it('한 탭만 맞추고, 다른 탭은 안내만. 앞 탭을 닫으면 이어 받음', async () => {
    await started()
    expect(c.tab.online.leader).toBe(true)
    const counter = concurrency(c.auth.api())
    const reqs: string[] = []
    const api: Api = {
      rpc: (n, a) => (reqs.push(n), counter.api.rpc(n, a)),
      select: (t, cols, o) => (reqs.push(t), counter.api.select(t, cols, o)),
      update: (t, v, f, o) => (reqs.push(t), counter.api.update(t, v, f, o)),
      upsert: (t, r, o) => (reqs.push(t), counter.api.upsert(t, r, o)),
    }
    const b = c.makeTab({ api, page: new FakePage() })
    await started(b)
    expect(b.online.leader).toBe(false)
    expect(b.online.otherTab).toBe(true)
    expect(b.online.notice).toBe('다른 탭에서 쌀먹이 열려 있어요')
    // 보기만 하는 탭: count 는 하지 않고 guard 는 막음 (묻지 않음)
    expect(b.online.guard('buy')).toBe(false)
    expect(b.asks).toHaveLength(0)
    b.online.count(0, 2)
    expect(b.game.gems).toBe(0)
    press(b, 3)
    await c.sched.advance(2 * UPLOAD_EVERY_MS)
    expect(reqs.filter((r) => r !== 'my_profile')).toEqual([])
    c.tab.online.stop()
    await c.sched.advance(UPLOAD_EVERY_MS)
    expect(b.online.leader).toBe(true)
    expect(b.online.otherTab).toBe(false)
    expect(reqs).toContain('saves')
  })
})

describe('실시간 초인종 (ADR 0006)', () => {
  it('주 기기: press_inbox 만 듣고, 알림이 오면 곧 우편함을 읽고, 들어가 있는 동안은 2분마다', async () => {
    const live = new FakeLive()
    const tab = c.makeTab({ live })
    await started(tab)
    const ch = live.channel('user:u1')!
    expect(ch.spec.tables).toEqual([{ table: 'press_inbox', filter: 'user_id=eq.u1' }]) // saves 는 듣지 않음
    expect(ch.spec.presenceKey).toBe('web-1')
    expect(tab.online.absorbEvery()).toBe(ABSORB_IDLE_EVERY_MS)
    live.status('user:u1', 'joined')
    expect(ch.tracks).toEqual([{ device: 'web-1', name: '', role: 'main', app: VERSION }])
    expect(tab.online.absorbEvery()).toBe(ABSORB_LIVE_EVERY_MS)
    await c.sched.advance(1000) // 들어가며 한 번 읽음
    const n = c.srv.count('select', 'press_inbox')
    live.change('user:u1', 'press_inbox')
    live.change('user:u1', 'press_inbox') // 몰린 알림은 한 번
    await c.sched.advance(1000)
    expect(c.srv.count('select', 'press_inbox')).toBe(n + 1)
    live.change('user:u1', 'saves') // 주 기기는 saves 알림을 쓰지 않음
    await c.sched.advance(60_000) // 알림 중에는 30초 주기 조회도 하지 않음
    expect(c.srv.count('select', 'press_inbox')).toBe(n + 1)
    live.status('user:u1', 'off') // 끊김: 원래 간격
    expect(tab.online.absorbEvery()).toBe(ABSORB_IDLE_EVERY_MS)
    await c.sched.advance(ABSORB_IDLE_EVERY_MS)
    expect(c.srv.count('select', 'press_inbox')).toBeGreaterThan(n + 1)
  })

  it('주 기기: 다른 기기가 Presence 에 주 기기로 나타나면 곧 touch 로 확인', async () => {
    const live = new FakeLive()
    const tab = c.makeTab({ live })
    await started(tab)
    live.status('user:u1', 'joined')
    await c.sched.advance(1000)
    const n = c.srv.count('rpc', 'touch_save')
    live.presence('user:u1', { pc: [{ role: 'main', device: 'pc' }], 'web-1': [{ role: 'main', device: 'web-1' }] })
    await c.sched.advance(1000)
    expect(c.srv.count('rpc', 'touch_save')).toBe(n + 1)
    expect(tab.online.helping).toBe(false)
  })

  it('같이 치는 기기: saves 를 듣고 알림이 오면 곧 맞춤, 주 기기가 Presence 에서 빠지면 원래 간격', async () => {
    const live = new FakeLive()
    c.tab = c.makeTab({ live })
    await asHelper()
    const ch = live.channel('user:u1')!
    expect(ch.spec.tables).toEqual([{ table: 'saves', filter: 'user_id=eq.u1' }])
    live.status('user:u1', 'joined')
    expect(ch.tracks[0]).toMatchObject({ role: 'helper' })
    expect(c.tab.online.mirrorEvery()).toBe(MIRROR_LIVE_EVERY_MS)
    await c.sched.advance(1000)
    c.srv.users.get('u1')!.save = pcRow(900, { ...newFarm(), coins: 321 }, c.sched.now)
    live.change('user:u1', 'saves')
    await c.sched.advance(1000)
    expect(c.tab.game.farm.coins).toBe(321) // 20초를 기다리지 않음
    const n = c.srv.count('select', 'saves')
    await c.sched.advance(60_000)
    expect(c.srv.count('select', 'saves')).toBe(n) // 알림 중에는 2분마다
    live.presence('user:u1', { pc: [{ role: 'main', device: 'pc' }] })
    live.presence('user:u1', {}) // 주 기기가 빠짐
    expect(c.tab.online.mainGone).toBe(true)
    expect(c.tab.online.mirrorEvery()).toBe(MIRROR_EVERY_MS)
    c.srv.setSaveTime('u1', c.sched.now)
    await c.sched.advance(1000)
    expect(c.srv.count('select', 'saves')).toBe(n + 1) // 바로 한 번 읽음 (updated_at 이 2분 안: 아직 이어 받지 않음)
    expect(c.tab.online.helping).toBe(true)
  })

  it('이어 받으면 채널을 주 기기 구독으로 바꾸고, 로그아웃하면 나옴', async () => {
    const live = new FakeLive()
    c.tab = c.makeTab({ live })
    await asHelper()
    const helperCh = live.channel('user:u1')!
    c.srv.setSaveTime('u1', c.sched.now - LEASE_MS - 1000)
    await c.sched.advance(20_000)
    expect(c.tab.online.helping).toBe(false)
    expect(helperCh.left).toBe(true)
    expect(live.channel('user:u1')!.spec.tables).toEqual([{ table: 'press_inbox', filter: 'user_id=eq.u1' }])
    await c.tab.online.logout()
    await c.tab.online.idle()
    expect(live.channel('user:u1')).toBeUndefined()
    expect(c.tab.online.liveName).toBeNull()
  })

  it('멈추면 사용자 채널에서 나옴', async () => {
    const live = new FakeLive()
    const tab = c.makeTab({ live })
    await started(tab)
    expect(live.channel('user:u1')).toBeDefined()
    tab.online.stop()
    expect(live.channel('user:u1')).toBeUndefined()
  })

  it('로그인하지 않았으면 사용자 채널을 열지 않음', async () => {
    await c.auth.signOut()
    const live = new FakeLive()
    const tab = c.makeTab({ live })
    await started(tab)
    expect(live.opened).toEqual([])
  })
})
