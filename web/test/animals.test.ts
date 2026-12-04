// 펫 목록 합치기 테스트 (파이썬 core/animals.py, net/pets.py 의 parse_row / to_animal / merge_animals / gacha_pool).
// 기대값은 파이썬 tests/test_pets_server_core.py, tests/test_net_pets.py 에서 옮겼고, 서버 행을 읽은 값은
// 파이썬 net/pets.py 를 직접 돌려 얻은 값입니다. 진짜 서버에는 닿지 않습니다 (행을 손으로 만들어 넣음).
import { describe, expect, it } from 'vitest'
import { ANIMALS as BUNDLED, SERVER } from '../src/core/data'
import {
  type Animal,
  buildAnimals,
  builtinAnimals,
  cleanAnimal,
  gachaPool,
  mergeAnimals,
  parsePetRow,
  setAnimals,
  toAnimal,
  visibleAnimals,
} from '../src/core/animals'

const PETS = `${SERVER.url}/storage/v1/object/public/pets`

function petRow(aid: string, over: Record<string, unknown> = {}) {
  return {
    id: aid,
    name: aid,
    weight: 1,
    status: 'active',
    fps: 8,
    rev: 1,
    updated_at: 't',
    motions: Object.fromEntries(
      ['walk', 'idle', 'rest'].map((m) => [m, { path: `${aid}/${aid}_${m}_32px.gif`, size: 32, frames: 3 }]),
    ),
    ...over,
  }
}

describe('내장 펫', () => {
  it('내장 목록을 그대로 (60마리, id 는 겹치지 않음)', () => {
    const b = builtinAnimals()
    expect(b).toHaveLength(BUNDLED.length)
    expect(new Set(b.map((a) => a.id)).size).toBe(b.length)
    expect(b[0]).toEqual({ id: 'bear_moon', name: BUNDLED[0].name, weight: 1.0 })
    expect(b.every((a) => a.hidden === undefined)).toBe(true) // 합칠 때 hidden: false 가 붙음
  })

  it('고쳐도 내장 원본은 그대로', () => {
    builtinAnimals()[0].name = '바꿈'
    expect(builtinAnimals()[0].name).toBe(BUNDLED[0].name)
  })
})

describe('항목 정리 cleanAnimal / setAnimals (파이썬 _clean_entry / set_animals)', () => {
  it('이름이 없으면 id, 가중치는 0보다 큰 수 (아니면 1), 다른 키는 그대로', () => {
    expect(cleanAnimal({ id: 'a', name: '', weight: 'x', files: { walk: '/p' }, hidden: true, rev: 3 })).toEqual({
      id: 'a',
      name: 'a',
      weight: 1.0,
      files: { walk: '/p' },
      hidden: true,
      rev: 3,
    })
    expect(cleanAnimal({ id: 7, weight: -1 })).toEqual({ id: '7', name: '7', weight: 1.0 })
    expect(cleanAnimal({ id: 'a', weight: '2.5' })?.weight).toBe(2.5) // 글자 숫자도 읽음
    expect(cleanAnimal({ id: 'a', weight: 0 })?.weight).toBe(1.0)
    expect(cleanAnimal({ id: 'a', weight: Number.POSITIVE_INFINITY })?.weight).toBe(1.0)
    expect(cleanAnimal({ id: 'a', weight: Number.NaN })?.weight).toBe(1.0)
  })

  it('쓸 수 없는 것은 null', () => {
    expect(cleanAnimal({ name: 'id 없음' })).toBeNull()
    expect(cleanAnimal({ id: '' })).toBeNull()
    expect(cleanAnimal('junk')).toBeNull()
    expect(cleanAnimal(null)).toBeNull()
    expect(cleanAnimal([1])).toBeNull()
  })

  it('setAnimals: 같은 id 는 처음 것만', () => {
    const got = setAnimals([
      { id: 'a', name: '', weight: 'x', files: { walk: '/p' }, hidden: true, rev: 3 },
      { id: 'a', name: '겹침' },
      { name: 'id 없음' },
      'junk',
      { id: 7, weight: -1 },
    ])
    expect(got.map((a) => a.id)).toEqual(['a', '7'])
    expect(got[0]).toEqual({ id: 'a', name: 'a', weight: 1.0, files: { walk: '/p' }, hidden: true, rev: 3 })
    expect(got[1].weight).toBe(1.0)
  })
})

