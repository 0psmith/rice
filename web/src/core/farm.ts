// 농장 저장 데이터 만들기와 정리 (저장 형식). 파이썬 core/farm.py 를 그대로 옮긴 것이라 같은 입력은 같은 결과가 나와야 합니다.
// 예전 저장 파일이 깨지지 않게 항목마다 따로 확인하고, 이상한 값은 그 항목(또는 그 작물·동물 하나)만 기본값으로 합니다.
// 숫자(상한, 시즌 초기화에서 남길 항목 등)는 파이썬에서 뽑은 game-data.json 에서만 읽습니다 (data.ts).
//
// 파이썬과 다른 점 (자바스크립트에는 정수와 소수의 구별이 없어서):
//  - 5.0 은 정수 5 와 같게 봅니다. 파이썬은 'arcade.claimed' 의 5.0 을 이상한 값으로 보지만 여기서는 받아 줍니다.
//  - 글자 숫자는 아스키 숫자만 읽습니다 ("５" 같은 전각 숫자는 이상한 값).
//  - 크기 제한이 없는 파이썬 정수 대신 일반 숫자를 씁니다 (2^53 넘는 값은 오차가 생김. 상한이 있는 칸은 문제 없음).
// 웹은 농장에 'dev' 표시를 새로 붙이지 않습니다 (붙어 있는 표시는 지우지 않음).
import { ARCADE, BASKET, CROPS, DEFAULTS, FARM, GACHA, LEGACY_CROPS } from './data'
import { levelOf } from './levels'
import { prestigeReward } from './prestige'

/** 작물 표에서 이 모듈이 읽는 칸 (서버 작물과 합친 표도 이 모양이면 됨) */
export interface CropLike {
  name: string
  price: number
  unlock: number
  levels: readonly unknown[]
}

/** 농장 속 작물 하나의 상태 (id 는 작물 이름) */
export interface CropState {
  id: string
  level: number
  stage: number
  progress: number
}

export interface Counts {
  keys: number
  clicks: number
}

export interface Arcade {
  day: string
  gems: number
  claimed: number[]
  /** 게임 id -> 그 게임으로 day 에 번 보석 수 (하루 상한을 게임마다 셈. 웹은 오락실이 없어 읽지도 고치지도 않고 그대로 남김) */
  by_game: Record<string, number>
}

/** 바구니 속 작물 하나: n {"레벨": 개수}, coins 다 팔면 받는 코인 (수확할 때 정해진 값의 합) */
export interface BasketEntry {
  n: Record<string, number>
  coins: number
}

/** 바구니 (이슈 #31). cap: 칸 수, crops: 작물 이름 -> 담긴 것 (표에 없는 작물도 지우지 않음) */
export interface Basket {
  cap: number
  crops: Record<string, BasketEntry>
}

/** 평생 누적 (이슈 #152, 파이썬 core/farm.py 'life'). 시즌 초기화에도 남고 기록 초기화에서만 0.
 * harvest: 작물 이름 -> 바구니에 담은 수, animals: 동물 id -> 얻은 수 (늘 가진 수 이상), coins·gems: 얻은 코인·보석 합 (쓴 것은 빼지 않음) */
export interface Life {
  harvest: Record<string, number>
  animals: Record<string, number>
  coins: number
  gems: number
}

/** 진행 중인 부스트 (이슈 #179, 파이썬 core/farm.py 'boosts'). until 은 남은 시간이 아니라 끝나는 벽시계 시각(epoch 초, 정수)이라
 * 저장할 때마다 값이 바뀌지 않습니다. 사기·늘리기·이어 켜기 때만 적고, 켜 둔 것이 끝나면 Game 이 뺍니다. 시즌 초기화에도 남습니다. */
export interface Boosts {
  crop?: { id: string; until: number }
  level?: { mult: number; until: number }
}

/** 퀘스트 진행도 (이슈 #160·#161, 파이썬 core/farm.py 'quest'). day 날짜(한국 시간)에 센 수 n (gacha 뽑은 횟수, harvest 바구니에 담은 수,
 * sell 판매 동작 수), 그날 처음 본 counts.keys (keys0), 평생 표시 seen (auto, basket_full). 시즌 초기화에도 남음 */
export interface Quest {
  day: string
  keys0: number
  n: Record<string, number>
  seen: string[]
}

/** 기간제로 가진 스킨·효과 (이슈 #159, 파이썬 core/farm.py 'rent'): 종류 -> {id: 끝나는 시각(epoch 초, 정수)}. 영구 목록(skins / effects)에는
 * 넣지 않습니다. 기간 중인지는 지금 시각(서버 시각 추정값)으로 보고, 끝난 칸도 지우지 않습니다 (끝나는 순간을 본 Game 만 뺌). 시즌 초기화에도 남음 */
export interface Rent {
  skin: Record<string, number>
  effect: Record<string, number>
}
export type RentKind = keyof Rent

/** 프레스티지 마지막 보상 (이슈 #191): 새 시즌 번호, 초기화 직전 레벨, 받은 코인·보석 */
export interface PrestigeLast {
  season: number
  level: number
  coins: number
  gems: number
}

/** 프레스티지 (이슈 #191, 파이썬 core/farm.py 'prestige'): n 실제로 시즌 초기화를 겪은 횟수, last 마지막 초기화 때 받은 것(선택). 시즌 초기화에도 남음 */
export interface Prestige {
  n: number
  last?: PrestigeLast
}

export type DevMark = 'debug' | 'edited'

/** 농장 기록 (파이썬 new_farm() 모양 그대로). animals 처럼 id 가 키인 것은 순서에 기대지 않음 */
export interface Farm {
  coins: number
  crops: CropState[]
  auto: boolean
  skins: string[]
  skin: string
  effects: string[]
  fonts: string[]
  font: string
  gems: number
  exp: number
  animals: Record<string, number>
  animal_slots: number
  animal_on: string[]
  walk_slots: number
  walk_on: string[]
  season: number
  counts: Counts
  arcade: Arcade
  basket: Basket
  life: Life
  boosts: Boosts
  quest: Quest
  /** 레벨디자인 표 판 번호 (이슈 #153). 없으면 v1 표 기록이라 fitTable 이 한 번 옮김 */
  table?: number
  /** 기간제 스킨·효과 (이슈 #159) */
  rent: Rent
  /** 프레스티지 회차·마지막 보상 (이슈 #191) */
  prestige: Prestige
  dev?: DevMark
}

/** fitTable 결과: 회수한 작물 이름(농장 순서)과 돌려준 코인 */
export interface TableMoved {
  crops: string[]
  coins: number
}

const UNKNOWN_CROP_NAME = FARM.UNKNOWN_CROP_NAME
const DEV_MARKS = FARM.DEV_MARKS as readonly string[]
const COUNT_KEYS = FARM.COUNT_KEYS as ['keys', 'clicks']
const COUNT_MAX = FARM.COUNT_MAX
const COIN_MAX = FARM.COIN_MAX // 코인 값 상한 (바구니 작물마다의 coins, life.coins)
const LIFE_MAX: Record<string, number> = { coins: COIN_MAX, gems: COUNT_MAX }
export const TABLE_VERSION = FARM.TABLE_VERSION
// 옮길 때 보는 새 표 (앱에 든 표 그대로: 서버 콘텐츠가 값을 바꿔도 앱·웹·서버 기록이 같은 결과가 나오게)
const TABLE_CROPS = new Map(CROPS.map((c) => [c.name, c]))
const LEGACY_BY_NAME = new Map(LEGACY_CROPS.map((c) => [c.name, c]))
const SEASON_KEEP = FARM.SEASON_KEEP
const LIFE_MAPS = FARM.LIFE_MAPS as ['harvest', 'animals']
const LIFE_SUMS = FARM.LIFE_SUMS as ['coins', 'gems']
const BOOST_KINDS = FARM.BOOST_KINDS as ['crop', 'level']
const BOOST_UNTIL_MAX = FARM.BOOST_UNTIL_MAX
const BOOST_MULT_MAX = FARM.BOOST_MULT_MAX
export const RENT_KINDS = FARM.RENT_KINDS as RentKind[]
/** 'rent' 의 종류 -> 영구로 가진 목록 칸 (파이썬 RENT_LIST) */
export const RENT_LIST: Record<RentKind, 'skins' | 'effects'> = { skin: 'skins', effect: 'effects' }
const UNKNOWN_LEVEL_TOP = 10 ** 9 // 표에 없는 작물은 위를 자르지 않음

