// 진행 중인 부스트를 농장 boosts 칸으로 이어 가기 (이슈 #179, 파이썬 tests/test_boost_farm.py).
// 웹을 닫았다 열거나 다른 기기가 서버 기록을 받아도 남은 시간만큼 이어 켜집니다. 규칙 비교는 골든 farm_boosts 가 하고,
// 여기서는 기기마다 단조 시계가 달라도 벽시계(서버 시각) 기준으로 이어지는지를 봅니다.
import { describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables } from '../src/core/content'
import { DATA } from '../src/core/data'
import { newFarm, type Farm } from '../src/core/farm'
import { Game } from '../src/core/game'

const T0 = 1_800_000_000
const B = DATA.boosts[0]

function make(farm: Farm, wall: { t: number }, mono: { t: number }): Game {
  return new Game(farm, {
    clock: () => wall.t, mono: () => mono.t, wall: () => wall.t,
    tables: new ContentTables(), animals: builtinAnimals(),
  })
}

function rich(): Farm {
  const f = newFarm()
  f.coins = 10 ** 7
  f.gems = 1000
  return f
}

describe('부스트 농장 칸 (boosts)', () => {
  it('사면 끝나는 시각이 적히고, 시간이 지나도 칸은 그대로', () => {
    const wall = { t: T0 }
    const mono = { t: 0 }
    const g = make(rich(), wall, mono)
    expect(g.buy('boost', B.id)).toBe(true)
    expect(g.farm.boosts).toEqual({ crop: { id: B.id, until: T0 + B.secs } })
    wall.t += 30
    mono.t += 30
    expect(g.boostActive()).toBe(true)
    expect(g.farm.boosts).toEqual({ crop: { id: B.id, until: T0 + B.secs } })
  })

  it('다른 기기(다른 단조 시계)가 기록을 받으면 남은 시간만큼 이어 켜고, 끝나면 칸에서 뺀다', () => {
    const wall = { t: T0 }
    const g = make(rich(), wall, { t: 0 })
    g.buy('boost', B.id)
    wall.t += 100
    const mono = { t: 9_999 }
    const other = make(structuredClone(g.farm), wall, mono)
    expect(other.boostActive()).toBe(true)
    expect(other.boostLeft('crop')).toBeCloseTo(B.secs - 100, 0)
    wall.t += B.secs
    mono.t += B.secs
    expect(other.boostActive()).toBe(false)
    expect(other.farm.boosts).toEqual({})
  })

  it('replace 로 부스트 없는 기록을 받으면 꺼진다', () => {
    const wall = { t: T0 }
    const g = make(rich(), wall, { t: 0 })
    g.buy('boost', B.id)
    g.replace(0, rich())
    expect(g.boostActive()).toBe(false)
    expect(g.farm.boosts).toEqual({})
  })
})
