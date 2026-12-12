// 기록 맞추기 판단 규칙 시험 (파이썬 tests/test_net_sync.py 의 HashSummary·DecideStart·DecidePeriodic·ServerNewer·Inbox·
// InboxGemDelta 와 tests/test_season.py 의 SeasonPlan 사례를 옮김). 서버에 닿지 않는 순수 함수만 봅니다.
import { describe, expect, it } from 'vitest'
import { type Farm, newFarm } from '../src/core/farm'
import { ApiError } from '../src/net/api'
import {
  ABSORBED_MAX,
  CONFLICT,
  DOWNLOAD,
  HELP,
  HELPER,
  MAIN,
  META_COLUMNS,
  NORMAL,
  NOTHING,
  OTHER_DEVICE,
  OUTDATED,
  REMOTE_MAX_GEMS,
  RESUME,
  STALE,
  type SyncRow,
  type SyncStateLike,
  UPLOAD,
  activeDevices,
  cleanAbsorbed,
  cleanAbsorbedGems,
  decideStart,
  decidePeriodic,
  due,
  inboxDelta,
  inboxGemDelta,
  normalize,
  oldGemColumns,
  otherDeviceActive,
  planStart,
  recordHash,
  seasonPlan,
  serverNewer,
  summary,
} from '../src/net/syncRules'

const NOW = 1_800_000_000_000 // 2027-01-15 쯤 (ms)
const iso = (ms: number) => new Date(ms).toISOString()

function farm(over: Partial<Farm> = {}): Farm {
  return { ...newFarm(), ...over }
}

type Rec = [number, Farm]
const A: Rec = [100, farm({ coins: 5, exp: 100 })]
const B: Rec = [200, farm({ coins: 9, exp: 200, animals: { cat: 1 } })]
const C: Rec = [300, farm({ coins: 1, exp: 300 })]

function row(rec: Rec, updated_at: string = 's1', device = 'other', name = '노트북'): SyncRow {
  return { user_id: 'u', total: rec[0], farm: rec[1], level: 1, updated_at, device_id: device, device_name: name }
}

const hash = (rec: Rec) => recordHash(rec[0], rec[1])

