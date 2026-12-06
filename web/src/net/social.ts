// 순위 (파이썬 net/social.py 의 leaderboard / period_leaderboard / my_periods / current_season 과 정리 함수).
// 서버 약속은 파이썬과 같습니다: RPC leaderboard(scope, lim), period_leaderboard(scope, period, back, lim), my_periods(), current_season().
// 전체 순위는 서버에 'global' 로 보냅니다. 기간 날짜는 한국 시각, 주는 월요일 시작, 기간은 [d_from, d_to).
// 파이썬과 다른 점: 날짜는 date 객체 대신 'YYYY-MM-DD' 글자로 둡니다 (브라우저 시간대에 흔들리지 않게). 친구 기능(찾기·요청)은 웹에 없습니다.
import { isDict, pyInt, pyStrip } from '../core/farm'
import { parseTime } from '../core/time'
import { type Api, AuthError } from './api'

export const SCOPES = ['all', 'friends'] as const
export type Scope = (typeof SCOPES)[number]
/** 기간 순위: 오늘 / 이번 주 / 이번 달 (my_periods 도 이 셋) */
export const PERIODS = ['day', 'week', 'month'] as const
export type Period = (typeof PERIODS)[number]
/** 기간 순위: 이번 시즌 (지난 시즌은 보지 않음: back 은 0만) */
export const SEASON = 'season'
export const RANK_PERIODS = [...PERIODS, SEASON] as const
export type RankPeriod = (typeof RANK_PERIODS)[number]
/** 기간 순위 back(몇 번 전 기간)의 서버 한도 */
export const BACK_MAX = 366
export const LEADERBOARD_LIMIT = 50
const KST_MS = 9 * 3600_000

export type Row = Record<string, unknown>
/** 기간 순위 한 줄 (서버 칸 그대로 + 정리한 presses, d_from, d_to) */
export type PeriodRow = Row & { presses: number; d_from: string | null; d_to: string | null }
export interface MyPeriod {
  presses: number
  d_from: string | null
  d_to: string | null
}
export interface SeasonInfo {
  id: number
  name: string
  started_at: unknown
  /** 시작한 날 (한국 시각, 'YYYY-MM-DD') */
  start_day: string | null
}

// ---------- 날짜 ----------
/** 'YYYY-MM-DD' 가 있는 날짜인지 보고 그대로, 아니면 null */
export function validDay(s: string): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s)
  if (!m) return null
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])))
  if (Number(m[1]) < 1 || d.getUTCMonth() !== Number(m[2]) - 1 || d.getUTCDate() !== Number(m[3])) return null
  return s
}

/** 날짜 글자를 UTC 0시의 Date 로 (날짜 셈용) */
export function dayDate(day: string): Date {
  return new Date(`${day}T00:00:00Z`)
}

/** UTC 0시 Date -> 'YYYY-MM-DD' */
export function dayText(d: Date): string {
  return d.toISOString().slice(0, 10)
}

/** 서버 날짜 글자('2026-12-04', 뒤에 시각이 붙어도 됨) -> 'YYYY-MM-DD'. 모르는 값이면 null (파이썬 parse_day) */
export function parseDay(value: unknown): string | null {
  if (typeof value !== 'string' || value.length < 10) return null
  return validDay(value.slice(0, 10))
}

/** 서버 시각 글자 -> 한국 시각 날짜. 시간대가 없으면 한국 시각으로 봄, 날짜만 있으면 그 날짜. 모르는 값이면 null (파이썬 kst_day) */
export function kstDay(value: unknown): string | null {
  if (typeof value !== 'string' || value.length < 10) return null
  if (value.length === 10) return parseDay(value)
  const t = parseTime(value)
  if (t === null) return null
  const hasZone = /(?:Z|[+-]\d{2}(?::?\d{2})?)$/i.test(value.slice(10))
  return dayText(new Date(t.getTime() + (hasZone ? KST_MS : 0)))
}

/** 지금 한국 시각 날짜 (서버의 기간 계산과 같은 기준). now: ms (시험용) */
export function kstToday(now: number = Date.now()): string {
  return dayText(new Date(now + KST_MS))
}

// ---------- 정리 (순수 함수) ----------
/** 횟수 칸: 0 이상 정수 (모르는 값이면 0) */
function count(value: unknown): number {
  return Math.max(pyInt(value) ?? 0, 0)
}

