// 기록 맞추기 엔진 시험 (파이썬 tests/test_net_sync.py 의 EngineTest 와 tests/test_season_online.py 의 엔진 쪽 사례).
// 진짜 서버에는 닿지 않습니다 (가짜 서버 FakeServer, 메모리 저장소 MemoryStorage).
import { beforeEach, describe, expect, it } from 'vitest'
import { type Farm, newFarm } from '../src/core/farm'
import { type Api, ApiError, AuthError, NetError, apiErrorFrom } from '../src/net/api'
import { ServerClock } from '../src/net/clock'
import { BACKUP_KEEP, MemoryStorage, SyncStore } from '../src/net/store'

/** 고른 칸에 쓰기가 실패하는 저장소 (저장 공간이 모자람 흉내) */
class FailingStorage extends MemoryStorage {
  readonly fail = new Set<string>()
  override setItem(key: string, value: string): void {
    if (this.fail.has(key)) throw new DOMException('꽉 참', 'QuotaExceededError')
    super.setItem(key, value)
  }
}
import {
  DEFAULT_DEVICE_NAME,
  LeaseLostError,
  MinVersionError,
  SaveVersionOlderError,
  SeasonChangedError,
  ServerNewerError,
  StoreError,
  SyncEngine,
} from '../src/net/syncEngine'
import {
  CONFLICT,
  DOWNLOAD,
  HELP,
  HELPER,
  LOCAL,
  MAIN,
  META_COLUMNS,
  NOTHING,
  OTHER_DEVICE,
  OUTDATED,
  RESUME,
  SERVER,
  UPLOAD,
  inboxDelta,
  inboxGemDelta,
  normalize,
  planStart,
  recordHash,
} from '../src/net/syncRules'
import { VERSION } from '../src/net/version'
import { FakeServer, type Row } from './fakeServer'

const T0 = Date.UTC(2027, 0, 15, 8, 0, 0)
const iso = (ms: number) => new Date(ms).toISOString()

function farm(over: Partial<Farm> = {}): Farm {
  return { ...newFarm(), ...over }
}
/** 화면이 Game.addGems 로 보석 n개를 더한 것처럼: 보석과 평생 얻은 보석(life.gems)을 같이 (life 는 새 객체라 다른 기록과 나눠 쓰지 않음) */
function addGems(f: Farm, n: number): void {
  f.gems += n
  f.life = { ...f.life, gems: f.life.gems + n }
}
/** f 에 보석 n개를 더한 새 기록 (addGems 와 같은 모양) */
function withGems(f: Farm, n: number): Farm {
  const out = farm({ ...f })
  addGems(out, n)
  return out
}
type Rec = [number, Farm]
const A: Rec = [100, farm({ coins: 5, exp: 100 })]
const B: Rec = [200, farm({ coins: 9, exp: 200, animals: { cat: 1 } })]

interface Ctx {
  t: { now: number }
  srv: FakeServer
  clock: ServerClock
  storage: MemoryStorage
  store: SyncStore
  uid: { id: string | null }
  eng: SyncEngine
  make(options?: { storage?: MemoryStorage; deviceName?: string; api?: Api; clock?: { now(): number } }): SyncEngine
  save(): Row | null
  writes(): number
}

let uuidN = 0
function setup(): Ctx {
  const t = { now: T0 }
  const srv = new FakeServer({ now: () => t.now })
  srv.addUser('u1', '쌀먹왕')
  const clock = new ServerClock(() => t.now)
  const storage = new MemoryStorage()
  const uid = { id: 'u1' as string | null }
  const make: Ctx['make'] = (o = {}) =>
    new SyncEngine({
      api: o.api ?? srv.api('u1'),
      userId: () => uid.id,
      store: new SyncStore(o.storage ?? storage, { uuid: () => `dev-${++uuidN}`, now: () => t.now }),
      clock: o.clock ?? clock,
      deviceName: o.deviceName,
    })
  const eng = make()
  return {
    t,
    srv,
    clock,
    storage,
    store: eng.store,
    uid,
    eng,
    make,
    save: () => srv.users.get('u1')?.save ?? null,
    writes: () => srv.count('update', 'saves') + srv.count('upsert', 'saves'),
  }
}

function stateOf(storage: MemoryStorage): Record<string, unknown> {
  return JSON.parse(storage.getItem('ssalmeok:sync') ?? '{}')
}

/** 다른 기기(PC)가 쓴 서버 기록 */
function pcRow(rec: Rec, updatedAgoMs: number, ctx: Ctx, extra: Row = {}): Row {
  return {
    user_id: 'u1',
    total: rec[0],
    farm: structuredClone(rec[1]),
    level: 1,
    app_version: VERSION,
    device_id: 'pc',
    device_name: '거실 PC',
    updated_at: iso(ctx.t.now - updatedAgoMs),
    absorbed: {},
    absorbed_gems: {},
    season: 1,
    ...extra,
  }
}

let c: Ctx
beforeEach(() => {
  c = setup()
})

describe('가짜 서버 (주인 판단 12)', () => {
  it('saves 는 줄의 user_id 칸이 아니라 부른 사람으로 거름', async () => {
    c.srv.users.get('u1')!.save = { total: 5, farm: {}, app_version: VERSION, updated_at: iso(T0) } // user_id 칸 없음
    const api = c.srv.api('u1')
    expect(await api.select('saves', 'total', { filters: { user_id: 'eq.u1' } })).toHaveLength(1)
    expect(await api.select('saves', 'total', { filters: { user_id: 'eq.someone' } })).toEqual([])
    const rows = await api.update('saves', { total: 6 }, { user_id: 'eq.u1', updated_at: `eq.${iso(T0)}` })
    expect(rows).toHaveLength(1)
  })

  it('upsert 는 보내지 않은 열(absorbed, absorbed_gems, device_id ...)을 그대로 둠 (merge-duplicates)', async () => {
    c.srv.users.get('u1')!.save = pcRow(A, 0, c, { absorbed: { x: { presses: 3, clicks: 0 } }, absorbed_gems: { x: 2 } })
    await c.srv.api('u1').upsert('saves', { user_id: 'u1', total: 100, farm: A[1], app_version: VERSION }, { onConflict: 'user_id' })
    const s = c.save()!
    expect([s.device_id, s.device_name, s.absorbed, s.absorbed_gems]).toEqual(['pc', '거실 PC', { x: { presses: 3, clicks: 0 } }, { x: 2 }])
  })

  it('저장 막기 차례: 최소 버전 -> 시즌 -> 더 새 버전', async () => {
    const api = c.srv.api('u1')
    c.srv.startSeason()
    const low = { user_id: 'u1', total: 1, farm: {}, app_version: '2.0.0', season: 1 }
    await expect(api.upsert('saves', low)).rejects.toMatchObject({ message: 'save_version_older' }) // 최소 버전이 먼저
    c.srv.users.get('u1')!.save = pcRow(A, 0, c, { app_version: '99.0.0', season: 1 })
    const old = { user_id: 'u1', total: 2, farm: {}, app_version: VERSION, season: 1 }
    await expect(api.upsert('saves', old)).rejects.toMatchObject({ message: 'season_changed' }) // 시즌이 더 새 버전보다 먼저
    await expect(api.upsert('saves', { ...old, season: 2 })).rejects.toMatchObject({ message: 'save_version_older' })
  })

  it('예전 서버(oldGems)는 p_gems 를 모름 (404 PGRST202), p_gems 가 없으면 그대로', async () => {
    c.srv.oldGems = true
    const api = c.srv.api('u1')
    const base = { p_device_id: 'd', p_device_name: 'x', p_presses: 1, p_clicks: 0, p_seq: 1 }
    await expect(api.rpc('push_presses', { ...base, p_gems: 1 })).rejects.toMatchObject({ status: 404, code: 'PGRST202' })
    const r = (await api.rpc('push_presses', base)) as Row
    expect(r).toMatchObject({ presses: 1, applied: true })
    expect(r).not.toHaveProperty('gems')
  })
})

describe('저장소 (store.ts)', () => {
  it('기기 id 는 처음 한 번 만들고 그대로 (다른 브라우저는 다른 id)', () => {
    const dev = c.eng.deviceId
    expect(dev).toMatch(/^dev-/)
    expect(c.make().deviceId).toBe(dev)
    expect(c.make({ storage: new MemoryStorage() }).deviceId).not.toBe(dev)
    expect(new SyncStore(new MemoryStorage()).deviceId()).toMatch(/^[0-9a-f-]{36}$/) // 기본은 crypto.randomUUID
  })

  it('깨진 상태는 빈 상태로 (기기 id 는 그대로)', () => {
    const dev = c.eng.deviceId
    c.storage.setItem('ssalmeok:sync', '{broken')
    const st = c.store.load()
    expect(st.device_id).toBe(dev)
    expect(st.user_id).toBeUndefined()
  })

  it('백업은 최근 5벌까지 (오래된 것부터 지움), 남아 있는 것과 이름이 겹치지 않음', () => {
    const ids = Array.from({ length: 7 }, (_, i) => c.store.backup(i % 2 ? 'local' : 'season-1', i, farm()))
    const kept = c.store.backups()
    expect(kept).toHaveLength(BACKUP_KEEP)
    expect(new Set(kept.map((b) => b.id)).size).toBe(BACKUP_KEEP)
    expect(kept.map((b) => b.id)).toEqual(ids.slice(2))
    expect(kept.map((b) => b.total)).toEqual([2, 3, 4, 5, 6])
    expect(ids[0]).toBe('season-1')
    expect(ids[2]).toBe('season-1-2')
  })

  it('기록 사본', () => {
    expect(c.store.loadRecord()).toBeNull()
    c.store.saveRecord(5, A[1])
    expect(c.store.loadRecord()).toMatchObject({ total: 5, farm: { coins: 5 }, saved_at: T0 })
  })
})

