// 게임 상태와 규칙 (Game). 파이썬 core/game.py 의 Game 을 그대로 옮긴 것이라 같은 입력은 같은 결과가 나와야 합니다
// (파이썬 scripts/web_golden.py 가 만든 정답 파일 test/golden/*.json 으로 점검: test/game.golden.test.ts).
// 화면(DOM)을 전혀 모르므로 화면 없이 테스트할 수 있습니다. 숫자는 파이썬에서 뽑은 game-data.json 에서만 읽습니다 (data.ts).
//
// - 시계는 셋입니다 (테스트 때 가짜 시계를 넣을 수 있음).
//   mono(): 단조 시계(초). 부스트가 끝나는 때처럼 "얼마나 지났나"를 재는 데만 씁니다.
//   clock(): 벽시계(초). 화면에 보이는 시각 비교(마지막 키 입력 시각 lastPress, boostInfo 의 끝나는 시각)에만 씁니다.
//   wall(): 부스트가 끝나는 시각을 농장에 적는 벽시계 (생략하면 clock). 앱은 서버 시각 추정값(net/clock.ts)을 넣습니다.
//   시계를 하나만 넣으면 모두 그 시계를 씁니다.
// - 부스트 (농장 boosts, 이슈 #179): 진행 중에는 mono 기준(until)으로 재고, 끝나는 벽시계 시각(at, 정수 초)도 같이 들고 있다가
//   농장 칸에 적습니다. 끝나는 시각은 사기·늘리기·이어 켜기 때만 정합니다. 만들 때와 replace(mirror) 때 농장 칸에서 남은 시간만큼
//   다시 켜고(loadBoosts, 배수·시간은 규칙 표로 확인), 시간이 다 돼 끝나면 칸에서 뺍니다. 그래서 새로 고침·서버 기록 받기에도 이어집니다.
// - 부스트가 시간이 다 돼서 끝나면 expired 에 'boost' / 'lboost' 를 적어 둡니다. 화면 쪽이 popExpired() 로 꺼내 봅니다.
// - 구매·뽑기 등은 성공 여부(또는 결과)만 돌려줍니다. 화면 갱신·저장은 부르는 쪽이 합니다.
// - 매크로 막기는 macro.ts 의 MacroGuard 가 맡습니다 (센 횟수만 기록에 들어감). 초당 횟수·최고 기록(recent, best)은
//   자르기 전 실제 횟수입니다.
// - 배율 (rates, 서버에서 받음. 저장 안 함): 경험치·작물 자람·수확 코인·보석 확률·뽑기 값. 경험치·수확 값의 소수점 아래는
//   따로 모았다가(expFrac, 작물별 coinFrac) 1이 될 때 더합니다. 배율이 모두 1이면 계산은 배율이 없던 때와 똑같습니다.
// - 바구니 (농장 basket, 숫자는 BASKET, 이슈 #31): 수확(손·자동·같이 치는 기기)은 코인 대신 바구니에 담깁니다(store).
//   담기는 값은 수확할 때의 작물 레벨 값 x 수확 코인 배율로 정해져 저장되고, sell 로 그 작물을 한꺼번에 팔 때 코인이 됩니다.
//   칸(basketCap)이 꽉 차면 수확하지 않고 다 자란 채 멈춥니다. 칸은 priceFor/buy('basket') 로 코인을 내고 늘립니다.
// - 기간제 스킨·효과 (농장 rent, 이슈 #159): rent() 로 RENT_DAYS 일 동안 가지고(기간 중이면 연장), 기간 중인지는 wall() 로 봅니다
//   (owns, ownedIds, skinId). 켜 있는 동안 끝나면 popEndedRent() 가 칸에서 빼고 고른 스킨을 기본으로 돌립니다 (안내는 부르는 쪽).
//
// 파이썬과 다른 점:
//  - 작물·스킨·글꼴·효과 표는 전역 표 대신 생성자로 받은 ContentTables, 펫 목록은 animals 를 씁니다 (서버 콘텐츠를 받으면 바꿔 끼움).
//  - 웹에는 마우스 클릭(click)이 없고, 업데이트로 다시 켤 때 부스트 넘기기(carry_state / restore_carry),
//    디버그(pin_suspect), 오락실(arcade_*)도 없습니다. 농장의 arcade 기록은 건드리지 않고 그대로 남깁니다.
//  - addGems(n): 폰 흔들기로 얻은 보석을 확률 없이 그대로 더합니다 (웹에만 있음, 평생 클릭에는 넣지 않음).
//  - 없앤 부스트(RETIRED_BOOSTS, 3분 5배 등)는 팔지 않고, 농장 boosts 칸에 남은 것을 이어 켤 때만 씁니다 (파이썬과 같음).
//  - 숫자가 아닌 인자는 파이썬처럼 오류를 내지 않고 0(또는 null)으로 봅니다.
import { type Animal, gachaPool } from './animals'
import type { ContentTables, CropData } from './content'
import { BASKET, DATA, DEFAULTS, FARM, GACHA } from './data'
import {
  type CropState,
  type Farm,
  type RentKind,
  RENT_KINDS,
  FIELD_MAX,
  RENT_LIST,
  type TableMoved,
  fitArcade,
  fitBasket,
  fitCounts,
  fitBoosts,
  fitField,
  fitLife,
  boostUntil,
  fitQuest,
  fitRent,
  fitTable,
  knownCrops,
  lookSkin,
  newCrop,
  newFarm,
  ownedLooks,
  pyInt,
  rentActive,
  rentUntil,
  pyTruthy,
  setOwn,
} from './farm'
import { roundPrice } from './fmt'
import { levelOf, nextLevelInfo } from './levels'
import { MacroGuard } from './macro'
import { type Rates, DEFAULT_RATES, cleanRates, sameRates } from './rates'
import { type Rng, defaultRng } from './rng'
import { kstDay } from './time'

export type { Rng } from './rng'

// ---------- 숫자 (game-data.json) ----------

interface BoostRow {
  id: string
  name: string
  mult: number
  secs: number
  ratio: number
}
interface LevelBoostRow {
  name: string
  mult: number
  secs: number
  gems: number
}

/** 작물 부스트 (코인으로 삼, 작물 자람만 배로) */
export const BOOSTS: readonly BoostRow[] = DATA.boosts
/** 레벨 부스터 (보석으로 삼, 경험치만 배로) */
export const LEVEL_BOOSTS: readonly LevelBoostRow[] = DATA.level_boosts
const BOOST_BY_ID = new Map(BOOSTS.map((b) => [b.id, b]))
/** 농장 boosts 칸에서 이어 켤 때 확인하는 표: 지금 파는 것 + 없앤 것 (파이썬 _CARRY_BOOST_BY_ID / _CARRY_LEVEL_BOOSTS) */
const CARRY_BOOST_BY_ID = new Map<string, { id: string; mult: number; secs: number }>([
  ...DATA.retired_boosts.map((b): [string, { id: string; mult: number; secs: number }] => [b.id, b]),
  ...BOOSTS.map((b): [string, { id: string; mult: number; secs: number }] => [b.id, b]),
])
const CARRY_LEVEL_BOOSTS: readonly { mult: number; secs: number }[] = [...LEVEL_BOOSTS, ...DATA.retired_level_boosts]
const CARRY_LEVEL_MAX_SECS: number = DATA.carry_level_max_secs
const GEM_CHANCE = DATA.gem_chance
const AUTO_PRICE = DATA.auto_price
const GACHA_COST = GACHA.GACHA_COST as number
const GACHA_COIN_RATIO = GACHA.GACHA_COIN_RATIO as number
const COIN_GEM_SPLIT = GACHA.COIN_GEM_SPLIT as number[]
const GACHA_GEMS = GACHA.GACHA_GEMS as number
const DUP_GEMS = GACHA.DUP_GEMS as number
const SLOT_PRICES = GACHA.SLOT_PRICES as number[]
const WALK_SLOT_PRICES = GACHA.WALK_SLOT_PRICES as number[]
const { REMOTE_MAX_PRESSES, REMOTE_MAX_CLICKS, REMOTE_MAX_GEMS } = DATA.sync

