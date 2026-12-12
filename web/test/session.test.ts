// 웹 한 판(app/session.ts) 시험: 입력을 받는 때, 탭 두 개(보기만 하는 탭은 입력도 저장도 안 함: 판정 16),
// 로그인한 사람이 바뀌면 새로 읽기(판정 17), 같이 치는 기기의 터치. 진짜 서버·브라우저에는 닿지 않습니다.
import { beforeEach, describe, expect, it } from 'vitest'
import { type Farm, newFarm } from '../src/core/farm'
import { LOGIN_LOST_TEXT, TAKE_OVER, webLock } from '../src/app/online'
import { NOTICE_KEY, SAVE_SOON_MS, Session } from '../src/app/session'
import { ServerClock } from '../src/net/clock'
import { MemoryStorage } from '../src/net/store'
import { VERSION } from '../src/net/version'
import { FakeAuth, FakeLocks, FakePage } from './fakeAuth'
import { FakeScheduler } from './fakeScheduler'
import { FakeServer, type Row } from './fakeServer'

const T0 = Date.UTC(2027, 0, 15, 8, 0, 0)

interface Tab {
  s: Session
  reloads: number
  asks: string[]
  answer: string | null
}

interface Ctx {
  sched: FakeScheduler
  srv: FakeServer
  auth: FakeAuth
  storage: MemoryStorage
  notes: MemoryStorage
  locks: FakeLocks
  storageCbs: Set<(key: string | null) => void>
  tabs: Tab[]
  makeTab(): Tab
}

