// 서버에서 콘텐츠·펫·시즌을 받아 core 규칙에 잇는 시험 (파이썬 net/content.py select_rows, net/pets.py fetch_rows, net/game.py current_season).
// 진짜 서버에는 닿지 않습니다 (가짜 서버 FakeServer).
import { describe, expect, it } from 'vitest'
import { buildAnimals, builtinAnimals } from '../src/core/animals'
import { ContentTables, bundled, itemsAt, merge, nextChange, type SkinData } from '../src/core/content'
import { SERVER } from '../src/core/data'
import { ApiError, NetError, apiErrorFrom } from '../src/net/api'
import { cleanSeason, currentSeason, fetchContentRows, fetchPetRows, oldColumns } from '../src/net/feeds'
import { FakeServer } from './fakeServer'

const T0 = Date.UTC(2026, 11, 4, 5, 0, 0)
const BASE = SERVER.url

function skinData(name = '네온', price = 500): SkinData {
  const g = bundled('skin')[0].data as SkinData
  return { ...g, name, price, colors: { ...g.colors } }
}
const SKIN_FILES = { normal: { path: 'skin/neon/normal.png', sha: 'a'.repeat(16) }, mini: { path: 'skin/neon/mini.png', sha: 'b'.repeat(16) } }
const nameOf = (i: { data: unknown }) => (i.data as { name: string }).name

function setup() {
  const t = { now: T0 }
  const srv = new FakeServer({ now: () => t.now })
  return { t, srv, api: srv.api() }
}

describe('서버 콘텐츠 받기 -> itemsAt -> merge', () => {
  it('받은 행을 서버 시각에 맞춰 합침 (익명으로도 읽음)', async () => {
    const { srv, api } = setup()
    srv.putContent('skin', 'neon', skinData(), SKIN_FILES, { sort: 1, rev: 3 })
    const rows = await fetchContentRows(api)
    expect(rows).toHaveLength(1)
    expect(rows[0]).toMatchObject({ kind: 'skin', id: 'neon', rev: 3, status: 'active' })
    const items = itemsAt(rows, new Date(srv.serverTime()))
    expect(items.map((i) => i.id)).toEqual(['neon'])
    expect(items[0].files.normal).toBe(`${BASE}/storage/v1/object/public/content/skin/neon/normal.png?v=${'a'.repeat(8)}`)
    const skins = merge('skin', items)
    const neon = skins.find((s) => s.id === 'neon')
    expect(neon).toMatchObject({ server: true, rev: 3, hidden: false })
    expect(nameOf(neon!)).toBe('네온')
  })

  it('예약: 적용 시각 전에는 옛 모습, 지나면 새 모습, nextChange 가 그 시각을 알려 줌', async () => {
    const { srv, api } = setup()
    const at = srv.serverTime() + 3600_000
    srv.putContent('skin', 'neon', skinData('새 네온'), SKIN_FILES, {
      rev: 2,
      at,
      prev: { data: skinData('옛 네온'), files: { normal: { path: 'skin/neon/old.png' }, mini: { path: 'skin/neon/old_mini.png' } }, status: 'active', sort: 0 },
    })
    srv.putContent('skin', 'later', skinData('나중 스킨'), { normal: 'skin/later/normal.png', mini: 'skin/later/mini.png' }, { at: at + 1000 })
    const rows = await fetchContentRows(api)
    const before = itemsAt(rows, new Date(srv.serverTime()))
    expect(before.map((i) => [i.id, nameOf(i)])).toEqual([['neon', '옛 네온']]) // 나중 스킨은 아직 없음
    expect(nextChange(rows, new Date(srv.serverTime()))?.getTime()).toBe(at)
    const after = itemsAt(rows, new Date(at + 1000))
    expect(after.map((i) => [i.id, nameOf(i)])).toEqual([['later', '나중 스킨'], ['neon', '새 네온']]) // 열쇠(kind/id) 순서
    expect(nextChange(rows, new Date(at + 1000))).toBeNull()
  })

  it('ContentTables 에 이어서 지금 쓰는 표가 바뀜', async () => {
    const { srv, api } = setup()
    srv.putContent('skin', 'neon', skinData(), SKIN_FILES)
    const tables = new ContentTables()
    expect(tables.get('skin', 'neon')).toBeUndefined()
    expect(tables.applyRows(await fetchContentRows(api), new Date(srv.serverTime()))).toBe(true)
    expect(tables.get('skin', 'neon')).toMatchObject({ server: true })
    expect(tables.applyRows(await fetchContentRows(api), new Date(srv.serverTime()))).toBe(false) // 같으면 바꾸지 않음
  })

  it('목록은 kind, sort, id 순서로 받음', async () => {
    const { srv, api } = setup()
    srv.putContent('skin', 'b_skin', skinData('b'), {}, { sort: 2 })
    srv.putContent('skin', 'a_skin', skinData('a'), {}, { sort: 2 })
    srv.putContent('skin', 'c_skin', skinData('c'), {}, { sort: 1 })
    srv.putContent('effect', 'z_eff', { name: '비', price: 1, fps: 5, group: 'weather' }, {})
    const rows = (await fetchContentRows(api)) as { kind: string; id: string }[]
    expect(rows.map((r) => `${r.kind}/${r.id}`)).toEqual(['effect/z_eff', 'skin/c_skin', 'skin/a_skin', 'skin/b_skin'])
    expect(srv.requests.filter((r) => r.name === 'content')).toHaveLength(1)
  })

  it('예약 열이 없는 예전 서버는 예전 열로 다시 읽고, 늘 지금 모습', async () => {
    const { srv, api } = setup()
    srv.putContent('skin', 'neon', skinData(), SKIN_FILES, { at: srv.serverTime() + 999_999_999, prev: null })
    srv.oldContent = true
    const rows = await fetchContentRows(api)
    expect(rows).toHaveLength(1)
    expect('effective_at' in (rows[0] as object)).toBe(false)
    expect(srv.count('select', 'content')).toBe(2) // 새 열로 한 번(거절), 예전 열로 한 번
    expect(itemsAt(rows, new Date(srv.serverTime()))).toHaveLength(1) // 적용 시각이 없으니 늘 지금 칸
  })

  it('예전 서버 말고 다른 오류는 그대로 (다시 읽지 않음)', async () => {
    const { srv, api } = setup()
    srv.contentFail = apiErrorFrom(500, { message: 'boom' })
    await expect(fetchContentRows(api)).rejects.toMatchObject({ status: 500 })
    expect(srv.count('select', 'content')).toBe(1)
    srv.contentFail = null
    srv.offline = true
    await expect(fetchContentRows(api)).rejects.toBeInstanceOf(NetError)
  })

  it('목록이 아닌 답은 오류 (모든 항목을 사라짐으로 보지 않게)', async () => {
    const api = { ...setup().api, select: async () => ({ not: 'a list' }) as unknown as unknown[] }
    await expect(fetchContentRows(api)).rejects.toThrow('모양이 이상해요')
    await expect(fetchPetRows(api)).rejects.toThrow('모양이 이상해요')
  })

  it('oldColumns: 열이 없다는 오류만', () => {
    expect(oldColumns(apiErrorFrom(400, { code: '42703', message: 'column content.effective_at does not exist' }))).toBe(true)
    expect(oldColumns(apiErrorFrom(400, { code: 'PGRST204', message: 'x' }))).toBe(true)
    expect(oldColumns(apiErrorFrom(400, { message: "Could not find the 'prev' column" }))).toBe(true)
    expect(oldColumns(apiErrorFrom(400, { message: 'other' }))).toBe(false)
    expect(oldColumns(apiErrorFrom(500, { message: 'boom' }))).toBe(false)
    expect(oldColumns(new NetError())).toBe(false)
    expect(oldColumns(new Error('prev'))).toBe(false)
  })
})