// ---------- 작은 도우미 ----------

export type BoostKind = 'crop' | 'level'
export type PullResult =
  | { kind: 'animal'; id: string; count: number }
  | { kind: 'coin'; amount: number }
  | { kind: 'gem'; amount: number }
export interface RemoteResult {
  presses: number
  clicks: number
  gems: number
  harvested: number
}
export interface GameOptions {
  /** 총 키 입력 횟수 (저장됨, 관리자 전체 초기화 때 0) */
  total?: number
  rng?: Rng
  /** 단조 시계(초). 없으면 clock, 그것도 없으면 performance.now() */
  mono?: () => number
  /** 벽시계(초). 없으면 Date.now() */
  clock?: () => number
  /** 부스트가 끝나는 시각을 농장에 적는 벽시계(초). 없으면 clock (앱은 서버 시각 추정값) */
  wall?: () => number
  /** 퀘스트 하루 경계(한국 시간 날짜)를 정하는 벽시계(초). 없으면 clock. 앱은 서버 시각 추정값을 넣음 */
  dayClock?: () => number
  /** 지금 쓰는 콘텐츠 표 (작물·스킨·효과·글꼴) */
  tables: ContentTables
  /** 지금 쓰는 펫 목록 (내장 + 서버) */
  animals: Animal[]
}

/** 작물 하나를 amount 만큼 키움: 남는 진행은 다음 단계로, 다 자라면 진행 0 */
function advance(st: CropState, amount: number, steps: readonly number[]): void {
  if (st.stage >= 3) return
  st.progress += amount
  while (st.stage < 3 && st.progress >= steps[st.stage]) {
    st.progress -= steps[st.stage]
    st.stage += 1
  }
  if (st.stage >= 3) st.progress = 0.0
}

function sum(xs: readonly number[]): number {
  return xs.reduce((a, b) => a + b, 0)
}

/** 파이썬 int(v or 0) (숫자로 못 바꾸면 0) */
function intOr0(v: unknown): number {
  return pyInt(pyTruthy(v) ? v : 0) ?? 0
}

function hasOwn(o: object, k: string): boolean {
  return Object.hasOwn(o, k)
}

// ---------- Game ----------

export class Game {
  farm: Farm
  /** 지금 쓰는 콘텐츠 표 (서버 콘텐츠를 받으면 부르는 쪽이 같은 객체를 고침) */
  tables: ContentTables
  /** 지금 쓰는 펫 목록 (서버 펫을 받으면 부르는 쪽이 바꿔 끼움) */
  animals: Animal[]
  readonly clock: () => number
  readonly mono: () => number
  readonly wall: () => number
  /** 퀘스트 하루 경계 (파이썬 Game.day_clock) */
  readonly dayClock: () => number
  rng: Rng
  /** 진행 중인 작물 부스트 (until 은 mono 기준, at 은 wall 기준 끝나는 시각: 농장 boosts.crop 에 적는 값) */
  boost: { id: string; mult: number; until: number; at: number } | null = null
  /** 레벨 부스터 (until 은 mono 기준, at 은 wall 기준 끝나는 시각: 농장 boosts.level 에 적는 값) */
  lboost: { mult: number; until: number; at: number } | null = null
  expired = new Set<string>()
  total: number
  /** 초당 최고 입력 횟수 (저장 안 함) */
  best = 0
  /** 최근 1초 안의 키 입력 시각 (mono 눈금) */
  private recent: number[] = []
  /** 마지막으로 키를 누른 시각 (벽시계) */
  lastPress: number
  private lastPressMono: number
  /** 지금 초당 입력 횟수 */
  curCps = 0
  /** 매크로 막기 (이 기기의 키 입력 상태라 replace 해도 그대로, 저장 안 함) */
  readonly guard = new MacroGuard()
  /** 서버 배율·뽑기 값 (저장 안 함, replace 해도 그대로) */
  rates: Rates = { ...DEFAULT_RATES }
  private expFrac = 0.0
  /** 작물 이름 -> 배율로 생긴 수확 값 소수점 아래 (작물마다 따로: 다른 작물 값으로 넘어가지 않게) */
  private coinFrac = new Map<string, number>()
  /** 작물 이름 -> 자동 수확한 횟수 (저장 안 함, replace 해도 그대로). 화면이 늘어난 것을 보고 수확 그림을 잠깐 보입니다 */
  autoCount: Record<string, number> = {}
  /** 레벨디자인 v1·v2 기록을 v3 로 옮긴 결과 (farm.ts 의 fitTable, 이슈 #153·#216). 만들 때·replace 때 채우고, 화면이 안내한 뒤 null 로 */
  tableMoved: TableMoved | null = null

  constructor(farm: Farm, opts: GameOptions) {
    this.farm = farm
    this.tables = opts.tables
    this.animals = opts.animals
    this.clock = opts.clock ?? (() => Date.now() / 1000)
    this.mono = opts.mono ?? opts.clock ?? (() => performance.now() / 1000)
    this.wall = opts.wall ?? this.clock
    this.dayClock = opts.dayClock ?? this.clock
    this.rng = opts.rng ?? defaultRng
    this.total = opts.total ?? 0
    this.lastPress = this.clock()
    this.lastPressMono = this.mono()
    fitCounts(this.farm, this.total) // 평생 횟수: 없으면 0, keys 는 total 이상
    fitArcade(this.farm) // 오락실 기록: 없으면 기본값 (웹은 읽지도 고치지도 않음)
    fitBasket(this.farm) // 바구니: 없으면 빈 바구니
    fitLife(this.farm) // 평생 누적: 없으면 0, 동물은 가진 수 이상
    fitQuest(this.farm) // 퀘스트 진행도: 없으면 기본값, 평생 표시는 지금 농장에서
    fitBoosts(this.farm) // 진행 중인 부스트: 없으면 빈 것
    fitRent(this.farm) // 기간제 스킨·효과: 없으면 빈 것 (이슈 #159)
    this.watchRent()
    this.loadBoosts() // 농장에 남은 부스트를 남은 시간만큼 이어 켬 (이슈 #179)
    this.tableMoved = fitTable(this.farm) // 레벨디자인 v1·v2 기록이면 v3 로 옮김 (이슈 #153·#216)
    fitField(this.farm, this.tables.cropRows()) // 밭: 없으면 가진 작물 중 표 순서로 앞의 6개 (회수한 작물은 뺌, 이슈 #217)
  }

  // ----- 자주 쓰는 값 -----
  /** 매크로 의심 중 (의심 중에는 키 입력을 세지 않음) */
  get suspect(): boolean {
    return this.guard.suspect
  }
  get exp(): number {
    return this.farm.exp
  }
  set exp(v: number) {
    this.farm.exp = v
  }
  get gems(): number {
    return this.farm.gems
  }
  set gems(v: number) {
    this.farm.gems = v
  }
  /** 평생 센 키 입력 횟수 (관리자 전체 초기화에서만 0) */
  get keys(): number {
    return this.farm.counts.keys
  }
  /** 평생 센 클릭 횟수 */
  get clicks(): number {
    return this.farm.counts.clicks
  }

  // ----- 평생 누적 (농장 life). 코인·보석·동물이 늘어나는 길은 모두 여기를 거칩니다 (파이썬 earn_coins / earn_gems / gain_animal) -----
  /** 코인 n개를 얻음: 코인과 평생 얻은 코인(life.coins)에 같이 더합니다 (0 이하는 아무것도 안 함) */
  earnCoins(n: number): void {
    if (n > 0) {
      this.farm.coins += n
      this.farm.life.coins += n
    }
  }