/** 파이썬 re.match 용 정규식: 끝의 '$' 는 마지막 줄바꿈 앞에서도 맞으므로 같게 맞춤 (콘텐츠 규칙도 씀) */
export function pyRegex(source: string): RegExp {
  return new RegExp(source.replace(/\$$/, '\\n?$'))
}

/** 콘텐츠 id 모양 (영문 소문자·숫자·밑줄 1~32자, 파이썬 core/content.py 의 ID_RE 와 같음) */
export const ID_RE = pyRegex(FARM.ID_RE)
// 파이썬 \d 는 모든 나라 숫자(Nd)라서 같게 맞춤. fullmatch 라 앞뒤를 딱 붙임
const ARCADE_DAY_RE = new RegExp('^' + FARM.ARCADE_DAY_RE.replace(/\\d/g, '\\p{Nd}') + '$', 'u')
// by_game 의 게임 id 모양 ([a-z][a-z0-9_]{0,31}: 아스키뿐이라 그대로). fullmatch 라 앞뒤를 딱 붙임 (m 플래그가 없어 '$' 는 끝의 줄바꿈 앞에서 맞지 않음)
const ARCADE_GAME_RE = new RegExp('^(?:' + FARM.ARCADE_GAME_RE + ')$')
// 바구니 n 의 레벨 열쇠 모양 ("1" ~ "999"). 파이썬 \d 는 모든 나라 숫자(Nd)라서 같게 맞춤 (fullmatch)
const BASKET_LEVEL_RE = new RegExp('^(?:' + FARM.BASKET_LEVEL_RE.replace(/\\d/g, '\\p{Nd}') + ')$', 'u')
// quest.n 의 칸·quest.seen 의 값 모양 ([a-z][a-z0-9_]{0,31}: 아스키뿐이라 그대로). fullmatch
const QUEST_NAME_RE = new RegExp('^(?:' + FARM.QUEST_NAME_RE + ')$')

// 파이썬 str.strip() 이 떼는 빈칸들 (자바스크립트 trim 과 조금 다름)
const PY_SPACE = '\\t\\n\\v\\f\\r\\x1c-\\x1f \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000'
const STRIP_RE = new RegExp(`^[${PY_SPACE}]+|[${PY_SPACE}]+$`, 'g')
const BLANK_RE = new RegExp(`^[${PY_SPACE}]*$`)
const INT_TEXT = new RegExp(`^[${PY_SPACE}]*([+-]?\\d+(?:_\\d+)*)[${PY_SPACE}]*$`)
const DIGITS = '\\d+(?:_\\d+)*'
const FLOAT_TEXT = new RegExp(
  `^[${PY_SPACE}]*([+-]?(?:${DIGITS}(?:\\.(?:${DIGITS})?)?|\\.${DIGITS})(?:[eE][+-]?${DIGITS})?)[${PY_SPACE}]*$`,
)

// ---------- 작은 도우미 ----------

export type Dict = Record<string, unknown>