describe('해시와 요약', () => {
  it('같은 기록이면 키 순서·숫자 모양·글자 숫자가 달라도 같은 해시', async () => {
    const hA = await hash(A)
    const f = structuredClone(A[1])
    f.crops[0].progress = 0 // 서버(jsonb)를 거치면 0.0 이 0 이 될 수 있음
    const reordered = Object.fromEntries(Object.entries(f).reverse())
    expect(await recordHash(A[0], reordered)).toBe(hA)
    expect(await recordHash('100', JSON.parse(JSON.stringify(A[1])))).toBe(hA)
    expect(hA).not.toBe(await hash(B))
    expect(await recordHash(101, A[1])).not.toBe(hA)
    expect(hA).toMatch(/^[0-9a-f]{64}$/)
  })

  it('평생 횟수가 기본값(keys = total, clicks 0)이거나 오락실이 비었으면 해시에 넣지 않음 (예전 기록과 같게)', async () => {
    const plain = farm({ exp: 50 }) as unknown as Record<string, unknown>
    delete plain.counts
    delete plain.arcade
    const withDefaults = farm({ exp: 50, counts: { keys: 50, clicks: 0 } })
    expect(await recordHash(50, plain)).toBe(await recordHash(50, withDefaults))
    expect(await recordHash(50, farm({ exp: 50, counts: { keys: 50, clicks: 3 } }))).not.toBe(await recordHash(50, plain))
  })

  it('받은 테두리가 없으면(빈 frames) 해시에 넣지 않음 (파이썬 record_hash, 이슈 #222)', async () => {
    const f = farm({ exp: 5 })
    const noFrames = structuredClone(f) as unknown as Record<string, unknown>
    delete noFrames.frames
    expect(await recordHash(5, f)).toBe(await recordHash(5, noFrames))
    expect(await recordHash(5, { ...f, frames: ['rainbow'] })).not.toBe(await recordHash(5, f))
  })

  it('오락실 게임별 셈(by_game)은 해시에서 뺀다 (파이썬 record_hash, test_by_game_not_in_hash)', async () => {
    const f = farm()
    const h = await recordHash(10, f)
    f.arcade.by_game = { whack: 0 }
    expect(await recordHash(10, f)).toBe(h)
    // by_game 만 빼고 빈 오락실이면 오락실 칸 전체를 빼서, 오락실을 모르는 예전 기록과 같은 해시
    const noArcade = farm() as unknown as Record<string, unknown>
    delete noArcade.arcade
    expect(await recordHash(10, noArcade)).toBe(h)
    // 예전 기록(by_game 없음: 정리할 때 채워짐)과 같은 날 게임별 셈이 있는 기록은 같은 해시
    const old = farm() as unknown as Record<string, unknown>
    old.arcade = { day: '2024-12-05', gems: 3, claimed: [] }
    const now = farm({ arcade: { day: '2024-12-05', gems: 3, claimed: [], by_game: { word_rain: 3 } } })
    expect(await recordHash(10, old)).toBe(await recordHash(10, now))
    // by_game 이 아닌 칸이 다르면 해시도 다름
    expect(await recordHash(10, farm({ arcade: { day: '2024-12-05', gems: 4, claimed: [], by_game: { word_rain: 3 } } }))).not.toBe(
      await recordHash(10, now),
    )
    expect(await recordHash(10, now)).not.toBe(h)
    // 해시를 내도 받은 농장의 by_game 은 그대로
    expect(now.arcade.by_game).toEqual({ word_rain: 3 })
  })

  it('모르는 작물·스킨 id 와 dev 표시도 해시에 들어감 (지우지 않음)', async () => {
    const pc = farm({ skins: ['green', 'xmas'], skin: 'xmas', dev: 'debug' })
    pc.crops.push({ id: '구아바', level: 3, stage: 1, progress: 0.5 })
    const [, f] = normalize(10, pc)
    expect(f.skins).toContain('xmas')
    expect(f.skin).toBe('xmas')
    expect(f.dev).toBe('debug')
    expect(f.crops.map((c) => c.id)).toContain('구아바')
    expect(await recordHash(10, pc)).not.toBe(await recordHash(10, farm()))
  })

  it('normalize: total 은 0 이상 정수, exp 는 total 이상, counts.keys 도 total 이상', () => {
    const [t, f] = normalize('7', farm({ exp: 3 }))
    expect([t, f.exp, f.counts.keys]).toEqual([7, 7, 7])
    expect(normalize(-5, null)[0]).toBe(0)
    expect(normalize('x', null)[0]).toBe(0)
  })

  it('평생 누적(life): 기본 상태(수확·코인·보석 0, 동물 = 가진 수)면 해시에서 빼고(예전 기록과 같게), 쌓이면 다름 (파이썬 record_hash)', async () => {
    const old = farm({ animals: { cat: 2 } }) as unknown as Record<string, unknown>
    delete old.life
    const h = await recordHash(10, old)
    const life = (over: Partial<Farm['life']>) => ({ harvest: {}, animals: {}, coins: 0, gems: 0, ...over })
    expect(await recordHash(10, farm({ animals: { cat: 2 } }))).toBe(h) // 빈 life 도 fitLife 뒤에는 기본 상태
    expect(await recordHash(10, farm({ animals: { cat: 2 }, life: life({ animals: { cat: 2 } }) }))).toBe(h)
    expect(await recordHash(10, farm({ animals: { cat: 2 }, life: life({ animals: { cat: 3 } }) }))).not.toBe(h)
    expect(await recordHash(10, farm({ animals: { cat: 2 }, life: life({ harvest: { 쌀: 1 } }) }))).not.toBe(h)
    expect(await recordHash(10, farm({ animals: { cat: 2 }, life: life({ gems: 1 }) }))).not.toBe(h)
    expect(normalize(10, old)[1].life.animals).toEqual({ cat: 2 })
  })

  it('퀘스트(quest): fitQuest 가 새로 만들 값이면 해시에서 빼고(예전 기록과 같게), 날짜·카운터·seen 이 바뀌면 다름 (파이썬 record_hash)', async () => {
    const old = farm({ auto: true }) as unknown as Record<string, unknown>
    delete old.quest
    const h = await recordHash(10, old)
    const quest = (over: Partial<Farm['quest']>) => ({ day: '', keys0: 0, n: {}, seen: ['auto'], ...over })
    expect(await recordHash(10, farm({ auto: true, quest: quest({}) }))).toBe(h) // 읽고 fitQuest 한 값
    expect(await recordHash(10, farm({ auto: true, quest: quest({ day: '2026-12-08' }) }))).not.toBe(h)
    expect(await recordHash(10, farm({ auto: true, quest: quest({ n: { gacha: 1 } }) }))).not.toBe(h)
    expect(await recordHash(10, farm({ auto: true, quest: quest({ seen: ['auto', 'basket_full'] }) }))).not.toBe(h)
    expect(normalize(10, old)[1].quest.seen).toEqual(['auto'])
  })

  it('바구니: 빈 기본값이면 해시에서 빼고(바구니를 모르는 예전 기록과 같게), 담긴 것·칸이 다르면 다름 (파이썬 record_hash)', async () => {
    const f = farm()
    const h = await recordHash(10, f)
    const old = farm() as unknown as Record<string, unknown>
    delete old.basket
    expect(await recordHash(10, old)).toBe(h)
    const filled = farm({ basket: { cap: 100, crops: { 쌀: { n: { '1': 3 }, coins: 60 } } } })
    expect(await recordHash(10, filled)).not.toBe(h)
    expect(await recordHash(10, farm({ basket: { cap: 200, crops: {} } }))).not.toBe(h)
    // 레벨 열쇠의 차례와 상관없이 같은 해시 (키를 정렬)
    const a = farm({ basket: { cap: 100, crops: { 쌀: { n: { '2': 1, '10': 4 }, coins: 81 } } } })
    const b = farm({ basket: { cap: 100, crops: { 쌀: { n: { '10': 4, '2': 1 }, coins: 81 } } } })
    expect(await recordHash(10, a)).toBe(await recordHash(10, b))
    // 해시를 내도 받은 농장의 바구니는 그대로
    expect(filled.basket.crops['쌀'].n).toEqual({ '1': 3 })
  })

  it('summary', () => {
    expect(summary(B[0], B[1], 't')).toEqual({ level: 1, coins: 9, gems: 0, animals: 1, basket: 0, total: 200, time: 't' })
    const f = { ...B[1], basket: { cap: 100, crops: { 쌀: { n: { '1': 3, '2': 1 }, coins: 81 } } } }
    expect(summary(B[0], f).basket).toBe(4) // 팔지 않은 바구니도 고르기 상자에 보임
    expect(summary(null, null).total).toBe(0) // 이상한 서버 값도 깨지지 않음
  })

  it('다른 기기 사용 중 (120초) 과 due', () => {
    const meta = { device_id: 'other', updated_at: iso(NOW - 119_000) }
    expect(otherDeviceActive(meta, 'me', NOW)).toBe(true)
    expect(otherDeviceActive({ ...meta, updated_at: iso(NOW - 121_000) }, 'me', NOW)).toBe(false)
    expect(otherDeviceActive({ ...meta, device_id: 'me' }, 'me', NOW)).toBe(false)
    expect(otherDeviceActive({ ...meta, updated_at: 'bad' }, 'me', NOW)).toBe(false)
    expect(otherDeviceActive(null, 'me', NOW)).toBe(false)
    expect(due(null, 0, 60_000)).toBe(true)
    expect(due(100_000, 159_000, 60_000)).toBe(false)
    expect(due(100_000, 160_000, 60_000)).toBe(true)
  })
})

