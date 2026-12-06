// 뽑기 글자(view/gachaText.ts)가 파이썬 view/gacha.py 와 같은지. 정답은 파이썬 scripts/web_view_golden.py 가 만든
// test/golden_view/gacha.json (손으로 고치지 않음).
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables } from '../src/core/content'
import { newFarm } from '../src/core/farm'
import type { PullResult } from '../src/core/game'
import { Game } from '../src/core/game'
import * as G from '../src/view/gachaText'

const g = JSON.parse(readFileSync(new URL('./golden_view/gacha.json', import.meta.url), 'utf-8'))
const animals = builtinAnimals()

function makeGame(farm: unknown, rates: unknown, hide: string[] = []): Game {
  const list = builtinAnimals().map((a) => (hide.includes(a.id) ? { ...a, hidden: true } : a))
  const game = new Game(structuredClone(farm) as never, { clock: () => 0, tables: new ContentTables(), animals: list })
  if (rates) game.setRates(rates)
  return game
}

describe('뽑기 글자 (gacha.json)', () => {
  it('확률 글 oddsText', () => {
    for (const cs of g.odds) {
      const farm = newFarm(new ContentTables().cropRows())
      expect(G.oddsText(makeGame(farm, cs.rates)), JSON.stringify(cs.rates)).toBe(cs.text)
    }
  })

  it('농장마다 뽑기 정보·도감·중복 교환이 같음', () => {
    for (const cs of g.farms) {
      const game = makeGame(cs.farm, cs.rates, cs.hide)
      const what = JSON.stringify(cs.farm.animals) + JSON.stringify(cs.rates)
      const info = G.pullInfo(game)
      expect(info, what).toEqual(cs.pull_info)
      expect(G.multiTip(info), what).toBe(cs.multi_tip)
      expect(G.dexModes(game.farm, game.animals), what).toEqual(cs.dex_modes)
      expect(G.dexCells(game.farm, game.animals, false), what).toEqual(cs.dex_cells[0])
      expect(G.dexCells(game.farm, game.animals, true), what).toEqual(cs.dex_cells[1])
      expect(G.exchangeQuestion(game), what).toBe(cs.exchange_question)
      expect(G.exchangeButton(game), what).toEqual(cs.exchange_button)
    }
  })

  it('1회 결과 글 resultLines', () => {
    for (const cs of g.results) expect(G.resultLines(animals, cs.res as PullResult), JSON.stringify(cs.res)).toEqual(cs.lines)
  })

  it('연속 결과 칸과 요약', () => {
    for (const cs of g.multi) {
      expect(G.multiCells(animals, cs.results)).toEqual(cs.cells)
      expect(G.multiSummary(animals, cs.results)).toEqual(cs.summary)
    }
  })

  it('도감 안내·켜기 안내', () => {
    expect([G.dexHint(false), G.dexHint(true)]).toEqual(g.dex_hint)
    for (const cs of g.toggle) expect(G.toggleMessage(cs.status, cs.walk)).toBe(cs.text)
  })

  it('10연속 가격·결과가 Game.doPulls 와 맞음', () => {
    const game = makeGame({ ...newFarm(new ContentTables().cropRows()), gems: 60 }, null)
    const info = G.pullInfo(game)
    expect(info.multi).toBe(G.MULTI_PULL)
    const res = game.doPulls(info.multi) as PullResult[]
    expect(res).toHaveLength(10)
    expect(game.gems).toBe(60 - info.multi_cost + res.filter((r) => r.kind === 'gem').length)
    expect(G.multiSummary(game.animals, res).title).toBe('10번 뽑았어요!')
  })
})