  /** 보석 n개를 얻음: 보석과 평생 얻은 보석(life.gems)에 같이 더합니다 (0 이하는 아무것도 안 함) */
  earnGems(n: number): void {
    if (n > 0) {
      this.gems += n
      this.farm.life.gems += n
    }
  }

  /** 동물 aid 를 한 마리 얻음 (뽑기): 가진 수 +1, 평생 얻은 수(life.animals)도 +1 (늘 가진 수 이상). 새 가진 수 */
  gainAnimal(aid: string): number {
    const animals = this.farm.animals
    const n = (hasOwn(animals, aid) ? animals[aid] : 0) + 1
    setOwn(animals, aid, n)
    const got = this.farm.life.animals
    setOwn(got, aid, Math.max((hasOwn(got, aid) ? got[aid] : 0) + 1, n))
    return n
  }

  popExpired(): Set<string> {
    const out = this.expired
    this.expired = new Set()
    return out
  }

  level(): number {
    return levelOf(this.exp)
  }

  nextLevelInfo(): [number, number] | null {
    return nextLevelInfo(this.exp)
  }

  /** 작물 이름의 표 정보 (표에 없으면 undefined) */
  private cropRow(name: string): CropData | undefined {
    return this.tables.cropByName(name)?.data
  }

  /** 보이고 자라는 작물 (농장 작물 중 지금 표에 있는 것, 농장 순서). 표에 없는 작물은 기록에만 남고 자라지 않음 */
  crops(): CropState[] {
    return knownCrops(this.farm, this.tables.cropRows())
  }

  /** 밭 작물 (이슈 #217): 밭(farm.field)에 심은 작물 중 지금 표에 있는 것, 밭 순서. 키 입력·자동 수확·같이 치는 기기 입력은
   * 이 작물만 키웁니다. 밭에서 뺀 작물은 레벨·진행도·바구니가 그대로이고 자라지만 않습니다 (파이썬 field_crops) */
  fieldCrops(): CropState[] {
    const by = new Map(this.crops().map((st) => [st.id, st]))
    return this.farm.field.filter((n) => by.has(n)).map((n) => by.get(n) as CropState)
  }

  inField(name: string): boolean {
    return this.farm.field.includes(name)
  }

  /** 밭에 작물 name 을 넣거나 뺍니다. 'on' / 'off' / 'full'(밭이 가득 참) / 'last'(마지막 한 칸은 뺄 수 없음) /
   * null(가지지 않았거나 표에 없는 작물). 파이썬 toggle_field */
  toggleField(name: string): 'on' | 'off' | 'full' | 'last' | null {
    if (this.cropState(name) === null) return null
    const field = this.farm.field
    const i = field.indexOf(name)
    if (i >= 0) {
      if (field.length <= 1) return 'last'
      field.splice(i, 1)
      return 'off'
    }
    if (field.length >= FIELD_MAX) return 'full'
    field.push(name)
    return 'on'
  }

  /** 가진 작물 name 의 상태 (표에 없는 작물은 null) */
  cropState(name: string): CropState | null {
    return this.crops().find((st) => st.id === name) ?? null
  }

  /** 작물 표에 적힌 수확 코인 (배율 없음). 레벨이 표보다 높으면 표의 마지막 레벨 값 */
  baseCoins(st: CropState): number {
    const levels = (this.cropRow(st.id) as CropData).levels
    return levels[Math.max(0, Math.min(st.level, levels.length) - 1)][0]
  }

  /** 화면에 보일 수확 코인: 표의 값 x 수확 코인 배율을 반올림 (배율 1이면 표의 값 그대로) */
  harvestCoins(st: CropState): number {
    const base = this.baseCoins(st)
    const r = this.rates.coin
    return r === 1 ? base : Math.floor(base * r + 0.5)
  }

  /** 밭 작물이 타자 1,000번 동안 평균으로 버는 코인 (밭 6칸 합계, 이슈 #217. 배율 없이 - 가격이 배율로 흔들리지 않게) */
  incomePer1000(): number {
    let total = 0.0
    for (const st of this.fieldCrops()) {
      total += (this.baseCoins(st) / sum((this.cropRow(st.id) as CropData).steps)) * 1000
    }
    return total
  }

  // ----- 배율 -----
  /** 배율을 바꿉니다 (이상한 값은 기본값). 바뀌었으면 true */
  setRates(rates: unknown): boolean {
    const next = cleanRates(rates)
    if (sameRates(next, this.rates)) return false
    this.rates = next
    return true
  }

  /** 키 입력 1번에 자라는 양: 작물 부스트 배수 x 작물 자람 배율 */
  growMult(): number {
    const r = this.rates.grow
    const m = this.boostMult()
    return r === 1 ? m : m * r
  }

  /** 클릭 1번에 보석을 얻을 확률 (1을 넘지 않음) */
  gemChance(): number {
    const r = this.rates.gem
    return r === 1 ? GEM_CHANCE : Math.min(1.0, GEM_CHANCE * r)
  }

  /** 키 입력 n번만큼 경험치 (레벨 부스터 배수 x 경험치 배율, 소수점 아래는 모아서) */
  private addExp(n: number): void {
    const amount = n * this.lvlMult()
    const r = this.rates.exp
    if (r === 1) {
      this.exp += amount
      return
    }
    this.expFrac += amount * r
    const whole = Math.floor(this.expFrac + 1e-9) // 0.1 * 3 이 0.29999.. 가 되는 것 같은 오차는 1로 침
    this.expFrac = Math.max(0.0, this.expFrac - whole)
    if (whole) this.exp += whole
  }

  /** 작물 name 의 수확 값 base(표의 값 합)에 수확 코인 배율을 곱한 정수 (소수점 아래는 작물마다 모아서 1이 되면 더함) */
  private coinValue(name: string, base: number): number {
    const r = this.rates.coin
    if (r === 1) return base
    const frac = (this.coinFrac.get(name) ?? 0.0) + base * r
    const whole = Math.floor(frac + 1e-9)
    this.coinFrac.set(name, Math.max(0.0, frac - whole))
    return whole
  }

  // ----- 바구니 (농장 basket) -----
  /** 바구니에 담긴 작물 수 (모든 작물·레벨 합) */
  basketUsed(): number {
    let n = 0
    for (const e of Object.values(this.farm.basket.crops)) n += sum(Object.values(e.n))
    return n
  }

  /** 바구니 칸 수 */
  basketCap(): number {
    return this.farm.basket.cap
  }

  /** 바구니에 더 담을 수 있는 수 (꽉 찼거나 넘쳤으면 0) */
  basketFree(): number {
    return Math.max(0, this.basketCap() - this.basketUsed())
  }

  /** 바구니를 다 팔면 받는 코인 (모든 작물 합) */
  basketValue(): number {
    return sum(Object.values(this.farm.basket.crops).map((e) => e.coins))
  }

  /** 다 자란 작물(st) k개를 바구니에 담고 담긴 값을 돌려줍니다 (코인에는 더하지 않음). 칸은 부르는 쪽이 봅니다.
   * 값은 지금 작물 레벨의 수확 값 x 수확 코인 배율이고, 담긴 뒤에는 레벨을 올려도 바뀌지 않습니다. */
  private store(st: CropState, k = 1): number {
    const name = st.id
    const crops = this.farm.basket.crops
    let e = hasOwn(crops, name) ? crops[name] : undefined
    if (e === undefined) {
      e = { n: {}, coins: 0 }
      setOwn(crops, name, e)
    }
    const lv = String(st.level)
    setOwn(e.n, lv, (hasOwn(e.n, lv) ? e.n[lv] : 0) + k)
    const value = this.coinValue(name, k * this.baseCoins(st))
    e.coins += value
    const life = this.farm.life.harvest
    setOwn(life, name, (hasOwn(life, name) ? life[name] : 0) + k) // 평생 수확 수 (담은 것만)
    this.questAdd('harvest', k) // 일일 퀘스트 '수확' (손·자동·같이 치는 기기 모두)
    if (this.basketUsed() >= this.basketCap()) this.questSeen('basket_full') // 도전과제 '바구니를 꽉 채워 봤음'
    return value
  }

