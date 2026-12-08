// 웹이 읽는 숫자 파일(game-data.json)을 타입을 붙여 내보냅니다.
// 이 파일의 값은 파이썬에서 scripts/export_web_data.py 로 뽑은 것이라 손으로 고치지 않습니다.
// 숫자나 표를 바꾸려면 파이썬 원본을 고치고 그 스크립트를 다시 돌립니다.
import raw from '../data/game-data.json'

/** 작물 표의 한 줄 (core/content.py 의 내장 작물). name 은 농장 저장 키, levels 는 [코인, 필요한 횟수] 목록 */
export interface CropRow {
  id: string
  name: string
  unlock: number
  price: number
  steps: number[]
  levels: number[][]
  /** 그림 칸(seed, growing, harvest) -> resources/ 기준 상대 경로 */
  files: Record<string, string | null>
}

/** 서버 콘텐츠 검사·합치기 규칙 (core/content.py). *_RE 는 파이썬 정규식 글자 그대로 */
export interface ContentConsts {
  ACTIVE: string
  HIDDEN: string
  SLOTS: Record<string, string[]>
  REQUIRED: Record<string, string[]>
  COLOR_KEYS: string[]
  MAX_PRICE: number
  MAX_NAME: number
  MAX_CROP_NAME: number
  MAX_LEVELS: number
  MAX_STEP: number
  FPS_RANGE: number[]
  SCALE_RANGE: number[]
  PIXEL_RANGE: number[]
  EFFECT_GROUPS: string[]
  STAGE_SLOTS: (string | null)[]
  ID_RE: string
  FILE_RE: string
  COLOR_RE: string
  SPROUT_FILE: string
}

/** 서버 펫 행 읽기 규칙 (net/pets.py). *_RE 는 파이썬 정규식 글자 그대로 */
export interface PetConsts {
  MOTIONS: string[]
  SHEET: string
  ACTIVE: string
  HIDDEN: string
  ID_RE: string
  FILE_RE: string
  SHEET_RE: string
}

/** 내장 콘텐츠 한 줄 (스킨·효과·글꼴): 정보와 그림 칸(resources/ 기준 상대 경로, 파일이 없으면 null) */
export interface BundledRow {
  id: string
  data: Record<string, unknown>
  files: Record<string, string | null>
}

/** 내장 펫 한 줄 (resources/animals/animals.json) */
export interface AnimalRow {
  id: string
  name: string
  weight: number
  fps?: Record<string, number>
  frames?: Record<string, number>
}

/** 농장 기록을 정리할 때 쓰는 숫자 */
export interface FarmConsts {
  COUNT_MAX: number
  UNKNOWN_CROP_NAME: number
  SEASON_KEEP: string[]
  ID_RE: string
  DEV_MARKS: string[]
  COUNT_KEYS: string[]
  ARCADE_DAY_RE: string
  /** 농장 arcade.by_game 의 게임 id 모양 (파이썬 farm.ARCADE_GAME_RE, fullmatch) */
  ARCADE_GAME_RE: string
  /** by_game 이 없는 예전 기록의 보석을 모두 이 게임으로 번 것으로 읽음 (파이썬 farm.LEGACY_ARCADE_GAME) */
  LEGACY_ARCADE_GAME: string
  /** 농장 basket.crops[].n 의 레벨 열쇠 모양 (파이썬 farm.BASKET_LEVEL_RE, fullmatch) */
  BASKET_LEVEL_RE: string
  /** 농장 life 의 {이름: 정수} 칸 (파이썬 farm.LIFE_MAPS: 작물별 수확 수, 동물별 얻은 수) */
  LIFE_MAPS: string[]
  /** 농장 life 의 정수 칸 (파이썬 farm.LIFE_SUMS: 얻은 코인·보석 합) */
  LIFE_SUMS: string[]
  /** 농장 boosts 의 칸 (파이썬 farm.BOOST_KINDS: 작물 부스트, 레벨 부스터) */
  BOOST_KINDS: string[]
  /** 농장 boosts 끝나는 시각(epoch 초)의 상한 (파이썬 farm.BOOST_UNTIL_MAX) */
  BOOST_UNTIL_MAX: number
  /** 농장 boosts 레벨 부스터 배수의 상한 (모양 확인용, 파이썬 farm.BOOST_MULT_MAX) */
  BOOST_MULT_MAX: number
  /** 농장 rent 의 칸 (파이썬 farm.RENT_KINDS: 기간제 스킨·효과, 이슈 #159) */
  RENT_KINDS: string[]
  /** 농장 rent 끝나는 시각(epoch 초)의 상한 (파이썬 farm.RENT_UNTIL_MAX) */
  RENT_UNTIL_MAX: number
  /** 코인 값의 상한 (바구니 작물마다의 coins, life.coins. 파이썬 farm.COIN_MAX) */
  COIN_MAX: number
  /** 농장 'table': 지금 레벨디자인 표의 판 번호 (파이썬 farm.TABLE_VERSION, 이슈 #153) */
  TABLE_VERSION: number
  /** 'table' 로 받아 두는 가장 큰 번호 (파이썬 farm.TABLE_MAX) */
  TABLE_MAX: number
  /** 농장 quest.n 의 칸·quest.seen 의 값 모양 (파이썬 farm.QUEST_NAME_RE, fullmatch) */
  QUEST_NAME_RE: string
  /** quest.seen 에 남기는 값 수 (파이썬 balance/quests.py SEEN_MAX) */
  SEEN_MAX: number
  /** 그날 센 수 quest.n 의 칸 (뽑은 횟수, 바구니에 담은 수, 판매 동작 수) */
  QUEST_COUNTERS: string[]
  /** 평생 표시 quest.seen 의 이름 (자동 수확을 가진 적 있음, 바구니를 꽉 채운 적 있음) */
  SEEN_KEYS: string[]
  /** 농장 prestige 회차 n 의 상한 (파이썬 farm.PRESTIGE_N_MAX, 이슈 #191) */
  PRESTIGE_N_MAX: number
  /** prestige.last.season 의 상한 (모양 확인용) */
  PRESTIGE_SEASON_MAX: number
  /** prestige.last.level 의 상한 (모양 확인용) */
  PRESTIGE_LEVEL_MAX: number
  /** prestige.last 의 칸 (season, level, coins, gems) */
  PRESTIGE_LAST_KEYS: string[]
}