describe('켤 때 판단 (decideStart)', () => {
  it('표', async () => {
    const synced: SyncStateLike = { user_id: 'u', last_synced_local_hash: await hash(A), last_synced_server_updated_at: 's1' }
    const otherUser = { ...synced, user_id: 'someone' }
    const old = iso(NOW - 3_600_000)
    const recent = iso(NOW - 30_000)
    const zero: Rec = [0, farm()]
    const cases: [string, SyncStateLike, Rec, SyncRow | null, string][] = [
      ['서버 비었음, 처음', {}, A, null, UPLOAD],
      ['서버 비었음, 동기화한 적 있음', synced, B, null, UPLOAD],
      ['처음, 같은 기록', {}, A, row(A, old), NOTHING],
      ['처음, 다른 기록', {}, A, row(B, old), CONFLICT],
      ['처음, 이 기기는 빈 기록 (로컬 total 0)', {}, zero, row(B, old), DOWNLOAD],
      ['다른 사용자 기준점', otherUser, A, row(B, old), CONFLICT],
      ['아무것도 안 바뀜', synced, A, row(A, 's1'), NOTHING],
      ['이 기기만 바뀜', synced, B, row(A, 's1'), UPLOAD],
      ['서버만 바뀜', synced, A, row(B, 's2'), DOWNLOAD],
      ['양쪽 바뀜', synced, B, row(C, 's2'), CONFLICT],
      ['둘 다 같은 내용으로 바뀜', synced, B, row(B, 's2'), NOTHING],
      ['서버 시각만 바뀌고 내용은 그대로', synced, B, row(A, 's2'), UPLOAD],
      ['서버 시각 그대로(다른 내용이어도 기준점)', synced, B, row(C, 's1'), UPLOAD],
      ['다른 기기가 2분 안에 올림', synced, B, row(C, recent), OTHER_DEVICE],
      ['이 기기가 2분 안에 올림', synced, B, row(A, recent, 'me'), UPLOAD],
      ['다른 기기가 오래전에 올림, 서버만 바뀜', synced, A, row(B, old), DOWNLOAD],
    ]
    for (const [name, state, local, server, want] of cases) {
      const d = await decideStart(state, local[0], local[1], server, 'me', 'u', NOW)
      expect(d.action, name).toBe(want)
      expect(d.local?.total, name).toBe(normalize(local[0], local[1])[0])
      if (server) expect(d.server?.total, name).toBe(server.total)
      else expect(d.server, name).toBeNull()
    }
  })

  it('다른 기기 이름', async () => {
    const d = await decideStart({}, A[0], A[1], row(B, iso(NOW - 5_000), 'other', '거실 PC'), 'me', 'u', NOW)
    expect([d.action, d.deviceName]).toEqual([OTHER_DEVICE, '거실 PC'])
    expect(d.server?.coins).toBe(9)
  })

  it('서버 기록을 더 새 버전이 썼으면 OUTDATED (같아 보여도, 다른 기기가 쓰는 중이어도)', async () => {
    const synced: SyncStateLike = { user_id: 'u', last_synced_local_hash: await hash(A), last_synced_server_updated_at: 's1' }
    const nw = { ...row(B, 's2'), app_version: '2.5' }
    const cases: [string, SyncStateLike, Rec, SyncRow][] = [
      ['서버만 바뀜', synced, A, nw],
      ['이 기기만 바뀜', synced, B, { ...row(A, 's1'), app_version: '2.5' }],
      ['같아 보이는 기록', synced, B, nw],
      ['처음, 이 기기는 빈 기록', {}, [0, farm()], nw],
      ['처음, 다른 기록', {}, A, nw],
      ['다른 기기가 2분 안에 올림', synced, A, { ...nw, updated_at: iso(NOW - 10_000) }],
    ]
    for (const [name, state, local, server] of cases) {
      const d = await decideStart(state, local[0], local[1], server, 'me', 'u', NOW, null, '2.4')
      expect([d.action, d.serverVersion], name).toEqual([OUTDATED, '2.5'])
      expect(d.server?.total, name).toBe(server.total)
    }
    for (const v of ['2.4', '2.3', null, 'garbage']) {
      const d = await decideStart(synced, A[0], A[1], { ...row(B, 's2'), app_version: v }, 'me', 'u', NOW, null, '2.4')
      expect(d.action, String(v)).toBe(DOWNLOAD)
    }
    expect((await decideStart({}, A[0], A[1], null, 'me', 'u', NOW, null, '2.4')).action).toBe(UPLOAD)
  })
})

