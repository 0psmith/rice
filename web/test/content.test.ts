// 서버 콘텐츠(스킨·효과·글꼴·작물) 검사와 내장 + 서버 합치기 테스트.
// 기대값은 파이썬 tests/test_content_core.py(검사·합치기·상점 줄), tests/test_content_net.py(예약 적용: prev),
// tests/test_policy.py 에서 옮겼고, 시각 읽기·행 읽기의 값은 파이썬 net/policy.py, net/content.py 를 직접 돌려 얻은 값입니다.
// 파이썬이 정답이라 웹이 다르게 읽으면 안 됩니다. 진짜 서버에는 닿지 않습니다 (행을 손으로 만들어 넣음).
import { describe, expect, it } from 'vitest'
import { CROPS, DATA, SERVER } from '../src/core/data'
import {
  ContentTables,
  type CropData,
  type EffectData,
  type FontData,
  type Kind,
  type SkinData,
  bundled,
  canHide,
  hideError,
  itemsAt,
  lockedName,
  merge,
  missingSlots,
  nextChange,
  parseRow,
  serverFileUrl,
  validate,
} from '../src/core/content'
import { parseTime } from '../src/core/time'

const BASE = SERVER.url
const FILES = (kind: string, id: string, slots: string[]) =>
  Object.fromEntries(slots.map((s) => [s, `https://files.test/${kind}/${id}/${s}.png`]))
const SHEETS = ['normal', 'mini']
const CROP_SLOTS = ['seed', 'growing', 'harvest']

/** 서버 항목의 정보에서 이름 */
function nameOf(i: { data: unknown }): string {
  return (i.data as { name: string }).name
}
function skinData(name = '네온', price = 500): SkinData {
  const g = bundled('skin')[0].data as SkinData
  return { ...g, name, price, colors: { ...g.colors } }
}
function effectData(name = '서버 비', price = 300, fps = 5): EffectData {
  return { name, price, fps, group: 'weather' }
}
function fontData(name = '서버 도현', price = 10, family = 'Do Hyeon'): FontData {
  return { name, price, family, pixel: null, scale: 1.0, bold: false }
}
function cropData(over: Partial<CropData> = {}): CropData {
  return { name: '구스베리', unlock: 1, price: 100, steps: [10, 20, 30], levels: [[50, 0], [60, 100]], ...over }
}

/** 서버 항목 (apply_server 의 인자 모양: 그림 칸 -> 주소) */
function srv(kind: Kind, id: string, data: unknown, slots: string[] = [], extra: Record<string, unknown> = {}) {
  return { kind, id, data, files: FILES(kind, id, slots), status: 'active', sort: 0, rev: 1, ...extra }
}

describe('내장 콘텐츠 bundled', () => {
  it('내장 순서 그대로, 그림은 res/ 주소', () => {
    expect(bundled('skin')[0]).toMatchObject({ id: 'green', hidden: false, server: false, rev: 0 })
    expect(bundled('skin').map((s) => s.id)).toEqual(DATA.skins.map((s) => s.id))
    expect(bundled('crop')).toHaveLength(51)
    expect(bundled('crop').map((c) => c.data.name)).toEqual(CROPS.map((c) => c.name))
    const green = bundled('skin')[0]
    expect(green.files).toEqual({ normal: null, mini: null }) // 그림 없는 기본 스킨 (단색)
    const study = bundled('skin').find((s) => s.id === 'study')
    expect(study?.files.normal).toBe('res/skins/study_normal_sheet.png')
    const glow = bundled('effect').find((e) => e.id === 'glow_large')
    expect(glow?.files.mini).toBe('res/effects/light/glow_large_mini_sheet.png')
    const fonts = Object.fromEntries(bundled('font').map((f) => [f.id, f.files.font]))
    expect(fonts.default).toBeNull() // 시스템 글꼴: 파일 없음
    expect(fonts.galmuri).toBe('res/fonts/Galmuri11-Bold.ttf')
    const rice = bundled('crop').find((c) => c.id === 'rice')
    expect(rice?.data.name).toBe('쌀')
    expect(rice?.files).toEqual({
      seed: 'res/images/rice_1_seed.png',
      growing: 'res/images/rice_3_growing.png',
      harvest: 'res/images/rice_4_harvest.png',
    })
  })

  it('내장 정보는 모두 검사를 통과한다', () => {
    for (const kind of ['skin', 'effect', 'font', 'crop'] as const) {
      for (const b of bundled(kind)) {
        const { clean, errors } = validate(kind, b.data)
        expect(errors, `${kind}/${b.id}`).toEqual([])
        expect((clean as { name: string }).name).toBe((b.data as { name: string }).name)
      }
    }
  })

  it('고쳐도 내장 원본은 그대로 (매번 새 복사본)', () => {
    const a = bundled('crop')
    ;(a[0].data as CropData).price = 999
    a[0].files.seed = 'x'
    expect(bundled('crop')[0].data.price).toBe(0)
    expect(bundled('crop')[0].files.seed).toBe('res/images/daisy_1_seed.png')
  })
})