describe('합치기 mergeAnimals (파이썬 core.animals.merge / net.pets.merge_animals)', () => {
  const builtin: Animal[] = [
    { id: 'cat', name: '고양이', weight: 1.0 },
    { id: 'dog', name: '강아지', weight: 1.0 },
  ]
  const server: Animal[] = [
    { id: 'dog', name: '새 강아지', weight: 2.0, hidden: false, files: {} },
    { id: 'owl', name: '부엉이', weight: 0.5, hidden: true, files: {} },
  ]

  it('내장 순서 그대로, 같은 id 는 그 자리에서 서버가 이기고, 새 서버 펫은 뒤에', () => {
    const got = mergeAnimals(builtin, server)
    expect(got.map((a) => a.id)).toEqual(['cat', 'dog', 'owl'])
    expect(got[1].name).toBe('새 강아지')
    expect(got[0].hidden).toBe(false)
    expect(gachaPool(got).map((a) => a.id)).toEqual(['cat', 'dog'])
    expect('hidden' in builtin[0]).toBe(false) // 원래 목록은 바꾸지 않음
  })

  it('서버가 내장 첫 펫을 고치면 그 자리에서', () => {
    const got = mergeAnimals(builtinAnimals(), [{ id: 'bear_moon', name: '서버가 이김', weight: 1, server: true }])
    expect(got).toHaveLength(BUNDLED.length)
    expect(got[0].name).toBe('서버가 이김')
  })

  it('서버 펫이 빠지면 내장 펫으로 돌아옴', () => {
    const b = builtinAnimals()
    expect(mergeAnimals(b, [{ id: 'bear_moon', name: '서버가 이김', weight: 1 }])[0].name).toBe('서버가 이김')
    expect(mergeAnimals(b, [])[0].name).toBe(BUNDLED[0].name)
  })

  it('서버 목록에 같은 id 가 둘이면 내장 자리에는 뒤의 것, 새 펫이면 앞의 것 (파이썬 그대로)', () => {
    const got = mergeAnimals(builtin, [
      { id: 'dog', name: '앞', weight: 1 },
      { id: 'dog', name: '뒤', weight: 1 },
      { id: 'new', name: '앞', weight: 1 },
      { id: 'new', name: '뒤', weight: 1 },
    ])
    expect(got.find((a) => a.id === 'dog')?.name).toBe('뒤')
    expect(got.find((a) => a.id === 'new')?.name).toBe('앞')
  })

  it('받은 서버 펫을 고쳐도 합친 결과를 고친 것이 아니다 (복사본)', () => {
    const got = mergeAnimals(builtin, server)
    got[2].name = '바꿈'
    expect(server[1].name).toBe('부엉이')
  })
})

describe('뽑기 목록과 도감', () => {
  const animals = setAnimals([
    { id: 'cat', name: '고양이' },
    { id: 'dog', name: '강아지' },
    { id: 'owl', name: '부엉이', hidden: true, weight: 1000 },
  ])

  it('숨긴 펫은 뽑기에 나오지 않는다', () => {
    expect(gachaPool(animals).map((a) => a.id)).toEqual(['cat', 'dog'])
    expect(gachaPool(setAnimals([{ id: 'owl', name: '부엉이', hidden: true }]))).toEqual([]) // 모두 숨기면 빈 목록
  })

  it('도감: 숨긴 펫은 이미 가진 사람에게만 보인다', () => {
    expect(visibleAnimals({}, animals).map((a) => a.id)).toEqual(['cat', 'dog'])
    expect(visibleAnimals({ owl: 1, cat: 2 }, animals).map((a) => a.id)).toEqual(['cat', 'dog', 'owl'])
    expect(visibleAnimals({ owl: 0 }, animals).map((a) => a.id)).toEqual(['cat', 'dog'])
  })

  it('목록에 없는 id(사라진 펫)를 가졌어도 오류 없이 건너뜀', () => {
    expect(visibleAnimals({ gone_pet: 2 }, animals).map((a) => a.id)).toEqual(['cat', 'dog'])
  })

  it('가진 목록이 id 를 키로 해서 이상한 이름("__proto__")이어도 안전', () => {
    const owned = JSON.parse('{"__proto__": 1, "constructor": 1}') as Record<string, number>
    expect(visibleAnimals(owned, animals).map((a) => a.id)).toEqual(['cat', 'dog'])
  })
})

