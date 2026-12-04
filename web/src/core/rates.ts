// 서버에서 정하는 배율과 뽑기 값 (파이썬 core/balance/rates.py 의 clean_rate / clean_rates / is_default).
// 이상한 값은 그 칸의 기본값. 칸 이름·범위·기본값은 파이썬에서 뽑은 game-data.json 에서만 읽습니다 (data.ts).
import { DATA } from './data'
import { dget, isDict } from './farm'

export type RateKey = 'exp' | 'grow' | 'coin' | 'gem' | 'gacha_animal' | 'gacha_coin' | 'gacha_cost'
export type Rates = Record<RateKey, number>

/** 일곱 칸 전부 (배수 넷 + 뽑기 값 셋) */
export const RATE_KEYS = DATA.rates.RATE_KEYS as RateKey[]
/** 배수 (기본 1): exp, grow, coin, gem */
export const MULT_KEYS = DATA.rates.MULT_KEYS as RateKey[]
/** 뽑기 값: gacha_animal(확률 그대로), gacha_coin, gacha_cost */
export const GACHA_KEYS = DATA.rates.GACHA_KEYS as RateKey[]
const RANGES = DATA.rates.RATE_RANGES as Record<RateKey, number[]>
export const DEFAULT_RATES: Readonly<Rates> = Object.freeze({ ...(DATA.rates.DEFAULT_RATES as Rates) })

/** 배율 하나: 그 칸의 범위 안의 유한한 숫자면 그대로, 아니면(글자·참거짓·범위 밖) 그 칸의 기본값 */
export function cleanRate(v: unknown, key: RateKey): number {
  const [lo, hi] = RANGES[key]
  if (typeof v !== 'number' || !Number.isFinite(v) || v < lo || v > hi) return DEFAULT_RATES[key]
  return v
}

/** 일곱 칸이 다 있는 배율. 없거나 이상한 칸은 기본값 (객체가 아니면 모두 기본값) */
export function cleanRates(d: unknown): Rates {
  const out = { ...DEFAULT_RATES }
  if (!isDict(d)) return out
  for (const k of RATE_KEYS) out[k] = cleanRate(dget(d, k, DEFAULT_RATES[k]), k)
  return out
}

/** 두 배율이 칸마다 같은지 */
export function sameRates(a: Readonly<Rates>, b: Readonly<Rates>): boolean {
  return RATE_KEYS.every((k) => a[k] === b[k])
}

/** 모든 칸이 기본값이면 true */
export function isDefault(rates: unknown): boolean {
  return sameRates(cleanRates(rates), DEFAULT_RATES)
}