describe('엔진: 주 기기', () => {
  it('처음 로그인, 서버 비었음 -> 올림. 다음 켤 때는 NOTHING', async () => {
    const [d, server] = await c.eng.checkStart(...A)
    expect(d.action).toBe(UPLOAD)
    expect(server).toBeNull()
    await c.eng.upload(...A)
    const up = c.srv.requests.find((r) => r.kind === 'upsert')!
    const body = (up.args as { rows: Row; onConflict: string }).rows
    expect(Object.keys(body).sort()).toEqual(
      ['absorbed', 'absorbed_gems', 'app_version', 'device_id', 'device_name', 'farm', 'level', 'season', 'total', 'user_id'].sort(),
    )
    expect([body.user_id, body.total, body.device_name, body.app_version]).toEqual(['u1', 100, DEFAULT_DEVICE_NAME, VERSION])
    expect((up.args as { onConflict: string }).onConflict).toBe('user_id')
    const st = stateOf(c.storage)
    expect([st.user_id, st.last_synced_local_hash, st.last_synced_server_updated_at]).toEqual(['u1', await recordHash(...A), c.save()!.updated_at])
    expect((await c.eng.checkStart(...A))[0].action).toBe(NOTHING)
  })

  it('tick: 60초 전에는 보지 않고, force 면 바뀐 것만 올림 (가벼운 읽기)', async () => {
    await c.eng.upload(...A)
    expect((await c.eng.tick(...B)).action).toBe(NOTHING)
    expect(c.writes()).toBe(1)
    expect((await c.eng.tick(...B, { force: true })).action).toBe(UPLOAD)
    expect(c.writes()).toBe(2)
    const sel = c.srv.requests.filter((r) => r.kind === 'select').at(-1)!
    expect((sel.args as { columns: string }).columns).toBe(META_COLUMNS)
    expect((await c.eng.tick(...B, { force: true })).action).toBe(NOTHING)
    expect(c.writes()).toBe(2)
    c.t.now += 60_000
    expect((await c.eng.tick(...A)).action).toBe(UPLOAD) // 60초가 지나면 저절로
  })

  it('tick: 다른 기기가 쓰는 중이면 올리지 않음', async () => {
    await c.eng.upload(...A)
    Object.assign(c.save()!, { device_id: 'phone2', device_name: '맥북', updated_at: iso(c.t.now - 20_000) })
    const d = await c.eng.tick(...B, { force: true })
    expect([d.action, d.deviceName]).toEqual([OTHER_DEVICE, '맥북'])
    expect(c.writes()).toBe(1)
  })

  it('있는 행은 비교 후 쓰기, 그 사이 다른 기기가 쓰면 LeaseLostError (덮어쓰지 않음)', async () => {
    await c.eng.upload(...A)
    await c.eng.upload(...B)
    const patch = c.srv.requests.filter((r) => r.kind === 'update').at(-1)!
    const pa = patch.args as { values: Row; filters: Record<string, string> }
    expect(pa.filters.updated_at).toMatch(/^eq\./)
    expect(pa.values).not.toHaveProperty('user_id')
    const stale = { ...c.save()!, updated_at: iso(T0 - 1) }
    await expect(c.eng.upload(...A, { checked: stale })).rejects.toBeInstanceOf(LeaseLostError)
    expect(c.save()!.total).toBe(200)
  })

  it('충돌에서 서버 기록을 고르면 이 기기 기록을 백업으로 남김', async () => {
    c.srv.users.get('u1')!.save = pcRow(B, 3_600_000, c)
    const [d, server] = await c.eng.checkStart(...A)
    expect(d.action).toBe(CONFLICT)
    const [got, name] = await c.eng.resolve(SERVER, ...A, server)
    expect([got![0], got![1].coins]).toEqual([200, 9])
    expect(name).toMatch(/-local$/)
    const b = c.store.backups().at(-1)!
    expect([b.total, (b.farm as Farm).coins]).toEqual([100, 5])
    expect(stateOf(c.storage).last_synced_local_hash).toBe(await recordHash(...B))
    expect(c.writes()).toBe(0)
  })

  it('충돌에서 이 기기 기록을 고르면 서버 기록을 백업, 이상한 선택은 오류', async () => {
    c.srv.users.get('u1')!.save = pcRow(B, 3_600_000, c)
    const [, server] = await c.eng.checkStart(...A)
    const [got, name] = await c.eng.resolve(LOCAL, ...A, server)
    expect(got).toBeNull()
    expect(name).toMatch(/-server$/)
    expect(c.store.backups().at(-1)!.total).toBe(200)
    expect(c.save()!.total).toBe(100)
    await expect(c.eng.resolve('both' as never, ...A, server)).rejects.toThrow('choice')
  })

  it('충돌을 본 뒤 서버 기록이 바뀌었으면 이 기기 기록을 골라도 덮지 않음 (LeaseLostError, 이슈 #178)', async () => {
    c.srv.users.get('u1')!.save = pcRow(B, 3_600_000, c)
    const [, server] = await c.eng.checkStart(...A)
    const row = c.srv.users.get('u1')!.save!
    row.updated_at = new Date(Date.parse(String(row.updated_at)) + 1000).toISOString() // 그 사이 다른 기기가 올림
    const w = c.writes()
    await expect(c.eng.resolve(LOCAL, ...A, server)).rejects.toBeInstanceOf(LeaseLostError)
    expect(c.writes()).toBe(w)
    expect(c.save()!.total).toBe(200)
    expect(c.store.backups()).toEqual([])
  })

  it('이어 하기 (takeOver, claim)', async () => {
    c.srv.users.get('u1')!.save = pcRow(B, 10_000, c)
    expect((await c.eng.checkStart(...A))[0].action).toBe(OTHER_DEVICE)
    const [got, name] = await c.eng.takeOver(...A, { claim: true })
    expect(got![0]).toBe(200)
    expect(name).toBeTruthy()
    expect([c.save()!.device_id, c.save()!.total]).toEqual([c.eng.deviceId, 200])
  })

  it('받기는 반영 위치(보석 포함)를 그 기록의 것으로 바꾸고 밀린 키 입력을 지움 (밀린 보석은 남김)', async () => {
    c.srv.users.get('u1')!.save = pcRow(B, 3_600_000, c, { absorbed: { mac: { presses: 11, clicks: 1 } }, absorbed_gems: { pad: 7, x: 'y' } })
    c.eng.count(3, 1)
    await c.eng.download()
    expect(c.eng.absorbed()).toEqual({ mac: { presses: 11, clicks: 1 } })
    expect(c.eng.absorbedGems()).toEqual({ pad: 7, x: 0 })
    expect(stateOf(c.storage).absorbed_gems).toEqual({ pad: 7, x: 0 })
    expect(c.eng.unsent()).toEqual({ presses: 0, clicks: 0, gems: 1 })
  })

  it('보석 반영 위치는 기록과 같이 올라가고, 다른 계정이면 지움', async () => {
    c.eng.setPositions(undefined, { phone: 4, bad: -1 })
    expect(c.eng.absorbedGems()).toEqual({ phone: 4, bad: 0 })
    await c.eng.upload(...A)
    expect(c.save()!.absorbed_gems).toEqual({ phone: 4, bad: 0 })
    c.uid.id = 'other'
    c.eng.setRole(MAIN)
    expect(c.eng.absorbedGems()).toEqual({})
  })

  it('setPositions 는 두 위치를 한 번에 씀 (안 준 쪽은 그대로)', () => {
    let writes = 0
    const real = c.storage.setItem.bind(c.storage)
    c.storage.setItem = (k, v) => {
      if (k === 'ssalmeok:sync') writes++
      real(k, v)
    }
    c.eng.setPositions({ a: { presses: 3, clicks: 1 } }, { a: 2 })
    expect(writes).toBe(1)
    expect([c.eng.absorbed(), c.eng.absorbedGems()]).toEqual([{ a: { presses: 3, clicks: 1 } }, { a: 2 }])
    c.eng.setPositions(undefined, { a: 5 })
    expect([c.eng.absorbed().a.presses, c.eng.absorbedGems()]).toEqual([3, { a: 5 }])
  })

  it('(c) PC 가 올린 농장(서버 작물 구아바, 스킨 xmas, dev debug)을 받아 그대로 다시 올리면 같은 농장', async () => {
    const pc = farm({ coins: 777, exp: 5000, skins: ['green', 'xmas'], skin: 'xmas', dev: 'debug', animals: { cat: 2, unknown_pet: 1 } })
    pc.crops.push({ id: '구아바', level: 7, stage: 2, progress: 0.25 })
    const [, pcFarm] = normalize(5000, pc) // PC 가 정리해 올린 모양
    c.srv.users.get('u1')!.save = pcRow([5000, pcFarm], 3_600_000, c)
    const [d, server] = await c.eng.checkStart(0, newFarm())
    expect(d.action).toBe(DOWNLOAD)
    const got = (await c.eng.download(server))!
    await c.eng.takeOver(...got, { claim: true })
    const s = c.save()!
    expect(s.device_id).toBe(c.eng.deviceId)
    expect(s.farm).toEqual(pcFarm)
    expect(s.total).toBe(5000)
    expect(await recordHash(s.total, s.farm)).toBe(await recordHash(5000, pcFarm))
  })

  it('로그인하지 않았으면 서버를 부르지 않음', async () => {
    c.uid.id = null
    await expect(c.eng.checkStart(...A)).rejects.toBeInstanceOf(AuthError)
    expect(c.srv.requests).toEqual([])
  })

  it('forget: 기기 id 만 남김', async () => {
    await c.eng.upload(...A)
    const dev = c.eng.deviceId
    c.eng.forget()
    expect(stateOf(c.storage)).toEqual({ version: 1, device_id: dev })
  })

  it('report_device 는 os·판을 web 으로', async () => {
    await c.make({ deviceName: '내 폰' }).reportDevice()
    expect(c.srv.devices.at(-1)![1]).toEqual({
      p_device_id: c.eng.deviceId,
      p_device_name: '내 폰',
      p_app_version: VERSION,
      p_os: 'web',
      p_edition: 'web',
    })
  })
})

