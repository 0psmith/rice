// 순위 화면 글자 (화면 없이 계산만). 파이썬 view/online.py 의 순위 부분(rank_cells, period_cells, 기간 글, 내 기록 줄)을 옮겼습니다.
// 정답은 파이썬 scripts/web_view_golden.py 가 만든 test/golden_view/ranking.json (test/ranking.test.ts 가 비교).
// 날짜는 'YYYY-MM-DD' 글자 (net/social.ts).
import { fmt } from '../core/fmt'
import { pyInt, pyTruthy } from '../core/farm'
import { type MyPeriod, type Period, SEASON, type SeasonInfo, dayDate, dayText, parseDay } from '../net/social'

/** 누적(레벨·총 입력 순위)과 서버 period_leaderboard 의 네 기간 */
export const TOTAL = 'total'
export type RankTab = typeof TOTAL | typeof SEASON | Period
export const PERIOD_TABS: readonly [RankTab, string][] = [
  [TOTAL, '누적'],
  [SEASON, '이번 시즌'],
  ['day', '오늘'],
  ['week', '이번 주'],
  ['month', '이번 달'],
]
export const PERIOD_NAMES: Record<string, string> = { season: '이번 시즌', day: '오늘', week: '이번 주', month: '이번 달' }
/** back = 1 */
export const PREV_NAMES: Record<string, string> = { day: '어제', week: '지난주', month: '지난달' }
export const PERIOD_EMPTY = '아직 이 기간에 친 기록이 없어요.'
/** 전체 / 친구 */
export const SCOPE_TABS: readonly ['all' | 'friends', string][] = [
  ['all', '전체'],
  ['friends', '친구'],
]
const WEEKDAYS = '월화수목금토일'

/** 파이썬 int(v or 0) (못 바꾸면 0) */
function int0(v: unknown): number {
  return pyInt(pyTruthy(v) ? v : 0) ?? 0
}

/** 날짜 글자 (뒤에 시각이 붙어도 됨) -> 'YYYY-MM-DD' 또는 null (파이썬 _as_day) */
function asDay(v: unknown): string | null {
  return parseDay(v)
}

function addDays(day: string, n: number): string {
  const d = dayDate(day)
  d.setUTCDate(d.getUTCDate() + n)
  return dayText(d)
}

/** 월요일 0 ~ 일요일 6 */
function weekday(day: string): number {
  return (dayDate(day).getUTCDay() + 6) % 7
}

/** 순위표 한 줄의 칸 글자: [순위, 닉네임, 레벨, 총 입력, 동물] */
export function rankCells(row: Record<string, unknown>): [string, string, string, string, string] {
  return [
    `${int0(row.rank)}`,
    String(pyTruthy(row.nickname) ? row.nickname : '?'),
    `Lv. ${pyInt(pyTruthy(row.level) ? row.level : 1) ?? 1}`,
    `${fmt(int0(row.total))}회`,
    `동물 ${int0(row.animal_count)}`,
  ]
}

/** 기간에 친 수: 1234 -> '1,234번' */
export function pressesText(n: unknown): string {
  return `${Math.max(int0(n), 0).toLocaleString('en-US')}번`
}

/** 기간 순위표 한 줄의 칸 글자: [순위, 닉네임, 레벨, 그 기간에 친 수] */
export function periodCells(row: Record<string, unknown>): [string, string, string, string] {
  return [
    `${int0(row.rank)}`,
    String(pyTruthy(row.nickname) ? row.nickname : '?'),
    `Lv. ${pyInt(pyTruthy(row.level) ? row.level : 1) ?? 1}`,
    pressesText(row.presses),
  ]
}

/** 기간 [시작, 끝) (서버 private.period_range 와 같은 규칙: 주는 월요일 시작). 모르는 기간이면 null */
export function periodRange(period: string, today: unknown, back = 0): [string, string] | null {
  const t = asDay(today)
  const b = int0(back)
  if (t === null) return null
  if (period === 'day') {
    const s = addDays(t, -b)
    return [s, addDays(s, 1)]
  }
  if (period === 'week') {
    const s = addDays(t, -(weekday(t) + 7 * b))
    return [s, addDays(s, 7)]
  }
  if (period === 'month') {
    const d = dayDate(t)
    let m = d.getUTCFullYear() * 12 + d.getUTCMonth() - b
    const first = (k: number) => dayText(new Date(Date.UTC(Math.floor(k / 12), k % 12, 1)))
    const s = first(m)
    m += 1
    return [s, first(m)]
  }
  return null
}

/** '12월 4일' (weekday 면 '12월 4일(금)') */
export function dayLabel(day: string, withWeekday = false): string {
  const d = dayDate(day)
  return `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일` + (withWeekday ? `(${WEEKDAYS[weekday(day)]})` : '')
}

/** 기간 글: 하루 '12월 4일', 주 '11월 30일(월) ~ 12월 6일(일)', 달 '12월'. 날짜를 모르면 '' */
export function rangeText(period: string, dFrom: unknown, dTo: unknown): string {
  const a = asDay(dFrom)
  const b = asDay(dTo)
  if (a === null || b === null || b <= a) return ''
  const last = addDays(b, -1)
  if (period === 'month' && a.endsWith('-01') && b.endsWith('-01')) return `${dayDate(a).getUTCMonth() + 1}월`
  if (a === last) return dayLabel(a)
  if (period === 'week') return `${dayLabel(a, true)} ~ ${dayLabel(last, true)}`
  return `${dayLabel(a)} ~ ${dayLabel(last)}`
}

/** '이번 주' / 지난번이면 '지난주' */
export function periodTitle(period: string, back = 0): string {
  return (back ? PREV_NAMES : PERIOD_NAMES)[period] ?? ''
}

/** 순위표 위의 기간 한 줄: '이번 주 · 11월 30일(월) ~ 12월 6일(일)' */
export function periodHead(period: string, back: number, dFrom: unknown, dTo: unknown): string {
  const rng = rangeText(period, dFrom, dTo)
  return rng ? `${periodTitle(period, back)} · ${rng}` : periodTitle(period, back)
}

/** 이번 시즌 순위표 위의 한 줄: '겨울 시즌 · 12월 1일부터' (시작일은 시즌 정보 > 순위 줄의 d_from) */
export function seasonHead(season: Partial<SeasonInfo> | null | undefined, dFrom: unknown = null): string {
  const s = season ?? {}
  const name = s.name || PERIOD_NAMES[SEASON]
  const start = asDay(s.start_day) ?? asDay(dFrom)
  return start ? `${name} · ${dayLabel(start)}부터` : name
}

/** 지난번 보기 버튼이 있는 기간인지 (오늘·이번 주·이번 달) */
export function hasBack(period: string): boolean {
  return Object.hasOwn(PREV_NAMES, period)
}

/** 지난번 / 이번 바꾸기 버튼 글 */
export function backButtonText(period: string, back: number): string {
  return back ? `${PERIOD_NAMES[period] ?? ''} ▶` : `◀ ${PREV_NAMES[period] ?? ''}`
}

/** 내 기록 한 줄: '오늘 1,234번 · 이번 주 5,678번 · 이번 달 9,999번'. 없으면 '' */
export function myPeriodsText(mine: Partial<Record<Period, Partial<MyPeriod>>> | null | undefined): string {
  if (!mine || !Object.keys(mine).length) return ''
  return (['day', 'week', 'month'] as const).map((p) => `${PERIOD_NAMES[p]} ${pressesText(mine[p]?.presses)}`).join(' · ')
}
