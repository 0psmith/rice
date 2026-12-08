// 농장 기록(newFarm / cleanFarm) 테스트.
// 기대값은 파이썬 tests/test_farm.py, test_counts.py, test_season.py 에서 옮겼고, 그 밖의 사례는 파이썬 core/farm.py 를
// 직접 돌려서 얻은 값입니다. 파이썬이 정답이라 웹이 다르게 읽으면 안 됩니다.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { CROPS, FARM } from '../src/core/data'
import {
  type Farm,
  cleanFarm,
  cleanFarmReport,
  fitCounts,
  fitCrops,
  knownCrops,
  markDev,
  newCrop,
  newFarm,
  seasonOf,
  seasonReset,
} from '../src/core/farm'
import { levelOf } from '../src/core/levels'

const DAISY = '데이지'
const RICE = '쌀'
const WALNUT = '호두'
const ZERO_ARCADE = { day: '', gems: 0, claimed: [] as number[], by_game: {} }
/** by_game 이 없는 기록을 채운 모양 (파이썬 dict.fromkeys(GAME_DEFAULTS, gems)) */
const FILLED = (n: number) => ({ word_rain: n }) // by_game 이 없던 2.9.0 전 기록: word_rain 이 번 것

/** 가진 게 많은 멀쩡한 농장 (모든 항목에 기본값이 아닌 값) */
function richFarm(): Farm {
  const f = newFarm()
  Object.assign(f, {
    coins: 5_000_000,
    auto: true,
    gems: 300,
    exp: 2_000_000,
    skins: ['green', 'blue', 'study'],
    skin: 'study',
    effects: ['rain', 'snow'],
    fonts: ['default', 'gaegu'],
    font: 'gaegu',
    animals: { cat: 3, dog: 1, fox: 2 },
    animal_slots: 5,
    animal_on: ['cat', 'fox'],
    walk_slots: 2,
    walk_on: ['dog'],
  })
  f.crops = [
    { id: DAISY, level: 20, stage: 3, progress: 0.0 },
    { id: RICE, level: 4, stage: 1, progress: 12.0 },
    { id: WALNUT, level: 1, stage: 2, progress: 7.5 },
  ]
  return f
}

const json = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T
/** 이상한 값을 넣어 보려고 타입을 푼 농장 */
type Loose = Record<string, unknown>
const loose = (f: Farm): Loose => f as unknown as Loose
const looseRich = (): Loose => json(loose(richFarm()))
/** c 에서 changed 칸을 뺀 나머지 */
const rest = (c: Farm, changed: string[] = []): Loose => {
  const out: Loose = {}
  for (const k of Object.keys(loose(richFarm()))) if (!changed.includes(k)) out[k] = loose(c)[k]
  return out
}
/** 멀쩡한 rich 농장에서 changed 칸을 뺀 나머지 */
const goodRest = (changed: string[] = []): Loose => {
  const good = loose(richFarm())
  for (const k of changed) delete good[k]
  return good
}

describe('newFarm', () => {
  it('파이썬 new_farm() 과 같은 항목·순서·값', () => {
    const f = newFarm()
    expect(Object.keys(f)).toEqual([
      'coins', 'crops', 'auto', 'skins', 'skin', 'effects', 'fonts', 'font', 'gems', 'exp',
      'animals', 'animal_slots', 'animal_on', 'walk_slots', 'walk_on', 'season', 'counts', 'arcade', 'basket', 'life', 'boosts',
      'quest', 'table', 'rent', 'prestige',
    ])
    expect(f).toEqual({
      coins: 0,
      crops: [{ id: DAISY, level: 1, stage: 0, progress: 0.0 }], // 레벨디자인 v2: 처음 작물은 데이지 하나
      auto: false,
      skins: ['green'],
      skin: 'green',
      effects: [],
      fonts: ['default'],
      font: 'default',
      gems: 0,
      exp: 0,
      animals: {},
      animal_slots: 3,
      animal_on: [],
      walk_slots: 1,
      walk_on: [],
      season: 1,
      counts: { keys: 0, clicks: 0 },
      arcade: ZERO_ARCADE,
      basket: { cap: 100, crops: {} },
      life: { harvest: {}, animals: {}, coins: 0, gems: 0 },
      boosts: {},
      quest: { day: '', keys0: 0, n: {}, seen: [] },
      table: FARM.TABLE_VERSION,
      rent: { skin: {}, effect: {} },
      prestige: { n: 0 },
    })
  })

  it('부를 때마다 새 객체 (안쪽까지 따로)', () => {
    const a = newFarm()
    const b = newFarm()
    expect(a.counts).not.toBe(b.counts)
    expect(a.arcade).not.toBe(b.arcade)
    expect(a.crops[0]).not.toBe(b.crops[0])
    expect(newCrop(RICE)).toEqual({ id: RICE, level: 1, stage: 0, progress: 0.0 })
  })

  it('dev 표시는 새 농장에 없다', () => {
    expect('dev' in newFarm()).toBe(false)
  })
})