describe('엔진: 더 새 버전과 저장 막기', () => {
  it('켤 때 서버 기록이 더 새 버전이면 아무것도 하지 않음', async () => {
    c.srv.users.get('u1')!.save = pcRow(B, 3_600_000, c, { app_version: '99.0.0' })
    const [d, server] = await c.eng.checkStart(...A)
    expect([d.action, d.serverVersion]).toEqual([OUTDATED, '99.0.0'])
    expect(server!.total).toBe(200)
    expect(c.writes()).toBe(0)
    expect(stateOf(c.storage)).not.toHaveProperty('last_synced_local_hash')
    expect(c.store.backups()).toEqual([])
  })

  it('올리기·받기·고르기·이어 하기는 먼저 버전을 봄 (ServerNewerError)', async () => {
    c.srv.users.get('u1')!.save = pcRow(B, 3_600_000, c, { app_version: '99.0.0' })
    await expect(c.eng.upload(...A)).rejects.toBeInstanceOf(ServerNewerError)
    await expect(c.eng.download()).rejects.toBeInstanceOf(ServerNewerError)
    await expect(c.eng.resolve(LOCAL, ...A, c.save())).rejects.toBeInstanceOf(ServerNewerError)
    await expect(c.eng.resolve(SERVER, ...A, c.save())).rejects.toBeInstanceOf(ServerNewerError)
    await expect(c.eng.takeOver(...A, { claim: true })).rejects.toBeInstanceOf(ServerNewerError)
    expect(c.writes()).toBe(0)
    expect(c.store.backups()).toEqual([])
    expect(c.eng.halted).toBeNull() // 미리 본 것은 멈춤이 아님 (화면은 'outdated')
  })

  it('(d) save_version_older 로 거절되면 엔진이 멈추고 다시 올리지 않음', async () => {
    c.srv.users.get('u1')!.save = pcRow(B, 3_600_000, c, { app_version: '99.0.0' })
    const e = await c.eng.upload(...A, { checked: null }).catch((x) => x) // 확인과 올리기 사이에 새 버전이 씀
    expect(e).toBeInstanceOf(SaveVersionOlderError)
    expect(e).toBeInstanceOf(ServerNewerError)
    expect(e).not.toBeInstanceOf(MinVersionError)
    expect(e.version).toBe('99.0.0')
    expect(c.eng.halted).toBe(e)
    const before = c.srv.requests.length
    await expect(c.eng.tick(...A, { force: true })).rejects.toBe(e)
    await expect(c.eng.upload(...A)).rejects.toBe(e)
    c.t.now += 120_000
    await expect(c.eng.tick(...A)).rejects.toBe(e)
    expect(c.srv.requests.length).toBe(before) // 서버에 가지 않음
    expect(stateOf(c.storage)).not.toHaveProperty('last_synced_local_hash')
  })

  it('최소 버전보다 낮으면 MinVersionError (멈춤, 로그아웃해도 그대로)', async () => {
    c.srv.appConfig.set('min_app_version', '99.0.0')
    const e = await c.eng.upload(...A).catch((x) => x)
    expect(e).toBeInstanceOf(MinVersionError)
    expect(e.version).toBe('99.0.0')
    c.eng.forget()
    expect(c.eng.halted).toBe(e)
  })

  it('같은 버전·예전 버전 기록은 평소처럼 이어 하기', async () => {
    for (const v of [VERSION, '2.6.0', null]) {
      c.srv.users.get('u1')!.save = pcRow(B, 10_000, c, { app_version: v })
      const [got] = await c.eng.takeOver(...A, { claim: true })
      expect(got![0]).toBe(200)
      expect([c.save()!.device_id, c.save()!.app_version]).toEqual([c.eng.deviceId, VERSION])
    }
  })
})

describe('엔진: 예전 서버 (보석 칸 없음)', () => {
  it('쓰기에서 알면 absorbed_gems 를 빼고 한 번 더, 읽기도 예전 칸으로', async () => {
    c.srv.oldGems = true
    await c.eng.upload(...A)
    expect(c.eng.oldGems).toBe(true)
    const ups = c.srv.requests.filter((r) => r.kind === 'upsert')
    expect(ups).toHaveLength(2)
    expect((ups[1].args as { rows: Row }).rows).not.toHaveProperty('absorbed_gems')
    const fresh = c.make()
    expect((await fresh.fetchServer())!.total).toBe(100)
    expect(fresh.oldGems).toBe(true)
    expect(await fresh.fetchInbox()).toEqual([])
  })

  it('검사 오류(23514)는 예전 서버로 보지 않음 (빼고 다시 올리지 않음)', async () => {
    const api = c.srv.api('u1')
    let posts = 0
    const refusing: Api = {
      ...api,
      upsert: async () => {
        posts++
        throw apiErrorFrom(400, { code: '23514', message: 'new row for relation "saves" violates check constraint "saves_absorbed_gems_object"' })
      },
    }
    const eng = c.make({ api: refusing })
    await expect(eng.upload(...A)).rejects.toBeInstanceOf(ApiError)
    expect(posts).toBe(1)
    expect(eng.oldGems).toBe(false)
  })
})

