// 상점 줄 목록 계산 (화면 없이 계산만). 파이썬 view/shop.py (shop_entries, row_price, tab_items, item_key)와
// view/cosmetics.py (skin_state, font_state, effect_owned, skin_swatch)를 그대로 옮겼습니다.
// 같은 농장이면 파이썬과 같은 줄(이름·설명·가격·살 수 있는지·까닭 글)이 나와야 합니다: 정답은 파이썬 scripts/web_view_golden.py 가 만든
// test/golden_view/shop.json (test/shopRows.test.ts 가 비교). 그래서 줄의 칸 이름도 파이썬 그대로(can_buy 등)입니다.
// game 은 읽기만 합니다 (사기는 Game.buy / buyLevelBoost / buySlot 을 화면이 session.act 로 부름).
import type { ContentTables, ItemOf } from '../core/content'
import { BASKET, DEFAULTS, GACHA } from '../core/data'
import { type Farm, lookSkin, ownedLooks } from '../core/farm'
import { BOOSTS, type Game, LEVEL_BOOSTS } from '../core/game'
import { levelOf } from '../core/levels'
import { commas } from '../ui/view'

/** 탭마다 보여 줄 구역 id (파이썬 SHOP_TAB_SECTIONS: 배경 탭은 스킨만, 효과는 따로 효과 탭) */
export const SHOP_TAB_SECTIONS = ['crop_new', 'crop_level', 'feature', 'color', 'background', 'effect', 'font'] as const
/** 상점 탭 이름 (파이썬 ui/theme/consts.py SHOP_TABS, 같은 순서) */
export const SHOP_TABS = ['새 작물', '레벨업', '기능', '색상', '배경', '효과', '글꼴'] as const

const SLOT_MAX = GACHA.SLOT_MAX
const WALK_SLOT_MAX = GACHA.WALK_SLOT_MAX

export type Currency = 'coin' | 'gem'
export type RowArg = string | number | null

/** 상점 줄 하나 (파이썬 row dict 그대로) */
export interface ShopRow {
  name: string
  desc: string
  /** 동작: crop / level / auto / basket / boost / lboost / slot / walk_slot / skin / equip / font / equip_font / font_missing / effect / effect_have */
  act: string
  arg: RowArg
  /** 있으면 버튼 대신 보이는 글 (구매 완료, 사용 중, Lv. 10에 열려요 ...) */
  note: string
  /** 가격 없이 누르는 버튼 이름 (적용) */
  btn: string
  /** 스킨 색 견본 4칸: 바탕, 받침, 강조, 글자 */
  swatch: string[] | null
  /** 작물 그림 (작물 이름) */
  crop: string | null
  /** 글꼴 견본 (글꼴 id) */
  sample: string | null
  /** 값을 치르는 재화 */
  cur: Currency
  /** 살 수 있을 때 가격 위에 붙는 작은 글 */
  tag: string
  /** 기간제 값 또는 null (스킨·효과 줄만, 이슈 #159). 있으면 [구매]가 기간제/영구 고르기, price 는 영구 값 */
  rent: number | null
}

/** 탭에 보일 줄: 가격·살 수 있는지·열쇠·미리보기 중인지까지 (파이썬 tab_items 의 row) */
export interface ShopItem extends ShopRow {
  price: number | null
  /** 그 재화가 충분한지 (가격이 없으면 null) */
  can_buy: boolean | null
  key: [string, RowArg]
  previewing: boolean
}

export type ShopEntry = ['header', string, string] | ['sub', string] | ['row', ShopRow]
export type TabEntry = ['sub', string] | ['row', ShopItem]
/** 미리보기 중인 것 {skin, font, effect} (웹은 아직 미리보기가 없어 보통 비움) */
export type Preview = Partial<Record<'skin' | 'font' | 'effect', string | null>>

/** 줄의 act -> 산 뒤에도 같은 줄을 찾는 열쇠의 종류 */
const ITEM_OF_ACT: Record<string, string> = {
  crop: 'crop',
  level: 'level',
  auto: 'auto',
  basket: 'basket',
  boost: 'boost',
  lboost: 'lboost',
  slot: 'slot',
  walk_slot: 'walk_slot',
  skin: 'skin',
  equip: 'skin',
  font: 'font',
  equip_font: 'font',
  font_missing: 'font',
  effect: 'effect',
  effect_have: 'effect',
}

