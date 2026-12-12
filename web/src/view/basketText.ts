// 바구니 화면의 줄과 글자 계산 (화면 없이 계산만, 이슈 #31). 파이썬 view/basket.py 를 그대로 옮겼습니다.
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 test/golden_view/basket.json (test/basketText.test.ts 가 비교). 칸 이름도 파이썬 그대로.
// game 은 읽기만 합니다 (팔기는 Game.sell 을 화면이 session.sell 로 부름).
// 목록 규칙 (파이썬과 같음):
//  - 지금 작물 표(내장 + 서버 콘텐츠) 순서로 모두 보입니다. 아직 사지 않은 작물은 흐리게 '잠김'이고 [판매]가 꺼집니다.
//  - 숨긴 작물은 가지고 있거나 바구니에 남아 있을 때만 보입니다.
//  - 표에 없는 작물(서버 콘텐츠를 아직 못 받음 등)은 바구니에 남아 있을 때만 맨 아래에 이름만 보이고, 값이 적혀 있어 팔 수 있습니다.
//  - 줄 위의 'Lv5  915코인' 은 지금 작물 레벨과 지금 수확하면 담기는 값(카드와 같음), '판매 시' 는 담긴 값의 합입니다.
//  - 밭 고르기 (이슈 #217): 가진 작물 줄마다 체크 칸, 맨 위 '밭' 구역(fieldRows, 밭 순서), 머리 글 '수확할 작물을 골라주세요 (n/6)'.
// 파이썬과 다른 점: 표에 없는 작물의 이름이 '7' 처럼 숫자뿐이면 자바스크립트 객체가 그 이름을 앞으로 보내 줄 차례가 달라질 수 있습니다.
import { BASKET } from '../core/data'
import { type BasketEntry, FIELD_MAX } from '../core/farm'
import type { Game } from '../core/game'
import { commas } from '../ui/view'

/** 꽉 찼을 때 수확하면 잠깐 보이는 안내·카드 말풍선 */
export const FULL_NOTE = '바구니가 꽉 찼어요. 바구니에서 팔아 주세요'
export const EMPTY_DETAIL = '담긴 작물이 없어요'

/** 머리의 저장량 글자: '30/100' (담긴 수 / 칸) */
export function basketHeader(game: Game): string {
  return `${commas(game.basketUsed())}/${commas(game.basketCap())}`
}

/** 바구니 그림 단계: 담긴 수 / 칸이 50% 미만 'empty', 50% 이상 'half', 꽉 차면 'full' */
export function basketStage(used: number, cap: number): string {
  if (cap <= 0 || used >= cap) return BASKET.BASKET_FULL
  const ratio = used / cap
  for (const [lo, name] of BASKET.BASKET_STAGES) if (ratio >= lo) return name
  return BASKET.BASKET_EMPTY
}

/** 단계의 그림 이름 (resources/images/<이름>.png) */
export function basketImage(stage: string): string {
  return `sack_${stage}_64px`
}

const ND = /\p{Nd}/u

/** 파이썬 int() 처럼 글자 숫자를 읽음 (레벨 열쇠는 farm.ts 가 이미 '나라마다의 숫자' 1~3자리만 남김).
 * 아스키가 아닌 숫자는 같은 줄(0~9가 이어진 칸)의 처음에서 몇 번째인지로 값을 셉니다 */
function digitsValue(s: string): number {
  let v = 0
  for (const ch of s) {
    let cp = ch.codePointAt(0) as number
    let start = cp
    while (start > 0 && ND.test(String.fromCodePoint(start - 1))) start--
    cp = (cp - start) % 10
    v = v * 10 + cp
  }
  return v
}

/** 레벨별 개수 {"5": 1, "4": 4} -> 'Lv5 1개, Lv4 4개 소지중' (높은 레벨부터). 비었으면 EMPTY_DETAIL */
export function levelText(n: Record<string, number>): string {
  // 파이썬 sorted(.., key=-int(레벨)) 와 같게: 값이 같으면 원래 차례 그대로 (Array.sort 는 안정 정렬)
  const parts = Object.entries(n)
    .map(([lv, k]) => ({ lv, k, v: digitsValue(lv) }))
    .sort((a, b) => b.v - a.v)
    .filter((e) => e.k > 0)
    .map((e) => `Lv${e.lv} ${commas(e.k)}개`)
  return parts.length ? parts.join(', ') + ' 소지중' : EMPTY_DETAIL
}

/** 바구니 줄 하나 (파이썬 _row 의 dict 그대로) */
export interface BasketRow {
  /** 작물 이름 = 판매 열쇠 */
  name: string
  /** 그림을 찾을 작물 이름 (표에 없으면 null) */
  crop: string | null
  /** 위 줄 글자 */
  top: string
  /** '판매 시 1,430' */
  sell: string
  /** 펼친 글자 (레벨별 개수) */
  detail: string
  /** 담긴 수 */
  count: number
  /** 판매 값 */
  coins: number
  /** 담긴 것이 있음 */
  can_sell: boolean
  /** 가진 작물 */
  owned: boolean
  /** 표에 있지만 아직 사지 않음 (흐리게) */
  locked: boolean
  /** 표에 없는 작물 */
  unknown: boolean
  /** 밭에 있는지 (가진 작물만 true/false, 체크 칸 없는 줄은 null. 이슈 #217) */
  field: boolean | null
}