describe('엔진: 같이 치기', () => {
  it('(a) 터치 30 + 보석 2 -> push_presses(p_presses=30, p_gems=2, p_seq=1). 끊겨도 다시 켜서 같은 seq, 서버 누적은 한 번', async () => {
    c.eng.setRole(HELPER)
    c.eng.count(30, 2)
    expect(stateOf(c.storage).outbox).toEqual({ presses: 30, clicks: 0, gems: 2 }) // 바로 저장
    // 보내는 순간 저장소에 inflight 가 이미 있는지 봄
    const seen: unknown[] = []
    const real = c.srv.rpcs.get('push_presses')!
    c.srv.rpcs.set('push_presses', (a, u) => {
      seen.push(stateOf(c.storage).inflight)
      return real(a, u)
    })
    c.srv.dropPushReply = 1 // 서버는 더했는데 응답을 잃음
    await expect(c.eng.push()).rejects.toBeInstanceOf(ApiError)
    expect(stateOf(c.storage).inflight).toEqual({ seq: 1, presses: 30, clicks: 0, gems: 2 })
    expect(c.eng.unsent()).toEqual({ presses: 30, clicks: 0, gems: 2 })
    const again = c.make() // 다시 켬 (같은 브라우저 저장소)
    expect(await again.push()).toEqual({ presses: 30, clicks: 0, gems: 2 })
    expect(c.srv.pushes.map((p) => [p.p_presses, p.p_gems, p.p_seq])).toEqual([
      [30, 2, 1],
      [30, 2, 1],
    ])
    expect(seen).toEqual([
      { seq: 1, presses: 30, clicks: 0, gems: 2 },
      { seq: 1, presses: 30, clicks: 0, gems: 2 },
    ])
    const box = c.srv.inbox.get('u1')!.get(c.eng.deviceId)!
    expect([box.presses, box.gems]).toEqual([30, 2]) // 한 번만 더함
    expect(again.unsent()).toEqual({ presses: 0, clicks: 0, gems: 0 })
    expect(stateOf(c.storage)).not.toHaveProperty('inflight')
    again.count(1)
    await again.push()
    expect(c.srv.pushes.at(-1)!.p_seq).toBe(2)
  })

  it('보석이 없으면 p_gems 를 보내지 않음, 밀린 것이 없으면 presence 일 때만 0 을 보냄', async () => {
    c.eng.count(5)
    await c.eng.push()
    expect(Object.keys(c.srv.pushes[0]).sort()).toEqual(['p_clicks', 'p_device_id', 'p_device_name', 'p_presses', 'p_seq'])
    await c.eng.push()
    expect(c.srv.pushes).toHaveLength(1)
    await c.eng.push({ presence: true })
    expect(c.srv.pushes.at(-1)).toMatchObject({ p_presses: 0, p_seq: 2 })
  })

  it('p_gems 를 모르는 예전 서버: 횟수는 같은 seq 로 보내고 보석은 버리지 않고 모아 둠', async () => {
    c.srv.oldGems = true
    c.eng.count(5, 2)
    expect(await c.eng.push()).toEqual({ presses: 5, clicks: 0, gems: 0 })
    expect(c.eng.gemsHeld).toBe(true)
    expect(c.srv.pushes).toEqual([expect.not.objectContaining({ p_gems: expect.anything() })])
    expect(c.srv.pushes[0]).toMatchObject({ p_presses: 5, p_seq: 1 })
    expect(c.eng.unsent()).toEqual({ presses: 0, clicks: 0, gems: 2 })
    expect(stateOf(c.storage).outbox).toEqual({ presses: 0, clicks: 0, gems: 2 })
    c.eng.count(3, 1) // 그 뒤로는 보석을 넣지 않고 보냄
    await c.eng.push()
    expect(c.srv.pushes.at(-1)).toEqual(expect.not.objectContaining({ p_gems: expect.anything() }))
    expect(c.eng.unsent().gems).toBe(3)
    // 서버가 고쳐지면 다음에 켠 엔진이 보냄
    c.srv.oldGems = false
    const again = c.make()
    await again.push()
    expect(c.srv.pushes.at(-1)).toMatchObject({ p_presses: 0, p_gems: 3 })
    expect(again.unsent()).toEqual({ presses: 0, clicks: 0, gems: 0 })
  })

  it('보석만 있는데 예전 서버면 보낼 것이 없음 (보석은 남음)', async () => {
    c.srv.oldGems = true
    c.eng.count(0, 4)
    await c.eng.push()
    expect(c.srv.pushes).toEqual([])
    expect(c.eng.unsent().gems).toBe(4)
    expect(stateOf(c.storage)).not.toHaveProperty('inflight')
  })

  it('상태를 잃어 번호가 뒤처지면 서버 번호에 맞춰 다시 보냄', async () => {
    c.srv.rpcs.set('push_presses', (a) => {
      const seq = a.p_seq as number
      c.srv.pushes.push(a)
      if (seq <= 7) return { presses: 70, clicks: 0, seq: 7, applied: false }
      return { presses: 70 + (a.p_presses as number), clicks: 0, seq, applied: true }
    })
    c.eng.count(4)
    expect(await c.eng.push()).toEqual({ presses: 74, clicks: 0, gems: 0 })
    expect(c.srv.pushes.map((p) => p.p_seq)).toEqual([1, 8])
    expect(c.eng.pending({ absorbed: { [c.eng.deviceId]: { presses: 70, clicks: 0 } } })).toBe(4)
  })

  it('pending / pendingGems: 보냈지만 아직 기록에 없는 몫 + 밀린 몫', async () => {
    c.eng.count(10, 3)
    await c.eng.push()
    c.eng.count(2, 1)
    const row = { absorbed: { [c.eng.deviceId]: { presses: 4, clicks: 0 } }, absorbed_gems: { [c.eng.deviceId]: 1 } }
    expect(c.eng.pending(row)).toBe(6 + 2)
    expect(c.eng.pendingGems(row)).toBe(2 + 1)
  })

  it('(b) 주 기기: 우편함의 다른 기기 presses 10·gems 1 흡수 -> 기록 +10·+1, absorbed_gems 같이 올림', async () => {
    const helperStore = new MemoryStorage()
    const helper = c.make({ storage: helperStore, deviceName: '폰 2' })
    await c.eng.upload(...A)
    helper.count(10, 1)
    await helper.push()
    const rows = await c.eng.fetchInbox()
    const [dp, dc, pos] = inboxDelta(rows, c.eng.absorbed())
    const [dg, gpos] = inboxGemDelta(rows, c.eng.absorbedGems())
    expect([dp, dc, dg]).toEqual([10, 0, 1])
    const f = structuredClone(A[1])
    addGems(f, dg)
    f.exp += dp
    c.eng.setPositions(pos, gpos)
    await c.eng.tick(A[0] + dp, f, { force: true })
    const s = c.save()!
    expect([s.total, (s.farm as Farm).gems]).toEqual([110, 1])
    expect(s.absorbed).toEqual({ [helper.deviceId]: { presses: 10, clicks: 0 } })
    expect(s.absorbed_gems).toEqual({ [helper.deviceId]: 1 })
    // 다시 읽어도 더하지 않음
    const rows2 = await c.eng.fetchInbox()
    expect(inboxDelta(rows2, c.eng.absorbed())[0]).toBe(0)
    expect(inboxGemDelta(rows2, c.eng.absorbedGems())[0]).toBe(0)
    // 같이 치는 기기 쪽 화면: 반영됐으므로 pending 0
    expect(helper.pending(s)).toBe(0)
    expect(helper.pendingGems(s)).toBe(0)
  })

  it('touch 와 claim', async () => {
    await c.eng.upload(...A)
    c.t.now += 5_000
    const t = await c.eng.touch()
    expect(t).toBe(c.save()!.updated_at)
    expect(stateOf(c.storage).last_synced_server_updated_at).toBe(t)
    c.srv.users.get('u1')!.save = pcRow(B, 600_000, c, { absorbed: { [c.eng.deviceId]: { presses: 3, clicks: 0 } }, absorbed_gems: { [c.eng.deviceId]: 2 } })
    expect(await c.eng.touch()).toBeNull() // 다른 기기가 이어 받음
    c.eng.count(9)
    const [total] = await c.eng.claim(c.save()!)
    expect(total).toBe(200)
    expect([c.save()!.device_id, c.save()!.total]).toEqual([c.eng.deviceId, 200])
    expect(c.eng.absorbed()).toEqual({ [c.eng.deviceId]: { presses: 3, clicks: 0 } })
    expect(c.save()!.absorbed_gems).toEqual({ [c.eng.deviceId]: 2 })
    expect(c.eng.unsent().presses).toBe(9) // 밀린 것은 그대로 (먼저 보내 두고 반영)
    expect(c.eng.role).toBe(MAIN)
  })

  it('같이 치기로 바뀔 때 올리지 못한 것만 백업, 다른 계정이면 같이 치기 정보를 지움', async () => {
    await c.eng.upload(...A)
    expect(await c.eng.becomeHelper(...A)).toBeNull()
    expect(c.eng.role).toBe(HELPER)
    c.eng.setRole(MAIN)
    expect(await c.eng.becomeHelper(...B)).toMatch(/-local$/)
    c.eng.count(5, 1)
    c.uid.id = 'other'
    c.srv.addUser('other', '남')
    const eng = c.make({ api: c.srv.api('other') })
    await eng.checkStart(...A)
    expect([eng.unsent(), eng.role]).toEqual([{ presses: 0, clicks: 0, gems: 0 }, MAIN])
  })

  it('다른 기기가 60초 전에 씀 -> HELP, 130초 전 -> 같이 치던 기기는 이어 받기 (폰 시계가 5분 빨라도 같음)', async () => {
    const fast = new ServerClock(() => c.t.now + 300_000) // 폰 시계가 5분 빠름
    fast.observe(iso(c.t.now)) // 서버 답으로 맞춤 -> offset -5분
    expect(fast.offset).toBe(-300_000)
    for (const clock of [c.clock, fast]) {
      const st = new MemoryStorage()
      const eng = c.make({ storage: st, clock })
      eng.setRole(HELPER)
      c.srv.users.get('u1')!.save = pcRow(B, 60_000, c)
      const [d1, s1] = await eng.checkStart(...A)
      expect(planStart(d1, s1, eng.role, eng.deviceId, clock.now())).toBe(HELP)
      c.srv.users.get('u1')!.save = pcRow(B, 130_000, c)
      const [d2, s2] = await eng.checkStart(...A)
      expect(planStart(d2, s2, eng.role, eng.deviceId, clock.now())).toBe(RESUME)
    }
  })
})

describe('엔진: 전체 초기화 (번호는 시즌 기계 그대로)', () => {
  it('서버 전체 초기화 뒤(행이 {season} 농장, 주 기기 없음): 이 기기만 지난 번호면 받고, 받은 뒤 이 기기를 주 기기로 적음', async () => {
    await c.eng.checkStart(...A)
    await c.eng.upload(...A)
    c.srv.startSeason()
    // 20270101000000_full_reset.sql 처럼 행을 새 농장으로: farm {season}, 총 입력 0, device_id 없음
    c.srv.users.get('u1')!.save = pcRow([0, { season: 2 } as unknown as Farm], 0, c, { season: 2, device_id: null, device_name: null })
    const played: Rec = [150, farm({ coins: 6, exp: 150, gems: 3, animals: { cat: 1 } })]
    const [d, server] = await c.eng.checkStart(...played)
    expect([d.action, d.stale, d.localReset]).toEqual([DOWNLOAD, false, true])
    const got = (await c.eng.download(server))!
    expect([got[0], got[1].season, got[1].gems, got[1].animals]).toEqual([0, 2, 0, {}])
    const s = c.save()!
    expect([s.season, s.total, s.device_id]).toEqual([2, 0, c.eng.deviceId])
    expect(c.srv.seasonRefusals).toEqual([])
  })

  it('(e) season_changed -> SeasonChangedError, 한 번 다시 판단하면 초기화한 기록으로 올라감', async () => {
    await c.eng.checkStart(...A)
    await c.eng.upload(...A)
    c.srv.startSeason()
    const played: Rec = [150, farm({ coins: 6, exp: 150, gems: 3, animals: { cat: 1 } })]
    const e = await c.eng.tick(...played, { force: true }).catch((x) => x)
    expect(e).toBeInstanceOf(SeasonChangedError)
    expect(e.season).toBe(2)
    expect(c.eng.season).toBe(2)
    expect(c.srv.seasonRefusals).toHaveLength(1)
    // 한 번 다시 판단
    const [d] = await c.eng.checkStart(...played)
    expect(d.action).toBe(UPLOAD)
    expect(d.localReset).toBe(true)
    expect(d.oldSeason).toBe(1)
    const name = c.eng.seasonBackup(d.oldSeason, ...played)
    expect(name).toBe('season-1')
    c.eng.dropUnsent()
    await c.eng.upload(...d.record!)
    const s = c.save()!
    expect([s.season, s.total, (s.farm as Farm).season, (s.farm as Farm).gems, (s.farm as Farm).coins]).toEqual([2, 0, 2, 0, 0]) // 보석도 처음으로
    expect(c.srv.seasonRefusals).toHaveLength(1)
    expect(c.eng.noteSeason(2)).toBe(true)
    expect(c.eng.noteSeason(2)).toBe(false)
  })

  it('지난 번호 서버 기록을 빈 기록으로 받으면 새 농장으로 받고 서버도 새 번호로 다시 올림', async () => {
    c.srv.users.get('u1')!.save = pcRow([5000, farm({ coins: 777, exp: 5000, gems: 42, animals: { cat: 2 } })], 86_400_000 * 30, c)
    c.srv.startSeason()
    const [d, server] = await c.eng.checkStart(0, newFarm())
    expect([d.action, d.stale, d.localReset]).toEqual([DOWNLOAD, true, false])
    const got = (await c.eng.download(server))!
    expect([got[0], got[1].season, got[1].gems, got[1].animals]).toEqual([0, 2, 0, {}]) // 통째로 새 농장
    const s = c.save()!
    expect([s.season, s.total, s.device_id]).toEqual([2, 0, c.eng.deviceId])
    expect(c.srv.seasonRefusals).toEqual([])
  })

  it('새 계정 첫 올리기는 번호만 바꿈', async () => {
    c.srv.startSeason()
    const [d] = await c.eng.checkStart(5000, farm({ coins: 777, exp: 5000 }))
    expect([d.action, d.localReset, d.moved]).toEqual([UPLOAD, false, true])
    await c.eng.upload(...d.record!)
    expect([c.save()!.season, c.save()!.total]).toEqual([2, 5000])
  })

  it('시즌 함수가 없는 서버면 예전처럼 (season 칸을 보내지 않음)', async () => {
    c.srv.rpcs.delete('current_season')
    const [d] = await c.eng.checkStart(...A)
    expect(d.action).toBe(UPLOAD)
    expect(c.eng.season).toBeNull()
    await c.eng.upload(...A)
    expect((c.srv.requests.find((r) => r.kind === 'upsert')!.args as { rows: Row }).rows).not.toHaveProperty('season')
  })

  it('시즌을 읽다가 서버에 닿지 않으면 NetError 그대로', async () => {
    c.srv.rpcs.set('current_season', () => {
      throw new NetError()
    })
    await expect(c.eng.checkStart(...A)).rejects.toBeInstanceOf(NetError)
  })
})