/** 파이썬 isinstance(v, dict) */
export function isDict(v: unknown): v is Dict {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

/** dict.get(key, default): 이 객체가 직접 가진 칸만 (JSON 에서 온 값) */
export function dget(d: Dict, key: string, dflt?: unknown): unknown {
  return Object.hasOwn(d, key) ? d[key] : dflt
}

/** 'animals' 같은 id 가 키인 객체에 칸을 넣음. '__proto__' 도 그냥 평범한 칸으로 */
export function setOwn<T>(o: Record<string, T>, key: string, value: T): void {
  Object.defineProperty(o, key, { value, enumerable: true, writable: true, configurable: true })
}

/** 파이썬 참/거짓 (`v or 기본값` 에 쓰는 것): 0, 빈 글자·목록·사전, None, False 는 거짓 */
export function pyTruthy(v: unknown): boolean {
  if (v === null || v === undefined || v === false || v === 0 || v === '') return false
  if (Array.isArray(v)) return v.length > 0
  if (isDict(v)) return Object.keys(v).length > 0
  return true
}

/** 파이썬 int(v) 가 되는 값이면 그 정수, 안 되면(TypeError·ValueError·OverflowError) null */
export function pyInt(v: unknown): number | null {
  if (typeof v === 'boolean') return v ? 1 : 0
  if (typeof v === 'number') return Number.isFinite(v) ? Math.trunc(v) + 0 : null // + 0: -0 을 0 으로
  if (typeof v === 'string') {
    const m = INT_TEXT.exec(v)
    if (!m) return null
    const n = Number(m[1].replace(/_/g, ''))
    return Number.isFinite(n) ? n + 0 : null
  }
  return null
}

/** 파이썬 float(v) 가 되는 값이면 그 실수, 안 되면 null (NaN·무한대 글자도 어차피 거르므로 null) */
export function pyFloat(v: unknown): number | null {
  if (typeof v === 'boolean') return v ? 1 : 0
  if (typeof v === 'number') return v
  if (typeof v === 'string') {
    const m = FLOAT_TEXT.exec(v)
    return m ? Number(m[1].replace(/_/g, '')) : null
  }
  return null
}

/** 0 이상의 정수 하나를 읽습니다. 숫자가 아니거나(NaN·무한대 포함) 음수면 dflt 를 쓰고 problems 에 이름을 적습니다.
 * "5" -> 5, 3.7 -> 3, true -> 1 처럼 파이썬 int() 가 받아 주는 값은 받습니다. */
export function readCount(v: unknown, dflt: number, problems: string[], name: string): number {
  const n = pyInt(v) ?? -1
  if (n < 0) {
    problems.push(name)
    return dflt
  }
  return n
}

/** 0 이상의 유한한 실수 하나 (아니면 dflt, problems 에 이름) */
function readFloat(v: unknown, dflt: number, problems: string[], name: string): number {
  const x = pyFloat(v) ?? -1
  if (!Number.isFinite(x) || x < 0) {
    problems.push(name)
    return dflt
  }
  return x + 0
}

/** 목록 항목. 없으면 빈 목록, 목록이 아니면(null 등) 빈 목록으로 하고 problems 에 이름을 적습니다. */
function readList(d: Dict, key: string, problems: string[]): unknown[] {
  const v = dget(d, key, [])
  if (Array.isArray(v)) return v
  problems.push(key)
  return []
}

// ---------- 새 농장 ----------

export function newCrop(name: string): CropState {
  return { id: name, level: 1, stage: 0, progress: 0.0 }
}

/** 처음부터 가진 작물 이름 (가격 0, 해금 1) */
export function starterNames(crops: readonly CropLike[] = CROPS): string[] {
  return crops.filter((c) => c.price === 0 && c.unlock <= 1).map((c) => c.name)
}

export function newCounts(): Counts {
  return { keys: 0, clicks: 0 }
}

export function newArcade(): Arcade {
  return { day: '', gems: 0, claimed: [], by_game: {} }
}

/** 파이썬 {LEGACY_ARCADE_GAME: gems}: by_game 이 없거나 망가진 기록은 2.9.0 전 유일한 게임(word_rain)으로 gems 만큼 번 것으로 읽음 */
function fillByGame(gems: number): Record<string, number> {
  const out: Record<string, number> = {}
  setOwn(out, FARM.LEGACY_ARCADE_GAME, gems)
  return out
}

export function newBasket(): Basket {
  return { cap: BASKET.BASKET_START, crops: {} }
}

export function newLife(): Life {
  return { harvest: {}, animals: {}, coins: 0, gems: 0 }
}

export function newQuest(): Quest {
  return { day: '', keys0: 0, n: {}, seen: [] }
}

export function newFarm(crops: readonly CropLike[] = CROPS): Farm {
  return {
    coins: 0,
    crops: starterNames(crops).map(newCrop),
    auto: false,
    skins: [DEFAULTS.DEFAULT_SKIN],
    skin: DEFAULTS.DEFAULT_SKIN,
    effects: [],
    fonts: [DEFAULTS.DEFAULT_FONT],
    font: DEFAULTS.DEFAULT_FONT,
    gems: 0,
    exp: 0,
    animals: {},
    animal_slots: GACHA.SLOT_START,
    animal_on: [],
    walk_slots: GACHA.WALK_SLOT_START,
    walk_on: [],
    season: 1,
    counts: newCounts(),
    arcade: newArcade(),
    basket: newBasket(),
    life: newLife(),
    boosts: newBoosts(),
    quest: newQuest(),
    table: TABLE_VERSION,
    rent: newRent(),
    prestige: newPrestige(),
  }
}

export function newPrestige(): Prestige {
  return { n: 0 }
}

/** 농장의 프레스티지 회차 (없거나 이상하면 0, 파이썬 prestige_n) */
export function prestigeN(farm: unknown): number {
  const p = isDict(farm) ? dget(farm, 'prestige') : undefined
  const n = isDict(p) ? dget(p, 'n') : undefined
  return typeof n === 'number' && Number.isInteger(n) && n >= 0 && n <= FARM.PRESTIGE_N_MAX ? n : 0
}

export function newBoosts(): Boosts {
  return {}
}

export function newRent(): Rent {
  return { skin: {}, effect: {} }
}

/** 농장 'rent' 가 없거나 모양이 이상하면 빈 것으로 채웁니다 (파이썬 fit_rent). farm 을 그 자리에서 고치고 rent 를 돌려줍니다 */
export function fitRent(farm: { rent?: unknown }): Rent {
  if (!isDict(farm.rent)) farm.rent = newRent()
  const r = farm.rent as Dict
  for (const k of RENT_KINDS) if (!isDict(dget(r, k))) r[k] = {}
  return r as unknown as Rent
}

/** 기간제 id 의 끝나는 시각 (정수 초) 또는 null (파이썬 rent_until) */
export function rentUntil(farm: unknown, kind: RentKind, id: unknown): number | null {
  const r = isDict(farm) ? dget(farm, 'rent') : undefined
  const m = isDict(r) ? dget(r, kind) : undefined
  const v = isDict(m) && typeof id === 'string' ? dget(m, id) : undefined
  return typeof v === 'number' && Number.isInteger(v) ? v : null
}

/** 기간제 id 가 지금(now, 서버 시각 추정값 epoch 초) 기간 중인지. now 가 null 이면 false (파이썬 rent_active) */
export function rentActive(farm: unknown, kind: RentKind, id: unknown, now: number | null): boolean {
  const until = rentUntil(farm, kind, id)
  return until !== null && now !== null && until > now
}

/** 가진 스킨·효과 id 목록: 영구(목록 순서) 뒤에 지금 기간 중인 기간제(칸 순서). now 가 null 이면 영구만 (파이썬 owned_looks) */
export function ownedLooks(farm: Farm, kind: RentKind, now: number | null = null): string[] {
  const out = [...((farm[RENT_LIST[kind]] as string[] | undefined) ?? [])]
  const r = now !== null && isDict(farm.rent) ? dget(farm.rent as unknown as Dict, kind) : undefined
  if (isDict(r)) for (const i of Object.keys(r)) if (!out.includes(i) && rentActive(farm, kind, i, now)) out.push(i)
  return out
}

/** 화면에 입힐 스킨 id: 고른 스킨을 영구로 가졌거나 지금 기간 중이면 그것, 아니면 기본 스킨 (파이썬 look_skin) */
export function lookSkin(farm: Farm, now: number | null = null): string {
  const s = farm.skin
  if ((farm.skins ?? []).includes(s) || rentActive(farm, 'skin', s, now)) return s
  return DEFAULTS.DEFAULT_SKIN
}

/** 농장 'boosts' 가 없거나 객체가 아니면 빈 것으로 채웁니다 (파이썬 fit_boosts). farm 을 그 자리에서 고치고 boosts 를 돌려줍니다 */
export function fitBoosts(farm: { boosts?: unknown }): Boosts {
  if (!isDict(farm.boosts)) farm.boosts = newBoosts()
  return farm.boosts as Boosts
}

/** 'boosts' 의 끝나는 시각: 0 이상 BOOST_UNTIL_MAX 이하의 유한한 수면 아래로 내린 정수 초, 아니면 null (파이썬 boost_until) */
export function boostUntil(v: unknown): number | null {
  if (typeof v !== 'number' || !Number.isFinite(v) || v < 0 || v > BOOST_UNTIL_MAX) return null
  return Math.floor(v)
}

/** 농장에 'dev' 표시(kind: "debug" / "edited")를 남깁니다. 이미 같거나 더 강한 표시가 있으면 그대로 둡니다
 * (예: "edited" 를 "debug" 로 낮추지 않음). 표시가 바뀌었으면 true. (웹은 부르지 않음: 있는 표시를 지키는 데만 씀) */
export function markDev(farm: Farm, kind: DevMark): boolean {
  if (!DEV_MARKS.includes(kind)) throw new Error(`모르는 표시: ${String(kind)}`)
  const cur = farm.dev
  if (cur !== undefined && DEV_MARKS.includes(cur) && DEV_MARKS.indexOf(cur) >= DEV_MARKS.indexOf(kind)) return false
  farm.dev = kind
  return true
}

// ---------- 작물 표 ----------

/** 농장 작물 중 지금 표에 있는 것만 (보이고 자라는 작물). 표에 없는 작물은 기록에만 남아 있음 */
export function knownCrops(farm: { crops: CropState[] }, crops: readonly CropLike[] = CROPS): CropState[] {
  const names = new Set(crops.map((c) => c.name))
  return farm.crops.filter((st) => names.has(st.id))
}

/** 표가 바뀐 뒤(서버 콘텐츠) 작물 레벨을 표의 최고 레벨 안으로 맞춥니다. 바꾼 게 있으면 true */
export function fitCrops(farm: { crops: CropState[] }, crops: readonly CropLike[] = CROPS): boolean {
  const byName = new Map(crops.map((c) => [c.name, c]))
  let changed = false
  for (const st of farm.crops) {
    const row = byName.get(st.id)
    if (!row) continue
    const top = row.levels.length
    if (st.level > top) {
      st.level = top
      changed = true
    }
  }
  return changed
}

// ---------- 레벨디자인 표 (이슈 #153) ----------

/** 예전 표(v1)로 작물 name 을 사서 level 까지 올리는 데 쓴 코인 (구입가 + 2~level 레벨 비용 합). 예전 표에 없는 작물이면 null.
 * level 은 1 ~ 예전 표의 최고 레벨로 맞춰 셉니다 (파이썬 legacy_v1.refund_of) */
export function refundOf(name: string, level: number): number | null {
  const c = LEGACY_BY_NAME.get(name)
  if (!c) return null
  const lv = Math.max(1, Math.min(Math.trunc(level), c.levels.length))
  let sum = c.price
  for (let i = 1; i < lv; i++) sum += c.levels[i][1]
  return sum
}

/** 농장의 레벨디자인 표 판 번호 (없거나 이상하면 1: 표시가 생기기 전 기록은 v1 표) */
export function tableOf(farm: unknown): number {
  const v = isDict(farm) ? dget(farm, 'table') : undefined
  if (typeof v !== 'number' || !Number.isInteger(v) || v < 1) return 1
  return v
}

/** 예전 레벨디자인 표 기록을 지금 표(v3)로 한 번 옮깁니다 (파이썬 core/farm.py 의 fit_table 그대로). farm 을 그 자리에서 고칩니다.
 * v1 표 기록(table 표시 없음): 새 표로 센 플레이어 레벨이 새 해금 레벨보다 낮은 작물(예전 표에도 있던 것만, 처음부터 주는 작물은 빼고)을
 * 회수하고 예전 구입가 + 그 레벨까지 올리는 데 쓴 예전 비용을 코인으로 돌려줍니다 (life.coins 에는 더하지 않음).
 * v2 표 기록(table 2): 회수·환불 없음 (v3 게시와 함께 관리자 전체 초기화, 이슈 #216).
 * v1·v2 모두 남은 작물의 레벨을 지금 표(앱에 든 표)의 만렙 안으로 내립니다 (v2 50 -> v3 20). 지금 표에 없는 작물은 그대로.
 * 바구니·바구니 칸·자동 수확·예전 표에 없는 작물은 그대로. 옮겼으면 결과, 이미 옮긴 기록이면 null */
export function fitTable(farm: { crops?: unknown; exp?: unknown; coins?: unknown; table?: unknown }): TableMoved | null {
  const old = tableOf(farm)
  if (old >= TABLE_VERSION) return null
  const exp = typeof farm.exp === 'number' && Number.isFinite(farm.exp) ? farm.exp : 0
  const level = levelOf(exp)
  const crops = Array.isArray(farm.crops) ? (farm.crops as unknown[]) : []
  const keep: unknown[] = []
  const taken: string[] = []
  let refund = 0
  for (const st of crops) {
    const name = isDict(st) ? dget(st, 'id') : undefined
    const row = typeof name === 'string' ? TABLE_CROPS.get(name) : undefined
    const raw = row !== undefined ? dget(st as Dict, 'level', 1) : 1
    const lv = typeof raw === 'number' && Number.isInteger(raw) ? raw : 1
    if (
      old < 2 &&
      row !== undefined &&
      LEGACY_BY_NAME.has(name as string) &&
      !(row.price === 0 && row.unlock <= 1) &&
      level < row.unlock
    ) {
      refund += refundOf(name as string, lv) ?? 0
      taken.push(name as string)
      continue
    }
    if (row !== undefined && lv > row.levels.length) (st as Dict).level = row.levels.length // 지금 표의 만렙 안으로 (v2 50 -> v3 20)
    keep.push(st)
  }
  if (taken.length) {
    farm.crops = keep
    farm.coins = (typeof farm.coins === 'number' ? farm.coins : 0) + refund
  }
  farm.table = TABLE_VERSION
  return { crops: taken, coins: refund }
}

// ---------- 평생 횟수, 오락실 ----------

/** 농장 'counts' 를 맞춥니다: 없거나 모양이 이상하면 0으로 만들고, keys 는 총 키 입력 횟수(total) 이상으로.
 * (이 항목이 생기기 전 기록은 지금 total 부터 시작합니다.) farm 을 그 자리에서 고치고 counts 를 돌려줍니다. */
export function fitCounts(farm: { counts?: unknown }, total: number): Counts {
  let c = farm.counts
  if (!isDict(c)) {
    c = farm.counts = newCounts()
  }
  const counts = c as unknown as Dict
  for (const k of COUNT_KEYS) {
    const v = counts[k]
    if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) counts[k] = 0
  }
  const t = Number.isFinite(total) ? Math.max(0, Math.trunc(total)) : 0
  counts.keys = Math.max(counts.keys as number, t)
  return counts as unknown as Counts
}

