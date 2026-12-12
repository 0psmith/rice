// 게임 규칙(Game) 중 정답 파일(game.golden.test.ts)이 다루지 않는 웹 쪽 동작 테스트.
import { describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables } from '../src/core/content'
import { DATA } from '../src/core/data'
import { newFarm } from '../src/core/farm'
import { Game, RETIRED_LEVEL_BOOSTS } from '../src/core/game'
import { levelOf, nextLevelInfo } from '../src/core/levels'
import { DEFAULT_RATES, cleanRates } from '../src/core/rates'
import { defaultRng } from '../src/core/rng'

function makeGame(farm = newFarm(), total = 0): { game: Game; clock: { t: number } } {
  const clock = { t: 100.0 }
  const game = new Game(farm, { total, clock: () => clock.t, tables: new ContentTables(), animals: builtinAnimals() })
  return { game, clock }
}

describe('addGems (흔들기 보석)', () => {
  it('보석을 그대로 더하고 평생 클릭·키 입력·총 횟수는 바꾸지 않는다', () => {
    const farm = newFarm()
    farm.gems = 3
    farm.counts = { keys: 50, clicks: 7 }
    const { game } = makeGame(farm, 40)
    game.addGems(2)
    expect(game.gems).toBe(5)
    expect(game.clicks).toBe(7)
    expect(game.keys).toBe(50)
    expect(game.total).toBe(40)
  })

  it('0 이하·숫자가 아닌 값은 더하지 않는다', () => {
    const { game } = makeGame()
    game.addGems(0)
    game.addGems(-4)
    game.addGems(Number.NaN)
    expect(game.gems).toBe(0)
    expect(game.farm.life.gems).toBe(0)
  })

  it('흔들기·터치 보석도 평생 얻은 보석(life.gems)에 들어가고, 쓴 보석은 빼지 않는다', () => {
    const { game } = makeGame()
    game.addGems(4)
    expect(game.farm.life.gems).toBe(4)
    game.payGems(3)
    expect([game.gems, game.farm.life.gems]).toEqual([1, 4])
  })
})

describe('평생 누적 (life, 이슈 #152)', () => {
  it('이 항목이 없던 기록은 동물만 지금 가진 수부터, 나머지는 0부터', () => {
    const farm = newFarm() as unknown as Record<string, unknown>
    delete farm.life
    farm.animals = { cat: 3, ghost: 1 }
    const { game } = makeGame(farm as never)
    expect(game.farm.life).toEqual({ harvest: {}, animals: { cat: 3, ghost: 1 }, coins: 0, gems: 0 })
  })

  it('같이 치는 기기 보석, 담은 수확, 판매 코인', () => {
    const farm = newFarm()
    farm.crops[0].stage = 3
    const { game } = makeGame(farm)
    const name = farm.crops[0].id
    const value = game.harvest(name) as number
    expect(game.farm.life.harvest).toEqual({ [name]: 1 })
    expect(game.sell(name)).toBe(value)
    expect(game.farm.life.coins).toBe(value)
    game.remoteInput(0, 0, 5)
    expect(game.farm.life.gems).toBe(5)
  })
})

describe('Game 만들기', () => {
  it('평생 횟수와 오락실 칸이 없으면 채우고, keys 는 total 이상', () => {
    const farm = newFarm() as unknown as Record<string, unknown>
    delete farm.counts
    delete farm.arcade
    const { game } = makeGame(farm as never, 123)
    expect(game.farm.counts).toEqual({ keys: 123, clicks: 0 })
    expect(game.farm.arcade).toEqual({ day: '', gems: 0, claimed: [], by_game: {} })
  })

  it('오락실 기록(arcade)은 건드리지 않고 남긴다', () => {
    const farm = newFarm()
    farm.arcade = { day: '2026-12-05', gems: 7, claimed: [3, 4], by_game: { whack: 5, word_rain: 2 } }
    const { game } = makeGame(farm)
    game.countPresses(10)
    expect(game.farm.arcade).toEqual({ day: '2026-12-05', gems: 7, claimed: [3, 4], by_game: { whack: 5, word_rain: 2 } })
  })

  it('by_game 이 없는 손으로 만든 농장은 빈 칸으로 채운다 (파이썬 fit_arcade: 정리는 cleanFarm 이 함)', () => {
    const farm = newFarm()
    const a = farm.arcade as unknown as Record<string, unknown>
    a.gems = 4
    delete a.by_game
    const { game } = makeGame(farm)
    expect(game.farm.arcade).toEqual({ day: '', gems: 4, claimed: [], by_game: {} })
  })
})