describe('정보 검사 validate', () => {
  const words = (errors: string[], word: string) => errors.some((e) => e.includes(word))

  it('스킨', () => {
    const good = skinData()
    const ok = validate('skin', { ...good, colors: { ...good.colors, BG: '#ABCDEF' } })
    expect(ok.errors).toEqual([])
    expect((ok.clean as SkinData).colors.BG).toBe('#abcdef')
    const noOnHot: Record<string, string> = { ...good.colors }
    delete noOnHot.ON_HOT
    const cases: [unknown, string][] = [
      [{ ...good, colors: { ...good.colors, HOT: 'red' } }, 'HOT'],
      [{ ...good, colors: noOnHot }, 'ON_HOT'],
      [{ ...good, price: -1 }, '가격'],
      [{ ...good, price: true }, '가격'],
      [{ ...good, price: 1.5 }, '가격'],
      [{ ...good, name: '  ' }, '이름'],
      [{ ...good, name: '가'.repeat(41) }, '40자'],
    ]
    for (const [bad, word] of cases) expect(words(validate('skin', bad).errors, word), JSON.stringify(bad)).toBe(true)
  })

  it('문제 글은 파이썬과 같은 글자', () => {
    expect(validate('skin', skinData('  ', 1.5)).errors).toEqual([
      '이름을 적어 주세요',
      '가격은 0 이상의 정수로 적어 주세요',
    ])
    expect(validate('skin', skinData('가'.repeat(41))).errors).toEqual(['이름은 40자까지 쓸 수 있어요'])
    expect(validate('skin', { ...skinData(), price: 10 ** 12 + 1 }).errors).toEqual(['가격이 너무 커요'])
    expect(validate('font', { ...fontData(), scale: 0.4 }).errors).toEqual(['크기 배율(scale)은 0.5~2 사이로 적어 주세요'])
    expect(validate('effect', effectData('x', 1, 0)).errors).toEqual([
      '초당 프레임 수(fps)는 1~30 사이의 정수로 적어 주세요',
    ])
    expect(validate('crop', cropData({ steps: [1, 2] })).errors).toEqual([
      '자라는 데 필요한 타자 수(steps)는 양의 정수 3개로 적어 주세요',
    ])
    expect(validate('crop', cropData({ levels: [[10, 5]] })).errors).toEqual(['레벨 1 의 올리는 비용은 0 이어야 해요'])
    expect(validate('crop', cropData({ levels: [[10, 0], [0, 5]] })).errors).toEqual([
      '레벨 2: 수확 코인은 1 이상의 정수로 적어 주세요',
    ])
    expect(validate('crop', cropData({ unlock: 501 })).errors).toEqual(['해금 레벨은 1~500 사이로 적어 주세요'])
    expect(validate('pet' as Kind, {}).errors).toEqual(['모르는 종류예요'])
    expect(validate('skin', 'x').errors).toEqual(['정보가 비어 있어요'])
  })

  it('효과', () => {
    expect(validate('effect', effectData()).errors).toEqual([])
    const noGroup: Partial<EffectData> = effectData()
    delete noGroup.group
    expect((validate('effect', noGroup).clean as EffectData).group).toBe('weather')
    for (const fps of [0, 31, 2.5, null]) expect(validate('effect', effectData('x', 1, fps as number)).errors.length).toBeGreaterThan(0)
    expect(validate('effect', { ...effectData(), group: 'light' }).errors.length).toBeGreaterThan(0)
  })

  it('글꼴', () => {
    const ok = validate('font', fontData())
    expect(ok.errors).toEqual([])
    const c = ok.clean as FontData
    expect([c.pixel, c.scale, c.bold]).toEqual([null, 1.0, false])
    expect(validate('font', { ...fontData(), pixel: 11, scale: 2, bold: true }).errors).toEqual([])
    const bads = [
      { ...fontData(), family: '' },
      { ...fontData(), scale: 0.4 },
      { ...fontData(), scale: 2.1 },
      { ...fontData(), pixel: 5 },
      { ...fontData(), pixel: 65 },
      { ...fontData(), bold: 'yes' },
    ]
    for (const bad of bads) expect(validate('font', bad).errors.length, JSON.stringify(bad)).toBeGreaterThan(0)
  })

  it('작물', () => {
    expect(validate('crop', cropData()).errors).toEqual([])
    expect(validate('crop', cropData({ unlock: 500 })).errors).toEqual([])
    const bads: CropData[] = [
      cropData({ unlock: 0 }),
      cropData({ unlock: 501 }),
      cropData({ price: -5 }),
      cropData({ steps: [1, 2] }),
      cropData({ steps: [1, 0, 3] }),
      cropData({ levels: [] }),
      cropData({ levels: [[10, 5]] }),
      cropData({ levels: [[10, 0], [0, 5]] }),
      cropData({ levels: [[10, 0], [11, -1]] }),
      cropData({ levels: Array.from({ length: 51 }, (_, i) => [i + 1, i === 0 ? 0 : 1]) }),
      cropData({ name: '' }),
      cropData({ name: '가'.repeat(21) }),
    ]
    for (const bad of bads) expect(validate('crop', bad).errors.length, JSON.stringify(bad).slice(0, 80)).toBeGreaterThan(0)
  })

  it('이름 길이는 글자 수 (이모지 한 글자는 1)', () => {
    expect(validate('crop', cropData({ name: '🍓'.repeat(20) })).errors).toEqual([])
    expect(validate('crop', cropData({ name: '🍓'.repeat(21) })).errors.length).toBe(1)
  })
})

