// 바구니 화면 글자(view/basketText.ts)가 파이썬 view/basket.py 와 같은지. 정답은 파이썬 scripts/web_view_golden.py 가 만든
// test/golden_view/basket.json (손으로 고치지 않음): 저장량·그림 단계·레벨별 개수·판 뒤 글·카드 말풍선·줄 목록이 같아야 합니다.
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables, HIDDEN, bundled } from '../src/core/content'
import { Game } from '../src/core/game'
import {
  EMPTY_DETAIL,
  FIELD_EMPTY,
  FULL_NOTE,
  basketHeader,
  basketImage,
  basketRows,
  basketStage,
  checkState,
  fieldHead,
  fieldRows,
  harvestTip,
  levelText,
  rowsSig,
  soldText,
} from '../src/view/basketText'

const g = JSON.parse(readFileSync(new URL('./golden_view/basket.json', import.meta.url), 'utf-8'))

interface FarmCase {
  name: string
  farm: Record<string, unknown>
  rates: Record<string, unknown> | null
  hidden: string[]
  header: string
  stage: string
  rows: unknown[]
  sig: unknown[]
  field_head: string
  field_rows: string[]
  checks: Record<string, unknown>
}

/** 내장 작물 id 들을 서버에서 숨긴 것처럼 (내장 정보 그대로, status hidden) 합친 표 */
function tablesWith(hidden: string[]): ContentTables {
  const t = new ContentTables()
  if (hidden.length) {
    const items = bundled('crop')
      .filter((b) => hidden.includes(b.id))
      .map((b) => ({
        kind: 'crop',
        id: b.id,
        data: structuredClone(b.data),
        files: Object.fromEntries(Object.entries(b.files).filter(([, v]) => v)),
        status: HIDDEN,
        sort: 0,
        rev: 1,
      }))
    expect(items.length).toBe(hidden.length)
    t.applyServer(items)
  }
  return t
}

describe('바구니 글자 (basket.json)', () => {
  it('상수', () => {
    expect(FULL_NOTE).toBe(g.consts.FULL_NOTE)
    expect(EMPTY_DETAIL).toBe(g.consts.EMPTY_DETAIL)
    expect(FIELD_EMPTY).toBe(g.consts.FIELD_EMPTY)
  })

  it('그림 단계', () => {
    for (const c of g.stages) {
      expect(basketStage(c.used, c.cap), `${c.used}/${c.cap}`).toBe(c.stage)
      expect(basketImage(c.stage)).toBe(c.image)
    }
  })

  it('레벨별 개수 글자', () => {
    for (const c of g.levels) expect(levelText(c.n), JSON.stringify(c.n)).toBe(c.text)
  })

  it('판 뒤 글 (받침에 맞는 조사)', () => {
    for (const c of g.sold) expect(soldText(c.name, c.coins), c.name).toBe(c.text)
  })

  it('카드 말풍선', () => {
    for (const c of g.tips) expect(harvestTip(c.coins, c.full)).toBe(c.text)
  })

  for (const cs of g.farms as FarmCase[]) {
    it(`${cs.name}: 저장량·단계·줄 목록이 파이썬 basket_rows 와 같음`, () => {
      const tables = tablesWith(cs.hidden)
      const game = new Game(structuredClone(cs.farm) as never, { clock: () => 0, tables, animals: builtinAnimals() })
      if (cs.rates) game.setRates(cs.rates)
      expect(game.farm).toEqual(cs.farm)
      expect(basketHeader(game)).toBe(cs.header)
      expect(basketStage(game.basketUsed(), game.basketCap())).toBe(cs.stage)
      const rows = basketRows(game)
      expect(rows).toEqual(cs.rows)
      expect(rowsSig(rows)).toEqual(cs.sig)
      expect(fieldHead(game)).toBe(cs.field_head) // 밭 고르기 (이슈 #217)
      expect(fieldRows(game, rows).map((r) => r.name)).toEqual(cs.field_rows)
      for (const r of rows) expect(checkState(game, r.name), r.name).toEqual(cs.checks[r.name])
    })
  }

  it('여러 경우가 다 들어 있음 (잠김·표에 없음·꽉 참·숨김)', () => {
    const rows = (g.farms as FarmCase[]).flatMap((f) => f.rows) as Record<string, unknown>[]
    expect(rows.some((r) => r.locked && r.can_sell)).toBe(true)
    expect(rows.some((r) => r.unknown)).toBe(true)
    expect((g.farms as FarmCase[]).some((f) => f.stage === 'full')).toBe(true)
    expect((g.farms as FarmCase[]).some((f) => f.hidden.length > 0)).toBe(true)
  })
})
