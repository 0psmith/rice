// 게임 규칙(Game)이 파이썬과 같은 결과를 내는지: 파이썬 scripts/web_golden.py 가 만든 정답 파일(test/golden/*.json)을
// 장면마다 그대로 다시 돌려, 단계마다 총 횟수·농장·돌려준 값·매크로 의심 상태가 같은지 봅니다.
// 장면 모양과 단계(op)의 뜻은 scripts/web_golden.py 머리말에 있습니다. 정답 파일은 손으로 고치지 않습니다.
import { readFileSync, readdirSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables } from '../src/core/content'
import { type Farm, type RentKind, cleanFarm, cleanFarmReport, seasonReset } from '../src/core/farm'
import { Game, RETIRED_LEVEL_BOOSTS } from '../src/core/game'
import { type Rng, pickWeighted } from '../src/core/rng'

const DIR = new URL('./golden/', import.meta.url)

interface Step {
  op: string
  [k: string]: unknown
}
interface After {
  total: number
  farm: Farm
  result: unknown
  suspect: boolean
}
interface Golden {
  name: string
  start: { total: number; farm: Farm }
  rates: Record<string, unknown> | null
  /** 있으면 내장 펫을 모두 숨긴 목록으로 돌림 (뽑을 동물이 없는 뽑기) */
  hide_animals?: boolean
  rng: number[]
  steps: Step[]
  after: After[]
}

/** 정해 둔 숫자를 차례로 내놓는 난수 (scripts/web_golden.py 의 ScriptRng 와 같음) */
class ScriptRng implements Rng {
  used = 0
  constructor(private readonly numbers: number[]) {}

  random(): number {
    if (this.used >= this.numbers.length) throw new Error(`rng 목록이 모자라요: ${this.numbers.length}개를 다 썼어요`)
    return this.numbers[this.used++]
  }

  /** 파이썬 3.11 random.choices(pool, weights, k=1)[0]: 기본 난수와 같은 고르기(pickWeighted)에 다음 숫자를 넣음 */
  choices<T>(pool: readonly T[], weights: readonly number[]): T {
    return pickWeighted(pool, weights, this.random())
  }
}

/** 단계 하나를 Game 에 적용하고 돌려준 값 (scripts/web_golden.py 의 apply 와 같음) */
function apply(game: Game, clock: { t: number }, tables: ContentTables, s: Step): unknown {
  switch (s.op) {
    case 'press':
      return game.press(s.n as number, s.at as number, (s.times as number[] | undefined) ?? null)
    case 'count':
      return game.countPresses(s.n as number)
    case 'harvest':
      return game.harvest(s.name as string)
    case 'buy':
      return game.buy(s.act as string, s.arg as string | null)
    case 'level_boost': {
      // 없앤 레벨 부스터를 값 없이 켬 (파이썬 scripts/web_golden.py 의 level_boost 단계와 같음)
      const lb = RETIRED_LEVEL_BOOSTS.find((b) => b.mult === s.mult)
      if (lb === undefined) return null
      if (game.lboostActive() && (game.lboost as { mult: number }).mult !== lb.mult) return 'blocked'
      game.startLevelBoost(lb)
      return 'ok'
    }
    case 'skin':
      return game.selectSkin(s.id as string)
    case 'font':
      return game.selectFont(s.id as string)
    case 'slot':
      return game.buySlot()
    case 'walk_slot':
      return game.buyWalkSlot()
    case 'pull':
      return game.doPull()
    case 'pulls':
      return game.doPulls(s.n as number)
    case 'odds':
      return game.gachaOdds()
    case 'gacha_coins':
      return game.gachaCoins(s.rate as number | null)
    case 'auto_count':
      return { ...game.autoCount }
    case 'exchange':
      return game.exchangeDups()
    case 'toggle':
      return game.toggleAnimal(s.walk as boolean, s.aid as string)
    case 'rates':
      return game.setRates(s.rates)
    case 'remote':
      return game.remoteInput(s.presses as number | null, s.clicks as number | null, s.gems as number | null)
    case 'wait':
      clock.t += s.secs as number
      return null
    case 'season':
      game.replace(0, seasonReset(game.farm, s.n as number, tables.cropRows()))
      return null
    case 'clean':
      return cleanFarmReport(s.data, tables.cropRows()) // 복사하지 않음: '__proto__' 같은 칸을 JSON.parse 가 만든 그대로 넘김
    case 'load':
      game.replace(s.total as number, cleanFarm(structuredClone(s.data), false, tables.cropRows()))
      return null
    case 'pay_gems':
      return game.payGems(s.n)
    case 'sell':
      return game.sell(s.name as string, (s.quest as boolean | undefined) ?? true)
    case 'quest_roll':
      return game.questRoll()
    case 'basket':
      return { used: game.basketUsed(), cap: game.basketCap(), free: game.basketFree(), value: game.basketValue(), price: game.basketPrice() }
    case 'table_moved':
      return game.tableMoved
    case 'rent':
      return game.rent(s.kind as RentKind, s.id as string)
    case 'rent_end':
      return game.popEndedRent()
    case 'field':
      return game.toggleField(s.name as string)
    case 'income':
      return game.incomePer1000()
    case 'look': {
      const k = s.kind as RentKind
      const i = s.id as string
      return {
        owns: game.owns(k, i),
        rented: game.rented(k, i),
        left: game.rentLeft(k, i),
        price: game.rentPrice(k, i),
        ids: game.ownedIds(k),
        skin: game.skinId(),
      }
    }
    default:
      throw new Error(`모르는 단계: ${s.op}`)
  }
}

const files = readdirSync(DIR)
  .filter((f) => f.endsWith('.json'))
  .sort()

describe('파이썬 정답 파일과 같은 결과', () => {
  it('정답 파일이 있다', () => {
    expect(files.length).toBeGreaterThanOrEqual(10)
  })

  for (const file of files) {
    it(file, () => {
      const g: Golden = JSON.parse(readFileSync(new URL(file, DIR), 'utf-8'))
      const clock = { t: 0.0 }
      const rng = new ScriptRng(g.rng)
      const tables = new ContentTables()
      const game = new Game(structuredClone(g.start.farm), {
        total: g.start.total,
        rng,
        clock: () => clock.t,
        tables,
        animals: g.hide_animals ? builtinAnimals().map((a) => ({ ...a, hidden: true })) : builtinAnimals(),
      })
      if (g.rates) game.setRates(g.rates)
      expect(game.total).toBe(g.start.total)
      expect(game.farm).toEqual(g.start.farm)
      g.steps.forEach((step, i) => {
        const result = apply(game, clock, tables, step)
        const want = g.after[i]
        const where = `${g.name} 단계 ${i} ${JSON.stringify(step).slice(0, 80)}`
        expect(result, `${where}: result`).toEqual(want.result)
        expect(game.total, `${where}: total`).toBe(want.total)
        expect(game.farm, `${where}: farm`).toEqual(want.farm)
        expect(game.suspect, `${where}: suspect`).toBe(want.suspect)
      })
      expect(rng.used, '난수를 다 썼다').toBe(g.rng.length)
    })
  }
})