/** 농장 'arcade' 가 없거나 dict 가 아니면 기본값으로 채웁니다 (손으로 만든 농장·예전 기록이 문제를 내지 않게).
 * farm 을 그 자리에서 고치고 arcade 를 돌려줍니다. 안의 값은 cleanFarm 이 이미 정리했다고 보고 건드리지 않습니다. */
export function fitArcade(farm: { arcade?: unknown }): Arcade {
  let a = farm.arcade
  if (!isDict(a)) {
    a = farm.arcade = newArcade()
  }
  const arcade = a as Dict
  const dflt = newArcade() as unknown as Dict
  for (const k of Object.keys(dflt)) if (!Object.hasOwn(arcade, k)) arcade[k] = dflt[k]
  return arcade as unknown as Arcade
}

/** 농장 'basket' 이 없거나 모양이 이상하면 기본값으로 채웁니다 (손으로 만든 농장·예전 기록이 문제를 내지 않게).
 * farm 을 그 자리에서 고치고 basket 을 돌려줍니다. 안의 값은 cleanFarm 이 이미 정리했다고 보고 건드리지 않습니다 (파이썬 fit_basket). */
export function fitBasket(farm: { basket?: unknown }): Basket {
  let b = farm.basket
  if (!isDict(b)) {
    b = farm.basket = newBasket()
  }
  const basket = b as Dict
  if (typeof basket.cap !== 'number' || !Number.isInteger(basket.cap)) basket.cap = BASKET.BASKET_START
  if (!isDict(basket.crops)) basket.crops = {}
  return basket as unknown as Basket
}

/** 농장 'life' 를 맞춥니다: 없거나 모양이 이상하면 기본값으로 채우고, 동물은 늘 지금 가진 수 이상으로
 * (이 항목이 생기기 전 기록은 지금 가진 수부터 셉니다). farm 을 그 자리에서 고치고 life 를 돌려줍니다.
 * 안의 값은 cleanFarm 이 이미 정리했다고 보고 모양만 봅니다 (파이썬 fit_life). */
export function fitLife(farm: { life?: unknown; animals?: unknown }): Life {
  let l = farm.life
  if (!isDict(l)) {
    l = farm.life = newLife()
  }
  const life = l as Dict
  for (const k of LIFE_MAPS) if (!isDict(dget(life, k))) life[k] = {}
  for (const k of LIFE_SUMS) {
    const v = dget(life, k)
    if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) life[k] = 0
  }
  const got = life.animals as Record<string, unknown>
  const owned = farm.animals
  if (isDict(owned)) {
    for (const [aid, n] of Object.entries(owned)) {
      if (typeof n !== 'number' || !Number.isInteger(n) || n <= 0) continue
      const have = Object.hasOwn(got, aid) ? got[aid] : undefined
      if (typeof have !== 'number' || !Number.isInteger(have) || have < n) setOwn(got, aid, n)
    }
  }
  return life as unknown as Life
}

/** 농장 'quest' 를 맞춥니다: 없거나 모양이 이상하면 기본값으로 채우고, 평생 표시(seen)를 지금 농장에서 채웁니다
 * (자동 수확이 켜져 있으면 'auto', 바구니가 꽉 차 있으면 'basket_full'). keys0 가 counts.keys 보다 크면 counts.keys 로 내립니다.
 * farm 을 그 자리에서 고치고 quest 를 돌려줍니다. 안의 값은 cleanFarm 이 이미 정리했다고 보고 모양만 봅니다 (파이썬 fit_quest). */
export function fitQuest(farm: { quest?: unknown; auto?: unknown; basket?: unknown; counts?: unknown }): Quest {
  let raw = farm.quest
  if (!isDict(raw)) {
    raw = farm.quest = newQuest()
  }
  const q = raw as Dict
  if (typeof q.day !== 'string') q.day = ''
  if (typeof q.keys0 !== 'number' || !Number.isInteger(q.keys0) || q.keys0 < 0) q.keys0 = 0
  if (!isDict(q.n)) q.n = {}
  if (!Array.isArray(q.seen)) q.seen = []
  const seen = q.seen as string[]
  if (farm.auto === true && !seen.includes('auto')) seen.push('auto')
  const b = farm.basket
  if (isDict(b) && isDict(b.crops) && typeof b.cap === 'number' && Number.isInteger(b.cap) && !seen.includes('basket_full')) {
    let used = 0
    for (const e of Object.values(b.crops)) {
      if (isDict(e) && isDict(e.n)) for (const k of Object.values(e.n)) used += k as number
    }
    if (used >= b.cap) seen.push('basket_full')
  }
  const c = farm.counts
  const keys = isDict(c) ? c.keys : undefined
  if (typeof keys === 'number' && Number.isInteger(keys) && (q.keys0 as number) > keys) q.keys0 = keys
  return q as unknown as Quest
}