describe('cleanFarm (파이썬 tests/test_farm.py)', () => {
  it('새 농장은 이미 깨끗하다', () => {
    expect(cleanFarm(newFarm())).toEqual(newFarm())
  })

  it('JSON 으로 저장했다 읽어도 그대로 (rich 농장)', () => {
    const f = richFarm()
    expect(cleanFarm(json(f))).toEqual(f)
  })

  it('new_farm 과 clean_farm 이 같은 항목을 다룬다', () => {
    expect(Object.keys(cleanFarm(richFarm())).sort()).toEqual(Object.keys(newFarm()).sort())
  })

  it('농장이 아닌 값은 새 농장이 된다', () => {
    for (const bad of [null, [], 'x', 5, true, undefined]) {
      expect(cleanFarm(bad), String(bad)).toEqual(newFarm())
    }
    // 표시(table)가 없는 기록이라 정리한 농장에도 표시가 없음 (Game 이 fitTable 로 옮기고 적음, 파이썬과 같음)
    const fresh: Loose = loose(newFarm())
    delete fresh.table
    for (const bad of [{}, { crops: null }]) {
      expect(cleanFarm(bad), JSON.stringify(bad)).toEqual(fresh)
    }
    expect(cleanFarmReport(null).problems).toEqual(['farm'])
    expect(cleanFarmReport({}).problems).toEqual([])
  })

  it('작물 정리: 표에 없는 작물도 남기고, 중복·넘친 레벨·빠진 기본 작물을 맞춘다', () => {
    const f = loose(newFarm())
    f.crops = [
      { id: '없는 작물', level: 1 },
      { id: RICE, level: 99, stage: 3, progress: 5 },
      { id: RICE, level: 2 },
      { id: WALNUT, level: 0, stage: -1, progress: -3 },
    ]
    const c = cleanFarm(f)
    const rice = CROPS.find((x) => x.name === RICE)!
    expect(rice.levels.length).toBe(50)
    expect(c.crops).toEqual([
      { id: '없는 작물', level: 1, stage: 0, progress: 0.0 }, // 표에 없는 작물도 지우지 않음 (서버 콘텐츠)
      { id: RICE, level: 50, stage: 3, progress: 0.0 }, // 최고 레벨로, 다 자랐으면 진행 0
      { id: WALNUT, level: 1, stage: 0, progress: 0.0 },
      { id: DAISY, level: 1, stage: 0, progress: 0.0 }, // 빠진 기본 작물은 뒤에 채움
    ])
  })

  it('id 와 목록 정리', () => {
    const f = looseRich()
    Object.assign(f, {
      skins: ['blue', 'Nope!', 'blue'],
      skin: 'pink',
      fonts: ['gaegu', 'nope'],
      font: 'nope',
      effects: ['rain', 'nope', 'rain', '비 효과'],
      animals: { cat: 2, dog: 0 },
      animal_slots: 1,
      animal_on: ['cat', 'dog', 'cat'],
      walk_slots: 99,
      walk_on: ['cat', 'fox'],
    })
    const c = cleanFarm(f)
    expect(c.skins).toEqual(['green', 'blue']) // id 모양이 아닌 것은 뺌
    expect(c.skin).toBe('green') // 가지지 않은 스킨은 고를 수 없음
    expect(c.fonts).toEqual(['default', 'gaegu', 'nope']) // 표에 없어도 id 모양이면 남김 (서버 콘텐츠)
    expect(c.font).toBe('nope') // 가진 것이면 고른 것도 그대로 (화면만 기본 글꼴)
    expect(c.effects).toEqual(['rain', 'nope'])
    expect(c.animals).toEqual({ cat: 2 })
    expect([c.animal_slots, c.animal_on]).toEqual([3, ['cat']])
    expect([c.walk_slots, c.walk_on]).toEqual([10, ['cat']])
  })

  it('예전 저장 파일(글꼴·효과·동물·경험치 항목 없음)도 읽힌다', () => {
    const old = {
      coins: 77,
      crops: [{ id: DAISY, level: 3, stage: 1, progress: 4 }],
      auto: false,
      skins: ['green'],
      skin: 'green',
    }
    const { farm: c, problems } = cleanFarmReport(old)
    expect(problems).toEqual([])
    expect(c.coins).toBe(77)
    expect(c.exp).toBe(0)
    expect(c.fonts).toEqual(['default'])
    expect(c.animals).toEqual({})
    expect(c.crops.map((st) => st.id)).toEqual([DAISY])
    expect(c.crops[0]).toEqual({ id: DAISY, level: 3, stage: 1, progress: 4.0 })
    expect('table' in c).toBe(false) // 표시가 없는 예전 기록 (Game 이 v2 로 옮김)
    expect(c.counts).toEqual({ keys: 0, clicks: 0 })
    expect(c.arcade).toEqual(ZERO_ARCADE)
    expect(c.season).toBe(1)
    expect('dev' in c).toBe(false)
  })
})