describe('서버 행 읽기 parsePetRow (값은 파이썬 net/pets.py parse_row)', () => {
  it('정리한 모양', () => {
    const p = parsePetRow(petRow('cat', { rev: 3, status: 'hidden' }))!
    expect([p.id, p.rev, p.status, p.fps]).toEqual(['cat', 3, 'hidden', 8])
    expect(Object.keys(p.motions)).toEqual(['walk', 'idle', 'rest'])
    expect(p.motions.walk).toEqual({ path: 'cat/cat_walk_32px.gif', size: 32, frames: 3, sha: null, fps: 0 })
    expect(parsePetRow(petRow('cat', { status: 'weird' }))!.status).toBe('active')
  })

  it('가중치: 0 이하나 글자는 1 (펫이 빠지지 않고 평범한 가중치가 됨)', () => {
    expect(parsePetRow(petRow('cat', { weight: -1 }))!.weight).toBe(1.0)
    expect(parsePetRow(petRow('cat', { weight: 0 }))!.weight).toBe(1.0)
    expect(parsePetRow(petRow('cat', { weight: 'x' }))!.weight).toBe(1.0)
    expect(parsePetRow(petRow('cat', { weight: null }))!.weight).toBe(1.0)
    expect(parsePetRow(petRow('cat', { weight: '2.5' }))!.weight).toBe(2.5)
    expect(parsePetRow(petRow('cat', { weight: 0.5 }))!.weight).toBe(0.5)
  })

  it('쓸 수 없는 행은 null', () => {
    expect(parsePetRow({ id: 'Cat!', motions: {} })).toBeNull()
    expect(parsePetRow({ id: '../x', motions: {} })).toBeNull()
    expect(parsePetRow('junk')).toBeNull()
    expect(parsePetRow({ id: 'cat', motions: {} })).toBeNull() // 쓸 그림이 없음
    expect(parsePetRow({ id: 'cat' })).toBeNull()
  })

  it('이상한 그림 경로는 그 그림만 뺌', () => {
    const bad = [
      '../cat/a.gif',
      'dog/a.gif',
      'cat/../../a.gif',
      'cat/a.png',
      'cat/sub/a.gif',
      '/cat/a.gif',
      'cat/.hidden.gif',
      'cat\\a.gif',
      null,
    ]
    for (const path of bad) expect(parsePetRow({ id: 'cat', motions: { walk: { path } } }), String(path)).toBeNull()
    const p = parsePetRow({
      id: 'cat',
      motions: { walk: { path: 'cat/cat_walk_32px.gif' }, fly: { path: 'cat/x.gif' }, idle: { path: '../x.gif' } },
    })!
    expect(Object.keys(p.motions)).toEqual(['walk'])
  })

  it('시트 경로는 <id>/<id>_….png 만', () => {
    for (const path of ['bear/sheet.png', 'bear/other_sheet.png', 'bear/bear_sheet.gif', 'bear/Bear_sheet.png', 'x/bear_sheet.png']) {
      expect(parsePetRow({ id: 'bear', motions: { sheet: { path } } }), path).toBeNull()
    }
    expect(parsePetRow({ id: 'bear', motions: { sheet: { path: 'bear/bear_sheet.png' } } })).not.toBeNull()
  })

  it('빈 값의 기본값', () => {
    const p = parsePetRow({
      id: 'cat',
      name: null,
      weight: null,
      motions: { walk: { path: 'cat/cat_walk_32px.gif', size: 'x', frames: -3, sha: 'ZZ' } },
    })!
    expect([p.name, p.weight, p.status, p.fps, p.rev]).toEqual(['cat', 1.0, 'active', 0, 0])
    expect(p.motions.walk).toEqual({ path: 'cat/cat_walk_32px.gif', size: 32, frames: 0, sha: null, fps: 0 })
  })
})

