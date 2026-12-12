// 정책 번호와 예약 적용 (파이썬 net/policy.py + net/game.py 의 game_rates). 설계: docs/plans/2026-12-04-정책-예약-적용.md.
// - head(api): policy_head() -> {version, now}. 앱은 1분마다(POLICY_CHECK_MS) 이것만 묻고, 번호가 바뀌었을 때만 나머지를 받습니다.
// - gamePolicy(api): {version, now, rates: 지금 배율, next: {rates, at} 또는 null}.
// - policySeen(api, 번호, 앱 버전): 로그인한 앱이 "이 번호까지 받았어요"를 알림. 답은 head 와 같은 모양.
// - ratesAt / nextDue: 서버 시각으로 예약을 판단하는 순수 함수.
// - 예전 서버(이 함수들이 없음, 404 / PGRST202)는 missingFunction(err) 가 true 이고, loadPolicy 가 예전처럼 game_rates 로 받습니다.
//
// 파이썬과 다른 점: 시각은 모두 epoch ms 입니다 (now, next.at, ratesAt 의 now, nextDue). 서버 시각은 clock.ts 의 CLOCK.now() 로 구합니다.
import { cleanRates, RATE_KEYS, type Rates } from '../core/rates'
import { isDict } from '../core/farm'
import { type Api, OnlineError, missingFunction } from './api'
import { CLOCK, type ServerClock, toMs } from './clock'

export { missingFunction } from './api'

/** 정책 답의 모양이 이상함 (프록시 페이지 등): 받아 둔 값을 그대로 씁니다. */
export class PolicyError extends OnlineError {
  constructor() {
    super('서버 정책 답의 모양이 이상해요')
  }
}

/** 서버 배율·초기화 번호 답의 모양이 이상함 (프록시 페이지 등): 받아 둔 값을 그대로 씁니다. */
export class GameConfigError extends OnlineError {
  constructor() {
    super('서버 배율·초기화 번호 답의 모양이 이상해요')
  }
}

export interface PolicyHead {
  /** 정책 번호 (0 이상 정수) */
  version: number
  /** 서버 시각 (epoch ms) */
  now: number
}
export interface NextRates {
  rates: Rates
  /** 적용 시각 (epoch ms) */
  at: number
}
export interface GamePolicy extends PolicyHead {
  rates: Rates
  next: NextRates | null
}
/** 정책 함수가 없는 예전 서버에서 game_rates 로 받은 것 (번호·서버 시각·예약 없음) */
export interface LegacyPolicy {
  version: null
  now: null
  rates: Rates
  next: null
}
/** loadPolicy 의 답. legacy 로 어느 쪽인지 가름 */
export type LoadedPolicy = (GamePolicy & { legacy: false }) | (LegacyPolicy & { legacy: true })

/** ratesAt / nextDue 가 읽는 모양 (GamePolicy, 받아 둔 값 모두) */
export interface PolicyLike {
  rates?: unknown
  next?: NextRates | null
}

// ---------- 답 정리 ----------
function versionOf(v: unknown): number | null {
  let n: number
  if (typeof v === 'number') n = v
  else if (typeof v === 'string' && /^\s*[+-]?\d+\s*$/.test(v)) n = Number(v)
  else return null
  return Number.isSafeInteger(n) && n >= 0 ? n : null
}

function one(d: unknown): unknown {
  return Array.isArray(d) && d.length === 1 ? d[0] : d
}

/** policy_head / policy_seen 답 -> {version: 0 이상 정수, now: epoch ms}. 모양이 이상하면 PolicyError */
export function cleanHead(d: unknown): PolicyHead {
  const x = one(d)
  if (!isDict(x)) throw new PolicyError()
  const version = versionOf(x.version)
  const now = toMs(x.now)
  if (version === null || now === null) throw new PolicyError()
  return { version, now }
}

/** 예약 하나 {rates, at} -> {rates: 일곱 칸, at: epoch ms} 또는 null (없거나 모양이 이상함) */
export function cleanNext(d: unknown): NextRates | null {
  if (!isDict(d) || !isDict(d.rates)) return null
  const at = toMs(d.at)
  if (at === null) return null
  return { rates: cleanRates(d.rates), at }
}