/** 줄을 가리키는 열쇠 (사기 전과 산 뒤의 줄이 같은 열쇠) */
export function itemKey(act: string, arg: RowArg): [string, RowArg] {
  return [ITEM_OF_ACT[act] ?? act, arg]
}

// ---------- 꾸미기 상태 (view/cosmetics.py) ----------
// 기간제 스킨·효과(농장 rent, 이슈 #159)는 now(서버 시각 추정값 epoch 초, 화면은 Game.wall())를 줄 때만 기간 중인 것을 가진 것으로 봅니다.
// now 를 주지 않으면 영구로 가진 것만 봅니다.
/** 'locked'(안 삼) / 'using'(사용 중: 화면에 입힌 스킨) / 'owned'(산 것) */
export function skinState(farm: Farm, sid: string, now: number | null = null): 'locked' | 'using' | 'owned' {
  if (!ownedLooks(farm, 'skin', now).includes(sid)) return 'locked'
  return sid === lookSkin(farm, now) ? 'using' : 'owned'
}

/** 'missing'(글꼴 파일을 못 불러옴) / 'locked' / 'using' / 'owned' */
export function fontState(farm: Farm, tables: ContentTables, fid: string): 'missing' | 'locked' | 'using' | 'owned' {
  if (!tables.fontOk(fid)) return 'missing'
  if (!farm.fonts.includes(fid)) return 'locked'
  return fid === farm.font ? 'using' : 'owned'
}

/** 효과를 가졌는지 (now 를 주면 기간 중인 기간제도) */
export function effectOwned(farm: Farm, eid: string, now: number | null = null): boolean {
  return ownedLooks(farm, 'effect', now).includes(eid)
}

// ---------- 기간제 글자 (이슈 #159, 파이썬 view/cosmetics.py) ----------
/** 기간제 줄 설명 앞에 붙는 글 */
export const RENT_TAG = '기간제'

/** 남은 기간 글: 하루 이상이면 'N일 남음', 한 시간 이상이면 'N시간 남음', 아니면 'N분 남음' (모두 올림. 끝났으면 '기간 끝남') */
export function rentLeftText(secs: number): string {
  if (secs <= 0) return '기간 끝남'
  if (secs >= 86400) return `${Math.ceil(secs / 86400)}일 남음`
  if (secs >= 3600) return `${Math.ceil(secs / 3600)}시간 남음`
  return `${Math.max(1, Math.ceil(secs / 60))}분 남음`
}

/** 기간제 줄 설명: '기간제 · 3일 남음' (extra 가 있으면 ' · ' 로 이어 붙임) */
export function rentDesc(secs: number, extra = ''): string {
  return [RENT_TAG, rentLeftText(secs), extra].filter((s) => s).join(' · ')
}

/** 상점 줄 가격 위의 작은 글: '기간제 7일 10,000코인' (아래 가격은 영구 값) */
export function rentTag(rentPrice: number): string {
  return `${RENT_TAG} ${DEFAULTS.RENT_DAYS}일 ${commas(rentPrice)}코인`
}

/** 설정 화면 목록에 가진 것이 하나도 없을 때 보이는 안내 한 줄 */
export const OWNED_EMPTY = '아직 가진 게 없어요 · 상점에서 살 수 있어요'

/** 설정 화면에 보일 스킨: 가진 것만(지금 표 순서). 기본 스킨은 늘 가진 것으로 봅니다.
 * hasArt(스킨 id)와 withArt 를 주면 배경 그림이 있는 스킨(true) / 없는 스킨(false)만 고릅니다 (파이썬 owned_skins) */
export function ownedSkins(
  farm: Farm,
  tables: ContentTables,
  hasArt: ((sid: string) => boolean) | null = null,
  withArt: boolean | null = null,
  now: number | null = null,
): ItemOf<'skin'>[] {
  const have = new Set([...ownedLooks(farm, 'skin', now), DEFAULTS.DEFAULT_SKIN])
  return tables
    .listed('skin', have)
    .filter((s) => have.has(s.id) && (withArt === null || !!(hasArt as (sid: string) => boolean)(s.id) === withArt))
}