describe('항목 하나가 이상해도 그 항목만 기본값 (파이썬 FieldDefenseTest)', () => {
  const clean1 = (mutate: (d: Loose) => void): Farm => {
    const d = looseRich()
    mutate(d)
    return cleanFarm(d)
  }

  it('이상한 작물 한 줄은 그 작물만 빠진다', () => {
    const c = clean1((d) => (d.crops as unknown[]).push('x', null, { id: ['list'] }))
    expect(rest(c)).toEqual(goodRest())
  })

  it('이상한 작물 칸', () => {
    const c = clean1((d) => {
      const crops = d.crops as Loose[]
      crops[1].stage = 'two'
      crops[2].progress = Number.NaN // JSON 에는 NaN 이 없어서 직접 넣음
      crops[2].level = -4
    })
    expect(c.crops[1]).toEqual({ id: RICE, level: 4, stage: 0, progress: 12.0 })
    expect(c.crops[2]).toEqual({ id: WALNUT, level: 1, stage: 2, progress: 0.0 })
    expect(rest(c, ['crops'])).toEqual(goodRest(['crops']))
  })

  it('이상한 숫자는 0', () => {
    for (const bad of [Number.POSITIVE_INFINITY, Number.NaN, -5, '많이', null, [1]]) {
      const c = clean1((d) => (d.coins = bad))
      expect(c.coins, String(bad)).toBe(0)
      expect(rest(c, ['coins'])).toEqual(goodRest(['coins']))
    }
  })

  it('이상한 동물 마릿수는 그 동물만 뺀다', () => {
    const c = clean1((d) => Object.assign(d.animals as Loose, { dog: 'two', eagle: -1 }))
    expect(c.animals).toEqual({ cat: 3, fox: 2 })
    expect(c.walk_on).toEqual([]) // dog 가 없어져 꺼짐
    expect(rest(c, ['animals', 'walk_on'])).toEqual(goodRest(['animals', 'walk_on']))
  })

  it('목록이 null 이면 그 목록만 기본값', () => {
    for (const key of ['skins', 'fonts', 'effects', 'animal_on', 'walk_on', 'crops'] as const) {
      const c = clean1((d) => (d[key] = null))
      expect(c[key], key).toEqual(newFarm()[key])
      const changed = key === 'skins' ? ['skins', 'skin'] : key === 'fonts' ? ['fonts', 'font'] : [key]
      expect(rest(c, changed), key).toEqual(goodRest(changed))
    }
  })

  it('animals 가 dict 가 아니면 동물이 모두 사라진다', () => {
    const c = clean1((d) => (d.animals = null))
    expect([c.animals, c.animal_on, c.walk_on]).toEqual([{}, [], []])
    expect(c.gems).toBe(300)
  })

  it('엄격 모드는 이상한 항목 이름을 담아 오류를 낸다', () => {
    const d = loose(richFarm())
    d.coins = Number.POSITIVE_INFINITY
    ;(d.crops as unknown[]).push(null)
    expect(() => cleanFarm(d, true)).toThrowError(/coins/)
    expect(() => cleanFarm(d, true)).toThrowError(/crops\[3\]/)
    expect(cleanFarm(richFarm(), true)).toEqual(richFarm()) // 멀쩡하면 그대로
  })

  it('엄격 모드도 모르는 id(다른 버전·서버 콘텐츠)는 문제로 보지 않는다', () => {
    const d = richFarm()
    d.skins.push('future_skin')
    d.crops.push({ id: '미래 작물', level: 30, stage: 2, progress: 4.0 })
    const c = cleanFarm(d, true)
    expect(c.skins).toEqual([...richFarm().skins, 'future_skin'])
    expect(c.crops.at(-1)).toEqual({ id: '미래 작물', level: 30, stage: 2, progress: 4.0 })
    expect(cleanFarm(json(c), true)).toEqual(c)
  })
})