function row(
  name: string,
  crop: string | null,
  top: string,
  entry: BasketEntry | undefined,
  owned: boolean,
  locked: boolean,
  unknown: boolean,
  field: boolean | null = null,
): BasketRow {
  const n = entry ? entry.n : {}
  const count = Object.values(n).reduce((a, b) => a + b, 0)
  const coins = entry ? entry.coins : 0
  return { name, crop, top, sell: `판매 시 ${commas(coins)}`, detail: levelText(n), count, coins, can_sell: count > 0, owned, locked, unknown, field }
}

// ----- 밭 고르기 (이슈 #217, 파이썬 view/basket.py 와 같은 글자) -----
export const FIELD_HEAD = '수확할 작물을 골라주세요'
export const FIELD_FULL_TIP = `밭이 가득 찼어요 (${FIELD_MAX}칸). 먼저 다른 작물을 빼 주세요`
export const FIELD_LAST_TIP = '밭에는 작물이 하나는 있어야 해요'
export const FIELD_ON_TIP = '밭에서 빼면 자라지 않아요 (레벨·자라던 정도·바구니는 그대로)'
export const FIELD_OFF_TIP = '밭에 심으면 타자를 칠 때 자라요'
export const FIELD_EMPTY = '밭에 심은 작물이 없어요'

/** 밭 고르기 머리 글: '수확할 작물을 골라주세요 (2/6)' */
export function fieldHead(game: Game): string {
  return `${FIELD_HEAD} (${game.farm.field.length}/${FIELD_MAX})`
}

/** 작물 줄 체크 칸의 [켜짐, 누를 수 있음, 말풍선]. 가지지 않았거나 표에 없는 작물은 null (체크 칸 없음) */
export function checkState(game: Game, name: string): [boolean, boolean, string] | null {
  if (game.cropState(name) === null) return null
  const field = game.farm.field
  if (field.includes(name)) return field.length <= 1 ? [true, false, FIELD_LAST_TIP] : [true, true, FIELD_ON_TIP]
  return field.length >= FIELD_MAX ? [false, false, FIELD_FULL_TIP] : [false, true, FIELD_OFF_TIP]
}

/** 목록 맨 위 '밭' 구역의 줄: 밭 순서로, basketRows 의 줄 중 밭에 있는 것 */
export function fieldRows(game: Game, rows: readonly BasketRow[] = basketRows(game)): BasketRow[] {
  const by = new Map(rows.filter((r) => r.field).map((r) => [r.name, r]))
  return game.farm.field.filter((n) => by.has(n)).map((n) => by.get(n) as BasketRow)
}

/** 바구니 화면의 줄 목록 (파이썬 basket_rows) */
export function basketRows(game: Game): BasketRow[] {
  const farm = game.farm
  const inside = farm.basket.crops
  const get = (name: string): BasketEntry | undefined => (Object.hasOwn(inside, name) ? inside[name] : undefined)
  const owned = new Set(farm.crops.map((st) => st.id))
  const field = new Set(farm.field)
  const rows: BasketRow[] = []
  for (const c of game.tables.cropRows()) {
    const name = c.name
    const entry = get(name)
    if (c.hidden && !owned.has(name) && !entry) continue
    const st = game.cropState(name)
    const top = st !== null ? `${name}  Lv${st.level}  ${commas(game.harvestCoins(st))}코인` : `${name}  -  잠김`
    rows.push(row(name, name, top, entry, st !== null, st === null, false, st !== null ? field.has(name) : null))
  }
  for (const [name, entry] of Object.entries(inside)) {
    if (game.tables.cropByName(name) === undefined) rows.push(row(name, null, name, entry, owned.has(name), false, true))
  }
  return rows
}

/** 줄 구성의 '모양' (같으면 줄을 다시 만들지 않고 글자만 고침): 작물 이름·잠김·표에 없음·밭에 있는지 (밭 순서는 화면이 따로 봄) */
export function rowsSig(rows: readonly BasketRow[]): [string, boolean, boolean, boolean | null][] {
  return rows.map((r) => [r.name, r.locked, r.unknown, r.field])
}

/** 목적격 조사: 받침이 있으면 '을', 없으면 '를' (한글이 아니면 '을(를)') */
function objectParticle(name: string): string {
  const last = [...name].pop() ?? ' '
  if (last >= '가' && last <= '힣') return ((last.codePointAt(0) as number) - 0xac00) % 28 ? '을' : '를'
  return '을(를)'
}

/** 판 뒤 머리에 보일 글: '딸기를 팔아 5,989코인을 받았어요' */
export function soldText(name: string, coins: number): string {
  return `${name}${objectParticle(name)} 팔아 ${commas(coins)}코인을 받았어요`
}

/** 작물 카드의 수확 버튼·코인 줄 말풍선 (coins: 지금 수확하면 담기는 값). 꽉 찼으면 안내 */
export function harvestTip(coins: number, full: boolean): string {
  if (full) return FULL_NOTE
  return `수확하면 바구니에 1개 (${commas(Math.trunc(coins))}코인)`
}