/** 기간 순위 한 줄 정리: presses 는 0 이상 정수, d_from / d_to 는 날짜 (모르면 null). 객체가 아니면 null */
export function cleanPeriodRow(r: unknown): PeriodRow | null {
  if (!isDict(r)) return null
  return { ...r, presses: count(r.presses), d_from: parseDay(r.d_from), d_to: parseDay(r.d_to) }
}

/** my_periods 결과 -> {day|week|month: {presses, d_from, d_to}}. 모르는 기간·이상한 줄은 뺌 */
export function cleanMyPeriods(rows: unknown): Partial<Record<Period, MyPeriod>> {
  const out: Partial<Record<Period, MyPeriod>> = {}
  for (const r of Array.isArray(rows) ? rows : []) {
    if (!isDict(r) || !(PERIODS as readonly unknown[]).includes(r.period)) continue
    const p = r.period as Period
    if (Object.hasOwn(out, p)) continue
    out[p] = { presses: count(r.presses), d_from: parseDay(r.d_from), d_to: parseDay(r.d_to) }
  }
  return out
}

/** current_season 결과 -> {id, name, started_at, start_day}. 줄 목록이어도 첫 줄. 없거나 이상하면 null */
export function cleanSeason(rows: unknown): SeasonInfo | null {
  const r = Array.isArray(rows) ? (rows.length ? rows[0] : null) : rows
  if (!isDict(r)) return null
  const raw = r.id
  if (typeof raw === 'boolean') return null
  const sid = typeof raw === 'number' || typeof raw === 'string' ? pyInt(raw) : null
  if (sid === null || sid < 1) return null
  const name = typeof r.name === 'string' ? pyStrip(r.name) : ''
  return { id: sid, name: name || `시즌 ${sid}`, started_at: r.started_at ?? null, start_day: kstDay(r.started_at) }
}

// ---------- 서버 ----------
/** 순위 묻기. userId: 지금 로그인한 사람 (없으면 로그인 필요 오류) */
export class Social {
  constructor(
    private readonly api: Api,
    private readonly userId: () => string | null,
  ) {}

  private needLogin(): void {
    if (!this.userId()) throw new AuthError(401, 'not_authenticated', 'not_authenticated')
  }

  /** 누적 순위표 [{rank, user_id, nickname, level, total, animal_count, skin}] */
  async leaderboard(scope: Scope = 'all', limit = LEADERBOARD_LIMIT): Promise<Row[]> {
    if (!SCOPES.includes(scope)) throw new Error(`scope 는 ${SCOPES.join(', ')} 중 하나예요`)
    this.needLogin()
    const rows = await this.api.rpc('leaderboard', { scope: scope === 'all' ? 'global' : scope, lim: Math.trunc(limit) })
    return (Array.isArray(rows) ? rows : []).filter(isDict)
  }

  /** 기간 순위표 (그 기간에 친 수 순, 0 인 사람은 빠짐). back: 0 = 이번, 1 = 지난번 (시즌은 0만) */
  async periodLeaderboard(scope: Scope = 'all', period: RankPeriod = 'day', back = 0, limit = LEADERBOARD_LIMIT): Promise<PeriodRow[]> {
    if (!SCOPES.includes(scope)) throw new Error(`scope 는 ${SCOPES.join(', ')} 중 하나예요`)
    if (!(RANK_PERIODS as readonly string[]).includes(period)) throw new Error(`period 는 ${RANK_PERIODS.join(', ')} 중 하나예요`)
    if (!Number.isInteger(back) || back < 0 || back > BACK_MAX) throw new Error(`back 은 0~${BACK_MAX} 정수예요`)
    if (period === SEASON && back !== 0) throw new Error('시즌 순위는 이번 시즌(back 0)만 볼 수 있어요')
    this.needLogin()
    const rows = await this.api.rpc('period_leaderboard', {
      scope: scope === 'all' ? 'global' : scope,
      period,
      back,
      lim: Math.trunc(limit),
    })
    return (Array.isArray(rows) ? rows : []).map(cleanPeriodRow).filter((r): r is PeriodRow => r !== null)
  }

  /** 내 오늘·이번 주·이번 달 친 수 */
  async myPeriods(): Promise<Partial<Record<Period, MyPeriod>>> {
    this.needLogin()
    return cleanMyPeriods(await this.api.rpc('my_periods'))
  }

  /** 지금 시즌 (로그인하지 않아도 됨). 시즌을 모르는 예전 서버면 ApiError */
  async currentSeason(): Promise<SeasonInfo | null> {
    return cleanSeason(await this.api.rpc('current_season'))
  }
}