/** 설정 화면에 보일 효과: 가진 것만(지금 표 순서). now 를 주면 기간 중인 기간제도 */
export function ownedEffects(farm: Farm, tables: ContentTables, now: number | null = null): ItemOf<'effect'>[] {
  const have = ownedLooks(farm, 'effect', now)
  return tables.listed('effect', have).filter((e) => have.includes(e.id))
}

/** 설정 화면에 보일 글꼴: 가진 것만(지금 표 순서). 기본 글꼴은 늘 가진 것으로 봅니다.
 * 산 글꼴인데 파일이 없으면(fontState 'missing') 그래도 목록에 남겨 안내합니다 */
export function ownedFonts(farm: Farm, tables: ContentTables): ItemOf<'font'>[] {
  const have = new Set([...farm.fonts, DEFAULTS.DEFAULT_FONT])
  return tables.listed('font', have).filter((f) => have.has(f.id))
}

/** 스킨 색 견본 4칸: 바탕, 받침, 강조, 글자 */
export function skinSwatch(skin: ItemOf<'skin'>): string[] {
  const c = skin.data.colors
  return [c.BG, c.PANEL, c.HOT, c.TEXT]
}

/** 스킨에 배경 그림(기본·미니 시트)이 있는지 (있으면 배경 구역, 없으면 색상 구역. 파이썬 skinart.has_art) */
export function skinHasArt(tables: ContentTables, sid: string): boolean {
  return tables.fileOf('skin', sid, 'normal') !== null || tables.fileOf('skin', sid, 'mini') !== null
}

