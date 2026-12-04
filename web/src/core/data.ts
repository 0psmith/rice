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
export const FARM: FarmConsts = raw.farm
export const GACHA: GachaConsts = raw.gacha
export const ARCADE: { ARCADE_GEMS_MAX: number; CLAIMED_KEEP: number } = raw.arcade
export const DEFAULTS: { DEFAULT_SKIN: string; DEFAULT_FONT: string } = raw.defaults