describe('켜 있는 동안 판단 (decidePeriodic)', () => {
  it('표', async () => {
    const st: SyncStateLike = { user_id: 'u', last_synced_local_hash: await hash(A), last_synced_server_updated_at: 's1' }
    const mine = { device_id: 'me', device_name: '나', updated_at: 's1' }
    const cases: [string, SyncStateLike, Rec, SyncRow | null, string][] = [
      ['바뀐 것 없음', st, A, mine, NOTHING],
      ['이 기기가 바뀜', st, B, mine, UPLOAD],
      ['서버 행이 사라짐', st, A, null, UPLOAD],
      ['다른 기기가 방금 올림', st, B, { device_id: 'x', device_name: '맥', updated_at: iso(NOW - 10_000) }, OTHER_DEVICE],
      ['다른 기기가 예전에 올림', st, B, { device_id: 'x', updated_at: iso(NOW - 600_000) }, CONFLICT],
      ['같은 기기, 시각만 다름', st, B, { ...mine, updated_at: 's9' }, UPLOAD],
      ['기준점 없음, 서버 있음', {}, A, mine, CONFLICT],
      ['기준점 없음, 서버 없음', {}, A, null, UPLOAD],
      ['다른 사용자 기준점', { ...st, user_id: 'v' }, A, mine, CONFLICT],
    ]
    for (const [name, state, local, meta, want] of cases) {
      expect((await decidePeriodic(state, local[0], local[1], meta, 'me', 'u', NOW)).action, name).toBe(want)
    }
    const d = await decidePeriodic(st, B[0], B[1], { device_id: 'x', device_name: '맥', updated_at: iso(NOW - 10_000) }, 'me', 'u', NOW)
    expect(d.deviceName).toBe('맥')
  })

  it('서버 기록을 더 새 버전이 썼으면 OUTDATED, 업데이트하면 다시 올림', async () => {
    const st: SyncStateLike = { user_id: 'u', last_synced_local_hash: await hash(A), last_synced_server_updated_at: 's1' }
    const mine = { device_id: 'me', device_name: '나', updated_at: 's1' }
    for (const [state, local, meta] of [
      [st, B, { ...mine, app_version: '2.5' }],
      [st, B, { device_id: 'x', updated_at: iso(NOW - 600_000), app_version: '2.5' }],
      [{}, A, { ...mine, app_version: '2.5' }],
    ] as [SyncStateLike, Rec, SyncRow][]) {
      const d = await decidePeriodic(state, local[0], local[1], meta, 'me', 'u', NOW, '2.4')
      expect([d.action, d.serverVersion]).toEqual([OUTDATED, '2.5'])
    }
    expect((await decidePeriodic(st, B[0], B[1], { ...mine, app_version: '2.4' }, 'me', 'u', NOW, '2.4')).action).toBe(UPLOAD)
    expect((await decidePeriodic(st, B[0], B[1], { ...mine, app_version: '2.5' }, 'me', 'u', NOW, '2.5')).action).toBe(UPLOAD)
  })
})