// ---------- 시즌 ----------

/** 농장의 시즌 번호 (없거나 이상하면 1) */
export function seasonOf(farm: unknown): number {
  const v = isDict(farm) ? dget(farm, 'season', 1) : 1
  if (typeof v !== 'number' || !Number.isInteger(v) || v < 1) return 1
  return v
}

/** 새 시즌 season 의 농장 (새 객체, farm 은 그대로): 성장(코인·작물·자동 수확·경험치·바구니 내용과 칸)만 처음으로 돌리고
 * 동물·동물 칸·켜 둔 동물·스킨·글꼴·효과·보석·'dev' 표시·평생 횟수(counts)·오락실 보석 셈(arcade)·평생 누적(life)·
 * 퀘스트 진행도(quest)는 남깁니다.
 * 총 횟수는 부른 쪽이 0으로 합니다.
 * reward 면 프레스티지(이슈 #191): 초기화 직전 경험치로 센 보상(prestige.ts)을 새 농장의 코인·보석과 평생 누적(life.coins·life.gems, 상한까지)에
 * 더하고, 회차(prestige.n)를 1 올리고 last 에 {새 시즌, 초기화 직전 레벨, 코인, 보석}을 적습니다. 보상이 0 이어도 회차는 오릅니다.
 * reward=false 는 '초기화해도 잃는 것이 없는지' 비교할 때만 씁니다 (syncRules.ts). 파이썬 season_reset 과 같음. */
export function seasonReset(farm: Farm, season: number, crops: readonly CropLike[] = CROPS, reward = true): Farm {
  if (!Number.isFinite(season)) throw new RangeError(`시즌 번호가 숫자가 아니에요: ${season}`)
  const out = newFarm(crops) as unknown as Dict
  const src = farm as unknown as Dict
  for (const k of SEASON_KEEP) if (Object.hasOwn(src, k)) out[k] = structuredClone(src[k])
  out.season = Math.max(1, Math.trunc(season))
  if (reward) {
    const e = dget(src, 'exp', 0)
    const exp = typeof e === 'number' && Number.isFinite(e) && e >= 0 ? e : 0
    const [, coins, gems] = prestigeReward(exp)
    out.coins = Math.min(COIN_MAX, (out.coins as number) + coins)
    const g = out.gems
    out.gems = (typeof g === 'number' && Number.isInteger(g) && g > 0 ? g : 0) + gems
    if (!isDict(out.life)) out.life = newLife()
    const life = out.life as Dict
    for (const [k, add] of [['coins', coins], ['gems', gems]] as [string, number][]) {
      // 평생 얻은 코인·보석 (다른 칸은 그대로: 맞추는 것은 Game 의 fitLife)
      const v = dget(life, k)
      life[k] = Math.min(LIFE_MAX[k], (typeof v === 'number' && Number.isInteger(v) && v >= 0 ? v : 0) + add)
    }
    out.prestige = {
      n: Math.min(FARM.PRESTIGE_N_MAX, prestigeN(src) + 1),
      last: { season: out.season as number, level: levelOf(exp), coins, gems },
    }
  }
  return out as unknown as Farm
}

// ---------- 정리 (저장 파일 읽기) ----------

/** id 목록 (스킨·글꼴·효과): first(기본으로 가진 것)로 시작해 한 번씩. 글자가 아닌 항목은 problems 에.
 * 표에 없는 id 도 콘텐츠 id 모양(영문 소문자·숫자·밑줄)이면 남깁니다 (서버 콘텐츠를 아직 받지 않았어도 산 것이 사라지지 않게).
 * 그 모양도 아니면 조용히 뺍니다. (파이썬의 '표에 있는 id' 는 모두 id 모양이라 따로 보지 않음) */
function readIds(d: Dict, key: string, first: string[], problems: string[]): string[] {
  const out = [...first]
  readList(d, key, problems).forEach((v, i) => {
    if (typeof v !== 'string') problems.push(`${key}[${i}]`)
    else if (ID_RE.test(v) && !out.includes(v)) out.push(v)
  })
  return out
}

/** 파이썬 str.strip(): 앞뒤 빈칸 떼기 */
export function pyStrip(s: string): string {
  return s.replace(STRIP_RE, '')
}

/** 파이썬 not name.strip() (빈칸뿐인 글자) */
function isBlank(s: string): boolean {
  return BLANK_RE.test(s)
}

/** 작물 목록. 이상한 작물 하나는 그 작물만 빼고, 빠진 기본 작물은 뒤에 채웁니다.
 * 표에 없는 작물(서버 작물을 아직 받지 않음, 숨김 등)도 지우지 않고 그대로 남깁니다 (레벨은 표가 없어 위를 자르지 않음). */
function readCrops(d: Dict, problems: string[], table: readonly CropLike[]): CropState[] {
  const byName = new Map(table.map((c) => [c.name, c]))
  const out: CropState[] = []
  const seen = new Set<string>()
  readList(d, 'crops', problems).forEach((st, i) => {
    if (!isDict(st)) {
      problems.push(`crops[${i}]`)
      return
    }
    const name = dget(st, 'id')
    if (typeof name !== 'string' || isBlank(name) || [...name].length > UNKNOWN_CROP_NAME || seen.has(name)) return
    seen.add(name)
    const row = byName.get(name)
    const top = row ? row.levels.length : UNKNOWN_LEVEL_TOP
    const stage = Math.min(3, readCount(dget(st, 'stage', 0), 0, problems, `crops[${i}].stage`))
    const progress = readFloat(dget(st, 'progress', 0), 0.0, problems, `crops[${i}].progress`)
    out.push({
      id: name,
      level: Math.max(1, Math.min(top, readCount(dget(st, 'level', 1), 1, problems, `crops[${i}].level`))),
      stage,
      progress: stage >= 3 ? 0.0 : progress,
    })
  })
  for (const name of starterNames(table)) if (!seen.has(name)) out.push(newCrop(name))
  return out
}

/** 가진 동물 {id: 마릿수}. 목록에서 빠진 id도 기록은 지우지 않음. 마릿수가 이상한 동물만 뺌. */
function readAnimals(d: Dict, problems: string[]): Record<string, number> {
  const raw = dget(d, 'animals', {})
  if (!isDict(raw)) {
    problems.push('animals')
    return {}
  }
  const animals: Record<string, number> = {}
  for (const [k, v] of Object.entries(raw)) {
    const n = readCount(v, 0, problems, `animals.${k}`)
    if (n >= 1) setOwn(animals, k, n)
  }
  return animals
}

/** 켜 둔 동물 (가진 것만, 칸 수까지) */
function readOn(d: Dict, key: string, animals: Record<string, number>, slots: number, problems: string[]): string[] {
  const on: string[] = []
  for (const k of readList(d, key, problems)) {
    if (typeof k === 'string' && Object.hasOwn(animals, k) && !on.includes(k) && on.length < slots) on.push(k)
  }
  return on
}

/** 평생 횟수 {"keys", "clicks"}. 없으면(예전 저장 파일) 0. dict 가 아니면 0으로 하고 problems 에 'counts'.
 * 칸마다 0 이상 COUNT_MAX 이하의 정수만 (참/거짓, 소수, 글자, 음수, 너무 큰 값은 그 칸만 0, problems 에 'counts.<칸>').
 * 모르는 칸은 조용히 뺍니다. keys >= total 은 total 을 아는 쪽(Game, 저장 파일 읽기)이 fitCounts 로 맞춥니다. */