// ---------- 줄 목록 ----------
/** 상점에 보여 줄 줄 목록 (파이썬 shop_entries). hasArt(스킨 id): 배경 그림이 있는지 */
export function shopEntries(game: Game, hasArt: (sid: string) => boolean): ShopEntry[] {
  const t = game.tables
  const farm = game.farm
  const lv = levelOf(game.exp)
  const out: ShopEntry[] = []
  const row = (name: string, desc: string, act: string, arg: RowArg = null, extra: Partial<ShopRow> = {}): void => {
    out.push(['row', { name, desc, act, arg, note: '', btn: '', swatch: null, crop: null, sample: null, cur: 'coin', tag: '', rent: null, ...extra }])
  }

  const newCrops = t.cropRows().filter((c) => !c.hidden && game.cropState(c.name) === null)
  if (newCrops.length) {
    out.push(['header', 'crop_new', '신규 작물'])
    for (const c of newCrops) {
      const note = lv < c.unlock ? `Lv. ${c.unlock}에 열려요` : ''
      const steps = c.steps.reduce((a, b) => a + b, 0)
      row(c.name, `수확 ${commas(c.levels[0][0])}코인 · 타자 ${commas(steps)}번이면 다 자라요`, 'crop', c.name, { note, crop: c.name })
    }
  }
  out.push(['header', 'crop_level', '작물 레벨업'])
  for (const st of game.crops()) {
    const levels = t.cropByName(st.id)?.data.levels ?? []
    const cur = game.baseCoins(st)
    if (st.level >= levels.length) {
      row(st.id, `작물 Lv. ${st.level} · 수확 ${commas(cur)}코인`, 'level', st.id, { note: '최고 레벨', crop: st.id })
    } else {
      const nxt = levels[st.level][0]
      row(st.id, `작물 Lv. ${st.level} → Lv. ${st.level + 1} · 수확 ${commas(cur)} → ${commas(nxt)}코인`, 'level', st.id, { crop: st.id })
    }
  }
  out.push(['header', 'feature', '기능'])
  out.push(['sub', '작물'])
  row('자동 수확', '다 자란 작물을 알아서 바구니에 담아요 (모든 작물)', 'auto', null, { note: farm.auto ? '구매 완료' : '' })
  const cap = game.basketCap() // 바구니 확장 (#31): 코인으로 칸을 늘림, 시즌이 바뀌면 처음으로
  const canGrow = game.basketPrice() !== null
  row(
    '바구니 확장',
    canGrow ? `바구니를 확장합니다.(${commas(cap)}칸→${commas(cap + BASKET.BASKET_STEP)}칸)` : `최대(${commas(BASKET.BASKET_MAX)}칸)까지 늘렸어요`,
    'basket',
    null,
    { note: canGrow ? '' : '최대' },
  )
  for (const b of BOOSTS) {
    let note = ''
    if (game.boostActive()) note = game.boost?.id === b.id ? '사용 중' : '다른 부스트 사용 중'
    row(b.name, `${Math.floor(b.secs / 60)}분 동안 작물이 ${b.mult}배 빨리 자라요`, 'boost', b.id, { note })
  }
  out.push(['sub', '레벨 부스터'])
  const onMult = game.lboostActive() ? (game.lboost?.mult ?? 0) : 0
  for (const lb of LEVEL_BOOSTS) {
    const mins = Math.floor(lb.secs / 60)
    const sec = lb.secs % 60
    const span = `${mins}분` + (sec ? ` ${sec}초` : '')
    let note = ''
    let tag = ''
    if (onMult === lb.mult) tag = `사용 중 (사면 ${span} 추가)`
    else if (onMult) note = '다른 부스터 사용 중'
    row(lb.name, `${span} 동안 레벨이 ${lb.mult}배로 올라요`, 'lboost', lb.mult, { note, cur: 'gem', tag })
  }
  out.push(['sub', '동물 칸'])
  let n = farm.animal_slots
  let price = game.slotPrice()
  row(
    '화면 안 동물 칸 늘리기',
    price !== null ? `화면 안에 나올 동물 칸이 늘어요 (${n}칸 → ${n + 1}칸, 최대 ${SLOT_MAX}칸)` : `최대(${SLOT_MAX}칸)까지 늘렸어요`,
    'slot',
    null,
    { note: price !== null ? '' : '최대', cur: 'gem' },
  )
  n = farm.walk_slots
  price = game.walkSlotPrice()
  row(
    '작업표시줄 동물 칸 늘리기',
    price !== null ? `작업표시줄 위를 걸어 다닐 동물 칸이 늘어요 (${n}칸 → ${n + 1}칸, 최대 ${WALK_SLOT_MAX}칸)` : `최대(${WALK_SLOT_MAX}칸)까지 늘렸어요`,
    'walk_slot',
    null,
    { note: price !== null ? '' : '최대', cur: 'gem' },
  )

  const now = game.wall() // 기간제(이슈 #159)는 서버 시각 추정값으로 기간 중인지 봄
  /** [기간제 값 또는 null, 기간제로 남은 초: 영구로 가졌거나 기간 중이 아니면 0] */
  const rentOf = (kind: 'skin' | 'effect', iid: string): [number | null, number] => [
    game.rentPrice(kind, iid),
    game.rented(kind, iid) ? game.rentLeft(kind, iid) : 0,
  ]
  const skinRows = (withArt: boolean): void => {
    for (const s of t.listed('skin', game.ownedIds('skin'))) {
      if (!!hasArt(s.id) !== withArt) continue
      const swatch = skinSwatch(s)
      const state = skinState(farm, s.id, now)
      const [rp, left] = rentOf('skin', s.id)
      const tag = rp ? rentTag(rp) : ''
      if (left > 0) {
        // 기간제로 기간 중: 또 사면 연장, 영구로 살 수도 있음
        const using = state === 'using'
        const note = using && game.priceFor('skin', s.id) === null ? '사용 중' : ''
        row(s.data.name, rentDesc(left, using ? '지금 쓰고 있어요' : ''), 'skin', s.id, { note, swatch, tag, rent: rp })
      } else if (state === 'locked') {
        row(s.data.name, withArt ? '화면 전체 색과 배경 그림이 바뀌어요' : '화면 전체 색이 바뀌어요', 'skin', s.id, { swatch, tag, rent: rp })
      } else if (state === 'using') {
        row(s.data.name, '지금 쓰고 있어요', 'equip', s.id, { note: '사용 중', swatch })
      } else {
        row(s.data.name, '산 스킨이에요', 'equip', s.id, { btn: '적용', swatch })
      }
    }
  }
  out.push(['header', 'color', '색상'])
  skinRows(false)
  out.push(['header', 'background', '배경']) // 배경 스킨만 (효과는 아래 '효과' 탭)
  skinRows(true)
  out.push(['header', 'effect', '효과'])
  for (const e of t.listed('effect', game.ownedIds('effect'))) {
    const [rp, left] = rentOf('effect', e.id)
    const tag = rp ? rentTag(rp) : ''
    if (effectOwned(farm, e.id)) row(e.data.name, '설정의 효과 탭에서 켜고 끌 수 있어요', 'effect_have', e.id, { note: '구매 완료' })
    else if (left > 0) row(e.data.name, rentDesc(left, '설정의 효과 탭에서 켜고 끌 수 있어요'), 'effect', e.id, { tag, rent: rp })
    else row(e.data.name, '화면 위에 움직이는 효과가 겹쳐요 (기본·미니 화면 모두)', 'effect', e.id, { tag, rent: rp })
  }
  out.push(['header', 'font', '글꼴'])
  for (const f of t.listed('font', farm.fonts)) {
    const state = fontState(farm, t, f.id)
    if (state === 'missing') row(f.data.name, '글꼴 파일(fonts 폴더)을 찾지 못했어요', 'font_missing', f.id, { note: '사용 불가', sample: f.id })
    else if (state === 'locked') row(f.data.name, '화면 전체 글꼴이 바뀌어요', 'font', f.id, { sample: f.id })
    else if (state === 'using') row(f.data.name, '지금 쓰고 있어요', 'equip_font', f.id, { note: '사용 중', sample: f.id })
    else row(f.data.name, '산 글꼴이에요', 'equip_font', f.id, { btn: '적용', sample: f.id })
  }
  return out
}