describe('serverNewer', () => {
  it('표', () => {
    const cases: [unknown, string, string][] = [
      ['2.5', '2.4', '2.5'],
      ['v2.5', '2.4', '2.5'],
      ['2.4.1', '2.4', '2.4.1'],
      ['10.0', '9.9', '10.0'],
      ['2.4', '2.4', ''],
      ['2.4.0', '2.4', ''],
      ['2.3', '2.4', ''],
      [null, '2.4', ''],
      ['', '2.4', ''],
      ['dev', '2.4', ''],
      ['2.5-beta', '2.4', ''],
      [3, '2.4', ''],
      ['2.5', 'garbage', ''],
    ]
    for (const [server, app, want] of cases) expect(serverNewer({ app_version: server }, app), `${server}/${app}`).toBe(want)
    expect(serverNewer({}, '2.4')).toBe('')
    expect(serverNewer(null, '2.4')).toBe('')
    expect(META_COLUMNS.split(',')).toContain('app_version')
  })
})

describe('같이 치기 갈래 (planStart)', () => {
  // 파이썬 ui/online.py _plan: 다른 기기가 60초 전에 씀 -> 같이 치기, 130초 전(꺼짐) -> 같이 치던 기기가 이어 받기
  it('다른 기기가 60초 전에 씀 -> HELP, 130초 전 -> 같이 치던 기기면 RESUME, 주 기기면 NORMAL', async () => {
    const synced: SyncStateLike = { user_id: 'u', last_synced_local_hash: await hash(A), last_synced_server_updated_at: 's1' }
    const active = row(B, iso(NOW - 60_000), 'pc')
    const d1 = await decideStart(synced, A[0], A[1], active, 'me', 'u', NOW)
    expect(d1.action).toBe(OTHER_DEVICE)
    expect(planStart(d1, active, MAIN, 'me', NOW)).toBe(HELP)
    expect(planStart(d1, active, HELPER, 'me', NOW)).toBe(HELP)
    const gone = row(B, iso(NOW - 130_000), 'pc')
    const d2 = await decideStart(synced, A[0], A[1], gone, 'me', 'u', NOW)
    expect(d2.action).not.toBe(OTHER_DEVICE)
    expect(planStart(d2, gone, HELPER, 'me', NOW)).toBe(RESUME)
    expect(planStart(d2, gone, MAIN, 'me', NOW)).toBe(NORMAL)
    expect(planStart(await decideStart(synced, A[0], A[1], null, 'me', 'u', NOW), null, HELPER, 'me', NOW)).toBe(NORMAL)
  })

  it('더 새 버전: 그 기기가 켜 있거나 이미 같이 치던 중이면 HELP, 아니면 NORMAL', async () => {
    const nw = { ...row(B, iso(NOW - 60_000), 'pc'), app_version: '99.0' }
    const d = await decideStart({}, A[0], A[1], nw, 'me', 'u', NOW)
    expect(d.action).toBe(OUTDATED)
    expect(planStart(d, nw, MAIN, 'me', NOW)).toBe(HELP)
    const idle = { ...nw, updated_at: iso(NOW - 600_000) }
    const d2 = await decideStart({}, A[0], A[1], idle, 'me', 'u', NOW)
    expect(planStart(d2, idle, MAIN, 'me', NOW)).toBe(NORMAL)
    expect(planStart(d2, idle, HELPER, 'me', NOW)).toBe(HELP)
  })

  it('폰 시계가 5분 빨라도 서버 시각 추정으로 보면 같은 판단', async () => {
    // 부르는 쪽(엔진)은 CLOCK.now() 를 넘깁니다. 폰 시계 + 5분, offset -5분이면 서버 시각과 같은 값이 넘어옴
    const phone = NOW + 300_000
    const offset = -300_000
    const synced: SyncStateLike = { user_id: 'u', last_synced_local_hash: await hash(A), last_synced_server_updated_at: 's1' }
    for (const ago of [60_000, 130_000]) {
      const srv = row(B, iso(NOW - ago), 'pc')
      const right = await decideStart(synced, A[0], A[1], srv, 'me', 'u', NOW)
      const fixed = await decideStart(synced, A[0], A[1], srv, 'me', 'u', phone + offset)
      expect(fixed.action).toBe(right.action)
      expect(planStart(fixed, srv, HELPER, 'me', phone + offset)).toBe(planStart(right, srv, HELPER, 'me', NOW))
      const raw = await decideStart(synced, A[0], A[1], srv, 'me', 'u', phone) // 고치지 않은 폰 시계로 보면 60초 전도 꺼진 것처럼 보임
      if (ago === 60_000) expect(raw.action).not.toBe(right.action)
    }
  })
})