  // ----- 퀘스트 진행도 (농장 'quest', 파이썬 Game.quest_roll 등. 웹에는 퀘스트 화면이 없고 세기만 함) -----
  /** 퀘스트 하루의 오늘 날짜 'YYYY-MM-DD' (한국 시간, dayClock 기준) */
  questToday(): string {
    return kstDay(this.dayClock())
  }

  /** 날짜가 지났으면 일일 카운터를 새로 셉니다 (day 를 오늘로, keys0 를 지금 평생 키 입력으로, n 을 비움). day 가 오늘보다 뒤면 그대로.
   * keys0 가 지금 평생 키 입력보다 크면 내립니다. 바뀌었으면 true */
  questRoll(): boolean {
    const q = this.farm.quest
    const keys = this.farm.counts.keys
    const today = this.questToday()
    if (q.day < today) {
      q.day = today
      q.keys0 = keys
      q.n = {}
      return true
    }
    if (q.keys0 > keys) {
      q.keys0 = keys
      return true
    }
    return false
  }

  /** 오늘 카운터 kind('gacha' / 'harvest' / 'sell')에 k 를 더함 (먼저 questRoll) */
  private questAdd(kind: string, k = 1): void {
    this.questRoll()
    const n = this.farm.quest.n
    setOwn(n, kind, (hasOwn(n, kind) ? n[kind] : 0) + k)
  }

  /** 평생 표시(seen)에 name 을 남김 */
  private questSeen(name: string): void {
    const seen = this.farm.quest.seen
    if (!seen.includes(name)) seen.push(name)
  }

  /** 바구니의 작물 name 을 한꺼번에 팝니다 (그 작물이 지금 표에 없어도 값이 적혀 있어 팔 수 있음).
   * 받은 코인을 돌려주고, 담긴 것이 없으면 null. quest: 일일 퀘스트 '판매'를 한 번 셀지 (일괄 판매는 첫 작물만 true) */
  sell(name: string, quest = true): number | null {
    const crops = this.farm.basket.crops
    if (!hasOwn(crops, name)) return null
    const e = crops[name]
    delete crops[name]
    this.earnCoins(e.coins)
    if (quest) this.questAdd('sell')
    return e.coins
  }

  /** 바구니 칸을 BASKET_STEP 만큼 늘리는 데 드는 코인 (이미 최대면 null) */
  basketPrice(): number | null {
    const cap = this.basketCap()
    const { BASKET_START, BASKET_STEP, BASKET_MAX, BASKET_PRICES } = BASKET
    if (cap >= BASKET_MAX) return null
    const i = Math.floor((cap - BASKET_START) / BASKET_STEP)
    return BASKET_PRICES[Math.max(0, Math.min(i, BASKET_PRICES.length - 1))]
  }

  boostPrice(bid: string): number | null {
    const b = BOOST_BY_ID.get(bid)
    return b === undefined ? null : roundPrice(this.incomePer1000() * b.ratio)
  }

  /** 동물 칸을 하나 늘리는 데 드는 보석 (이미 최대면 null) */
  slotPrice(): number | null {
    const n = this.farm.animal_slots
    if (n >= GACHA.SLOT_MAX) return null
    return SLOT_PRICES[Math.min(n - GACHA.SLOT_START, SLOT_PRICES.length - 1)]
  }

  /** 걷는 동물 칸을 하나 늘리는 데 드는 보석 (이미 최대면 null) */
  walkSlotPrice(): number | null {
    const n = this.farm.walk_slots
    if (n >= GACHA.WALK_SLOT_MAX) return null
    return WALK_SLOT_PRICES[Math.min(n - GACHA.WALK_SLOT_START, WALK_SLOT_PRICES.length - 1)]
  }

  dupCount(): number {
    return sum(Object.values(this.farm.animals).map((n) => (n > 1 ? n - 1 : 0)))
  }

  /** 지금 중복 동물을 모두 바꾸면 받는 보석 수 */
  dupReward(): number {
    return this.dupCount() * DUP_GEMS
  }

  // ----- 부스트 -----
  /** 작물 부스트가 켜져 있으면 true (시간이 다 됐으면 여기서 끝내고 expired 에 적음) */
  boostActive(): boolean {
    if (this.boost === null) return false
    if (this.mono() >= this.boost.until) {
      this.boost = null
      this.expired.add('boost')
      this.boostField('crop', null) // 끝난 부스트는 농장 칸에서도 뺌
      return false
    }
    return true
  }

  boostMult(): number {
    return this.boostActive() ? (this.boost as { mult: number }).mult : 1
  }

  /** 레벨 부스터가 켜져 있으면 true (시간이 다 됐으면 여기서 끝내고 expired 에 적음) */
  lboostActive(): boolean {
    if (this.lboost === null) return false
    if (this.mono() >= this.lboost.until) {
      this.lboost = null
      this.expired.add('lboost')
      this.boostField('level', null)
      return false
    }
    return true
  }

  lvlMult(): number {
    return this.lboostActive() ? (this.lboost as { mult: number }).mult : 1
  }

  /** 부스트가 끝나기까지 남은 초 (켜져 있지 않으면 0) */
  boostLeft(kind: BoostKind): number {
    const b = kind === 'crop' ? (this.boostActive() ? this.boost : null) : this.lboostActive() ? this.lboost : null
    return b ? Math.max(0.0, b.until - this.mono()) : 0.0
  }

  /** [배수, 끝나는 시각(clock 눈금)] 또는 null */
  boostInfo(kind: BoostKind): [number, number] | null {
    const left = this.boostLeft(kind)
    if (left <= 0) return null
    const b = (kind === 'crop' ? this.boost : this.lboost) as { mult: number }
    return [b.mult, this.clock() + left]
  }

  private startBoost(b: BoostRow): void {
    this.boost = { id: b.id, mult: b.mult, until: this.mono() + b.secs, at: this.ends(b.secs) }
    this.boostField('crop', this.boost)
  }

  /** 레벨 부스터를 켭니다. 같은 부스터가 이미 켜져 있으면 남은 시간에 그 시간을 더합니다 */
  private startLevelBoost(lb: LevelBoostRow): void {
    if (this.lboostActive()) {
      const b = this.lboost as { until: number; at: number }
      b.until += lb.secs
      b.at += lb.secs
    } else this.lboost = { mult: lb.mult, until: this.mono() + lb.secs, at: this.ends(lb.secs) }
    this.boostField('level', this.lboost)
  }

  // ----- 부스트를 농장 boosts 칸에 적기·읽기 (이슈 #179, 파이썬 _ends / _boost_field / _load_boosts) -----
  /** 지금부터 secs 초 뒤의 끝나는 시각 (wall 기준, 아래로 내린 정수 초) */
  private ends(secs: number): number {
    return Math.floor(this.wall() + secs)
  }

  /** 농장 boosts 의 kind 칸을 진행 중인 부스트 b 로 적습니다 (null 이면 뺌) */
  private boostField(kind: 'crop' | 'level', b: { id?: string; mult: number; at: number } | null): void {
    const field = fitBoosts(this.farm)
    if (b === null) delete field[kind]
    else if (kind === 'crop') field.crop = { id: b.id as string, until: b.at }
    else field.level = { mult: b.mult, until: b.at }
  }