describe('파이썬 read_count / 실수 읽기 (숫자 모양 바꿔 읽기)', () => {
  it('"5"→5, 3.7→3, true→1, 앞뒤 공백·+·밑줄 숫자도 받는다', () => {
    const { farm, problems } = cleanFarmReport({
      coins: '5',
      gems: 3.7,
      exp: true,
      animal_slots: '4',
      walk_slots: 2.9,
      season: '3',
      auto: 2,
    })
    expect(problems).toEqual([])
    expect([farm.coins, farm.gems, farm.exp, farm.animal_slots, farm.walk_slots, farm.season]).toEqual([5, 3, 1, 4, 2, 3])
    expect(farm.auto).toBe(true)
    const r = cleanFarmReport({ coins: ' 1_000 ', gems: '+7', exp: '1e3', animal_slots: -1, auto: 1.5 })
    expect([r.farm.coins, r.farm.gems, r.farm.exp, r.farm.animal_slots, r.farm.auto]).toEqual([1000, 7, 0, 3, false])
    expect(r.problems).toEqual(['animal_slots', 'auto', 'exp']) // 파이썬과 같은 차례
  })

  it('0 쪽으로 버려서 -0.5 는 0 (음수 아님), 결과에 -0 이 없다', () => {
    const r = cleanFarmReport({ coins: -0.5, gems: false, exp: -0 })
    expect(r.problems).toEqual([])
    expect(Object.is(r.farm.coins, 0)).toBe(true)
    expect(Object.is(r.farm.gems, 0)).toBe(true)
    expect(Object.is(r.farm.exp, 0)).toBe(true)
  })

  it('문제 이름은 파이썬 차례(작물·목록·동물·칸·auto 뒤에 코인·보석·경험치·켠 동물 …)', () => {
    const r = cleanFarmReport({
      coins: 'x', gems: 'x', exp: 'x', auto: 'x', animal_slots: 'x', walk_slots: 'x', season: 'x', counts: 5, arcade: 5,
      skins: 5, fonts: 5, effects: 5, animals: 5, animal_on: 5, walk_on: 5, crops: 5,
    })
    expect(r.problems).toEqual([
      'crops', 'skins', 'fonts', 'effects', 'animals', 'animal_slots', 'walk_slots', 'auto',
      'coins', 'gems', 'exp', 'animal_on', 'walk_on', 'season', 'counts', 'arcade',
    ])
  })

  it('작물 칸 읽기: 문자열 숫자, 이름 길이, 공백 이름, 다 자란 작물의 진행', () => {
    const r = cleanFarmReport({
      crops: [
        { id: RICE, level: '3', stage: '2', progress: '4.5' },
        { id: '  ', level: 1 },
        { id: 'x'.repeat(41) },
        { id: 'x'.repeat(40), stage: 9, progress: -1 },
        { id: DAISY, level: true },
      ],
    })
    expect(r.farm.crops).toEqual([
      { id: RICE, level: 3, stage: 2, progress: 4.5 },
      { id: 'x'.repeat(40), level: 1, stage: 3, progress: 0.0 },
      { id: DAISY, level: 1, stage: 0, progress: 0.0 },
    ])
    expect(r.problems).toEqual(['crops[3].progress'])
    const p = cleanFarmReport({
      crops: [{ id: RICE, progress: '1_0' }, { id: WALNUT, progress: true }, { id: '고추', progress: 'nan' }],
    })
    expect(p.farm.crops.map((c) => c.progress)).toEqual([10.0, 1.0, 0.0, 0.0])
    expect(p.problems).toEqual(['crops[2].progress'])
  })

  it('이름 길이는 글자(코드 포인트) 수로 센다', () => {
    const name40 = '😀'.repeat(40) // UTF-16 으로는 80칸이지만 글자는 40
    const name41 = '😀'.repeat(41)
    const c = cleanFarm({ crops: [{ id: name40 }, { id: name41 }] })
    expect(c.crops.map((x) => x.id)).toEqual([name40, DAISY])
  })

  it('동물: 문자열·소수 마릿수, 0 마리는 조용히 빼고, 켠 동물은 가진 것만 칸 수까지', () => {
    const d: Loose = {
      animals: { cat: '2', dog: 1.9, fox: 0.5, eagle: -1, x: null },
      animal_on: ['cat', 'cat', 'dog', 'fox', 5],
      animal_slots: 3,
      walk_on: ['cat', 'dog'],
      walk_slots: 1,
    }
    const r = cleanFarmReport(d)
    expect(r.farm.animals).toEqual({ cat: 2, dog: 1 })
    expect(r.farm.animal_on).toEqual(['cat', 'dog'])
    expect(r.farm.walk_on).toEqual(['cat'])
    expect(r.problems).toEqual(['animals.eagle', 'animals.x'])
  })

  it('동물 id 가 __proto__ 여도 그 자리의 값으로 남는다 (prototype 이 바뀌지 않음)', () => {
    const d = JSON.parse('{"animals": {"__proto__": 3, "cat": 1}}') as Loose
    const c = cleanFarm(d)
    expect(Object.keys(c.animals).sort()).toEqual(['__proto__', 'cat'])
    expect(Object.getPrototypeOf(c.animals)).toBe(Object.prototype)
    expect(Object.getOwnPropertyDescriptor(c.animals, '__proto__')?.value).toBe(3)
  })

  it('시즌: 0 이하는 1, 글자는 문제 + 1', () => {
    expect(cleanFarmReport({ season: 0 }).problems).toEqual([])
    expect(cleanFarm({ season: 0 }).season).toBe(1)
    expect(cleanFarmReport({ season: 'x' }).problems).toEqual(['season'])
    expect(cleanFarm({ season: 7 }).season).toBe(7)
  })
})

describe('모르는 id 와 dev 표시 (지우지 않음)', () => {
  it('모르는 스킨 xmas·효과·글꼴·서버 작물·dev:"edited" 는 남기고 이상한 칸 foo 는 버린다', () => {
    const d = {
      skins: ['green', 'xmas', 'Bad!', 'xmas'],
      skin: 'xmas',
      effects: ['hail', 'rain', 5],
      fonts: ['mystery'],
      font: 'mystery',
      dev: 'edited',
      foo: 1,
      crops: [{ id: '구아바', level: 3, stage: 1, progress: 5 }],
    }
    const { farm, problems } = cleanFarmReport(d)
    expect(farm.skins).toEqual(['green', 'xmas'])
    expect(farm.skin).toBe('xmas')
    expect(farm.effects).toEqual(['hail', 'rain'])
    expect(farm.fonts).toEqual(['default', 'mystery'])
    expect(farm.font).toBe('mystery')
    expect(farm.dev).toBe('edited')
    expect(farm.crops).toEqual([
      { id: '구아바', level: 3, stage: 1, progress: 5.0 }, // 표에 없는 서버 작물
      { id: DAISY, level: 1, stage: 0, progress: 0.0 },
    ])
    expect('foo' in farm).toBe(false)
    expect(problems).toEqual(['effects[2]'])
  })

  it('dev 는 "debug"/"edited" 만 남고 모르는 값은 조용히 뺀다 (문제 목록에도 안 넣음)', () => {
    expect(cleanFarmReport({ dev: 'weird' }).problems).toEqual([])
    expect('dev' in cleanFarm({ dev: 'weird' })).toBe(false)
    expect('dev' in cleanFarm({ dev: 5 })).toBe(false)
    expect(cleanFarm({ dev: 'debug' }).dev).toBe('debug')
    expect(cleanFarm({ dev: 'edited' }).dev).toBe('edited')
    expect(Object.keys(cleanFarm({ dev: 'debug' })).at(-1)).toBe('dev')
  })

  it('웹은 dev 를 붙이지 않는다 (정리해도 새로 생기지 않음)', () => {
    expect('dev' in cleanFarm(richFarm())).toBe(false)
  })

  it('id 끝에 줄바꿈이 있어도 파이썬 re.match 처럼 id 모양으로 본다', () => {
    expect(cleanFarm({ skins: ['abc\n'] }).skins).toEqual(['green', 'abc\n'])
    expect(cleanFarm({ skins: ['abc\n\n', 'Abc', '', 'a'.repeat(33), 'a'.repeat(32)] }).skins).toEqual([
      'green',
      'a'.repeat(32),
    ])
  })

  it('markDev: 같거나 약한 표시로는 바꾸지 않고, 강한 표시로만 올린다', () => {
    const f = newFarm()
    expect(markDev(f, 'debug')).toBe(true)
    expect(f.dev).toBe('debug')
    expect(markDev(f, 'debug')).toBe(false)
    expect(markDev(f, 'edited')).toBe(true)
    expect(f.dev).toBe('edited')
    expect(markDev(f, 'debug')).toBe(false)
    expect(f.dev).toBe('edited')
    expect(() => markDev(f, 'x' as 'debug')).toThrow()
  })
})