/** game_policy 답 -> {version, now, rates, next}. 모양이 이상하면 PolicyError (받아 둔 값을 덮지 않게) */
export function cleanPolicy(d: unknown): GamePolicy {
  const h = cleanHead(d)
  const x = one(d) as Record<string, unknown>
  if (!isDict(x.rates)) throw new PolicyError()
  return { ...h, rates: cleanRates(x.rates), next: cleanNext(x.next) }
}

// ---------- 서버에 묻기 ----------
/** RPC 를 부르고, 보낸 때·받은 때와 함께 돌려줌 (서버 시각을 맞추려고) */
async function timed(api: Api, name: string, args: Record<string, unknown> | undefined, clock: ServerClock) {
  const sent = clock.local()
  const raw = await api.rpc(name, args)
  return { raw, sent, got: clock.local() }
}

/** policy_head() (로그인 없이 됨). 서버 시각도 맞춥니다 */
export async function head(api: Api, clock: ServerClock = CLOCK): Promise<PolicyHead> {
  const { raw, sent, got } = await timed(api, 'policy_head', undefined, clock)
  const out = cleanHead(raw)
  clock.observe(out.now, sent, got)
  return out
}

/** game_policy() (로그인 없이 됨). 서버 시각도 맞춥니다 */
export async function gamePolicy(api: Api, clock: ServerClock = CLOCK): Promise<GamePolicy> {
  const { raw, sent, got } = await timed(api, 'game_policy', undefined, clock)
  const out = cleanPolicy(raw)
  clock.observe(out.now, sent, got)
  return out
}

/** policy_seen(번호, 앱 버전) (로그인한 사람만). 서버의 지금 번호 {version, now} */
export async function policySeen(api: Api, version: number, appVersion: string, clock: ServerClock = CLOCK): Promise<PolicyHead> {
  const app = String(appVersion || '').slice(0, 20) || null
  const { raw, sent, got } = await timed(api, 'policy_seen', { p_version: Math.trunc(version), p_app_version: app }, clock)
  const out = cleanHead(raw)
  clock.observe(out.now, sent, got)
  return out
}

/** 서버 배율 일곱 칸 (RPC game_rates, 로그인 없이도 됨, 예전 서버용). 칸이 하나도 없는 dict 나 dict 가 아닌 답은 GameConfigError
 * (받아 둔 값을 1로 덮지 않게). 이상한 칸은 기본값 */
export async function gameRates(api: Api): Promise<Rates> {
  const raw = await api.rpc('game_rates')
  if (!isDict(raw) || !RATE_KEYS.some((k) => Object.hasOwn(raw, k))) throw new GameConfigError()
  return cleanRates(raw)
}

/** 지금 정책 전체: game_policy 를 먼저 묻고, 그 함수가 없는 예전 서버(404 / PGRST202)면 game_rates 로 (번호·예약 없음).
 * 다른 오류는 그대로 던집니다 (닿지 않으면 NetError: 받아 둔 값 그대로 계속). 서버 시각도 맞춥니다 */
export async function loadPolicy(api: Api, clock: ServerClock = CLOCK): Promise<LoadedPolicy> {
  try {
    return { ...(await gamePolicy(api, clock)), legacy: false }
  } catch (e) {
    if (!missingFunction(e)) throw e
  }
  return { version: null, now: null, rates: await gameRates(api), next: null, legacy: true }
}

// ---------- 예약 판단 (순수) ----------
/** 그 서버 시각(ms)에 쓸 배율: 예약 시각이 지났으면 예약 배율, 아니면 지금 배율 (새 객체) */
export function ratesAt(policy: PolicyLike | null | undefined, now: number): Rates {
  const p = policy ?? {}
  const nxt = p.next
  if (nxt && now >= nxt.at) return { ...nxt.rates }
  return cleanRates(p.rates)
}

/** 아직 오지 않은 배율 예약 시각 (epoch ms) 또는 null */
export function nextDue(policy: PolicyLike | null | undefined, now: number): number | null {
  const nxt = policy?.next
  return nxt && nxt.at > now ? nxt.at : null
}