function setup(uid: string | null = 'u1'): Ctx {
  const sched = new FakeScheduler(T0)
  const srv = new FakeServer({ now: () => sched.now })
  srv.addUser('u1', '쌀먹왕')
  srv.addUser('u2', '두번째')
  const auth = new FakeAuth(srv, uid)
  const storage = new MemoryStorage()
  const notes = new MemoryStorage()
  const locks = new FakeLocks()
  const storageCbs = new Set<(key: string | null) => void>()
  const tabs: Tab[] = []
  let mono = 0
  const makeTab = (): Tab => {
    const tab = { reloads: 0, asks: [] as string[], answer: null as string | null } as Tab
    tab.s = new Session({
      api: auth.api(),
      auth,
      storage,
      scheduler: sched,
      clock: new ServerClock(() => sched.now),
      page: new FakePage(),
      lock: webLock(locks),
      checkNewer: async () => null,
      reload: () => tab.reloads++,
      onStorage: (cb) => {
        storageCbs.add(cb)
        return () => storageCbs.delete(cb)
      },
      notes,
      gameClock: { clock: () => sched.now / 1000, mono: () => (mono += 0.25) },
      log: () => {},
    })
    tab.s.online.onAsk(async (kind) => {
      tab.asks.push(kind)
      return kind === 'blocked' ? tab.answer : null
    })
    tabs.push(tab)
    return tab
  }
  sched.settle = async () => {
    for (const t of tabs) {
      await t.s.online.idle()
      await t.s.policy.idle()
    }
  }
  return { sched, srv, auth, storage, notes, locks, storageCbs, tabs, makeTab }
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

/** 다른 탭이 저장소를 바꿨다고 알림 (브라우저 'storage' 이벤트 흉내) */
function storageEvent(key: string): void {
  for (const cb of c.storageCbs) cb(key)
}

let c: Ctx
beforeEach(() => {
  c = setup()
})

describe('입력을 받는 때', () => {
  it('켜기 전(로그인·탭 잠금을 모름)에는 터치를 세지 않고, 맞추는 탭이 되면 셈', async () => {
    const t = c.makeTab()
    expect(t.s.press()).toBe(0)
    expect(t.s.game.total).toBe(0)
    await started(t)
    expect(t.s.authKnown).toBe(true)
    expect(t.s.canInput()).toBe(true)
    expect(t.s.press()).toBe(1)
    expect(t.s.game.total).toBe(1)
  })

  it('터치는 모았다가 저장하고, 수확은 바로 저장', async () => {
    const t = c.makeTab()
    await started(t)
    t.s.press()
    t.s.press()
    expect(c.storage.getItem('ssalmeok:record')).not.toContain('"total":2')
    await c.sched.advance(SAVE_SOON_MS)
    expect(t.s.store.loadRecord()?.total).toBe(2)
    const st = t.s.game.crops()[0]
    st.stage = 3
    const coins = t.s.game.farm.coins
    expect(typeof t.s.harvest(st.id)).toBe('number')
    expect(t.s.game.farm.coins).toBe(coins) // 수확은 코인이 아니라 바구니로
    expect(t.s.game.basketUsed()).toBe(1)
    expect((t.s.store.loadRecord()?.farm as Farm).basket).toEqual(t.s.game.farm.basket)
    // 팔면 코인이 되고 바로 저장
    const value = t.s.game.basketValue()
    expect(t.s.sell(st.id)).toBe(value)
    expect(t.s.game.farm.coins).toBe(coins + value)
    expect((t.s.store.loadRecord()?.farm as Farm).coins).toBe(coins + value)
    expect(t.s.sell(st.id)).toBeNull() // 담긴 것이 없음
  })

  it('바구니: 꽉 차면 수확은 full (저장 안 함), 모두 팔기는 한 번에', async () => {
    const t = c.makeTab()
    await started(t)
    const g = t.s.game
    g.farm.crops.push({ id: '쌀', level: 1, stage: 0, progress: 0.0 }) // 레벨디자인 v2: 처음 작물은 데이지뿐이라 쌀을 더함
    const [a, b] = g.crops()
    g.farm.basket.crops[a.id] = { n: { '1': 60 }, coins: 600 }
    g.farm.basket.crops['구아바'] = { n: { '3': 40 }, coins: 4000 } // 표에 없는 작물도 팔 수 있음
    t.s.save()
    b.stage = 3
    const saved = c.storage.getItem('ssalmeok:record')
    expect(t.s.harvest(b.id)).toBe('full')
    expect(b.stage).toBe(3) // 다 자란 채 그대로
    expect(c.storage.getItem('ssalmeok:record')).toBe(saved)
    const coins = g.farm.coins
    expect(t.s.sellAll()).toBe(4600)
    expect(g.farm.quest.n.sell).toBe(1) // 일괄 판매는 퀘스트 판매 한 번
    expect(g.farm.coins).toBe(coins + 4600)
    expect(g.farm.basket.crops).toEqual({})
    expect((t.s.store.loadRecord()?.farm as Farm).coins).toBe(coins + 4600)
    expect(t.s.sellAll()).toBeNull() // 팔 것이 없음
    expect(typeof t.s.harvest(b.id)).toBe('number') // 판 뒤에는 담김
  })

  it('수확 알림 (설치 안내 띠의 첫 수확): 손 수확·자동 수확에서만, 꽉 참·팔기에서는 안 옴', async () => {
    const t = c.makeTab()
    await started(t)
    const g = t.s.game
    let n = 0
    const off = t.s.onHarvest(() => n++)
    t.s.press()
    expect(n).toBe(0)
    g.farm.crops.push({ id: '쌀', level: 1, stage: 0, progress: 0.0 }) // 레벨디자인 v2: 처음 작물은 데이지뿐이라 쌀을 더함
    g.farm.field.push('쌀') // 밭에도 심음 (이슈 #217: 밭 작물만 자라고 자동 수확됨)
    const [a, b] = g.crops()
    a.stage = 3
    t.s.harvest(a.id)
    expect(n).toBe(1)
    t.s.sellAll()
    expect(n).toBe(1)
    g.farm.auto = true
    b.stage = 3
    t.s.press() // 터치로 자라며 자동 수확
    expect(n).toBe(2)
    g.farm.auto = false
    g.farm.basket.crops['구아바'] = { n: { '3': g.basketCap() }, coins: 1 }
    b.stage = 3
    expect(t.s.harvest(b.id)).toBe('full')
    expect(n).toBe(2)
    off()
    g.farm.basket.crops = {}
    t.s.harvest(b.id)
    expect(n).toBe(2)
  })

  it('로그인하지 않았으면 터치를 받지 않음', async () => {
    c = setup(null)
    const t = c.makeTab()
    await started(t)
    expect(t.s.authKnown).toBe(true)
    expect(t.s.canInput()).toBe(false)
    expect(t.s.press()).toBe(0)
  })

  it('처음 로그인(닉네임을 아직 안 정함)이면 터치를 받지 않음', async () => {
    c.srv.users.get('u1')!.profile = null
    const t = c.makeTab()
    await started(t)
    expect(t.s.online.needProfile).toBe(true)
    expect(t.s.press()).toBe(0)
  })
})

describe('탭 두 개 (판정 16)', () => {
  it('다른 탭이 맞추는 중이면 보기만: 터치·수확을 받지 않고 기록도 저장하지 않음', async () => {
    const a = c.makeTab()
    await started(a)
    a.s.press()
    a.s.save()
    const b = c.makeTab()
    await started(b)
    expect(b.s.viewOnly).toBe(true)
    expect(b.s.canInput()).toBe(false)
    const before = c.storage.getItem('ssalmeok:record')
    expect(b.s.press()).toBe(0)
    b.s.game.crops()[0].stage = 3
    expect(b.s.harvest(b.s.game.crops()[0].id)).toBeNull()
    expect(b.s.act('buy', () => true)).toBe(false)
    expect(b.s.save()).toBe(false)
    await b.s.online.flush() // 화면을 떠날 때도
    expect(c.storage.getItem('ssalmeok:record')).toBe(before)
    expect(b.asks).toEqual([]) // 묻지도 않음
  })

  it('보기만 하는 탭은 맞추는 탭이 저장한 기록을 따라 보임', async () => {
    const a = c.makeTab()
    await started(a)
    const b = c.makeTab()
    await started(b)
    for (let i = 0; i < 5; i++) a.s.press()
    a.s.save()
    storageEvent('ssalmeok:record')
    expect(b.s.game.total).toBe(5)
  })

  it('맞추던 탭이 닫히면 이 탭이 맞추는 탭이 되고, 저장된 기록부터 다시 읽은 뒤 셈', async () => {
    const a = c.makeTab()
    await started(a)
    const b = c.makeTab()
    await started(b)
    for (let i = 0; i < 4; i++) a.s.press()
    a.s.save()
    a.s.stop() // 탭을 닫음 (잠금을 놓음). storage 알림은 오지 않았다고 봄
    expect(b.s.game.total).toBe(0)
    await c.sched.advance(60_000) // 1분마다 잠금을 다시 잡아 봄
    expect(b.s.online.leader).toBe(true)
    expect(b.s.game.total).toBe(4)
    expect(b.s.press()).toBe(1)
    expect(b.s.game.total).toBe(5)
  })
})

describe('계정이 바뀌면 새로 읽기 (판정 17)', () => {
  it('다른 계정으로 바뀌면 탭 안에서 바꾸지 않고 새로 읽음', async () => {
    const t = c.makeTab()
    await started(t)
    c.auth.set('u2')
    expect(t.reloads).toBe(1)
    expect(t.s.canInput()).toBe(false)
    expect(c.notes.getItem(NOTICE_KEY)).toBeNull()
  })

  it('로그인이 풀리면 새로 읽고, 새 페이지에서 안내를 한 번 보임', async () => {
    const t = c.makeTab()
    await started(t)
    c.auth.set(null)
    expect(t.reloads).toBe(1)
    expect(c.notes.getItem(NOTICE_KEY)).toBe(LOGIN_LOST_TEXT)
    const next = c.makeTab()
    expect(next.s.carried).toBe(LOGIN_LOST_TEXT)
    expect(c.notes.getItem(NOTICE_KEY)).toBeNull()
  })

  it('로그아웃: 로그인 정보를 지운 뒤 새로 읽음 (안내 없음)', async () => {
    const t = c.makeTab()
    await started(t)
    t.s.press()
    await t.s.logout()
    expect(c.auth.user).toBeNull()
    expect(t.reloads).toBe(1)
    expect(c.notes.getItem(NOTICE_KEY)).toBeNull()
    expect(t.s.store.loadRecord()?.total).toBe(1) // 이 기기 기록은 그대로
  })

  it('닉네임 화면의 [다른 계정으로 로그인]: 방금 만든 빈 계정을 지우고 로그아웃 (PC 빈 계정 지우기)', async () => {
    c.srv.users.get('u1')!.profile = null
    const t = c.makeTab()
    await started(t)
    expect(t.s.online.needProfile).toBe(true)
    await t.s.logout(true)
    expect(c.auth.cleaned).toEqual(['u1'])
    expect(c.srv.users.has('u1')).toBe(false)
    expect(c.auth.user).toBeNull()
    expect(t.reloads).toBe(1)
  })

  it('닉네임을 이미 정한 계정은 지우지 않고 로그아웃만', async () => {
    const t = c.makeTab()
    await started(t)
    await t.s.logout(true)
    expect(c.auth.cleaned).toEqual([])
    expect(c.srv.users.has('u1')).toBe(true)
    expect(c.auth.user).toBeNull()
    expect(t.reloads).toBe(1)
  })

  it('처음 로그인(로그인 안 함 -> 로그인)은 새로 읽지 않음', async () => {
    c = setup(null)
    const t = c.makeTab()
    await started(t)
    c.auth.set('u1')
    await c.sched.advance(0)
    expect(t.reloads).toBe(0)
    expect(t.s.online.profile).not.toBeNull()
  })
})

describe('같이 치는 기기', () => {
  beforeEach(() => {
    c.srv.users.get('u1')!.save = pcRow(500, { ...newFarm(), coins: 70 }, T0 - 10_000)
  })

  it('터치는 밀린 몫으로 보내고, 화면 숫자는 서버 기록 + 밀린 몫', async () => {
    const t = c.makeTab()
    await started(t)
    expect(t.s.online.helping).toBe(true)
    expect(t.s.game.total).toBe(500)
    for (let i = 0; i < 3; i++) expect(t.s.press()).toBe(1)
    expect(t.s.online.engine?.unsent().presses).toBe(3)
    expect(t.s.game.total).toBe(503)
    await c.sched.advance(10_000) // 보내기
    expect(c.srv.pushes.length).toBeGreaterThan(0)
    await c.sched.advance(20_000) // 서버 기록으로 맞추기 (PC 가 아직 반영하지 않음)
    expect(t.s.game.total).toBe(503)
  })

  it('수확·사기는 막고 묻기, [여기를 주 기기로]를 고르면 이어 받음', async () => {
    const t = c.makeTab()
    await started(t)
    const st = t.s.game.crops()[0]
    st.stage = 3
    expect(t.s.harvest(st.id)).toBeNull()
    await c.sched.advance(0)
    expect(t.asks).toEqual(['blocked'])
    t.answer = TAKE_OVER
    t.s.harvest(st.id)
    await c.sched.advance(0)
    expect(t.s.online.helping).toBe(false)
  })
})