function readCounts(d: Dict, problems: string[]): Counts {
  const raw = dget(d, 'counts')
  const out = newCounts()
  if (raw === undefined || raw === null) return out
  if (!isDict(raw)) {
    problems.push('counts')
    return out
  }
  for (const k of COUNT_KEYS) {
    const v = dget(raw, k, 0)
    if (typeof v !== 'number' || !Number.isInteger(v) || v < 0 || v > COUNT_MAX) {
      problems.push(`counts.${k}`)
      continue
    }
    out[k] = v + 0
  }
  return out
}

/** 오락실 {"day", "gems", "claimed", "by_game"}. 없으면(예전 저장 파일) 기본값. 이상하면 그 칸만 기본값으로 하고 problems 에 'arcade'
 * (한 번만). day 는 'YYYY-MM-DD' 모양이거나 "", gems 는 0 이상 ARCADE_GEMS_MAX 이하의 정수, claimed 는 0 이상의 정수 목록
 * (이상한 항목은 빼고, 같은 번호는 한 번만, 뒤에서 CLAIMED_KEEP 개). 모르는 칸은 조용히 뺍니다.
 * by_game 은 게임 id 모양의 키와 0 이상 ARCADE_GEMS_MAX 이하의 정수 값만 남기고(아닌 칸만 빼고 문제), gems 보다 큰 값은 gems 로 줄입니다
 * (조용히). by_game 이 아예 없으면(예전 저장 파일) 2.9.0 전 유일한 게임이던 word_rain 이 gems 만큼 번 것으로 채웁니다
 * (문제로 적지 않음). dict 가 아니게 망가졌을 때도 같게 채우되 문제로 적습니다 (파이썬 _read_arcade 그대로).
 * 웹은 오락실이 없지만, 이 칸을 지우면 웹이 올린 기록이 PC 의 게임별 셈을 지우므로 똑같이 정리해 남깁니다. */
function readArcade(d: Dict, problems: string[]): Arcade {
  const raw = dget(d, 'arcade')
  const out = newArcade()
  if (raw === undefined || raw === null) return out
  if (!isDict(raw)) {
    problems.push('arcade')
    return out
  }
  let bad = false
  const day = dget(raw, 'day', '')
  if (typeof day === 'string' && (day === '' || ARCADE_DAY_RE.test(day))) out.day = day
  else bad = true
  const gems = dget(raw, 'gems', 0)
  if (typeof gems !== 'number' || !Number.isInteger(gems) || gems < 0 || gems > ARCADE.ARCADE_GEMS_MAX) bad = true
  else out.gems = gems + 0
  let claimed = dget(raw, 'claimed', [])
  if (!Array.isArray(claimed)) {
    bad = true
    claimed = []
  }
  for (const v of claimed as unknown[]) {
    if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) bad = true
    else if (!out.claimed.includes(v)) out.claimed.push(v + 0)
  }
  out.claimed = out.claimed.slice(-ARCADE.CLAIMED_KEEP)
  if (!Object.hasOwn(raw, 'by_game')) {
    out.by_game = fillByGame(out.gems)
  } else if (!isDict(raw.by_game)) {
    bad = true // 망가진 by_game 도 없는 것처럼 채움
    out.by_game = fillByGame(out.gems)
  } else {
    for (const [gid, v] of Object.entries(raw.by_game)) {
      if (!ARCADE_GAME_RE.test(gid) || typeof v !== 'number' || !Number.isInteger(v) || v < 0 || v > ARCADE.ARCADE_GEMS_MAX) bad = true
      else setOwn(out.by_game, gid, Math.min(v, out.gems) + 0)
    }
  }
  if (bad) problems.push('arcade')
  return out
}

/** 파이썬 _whole: lo 이상 hi 이하의 정수 값이면 그 수, 아니면 null (참/거짓, 소수, 글자, NaN·무한대는 null) */
function whole(v: unknown, lo: number, hi: number): number | null {
  if (typeof v !== 'number' || !Number.isInteger(v) || v < lo || v > hi) return null
  return v + 0
}

/** 바구니 {"cap", "crops"}. 없으면(예전 저장 파일) 빈 바구니. dict 가 아니면 빈 바구니로 하고 problems 에 'basket'.
 * cap: BASKET_START ~ BASKET_MAX 의 BASKET_STEP 배수인 정수만 그대로. 정수가 아니거나 BASKET_START 보다 작으면 BASKET_START,
 * 더 크거나 배수가 아니면 아래로 맞춘 배수(최대 BASKET_MAX)로 하고(산 칸을 되도록 잃지 않게) 어느 쪽이든 problems 에 'basket.cap'.
 * crops: dict 가 아니면 빈 것('basket.crops'). 작물 이름은 글자, 공백만이 아님, UNKNOWN_CROP_NAME 자 이하 (아니면 빼고 'basket.crops').
 * 표에 없는 이름도 남깁니다. n 은 레벨 열쇠("1"~"999") -> 1 이상의 정수 (이상한 칸만 빼고 'basket.<이름>', 0 은 조용히 뺌).
 * n 이 dict 가 아니거나 coins 가 0 이상 COIN_MAX 이하의 정수가 아니면 그 작물을 빼고 'basket.<이름>'.
 * 담긴 수가 0인 작물과 모르는 칸은 조용히 뺍니다. 담긴 수가 cap 보다 많아도 지우지 않습니다(그동안 수확만 막힘).
 * 담긴 수 합이 BASKET_SANE_MAX 를 넘으면 망가진 기록으로 보고 내용을 비우고 'basket' (파이썬 _read_basket 그대로).
 * (JSON 의 작물 이름은 늘 글자라 '글자가 아닌 이름' 경우는 없음) */
function readBasket(d: Dict, problems: string[]): Basket {
  const raw = dget(d, 'basket')
  const out = newBasket()
  if (raw === undefined || raw === null) return out
  if (!isDict(raw)) {
    problems.push('basket')
    return out
  }
  const { BASKET_START, BASKET_STEP, BASKET_MAX, BASKET_SANE_MAX } = BASKET
  const cap = whole(dget(raw, 'cap', BASKET_START), 0, COUNT_MAX)
  if (cap === null || cap < BASKET_START) {
    problems.push('basket.cap')
  } else {
    const fixed = Math.min(BASKET_MAX, BASKET_START + Math.floor((cap - BASKET_START) / BASKET_STEP) * BASKET_STEP)
    if (fixed !== cap) problems.push('basket.cap')
    out.cap = fixed
  }
  const crops = dget(raw, 'crops', {})
  if (!isDict(crops)) {
    problems.push('basket.crops')
    return out
  }
  let total = 0
  for (const [name, e] of Object.entries(crops)) {
    if (isBlank(name) || [...name].length > UNKNOWN_CROP_NAME) {
      problems.push('basket.crops')
      continue
    }
    const bad = `basket.${name}`
    const coins = isDict(e) ? whole(dget(e, 'coins'), 0, COIN_MAX) : null
    const rawN = isDict(e) ? dget(e, 'n') : undefined
    if (coins === null || !isDict(rawN)) {
      problems.push(bad)
      continue
    }
    const n: Record<string, number> = {}
    let broken = false
    let count = 0
    for (const [lv, k] of Object.entries(rawN)) {
      const cnt = whole(k, 0, COUNT_MAX)
      // 열쇠는 많아야 세 자리라 BASKET_LEVEL_MAX(999)를 넘을 수 없음 (파이썬의 int(lv) > BASKET_LEVEL_MAX 는 늘 거짓)
      if (!BASKET_LEVEL_RE.test(lv) || cnt === null) broken = true
      else if (cnt) {
        setOwn(n, lv, cnt)
        count += cnt
      }
    }
    if (broken) problems.push(bad)
    if (count) {
      setOwn(out.crops, name, { n, coins })
      total += count
    }
  }
  if (total > BASKET_SANE_MAX) {
    problems.push('basket')
    out.crops = {}
  }
  return out
}

