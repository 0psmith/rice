// 레벨디자인 v2 (이슈 #153): 숫자 표가 파이썬과 같고, v1 기록을 옮기는 규칙(fitTable)이 Game 을 만들 때·replace·동기화 정리에서 한 번만 돈다.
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
  return { coins: 1000, exp: 17400, crops: [crop('데이지', 5), crop('쌀', 3), crop('호두', 3)], life: { coins: 7 } }
}

function makeGame(farm: Farm): Game {
  return new Game(farm, { clock: () => 0, tables: new ContentTables(), animals: builtinAnimals() })
}

describe('레벨디자인 v2 숫자', () => {
  it('레벨 1000, 작물 101종, 작물 레벨 50, 자동 수확 20,000', () => {
    expect(LEVELS.length).toBe(1000)
    expect(LEVELS[LEVELS.length - 1]).toBe(30_000_000)
    expect(levelOf(30_000_000)).toBe(1000)
    expect(levelOf(29)).toBe(1)
    expect(CROPS.length).toBe(101)
    expect(CROPS.every((c) => c.levels.length === 50)).toBe(true)
    expect(DATA.auto_price).toBe(20_000)
    expect(FARM.TABLE_VERSION).toBe(2)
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
    expect(f.table).toBe(2)
    expect(fitTable(f)).toBeNull()
    expect(seasonReset(f, 3).table).toBe(2)
  })

  it('Game 을 만들 때 한 번 옮기고 tableMoved 에 남김 (평생 코인에는 더하지 않음)', () => {
    const g = makeGame(cleanFarm(oldRecord()))
    expect(g.tableMoved).toEqual({ crops: ['호두'], coins: 2400 })
    expect(g.farm.crops.map((c) => c.id)).toEqual(['데이지', '쌀'])
    expect(g.farm.coins).toBe(3400)
    expect(g.farm.life.coins).toBe(7)
    expect(tableOf(g.farm)).toBe(2)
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
    expect(f.table).toBe(2)
    expect(f.coins).toBe(3400)
    const moved = cleanFarm(oldRecord())
    fitTable(moved)
    expect(await recordHash(0, oldRecord())).toBe(await recordHash(0, moved))
    const plain = { coins: 5, exp: 0, crops: [crop('데이지')] }
    expect(await recordHash(0, plain)).toBe(await recordHash(0, { ...plain, table: 2 }))
  })
})