  /** 농장 boosts 칸에서 부스트를 켭니다 (만들 때·replace). 남은 시간 = 끝나는 시각 - wall() 이고, 0 이하면 켜지 않습니다.
   * id·배수는 규칙 표(없앤 부스트 포함)로 확인하고, 남은 시간은 작물 부스트는 그 부스트 시간, 레벨 부스터는 CARRY_LEVEL_MAX_SECS 까지.
   * 농장 칸은 고치지 않습니다 (끝났거나 모르는 칸을 여기서 지우면 켠 것만으로 기록이 바뀌어 동기화 충돌이 생김, 파이썬과 같음) */
  private loadBoosts(): void {
    this.boost = null
    this.lboost = null
    const field = fitBoosts(this.farm) as Record<string, unknown>
    const now = this.wall()
    const mono = this.mono()
    const crop = field.crop
    const cid = crop !== null && typeof crop === 'object' ? (crop as Record<string, unknown>).id : undefined
    const b = typeof cid === 'string' ? CARRY_BOOST_BY_ID.get(cid) : undefined
    let at = b ? boostUntil((crop as Record<string, unknown>).until) : null
    if (b && at !== null && at - now > 0) {
      this.boost = { id: b.id, mult: b.mult, until: mono + Math.min(at - now, b.secs), at }
    }
    const level = field.level
    const lmult = level !== null && typeof level === 'object' ? (level as Record<string, unknown>).mult : undefined
    const lb = typeof lmult === 'number' ? CARRY_LEVEL_BOOSTS.find((x) => x.mult === lmult) : undefined
    at = lb ? boostUntil((level as Record<string, unknown>).until) : null
    if (lb && at !== null && at - now > 0) {
      this.lboost = { mult: lb.mult, until: mono + Math.min(at - now, CARRY_LEVEL_MAX_SECS), at }
    }
  }

  /** 보석 n개를 씁니다 (닉네임 바꾸기처럼 다른 곳에서 이미 끝난 일의 값). 가진 것보다 많으면 가진 만큼만 빼고
   * 0 아래로 내리지 않습니다. 실제로 뺀 수를 돌려줍니다. 살 수 있는지는 부르는 쪽이 먼저 봅니다 (파이썬 pay_gems).
   * 정수가 아니거나 0 이하이면 0 (파이썬은 5.0 같은 소수도 0 이지만, 여기서는 정수와 소수를 가리지 못해 5 로 봄). */
  payGems(n: unknown): number {
    if (typeof n !== 'number' || !Number.isInteger(n) || n <= 0) return 0
    const paid = Math.min(n, Math.max(0, this.gems))
    this.gems -= paid
    return paid
  }

  /** 보석으로 레벨 부스터 구매. 'ok' 샀음 / 'blocked' 다른 배수가 켜져 있어 못 삼 / null 살 수 없음 */
  buyLevelBoost(mult: number): 'ok' | 'blocked' | null {
    const lb = LEVEL_BOOSTS.find((b) => b.mult === mult)
    if (lb === undefined || this.gems < lb.gems) return null
    if (this.lboostActive() && (this.lboost as { mult: number }).mult !== mult) return 'blocked'
    this.gems -= lb.gems
    this.startLevelBoost(lb)
    return 'ok'
  }

  // ----- 성장 / 수확 -----
  /** 키를 누른 횟수만큼 밭 작물을 키웁니다 (fieldCrops, 이슈 #217. 작물 부스트·자람 배율을 곱함).
   * 자동 수확이 켜져 있으면 다 자란 밭 작물을 밭 순서대로 바구니에 담고, 담은 개수를 돌려줍니다.
   * 바구니가 꽉 차면 담지 못한 작물은 다 자란 채 멈춥니다 (자라지 않음, 팔고 나면 다음 키 입력에서 담김). */
  grow(presses: number): number {
    const amount = presses * this.growMult()
    const field = this.fieldCrops()
    for (const st of field) advance(st, amount, (this.cropRow(st.id) as CropData).steps)
    let harvested = 0
    if (this.farm.auto) {
      for (const st of field) {
        if (st.stage >= 3 && typeof this.harvest(st.id) === 'number') {
          this.bumpAuto(st.id, 1)
          harvested += 1
        }
      }
    }
    return harvested
  }

  /** 자동 수확한 횟수를 n 만큼 늘림 (autoCount) */
  private bumpAuto(name: string, n: number): void {
    this.autoCount[name] = (hasOwn(this.autoCount, name) ? this.autoCount[name] : 0) + n
  }

  /** 다 자란 작물을 수확해 바구니에 담습니다. 담긴 값(수확 코인 배율 반영, 코인에는 아직 안 더함)을 돌려주고,
   * 수확할 게 없으면(다 자라지 않음, 표에 없는 작물) null, 바구니가 꽉 찼으면 'full' (작물은 다 자란 채 그대로). */
  harvest(name: string): number | 'full' | null {
    const st = this.cropState(name)
    if (st === null || st.stage < 3) return null
    if (this.basketFree() <= 0) return 'full'
    const value = this.store(st)
    st.stage = 0 // 수확하면 바로 다시 자라기 시작
    st.progress = 0.0
    return value
  }

  // ----- 상점 (코인) -----
  /** 값 (살 수 없으면 null). 작물·스킨·효과·글꼴은 지금 표의 가격이고, 표에 없거나 숨긴 것은 살 수 없습니다 */
  priceFor(act: string, arg: string | null = null): number | null {
    const f = this.farm
    const t = this.tables
    if (act === 'auto') return f.auto ? null : AUTO_PRICE
    if (act === 'basket') return this.basketPrice()
    if (arg === null || arg === undefined) return null
    if (act === 'crop') {
      if (this.cropState(arg) !== null || !t.sellable('crop', arg)) return null
      return (this.cropRow(arg) as CropData).price
    }
    if (act === 'level') {
      const st = this.cropState(arg)
      if (st === null) return null
      const levels = (this.cropRow(arg) as CropData).levels
      if (st.level >= levels.length) return null
      return levels[st.level][1] // 다음 레벨로 올리는 비용
    }
    if (act === 'skin') {
      if (f.skins.includes(arg) || !t.sellable('skin', arg)) return null
      return t.get('skin', arg)?.data.price ?? null
    }
    if (act === 'effect') {
      if ((f.effects ?? []).includes(arg) || !t.sellable('effect', arg)) return null
      return t.get('effect', arg)?.data.price ?? null
    }
    if (act === 'font') {
      // 산 글꼴 / 불러오지 못한 글꼴은 못 삼
      if (f.fonts.includes(arg) || !t.sellable('font', arg) || !t.fontOk(arg)) return null
      return t.get('font', arg)?.data.price ?? null
    }
    if (act === 'boost') {
      // 사용 중엔 못 삼, 표에 없는 부스트(없앤 b5 등)도 못 삼
      if (this.boostActive() || !BOOST_BY_ID.has(arg)) return null
      return this.boostPrice(arg)
    }
    return null
  }

  /** 코인으로 구매. 샀으면 true (코인 차감과 데이터 변경까지만) */
  buy(act: string, arg: string | null = null): boolean {
    const price = this.priceFor(act, arg)
    if (price === null || this.farm.coins < price) return false
    const id = arg as string
    if (act === 'crop' && this.level() < (this.cropRow(id) as CropData).unlock) return false
    this.farm.coins -= price
    if (act === 'crop') {
      this.farm.crops.push(newCrop(id))
      // 밭이 6칸보다 적으면 새 작물은 자동으로 밭에 (이슈 #217)
      if (this.farm.field.length < FIELD_MAX && !this.farm.field.includes(id)) this.farm.field.push(id)
    }
    else if (act === 'level') (this.cropState(id) as CropState).level += 1
    else if (act === 'auto') {
      this.farm.auto = true
      this.questSeen('auto') // 도전과제 '자동 수확을 구매함' (한 번 보면 남음)
    }
    else if (act === 'basket') this.farm.basket.cap += BASKET.BASKET_STEP
    else if (act === 'skin') {
      this.farm.skins.push(id)
      this.dropRent('skin', id) // 기간 중에 영구로 사면 기간제 표시는 지움 (값은 영구 값 그대로)
    }
    else if (act === 'font') this.farm.fonts.push(id)
    else if (act === 'effect') {
      ;(this.farm.effects ??= []).push(id)
      this.dropRent('effect', id)
    }
    else if (act === 'boost') this.startBoost(BOOST_BY_ID.get(id) as BoostRow)
    return true
  }

