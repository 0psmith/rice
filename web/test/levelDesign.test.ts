// 레벨디자인 v3 (이슈 #216, 처음은 v2 이슈 #153): 숫자 표가 파이썬과 같고, v1·v2 기록을 옮기는 규칙(fitTable)이 Game 을 만들 때·replace·동기화 정리에서 한 번만 돈다.
// 규칙 자체의 정답은 파이썬이 만든 golden/farm_table.json (game.golden.test.ts) 이 보고, 여기서는 웹에만 있는 길을 봅니다.
import { describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables } from '../src/core/content'
import { CROPS, DATA, FARM } from '../src/core/data'
import { type Farm, cleanFarm, fitTable, newFarm, refundOf, seasonReset, tableOf } from '../src/core/farm'
import { Game } from '../src/core/game'
import { LEVELS, levelOf } from '../src/core/levels'
import { normalize, recordHash } from '../src/net/syncRules'

const crop = (id: string, level = 1) => ({ id, level, stage: 0, progress: 0.0 })

/** v1 기록 (table 표시 없음): 레벨 25, 호두 Lv3 은 회수 대상 */
function oldRecord(): Record<string, unknown> {
  return { coins: 1000, exp: LEVELS[24], crops: [crop('데이지', 5), crop('쌀', 3), crop('호두', 3)], life: { coins: 7 } }
}

function makeGame(farm: Farm): Game {
  return new Game(farm, { clock: () => 0, tables: new ContentTables(), animals: builtinAnimals() })
}

describe('레벨디자인 v3 숫자', () => {
  it('레벨 500, 작물 51종, 작물 레벨 20, 자동 수확 77,777', () => {
    expect(LEVELS.length).toBe(500)
    expect(LEVELS[LEVELS.length - 1]).toBe(21_060_000)
    expect(levelOf(21_060_000)).toBe(500)
    expect(levelOf(1299)).toBe(1)
    expect(CROPS.length).toBe(51)
    expect(CROPS.every((c) => c.levels.length === 20)).toBe(true)
    expect(DATA.auto_price).toBe(77_777)
    expect(FARM.TABLE_VERSION).toBe(3)
  })

  it('예전 표 환불: 구입가 + 2~레벨 비용 (예전 최고 20 까지)', () => {
    expect(refundOf('호두', 3)).toBe(300 + 800 + 1300)
    expect(refundOf('쌀', 1)).toBe(0)
    expect(refundOf('별', 45)).toBe(445_800_000)
    expect(refundOf('보리', 3)).toBeNull()
  })
})

describe('fitTable', () => {
  it('새 농장은 표시가 있어 옮기지 않음, 시즌 초기화에도 남음', () => {
    const f = newFarm()
    expect(f.table).toBe(3)
    expect(fitTable(f)).toBeNull()
    expect(seasonReset(f, 3).table).toBe(3)
  })

  it('Game 을 만들 때 한 번 옮기고 tableMoved 에 남김 (평생 코인에는 더하지 않음)', () => {
    const g = makeGame(cleanFarm(oldRecord()))
    expect(g.tableMoved).toEqual({ crops: ['호두'], coins: 2400 })
    expect(g.farm.crops.map((c) => c.id)).toEqual(['데이지', '쌀'])
    expect(g.farm.coins).toBe(3400)
    expect(g.farm.life.coins).toBe(7)
    expect(tableOf(g.farm)).toBe(3)
    g.replace(0, g.farm)
    expect(g.tableMoved).toBeNull()
  })

  it('같이 치는 기기(mirror)는 옮기되 안내하지 않음', () => {
    const g = makeGame(newFarm())
    g.mirror(0, cleanFarm(oldRecord()))
    expect(g.farm.crops.map((c) => c.id)).toEqual(['데이지', '쌀'])
    expect(g.tableMoved).toBeNull()
  })

  it('동기화 정리도 옮기고, 해시에는 표시를 넣지 않음 (옮긴 쪽과 안 옮긴 쪽이 같은 해시)', async () => {
    const [, f] = normalize(0, oldRecord())
    expect(f.table).toBe(3)
    expect(f.coins).toBe(3400)
    const moved = cleanFarm(oldRecord())
    fitTable(moved)
    expect(await recordHash(0, oldRecord())).toBe(await recordHash(0, moved))
    const plain = { coins: 5, exp: 0, crops: [crop('데이지')] }
    expect(await recordHash(0, plain)).toBe(await recordHash(0, { ...plain, table: 3 }))
  })

  it('v2 기록(table 2)은 회수·환불 없음, 작물 레벨은 cleanFarm 이 만렙(20) 안으로', () => {
    const f = cleanFarm({ table: 2, exp: 0, coins: 7, crops: [crop('데이지', 45), crop('국화', 33), crop('쌀', 7), crop('별', 40)] })
    expect(tableOf(f)).toBe(2)
    expect(fitTable(f)).toEqual({ crops: [], coins: 0 })
    expect(f.crops.map((c) => [c.id, c.level])).toEqual([
      ['데이지', 20],
      ['국화', 20],
      ['쌀', 7],
      ['별', 40],
    ])
    expect([f.coins, f.table]).toEqual([7, 3])
    expect(fitTable(f)).toBeNull()
  })
})