describe('지킬 것', () => {
  it('숨길 수 있는지', () => {
    expect(canHide('skin', 'green')).toBe(false)
    expect(canHide('font', 'default')).toBe(false)
    expect(canHide('crop', 'daisy')).toBe(false) // 처음부터 가진 작물
    expect(canHide('crop', 'rice')).toBe(true) // 레벨디자인 v2 부터 쌀은 사는 작물
    expect(canHide('crop', 'x', { price: 0, unlock: 1 })).toBe(false)
    expect(canHide('crop', 'walnut')).toBe(true)
    expect(canHide('skin', 'blue')).toBe(true)
    expect(hideError('skin', 'green')).toContain('숨길 수 없어요')
    expect(hideError('skin', 'green')).toBe('기본 스킨은 숨길 수 없어요')
    expect(hideError('crop', 'daisy')).toBe('처음부터 가지고 시작하는 작물은 숨길 수 없어요')
  })

  it('이름 잠금 (내장 작물만)', () => {
    expect(lockedName('crop', 'rice')).toBe('쌀')
    expect(lockedName('crop', 'daisy')).toBe('데이지')
    expect(lockedName('crop', 'gooseberry')).toBeNull()
    expect(lockedName('skin', 'green')).toBeNull()
  })

  it('꼭 있어야 하는데 없는 그림 칸', () => {
    expect(missingSlots('skin', 'x', [])).toEqual([])
    expect(missingSlots('effect', 'x', ['normal'])).toEqual(['mini'])
    expect(missingSlots('font', 'default', [])).toEqual([])
    expect(missingSlots('font', 'x', [])).toEqual(['font'])
    expect(missingSlots('crop', 'x', ['seed'])).toEqual(['growing', 'harvest'])
  })
})

describe('합치기 merge', () => {
  it('서버가 그 자리에서 이기고, 서버에만 있는 것은 (sort, id) 순서로 뒤에', () => {
    const items = [
      srv('skin', 'zeta', skinData('제타'), SHEETS, { sort: 5 }),
      srv('skin', 'alpha', skinData('알파'), [], { sort: 9 }),
      srv('skin', 'beta', skinData('베타'), [], { sort: 1 }),
      srv('skin', 'blue', skinData('새 파랑', 1234), SHEETS),
      srv('skin', 'pink', { ...skinData('분홍', 1000) }, [], { status: 'hidden' }),
      srv('crop', 'gooseberry', cropData(), CROP_SLOTS),
    ]
    const base = bundled('skin')
    const got = merge('skin', items)
    const ids = got.map((s) => s.id)
    expect(ids.slice(0, base.length)).toEqual(base.map((s) => s.id)) // 내장 순서 그대로
    expect(ids.slice(base.length)).toEqual(['beta', 'zeta', 'alpha']) // 서버 것은 sort 순서
    const blue = got.find((s) => s.id === 'blue')
    expect([blue?.data.name, blue?.data.price, blue?.server, blue?.rev]).toEqual(['새 파랑', 1234, true, 1])
    expect(blue?.files).toEqual(FILES('skin', 'blue', SHEETS))
    expect(got.find((s) => s.id === 'pink')?.hidden).toBe(true)
    expect(got.find((s) => s.id === 'green')?.server).toBe(false)
    // 서버 것으로 바꾸면 내장 그림은 따라오지 않음 (서버가 준 칸만)
    expect(got.find((s) => s.id === 'alpha')?.files).toEqual({ normal: null, mini: null })
    const crops = merge('crop', items)
    expect(crops.find((c) => c.id === 'gooseberry')?.data.levels).toEqual([[50, 0], [60, 100]])
    expect(crops).toHaveLength(52)
    expect(merge('skin', [])).toEqual(bundled('skin')) // 서버 것이 없으면 내장 그대로
  })

  it('기본 스킨·글꼴, 처음부터 가진 작물, 작물 이름, 겹치는 이름', () => {
    const daisy = bundled('crop').find((c) => c.id === 'daisy')!.data
    const items = [
      srv('skin', 'green', { ...skinData('초록', 99) }, [], { status: 'hidden' }),
      srv('font', 'default', { ...fontData('기본', 5, 'Malgun Gothic') }, ['font'], { status: 'hidden' }),
      srv('crop', 'daisy', { ...daisy, name: '꽃', price: 7 }, CROP_SLOTS, { status: 'hidden' }),
      srv('crop', 'dupe', cropData({ name: '쌀' }), CROP_SLOTS),
      srv('crop', 'dupe2', cropData({ name: '새 작물' }), CROP_SLOTS, { sort: 1 }),
      srv('crop', 'dupe3', cropData({ name: '새 작물' }), CROP_SLOTS, { sort: 2 }), // 같은 서버 작물끼리도 이름이 겹치면 뒤의 것은 뺌
      srv('skin', 'badcolor', { ...skinData(), colors: { BG: '#000000' } }),
      srv('effect', 'nofile', effectData()),
      srv('skin', 'Bad-Id', skinData()),
      { kind: 'pet', id: 'cat' },
      'garbage',
      null,
    ]
    const skins = merge('skin', items)
    const g = skins.find((s) => s.id === 'green')!
    expect([g.data.name, g.data.price, g.hidden]).toEqual(['초록', 0, false]) // 숨김·가격은 지킴
    const fonts = merge('font', items)
    const d = fonts.find((f) => f.id === 'default')!
    expect([d.data.price, d.hidden]).toEqual([0, false])
    for (const sid of ['badcolor', 'Bad-Id']) expect(skins.find((s) => s.id === sid)).toBeUndefined()
    expect(merge('effect', items).find((e) => e.id === 'nofile')).toBeUndefined()
    const crops = merge('crop', items)
    const r = crops.find((c) => c.id === 'daisy')!
    expect([r.data.name, r.data.price, r.hidden]).toEqual(['데이지', 7, false]) // 이름은 내장 그대로, 숨기지 않음
    expect(crops.map((c) => c.data.name)).not.toContain('꽃')
    expect(crops.filter((c) => c.data.name === '쌀').map((c) => c.id)).toEqual(['rice'])
    expect(crops.filter((c) => c.data.name === '새 작물').map((c) => c.id)).toEqual(['dupe2'])
  })

  it('서버 값이 나쁘면 그 항목만 빼고 내장으로', () => {
    const items = [
      srv('skin', 'blue', { ...skinData(), colors: {} }, SHEETS), // 검사 실패
      srv('skin', 'pink', skinData('분홍', 7), SHEETS, { rev: 'x', sort: 'y' }), // 몇 번째인지 못 읽으면 0
    ]
    const skins = merge('skin', items)
    expect(skins.find((s) => s.id === 'blue')?.server).toBe(false)
    const pink = skins.find((s) => s.id === 'pink')!
    expect([pink.server, pink.rev]).toEqual([true, 0])
  })

  it('숨긴 가진 작물은 숨기지 않지만 숨길 수 있는 작물은 숨긴다', () => {
    const walnut = bundled('crop').find((c) => c.id === 'walnut')!
    const got = merge('crop', [srv('crop', 'walnut', walnut.data, CROP_SLOTS, { status: 'hidden' })])
    expect(got.find((c) => c.id === 'walnut')?.hidden).toBe(true)
  })

  it('같은 id 가 두 번 오면 뒤의 것', () => {
    const got = merge('skin', [srv('skin', 'x1', skinData('앞')), srv('skin', 'x1', skinData('뒤'))])
    expect(got.filter((s) => s.id === 'x1').map((s) => s.data.name)).toEqual(['뒤'])
  })
})