  // ----- 기간제 스킨·효과 (농장 rent, 이슈 #159) -----
  // 끝나는 시각은 wall()(서버 시각 추정값) 기준 정수 초. 기간 중인지는 늘 지금 시각으로 보므로, 끝난 칸이 남아 있어도 가진 것으로
  // 보지 않습니다. 켜 있는 동안 끝나는 순간을 본 것만 popEndedRent 가 칸에서 빼고 고른 스킨을 기본으로 돌립니다 (파이썬과 같음).
  /** 기간 중으로 본 기간제 'kind/id' (저장 안 함) */
  private rentLive = new Set<string>()

  /** 기간제 id 의 남은 초 (기간 중이 아니면 0) */
  rentLeft(kind: RentKind, id: string): number {
    const until = rentUntil(this.farm, kind, id)
    return until !== null ? Math.max(0, until - this.wall()) : 0
  }

  /** 기간제로 지금 기간 중인지 (영구로 가졌으면 false) */
  rented(kind: RentKind, id: string): boolean {
    return !(this.farm[RENT_LIST[kind]] ?? []).includes(id) && rentActive(this.farm, kind, id, this.wall())
  }

  /** 그 스킨·효과를 지금 쓸 수 있는지: 영구로 가졌거나 기간 중 (기본 스킨은 늘) */
  owns(kind: RentKind, id: string): boolean {
    if (kind === 'skin' && id === DEFAULTS.DEFAULT_SKIN) return true
    return (this.farm[RENT_LIST[kind]] ?? []).includes(id) || rentActive(this.farm, kind, id, this.wall())
  }

  /** 지금 쓸 수 있는 스킨·효과 id 목록 (영구 + 기간 중인 기간제, farm.ts 의 ownedLooks) */
  ownedIds(kind: RentKind): string[] {
    return ownedLooks(this.farm, kind, this.wall())
  }

  /** 화면에 입힐 스킨: 고른 스킨이 기간제로 끝났으면 기본 스킨 (farm.ts 의 lookSkin) */
  skinId(): string {
    return lookSkin(this.farm, this.wall())
  }

  /** 기간제 값 (살 수 없으면 null): 영구로 가진 것, 기간제로 팔지 않는 것은 null. 기간 중이어도 값이 있습니다 (또 사면 연장) */
  rentPrice(kind: string, id: string): number | null {
    if (!(RENT_KINDS as string[]).includes(kind)) return null
    if ((this.farm[RENT_LIST[kind as RentKind]] ?? []).includes(id)) return null
    return this.tables.rentPriceOf(kind as RentKind, id)
  }

  /** 기간제로 사기 (코인). 기간 중이면 남은 기간에 RENT_SECS 를 더하고, 아니면 지금부터 RENT_SECS. 샀으면 true */
  rent(kind: RentKind, id: string): boolean {
    const price = this.rentPrice(kind, id)
    if (price === null || this.farm.coins < price) return false
    this.farm.coins -= price
    const now = Math.floor(this.wall())
    const until = rentUntil(this.farm, kind, id)
    const start = until !== null && until > now ? until : now
    setOwn(fitRent(this.farm)[kind], id, Math.min(start + DEFAULTS.RENT_SECS, FARM.RENT_UNTIL_MAX))
    this.rentLive.add(`${kind}/${id}`)
    return true
  }

  private dropRent(kind: RentKind, id: string): void {
    delete fitRent(this.farm)[kind][id]
    this.rentLive.delete(`${kind}/${id}`)
  }

  /** 지금 농장에서 기간 중인 기간제를 지켜볼 목록에 넣습니다 (만들 때·replace). 이미 끝난 칸은 고치지 않습니다 */
  private watchRent(): void {
    const now = this.wall()
    const rent = fitRent(this.farm)
    this.rentLive = new Set()
    for (const k of RENT_KINDS) for (const i of Object.keys(rent[k])) if (rentActive(this.farm, k, i, now)) this.rentLive.add(`${k}/${i}`)
  }

  /** 지켜보던 기간제 중 지금 끝난 것을 칸에서 빼고 [종류, id] 목록으로 돌려줍니다 (종류·id 순). 그 스킨을 고른 채였으면 기본 스킨으로 */
  popEndedRent(): [RentKind, string][] {
    if (this.rentLive.size === 0) return []
    const now = this.wall()
    const out: [RentKind, string][] = []
    const keys = [...this.rentLive]
      .map((s) => {
        const at = s.indexOf('/')
        return [s.slice(0, at) as RentKind, s.slice(at + 1)] as [RentKind, string]
      })
      .sort((a, b) => (a[0] !== b[0] ? (a[0] < b[0] ? -1 : 1) : a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0))
    for (const [kind, i] of keys) {
      const until = rentUntil(this.farm, kind, i)
      if (until !== null && until > now) continue
      this.rentLive.delete(`${kind}/${i}`)
      if (until === null || (this.farm[RENT_LIST[kind]] ?? []).includes(i)) continue // 그 사이 영구로 샀거나 칸이 바뀜
      delete this.farm.rent[kind][i]
      if (kind === 'skin' && this.farm.skin === i) this.farm.skin = DEFAULTS.DEFAULT_SKIN
      out.push([kind, i])
    }
    return out
  }

  // ----- 키 입력 -----
  /** 키를 새로 n번 눌렀을 때. 센 횟수(매크로 막기로 자른 뒤)를 돌려줍니다.
   * now: mono 눈금의 시각 (생략하면 지금). times: 키마다 실제로 누른 시각 (mono 눈금, n 개).
   * times 없이 FAST_RATE 보다 많이 한 번에 오면 지난번 입력 뒤부터 지금까지(최대 BATCH_SPREAD_MAX 초)에 고르게 나눠 놓고 봅니다. */
  press(n: number, now: number | null = null, times: readonly number[] | null = null): number {
    const k = pyInt(n) ?? 0
    if (k <= 0) return 0
    const at = now ?? this.mono()
    let counted = 0
    for (const [t, c] of this.guard.groups(k, at, times)) {
      counted += this.guard.take(c, t)
      const real = this.guard.lastInput // 거꾸로 온 시각은 마지막 시각으로 바뀜
      for (let i = 0; i < c; i++) this.recent.push(real)
    }
    this.lastPress = this.clock()
    this.lastPressMono = Math.max(this.lastPressMono, this.guard.lastInput)
    if (counted) this.countPresses(counted)
    return counted
  }

  /** 키 입력 n번을 그대로 셉니다 (매크로 막기 없음): 총 횟수, 평생 키 입력, 경험치, 작물 성장. 자동 수확한 개수 */
  countPresses(n: number): number {
    this.questRoll() // 오늘 처음 친 키면 하루 시작 값(keys0)을 이 키 전으로 적음
    this.total += n
    this.farm.counts.keys += n
    this.addExp(n)
    return this.grow(n)
  }

  /** 매크로 의심이 풀렸는지 봅니다 (화면 쪽이 자주 부름). 지금 의심 중이면 true. now: mono 눈금 (생략하면 지금) */
  checkSuspect(now: number | null = null): boolean {
    return this.guard.check(now ?? this.mono())
  }