/** 진행 중인 부스트 {"crop": {"id", "until"}, "level": {"mult", "until"}} (둘 다 선택). 없으면(예전 저장 파일) 빈 것.
 * 객체가 아니면 빈 것으로 하고 problems 에 'boosts'. 칸마다 모양만 봅니다: crop 은 id 가 콘텐츠 id 모양, level 은 mult 가 0 보다 크고
 * BOOST_MULT_MAX 이하의 수, until 은 boostUntil. 아니면 그 칸만 빼고 'boosts.<칸>' (null 은 없는 것과 같음). 이 앱이 모르는 부스트·
 * 이미 끝난 부스트도 모양이 맞으면 남깁니다 (켤지는 Game 이 규칙 표와 시계로 봄). 모르는 칸은 조용히 뺍니다 (파이썬 _read_boosts 그대로) */
function readBoosts(d: Dict, problems: string[]): Boosts {
  const raw = dget(d, 'boosts')
  const out = newBoosts()
  if (raw === undefined || raw === null) return out
  if (!isDict(raw)) {
    problems.push('boosts')
    return out
  }
  for (const kind of BOOST_KINDS) {
    const e = dget(raw, kind)
    if (e === undefined || e === null) continue
    const until = isDict(e) ? boostUntil(dget(e, 'until')) : null
    if (kind === 'crop') {
      const id = isDict(e) ? dget(e, 'id') : null
      if (until === null || typeof id !== 'string' || !ID_RE.test(id)) problems.push('boosts.crop')
      else out.crop = { id, until }
    } else {
      const m = isDict(e) ? dget(e, 'mult') : null
      const ok = typeof m === 'number' && Number.isFinite(m) && m > 0 && m <= BOOST_MULT_MAX
      if (until === null || !ok) problems.push('boosts.level')
      else out.level = { mult: m as number, until }
    }
  }
  return out
}

/** 기간제 스킨·효과 {"skin": {id: until}, "effect": {id: until}}. 없으면(예전 저장 파일) 빈 것. 객체가 아니면 빈 것으로 하고 'rent'.
 * 종류가 객체가 아니면 그 종류만 빈 것('rent.<종류>', null 은 없는 것과 같음). id 는 콘텐츠 id 모양, until 은 boostUntil 이어야 하고
 * 아니면 그 칸만 빼고 'rent.<종류>.<id>'. 끝난 칸·모르는 id 도 남깁니다. 모르는 칸은 조용히 뺍니다 (파이썬 _read_rent 그대로) */
function readRent(d: Dict, problems: string[]): Rent {
  const raw = dget(d, 'rent')
  const out = newRent()
  if (raw === undefined || raw === null) return out
  if (!isDict(raw)) {
    problems.push('rent')
    return out
  }
  for (const kind of RENT_KINDS) {
    const m = dget(raw, kind)
    if (m === undefined || m === null) continue
    if (!isDict(m)) {
      problems.push(`rent.${kind}`)
      continue
    }
    for (const [id, v] of Object.entries(m)) {
      const until = boostUntil(v)
      if (!ID_RE.test(id) || until === null) problems.push(`rent.${kind}.${id}`)
      else setOwn(out[kind], id, until)
    }
  }
  return out
}

/** 평생 누적 {"harvest", "animals", "coins", "gems"}. 없으면(예전 저장 파일) 기본값. dict 가 아니면 기본값으로 하고 problems 에 'life'.
 * harvest·animals: dict 가 아니면 빈 것('life.<칸>'). 열쇠는 harvest 면 작물 이름 모양(공백만이 아님, UNKNOWN_CROP_NAME 자 이하),
 * animals 면 아무 글자(농장 animals 와 같음). 값은 0 이상 COUNT_MAX 이하의 정수 (이상한 열쇠·값은 그 칸만 빼고 'life.<칸>.<열쇠>',
 * 0 은 조용히 뺌). 표에 없는 작물 이름·동물 id 도 남깁니다. coins·gems: 0 이상 LIFE_MAX(coins 는 COIN_MAX, gems 는 COUNT_MAX) 이하의 정수만 (아니면 0, 'life.<칸>').
 * 모르는 칸은 조용히 뺍니다. 동물이 지금 가진 수 이상인지는 fitLife 가 맞춥니다 (파이썬 _read_life 그대로). */
function readLife(d: Dict, problems: string[]): Life {
  const raw = dget(d, 'life')
  const out = newLife()
  if (raw === undefined || raw === null) return out
  if (!isDict(raw)) {
    problems.push('life')
    return out
  }
  for (const k of LIFE_MAPS) {
    const m = dget(raw, k, {})
    if (!isDict(m)) {
      problems.push(`life.${k}`)
      continue
    }
    for (const [key, v] of Object.entries(m)) {
      const n = whole(v, 0, COUNT_MAX)
      const ok = k === 'animals' || (!isBlank(key) && [...key].length <= UNKNOWN_CROP_NAME)
      if (!ok || n === null) problems.push(`life.${k}.${key}`)
      else if (n) setOwn(out[k], key, n)
    }
  }
  for (const k of LIFE_SUMS) {
    const n = whole(dget(raw, k, 0), 0, LIFE_MAX[k])
    if (n === null) problems.push(`life.${k}`)
    else out[k] = n
  }
  return out
}

/** 퀘스트 진행도 {"day", "keys0", "n", "seen"}. 없으면(예전 저장 파일) 기본값. dict 가 아니면 기본값으로 하고 problems 에 'quest'.
 * day: 'YYYY-MM-DD' 모양이거나 "" (아니면 "", 'quest.day'). keys0: 0 이상 COUNT_MAX 이하의 정수 (아니면 0, 'quest.keys0').
 * n: dict 가 아니면 빈 것('quest.n'). 칸 이름은 이름 모양, 값은 0 이상 COUNT_MAX 이하의 정수 (이상한 칸만 빼고 'quest.n', 0 은 조용히 뺌).
 * seen: 목록이 아니면 빈 것('quest.seen'). 값은 이름 모양의 글자, 같은 값은 한 번만, SEEN_MAX 개까지 (아닌 값은 빼고 'quest.seen').
 * 모르는 칸은 조용히 뺍니다 (파이썬 _read_quest 그대로). */
function readQuest(d: Dict, problems: string[]): Quest {
  const raw = dget(d, 'quest')
  const out = newQuest()
  if (raw === undefined || raw === null) return out
  if (!isDict(raw)) {
    problems.push('quest')
    return out
  }
  const day = dget(raw, 'day', '')
  if (typeof day === 'string' && (day === '' || ARCADE_DAY_RE.test(day))) out.day = day
  else problems.push('quest.day')
  const keys0 = whole(dget(raw, 'keys0', 0), 0, COUNT_MAX)
  if (keys0 === null) problems.push('quest.keys0')
  else out.keys0 = keys0
  const n = dget(raw, 'n', {})
  if (!isDict(n)) {
    problems.push('quest.n')
  } else {
    let bad = false
    for (const [k, v] of Object.entries(n)) {
      const cnt = whole(v, 0, COUNT_MAX)
      if (!QUEST_NAME_RE.test(k) || cnt === null) bad = true
      else if (cnt) setOwn(out.n, k, cnt)
    }
    if (bad) problems.push('quest.n')
  }
  const seen = dget(raw, 'seen', [])
  if (!Array.isArray(seen)) {
    problems.push('quest.seen')
  } else {
    let bad = false
    for (const v of seen as unknown[]) {
      if (typeof v !== 'string' || !QUEST_NAME_RE.test(v) || out.seen.length >= FARM.SEEN_MAX) bad = true
      else if (!out.seen.includes(v)) out.seen.push(v)
    }
    if (bad) problems.push('quest.seen')
  }
  return out
}

/** 프레스티지 {"n", "last"}. 없으면(예전 저장 파일) 기본값 {"n": 0}. 객체가 아니면 기본값으로 하고 'prestige'.
 * n: 0 이상 PRESTIGE_N_MAX 이하의 정수 (아니면 0, 'prestige.n'). last(선택, null 은 없는 것과 같음): 객체이고 칸마다
 * season 1 이상 PRESTIGE_SEASON_MAX, level 0 이상 PRESTIGE_LEVEL_MAX, coins 0 이상 COIN_MAX, gems 0 이상 COUNT_MAX 의 정수여야 하고
 * 아니면 last 를 빼고 'prestige.last'. 모르는 칸은 조용히 뺍니다 (파이썬 _read_prestige 그대로) */