describe('시각 읽기 parseTime (값은 파이썬 parse_time)', () => {
  const secs = (v: unknown) => {
    const d = parseTime(v)
    return d === null ? null : d.getTime() / 1000
  }
  it('여러 모양', () => {
    expect(secs('2026-12-04T05:07:00+00:00')).toBe(1796360820)
    expect(secs('2026-12-04T05:07:00Z')).toBe(1796360820)
    expect(secs('2026-12-04T05:07:00.123456+00:00')).toBe(1796360820.123)
    expect(secs('2026-12-04 05:07:00+09:00')).toBe(1796328420)
    expect(secs('2026-12-04T05:07:00+09')).toBe(1796328420)
    expect(secs('2026-12-04T05:07:00')).toBe(1796360820) // 시간대가 없으면 UTC
    expect(secs('2026-12-04T05:07')).toBe(1796360820)
    expect(secs('2026-12-04')).toBe(1796342400)
    expect(secs('  2026-12-04T05:07:00Z ')).toBe(1796360820)
    expect(secs(1800000000)).toBe(1800000000) // 숫자는 epoch 초
  })
  it('읽을 수 없으면 null', () => {
    for (const v of ['nope', '', null, undefined, true, '2026-13-01T00:00:00Z', Number.NaN, {}]) expect(secs(v), String(v)).toBeNull()
  })
})

describe('서버 행 읽기 parseRow (값은 파이썬 net/content.py parse_row)', () => {
  const row = {
    kind: 'skin',
    id: 'neon',
    data: { a: 1 },
    files: {
      normal: { path: 'skin/neon/normal.png', sha: 'ABCDEF12' },
      mini: { path: 'skin/neon/mini.png', sha: 'abcdef12', w: '216', h: 216.0, bytes: true },
    },
    status: 'weird',
    sort: '3',
    rev: -4,
    effective_at: '2026-12-04T05:07:00Z',
  }

  it('정리한 모양', () => {
    const p = parseRow(row)!
    expect(p.files).toEqual({
      normal: { path: 'skin/neon/normal.png', sha: null, w: 0, h: 0, bytes: 0 }, // 대문자 지문은 버림
      mini: { path: 'skin/neon/mini.png', sha: 'abcdef12', w: 0, h: 216, bytes: 0 },
    })
    expect([p.status, p.sort, p.rev, p.kind, p.id, p.prev]).toEqual(['active', 3, 0, 'skin', 'neon', null])
    expect(p.at?.getTime()).toBe(1796360820000)
    expect(p.data).toEqual({ a: 1 })
  })

  it('쓸 수 없는 행은 null', () => {
    expect(parseRow('junk')).toBeNull()
    expect(parseRow({ ...row, kind: 'pet' })).toBeNull()
    expect(parseRow({ ...row, id: 'Bad-Id' })).toBeNull()
    expect(parseRow({ ...row, id: 7 })).toBeNull()
    const badPaths = [
      'skin/neon/../x.png',
      'crop/neon/normal.png', // 종류가 다름
      'skin/other/normal.png', // id 가 다름
      'skin/neon/.hidden.png',
      'skin/neon/sub/normal.png',
      '/skin/neon/normal.png',
      'skin/neon/normal.exe',
      'skin\\neon\\normal.png',
      null,
    ]
    for (const path of badPaths) {
      expect(parseRow({ ...row, files: { normal: { path } } }), String(path)).toBeNull()
    }
    expect(parseRow({ ...row, files: { ...row.files, later: { path: 'skin/neon/a.png' } } })).toEqual(parseRow(row)) // 모르는 칸은 그 칸만 건너뜀
    expect(parseRow({ ...row, files: { normal: 'x' } })).toBeNull()
    expect(parseRow({ ...row, prev: { files: { normal: { path: '../x.png' } } } })).toBeNull() // 예전 모습이 이상해도
  })

  it('예전 서버(적용 시각 칸 없음)는 at 이 null', () => {
    const p = parseRow({ kind: 'skin', id: 'a', data: {}, files: {} })!
    expect(p.at).toBeNull()
    expect(p.prev).toBeNull()
    expect(parseRow({ ...row, effective_at: 'nope' })!.at).toBeNull()
  })

  it('prev 도 같은 방식으로 정리', () => {
    const p = parseRow({
      ...row,
      prev: { data: { b: 2 }, files: { normal: { path: 'skin/neon/old.png' } }, status: 'hidden', sort: 9 },
    })!
    expect(p.prev).toEqual({
      data: { b: 2 },
      files: { normal: { path: 'skin/neon/old.png', sha: null, w: 0, h: 0, bytes: 0 } },
      status: 'hidden',
      sort: 9,
    })
  })
})