describe('서버 펫 받기 -> buildAnimals', () => {
  it('서버 펫이 내장 뒤에 붙고, 숨긴 펫은 뽑기에서 빠지도록 hidden', async () => {
    const { srv, api } = setup()
    srv.putPet('web_cat', { name: '웹고양이', weight: 2, rev: 4 })
    srv.putPet('web_old', { name: '숨은펫', status: 'hidden' })
    const rows = await fetchPetRows(api)
    expect((rows as { id: string }[]).map((r) => r.id)).toEqual(['web_cat', 'web_old'])
    const builtin = builtinAnimals()
    const all = buildAnimals(builtin, rows)
    expect(all).toHaveLength(builtin.length + 2)
    const cat = all.find((a) => a.id === 'web_cat')!
    expect(cat).toMatchObject({ name: '웹고양이', weight: 2, server: true, rev: 4 })
    expect(cat.files?.walk).toContain(`/storage/v1/object/public/pets/web_cat/web_cat_walk_32px.gif`)
    expect(all.find((a) => a.id === 'web_old')?.hidden).toBe(true)
  })

  it('같은 id 면 서버가 이김', async () => {
    const { srv, api } = setup()
    const first = builtinAnimals()[0]
    srv.putPet(first.id, { name: '서버 이름' })
    const all = buildAnimals(builtinAnimals(), await fetchPetRows(api))
    expect(all.find((a) => a.id === first.id)?.name).toBe('서버 이름')
    expect(all).toHaveLength(builtinAnimals().length)
  })

  it('id 순서로 받음', async () => {
    const { srv, api } = setup()
    srv.putPet('zz_pet')
    srv.putPet('aa_pet')
    expect(((await fetchPetRows(api)) as { id: string }[]).map((r) => r.id)).toEqual(['aa_pet', 'zz_pet'])
  })
})

describe('시즌 받기', () => {
  it('지금 시즌 {id, name, started_at}', async () => {
    const { srv, api } = setup()
    expect(await currentSeason(api)).toEqual({ id: 1, name: '시즌 1', started_at: '2026-10-31T15:00:00+00:00' })
    srv.startSeason('겨울 시즌')
    expect(await currentSeason(api)).toMatchObject({ id: 2, name: '겨울 시즌' })
  })

  it('답 모양이 이상하면 null (cleanSeason)', () => {
    for (const bad of [null, 'x', [], { id: 0 }, { id: -1 }, { id: true }, { id: 1.5 }, { id: '2' }]) expect(cleanSeason(bad), JSON.stringify(bad)).toBeNull()
    expect(cleanSeason([{ id: 3, name: 5, started_at: null }])).toEqual({ id: 3, name: '', started_at: '' })
    expect(cleanSeason({ id: 3, name: 'x', started_at: 'y' })).toEqual({ id: 3, name: 'x', started_at: 'y' })
  })

  it('시즌 함수가 없는 서버는 오류를 그대로 (부르는 쪽이 예전 서버로 봄)', async () => {
    const { srv, api } = setup()
    srv.rpcs.delete('current_season')
    const e = await currentSeason(api).catch((x) => x)
    expect(e).toBeInstanceOf(ApiError)
    expect(e.status).toBe(404)
  })
})