describe('평생 횟수 counts (파이썬 tests/test_counts.py)', () => {
  it('새 농장의 counts 는 0, 부를 때마다 따로', () => {
    expect(newFarm().counts).toEqual({ keys: 0, clicks: 0 })
    expect(newFarm().counts).not.toBe(newFarm().counts)
  })

  it('예전 파일(counts 없음)은 0 으로 읽고 문제는 없다', () => {
    const f = looseRich()
    delete f.counts
    const { farm, problems } = cleanFarmReport(f)
    expect(farm.counts).toEqual({ keys: 0, clicks: 0 })
    expect(problems).toEqual([])
  })

  it('멀쩡한 값은 그대로, 정수인 소수는 정수로, 모르는 칸은 조용히 뺀다', () => {
    const f = looseRich()
    f.counts = { keys: 1_234_567, clicks: FARM.COUNT_MAX }
    expect(cleanFarm(json(f)).counts).toEqual({ keys: 1_234_567, clicks: FARM.COUNT_MAX })
    f.counts = { keys: 5.0, clicks: 7, extra: 3 }
    const { farm, problems } = cleanFarmReport(f)
    expect(farm.counts).toEqual({ keys: 5, clicks: 7 })
    expect(Object.keys(farm.counts)).toEqual(['keys', 'clicks'])
    expect(problems).toEqual([])
  })

  it('이상한 값은 그 칸만 0 (칸 이름이 문제 목록에)', () => {
    for (const bad of ['x', [], 5, true]) {
      const { farm, problems } = cleanFarmReport({ counts: bad })
      expect(farm.counts, String(bad)).toEqual({ keys: 0, clicks: 0 })
      expect(problems, String(bad)).toEqual(['counts'])
    }
    let r = cleanFarmReport({ counts: { keys: -1, clicks: 9 } })
    expect(r.farm.counts).toEqual({ keys: 0, clicks: 9 })
    expect(r.problems).toEqual(['counts.keys'])
    for (const bad of [-1, 1.5, '12', null, true, FARM.COUNT_MAX + 1, Number.NaN, Number.POSITIVE_INFINITY]) {
      r = cleanFarmReport({ counts: { keys: 3, clicks: bad } })
      expect(r.farm.counts, String(bad)).toEqual({ keys: 3, clicks: 0 })
      expect(r.problems, String(bad)).toEqual(['counts.clicks'])
    }
  })

  it('엄격 모드가 칸 이름을 말해 준다', () => {
    expect(() => cleanFarm({ counts: { keys: '많이' } }, true)).toThrowError(/counts\.keys/)
  })

  it('fitCounts: 없으면 0, 이상한 칸은 0, keys 는 total 이상, total 이 이상하면 0', () => {
    const f = loose(newFarm())
    delete f.counts
    expect(fitCounts(f, 50)).toEqual({ keys: 50, clicks: 0 })
    expect(f.counts).toEqual({ keys: 50, clicks: 0 }) // 그 자리에서 고침
    f.counts = { keys: 80, clicks: 'x' }
    expect(fitCounts(f, 50)).toEqual({ keys: 80, clicks: 0 })
    f.counts = null
    expect(fitCounts(f, Number.NaN)).toEqual({ keys: 0, clicks: 0 })
    f.counts = { keys: true, clicks: 2.5 }
    expect(fitCounts(f, 9.9)).toEqual({ keys: 9, clicks: 0 })
    f.counts = { keys: 3, clicks: 4 }
    expect(fitCounts(f, -10)).toEqual({ keys: 3, clicks: 4 })
    expect(fitCounts(f, Number.POSITIVE_INFINITY)).toEqual({ keys: 3, clicks: 4 })
  })
})