describe('우편함 (inboxDelta)', () => {
  const rows = (devs: Record<string, [number, number]>) =>
    Object.entries(devs).map(([d, [p, c]]) => ({ device_id: d, presses: p, clicks: c, device_name: d.toUpperCase(), updated_at: iso(NOW - 5_000) }))

  it('기기마다 한 번씩만 셈', () => {
    const [p, c, a] = inboxDelta(rows({ mac: [100, 4], pad: [7, 0] }), {})
    expect([p, c]).toEqual([107, 4])
    expect(a).toEqual({ mac: { presses: 100, clicks: 4 }, pad: { presses: 7, clicks: 0 } })
    expect(inboxDelta(rows({ mac: [100, 4], pad: [7, 0] }), a).slice(0, 2)).toEqual([0, 0])
    expect(inboxDelta(rows({ mac: [130, 5], pad: [7, 0] }), a).slice(0, 2)).toEqual([30, 1])
  })

  it('처음부터 다시·상한·없는 기기 지우기', () => {
    const a = { mac: { presses: 500, clicks: 9 }, gone: { presses: 3, clicks: 0 } }
    let [p, c, nw] = inboxDelta(rows({ mac: [20, 1] }), a)
    expect([p, c]).toEqual([20, 1])
    expect(nw).not.toHaveProperty('gone')
    ;[p, c, nw] = inboxDelta(rows({ a: [80, 0], b: [80, 0] }), {}, 100)
    expect(p).toBe(100)
    expect(nw.a.presses + nw.b.presses).toBe(100)
    expect(inboxDelta(rows({ a: [80, 0], b: [80, 0] }), nw, 100)[0]).toBe(60)
  })

  it('cleanAbsorbed 와 activeDevices', () => {
    expect(cleanAbsorbed({ x: { presses: -3, clicks: 'a' }, '': {}, y: 3 })).toEqual({ x: { presses: 0, clicks: 0 } })
    expect(cleanAbsorbed(null)).toEqual({})
    const many = Object.fromEntries(Array.from({ length: 30 }, (_, i) => [`d${i}`, { presses: i, clicks: 0 }]))
    expect(Object.keys(cleanAbsorbed(many))).toHaveLength(ABSORBED_MAX)
    const list = [
      ...rows({ mac: [1, 0] }),
      { device_id: 'old', device_name: '옛것', updated_at: iso(NOW - 600_000) },
      { device_id: 'me', device_name: '나', updated_at: iso(NOW) },
    ]
    expect(activeDevices(list, 'me', NOW)).toEqual(['MAC'])
  })
})

