// 상점 줄(view/shopRows.ts)이 파이썬 view/shop.py 와 같은지. 정답은 파이썬 scripts/web_view_golden.py 가 만든
// test/golden_view/shop.json (손으로 고치지 않음): 같은 농장(과 미리 산 부스트)에서 탭마다 tab_items 결과가 같아야 합니다.
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { builtinAnimals } from '../src/core/animals'
import { ContentTables } from '../src/core/content'
import type { RentKind } from '../src/core/farm'
import { Game } from '../src/core/game'
import { SHOP_TAB_SECTIONS, SHOP_TABS, ownedEffects, ownedFonts, ownedSkins, shopRows, skinHasArt, tabItems } from '../src/view/shopRows'

const g = JSON.parse(readFileSync(new URL('./golden_view/shop.json', import.meta.url), 'utf-8'))

interface Case {
  name: string
  farm: Record<string, unknown>
  total: number
  pre: { op: string; act?: string; arg?: string; mult?: number; secs?: number; kind?: string; id?: string }[]
  font_bad: string[]
  preview: Record<string, string> | null
  has_art: string[]
  items: unknown[][]
  /** 설정 화면 목록 (가진 것만, id) */
  owned: { skins: string[]; skins_art: string[]; skins_plain: string[]; effects: string[]; fonts: string[] }
}

function setup(cs: Case): { game: Game; tables: ContentTables } {
  const tables = new ContentTables()
  for (const f of cs.font_bad) tables.setFontOk(f, false)
  const clock = { t: 0 }
  const game = new Game(structuredClone(cs.farm) as never, { total: cs.total, clock: () => clock.t, tables, animals: builtinAnimals() })
  for (const s of cs.pre) {
    if (s.op === 'buy') expect(game.buy(s.act as string, s.arg ?? null)).toBe(true)
    else if (s.op === 'level_boost') expect(game.buyLevelBoost(s.mult as number)).toBe('ok')
    else if (s.op === 'wait') clock.t += s.secs as number
    else if (s.op === 'rent') expect(game.rent(s.kind as RentKind, s.id as string)).toBe(true)
    else if (s.op === 'skin') expect(game.selectSkin(s.id as string)).toBe(true)
    else throw new Error(`모르는 단계 ${s.op}`)
  }
  return { game, tables }
}

describe('상점 줄 (shop.json)', () => {
  it('탭 구역이 파이썬과 같음', () => {
    expect([...SHOP_TAB_SECTIONS]).toEqual(g.tabs)
    expect(SHOP_TABS.length).toBe(g.tabs.length)
  })

  for (const cs of g.cases as Case[]) {
    it(`${cs.name}: 탭마다 줄이 파이썬 tab_items 와 같음`, () => {
      const { game, tables } = setup(cs)
      const hasArt = (sid: string) => cs.has_art.includes(sid)
      cs.items.forEach((want, tab) => {
        expect(tabItems(game, tab, hasArt, cs.preview), `${cs.name} 탭 ${SHOP_TAB_SECTIONS[tab]}`).toEqual(want)
      })
      // 표의 그림 주소로 본 배경 그림 여부도 파이썬(파일이 있는지)과 같음
      expect(tables.items('skin').filter((s) => skinHasArt(tables, s.id)).map((s) => s.id)).toEqual(cs.has_art)
      cs.items.forEach((want, tab) => expect(shopRows(game, tables, tab, cs.preview)).toEqual(want))
      // 설정 화면 목록: 가진 것만 (파이썬 owned_skins / owned_effects / owned_fonts)
      const ids = (xs: { id: string }[]) => xs.map((x) => x.id)
      const now = game.wall() // 기간 중인 기간제도 가진 것 (설정 화면과 같음)
      expect(ids(ownedSkins(game.farm, tables, null, null, now))).toEqual(cs.owned.skins)
      expect(ids(ownedSkins(game.farm, tables, hasArt, true, now))).toEqual(cs.owned.skins_art)
      expect(ids(ownedSkins(game.farm, tables, hasArt, false, now))).toEqual(cs.owned.skins_plain)
      expect(ids(ownedEffects(game.farm, tables, now))).toEqual(cs.owned.effects)
      expect(ids(ownedFonts(game.farm, tables))).toEqual(cs.owned.fonts)
    })
  }

  it('여러 경우가 다 들어 있음 (부족·사용 중·최고 레벨·사용 불가·미리보기)', () => {
    const rows = (g.cases as Case[]).flatMap((c) => c.items.flat()) as [string, Record<string, unknown>][]
    const notes = new Set(rows.filter((r) => r[0] === 'row').map((r) => r[1].note))
    for (const n of ['최고 레벨', '구매 완료', '사용 중', '최대', '사용 불가', 'Lv. 10에 열려요']) expect(notes, n).toContain(n)
    expect(rows.some((r) => r[0] === 'row' && r[1].can_buy === false)).toBe(true)
    expect(rows.some((r) => r[0] === 'row' && r[1].previewing === true)).toBe(true)
    expect(rows.some((r) => r[0] === 'row' && String(r[1].tag).startsWith('사용 중 (사면'))).toBe(true)
  })
})