/** 줄의 값 (살 수 없으면 null). 보석 줄(lboost / slot / walk_slot)은 보석 수, 나머지는 Game.priceFor 의 코인 */
export function rowPrice(game: Game, act: string, arg: RowArg): number | null {
  if (act === 'lboost') return LEVEL_BOOSTS.find((lb) => lb.mult === arg)?.gems ?? null
  if (act === 'slot') return game.slotPrice()
  if (act === 'walk_slot') return game.walkSlotPrice()
  return game.priceFor(act, arg === null ? null : String(arg))
}

/** 고른 탭(번호)에 보일 항목 (파이썬 tab_items) */
export function tabItems(game: Game, tab: number, hasArt: (sid: string) => boolean, preview: Preview | null = null): TabEntry[] {
  const pv = preview ?? {}
  const have: Record<Currency, number> = { coin: game.farm.coins, gem: game.gems }
  const want = SHOP_TAB_SECTIONS[tab]
  let cur: string | null = null
  const items: TabEntry[] = []
  for (const entry of shopEntries(game, hasArt)) {
    if (entry[0] === 'header') {
      cur = entry[1]
      continue
    }
    if (cur !== want) continue
    if (entry[0] === 'row') {
      const r = entry[1]
      const price = rowPrice(game, r.act, r.arg)
      const need = r.rent === null || price === null ? price : Math.min(price, r.rent) // 기간제가 더 싸면 그것만 돼도 누름
      const act = r.act as keyof Preview
      items.push([
        'row',
        {
          ...r,
          price,
          can_buy: price === null ? null : have[r.cur] >= (need as number),
          key: itemKey(r.act, r.arg),
          previewing: Object.hasOwn(pv, act) && pv[act] === r.arg,
        },
      ])
    } else {
      items.push(entry)
    }
  }
  return items
}

/** 상점 탭 줄: 배경 그림이 있는지는 표의 그림 주소로 봄 */
export function shopRows(game: Game, tables: ContentTables, tab: number, preview: Preview | null = null): TabEntry[] {
  return tabItems(game, tab, (sid) => skinHasArt(tables, sid), preview)
}