describe('고침 1: 밀린 보석은 주 기기가 될 때 기록에 넣음 (예전 서버: 기록 길)', () => {
  /** 예전 서버에서 같이 치던 기기: 보석 2개가 밀려 있음 (gemsHeld) */
  async function heldHelper(): Promise<SyncEngine> {
    c.srv.oldGems = true
    c.srv.users.get('u1')!.save = pcRow(B, 10_000, c)
    c.eng.setRole(HELPER)
    c.eng.count(5, 2)
    await c.eng.push()
    expect(c.eng.gemsHeld).toBe(true)
    expect(c.eng.unsent()).toEqual({ presses: 0, clicks: 0, gems: 2 })
    return c.eng
  }

  it('예전 서버, 밀린 보석 -> 주 기기가 꺼져 이어 받기(RESUME, push 뒤 claim) -> 서버 농장에 보석, 밀린 몫은 비움', async () => {
    const eng = await heldHelper()
    c.t.now += 130_000 // 주 기기가 꺼짐
    const [d, server] = await eng.checkStart(...B)
    expect(planStart(d, server, eng.role, eng.deviceId, c.clock.now())).toBe(RESUME)
    await eng.push() // 보내지 못한 보석은 그대로
    const [total, f, applied] = await eng.claim(server!)
    // 돌려준 기록에는 없고 세 번째 값으로 알려 줌 (부르는 쪽: 서버 기록으로 바꿔 끼우고 더하고 저장하고 ack)
    expect([total, f.gems, applied]).toEqual([200, 0, 2])
    expect((c.save()!.farm as Farm).gems).toBe(2)
    expect(eng.unsent()).toEqual({ presses: 0, clicks: 0, gems: 0 })
    expect(stateOf(c.storage).outbox).toEqual({ presses: 0, clicks: 0, gems: 0 })
    addGems(f, applied)
    eng.ackAppliedGems(applied)
    // 그 뒤 켤 때 NOTHING 이어도 두 번 넣지 않음
    const [d2] = await eng.checkStart(total, f)
    expect(d2.action).toBe(NOTHING)
    expect((c.save()!.farm as Farm).gems).toBe(2)
  })

  it('claim 올리기가 실패하면 밀린 보석은 그대로 남음 (다음에 다시)', async () => {
    const eng = await heldHelper()
    const stale = { ...c.save()!, updated_at: iso(T0 - 99_000) } // 그 사이 다른 기기가 씀
    await expect(eng.claim(stale)).rejects.toBeInstanceOf(LeaseLostError)
    expect(eng.unsent().gems).toBe(2)
    expect(stateOf(c.storage).outbox).toMatchObject({ gems: 2 })
    expect(stateOf(c.storage).gem_fold).toBeUndefined() // 서버가 거절: 들어가지 않았음을 앎
    expect((c.save()!.farm as Farm).gems).toBe(0)
    c.srv.offline = true
    await expect(eng.claim(c.save()!)).rejects.toBeInstanceOf(NetError)
    expect(eng.unsent().gems).toBe(2)
    c.srv.offline = false
    const [, f, applied] = await eng.claim(c.save()!) // 표시가 남아 있어도 서버 행이 그대로라 안 들어갔음을 알고 한 번 넣음
    expect([f.gems, applied, (c.save()!.farm as Farm).gems, eng.unsent().gems]).toEqual([0, 2, 2, 0])
  })

  it('켤 때 NOTHING·받기는 밀린 보석을 지우지 않고, takeOver(claim)·resolve(LOCAL) 가 넣어 올림', async () => {
    const eng = await heldHelper()
    await eng.download()
    expect(eng.heldGems()).toBe(2)
    const [d] = await eng.checkStart(...B)
    expect(d.action).not.toBe(UPLOAD)
    expect(eng.heldGems()).toBe(2)
    const [got, , applied] = await eng.takeOver(...B, { claim: true })
    expect([got![1].gems, applied, (c.save()!.farm as Farm).gems, eng.heldGems()]).toEqual([0, 2, 2, 0])
    const live = withGems(got![1], applied)
    eng.ackAppliedGems(applied)
    // resolve(LOCAL): 화면 기록은 그대로(null), 넣은 보석만 알려 줌
    eng.count(0, 3)
    c.srv.users.get('u1')!.save = pcRow(A, 3_600_000, c)
    const [rec, , n] = await eng.resolve(LOCAL, got![0], live, c.save())
    expect([rec, n, (c.save()!.farm as Farm).gems, eng.heldGems()]).toEqual([null, 3, 5, 0])
    addGems(live, n)
    eng.ackAppliedGems(n)
    const [none, , zero] = await eng.resolve(LOCAL, got![0], live, c.save())
    expect([none, zero, (c.save()!.farm as Farm).gems]).toEqual([null, 0, 5]) // 밀린 보석이 없으면 0
  })

  it('예전 서버: 주 기기 켤 때 NOTHING 이어도 밀린 보석이 있으면 UPLOAD, 올리면 넣어지고 tick 도 넣어 올림', async () => {
    c.eng.gemsHeld = true // 예전 서버라는 것을 앎
    await c.eng.upload(...A)
    c.eng.count(0, 2) // 예: 같이 치다 남은 보석
    const [d] = await c.eng.checkStart(...A)
    expect([d.action, d.moved, d.record?.[1].gems ?? 0]).toEqual([UPLOAD, false, 0]) // 기록은 바꾸지 않음 (보석은 upload 가 넣음)
    expect(c.eng.heldGems()).toBe(2) // 올리기 전에는 그대로
    await c.eng.upload(...A)
    expect([(c.save()!.farm as Farm).gems, c.eng.heldGems(), c.eng.appliedGems()]).toEqual([2, 0, 2])
    const live = withGems(A[1], c.eng.appliedGems())
    c.eng.ackAppliedGems(2)
    // tick: 기록이 같아도 밀린 보석을 넣어 올리고 넣은 수만 알려 줌
    c.eng.count(0, 1)
    const t = await c.eng.tick(A[0], live, { force: true })
    expect([t.action, t.heldGemsApplied, t.record, (c.save()!.farm as Farm).gems, c.eng.heldGems()]).toEqual([UPLOAD, 1, null, 3, 0])
    addGems(live, t.heldGemsApplied)
    c.eng.ackAppliedGems(t.heldGemsApplied)
    expect((await c.eng.tick(A[0], live, { force: true })).action).toBe(NOTHING)
  })

  it('upload 의 counted 는 보석을 빼지 않음 (예전 서버면 보석은 upload 가 저절로 넣음)', async () => {
    c.eng.count(4, 2)
    await c.eng.upload(...A, { counted: { presses: 4, clicks: 0 } })
    expect(c.eng.unsent()).toEqual({ presses: 0, clicks: 0, gems: 2 }) // 보석 칸이 있는 서버면 기록에 넣지 않음 (우편함 길)
    expect((c.save()!.farm as Farm).gems).toBe(0)
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    expect([(c.save()!.farm as Farm).gems, c.eng.unsent().gems, c.eng.appliedGems()]).toEqual([2, 0, 2])
  })
})