function readPrestige(d: Dict, problems: string[]): Prestige {
  const raw = dget(d, 'prestige')
  const out = newPrestige()
  if (raw === undefined || raw === null) return out
  if (!isDict(raw)) {
    problems.push('prestige')
    return out
  }
  const n = whole(dget(raw, 'n', 0), 0, FARM.PRESTIGE_N_MAX)
  if (n === null) problems.push('prestige.n')
  else out.n = n
  const last = dget(raw, 'last')
  if (last !== undefined && last !== null) {
    const limits: Record<string, [number, number]> = {
      season: [1, FARM.PRESTIGE_SEASON_MAX],
      level: [0, FARM.PRESTIGE_LEVEL_MAX],
      coins: [0, COIN_MAX],
      gems: [0, COUNT_MAX],
    }
    const got = isDict(last) ? FARM.PRESTIGE_LAST_KEYS.map((k) => whole(dget(last, k), ...limits[k])) : null
    if (got === null || got.some((v) => v === null)) problems.push('prestige.last')
    else out.last = { season: got[0] as number, level: got[1] as number, coins: got[2] as number, gems: got[3] as number }
  }
  return out
}

/** cleanFarm 과 같지만 (정리한 농장, 기본값으로 바꾼 항목 이름 목록)을 돌려줍니다.
 * 항목마다 따로 확인하므로, 이상한 값은 그 항목(또는 그 작물·동물 하나)만 기본값이 되고 나머지는 그대로 남습니다.
 * crops 는 지금 쓰는 작물 표 (서버 작물과 합친 것). 안 주면 앱에 들어 있는 기본 표. */
export function cleanFarmReport(d: unknown, crops: readonly CropLike[] = CROPS): { farm: Farm; problems: string[] } {
  const problems: string[] = []
  if (!isDict(d)) return { farm: newFarm(crops), problems: ['farm'] }
  // 항목을 읽는 차례는 파이썬 clean_farm_report 와 같아야 문제 이름 목록도 같음
  const cropList = readCrops(d, problems, crops)
  const skins = readIds(d, 'skins', [DEFAULTS.DEFAULT_SKIN], problems)
  const fonts = readIds(d, 'fonts', [DEFAULTS.DEFAULT_FONT], problems) // 예전 저장 파일에는 글꼴 항목이 없어도 됨
  const wantFont = dget(d, 'font')
  const font = typeof wantFont === 'string' && fonts.includes(wantFont) ? wantFont : DEFAULTS.DEFAULT_FONT
  const effects = readIds(d, 'effects', [], problems) // 산 효과 (예전 저장 파일에는 없어도 됨)
  const rent = readRent(d, problems) // 기간제 스킨·효과 (예전 저장 파일에는 없음: 빈 것)
  for (const k of RENT_KINDS) {
    const perm = k === 'skin' ? skins : effects
    for (const i of Object.keys(rent[k])) if (perm.includes(i)) delete rent[k][i] // 영구로 가진 것은 기간제 칸이 필요 없음
  }
  const wantSkin = dget(d, 'skin')
  // 고른 스킨은 영구로 가졌거나 기간제 칸에 있으면 남김 (기간이 끝났어도: 화면은 lookSkin 이 기본 스킨으로)
  const skin =
    typeof wantSkin === 'string' && (skins.includes(wantSkin) || Object.hasOwn(rent.skin, wantSkin))
      ? wantSkin
      : DEFAULTS.DEFAULT_SKIN
  const animals = readAnimals(d, problems)
  const slots = Math.max(
    GACHA.SLOT_START,
    Math.min(GACHA.SLOT_MAX, readCount(dget(d, 'animal_slots', GACHA.SLOT_START), GACHA.SLOT_START, problems, 'animal_slots')),
  )
  const wslots = Math.max(
    GACHA.WALK_SLOT_START,
    Math.min(
      GACHA.WALK_SLOT_MAX,
      readCount(dget(d, 'walk_slots', GACHA.WALK_SLOT_START), GACHA.WALK_SLOT_START, problems, 'walk_slots'),
    ),
  )
  let auto = dget(d, 'auto', false)
  if (typeof auto !== 'boolean' && !(typeof auto === 'number' && Number.isInteger(auto))) {
    problems.push('auto')
    auto = false
  }
  const farm: Farm = {
    coins: readCount(dget(d, 'coins', 0), 0, problems, 'coins'),
    crops: cropList,
    auto: Boolean(auto),
    skins,
    skin,
    effects,
    fonts,
    font,
    gems: readCount(dget(d, 'gems', 0), 0, problems, 'gems'), // 보석 (희귀 재료)
    exp: readCount(dget(d, 'exp', 0), 0, problems, 'exp'), // 레벨 경험치 (레벨 부스터 때문에 총 타자 수와 따로)
    animals,
    animal_slots: slots,
    animal_on: readOn(d, 'animal_on', animals, slots, problems), // 화면에 나올 동물
    walk_slots: wslots,
    walk_on: readOn(d, 'walk_on', animals, wslots, problems), // 작업표시줄 위를 걸을 동물
    season: 1,
    counts: newCounts(),
    arcade: newArcade(),
    basket: newBasket(),
    life: newLife(),
    boosts: newBoosts(),
    quest: newQuest(),
    rent,
    prestige: newPrestige(),
  }
  farm.season = Math.max(1, readCount(dget(d, 'season', 1), 1, problems, 'season')) // 시즌 번호 (예전 저장 파일에는 없음: 1)
  farm.counts = readCounts(d, problems) // 평생 센 키 입력·클릭 (예전 저장 파일에는 없음: 0)
  farm.arcade = readArcade(d, problems) // 오락실 보석 셈 (예전 저장 파일에는 없음: 기본값)
  farm.basket = readBasket(d, problems) // 바구니 (예전 저장 파일에는 없음: 빈 바구니)
  farm.life = readLife(d, problems) // 평생 누적 (예전 저장 파일에는 없음: 0. 동물은 fitLife 가 가진 수부터)
  farm.boosts = readBoosts(d, problems) // 진행 중인 부스트 (예전 저장 파일에는 없음: 빈 것)
  farm.quest = readQuest(d, problems) // 퀘스트 진행도 (예전 저장 파일에는 없음: 기본값. seen 은 fitQuest 가 채움)
  farm.prestige = readPrestige(d, problems) // 프레스티지 회차·마지막 보상 (이슈 #191, 예전 저장 파일에는 없음: n 0)
  if (Object.hasOwn(d, 'table')) {
    // 레벨디자인 표 판 번호. 없으면(예전 기록) 그대로 없게 둠: fitTable 이 옮김. 이상한 값은 없는 것으로
    const t = whole(d.table, 1, FARM.TABLE_MAX)
    if (t === null) problems.push('table')
    else farm.table = t
  }
  const dev = dget(d, 'dev')
  if (typeof dev === 'string' && DEV_MARKS.includes(dev)) farm.dev = dev as DevMark // 모르는 값은 조용히 뺌 (문제 목록에 넣지 않음)
  return { farm, problems }
}

/** 저장된 농장 데이터를 읽되, 설정표가 바뀌어도 깨지지 않게 정리합니다.
 * strict=true(기록 불러오기)면 값이 이상한 항목이 하나라도 있을 때 조용히 고치지 않고 오류(항목 이름들)를 냅니다.
 * 지금 표에 없는 작물·스킨 등(서버 콘텐츠, 다른 버전)은 문제로 보지 않고 그대로 남깁니다. */
export function cleanFarm(d: unknown, strict = false, crops: readonly CropLike[] = CROPS): Farm {
  const { farm, problems } = cleanFarmReport(d, crops)
  if (strict && problems.length) throw new Error(problems.join(', '))
  return farm
}