describe('오락실 arcade (2.8.0)', () => {
  it('멀쩡한 값은 그대로이고 모르는 칸은 조용히 뺀다, 같은 번호는 한 번만', () => {
    const r = cleanFarmReport({ arcade: { day: '2026-12-05', gems: 12, claimed: [3, 3, 4], x: 1, by_game: { whack: 7 } } })
    expect(r.farm.arcade).toEqual({ day: '2026-12-05', gems: 12, claimed: [3, 4], by_game: { whack: 7 } })
    expect(Object.keys(r.farm.arcade)).toEqual(['day', 'gems', 'claimed', 'by_game'])
    expect(r.problems).toEqual([])
  })

  it('없거나 null 이면 기본값 (예전 저장 파일)', () => {
    expect(cleanFarmReport({}).farm.arcade).toEqual(ZERO_ARCADE)
    expect(cleanFarmReport({ arcade: null }).farm.arcade).toEqual(ZERO_ARCADE)
    expect(cleanFarmReport({ arcade: null }).problems).toEqual([])
    // 칸은 있는데 by_game 이 없으면(2.9.0 전 기록) 모든 게임이 gems 만큼 쓴 것으로 채움 (gems 0 이면 0)
    expect(cleanFarmReport({ arcade: {} }).farm.arcade).toEqual({ ...ZERO_ARCADE, by_game: FILLED(0) })
    expect(cleanFarmReport({ arcade: {} }).problems).toEqual([])
  })

  it('dict 가 아니면 기본값 + 문제 "arcade"', () => {
    for (const bad of [[1], true, 'x', 5]) {
      const r = cleanFarmReport({ arcade: bad })
      expect(r.farm.arcade, String(bad)).toEqual(ZERO_ARCADE)
      expect(r.problems, String(bad)).toEqual(['arcade'])
    }
  })

  it('이상한 칸만 기본값, 문제는 한 번만', () => {
    // 날짜 모양이 틀려도 보석 수와 받은 번호는 남음
    let r = cleanFarmReport({ arcade: { day: '12/05', gems: 12, claimed: [1] } })
    expect(r.farm.arcade).toEqual({ day: '', gems: 12, claimed: [1], by_game: FILLED(12) })
    expect(r.problems).toEqual(['arcade'])
    r = cleanFarmReport({ arcade: { day: null } })
    expect(r.farm.arcade).toEqual({ ...ZERO_ARCADE, by_game: FILLED(0) })
    expect(r.problems).toEqual(['arcade'])
    // 보석이 상한(ARCADE_GEMS_MAX) 위
    r = cleanFarmReport({ arcade: { day: '', gems: 10001, claimed: [1] } })
    expect(r.farm.arcade).toEqual({ day: '', gems: 0, claimed: [1], by_game: FILLED(0) })
    expect(r.problems).toEqual(['arcade'])
    r = cleanFarmReport({ arcade: { gems: 10000 } })
    expect(r.farm.arcade.gems).toBe(10000)
    expect(r.problems).toEqual([])
    // 소수는 안 됨, 정수인 소수(5.0)는 정수로 받음
    r = cleanFarmReport({ arcade: { gems: 1.5 } })
    expect([r.farm.arcade.gems, r.problems]).toEqual([0, ['arcade']])
    r = cleanFarmReport({ arcade: { gems: 5.0 } })
    expect([r.farm.arcade.gems, r.problems]).toEqual([5, []])
    for (const bad of [true, '5', -1, Number.NaN, Number.POSITIVE_INFINITY, null]) {
      r = cleanFarmReport({ arcade: { gems: bad } })
      expect([r.farm.arcade.gems, r.problems], String(bad)).toEqual([0, ['arcade']])
    }
  })

  it('claimed: 이상한 항목은 빼고(문제), 목록이 아니면 빈 목록, 뒤에서 CLAIMED_KEEP(50)개', () => {
    let r = cleanFarmReport({ arcade: { claimed: [1, -1, true, '2', null, 2.5, 7] } })
    expect(r.farm.arcade.claimed).toEqual([1, 7])
    expect(r.problems).toEqual(['arcade'])
    r = cleanFarmReport({ arcade: { claimed: 'x' } })
    expect(r.farm.arcade.claimed).toEqual([])
    expect(r.problems).toEqual(['arcade'])
    r = cleanFarmReport({ arcade: { claimed: Array.from({ length: 60 }, (_, i) => i) } })
    expect(r.farm.arcade.claimed).toEqual(Array.from({ length: 50 }, (_, i) => i + 10))
    expect(r.problems).toEqual([])
  })

  it('날짜 모양: YYYY-MM-DD 이거나 빈 글자만', () => {
    for (const day of ['2026-12-05', '', '0000-00-00', '9999-99-99']) {
      expect(cleanFarm({ arcade: { day } }).arcade.day, day).toBe(day)
    }
    for (const day of ['2026-1-5', '2026-12-05\n', ' 2026-12-05', '2026/12/05', '20261205', 7]) {
      expect(cleanFarmReport({ arcade: { day } }).problems, String(day)).toEqual(['arcade'])
    }
  })

  it('by_game: 있으면 그대로, 없으면(예전 기록) gems 로 채우고 문제 아님, 망가지면 채우고 문제', () => {
    const ok = { day: '2026-12-05', gems: 12, claimed: [3], by_game: { whack: 7, word_rain: 5 } }
    expect(cleanFarmReport({ arcade: ok })).toEqual({ farm: expect.objectContaining({ arcade: ok }), problems: [] })
    let r = cleanFarmReport({ arcade: { day: '2026-12-05', gems: 12, claimed: [] } })
    expect([r.farm.arcade.by_game, r.problems]).toEqual([FILLED(12), []])
    for (const bad of ['oops', [1], null, 5, true]) {
      r = cleanFarmReport({ arcade: { day: '2026-12-05', gems: 12, claimed: [], by_game: bad } })
      expect([r.farm.arcade.by_game, r.problems], String(bad)).toEqual([FILLED(12), ['arcade']])
    }
  })

  it('by_game: gems 보다 크면 조용히 줄이고, 이상한 키·값은 그 칸만 빼고 문제', () => {
    let r = cleanFarmReport({ arcade: { day: '', gems: 4, claimed: [], by_game: { whack: 9 } } })
    expect([r.farm.arcade.by_game, r.problems]).toEqual([{ whack: 4 }, []])
    r = cleanFarmReport({ arcade: { day: '', gems: 4, claimed: [], by_game: { whack: -1, 'Bad Id': 3, word_rain: 2.5, x: 5 } } })
    expect([r.farm.arcade.by_game, r.problems]).toEqual([{ x: 4 }, ['arcade']])
    const keys = { ['a' + 'b'.repeat(31)]: 1, ['a'.repeat(33)]: 1, _x: 1, '9a': 1, Whack: 1, 'w-r': 1, 'whack\n': 1 }
    r = cleanFarmReport({ arcade: { gems: 10, by_game: keys } })
    expect([r.farm.arcade.by_game, r.problems]).toEqual([{ ['a' + 'b'.repeat(31)]: 1 }, ['arcade']])
    for (const bad of [true, '3', null, 10001, Number.NaN, 1.5]) {
      r = cleanFarmReport({ arcade: { gems: 10000, by_game: { whack: bad } } })
      expect([r.farm.arcade.by_game, r.problems], String(bad)).toEqual([{}, ['arcade']])
    }
    r = cleanFarmReport({ arcade: { gems: 10000, by_game: { whack: 10000, word_rain: 3.0 } } })
    expect([r.farm.arcade.by_game, r.problems]).toEqual([{ whack: 10000, word_rain: 3 }, []])
  })

  it('by_game: JSON 으로 오가도 그대로 (strict 에서도 문제 없음), 입력과 따로 복사된다', () => {
    const f = newFarm()
    f.arcade = { day: '2024-12-05', gems: 12, claimed: [3], by_game: { whack: 7, word_rain: 5 } }
    const c = cleanFarm(JSON.parse(JSON.stringify(f)), true)
    expect(c).toEqual(f)
    expect(c.arcade.by_game).not.toBe(f.arcade.by_game)
    expect(newFarm().arcade.by_game).not.toBe(newFarm().arcade.by_game)
  })

  it('정리한 arcade 는 입력과 따로 복사된다', () => {
    const d = { arcade: { day: '2026-12-05', gems: 1, claimed: [1, 2] } }
    const c = cleanFarm(d)
    expect(c.arcade.claimed).not.toBe(d.arcade.claimed)
  })
})