describe('고침 2차: 밀린 보석은 화면 기록에 더하기만, 계정 확인', () => {
  /** 서버에 쓰기(update / upsert)가 나가기 바로 전에 during 을 부르는 Api (올리는 동안 키를 친 흉내) */
  function slowWrites(api: Api, during: () => void): Api {
    return new Proxy(api, {
      get(target, key, recv) {
        const v = Reflect.get(target, key, recv)
        if ((key === 'update' || key === 'upsert') && typeof v === 'function') {
          return async (...args: unknown[]) => {
            during()
            return v.apply(target, args)
          }
        }
        return typeof v === 'function' ? v.bind(target) : v
      },
    })
  }

  it('tick 이 올리는 동안 친 키 입력은 약속(보석만 더하기)을 따르면 남고, 다음 tick 에 올라감', async () => {
    // 화면 기록 (부르는 쪽의 Game): 올리는 동안 키 입력 7번이 들어옴
    const live = { total: A[0], farm: structuredClone(A[1]) }
    let typing = false
    const eng = c.make({
      api: slowWrites(c.srv.api('u1'), () => {
        if (!typing) return
        typing = false
        live.total += 7
        live.farm.exp += 7
      }),
    })
    eng.gemsHeld = true // 기록 길
    await eng.upload(live.total, live.farm)
    eng.count(0, 2) // 서버가 받은 적 없는 보석
    typing = true
    const t = await eng.tick(live.total, structuredClone(live.farm), { force: true })
    expect([t.action, t.heldGemsApplied, t.record, t.moved]).toEqual([UPLOAD, 2, null, false])
    addGems(live.farm, t.heldGemsApplied) // 약속: 더하기만 (기록을 바꿔 끼우지 않음) -> 저장 -> ack
    eng.ackAppliedGems(t.heldGemsApplied)
    expect([live.total, live.farm.exp, live.farm.gems]).toEqual([107, 107, 2]) // 올리는 동안 친 7번이 남음
    expect([c.save()!.total, (c.save()!.farm as Farm).gems]).toEqual([100, 2]) // 서버에는 아직 7번 전 기록 + 보석
    const t2 = await eng.tick(live.total, live.farm, { force: true })
    expect([t2.action, t2.heldGemsApplied]).toEqual([UPLOAD, 0])
    expect([c.save()!.total, (c.save()!.farm as Farm).exp, (c.save()!.farm as Farm).gems]).toEqual([107, 107, 2]) // 두 번 넣지 않음
    expect((await eng.tick(live.total, live.farm, { force: true })).action).toBe(NOTHING)
  })

  it('넣은 보석을 화면에 더하지 않고(ack 도 없이) 그 기록을 그대로 올려도 두 번 들어가거나 사라지지 않음', async () => {
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    const [d] = await c.eng.checkStart(...A)
    expect(d.action).toBe(UPLOAD)
    await c.eng.upload(...A) // 더하지도 ack 하지도 않음
    expect((c.save()!.farm as Farm).gems).toBe(2)
    await c.eng.upload(...A) // 화면 기록(보석 0)을 다시 올려도 서버 보석은 2 그대로
    expect((c.save()!.farm as Farm).gems).toBe(2)
    const t = await c.eng.tick(...A, { force: true })
    expect([t.heldGemsApplied, (c.save()!.farm as Farm).gems]).toEqual([2, 2]) // 아직 더할 것으로 알려 줌
    const live = withGems(A[1], 2)
    c.eng.ackAppliedGems(2)
    expect([(await c.eng.tick(A[0], live, { force: true })).action, c.eng.appliedGems()]).toEqual([NOTHING, 0])
    expect((c.save()!.farm as Farm).gems).toBe(2)
  })

  it('넣은 보석을 화면에 더하지 않은 채 서버 기록을 받으면(download·claim) 다시 넣지 않음', async () => {
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    await c.eng.upload(...A) // 서버 2, 화면에 더할 것 2 (안 더함)
    const got = (await c.eng.download())!
    expect([got[1].gems, c.eng.appliedGems()]).toEqual([2, 0]) // 받은 기록에 이미 있음
    await c.eng.upload(...got)
    expect((c.save()!.farm as Farm).gems).toBe(2)
    c.eng.count(0, 1)
    await c.eng.upload(...got) // 서버 3, 더할 것 1
    const [, f, applied] = await c.eng.claim(c.save()!)
    expect([f.gems, applied, (c.save()!.farm as Farm).gems]).toEqual([3, 0, 3])
  })

  it('tick 은 계정을 먼저 확인: 계정 A 의 밀린 보석이 계정 B 기록에 들어가지 않음', async () => {
    await c.eng.upload(...A)
    c.eng.count(3, 2) // 계정 u1 의 밀린 키 입력·보석
    c.uid.id = 'other' // 같은 브라우저에서 다른 계정으로 로그인
    c.srv.addUser('other', '남')
    const eng = c.make({ api: c.srv.api('other') })
    eng.gemsHeld = true // 기록 길이어도
    expect(eng.heldGems()).toBe(2) // 아직 확인 전
    const t = await eng.tick(...B, { force: true })
    expect([t.action, t.heldGemsApplied]).toEqual([UPLOAD, 0])
    const other = c.srv.users.get('other')!.save!
    expect([other.total, (other.farm as Farm).gems]).toEqual([200, 0])
    expect(eng.unsent()).toEqual({ presses: 0, clicks: 0, gems: 0 })
    expect(c.srv.inbox.get('other')).toBeUndefined() // 우편함 길로도 보내지 않음
    expect((c.save()!.farm as Farm).gems).toBe(0) // 계정 u1 의 기록도 그대로
  })
})

describe('고침 3차: 보석 넣기를 정확히 한 번만, 계정 확인 넓힘', () => {
  /** 주 기기 화면 쪽이 하는 우편함 반영 흉내: 더할 보석을 돌려주고 반영 위치를 적음 */
  async function absorbGems(eng: SyncEngine): Promise<number> {
    const rows = await eng.fetchInbox()
    const [dg, pos] = inboxGemDelta(rows, eng.absorbedGems())
    eng.setPositions(undefined, pos)
    return dg
  }

  /** 서버에 쓰기(update / upsert)가 서버에 닿기 전에 n 번 NetError 인 Api (쓰기가 들어가지 않은 채 끊김) */
  function failWrites(api: Api, n: number): Api {
    let left = n
    return new Proxy(api, {
      get(target, key, recv) {
        const v = Reflect.get(target, key, recv)
        if ((key === 'update' || key === 'upsert') && typeof v === 'function') {
          return async (...args: unknown[]) => {
            if (left > 0) {
              left--
              throw new NetError()
            }
            return v.apply(target, args)
          }
        }
        return typeof v === 'function' ? v.bind(target) : v
      },
    })
  }

  it('보석 칸이 있는 서버: 밀린 보석은 우편함 길로 (기록에 넣지 않음), 올리기 응답을 잃고 DOWNLOAD 여도 한 번만', async () => {
    await c.eng.upload(...A)
    c.eng.count(5, 2) // 주 기기에 남은 보석 2 (키 입력 5 는 부르는 쪽 몫)
    const live = structuredClone(A)
    c.srv.dropSaveReply = 1 // 올리기 응답을 잃음
    live[0] += 1
    live[1].exp += 1 // 바뀐 기록이라 올림
    await expect(c.eng.tick(...live, { force: true })).rejects.toBeInstanceOf(NetError)
    const row = c.srv.inbox.get('u1')!.get(c.eng.deviceId)!
    expect([row.presses, row.gems]).toEqual([0, 2]) // 보석만 보냄
    expect([(c.save()!.farm as Farm).gems, c.eng.heldGems(), stateOf(c.storage).gem_fold]).toEqual([0, 0, undefined])
    // 다시 켬: 서버가 바뀌었고 이 기록은 기준 그대로 -> DOWNLOAD
    const eng = c.make()
    const [d, server] = await eng.checkStart(...A)
    expect(d.action).toBe(DOWNLOAD)
    const got = (await eng.download(server))!
    addGems(got[1], eng.appliedGems())
    addGems(got[1], await absorbGems(eng)) // 주 기기가 우편함을 반영
    expect(got[1].gems).toBe(2)
    await eng.upload(...got)
    expect([await absorbGems(eng), (c.save()!.farm as Farm).gems]).toEqual([0, 2]) // 다시 읽어도 더하지 않음
    // push 응답을 잃어도 같은 seq 로 다시 보내 한 번만
    eng.count(0, 3)
    c.srv.dropPushReply = 1
    // (고침 4차: 보석 보내기 실패는 던지지 않고 pushError 로 알림, 올리기는 그대로)
    expect((await eng.tick(...got, { force: true })).pushError).toBeInstanceOf(ApiError)
    await eng.tick(...got, { force: true })
    expect(c.srv.inbox.get('u1')!.get(eng.deviceId)!.gems).toBe(5)
    expect(await absorbGems(eng)).toBe(3)
  })

  it('예전 서버: 넣어 올린 응답을 잃고 DOWNLOAD -> 서버 해시가 같으면 들어간 것으로 보고 두 번 넣지 않음', async () => {
    c.srv.oldGems = true
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    c.srv.dropSaveReply = 1
    await expect(c.eng.upload(...A)).rejects.toBeInstanceOf(NetError)
    expect((c.save()!.farm as Farm).gems).toBe(2) // 서버에는 들어감
    expect(stateOf(c.storage).gem_fold).toMatchObject({ gems: 2 })
    expect(c.eng.heldGems()).toBe(2) // 결과를 모르니 아직 그대로
    const eng = c.make() // 다시 켬 (예전 서버라는 것은 아직 모름)
    const [d, server] = await eng.checkStart(...A)
    expect(d.action).toBe(DOWNLOAD)
    expect([eng.heldGems(), stateOf(c.storage).gem_fold]).toEqual([0, undefined])
    const got = (await eng.download(server))!
    expect([got[1].gems, eng.appliedGems()]).toEqual([2, 0])
    await eng.upload(...got)
    eng.gemsHeld = true
    await eng.tick(...got, { force: true })
    expect([(c.save()!.farm as Farm).gems, eng.droppedGems]).toEqual([2, 0])
  })

  it('예전 서버: 넣어 올린 응답을 잃은 뒤 바로 다시 올려도(tick) 먼저 정하므로 두 번 넣지 않음', async () => {
    c.srv.oldGems = true
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    c.srv.dropSaveReply = 1
    await expect(c.eng.tick(...A, { force: true })).rejects.toBeInstanceOf(NetError)
    const t = await c.eng.tick(...A, { force: true }) // 화면 기록은 아직 보석 0
    expect([t.heldGemsApplied, (c.save()!.farm as Farm).gems, c.eng.heldGems(), c.eng.droppedGems]).toEqual([2, 2, 0, 0])
  })

  it('예전 서버: 응답을 잃었는데 쓰기가 들어가지 않았으면 다음 올리기에서 정확히 한 번 넣음', async () => {
    c.srv.oldGems = true
    const eng = c.make({ api: failWrites(c.srv.api('u1'), 0) })
    eng.gemsHeld = true
    await eng.upload(...A)
    eng.count(0, 2)
    const broken = c.make({ api: failWrites(c.srv.api('u1'), 1) })
    broken.gemsHeld = true
    await expect(broken.upload(...A)).rejects.toBeInstanceOf(NetError)
    expect([(c.save()!.farm as Farm).gems, stateOf(c.storage).gem_fold]).toMatchObject([0, { gems: 2 }])
    const again = c.make()
    again.gemsHeld = true
    const t = await again.tick(...A, { force: true })
    expect([t.action, t.heldGemsApplied, (c.save()!.farm as Farm).gems, again.heldGems(), again.droppedGems]).toEqual([UPLOAD, 2, 2, 0, 0])
    const live = withGems(A[1], 2)
    again.ackAppliedGems(2)
    expect((await again.tick(A[0], live, { force: true })).action).toBe(NOTHING)
    expect((c.save()!.farm as Farm).gems).toBe(2)
  })

  it('예전 서버: 응답을 잃은 뒤 다른 기기가 기록을 써서 알 수 없으면 버리고 기록을 남김 (판정 14)', async () => {
    c.srv.oldGems = true
    const logs: string[] = []
    const eng = c.make({ api: c.srv.api('u1') })
    eng.gemsHeld = true
    await eng.upload(...A)
    eng.count(0, 2)
    c.srv.dropSaveReply = 1
    await expect(eng.upload(...A)).rejects.toBeInstanceOf(NetError)
    // 그 사이 PC 가 이어 받아 다른 기록을 씀 (보석 7)
    c.t.now += 200_000
    c.srv.users.get('u1')!.save = pcRow([300, farm({ exp: 300, gems: 7 })], 1_000, c)
    const again = new SyncEngine({
      api: c.srv.api('u1'),
      userId: () => c.uid.id,
      store: new SyncStore(c.storage, { uuid: () => 'never', now: () => c.t.now }),
      clock: c.clock,
      log: (m) => logs.push(m),
    })
    await again.checkStart(...A)
    expect([again.heldGems(), again.droppedGems, stateOf(c.storage).gem_fold]).toEqual([0, 2, undefined])
    expect(logs).toHaveLength(1)
    expect(logs[0]).toContain('보석 2개')
    const got = (await again.download())!
    again.gemsHeld = true
    await again.upload(...got)
    expect((c.save()!.farm as Farm).gems).toBe(7) // 다시 넣지 않음
  })

  it('예전 서버: 알 수 없는 표시가 남은 채 바로 올려도(resolve LOCAL) 먼저 정해 버림 (다른 기기가 받아 간 보석을 또 넣지 않음)', async () => {
    c.srv.oldGems = true
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    c.srv.dropSaveReply = 1
    await expect(c.eng.upload(...A)).rejects.toBeInstanceOf(NetError)
    // PC 가 그 기록(보석 2 들어 있음)을 받아 이어서 씀
    c.t.now += 200_000
    c.srv.users.get('u1')!.save = pcRow([150, farm({ exp: 150, gems: 2 })], 1_000, c)
    const [rec, , n] = await c.eng.resolve(LOCAL, 150, farm({ exp: 150, gems: 2 }), c.save())
    expect([rec, n, c.eng.droppedGems, (c.save()!.farm as Farm).gems]).toEqual([null, 0, 2, 2])
  })

  it('claim·download 는 먼저 계정을 확인: 서버 행의 반영 위치를 그대로 이어 올림 (다른 계정 흔적이 지우지 않음)', async () => {
    const pos = { absorbed: { pad: { presses: 9, clicks: 1 } }, absorbed_gems: { pad: 4 } }
    // 이 브라우저에 다른 계정이 쓰던 같이 치기 정보가 남아 있음
    c.storage.setItem('ssalmeok:sync', JSON.stringify({ ...stateOf(c.storage), multi_user: 'someone', absorbed: { x: { presses: 1, clicks: 0 } } }))
    c.srv.users.get('u1')!.save = pcRow(B, 600_000, c, pos)
    const eng = c.make()
    await eng.claim(c.save()!)
    expect([c.save()!.absorbed, c.save()!.absorbed_gems]).toEqual([pos.absorbed, pos.absorbed_gems])
    // download 뒤 올리기도 같음
    c.storage.setItem('ssalmeok:sync', JSON.stringify({ ...stateOf(c.storage), multi_user: 'someone' }))
    c.srv.users.get('u1')!.save = pcRow(B, 600_000, c, pos)
    const eng2 = c.make()
    const got = (await eng2.download())!
    await eng2.upload(...got)
    expect([c.save()!.absorbed, c.save()!.absorbed_gems]).toEqual([pos.absorbed, pos.absorbed_gems])
    // takeOver·resolve 도 계정 확인부터 (다른 계정의 밀린 보석을 넣지 않음)
    c.storage.setItem('ssalmeok:sync', JSON.stringify({ ...stateOf(c.storage), multi_user: 'someone', outbox: { presses: 0, clicks: 0, gems: 6 } }))
    const eng3 = c.make()
    eng3.gemsHeld = true
    const [, , n] = await eng3.takeOver(...B, { claim: true })
    expect([n, eng3.heldGems(), (c.save()!.farm as Farm).gems]).toEqual([0, 0, 0])
    c.storage.setItem('ssalmeok:sync', JSON.stringify({ ...stateOf(c.storage), multi_user: 'someone', outbox: { presses: 0, clicks: 0, gems: 6 } }))
    const eng4 = c.make()
    eng4.gemsHeld = true
    const [, , n4] = await eng4.resolve(LOCAL, ...B, c.save())
    expect([n4, (c.save()!.farm as Farm).gems]).toEqual([0, 0])
  })

  it('countOwn: 다른 계정의 밀린 몫을 먼저 지우고 이 계정으로 셈 (다음 서버 일의 계정 확인이 지우지 않음)', async () => {
    c.storage.setItem('ssalmeok:sync', JSON.stringify({ ...stateOf(c.storage), multi_user: 'someone', outbox: { presses: 0, clicks: 0, gems: 6 } }))
    const eng = c.make()
    eng.countOwn(0, 3)
    expect(eng.unsent().gems).toBe(3) // 다른 계정의 6 은 지움
    await eng.push()
    expect(c.srv.inbox.get('u1')?.get(eng.deviceId)).toMatchObject({ gems: 3 })
    expect(eng.unsent().gems).toBe(0)
  })

  it('넣은 보석은 ack 전까지 남음: 더하고 저장하기 전에 꺼져도 다음에 다시 알려 주고 서버에서 빠지지 않음', async () => {
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    const t = await c.eng.tick(...A, { force: true })
    expect(t.heldGemsApplied).toBe(2)
    expect(stateOf(c.storage).gems_owed).toBe(2) // 알려 줬어도 저장된 채 남음
    // 화면 쪽이 더하고 저장하기 전에 꺼짐 -> 다시 켬 (게임 기록은 보석 0 그대로)
    const eng = c.make()
    eng.gemsHeld = true
    expect(eng.appliedGems()).toBe(2)
    const t2 = await eng.tick(A[0], A[1], { force: true })
    expect([t2.heldGemsApplied, (c.save()!.farm as Farm).gems]).toEqual([2, 2]) // 서버에서 빠지지 않음
    // 이번엔 약속대로: 더함 -> 저장 -> ack
    const live = withGems(A[1], 2)
    eng.ackAppliedGems(t2.heldGemsApplied)
    expect([eng.appliedGems(), stateOf(c.storage).gems_owed]).toEqual([0, undefined])
    expect((await eng.tick(A[0], live, { force: true })).action).toBe(NOTHING)
    // ack 는 남은 수까지만 뺌
    eng.ackAppliedGems(5)
    expect(eng.appliedGems()).toBe(0)
  })
})