describe('흔들기 보석 우편함 (inboxGemDelta, Task 2 와 같은 값)', () => {
  it('차이와 위치', () => {
    const rows = [
      { device_id: 'a', gems: 5 },
      { device_id: 'b', gems: 2 },
    ]
    expect(inboxGemDelta(rows, { a: 3 })).toEqual([4, { a: 5, b: 2 }])
    expect(inboxGemDelta(rows, { a: 5, b: 2 })).toEqual([0, { a: 5, b: 2 }])
  })

  it('처음부터 다시·상한·없는 기기·칸 없음', () => {
    expect(inboxGemDelta([{ device_id: 'a', gems: 1 }], { a: 3 })).toEqual([1, { a: 1 }])
    const rows = [
      { device_id: 'a', gems: 5 },
      { device_id: 'b', gems: 2 },
    ]
    const [g, nw] = inboxGemDelta(rows, {}, 3)
    expect(g).toBe(3)
    expect(Object.values(nw).reduce((x, y) => x + y, 0)).toBe(3)
    expect(inboxGemDelta(rows, nw, 3)[0]).toBe(3)
    expect(inboxGemDelta([{ device_id: 'a', gems: 2 }], { gone: 4 })).toEqual([2, { a: 2 }])
    expect(inboxGemDelta([{ device_id: 'a', presses: 9 }], {})).toEqual([0, { a: 0 }])
    expect(
      inboxGemDelta(
        [
          { device_id: 'a', gems: 'x' },
          { device_id: 'b', gems: -4 },
        ],
        {},
      ),
    ).toEqual([0, { a: 0, b: 0 }])
  })

  it('cleanAbsorbedGems', () => {
    expect(cleanAbsorbedGems({ x: -3, y: 'a', '': 2, z: { n: 1 }, w: 7, t: true })).toEqual({ x: 0, y: 0, w: 7, t: 0 })
    expect(cleanAbsorbedGems(null)).toEqual({})
    const many = Object.fromEntries(Array.from({ length: 30 }, (_, i) => [`d${i}`, i]))
    const kept = cleanAbsorbedGems(many)
    expect(Object.keys(kept)).toHaveLength(ABSORBED_MAX)
    expect(kept).not.toHaveProperty('d0')
    expect(kept).toHaveProperty('d29')
    expect(REMOTE_MAX_GEMS).toBe(1000)
  })

  it('예전 서버 칸 오류만 예전 서버로 봄 (검사 오류·다른 칸은 아님)', () => {
    expect(oldGemColumns(new ApiError(400, '23514', 'new row for relation "saves" violates check constraint "saves_absorbed_gems_check"'))).toBe(false)
    expect(oldGemColumns(new ApiError(400, '42703', 'column saves.absorbed_gems does not exist'))).toBe(true)
    expect(oldGemColumns(new ApiError(400, 'PGRST204', "Could not find the 'absorbed_gems' column"))).toBe(true)
    expect(oldGemColumns(new ApiError(400, 'PGRST100', 'x', 'gems'))).toBe(true)
    expect(oldGemColumns(new ApiError(400, 'PGRST204', "Could not find the 'season' column"))).toBe(false)
    expect(oldGemColumns(new Error('gems'))).toBe(false)
  })
})