/** 프레스티지 보상 표 (파이썬 core/balance/prestige.py, 이슈 #191). PRESTIGE_COINS: [도달 레벨(10 단위), 누적 보상 코인] */
export interface PrestigeConsts {
  PRESTIGE_COINS: [number, number][]
  PRESTIGE_STEP: number
  PRESTIGE_GEMS_PER_100: number
}

/** 레벨디자인 v1 작물 한 줄 (파이썬 core/balance/legacy_v1.py 의 CROPS_V1). levels[i] = [i+1 레벨 수확 코인, i+1 레벨로 올리는 비용] */
export interface LegacyCropRow {
  name: string
  unlock: number
  price: number
  steps: number[]
  levels: number[][]
}

/** 바구니 숫자 (core/balance/basket.py). BASKET_PRICES[i]: (BASKET_START + i x BASKET_STEP)칸에서 다음 칸으로 늘리는 코인.
 * BASKET_STAGES: [담긴 수 / 칸 이 이 값 이상, 그림 단계] (위에서부터 봄) */
export interface BasketConsts {
  BASKET_START: number
  BASKET_STEP: number
  BASKET_MAX: number
  BASKET_CURRENCY: string
  BASKET_PRICES: number[]
  BASKET_STAGES: [number, string][]
  BASKET_FULL: string
  BASKET_EMPTY: string
  BASKET_LEVEL_MAX: number
  BASKET_SANE_MAX: number
}

export interface GachaConsts {
  SLOT_START: number
  SLOT_MAX: number
  WALK_SLOT_START: number
  WALK_SLOT_MAX: number
  [name: string]: number | number[]
}

/** 뽑아 낸 값 전체 (모양은 JSON 이 정함) */
export const DATA = raw

/** 내장 작물 표 */
export const CROPS: CropRow[] = raw.crops
export const CONTENT: ContentConsts = raw.content
export const PETS: PetConsts = raw.pets
export const BUNDLED: { skin: BundledRow[]; effect: BundledRow[]; font: BundledRow[] } = {
  skin: raw.skins,
  effect: raw.effects,
  font: raw.fonts,
}
export const ANIMALS: AnimalRow[] = raw.animals
export const SERVER: { url: string; key: string; providers: string[] } = raw.server
export const FARM: FarmConsts = raw.farm
/** 레벨디자인 v1 작물 표 (v1 기록을 v2 로 옮길 때 환불 코인 셈에만 씀) */
export const LEGACY_CROPS: LegacyCropRow[] = raw.legacy_crops
export const GACHA: GachaConsts = raw.gacha
/** 농장 arcade 를 정리할 때 쓰는 숫자 */
export const ARCADE: { ARCADE_GEMS_MAX: number; CLAIMED_KEEP: number } = raw.arcade
export const BASKET: BasketConsts = raw.basket as BasketConsts
/** 프레스티지(시즌 초기화 보상) 표 */
export const PRESTIGE: PrestigeConsts = raw.prestige as PrestigeConsts
/** 기본 스킨·글꼴과 기간제 숫자 (core/balance/cosmetics.py: RENT_PRICE 기본 기간제 값, RENT_DAYS·RENT_SECS 한 번에 늘어나는 기간, 이슈 #159) */
export const DEFAULTS: {
  DEFAULT_SKIN: string
  DEFAULT_FONT: string
  RENT_PRICE: number
  RENT_DAYS: number
  RENT_SECS: number
  RENT_KINDS: string[]
} = raw.defaults