describe('서버 행 -> 펫 toAnimal (값은 파이썬 net/pets.py to_animal)', () => {
  it('시트 펫: 칸 수·속도는 시트 정보, 그림 주소는 ?v=지문 앞 8자', () => {
    const row = parsePetRow({
      id: 'bear',
      name: '곰',
      weight: 1,
      status: 'active',
      rev: 1,
      fps: null,
      motions: {
        sheet: {
          path: 'bear/bear_sheet.png',
          sha: '0123456789abcdef',
          frames: { walk: 4, idle: 0.5, x: 3 },
          fps: { walk: 10, rest: 2000 },
        },
      },
    })!
    expect(row.motions.sheet).toEqual({
      path: 'bear/bear_sheet.png',
      sha: '0123456789abcdef',
      frames: { walk: 4, idle: 0 },
      fps: { walk: 10 },
    })
    expect(toAnimal(row)).toEqual({
      id: 'bear',
      name: '곰',
      weight: 1.0,
      hidden: false,
      files: { sheet: `${PETS}/bear/bear_sheet.png?v=01234567` },
      server: true,
      rev: 1,
      fps: { walk: 10 },
      frames: { walk: 4 },
    })
  })

  it('GIF 펫: 행의 fps 는 모든 모션에, 모션마다 정한 fps 가 이김', () => {
    const row = parsePetRow({
      id: 'fox',
      name: '여우',
      weight: 0.5,
      rev: 1,
      fps: 8,
      motions: Object.fromEntries(
        ['walk', 'idle', 'rest'].map((m) => [
          m,
          { path: `fox/fox_${m}_32px.gif`, size: 32, frames: 3, sha: 'fedcba9876543210', fps: m === 'walk' ? 12 : 0 },
        ]),
      ),
    })!
    const a = toAnimal(row)
    expect(a.fps).toEqual({ walk: 12, idle: 8, rest: 8 })
    expect(a.frames).toEqual({ walk: 3, idle: 3, rest: 3 })
    expect(a.rev).toBe(1)
    expect(a.files).toEqual({
      walk: `${PETS}/fox/fox_walk_32px.gif?v=fedcba98`,
      idle: `${PETS}/fox/fox_idle_32px.gif?v=fedcba98`,
      rest: `${PETS}/fox/fox_rest_32px.gif?v=fedcba98`,
    })
  })

  it('숨김, 이름 없음, 그림 칸 수 모름', () => {
    const a = toAnimal(
      parsePetRow({
        id: 'owl',
        name: '',
        weight: 0,
        status: 'hidden',
        rev: '7',
        motions: { idle: { path: 'owl/owl_idle_64px.gif', size: 64, frames: 0 } },
      })!,
    )
    expect(a).toEqual({
      id: 'owl',
      name: 'owl',
      weight: 1.0,
      hidden: true,
      files: { idle: `${PETS}/owl/owl_idle_64px.gif?v=7` }, // 지문이 없으면 rev
      server: true,
      rev: 7,
    })
  })

  it('GIF 와 시트가 같이 있으면 시트의 칸 수·속도를 씀', () => {
    const a = toAnimal(
      parsePetRow({
        id: 'mix',
        name: '섞임',
        weight: '2.5',
        rev: 2,
        fps: 5,
        motions: {
          walk: { path: 'mix/mix_walk_32px.gif', frames: 4 },
          sheet: { path: 'mix/mix_sheet.png', frames: { idle: 2 }, fps: { idle: 6 } },
        },
      })!,
    )
    expect(a.weight).toBe(2.5)
    expect(a.fps).toEqual({ walk: 5, idle: 6 })
    expect(a.frames).toEqual({ idle: 2 })
    expect(Object.keys(a.files!)).toEqual(['walk', 'sheet'])
  })
})

describe('내장 + 서버 펫 buildAnimals', () => {
  it('서버 펫이 내장을 이기고 새 펫은 뒤에, 같은 입력이면 같은 결과', () => {
    const rows = [petRow('zz_owl'), petRow('bear_moon', { name: '서버가 이김' }), 'junk', petRow('Bad!')]
    const got = buildAnimals(builtinAnimals(), rows)
    expect(got).toHaveLength(BUNDLED.length + 1)
    expect(got[0].name).toBe('서버가 이김')
    expect(got[0].server).toBe(true)
    expect(got[got.length - 1].id).toBe('zz_owl')
    expect(got[1].hidden).toBe(false)
    expect(JSON.stringify(buildAnimals(builtinAnimals(), rows))).toBe(JSON.stringify(got))
  })

  it('숨기면 뽑기에서 빠지고, 서버에서 빠지면 내장으로 돌아옴', () => {
    const hidden = buildAnimals(builtinAnimals(), [petRow('zz_owl', { status: 'hidden' })])
    expect(hidden.find((a) => a.id === 'zz_owl')?.hidden).toBe(true)
    expect(gachaPool(hidden).map((a) => a.id)).not.toContain('zz_owl')
    expect(visibleAnimals({ zz_owl: 1 }, hidden).map((a) => a.id)).toContain('zz_owl')
    expect(buildAnimals(builtinAnimals(), [])).toHaveLength(BUNDLED.length)
  })

  it('가중치 0 인 서버 펫은 가중치 1 로 뽑기에 들어간다 (파이썬 규칙)', () => {
    const got = buildAnimals([], [petRow('zero', { weight: 0 })])
    expect(gachaPool(got).map((a) => [a.id, a.weight])).toEqual([['zero', 1.0]])
  })

  it('그림 경로가 모두 이상한 서버 펫은 없는 것으로', () => {
    expect(buildAnimals([], [{ id: 'cat', motions: { walk: { path: '../x.gif' } } }])).toEqual([])
  })
})