describe('전체 초기화 (seasonPlan, 파이썬 tests/test_season.py SeasonPlanTest)', () => {
  const SA: Rec = [500, farm({ coins: 50, exp: 500, gems: 3, animals: { cat: 1 } })]
  const srow = (rec: Rec, updated = 's1', device = 'other'): SyncRow => ({
    user_id: 'u',
    total: rec[0],
    farm: rec[1],
    level: 1,
    updated_at: updated,
    device_id: device,
    device_name: '노트북',
  })
  const T = 2_000_000_000_000
  async function synced(): Promise<SyncStateLike> {
    return { user_id: 'u', last_synced_local_hash: await hash(SA), last_synced_server_updated_at: 's1' }
  }
  async function plan(state: SyncStateLike, local: Rec, server: SyncRow | null, season: number | null, user = 'u') {
    const d = await decideStart(state, local[0], local[1], server, 'me', user, T)
    return seasonPlan(d, state, local[0], local[1], server, season, user)
  }

  it('번호를 모르거나 같은 번호면 그대로', async () => {
    const st = await synced()
    const d0 = await decideStart(st, SA[0], SA[1], srow(SA), 'me', 'u', 0)
    expect((await seasonPlan(d0, st, SA[0], SA[1], srow(SA), null, 'u'))[0]).toBe(d0)
    const [d] = await plan(st, SA, srow(SA), 1)
    expect([d.action, d.moved, d.localReset, d.stale]).toEqual([NOTHING, false, false, false])
  })

  it('지난 번호 로컬 -> 새 농장으로 UPLOAD (둘 다 지난 번호면 NOTHING 이 UPLOAD 로)', async () => {
    const [d, srv] = await plan(await synced(), SA, srow(SA), 2)
    expect(d.action).toBe(UPLOAD)
    expect(d.localReset && d.moved && d.stale).toBe(true)
    expect(d.oldSeason).toBe(1)
    const [total, f] = d.record!
    expect([total, f.season, f.coins, f.exp, f.gems, f.animals]).toEqual([0, 2, 0, 0, 0, {}]) // 보석·동물도 처음으로
    expect([srv!.total, (srv!.farm as Farm).season, srv![STALE]]).toEqual([0, 2, true])
    expect(d.local?.total).toBe(0)
  })

  it('이 기기에서 친 것이 있어도 초기화해 올림', async () => {
    const played: Rec = [600, farm({ coins: 60, exp: 600, gems: 3, animals: { cat: 1 } })]
    const [d] = await plan(await synced(), played, srow(SA), 2)
    expect(d.action).toBe(UPLOAD)
    expect(d.localReset).toBe(true)
  })

  it('다른 기기가 먼저 새 번호로 올림 -> 받음', async () => {
    const nw: Rec = [30, farm({ coins: 3, exp: 30, gems: 3, animals: { cat: 1 }, season: 2 })]
    const [d, srv] = await plan(await synced(), SA, srow(nw, 's2'), 2)
    expect(d.action).toBe(DOWNLOAD)
    expect(d.stale).toBe(false)
    expect(d.localReset).toBe(true)
    expect(srv).not.toHaveProperty(STALE)
  })

  it('이 기기에서 처음이고 빈 기록: 서버의 지난 번호 기록을 새 농장으로 받음', async () => {
    const [d, srv] = await plan({}, [0, newFarm()], srow(SA), 2)
    expect(d.action).toBe(DOWNLOAD)
    expect(d.stale).toBe(true)
    expect(d.localReset).toBe(false)
    expect([srv!.total, (srv!.farm as Farm).season, (srv!.farm as Farm).animals]).toEqual([0, 2, {}])
  })

  it('새 계정 첫 올리기는 번호만 바꿈 (초기화하지 않음)', async () => {
    const [d, srv] = await plan({}, SA, null, 3)
    expect(d.action).toBe(UPLOAD)
    expect(d.localReset).toBe(false)
    expect(d.moved).toBe(true)
    expect([d.record![0], d.record![1].coins, d.record![1].season]).toEqual([500, 50, 3])
    expect(srv).toBeNull()
  })

  it('맞춘 적 있는 기기인데 서버 기록이 없으면 초기화', async () => {
    const [d] = await plan(await synced(), SA, null, 2)
    expect(d.action).toBe(UPLOAD)
    expect(d.localReset).toBe(true)
  })

  it('충돌이었어도 둘 다 지난 번호면 묻지 않고 새 농장을 올림', async () => {
    const b: Rec = [900, farm({ coins: 90, exp: 900, gems: 7, animals: { dog: 1 } })]
    const conflicted = { user_id: 'u', last_synced_local_hash: 'zzz', last_synced_server_updated_at: 's0' }
    const [d, srv] = await plan(conflicted, SA, srow(b), 2)
    expect(d.action).toBe(UPLOAD)
    expect([d.local?.total, d.local?.gems, d.server?.total, d.server?.gems]).toEqual([0, 0, 0, 0])
    expect(srv![STALE]).toBe(true)
  })

  it('관리자 초기화 뒤 서버는 새 번호, 이 기기만 지난 번호: 충돌이어도 묻지 않고 받음', async () => {
    // 서버 초기화는 saves 를 {season: 새 번호} 농장으로 바꿔 둠 (supabase/migrations/20270101000000_full_reset.sql)
    const reset: SyncRow = { ...srow([0, farm({ season: 2 })], 's9'), farm: { season: 2 } }
    const conflicted = { user_id: 'u', last_synced_local_hash: 'zzz', last_synced_server_updated_at: 's0' }
    const [d, srv] = await plan(conflicted, SA, reset, 2)
    expect(d.action).toBe(DOWNLOAD)
    expect(d.localReset).toBe(true)
    expect(srv).not.toHaveProperty(STALE)
    const [d2] = await plan(await synced(), SA, reset, 2)
    expect(d2.action).toBe(DOWNLOAD)
  })

  it('다른 기기 사용 중·더 새 버전이면 그대로', async () => {
    const st = await synced()
    const active = srow(SA, iso(T))
    const d0 = await decideStart(st, SA[0], SA[1], active, 'me', 'u', T)
    expect(d0.action).toBe(OTHER_DEVICE)
    const [d, srv] = await seasonPlan(d0, st, SA[0], SA[1], active, 2, 'u')
    expect(d).toBe(d0)
    expect(srv).toBe(active)
    const newer = { ...srow(SA), app_version: '99.0' }
    const d1 = await decideStart(st, SA[0], SA[1], newer, 'me', 'u', T)
    expect((await seasonPlan(d1, st, SA[0], SA[1], newer, 2, 'u'))[0]).toBe(d1)
  })

  it('번호가 더 크면 번호만 맞춤', async () => {
    const ahead: Rec = [500, farm({ coins: 50, exp: 500, season: 5 })]
    const [d] = await plan({}, ahead, null, 2)
    expect([d.record![0], d.record![1].coins, d.record![1].season]).toEqual([500, 50, 2])
    expect(d.localReset).toBe(false)
  })
})