describe('시즌 (파이썬 tests/test_season.py, test_counts.py)', () => {
  it('seasonOf: 없거나 이상하면 1', () => {
    expect(seasonOf(richFarm())).toBe(1)
    expect(seasonOf({ season: 4 })).toBe(4)
    for (const bad of [0, -2, true, '3', 1.5, null, undefined]) expect(seasonOf({ season: bad }), String(bad)).toBe(1)
    expect(seasonOf({})).toBe(1)
    expect(seasonOf(null)).toBe(1)
    expect(seasonOf('x')).toBe(1)
  })

  it('seasonReset: 성장만 처음으로, SEASON_KEEP 은 남기고 새 번호', () => {
    const f = richFarm()
    f.counts = { keys: 9_000, clicks: 40 }
    f.arcade = { day: '2026-12-05', gems: 7, claimed: [1], by_game: { whack: 7, word_rain: 2 } }
    f.dev = 'debug'
    const before = json(f)
    const out = seasonReset(f, 2)
    expect(f).toEqual(before) // 원래 농장은 그대로
    expect(out.season).toBe(2)
    // 코인은 프레스티지 보상만 (경험치 2,000,000 = 250레벨대 -> 250레벨 누적 보상, 이슈 #191)
    expect([out.coins, out.auto, out.exp]).toEqual([663_240, false, 0])
    expect(seasonReset(f, 2, undefined, false).coins).toBe(0)
    expect(out.crops).toEqual(newFarm().crops)
    for (const k of FARM.SEASON_KEEP) {
      if (k !== 'prestige' && k !== 'life') expect(loose(out)[k], k).toEqual(loose(f)[k])
    }
    expect([out.life.coins, out.life.gems, out.life.harvest]).toEqual([f.life.coins + 663_240, f.life.gems, f.life.harvest]) // 얻은 것으로 셈
    expect(out.prestige).toEqual({ n: 1, last: { season: 2, level: levelOf(2_000_000), coins: 663_240, gems: 0 } })
    expect(out.counts).toEqual({ keys: 9_000, clicks: 40 })
    expect(out.counts).not.toBe(f.counts) // 따로 복사
    expect(out.animals).not.toBe(f.animals)
    expect(out.arcade.claimed).not.toBe(f.arcade.claimed)
    expect(out.arcade.by_game).toEqual({ whack: 7, word_rain: 2 }) // 오락실 게임별 셈도 남음
    expect(out.arcade.by_game).not.toBe(f.arcade.by_game)
    expect(out.dev).toBe('debug')
    expect(Object.keys(out).sort()).toEqual([...Object.keys(newFarm()), 'dev'].sort())
  })

  it('seasonReset: 항목이 빠진 농장은 새 농장 값으로 채우고, 번호는 1 이상 정수로', () => {
    const out = seasonReset({ skin: 'blue', skins: ['green', 'blue'] } as unknown as Farm, 3)
    expect(out.season).toBe(3)
    expect(out.skin).toBe('blue')
    expect(out.counts).toEqual({ keys: 0, clicks: 0 })
    expect('dev' in out).toBe(false)
    expect(seasonReset(newFarm(), 0).season).toBe(1)
    expect(seasonReset(newFarm(), -4).season).toBe(1)
    expect(seasonReset(newFarm(), 2.9).season).toBe(2)
    expect(() => seasonReset(newFarm(), Number.NaN)).toThrow()
  })

  it('SEASON_KEEP 은 파이썬과 같은 목록이다', () => {
    expect(FARM.SEASON_KEEP).toEqual([
      'skins', 'skin', 'effects', 'fonts', 'font', 'gems',
      'animals', 'animal_slots', 'animal_on', 'walk_slots', 'walk_on', 'dev', 'counts', 'arcade', 'life', 'boosts', 'quest',
      'rent', 'prestige',
    ])
  })
})