describe('서버 파일 주소', () => {
  it('공개 버킷 주소 + ?v=지문 앞 8자 (없으면 rev)', () => {
    expect(serverFileUrl('content', 'skin/neon/normal_1a2b3c4d.png', '1a2b3c4d5e6f7a8b')).toBe(
      `${BASE}/storage/v1/object/public/content/skin/neon/normal_1a2b3c4d.png?v=1a2b3c4d`,
    )
    expect(serverFileUrl('pets', 'cat/cat_walk_32px.gif', 3)).toBe(
      `${BASE}/storage/v1/object/public/pets/cat/cat_walk_32px.gif?v=3`,
    )
  })
})

describe('예약 적용 itemsAt / nextChange (파이썬 ContentCache.items(now) / next_change(now))', () => {
  const NOW = Date.UTC(2026, 11, 4, 5, 0, 0) // 서버 시각
  const iso = (ms: number) => new Date(ms).toISOString()
  const sha = (c: string) => c.repeat(16)

  /** 이미 적용된 '옛 네온'을 '새 네온'(다른 파일 이름)으로 1시간 뒤에 바꾸는 예약 + 30분 뒤 새로 나타나는 작물 */
  function scheduled(): Record<string, any>[] {
    return [
      {
        kind: 'skin',
        id: 'neon',
        data: skinData('새 네온'),
        files: {
          normal: { path: 'skin/neon/normal_new.png', sha: sha('b') },
          mini: { path: 'skin/neon/mini_new.png', sha: sha('c') },
        },
        status: 'active',
        sort: 0,
        rev: 2,
        effective_at: iso(NOW + 3600_000),
        prev: {
          data: skinData('옛 네온'),
          files: { normal: { path: 'skin/neon/normal.png', sha: sha('a') }, mini: { path: 'skin/neon/mini.png', sha: sha('d') } },
          status: 'active',
          sort: 0,
        },
      },
      {
        kind: 'crop',
        id: 'gooseberry',
        data: cropData(),
        files: Object.fromEntries(CROP_SLOTS.map((s) => [s, { path: `crop/gooseberry/${s}_1a2b3c4d.png`, sha: sha('e') }])),
        status: 'active',
        sort: 0,
        rev: 1,
        effective_at: iso(NOW + 1800_000),
      },
    ]
  }
  const byId = (rows: unknown[], now: number) => Object.fromEntries(itemsAt(rows, new Date(now)).map((i) => [i.id, i]))
  const fileUrl = (path: string, c: string) => `${BASE}/storage/v1/object/public/content/${path}?v=${c.repeat(8)}`

  it('적용 시각 전에는 prev, 없으면 아직 없음', () => {
    const before = byId(scheduled(), NOW)
    expect(nameOf(before.neon)).toBe('옛 네온')
    expect(before.neon.files.normal).toBe(fileUrl('skin/neon/normal.png', 'a'))
    expect(before.gooseberry).toBeUndefined() // prev 가 없으면 그 시각까지 없음
  })

  it('중간: 작물은 나타났고 네온은 아직 예전 모습', () => {
    const mid = byId(scheduled(), NOW + 1801_000)
    expect([nameOf(mid.neon), 'gooseberry' in mid]).toEqual(['옛 네온', true])
    expect(mid.gooseberry.files.seed).toBe(fileUrl('crop/gooseberry/seed_1a2b3c4d.png', 'e'))
  })

  it('적용 시각이 지나면 새 값', () => {
    const after = byId(scheduled(), NOW + 3601_000)
    expect(nameOf(after.neon)).toBe('새 네온')
    expect(after.neon.files.normal).toBe(fileUrl('skin/neon/normal_new.png', 'b'))
    expect(after.neon.rev).toBe(2)
    expect(after.gooseberry).toBeDefined()
  })

  it('딱 적용 시각이면 이미 적용 (now < at 일 때만 예전 모습)', () => {
    expect(nameOf(byId(scheduled(), NOW + 3600_000).neon)).toBe('새 네온')
    expect(nameOf(byId(scheduled(), NOW + 3599_999).neon)).toBe('옛 네온')
  })

  it('다음 바뀔 때', () => {
    const rows = scheduled()
    expect(nextChange(rows, new Date(NOW))?.getTime()).toBe(NOW + 1800_000)
    expect(nextChange(rows, new Date(NOW + 1801_000))?.getTime()).toBe(NOW + 3600_000)
    expect(nextChange(rows, new Date(NOW + 3601_000))).toBeNull()
    expect(nextChange(rows, new Date(NOW + 1800_000))?.getTime()).toBe(NOW + 3600_000) // 지금 바뀐 것은 다음이 아님
  })

  it('규칙에 맞지 않는 예약은 다음 바뀔 때로 치지 않는다 (받아 두지 않는 행)', () => {
    const rows = scheduled()
    rows[1].data.steps = [1, 2]
    expect(nextChange(rows, new Date(NOW))?.getTime()).toBe(NOW + 3600_000)
    const noPrevFiles = scheduled()
    noPrevFiles[0].prev.data = { ...skinData(), colors: {} } // 예전 모습이 이 앱 규칙에 안 맞음
    expect(nextChange(noPrevFiles, new Date(NOW))?.getTime()).toBe(NOW + 1800_000)
  })

  describe('행 하나가 이 앱 규칙에 맞지 않으면 행째로 뺀다 (파이썬 ContentCache._sync: 지금 모습과 prev 둘 다 검사)', () => {
    const BAD = { ...skinData(), colors: {} } // 색이 모자라 validate 에 걸림

    it('지금 모습이 이상하면 예약 전(prev 를 보일 때)에도 그 행은 없음', () => {
      const rows = scheduled()
      rows[0].data = BAD
      expect(byId(rows, NOW).neon).toBeUndefined() // prev 는 멀쩡해도 행째로 뺌
      expect(byId(rows, NOW + 3601_000).neon).toBeUndefined()
      expect(byId(rows, NOW).gooseberry).toBeUndefined() // 다른 행은 그대로 (작물은 아직 나타나기 전)
      expect(byId(rows, NOW + 1801_000).gooseberry).toBeDefined()
    })

    it('아직 적용 전인 예약의 prev 가 이상하면 행째로 뺌, 적용된 뒤에는 prev 를 보지 않아 나타남', () => {
      const rows = scheduled()
      rows[0].prev.data = BAD
      expect(byId(rows, NOW).neon).toBeUndefined() // 적용 전: prev 도 검사 대상이라 행째로 뺌
      expect(byId(rows, NOW + 3599_999).neon).toBeUndefined()
      expect(nameOf(byId(rows, NOW + 3600_000).neon)).toBe('새 네온') // 적용됨: prev 는 받지 않음
      expect(nameOf(byId(rows, NOW + 7200_000).neon)).toBe('새 네온')
    })

    it('적용 시각이 없는 행(이미 적용됨)의 prev 는 이상해도 상관없음', () => {
      const rows = scheduled()
      rows[0].effective_at = iso(NOW - 1000)
      rows[0].prev.data = BAD
      expect(nameOf(byId(rows, NOW).neon)).toBe('새 네온')
    })

    it('꼭 있어야 할 그림 칸이 모자라도 행째로 뺌', () => {
      const rows = scheduled()
      delete rows[1].files.seed // 작물은 세 칸 다 있어야 함
      expect(byId(rows, NOW + 1801_000).gooseberry).toBeUndefined()
      expect(nameOf(byId(rows, NOW + 1801_000).neon)).toBe('옛 네온') // 다른 행은 그대로
    })
  })

  it('예전 서버(적용 시각 없음)는 늘 지금 칸', () => {
    const rows = [{ kind: 'skin', id: 'neon', data: skinData(), files: {}, status: 'hidden', sort: 2, rev: 4 }]
    const [it] = itemsAt(rows, new Date(NOW))
    expect([it.status, it.sort, it.rev]).toEqual(['hidden', 2, 4])
    expect(nextChange(rows, new Date(NOW))).toBeNull()
  })

  it('이상한 행은 건너뜀', () => {
    const rows = [...scheduled(), 'junk', { kind: 'pet', id: 'x' }, null]
    expect(itemsAt(rows, new Date(NOW + 7200_000)).map((i) => i.id)).toEqual(['gooseberry', 'neon']) // 열쇠(kind/id) 순서
  })

  it('itemsAt -> merge 로 예약 전후의 표가 달라진다', () => {
    const rows = scheduled()
    const nameNow = merge('skin', itemsAt(rows, new Date(NOW))).find((s) => s.id === 'neon')!.data.name
    const nameLater = merge('skin', itemsAt(rows, new Date(NOW + 3601_000))).find((s) => s.id === 'neon')!.data.name
    expect([nameNow, nameLater]).toEqual(['옛 네온', '새 네온'])
    expect(merge('crop', itemsAt(rows, new Date(NOW))).some((c) => c.id === 'gooseberry')).toBe(false)
    expect(merge('crop', itemsAt(rows, new Date(NOW + 1801_000))).some((c) => c.id === 'gooseberry')).toBe(true)
  })
})