  /** 같이 치는 다른 기기에서 온 키 입력·클릭 '횟수'와 보석을 이 기록에 반영합니다 (주 기기만 부름).
   * 키 입력은 이 기기에서 한 번씩 친 것과 같게 셉니다 (자동 수확도 다 자랄 때마다 바구니에 담음, 꽉 차면 멈춤). 클릭은 평생 클릭에 더하고 클릭마다
   * gemChance() 확률로 보석 1개. gems 는 확률 없이 그대로 더하고 평생 클릭에는 넣지 않습니다. 한 번에 받는 양은 상한으로 자릅니다.
   * 반영한 양 {presses, clicks, gems, harvested(실제로 바구니에 담은 수)} (gems = 클릭으로 나온 보석 + 받은 보석) */
  remoteInput(presses: unknown, clicks: unknown = 0, gems: unknown = 0): RemoteResult {
    const p = Math.max(0, Math.min(intOr0(presses), REMOTE_MAX_PRESSES))
    const c = Math.max(0, Math.min(intOr0(clicks), REMOTE_MAX_CLICKS))
    const sent = Math.max(0, Math.min(intOr0(gems), REMOTE_MAX_GEMS))
    let harvested = 0
    this.questRoll() // 타자 진행도의 하루 시작 값은 이 입력 전
    if (p) {
      this.total += p
      this.addExp(p)
      harvested = this.growMany(p)
    }
    this.farm.counts.keys += p
    this.farm.counts.clicks += c
    let got = 0
    const chance = this.gemChance()
    for (let i = 0; i < c; i++) if (this.rng.random() < chance) got += 1
    got += sent
    this.earnGems(got)
    return { presses: p, clicks: c, gems: got, harvested }
  }

  /** 키 n번을 한 번씩 grow(1) 한 것과 같은 결과를 계산으로 냅니다 (n 이 커도 빠름). 자동 수확(바구니에 담은) 개수.
   * 작물마다 수확이 일어나는 입력 번호(첫 수확, 그 뒤 한 바퀴마다)를 셉니다. 바구니 남은 칸이 그 수보다 적으면
   * (입력 번호, 밭 순서) 차례로 앞의 것만 담고, 담지 못한 작물은 처음 막힌 때부터 다 자란 채 멈춥니다 (grow 와 같은 규칙).
   * 밭 작물만 키웁니다 (fieldCrops, 이슈 #217). */
  private growMany(n: number): number {
    if (!this.farm.auto) {
      this.grow(n) // 자동 수확이 없으면 다 자란 뒤 멈추므로 한 번에 키워도 같음
      return 0
    }
    const m = this.growMult()
    // 작물마다 (st, steps, 첫 수확 입력 번호, 한 바퀴 입력 수, 수확 횟수)
    const plans: { st: CropState; steps: readonly number[]; first: number; cycle: number; count: number }[] = []
    for (const st of this.fieldCrops()) {
      const steps = (this.cropRow(st.id) as CropData).steps
      const cycle = Math.ceil(sum(steps) / m) // 빈 밭 -> 수확 한 바퀴에 드는 입력 수
      let first: number
      if (st.stage >= 3) {
        first = 1 // 다 자란 채 남아 있던 작물: 첫 입력에서 (자라지 않고) 수확
      } else {
        const need = steps[st.stage] - st.progress + sum(steps.slice(st.stage + 1, 3))
        first = Math.ceil(need / m) // 다 자라기까지 필요한 입력 수
      }
      const count = first > n ? 0 : 1 + Math.floor((n - first) / cycle)
      plans.push({ st, steps, first, cycle, count })
    }
    let free = this.basketFree()
    let took = plans.map((p) => p.count)
    const stuck = plans.map(() => false)
    if (sum(took) > free) {
      // 칸이 모자람: (입력 번호, 작물 순서) 차례대로 앞의 free 개만 담음 (파이썬은 heapq, 꺼내는 수는 free + 작물 수 이하라 그냥 훑음)
      took = plans.map(() => 0)
      const next: (number | null)[] = plans.map((p) => (p.count ? p.first : null))
      for (;;) {
        let i = -1
        for (let j = 0; j < next.length; j++) {
          const t = next[j]
          if (t !== null && (i < 0 || t < (next[i] as number))) i = j
        }
        if (i < 0) break
        const t = next[i] as number
        if (free > 0) {
          free -= 1
          took[i] += 1
          next[i] = took[i] < plans[i].count ? t + plans[i].cycle : null
        } else {
          stuck[i] = true // 이 입력에서 다 자랐지만 담지 못함: 끝까지 다 자란 채
          next[i] = null
        }
      }
    }
    let harvested = 0
    plans.forEach(({ st, steps, cycle }, i) => {
      let first = plans[i].first
      if (stuck[i]) {
        st.stage = 3
        st.progress = 0.0
      } else {
        let left = n
        if (st.stage >= 3) {
          // 첫 입력에서 수확: 그 뒤는 빈 밭에서 한 바퀴씩
          st.stage = 0
          st.progress = 0.0
          left -= 1
          first = cycle
        }
        if (left >= first) {
          left = (left - first) % cycle
          st.stage = 0
          st.progress = 0.0
        }
        if (left) advance(st, left * m, steps)
      }
      const h = took[i]
      if (h) {
        this.store(st, h)
        this.bumpAuto(st.id, h)
        harvested += h
      }
    })
    return harvested
  }

  /** 폰 흔들기로 얻은 보석 n개를 확률 없이 그대로 더합니다 (웹에만 있음). 평생 클릭·키 입력·총 횟수는 바꾸지 않습니다.
   * 더한 수 (0 이하·숫자가 아니면 0) */
  addGems(n: number): number {
    const k = pyInt(n) ?? 0
    if (k <= 0) return 0
    this.earnGems(k)
    return k
  }

  /** 마지막 키 입력 뒤로 지난 초 (단조 시계) */
  idleSecs(): number {
    return Math.max(0.0, this.mono() - this.lastPressMono)
  }

  /** 최근 1초 안의 입력 횟수(초당 횟수)와 최고 기록을 갱신하고 돌려줍니다. now: mono 눈금 (생략하면 지금) */
  updateCps(now: number | null = null): number {
    const at = now ?? this.mono()
    let drop = 0
    while (drop < this.recent.length && at - this.recent[drop] > 1) drop++
    this.recent.splice(0, drop)
    const cps = this.recent.length
    this.curCps = cps
    this.best = Math.max(this.best, cps)
    return cps
  }

  /** 기록을 통째로 바꿉니다 (초기화·불러오기·서버 기록 받기). 저장하지 않는 진행 상태(최고 기록, 최근 입력,
   * 끝난 부스트 표시, 배율로 모은 소수점 아래)는 처음으로. 부스트는 새 농장의 boosts 칸에서 다시 켭니다.
   * 배율과 매크로 막기 상태는 그대로 둡니다. */
  replace(total: number, farm: Farm): void {
    this.total = total
    this.farm = farm
    fitCounts(farm, total)
    fitArcade(farm)
    fitBasket(farm)
    fitLife(farm)
    fitQuest(farm)
    fitBoosts(farm)
    fitRent(farm)
    this.watchRent() // 새 농장에서 기간 중인 기간제만 지켜봄 (끝난 것은 칸 그대로, 화면만 기본)
    this.tableMoved = fitTable(farm) // 레벨디자인 v1·v2 기록이면 v3 로 옮김 (불러오기·서버 기록 받기)
    fitField(farm, this.tables.cropRows()) // 밭: 회수한 작물은 빼고, 없으면 기본값 (이슈 #217)
    this.best = 0
    this.curCps = 0
    this.recent = []
    this.loadBoosts() // 새 농장의 boosts 칸에서 남은 시간만큼 다시 켬 (칸에 없으면 꺼짐, 이슈 #179)
    this.expired = new Set()
    this.expFrac = 0.0
    this.coinFrac = new Map()
  }