describe('작물 표 (knownCrops / fitCrops)', () => {
  it('knownCrops: 지금 표에 있는 작물만, 상태 그대로 (같은 객체)', () => {
    const f = newFarm()
    f.crops.push(newCrop(RICE), { id: '미래 작물', level: 3, stage: 0, progress: 0 })
    const known = knownCrops(f, CROPS)
    expect(known.map((c) => c.id)).toEqual([DAISY, RICE])
    expect(known[0]).toBe(f.crops[0])
    expect(knownCrops(f, [CROPS[0]]).map((c) => c.id)).toEqual([DAISY])
  })

  it('fitCrops: 표의 최고 레벨 위는 잘라 맞추고 바뀌었으면 true, 표에 없는 작물은 건드리지 않는다', () => {
    const f = newFarm()
    const rice = CROPS.find((x) => x.name === RICE)!
    f.crops.push(newCrop(RICE))
    f.crops[1].level = 99
    f.crops.push({ id: '미래 작물', level: 99, stage: 0, progress: 0 })
    expect(fitCrops(f, CROPS)).toBe(true)
    expect(f.crops[1].level).toBe(rice.levels.length)
    expect(f.crops[2].level).toBe(99)
    expect(fitCrops(f, CROPS)).toBe(false)
  })

  it('표를 바꿔 끼우면(서버 작물) newFarm·cleanFarm 도 그 표를 쓴다', () => {
    const table = [
      { ...CROPS[0], name: '새싹', price: 0, unlock: 1, levels: [[1, 0], [2, 5]] },
      { ...CROPS[1], price: 10, unlock: 1 },
    ]
    expect(newFarm(table).crops).toEqual([{ id: '새싹', level: 1, stage: 0, progress: 0.0 }])
    const c = cleanFarm({ crops: [{ id: '새싹', level: 9 }] }, false, table)
    expect(c.crops).toEqual([{ id: '새싹', level: 2, stage: 0, progress: 0.0 }])
  })
})

describe('파이썬이 만든 정답 농장 (web/test/golden/*.json)', () => {
  const dir = join(import.meta.dirname, 'golden')
  const files = readdirSync(dir).filter((n) => n.endsWith('.json'))

  it('정답 파일이 있다', () => {
    expect(files.length).toBeGreaterThan(0)
  })

  it('unknown_ids: 모르는 id 와 dev 는 남고, 가지지 않은 동물을 켠 것만 빠진다 (파이썬 clean_farm 과 같음)', () => {
    const g = JSON.parse(readFileSync(join(dir, 'unknown_ids.json'), 'utf-8')) as { start: { farm: Farm } }
    const c = cleanFarm(g.start.farm)
    expect(c.skin).toBe('neon_x')
    expect(c.skins).toEqual(['green', 'neon_x'])
    expect(c.effects).toEqual(['hail'])
    expect(c.fonts).toEqual(['default', 'mystery'])
    expect(c.font).toBe('mystery')
    expect(c.dev).toBe('edited')
    expect(c.animals).toEqual({ cat: 1, ghost_cat: 2 })
    expect(c.animal_on).toEqual(['ghost_cat'])
    expect(c.crops.map((x) => x.id)).toEqual(['데이지', '구아바', '쌀'])
  })

  for (const name of files) {
    it(`${name}: 시작 농장과 매 단계 농장이 정리해도 그대로다`, () => {
      const g = JSON.parse(readFileSync(join(dir, name), 'utf-8')) as {
        start: { farm: Farm }
        after: { farm: Farm }[]
      }
      // 시작 농장은 사람이 만든 그대로라 정리하면 켜 둔 동물 같은 것이 달라질 수 있음 (파이썬 웹 점검도 먼저 clean_farm 을 거침).
      // 그래서 정리한 것이 다시 정리해도 그대로인지만 봄
      const start = cleanFarm(g.start.farm)
      expect(cleanFarm(start)).toEqual(start)
      expect(cleanFarmReport(start).problems).toEqual([])
      g.after.forEach((a, i) => {
        const c = cleanFarm(a.farm)
        expect(cleanFarm(c), `${name} after[${i}]`).toEqual(c)
        // 게임이 낸 농장은 깨끗하므로 정리해도 그대로. 단 unknown_ids 는 일부러 가지지 않은 동물을 켠 시작 농장에서 이어지므로 제외
        if (name !== 'unknown_ids.json') expect(c, `${name} after[${i}]`).toEqual(a.farm)
      })
    })
  }
})