describe('ContentTables', () => {
  it('처음에는 내장 표', () => {
    const t = new ContentTables()
    expect(t.items('crop')).toHaveLength(51)
    expect(t.get('skin', 'green')?.data.name).toBe(DATA.skins[0].data.name)
    expect(t.get('skin', 'nope')).toBeUndefined()
    expect(t.cropByName('쌀')?.id).toBe('rice')
    expect(t.get('crop', 'rice')?.data.name).toBe('쌀') // 작물도 id 로 찾음
    expect(t.cropByName('rice')).toBeUndefined() // 이름과 id 는 다름
    expect(t.generation).toBe(0)
  })

  it('작물 표는 farm.ts 가 받는 모양 (이름·가격·해금·레벨표)으로도 꺼낼 수 있음', () => {
    const rows = new ContentTables().cropRows()
    expect(rows).toHaveLength(51)
    expect(rows[1]).toMatchObject({ id: 'rice', name: '쌀', price: 2800, unlock: 5, hidden: false })
    expect(rows[1].levels[1]).toEqual(CROPS[1].levels[1])
    expect(rows.map((r) => r.name)).toEqual(CROPS.map((c) => c.name))
  })

  it('applyServer: 표를 바꾸고, 같으면 아무것도 안 함', () => {
    const t = new ContentTables()
    const items = [
      srv('skin', 'zeta', skinData('제타'), SHEETS, { sort: 5 }),
      srv('skin', 'blue', skinData('새 파랑', 1234), SHEETS),
      srv('skin', 'pink', skinData('분홍', 1000), [], { status: 'hidden' }),
      srv('crop', 'gooseberry', cropData(), CROP_SLOTS),
    ]
    expect(t.applyServer(items)).toBe(true)
    expect(t.generation).toBe(1)
    expect(t.get('skin', 'blue')?.data).toMatchObject({ name: '새 파랑', price: 1234 })
    expect(t.cropByName('구스베리')?.data.levels).toEqual([[50, 0], [60, 100]])
    expect(t.get('crop', 'gooseberry')?.server).toBe(true)
    expect(t.cropRows().map((c) => c.name)).toContain('구스베리')
    expect(t.applyServer(items)).toBe(false) // 같으면 그대로
    expect(t.generation).toBe(1)
    expect(t.applyServer([])).toBe(true) // 서버 것이 빠지면 내장으로
    expect(t.get('skin', 'zeta')).toBeUndefined()
    expect(t.get('skin', 'blue')?.data.price).toBe(1000)
    expect(t.cropByName('구스베리')).toBeUndefined()
    expect(t.generation).toBe(2)
  })

  it('applyRows: 서버 시각에 맞는 모습으로', () => {
    const t = new ContentTables()
    const at = Date.UTC(2026, 11, 4, 6, 0, 0)
    const rows = [
      {
        kind: 'skin',
        id: 'neon',
        data: skinData('새 네온'),
        files: {},
        sort: 0,
        rev: 2,
        effective_at: new Date(at).toISOString(),
        prev: { data: skinData('옛 네온'), files: {}, status: 'active', sort: 0 },
      },
    ]
    t.applyRows(rows, new Date(at - 1000))
    expect(t.get('skin', 'neon')?.data.name).toBe('옛 네온')
    expect(t.applyRows(rows, new Date(at))).toBe(true)
    expect(t.get('skin', 'neon')?.data.name).toBe('새 네온')
  })

  it('set: 한 종류의 표를 그대로 바꿔 끼움', () => {
    const t = new ContentTables()
    t.set('skin', bundled('skin').slice(0, 2))
    expect(t.items('skin').map((s) => s.id)).toEqual(['green', 'blue'])
    expect(t.generation).toBe(1)
    t.set('crop', bundled('crop').slice(0, 3))
    expect(t.cropRows().map((c) => c.name)).toEqual(['데이지', '쌀', '보리'])
    expect(t.cropByName('별')).toBeUndefined()
  })

  it('팔 수 있는지: 표에 있고 숨기지 않음 (작물은 이름으로)', () => {
    const t = new ContentTables()
    const walnut = bundled('crop').find((c) => c.id === 'walnut')!
    const pink = bundled('skin').find((s) => s.id === 'pink')!
    t.applyServer([
      srv('skin', 'pink', pink.data, [], { status: 'hidden' }),
      srv('skin', 'zeta', skinData('제타'), SHEETS),
      srv('crop', 'walnut', walnut.data, CROP_SLOTS, { status: 'hidden' }),
    ])
    expect(t.sellable('skin', 'pink')).toBe(false)
    expect(t.sellable('skin', 'zeta')).toBe(true)
    expect(t.sellable('skin', 'nope')).toBe(false)
    expect(t.sellable('skin', 'green')).toBe(true)
    expect(t.sellable('crop', '호두')).toBe(false) // 숨김
    expect(t.sellable('crop', 'walnut')).toBe(false) // 이름이 아니라 id 면 없는 작물
    expect(t.sellable('crop', '쌀')).toBe(true)
    expect(t.sellable('crop', '없는 작물')).toBe(false)
  })

  it('목록: 숨긴 것은 이미 가진 사람에게만 (작물은 이름)', () => {
    const t = new ContentTables()
    const pink = bundled('skin').find((s) => s.id === 'pink')!
    const walnut = bundled('crop').find((c) => c.id === 'walnut')!
    t.applyServer([
      srv('skin', 'pink', pink.data, [], { status: 'hidden' }),
      srv('crop', 'walnut', walnut.data, CROP_SLOTS, { status: 'hidden' }),
    ])
    const ids = (kind: 'skin' | 'crop', owned: string[]) => t.listed(kind, owned).map((e) => e.id)
    expect(ids('skin', ['green'])).not.toContain('pink')
    expect(ids('skin', ['green', 'pink'])).toContain('pink')
    expect(ids('skin', ['green', 'pink'])).toHaveLength(bundled('skin').length) // 순서와 수는 표 그대로
    expect(ids('crop', ['데이지', '쌀'])).not.toContain('walnut')
    expect(ids('crop', ['데이지', '쌀', '호두'])).toContain('walnut')
    expect(ids('crop', ['walnut'])).not.toContain('walnut') // 작물은 이름으로 가졌는지 봄
    expect(t.listed('skin', new Set(['pink'])).some((e) => e.id === 'pink')).toBe(true)
  })

  it('이미 산 숨긴 스킨은 표에 남아 있어 쓸 수 있다 (get 으로 찾음)', () => {
    const t = new ContentTables()
    t.applyServer([srv('skin', 'pink', skinData('분홍'), [], { status: 'hidden' })])
    expect(t.get('skin', 'pink')?.hidden).toBe(true)
    expect(t.sellable('skin', 'pink')).toBe(false)
  })

  it('가격이 바뀐 서버 스킨', () => {
    const t = new ContentTables()
    const blue = bundled('skin').find((s) => s.id === 'blue')!
    t.applyServer([srv('skin', 'blue', { ...blue.data, price: 4321 })])
    expect(t.get('skin', 'blue')?.data.price).toBe(4321)
  })

  it('그림 주소: fileOf, cropFile', () => {
    const t = new ContentTables()
    expect(t.fileOf('skin', 'study', 'normal')).toBe('res/skins/study_normal_sheet.png')
    expect(t.fileOf('skin', 'green', 'normal')).toBeNull()
    expect(t.fileOf('skin', 'nope', 'normal')).toBeNull()
    expect(t.fileOf('effect', 'glow_large', 'mini')).toBe('res/effects/light/glow_large_mini_sheet.png')
    expect(t.fileOf('skin', 'study', 'font')).toBeNull() // 없는 칸
    expect(t.cropFile('쌀', 0)).toBe('res/images/rice_1_seed.png')
    expect(t.cropFile('쌀', 1)).toBe('res/images/sprout.png') // 새싹은 모든 작물이 같은 그림
    expect(t.cropFile('쌀', 2)).toBe('res/images/rice_3_growing.png')
    expect(t.cropFile('국화', 3)).toBe('res/images/chrysanthemum_4_harvest.png')
    expect(t.cropFile('없는 작물', 1)).toBeNull()
    expect(t.cropFile('쌀', 4)).toBeNull()
    expect(t.cropFile('쌀', -1)).toBeNull()
    t.applyServer([srv('crop', 'gooseberry', cropData(), CROP_SLOTS)])
    expect(t.cropFile('구스베리', 3)).toBe('https://files.test/crop/gooseberry/harvest.png')
    expect(t.cropFile('구스베리', 1)).toBe('res/images/sprout.png')
    expect(t.fileOf('crop', 'gooseberry', 'seed')).toBe('https://files.test/crop/gooseberry/seed.png')
  })

  it('글꼴은 내장이든 서버 것이든 쓸 수 있고, 그림 못 불러온 글꼴만 끌 수 있다', () => {
    const t = new ContentTables()
    expect(t.fontOk('default')).toBe(true) // 시스템 글꼴
    expect(t.fontOk('gaegu')).toBe(true) // 파일이 있는 내장 글꼴도 웹은 쓸 수 있음
    expect(t.fontOk('nope')).toBe(false)
    t.applyServer([srv('font', 'srvfont', fontData(), ['font'])])
    expect(t.fontOk('srvfont')).toBe(true)
    t.setFontOk('srvfont', false) // 글꼴 파일을 불러오지 못함
    expect(t.fontOk('srvfont')).toBe(false)
    t.applyServer([srv('font', 'srvfont', fontData(), ['font'])]) // 같은 파일이면 이어 받음
    expect(t.fontOk('srvfont')).toBe(false)
    t.applyServer([srv('font', 'srvfont', fontData(), ['font'], { files: { font: 'https://files.test/font/srvfont/other.ttf' } })])
    expect(t.fontOk('srvfont')).toBe(true) // 다른 파일이면 다시 시도
    t.setFontOk('srvfont', false)
    t.setFontOk('srvfont', true)
    expect(t.fontOk('srvfont')).toBe(true)
  })

  it('표를 아는 숨기기·이름 잠금', () => {
    const t = new ContentTables()
    t.applyServer([srv('crop', 'gooseberry', cropData({ price: 0, unlock: 1 }), CROP_SLOTS)])
    expect(t.hideError('crop', 'gooseberry')).toContain('숨길 수 없어요') // 지금 표에서 처음부터 가진 작물
    expect(t.canHide('crop', 'walnut')).toBe(true)
    expect(t.lockedName('crop', 'gooseberry')).toBe('구스베리') // 서버에 이미 있는 작물 이름
    expect(t.lockedName('crop', 'rice')).toBe('쌀')
    expect(t.lockedName('crop', 'nothing')).toBeNull()
  })

  it('웹은 내장 표를 알고 있는 작물 id 목록과 같다 (CROP_IMG)', () => {
    expect(new ContentTables().items('crop').map((c) => c.id)).toEqual(Object.values(DATA.crop_img))
  })
})