describe('고침 4차: 보내던 보석 묶음 지키기, 켜 있음 알림 뒤에도 판정', () => {
  /** 주 기기 화면 쪽이 하는 우편함 반영 흉내: 더할 보석을 돌려주고 반영 위치를 적음 */
  async function absorbGems(eng: SyncEngine): Promise<number> {
    const rows = await eng.fetchInbox()
    const [dg, pos] = inboxGemDelta(rows, eng.absorbedGems())
    eng.setPositions(undefined, pos)
    return dg
  }

  /** 고른 함수만 막는 Api: 쓰기(update / upsert)는 서버에 닿기 전 NetError (writes 번), push_presses 는 pushDown 동안 NetError */
  function flaky(api: Api, o: { writes?: number; pushDown?: { on: boolean } } = {}): Api {
    let left = o.writes ?? 0
    return new Proxy(api, {
      get(target, key, recv) {
        const v = Reflect.get(target, key, recv)
        if (typeof v !== 'function') return v
        if (key === 'update' || key === 'upsert') {
          return async (...args: unknown[]) => {
            if (left > 0) {
              left--
              throw new NetError()
            }
            return v.apply(target, args)
          }
        }
        if (key === 'rpc') {
          return async (...args: unknown[]) => {
            if (args[0] === 'push_presses' && o.pushDown?.on) throw new NetError()
            return v.apply(target, args)
          }
        }
        return v.bind(target)
      },
    })
  }

  const inbox = (eng: SyncEngine) => c.srv.inbox.get('u1')?.get(eng.deviceId) ?? null

  it('주 기기의 보석만 든 보내는 중 묶음은 다시 켜서 NOTHING 이어도 남고, 같은 seq 로 다시 보내 정확히 한 번 (못 받음 / 받았는데 응답 잃음)', async () => {
    // (1) 서버가 못 받음: 보내다 끊기고 탭이 닫힘
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    c.srv.offline = true
    await expect(c.eng.tick(...A, { force: true })).rejects.toBeInstanceOf(NetError)
    c.srv.offline = false
    expect(stateOf(c.storage).inflight).toMatchObject({ seq: 1, gems: 2 })
    const e2 = c.make()
    const [d] = await e2.checkStart(...A)
    expect(d.action).toBe(NOTHING)
    expect(stateOf(c.storage).inflight).toEqual({ seq: 1, presses: 0, clicks: 0, gems: 2 }) // 지우지 않음
    expect(e2.unsent().gems).toBe(2)
    await e2.tick(...A, { force: true })
    expect([inbox(e2)!.gems, inbox(e2)!.seq, e2.unsent().gems]).toEqual([2, 1, 0])
    expect(await absorbGems(e2)).toBe(2)
    // (2) 서버는 받았는데 응답을 잃음 -> 다시 켜서 같은 seq 로 보내도 더하지 않음
    e2.count(0, 3)
    c.srv.dropPushReply = 1
    expect((await e2.tick(...A, { force: true })).pushError).toBeInstanceOf(ApiError)
    const e3 = c.make()
    expect((await e3.checkStart(...A))[0].action).toBe(NOTHING)
    expect(e3.unsent().gems).toBe(3)
    await e3.tick(...A, { force: true })
    expect(c.srv.pushes.map((p) => [p.p_gems, p.p_seq])).toEqual([
      [2, 1],
      [3, 2],
      [3, 2],
    ])
    expect([inbox(e3)!.gems, await absorbGems(e3), e3.unsent().gems]).toEqual([5, 3, 0])
  })

  it('받기(download)도 보내는 중인 보석은 남기고, 그 뒤 주 기기가 같은 seq 로 보냄', async () => {
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    c.srv.offline = true
    await expect(c.eng.tick(...A, { force: true })).rejects.toBeInstanceOf(NetError)
    c.srv.offline = false
    c.t.now += 200_000
    c.srv.users.get('u1')!.save = pcRow(B, 150_000, c) // 그 사이 PC 가 씀
    const e2 = c.make()
    const [d, server] = await e2.checkStart(...A)
    expect(d.action).toBe(DOWNLOAD)
    const got = (await e2.download(server))!
    expect(stateOf(c.storage).inflight).toEqual({ seq: 1, presses: 0, clicks: 0, gems: 2 })
    await e2.upload(...got)
    await e2.tick(...got, { force: true })
    expect([inbox(e2)!.gems, await absorbGems(e2)]).toEqual([2, 2])
  })

  it('같이 치던 묶음을 버릴 때(dropUnsent) 키 입력은 버리고 보석만 같은 seq 로, 보석이 없으면 그 seq 를 다시 쓰지 않음', async () => {
    c.eng.setRole(HELPER)
    c.eng.count(30, 2)
    c.srv.offline = true
    await expect(c.eng.push()).rejects.toBeInstanceOf(NetError)
    c.srv.offline = false
    c.eng.dropUnsent()
    expect(c.eng.unsent()).toEqual({ presses: 0, clicks: 0, gems: 2 })
    await c.eng.push()
    expect(c.srv.pushes.map((p) => [p.p_presses, p.p_gems, p.p_seq])).toEqual([[0, 2, 1]])
    // 키 입력만 든 묶음: 서버는 받았는데 응답을 잃음 -> 버림. 다음 보석 묶음은 새 번호라 무시되지 않음
    c.eng.count(40, 0)
    c.srv.dropPushReply = 1
    await expect(c.eng.push()).rejects.toBeInstanceOf(ApiError)
    c.eng.dropUnsent()
    expect(stateOf(c.storage).inflight).toBeUndefined()
    c.eng.count(0, 3)
    await c.eng.push()
    expect(c.srv.pushes.map((p) => [p.p_presses, p.p_gems ?? 0, p.p_seq]).slice(1)).toEqual([
      [40, 0, 2],
      [0, 3, 3],
    ])
    expect([inbox(c.eng)!.presses, inbox(c.eng)!.gems]).toEqual([40, 5])
  })

  it('예전 서버로 알아도 보내던 보석 묶음은 한 번 보내 보고, 함수를 몰라 돌아오면 기록 길로 정확히 한 번 넣음', async () => {
    c.srv.oldGems = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    c.srv.offline = true
    await expect(c.eng.push({ gemsOnly: true })).rejects.toBeInstanceOf(NetError) // 예전 서버인지 알기 전에 끊김
    c.srv.offline = false
    const e2 = c.make()
    expect((await e2.checkStart(...A))[0].action).toBe(NOTHING)
    expect([e2.oldGems, e2.unsent().gems]).toEqual([true, 2])
    const t = await e2.tick(...A, { force: true })
    expect([t.action, t.heldGemsApplied, (c.save()!.farm as Farm).gems, e2.unsent().gems]).toEqual([UPLOAD, 2, 2, 0])
  })

  it('예전 서버: 넣기가 안 들어간 뒤 이 기기의 켜 있음(touch)이 시각만 옮겨도 버리지 않고 정확히 한 번 넣음', async () => {
    c.srv.oldGems = true
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    const broken = c.make({ api: flaky(c.srv.api('u1'), { writes: 1 }) })
    broken.gemsHeld = true
    await expect(broken.upload(...A)).rejects.toBeInstanceOf(NetError)
    expect([(c.save()!.farm as Farm).gems, stateOf(c.storage).gem_fold]).toMatchObject([0, { gems: 2 }])
    c.t.now += 30_000
    const t = await broken.touch() // 30초마다 '켜 있음'
    expect(t).toBe(c.save()!.updated_at)
    expect(stateOf(c.storage).gem_fold).toMatchObject({ touched: t })
    const e2 = c.make()
    const [d] = await e2.checkStart(...A)
    expect([d.action, e2.droppedGems, e2.heldGems()]).toEqual([UPLOAD, 0, 2]) // 안 들어감으로 정함 (버리지 않음)
    await e2.upload(...A)
    expect([(c.save()!.farm as Farm).gems, e2.appliedGems(), e2.droppedGems]).toEqual([2, 2, 0])
  })

  it('예전 서버: 넣기가 들어갔는데 응답을 잃고 그 뒤 touch 해도 해시로 들어감으로 정해 두 번 넣지 않음', async () => {
    c.srv.oldGems = true
    c.eng.gemsHeld = true
    await c.eng.upload(...A)
    c.eng.count(0, 2)
    c.srv.dropSaveReply = 1
    await expect(c.eng.upload(...A)).rejects.toBeInstanceOf(NetError)
    expect((c.save()!.farm as Farm).gems).toBe(2)
    c.t.now += 30_000
    await c.eng.touch()
    const e2 = c.make()
    const [d] = await e2.checkStart(...A)
    expect([e2.heldGems(), e2.appliedGems(), e2.droppedGems]).toEqual([0, 2, 0])
    expect(d.action).toBe(UPLOAD) // 화면에 더할 보석이 있어 올림 (같은 2개를 다시 넣어 서버 그대로)
    await e2.upload(...A)
    expect([(c.save()!.farm as Farm).gems, e2.appliedGems()]).toEqual([2, 2])
  })

  it('주 기기: 보석 보내기가 실패해도 키 입력 올리기는 하고 오류는 pushError 로, 보석은 다음 tick 에 같은 seq 로', async () => {
    const down = { on: true }
    const eng = c.make({ api: flaky(c.srv.api('u1'), { pushDown: down }) })
    await eng.upload(...A)
    eng.count(5, 2)
    const live: Rec = [A[0] + 5, farm({ ...A[1] })]
    const d = await eng.tick(...live, { force: true, counted: { presses: 5 } })
    expect(d.action).toBe(UPLOAD)
    expect(d.pushError).toBeInstanceOf(NetError)
    expect([c.save()!.total, eng.unsent()]).toEqual([105, { presses: 0, clicks: 0, gems: 2 }])
    down.on = false
    const d2 = await eng.tick(...live, { force: true })
    expect([d2.action, d2.pushError]).toEqual([NOTHING, undefined])
    expect(c.srv.pushes.map((p) => [p.p_gems, p.p_seq])).toEqual([[2, 1]])
    expect(await absorbGems(eng)).toBe(2)
  })

  it('주 기기에 같이 치던 때의 키 입력 묶음이 남아도 보석은 감: 키 입력은 다시 보내지 않고 보석만 같은 seq 로 (받은 경우도 한 번)', async () => {
    for (const received of [false, true]) {
      c = setup()
      await c.eng.upload(...A)
      c.eng.setRole(HELPER)
      c.eng.count(30, 1)
      if (received) c.srv.dropPushReply = 1
      else c.srv.offline = true
      await expect(c.eng.push()).rejects.toThrow()
      c.srv.offline = false
      c.eng.setRole(MAIN) // 이어 받음 (claim 약속: 남은 키 입력 30 은 부르는 쪽이 기록에 더함)
      c.eng.count(0, 2)
      const live: Rec = [A[0] + 30, farm({ ...A[1] })]
      const d = await c.eng.tick(...live, { force: true })
      expect([d.action, d.pushError]).toEqual([UPLOAD, undefined])
      const row = inbox(c.eng)!
      expect([row.presses, row.gems, c.eng.unsent()]).toEqual([received ? 30 : 0, 3, { presses: 0, clicks: 0, gems: 0 }])
      expect(c.srv.pushes.filter((p) => p.p_seq === 1).every((p) => p.p_gems === 1)).toBe(true)
      expect(await absorbGems(c.eng)).toBe(3)
    }
  })
})