describe('보석 쓰기 payGems (파이썬 pay_gems, 닉네임 바꾸기 값)', () => {
  it('가진 만큼만 빼고 0 아래로 내리지 않으며, 실제로 뺀 수를 돌려준다', () => {
    const { game } = makeGame()
    game.gems = 12
    expect(game.payGems(10)).toBe(10)
    expect(game.gems).toBe(2)
    expect(game.payGems(5)).toBe(2)
    expect(game.gems).toBe(0)
    expect(game.payGems(1)).toBe(0)
    expect(game.gems).toBe(0)
  })

  it('정수가 아니거나 0 이하이면 아무것도 빼지 않는다', () => {
    const { game } = makeGame()
    game.gems = 9
    for (const n of [0, -3, 1.5, true, '3', null, undefined, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(game.payGems(n), String(n)).toBe(0)
    }
    expect(game.gems).toBe(9)
  })
})

describe('읽기', () => {
  it('레벨과 다음 레벨 정보 (파이썬 level_of / next_level_info)', () => {
    expect(levelOf(0)).toBe(1)
    expect(levelOf(1300)).toBe(2)
    expect(levelOf(3999)).toBe(2)
    expect(nextLevelInfo(0)).toEqual([0, 1300])
    expect(nextLevelInfo(DATA.levels[DATA.levels.length - 1])).toBeNull()
    const { game } = makeGame()
    game.countPresses(4000)
    expect(game.level()).toBe(3)
    expect(game.nextLevelInfo()).toEqual([4000, 8000])
  })

  it('부스트 정보는 (배수, 끝나는 벽시계 시각), 끝나면 null 이고 expired 에 적힌다', () => {
    const farm = newFarm()
    farm.coins = 10 ** 9
    farm.gems = 10
    const { game, clock } = makeGame(farm)
    expect(game.buy('boost', 'b5')).toBe(false) // 없앤 부스트(3분 5배)는 못 삼
    expect(game.buy('boost', 'b2')).toBe(true)
    game.startLevelBoost(RETIRED_LEVEL_BOOSTS[0]) // 레벨 부스터는 팔지 않음: 켜 둔 것만 이어 켬 (이슈 #215)
    expect(game.boostInfo('crop')).toEqual([2, 100 + 1800])
    expect(game.boostInfo('level')).toEqual([2, 100 + 300])
    clock.t += 400
    expect(game.boostInfo('level')).toBeNull()
    expect(game.popExpired()).toEqual(new Set(['lboost']))
    expect(game.popExpired()).toEqual(new Set())
    clock.t += 1500
    expect(game.boostInfo('crop')).toBeNull()
    expect(game.popExpired()).toEqual(new Set(['boost']))
    expect(game.popExpired()).toEqual(new Set())
  })

  it('초당 입력 수와 최고 기록은 자르기 전 실제 횟수', () => {
    const { game } = makeGame()
    game.press(120, 5.5, Array.from({ length: 120 }, (_, i) => 5 + i / 240))
    expect(game.total).toBe(90)
    expect(game.updateCps(5.6)).toBe(120)
    expect(game.best).toBe(120)
    expect(game.updateCps(7)).toBe(0)
    expect(game.best).toBe(120)
  })
})

describe('배율', () => {
  it('cleanRates: 이상한 값은 그 칸의 기본값', () => {
    expect(cleanRates(null)).toEqual(DEFAULT_RATES)
    expect(cleanRates({ exp: 2, coin: 'x', grow: true, gem: 11, gacha_animal: 0.5 })).toEqual({
      ...DEFAULT_RATES,
      exp: 2,
      gacha_animal: 0.5,
    })
  })
})

describe('기본 난수', () => {
  it('choices 는 가중치 0 인 항목을 고르지 않는다', () => {
    for (let i = 0; i < 50; i++) expect(defaultRng.choices(['a', 'b', 'c'], [0, 1, 0])).toBe('b')
  })
})

describe('mirror (같이 치는 기기가 서버 기록으로 맞춤)', () => {
  it('기록은 바꾸고 이 기기의 초당 횟수·최고 기록·마지막 입력은 그대로, pending 은 키 입력으로 더한다', () => {
    const { game, clock } = makeGame()
    game.press(3, 100.0)
    game.press(2, 100.5)
    game.updateCps(100.6)
    const best = game.best
    const last = game.lastPress
    clock.t = 101.0
    const server = newFarm()
    server.coins = 77
    game.mirror(1000, server, 4)
    expect(game.farm.coins).toBe(77)
    expect(game.total).toBe(1004)
    expect(game.best).toBe(best)
    expect(game.lastPress).toBe(last)
    expect(game.updateCps(100.7)).toBe(5) // 최근 입력도 그대로
  })

  it('pending 이 0 이면 서버 기록 그대로', () => {
    const { game } = makeGame()
    game.mirror(500, newFarm())
    expect(game.total).toBe(500)
  })
})

describe('toggleAnimal 의 도전과제 표시 (이슈 #224)', () => {
  it('켜면 quest.seen 에 animal_screen·animal_taskbar 가 남고 꺼도 그대로', () => {
    const { game } = makeGame()
    const farm = game.farm
    const aid = builtinAnimals()[0].id
    farm.animals = { [aid]: 1 }
    expect(game.toggleAnimal(false, aid)).toBe('on')
    expect(game.toggleAnimal(false, aid)).toBe('off')
    expect(farm.quest.seen).toEqual(['animal_screen'])
    expect(game.toggleAnimal(true, 'nope')).toBe(null)
    expect(farm.quest.seen).toEqual(['animal_screen'])
    expect(game.toggleAnimal(true, aid)).toBe('on')
    expect(game.toggleAnimal(true, aid)).toBe('off')
    expect(game.toggleAnimal(true, aid)).toBe('on')
    expect(farm.quest.seen).toEqual(['animal_screen', 'animal_taskbar'])
  })
})