  /** 같이 치는 기기: 서버 기록(공유 농장)으로 바꿉니다 (파이썬 Controller.apply_mirror 의 게임 쪽). 이 기기의 초당 횟수·최고 기록·
   * 최근 입력·마지막 입력 시각은 그대로 두고(20초마다 0 으로 돌아가지 않게), pending(이 기기에서 쳤지만 아직 서버 기록에 없는 키 입력)은
   * remoteInput 으로 더해 화면에만 보입니다 (같이 치는 기기의 기록은 올리지 않음) */
  mirror(total: number, farm: Farm, pending = 0): void {
    const { best, curCps, lastPress, lastPressMono } = this
    const recent = this.recent
    this.replace(total, farm)
    this.tableMoved = null // 같이 치는 기기는 레벨디자인 옮기기를 안내하지 않음 (주 기기가 옮겨 올림)
    this.best = best
    this.curCps = curCps
    this.lastPress = lastPress
    this.lastPressMono = lastPressMono
    this.recent = recent
    if (pending > 0) this.remoteInput(pending, 0)
  }

  /** 기록 초기화: 총 횟수, 최고 기록, 농장, 부스터를 처음으로 */
  reset(): void {
    this.replace(0, newFarm(this.tables.cropRows()))
  }

  // ----- 스킨·글꼴 고르기 -----
  /** 산 스킨(기간 중인 기간제 포함)을 고릅니다. 못 쓰는 스킨이면 null, 바뀌었으면 true, 이미 그 스킨이면 false */
  selectSkin(id: string): boolean | null {
    if (!this.owns('skin', id) || this.tables.get('skin', id) === undefined) return null
    const changed = this.farm.skin !== id
    this.farm.skin = id
    return changed
  }

  /** 산 글꼴을 고릅니다. 못 쓰는 글꼴이면 null, 바뀌었으면 true, 이미 그 글꼴이면 false */
  selectFont(id: string): boolean | null {
    if (!this.farm.fonts.includes(id) || this.tables.get('font', id) === undefined) return null
    const changed = this.farm.font !== id
    this.farm.font = id
    return changed
  }

  // ----- 뽑기 / 동물 칸 (보석) -----
  buySlot(): boolean {
    const price = this.slotPrice()
    if (price === null || this.gems < price) return false
    this.gems -= price
    this.farm.animal_slots += 1
    return true
  }

  buyWalkSlot(): boolean {
    const price = this.walkSlotPrice()
    if (price === null || this.gems < price) return false
    this.gems -= price
    this.farm.walk_slots += 1
    return true
  }

  /** 뽑기 1회 가격(보석): GACHA_COST x 뽑기 가격 배율을 반올림(0.5 는 올림), 1보다 작게 하지 않음 */
  gachaCost(): number {
    const r = this.rates.gacha_cost
    if (r === 1) return GACHA_COST
    return Math.max(1, Math.floor(GACHA_COST * r + 0.5 + 1e-9))
  }

  /** 뽑기에서 동물이 나올 확률 (서버 값 그대로) */
  animalChance(): number {
    return this.rates.gacha_animal
  }

  /** 뽑기에서 보석(GACHA_GEMS 개)이 나올 확률: 동물이 안 나온 나머지(1 - 동물 확률)를 코인 : 보석 = COIN_GEM_SPLIT 로 나눈
   * 보석 몫. 기본 0.8 x 1/8 = 10%. 나머지는 코인 */
  gachaGemChance(): number {
    const [coin, gem] = COIN_GEM_SPLIT
    return (Math.max(0.0, 1.0 - this.animalChance()) * gem) / (coin + gem)
  }

  /** 뽑기 결과 확률 [동물, 코인, 보석]. 셋을 더하면 1 */
  gachaOdds(): [number, number, number] {
    const a = this.animalChance()
    const g = this.gachaGemChance()
    return [a, Math.max(0.0, 1.0 - a - g), g]
  }

  /** 뽑기에서 코인이 나왔을 때 받는 코인: 1,000타당 수입 x GACHA_COIN_RATIO x 뽑기 코인 배율 (읽기 쉬운 값으로).
   * rate 를 주면 서버 배율 대신 그 배율로 셉니다 */
  gachaCoins(rate: number | null = null): number {
    const r = rate ?? this.rates.gacha_coin
    return roundPrice(this.incomePer1000() * GACHA_COIN_RATIO * r)
  }

  /** 보석을 뺀 뒤의 뽑기 한 번. 난수 하나로 [0, 동물) 동물, [1 - 보석, 1) 보석, 그 사이는 코인.
   * 뽑을 동물이 없으면(모두 숨김) 동물 몫도 코인입니다 */
  private roll(): PullResult {
    const r = this.rng.random()
    const pool = gachaPool(this.animals) // 숨긴 펫은 뽑기에서 빠짐
    if (pool.length && r < this.animalChance()) {
      const aid = this.rng.choices(pool, pool.map((a) => a.weight ?? 1.0)).id
      const n = this.gainAnimal(aid)
      return { kind: 'animal', id: aid, count: n }
    }
    if (r >= 1.0 - this.gachaGemChance()) {
      this.earnGems(GACHA_GEMS)
      return { kind: 'gem', amount: GACHA_GEMS }
    }
    const amount = this.gachaCoins()
    this.earnCoins(amount)
    return { kind: 'coin', amount }
  }

  /** 뽑기 1회. {kind: 'animal', id, count} / {kind: 'coin', amount} / {kind: 'gem', amount}, 보석이 모자라면 null */
  doPull(): PullResult | null {
    const res = this.doPulls(1)
    return res ? res[0] : null
  }

  /** 뽑기 n회를 한 번에 (연속 뽑기는 GACHA.MULTI_PULL 회). 가격(gachaCost() x n)이 모자라거나 n < 1 이면 아무것도 바꾸지 않고 null,
   * 아니면 먼저 다 빼고 1회와 같은 규칙으로 n번 뽑은 결과 목록(뽑은 순서) */
  doPulls(n: number): PullResult[] | null {
    const k = pyInt(n) ?? 0
    const cost = this.gachaCost() * k
    if (k < 1 || this.gems < cost) return null
    this.gems -= cost
    const out: PullResult[] = []
    for (let i = 0; i < k; i++) out.push(this.roll())
    this.questAdd('gacha', k) // 일일 퀘스트 '뽑기': 뽑은 횟수 (10연속은 10)
    return out
  }

  /** 중복 동물을 한 마리씩만 남기고 보석으로 바꿉니다 (보상은 dupReward). 바꾼 중복 수 */
  exchangeDups(): number {
    const dup = this.dupCount()
    if (!dup) return 0
    const reward = this.dupReward()
    for (const k of Object.keys(this.farm.animals)) this.farm.animals[k] = 1 // 평생 얻은 수(life.animals)는 그대로
    this.earnGems(reward)
    return dup
  }

  /** 동물을 켜거나 끕니다. walk: true 면 걷는 칸(walk_on), false 면 화면 안 칸(animal_on).
   * 켜져 있으면 끄고('off'), 꺼져 있으면 칸이 남았을 때만 켭니다('on', 가득 찼으면 'full'). 가지지 않은 동물은 null.
   * 칸이 가득 찼는데 목록에 없는 동물이 칸을 차지하고 있으면 그 칸을 비우고 켭니다 (가진 기록은 그대로). */
  toggleAnimal(walk: boolean, aid: string): 'on' | 'off' | 'full' | null {
    const on = walk ? this.farm.walk_on : this.farm.animal_on
    const i = on.indexOf(aid)
    if (i >= 0) {
      on.splice(i, 1)
      return 'off'
    }
    const animals = this.farm.animals
    if ((hasOwn(animals, aid) ? animals[aid] : 0) <= 0) return null
    const slots = walk ? this.farm.walk_slots : this.farm.animal_slots
    if (on.length >= slots) {
      const known = new Set(this.animals.map((a) => a.id))
      const keep = on.filter((k) => known.has(k))
      on.splice(0, on.length, ...keep)
    }
    if (on.length >= slots) return 'full'
    on.push(aid)
    return 'on'
  }
}