describe('고침 2·3: 저장소에 못 쓰면 덮어쓰거나 보내지 않음', () => {
  function failing() {
    const st = new FailingStorage()
    const eng = c.make({ storage: st })
    return { st, eng }
  }

  it('백업을 못 남기면 resolve(SERVER)·resolve(LOCAL)·takeOver·becomeHelper·seasonBackup 이 StoreError, 기록은 그대로', async () => {
    const { st, eng } = failing()
    c.srv.users.get('u1')!.save = pcRow(B, 3_600_000, c)
    const [, server] = await eng.checkStart(...A)
    st.fail.add('ssalmeok:backups')
    const before = JSON.stringify(stateOf(st))
    await expect(eng.resolve(SERVER, ...A, server)).rejects.toBeInstanceOf(StoreError)
    await expect(eng.resolve(LOCAL, ...A, server)).rejects.toBeInstanceOf(StoreError)
    await expect(eng.takeOver(...A, { claim: true })).rejects.toBeInstanceOf(StoreError)
    expect(() => eng.seasonBackup(1, ...A)).toThrow(StoreError)
    expect(JSON.stringify(stateOf(st))).toBe(before) // 받지 않음
    expect(c.writes()).toBe(0) // 올리지 않음
    expect(c.save()!.total).toBe(200)
    eng.setRole(MAIN)
    await expect(eng.becomeHelper(...B)).rejects.toBeInstanceOf(StoreError)
    expect(eng.role).toBe(MAIN) // 같이 치기로 바꾸지 않음
  })

  it('보내기 전에 inflight 를 못 적으면 보내지 않음', async () => {
    const { st, eng } = failing()
    eng.count(7, 1)
    st.fail.add('ssalmeok:sync')
    await expect(eng.push()).rejects.toBeInstanceOf(StoreError)
    expect(c.srv.pushes).toEqual([])
    st.fail.clear()
    await eng.push() // 다시 쓸 수 있으면 같은 묶음을 보냄
    expect(c.srv.pushes.map((p) => [p.p_presses, p.p_gems, p.p_seq])).toEqual([[7, 1, 1]])
    expect(eng.unsent()).toEqual({ presses: 0, clicks: 0, gems: 0 })
  })
})
