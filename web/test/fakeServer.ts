// 시험용 가짜 서버: 메모리 안에서 PostgREST 표·RPC 를 흉내 내고, 오류도 진짜처럼 {code, message, details} 모양으로 던집니다.
// 파이썬 tests/online_fake.py (FakeCloud) 의 규칙을 그대로 옮겼고, 서버 마이그레이션에 있는 규칙(저장 막기)을 몇 가지 더했습니다.
// 진짜 서버에는 닿지 않습니다. 웹의 서버 일(net/policy, net/feeds, net/auth, 앞으로의 동기화)은 Api(src/net/api.ts)만 받으므로
// `new FakeServer().api(사용자)` 를 그대로 넣어 시험합니다.
//
// 쓰는 법
//   const srv = new FakeServer({ now: fakeLocalClock })      // now: 이 컴퓨터 시계(ms) 흉내. 서버 시계 = now() + srv.timeShift
//   srv.addUser('u1', '쌀먹왕')                                // 사용자 (닉네임 없으면 프로필 없음 = 처음 로그인)
//   const api = srv.api('u1')                                  // 로그인한 사람의 통로. srv.api() 는 로그인 안 한 사람(익명)
//   srv.putContent(...) / srv.putPet(...) / srv.bump() / srv.startSeason()   // 서버 안의 일
//
// 표 (읽기 select / 쓰기 update·upsert): saves, press_inbox(보석 gems 포함), content, pets, app_config.
//   saves·press_inbox 는 본인 줄만 보이고(RLS), content·pets 는 누구나 읽고, app_config 는 로그인한 사람만 읽습니다.
//   없는 열을 고르면 400(42703), 쓰면 400(PGRST204) — 보석 열이 없는 예전 서버는 oldGems, 예약 열(effective_at·prev)이 없는
//   예전 서버는 oldContent 를 켭니다. 열을 줄이려면 `select` 의 columns 에 적은 것만 돌려줍니다.
// RPC: policy_head, game_policy, game_rates, current_season, policy_seen, push_presses(p_gems 포함, oldGems 면 p_gems 를 모름), touch_save, report_device,
//   my_profile, create_profile, leaderboard(srv.leaders), period_leaderboard(srv.periodRows), my_periods(srv.myPresses),
//   log_events(플레이 기록: srv.gameLog, 마이그레이션 20261223000000_game_log.sql 의 검사·cid 한 번만·하루 상한 3000, logFail 로 서버 오류). srv.rpcs 에 더하거나 덮어쓸 수 있고, dropPolicy() 는 정책 함수를 없앱니다(예전 서버: 404 PGRST202).
// 저장 막기 (서버 트리거, 진짜와 같은 차례: 최소 버전 -> 시즌 -> 더 새 버전): 최소 버전보다 낮음·더 새 버전을 낮은 버전이 덮음
//   = save_version_older (hint 로 둘을 가름), 시즌이 지금과 다름 = season_changed / season_invalid.
// saves·press_inbox 는 부른 사람의 줄만 보이고, user_id 필터는 줄의 칸이 아니라 부른 사람과 비교합니다. upsert 는 merge-duplicates
//   (있던 줄이면 보내지 않은 열은 그대로).
// 서버 시각: serverTime() = now() + timeShift. latency(ms) 와 tick(ms) 을 주면 요청 앞뒤로 절반씩 tick 을 불러
//   (시험이 가짜 시계를 앞으로 돌림) 왕복 시간이 있는 통신을 흉내 냅니다 (서버 시각은 그 한가운데에서 정함).
import { type Api, type Filters, type SelectOptions, NetError, apiErrorFrom } from '../src/net/api'
import { gachaProblem } from '../src/net/gameLog'
import { parseTime } from '../src/core/time'

export type Row = Record<string, unknown>

/** 서버가 raise exception 'code' 로 내는 오류 (PostgREST: 400, P0001) */
export function fail(code: string, status = 400, details?: string, hint?: string): never {
  const body: Row = { code: 'P0001', message: code }
  if (details !== undefined) body.details = details
  if (hint !== undefined) body.hint = hint
  throw apiErrorFrom(status, body)
}

/** 서버 트리거가 save_version_older 에 붙이는 안내 (마이그레이션 글 그대로: 최소 버전 / 더 새 버전이 쓴 기록) */
export const MIN_VERSION_HINT = '이 버전으로는 기록을 올릴 수 없어요. 앱을 업데이트해 주세요.'
export const VERSION_GUARD_HINT = '더 새 버전 앱이 쓴 기록이에요. 앱을 업데이트해 주세요.'

/** saves·press_inbox 의 user_id 필터: 부른 사람(uid)과 같은지 보고, 나머지 필터만 돌려줍니다 (RLS 로 본인 줄만 보이므로
 * 줄에 user_id 칸이 없어도 부른 사람 것으로 봄. 파이썬 online_fake.py 의 _get_save / _patch_save). 다른 사람이면 null */
function ownFilters(filters: Filters, uid: string | null): Filters | null {
  const { user_id: who, ...rest } = filters
  if (who !== undefined && (uid === null || who !== `eq.${uid}`)) return null
  return rest
}

const COLUMNS: Record<string, string[]> = {
  saves: ['user_id', 'farm', 'level', 'total', 'app_version', 'device_id', 'device_name', 'updated_at', 'absorbed', 'absorbed_gems', 'season'],
  press_inbox: ['user_id', 'device_id', 'device_name', 'presses', 'clicks', 'gems', 'seq', 'updated_at'],
  content: ['kind', 'id', 'data', 'files', 'status', 'sort', 'rev', 'updated_at', 'effective_at', 'prev'],
  pets: ['id', 'name', 'weight', 'status', 'fps', 'motions', 'rev', 'updated_at'],
  app_config: ['key', 'value', 'updated_at'],
}

export interface FakeUser {
  profile: Row | null
  save: Row | null
  providers: string[]
}

export interface Request {
  uid: string | null
  kind: 'rpc' | 'select' | 'update' | 'upsert'
  /** RPC 이름 또는 표 이름 */
  name: string
  args: unknown
}

export interface FakeOptions {
  /** 이 컴퓨터 시계 (ms). 서버 시계는 이것 + timeShift */
  now?: () => number
}

/** '2.8.0', 'v2.8' -> [2, 8, 0]. 버전 모양이 아니면 null (서버 private.version_parts) */
function versionParts(v: unknown): number[] | null {
  if (typeof v !== 'string') return null
  const m = /^\s*v?(\d+(?:\.\d+){0,2})\s*$/.exec(v)
  if (!m) return null
  const nums = m[1].split('.').map(Number)
  while (nums.length < 3) nums.push(0)
  return nums
}

function cmpParts(a: number[], b: number[]): number {
  for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1
  return 0
}

export class FakeServer {
  // ----- 사용자 -----
  readonly users = new Map<string, FakeUser>()
  /** 이미 쓰는 닉네임 (소문자) */
  readonly taken = new Set<string>()
  // ----- 시계 -----
  readonly local: () => number
  /** 서버 시계 = 이 컴퓨터 시계 + timeShift (ms). 예약 시각을 지나게 하려고 돌림 */
  timeShift = 0
  /** 요청 하나의 왕복 시간(ms). 0 이면 tick 을 부르지 않음 */
  latency = 0
  tick: (ms: number) => void = () => {}
  /** true 면 모든 요청이 서버에 닿지 않음 (NetError) */
  offline = false
  // ----- 정책 -----
  policyVersion = 1
  /** game_rates 의 바탕 (뽑기 칸은 기본값으로 채워서 줌) */
  rates: Row = { exp: 1, grow: 1, coin: 1, gem: 1 }
  /** 배율 예약 [{rates, at(ms)}] (at 이 지난 것은 '지금 배율') */
  rateSchedule: { rates: Row; at: number }[] = []
  seasons: { id: number; name: string; started_at: string }[] = [{ id: 1, name: '시즌 1', started_at: '2026-10-31T15:00:00+00:00' }]
  /** 시즌 때문에 거절한 기록 올리기 [사용자, 보낸 season, 지금 시즌] */
  seasonRefusals: [string, unknown, number][] = []
  /** policy_seen 으로 알린 것: 사용자 -> {version, app_version, seen_at} */
  readonly seen = new Map<string, { version: number; app_version: string | null; seen_at: number }>()
  /** policy_head 를 받은 수 */
  heads = 0
  // ----- 표 -----
  /** app_config: 키 -> 값 (로그인한 사람만 읽음). min_app_version 이 있으면 기록 올리기를 막음 */
  readonly appConfig = new Map<string, string>([['min_app_version', '2.6.0']])
  readonly content = new Map<string, Row>()
  readonly pets = new Map<string, Row>()
  /** 같이 치기 우편함: 사용자 -> 기기 -> 줄 */
  readonly inbox = new Map<string, Map<string, Row>>()
  /** content 표 읽기를 이 오류로 (서버 오류·이상한 답 흉내) */
  contentFail: Error | null = null
  /** true 면 기록 올리기 때 버전을 보는 서버 규칙(save_version_older)을 끔 */
  skipVersionGuards = false
  // ----- 예전 서버 흉내 -----
  /** 보석 열(saves.absorbed_gems, press_inbox.gems)이 없는 예전 서버 */
  oldGems = false
  /** 예약 열(content.effective_at, content.prev)이 없는 예전 서버 */
  oldContent = false
  // ----- 시험용 장치 -----
  /** 이 수만큼 push_presses 를 받아 더한 뒤 응답 대신 오류(503)를 돌려줌 (응답 잃음 흉내) */
  dropPushReply = 0
  /** 이 수만큼 saves 쓰기(update / upsert)를 해 둔 뒤 응답 대신 NetError (탭이 닫히거나 연결이 끊겨 응답을 잃음 흉내) */
  dropSaveReply = 0
  /** 받은 push_presses 인자 */
  readonly pushes: Row[] = []
  /** report_device 로 받은 것 [사용자, 인자] */
  readonly devices: [string, Row][] = []
  devicesFail = false
  /** 받은 요청 (시험이 몇 번 불렀는지 셈) */
  readonly requests: Request[] = []
  /** RPC 이름 -> 처리기. 더하거나 덮어쓸 수 있음 */
  readonly rpcs = new Map<string, (args: Row, uid: string | null) => unknown>()
  // ----- 순위 (leaderboard / period_leaderboard / my_periods, 파이썬 online_fake.py 와 같은 흉내) -----
  /** leaderboard 의 답 (그대로) */
  leaders: unknown[] = []
  /** 'global|week|0' 처럼 '범위|기간|back' -> 줄 목록 (d_from / d_to 는 서버 시각의 한국 날짜로 여기서 붙임) */
  readonly periodRows = new Map<string, Row[]>()
  /** 기간 -> 내가 그 기간(이번)에 친 수 */
  myPresses: Record<string, number> = {}
  /** period_leaderboard / my_periods 를 서버 오류(500)로 답함 */
  periodFail = false
  mineFail = false
  // ----- 플레이 기록 (log_events) -----
  /** 사용자 -> 저장한 줄 [{cid, device_id, app_version, at, kind, data, created_at(ms)}] */
  readonly gameLog = new Map<string, Row[]>()
  /** log_events 를 서버 오류(500)로 답함 */
  logFail = false
  /** 사람당 24시간 상한 (서버 3000) */
  logCap = 3000

  private lastStamp = 0

  constructor(options: FakeOptions = {}) {
    this.local = options.now ?? Date.now
    const r = this.rpcs
    r.set('my_profile', (_a, uid) => (uid === null ? null : (this.users.get(uid)?.profile ?? null)))
    r.set('create_profile', (a, uid) => this.createProfile(a, uid))
    r.set('report_device', (a, uid) => this.reportDevice(a, uid))
    r.set('push_presses', (a, uid) => this.pushPresses(a, uid))
    r.set('touch_save', (a, uid) => this.touchSave(a, uid))
    r.set('game_rates', () => this.currentRates())
    r.set('current_season', () => [{ ...this.seasons[this.seasons.length - 1] }])
    r.set('policy_head', () => this.policyHead())
    r.set('game_policy', () => this.gamePolicy())
    r.set('policy_seen', (a, uid) => this.policySeen(a, uid))
    r.set('leaderboard', (a, uid) => this.leaderboard(a, uid))
    r.set('period_leaderboard', (a, uid) => this.periodLeaderboard(a, uid))
    r.set('my_periods', (_a, uid) => this.myPeriods(uid))
    r.set('log_events', (a, uid) => this.logEvents(a, uid))
  }

  // ===== 순위 =====
  /** 서버 시각의 한국 날짜 ('YYYY-MM-DD') */
  kstToday(): string {
    return new Date(this.serverTime() + 9 * 3600_000).toISOString().slice(0, 10)
  }

  /** 서버 private.period_range 흉내: [시작, 끝) (주는 월요일 시작, 시즌은 그 시즌 시작일 ~ 다음 시즌 시작일 또는 내일). 모르면 null */
  periodRange(period: unknown, back: number): [string, string] | null {
    const day = (d: Date) => d.toISOString().slice(0, 10)
    const t = new Date(`${this.kstToday()}T00:00:00Z`)
    const plus = (d: Date, n: number) => new Date(d.getTime() + n * 86400_000)
    if (period === 'day') {
      const s = plus(t, -back)
      return [day(s), day(plus(s, 1))]
    }
    if (period === 'week') {
      const s = plus(t, -(((t.getUTCDay() + 6) % 7) + 7 * back))
      return [day(s), day(plus(s, 7))]
    }
    if (period === 'month') {
      const m = t.getUTCFullYear() * 12 + t.getUTCMonth() - back
      return [day(new Date(Date.UTC(Math.floor(m / 12), m % 12, 1))), day(new Date(Date.UTC(Math.floor((m + 1) / 12), (m + 1) % 12, 1)))]
    }
    if (period === 'season') {
      const i = this.seasons.length - 1 - back
      if (i < 0) return null
      const kst = (iso: string) => day(new Date(Date.parse(iso) + 9 * 3600_000))
      const next = this.seasons[i + 1]
      return [kst(this.seasons[i].started_at), next ? kst(next.started_at) : day(plus(t, 1))]
    }
    return null
  }

  private leaderboard(a: Row, uid: string | null): unknown[] {
    if (uid === null) fail('not_logged_in')
    if (a.scope !== 'global' && a.scope !== 'friends') fail('scope_invalid')
    return structuredClone(this.leaders)
  }

  private periodLeaderboard(a: Row, uid: string | null): Row[] {
    if (uid === null) fail('not_logged_in')
    const scope = a.scope
    const back = a.back ?? 0
    if (scope !== 'global' && scope !== 'friends') fail('scope_invalid')
    if (typeof back !== 'number' || !Number.isInteger(back) || back < 0 || back > 366) fail('period_invalid')
    const range = this.periodRange(a.period, back)
    if (range === null) fail('period_invalid')
    if (this.periodFail) throw apiErrorFrom(500, { message: '서버 오류 흉내' })
    const lim = Math.min(Math.max(Number(a.lim) || 50, 1), 100)
    const rows = (this.periodRows.get(`${scope}|${a.period}|${back}`) ?? []).slice(0, lim)
    return rows.map((r) => ({ ...r, d_from: range[0], d_to: range[1] }))
  }

  private myPeriods(uid: string | null): Row[] {
    if (uid === null) fail('not_logged_in')
    if (this.mineFail) throw apiErrorFrom(500, { message: '서버 오류 흉내' })
    return ['day', 'week', 'month'].map((p) => {
      const [f, t] = this.periodRange(p, 0) as [string, string]
      return { period: p, presses: this.myPresses[p] ?? 0, d_from: f, d_to: t }
    })
  }

  // ===== 플레이 기록 =====
  /** 사용자의 저장된 플레이 기록 (저장한 순서) */
  logRows(uid: string): Row[] {
    return this.gameLog.get(uid) ?? []
  }

  /** 서버 log_events 와 같은 규칙: 1~20줄, 줄 모양(private.game_log_row_ok)이 하나라도 틀리면 통째로 game_log_invalid,
   * 같은 (사용자, cid) 는 건너뜀, 24시간에 logCap 줄을 넘으면 통째로 game_log_limit. 새로 저장한 줄 수 */
  private logEvents(a: Row, uid: string | null): number {
    if (uid === null) fail('not_logged_in')
    if (this.logFail) throw apiErrorFrom(500, { message: '서버 오류 흉내' })
    const rows = a.p_rows
    if (!Array.isArray(rows) || rows.length < 1 || rows.length > 20) fail('game_log_invalid')
    const kinds = ['gacha', 'buy', 'sell', 'exchange', 'mail', 'arcade', 'sync', 'season', 'import', 'reset', 'revert', 'debug']
    const isObj = (v: unknown): v is Row => v !== null && typeof v === 'object' && !Array.isArray(v)
    const optText = (v: unknown, max: number) => v === undefined || v === null || (typeof v === 'string' && v.length <= max)
    for (const r of rows) {
      const ok =
        isObj(r) &&
        Object.keys(r).every((k) => ['cid', 'device_id', 'app_version', 'at', 'kind', 'data'].includes(k)) &&
        typeof r.cid === 'string' &&
        /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(r.cid) &&
        optText(r.device_id, 100) &&
        optText(r.app_version, 32) &&
        typeof r.at === 'string' &&
        parseTime(r.at) !== null &&
        typeof r.kind === 'string' &&
        kinds.includes(r.kind) &&
        isObj(r.data) &&
        JSON.stringify(r.data).length <= 2048 &&
        (r.kind !== 'gacha' || gachaProblem(r.data) === null)
      if (!ok) fail('game_log_invalid')
    }
    const now = this.serverTime()
    const have = this.gameLog.get(uid) ?? []
    const used = have.filter((x) => (x.created_at as number) > now - 86400_000).length
    const seen = new Set(have.map((x) => x.cid))
    const added: Row[] = []
    for (const r of rows as Row[]) {
      if (seen.has(r.cid)) continue
      seen.add(r.cid)
      added.push({ ...r, created_at: now })
    }
    if (used + added.length > this.logCap) fail('game_log_limit')
    this.gameLog.set(uid, [...have, ...added])
    return added.length
  }

  // ===== 사용자 =====
  addUser(uid: string, nickname: string | null = null, role = 'user', providers: string[] = ['google'], save: Row | null = null): FakeUser {
    const profile = nickname === null ? null : { user_id: uid, nickname, role, public_rank: true }
    const u: FakeUser = { profile, save, providers }
    this.users.set(uid, u)
    if (nickname) this.taken.add(nickname.toLowerCase())
    return u
  }

  /** 로그인한 사람(uid)의 통로. uid 가 없으면 익명 */
  api(uid: string | null = null): Api {
    const call = <T>(req: Request, fn: () => T): Promise<T> => this.run(req, fn)
    return {
      rpc: (name, args = {}) => call({ uid, kind: 'rpc', name, args }, () => this.doRpc(name, structuredClone(args), uid)),
      select: (table, columns = '*', options = {}) =>
        call({ uid, kind: 'select', name: table, args: { columns, ...options } }, () => this.doSelect(table, columns, options, uid)),
      update: (table, values, filters, options = {}) =>
        call({ uid, kind: 'update', name: table, args: { values, filters } }, () => {
          if (Object.keys(filters).length === 0) throw new Error('update 에는 필터가 필요해요')
          return this.doUpdate(table, structuredClone(values), filters, uid, options.returning !== false)
        }),
      upsert: (table, rows, options = {}) =>
        call({ uid, kind: 'upsert', name: table, args: { rows, ...options } }, () =>
          this.doUpsert(table, structuredClone(Array.isArray(rows) ? rows : [rows]), uid, options.returning !== false),
        ),
    }
  }

  /** 요청 하나: 기록, 왕복 시간의 앞 절반, 처리, 뒤 절반 */
  private async run<T>(req: Request, fn: () => T): Promise<T> {
    this.requests.push(req)
    if (this.offline) throw new NetError()
    if (this.latency) this.tick(this.latency / 2)
    try {
      const out = structuredClone(fn())
      if (this.dropSaveReply > 0 && req.name === 'saves' && (req.kind === 'update' || req.kind === 'upsert')) {
        this.dropSaveReply--
        throw new NetError() // 서버에는 썼지만 응답이 오지 않음
      }
      return out
    } finally {
      if (this.latency) this.tick(this.latency / 2)
    }
  }

  /** 시험 편의: 이 이름의 요청을 받은 수 */
  count(kind: Request['kind'], name: string): number {
    return this.requests.filter((r) => r.kind === kind && r.name === name).length
  }

  // ===== 시각 =====
  serverTime(): number {
    return this.local() + this.timeShift
  }

  /** 서버 시각 글자 (ISO, UTC) */
  iso(ms: number = this.serverTime()): string {
    return new Date(ms).toISOString()
  }

  /** updated_at 용 시각: 부를 때마다 조금씩이라도 늘어남 (비교해서 고치기 확인용) */
  private stamp(): string {
    this.lastStamp = Math.max(this.serverTime(), this.lastStamp + 1)
    return this.iso(this.lastStamp)
  }

  // ===== 정책 =====
  bump(): void {
    this.policyVersion += 1
  }

  /** 예전 서버 흉내: 정책 함수가 없음 (404 PGRST202) */
  dropPolicy(): void {
    for (const name of ['policy_head', 'game_policy', 'policy_seen']) this.rpcs.delete(name)
  }

  /** 지금 배율: 지난 예약 중 가장 늦은 것, 없으면 rates (뽑기 칸은 기본값으로 채움) */
  currentRates(): Row {
    const now = this.serverTime()
    const base: Row = { gacha_animal: 0.2, gacha_coin: 1, gacha_cost: 1, ...this.rates }
    const due = this.rateSchedule.filter((r) => r.at <= now)
    if (due.length) Object.assign(base, due.reduce((a, b) => (b.at > a.at ? b : a)).rates)
    return base
  }

  rateNext(): { rates: Row; at: number } | null {
    const now = this.serverTime()
    const ahead = this.rateSchedule.filter((r) => r.at > now).sort((a, b) => a.at - b.at)
    return ahead[0] ?? null
  }

  private policyHead(): Row {
    this.heads += 1
    return { version: this.policyVersion, now: this.iso() }
  }

  private gamePolicy(): Row {
    const nxt = this.rateNext()
    return {
      now: this.iso(),
      version: this.policyVersion,
      rates: this.currentRates(),
      next: nxt === null ? null : { rates: { ...nxt.rates }, at: this.iso(nxt.at) },
    }
  }

  private policySeen(a: Row, uid: string | null): Row {
    if (uid === null) fail('not_logged_in')
    const v = a.p_version
    const app = typeof a.p_app_version === 'string' && a.p_app_version.trim() ? a.p_app_version.trim() : null
    if (typeof v !== 'number' || !Number.isInteger(v) || v < 0 || v > this.policyVersion || (app !== null && app.length > 20)) {
      fail('policy_invalid')
    }
    this.seen.set(uid, { version: v, app_version: app, seen_at: this.serverTime() })
    return { version: this.policyVersion, now: this.iso() }
  }

  get season(): number {
    return this.seasons[this.seasons.length - 1].id
  }

  /** 새 시즌을 시작합니다 (서버 admin_start_season 흉내: 기록·우편함은 그대로, 번호만). 새 번호 */
  startSeason(name?: string): number {
    const id = this.season + 1
    this.seasons.push({ id, name: name ?? `시즌 ${id}`, started_at: this.iso() })
    this.bump()
    return id
  }

  // ===== 콘텐츠·펫 (서버 안의 일: 검사 없이 바로 넣음) =====
  /** content 행을 바로 넣습니다. files: {칸: 경로 | {path, sha, w, h, bytes}}, at: 적용 시각(ms, 생략하면 이미 적용됨), prev: 그 전 모습.
   * 정책 번호가 오릅니다. 넣은 행 */
  putContent(
    kind: string,
    id: string,
    data: object,
    files: Record<string, string | Row> = {},
    options: { status?: string; sort?: number; rev?: number; at?: number; prev?: object | null } = {},
  ): Row {
    const entries = Object.fromEntries(Object.entries(files).map(([slot, f]) => [slot, typeof f === 'string' ? { path: f } : f]))
    const row: Row = {
      kind,
      id,
      data: { ...data },
      files: entries,
      status: options.status ?? 'active',
      sort: options.sort ?? 0,
      rev: options.rev ?? 1,
      updated_at: this.stamp(),
      prev: options.prev ?? null,
      effective_at: this.iso(options.at ?? this.serverTime() - 1000),
    }
    this.content.set(`${kind}/${id}`, row)
    this.bump()
    return row
  }

  /** pets 행을 바로 넣습니다 (정책 번호가 오름). 넣은 행 */
  putPet(id: string, row: Row = {}): Row {
    const motions =
      row.motions ?? Object.fromEntries(['walk', 'idle', 'rest'].map((m) => [m, { path: `${id}/${id}_${m}_32px.gif`, size: 32, frames: 3 }]))
    const out: Row = { id, name: id, weight: 1, status: 'active', fps: 8, rev: 1, ...row, motions, updated_at: this.stamp() }
    this.pets.set(id, out)
    this.bump()
    return out
  }

  // ===== 표 =====
  private columnsOf(table: string): string[] | null {
    let cols = COLUMNS[table]
    if (!cols) return null
    if (this.oldGems) cols = cols.filter((c) => c !== 'absorbed_gems' && c !== 'gems')
    if (this.oldContent) cols = cols.filter((c) => c !== 'effective_at' && c !== 'prev')
    return cols
  }

  private noTable(table: string): never {
    throw apiErrorFrom(404, { code: '42P01', message: `relation "public.${table}" does not exist` })
  }

  /** select 에 적은 열이 모두 있는지 (없으면 400 42703). 돌려줄 열 */
  private pick(table: string, columns: string): string[] {
    const known = this.columnsOf(table)
    if (known === null) this.noTable(table)
    if (columns.trim() === '*' || columns.trim() === '') return known
    const want = columns.split(',').map((c) => c.trim())
    for (const c of want) {
      if (!known.includes(c)) throw apiErrorFrom(400, { code: '42703', message: `column ${table}.${c} does not exist` })
    }
    return want
  }

  /** 쓸 값의 열이 모두 있는지 (없으면 400 PGRST204) */
  private checkWritable(table: string, values: Row): void {
    const known = this.columnsOf(table) ?? this.noTable(table)
    for (const k of Object.keys(values)) {
      if (!known.includes(k)) {
        throw apiErrorFrom(400, { code: 'PGRST204', message: `Could not find the '${k}' column of '${table}' in the schema cache` })
      }
    }
  }

  private doSelect(table: string, columns: string, options: SelectOptions, uid: string | null): Row[] {
    const cols = this.pick(table, columns)
    let rows = this.readable(table, uid)
    let filters = options.filters ?? {}
    if (table === 'saves' || table === 'press_inbox') {
      const own = ownFilters(filters, uid)
      if (own === null) return []
      filters = own
    }
    rows = rows.filter((r) => matchesFilters(r, filters))
    rows = sortRows(rows, options.order)
    if (options.limit !== undefined) rows = rows.slice(0, options.limit)
    return rows.map((r) => Object.fromEntries(cols.map((c) => [c, r[c] ?? defaultOf(table, c)])))
  }

  /** 이 사람이 볼 수 있는 행 (RLS) */
  private readable(table: string, uid: string | null): Row[] {
    switch (table) {
      case 'saves': {
        const row = uid === null ? null : this.users.get(uid)?.save
        return row ? [{ absorbed: {}, absorbed_gems: {}, season: 1, ...row }] : []
      }
      case 'press_inbox':
        if (uid === null) return []
        return [...(this.inbox.get(uid)?.values() ?? [])].map((r) => ({ user_id: uid, gems: 0, ...r }))
      case 'content':
        if (this.contentFail) throw this.contentFail
        return [...this.content.values()]
      case 'pets':
        return [...this.pets.values()]
      case 'app_config':
        return uid === null ? [] : [...this.appConfig.entries()].map(([key, value]) => ({ key, value, updated_at: this.iso(0) }))
      default:
        return this.noTable(table)
    }
  }

  private denied(table: string, uid: string | null): never {
    throw apiErrorFrom(uid === null ? 401 : 403, { code: '42501', message: `permission denied for table ${table}` })
  }

  private doUpdate(table: string, values: Row, filters: Filters, uid: string | null, returning: boolean): Row[] {
    if (table !== 'saves') return this.denied(table, uid) // 웹이 고치는 표는 saves 뿐 (나머지는 관리자만, 웹 1차에서 안 씀)
    if (uid === null) this.denied(table, uid)
    this.checkWritable(table, values)
    const user = this.users.get(uid)
    const row = user?.save
    // PATCH saves?user_id=eq.<나>&updated_at=eq.<시각>: 시각이 그대로일 때만 고침 (아니면 빈 목록)
    const own = ownFilters(filters, uid)
    if (!user || !row || own === null || !matchesFilters({ ...row }, own)) return []
    const next: Row = { season: 1, ...row, ...values, updated_at: this.stamp() }
    this.savesGuards(uid, next, { season: 1, ...row })
    user.save = next
    return returning ? [{ ...next }] : []
  }

  private doUpsert(table: string, rows: Row[], uid: string | null, returning: boolean): Row[] {
    if (table !== 'saves') return this.denied(table, uid)
    if (uid === null) this.denied(table, uid)
    const out: Row[] = []
    for (const body of rows) {
      this.checkWritable(table, body)
      if (body.user_id !== undefined && body.user_id !== uid) {
        throw apiErrorFrom(403, { code: '42501', message: 'new row violates row-level security policy for table "saves"' })
      }
      const user = this.users.get(uid) ?? this.addUser(uid)
      const old = user.save
      // merge-duplicates: 있던 줄이면 보낸 열만 고치고 나머지 열(absorbed, absorbed_gems, device_id 등)은 그대로 (진짜 PostgREST 와 같음)
      const next: Row = { absorbed: {}, absorbed_gems: {}, season: 1, ...(old ?? {}), ...body, user_id: uid, updated_at: this.stamp() }
      this.savesGuards(uid, next, old ? { season: 1, ...old } : null)
      user.save = next
      out.push({ ...next })
    }
    return returning ? out : []
  }

  /** 서버 트리거 (BEFORE 트리거는 이름 차례로 돔): 최소 버전(saves_min_version) -> 시즌(saves_season_guard)
   * -> 더 새 버전이 쓴 기록 지키기(saves_version_guard, 고치기만) */
  private savesGuards(uid: string, next: Row, old: Row | null): void {
    const same = (keys: string[]) => old !== null && keys.every((k) => JSON.stringify(next[k]) === JSON.stringify(old[k]))
    const newV = versionParts(next.app_version)
    if (!this.skipVersionGuards && !same(['farm', 'total', 'app_version'])) {
      const min = this.appConfig.get('min_app_version')
      const minV = versionParts(min)
      if (minV !== null && (newV === null || cmpParts(newV, minV) < 0)) fail('save_version_older', 400, min, MIN_VERSION_HINT)
    }
    if (!same(['farm', 'total', 'season'])) {
      const sent = next.season ?? 1
      const cur = this.season
      if (typeof sent !== 'number' || !Number.isInteger(sent) || sent < cur) {
        this.seasonRefusals.push([uid, sent, cur])
        fail('season_changed', 400, String(cur))
      }
      if (sent > cur) {
        this.seasonRefusals.push([uid, sent, cur])
        fail('season_invalid', 400, String(cur))
      }
    }
    if (!this.skipVersionGuards && old !== null) {
      const oldV = versionParts(old.app_version)
      if (oldV !== null && newV !== null && cmpParts(oldV, newV) > 0) {
        fail('save_version_older', 400, String(old.app_version), VERSION_GUARD_HINT)
      }
    }
  }

  /** 서버 기록의 시각을 옮김 (주 기기가 꺼진 지 오래된 것처럼). t: 서버 시각(ms) */
  setSaveTime(uid: string, t: number): void {
    const save = this.users.get(uid)?.save
    if (!save) throw new Error('기록이 없어요')
    save.updated_at = this.iso(t)
  }

  // ===== RPC =====
  private doRpc(name: string, args: Row, uid: string | null): unknown {
    const fn = this.rpcs.get(name)
    if (!fn) {
      throw apiErrorFrom(404, {
        code: 'PGRST202',
        message: `Could not find the function public.${name} in the schema cache`,
        hint: 'No function matches the given name and argument names.',
      })
    }
    return fn(args, uid)
  }

  private createProfile(a: Row, uid: string | null): Row {
    if (uid === null) fail('not_logged_in')
    const nick = typeof a.nickname === 'string' ? a.nickname : ''
    const user = this.users.get(uid) ?? this.addUser(uid)
    if (user.profile) fail('profile_exists')
    if (this.taken.has(nick.toLowerCase())) fail('nickname_taken')
    this.taken.add(nick.toLowerCase())
    user.profile = { user_id: uid, nickname: nick, role: 'user', public_rank: true }
    return { ...user.profile }
  }

  private reportDevice(a: Row, uid: string | null): null {
    if (uid === null) fail('not_logged_in')
    if (this.devicesFail) throw apiErrorFrom(500, { message: '서버 오류 흉내' })
    this.devices.push([uid, { ...a }])
    return null
  }

  /** 서버 push_presses 와 같은 규칙: 기기마다 누적, 같은 번호(seq)는 한 번만 더함.
   * p_gems(없으면 0, 0~100)는 흔들기 보석: 기기마다 누적하고 같은 번호면 더하지 않음.
   * oldGems(예전 서버)면 p_gems 를 넣은 호출은 함수를 찾지 못하고(404 PGRST202), 답에 gems 가 없음 */
  private pushPresses(b: Row, uid: string | null): Row {
    if (this.oldGems && 'p_gems' in b) {
      // 예전 서버: p_gems 인자를 모르는 함수라 이름으로 찾지 못함 (PostgREST 404 PGRST202, 아무것도 하지 않음)
      throw apiErrorFrom(404, {
        code: 'PGRST202',
        message: 'Could not find the function public.push_presses(p_clicks, p_device_id, p_device_name, p_gems, p_presses, p_seq) in the schema cache',
        hint: 'Perhaps you meant to call the function public.push_presses(p_clicks, p_device_id, p_device_name, p_presses, p_seq)',
      })
    }
    if (uid === null) fail('not_logged_in')
    const dev = b.p_device_id
    if (typeof dev !== 'string' || dev.length < 1 || dev.length > 100) fail('device_invalid')
    const p = b.p_presses
    const c = b.p_clicks
    const seq = b.p_seq ?? null
    const g = b.p_gems ?? 0
    const isInt = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v)
    if (!isInt(p) || !isInt(c) || !isInt(g) || p < 0 || c < 0 || g < 0 || (seq !== null && (!isInt(seq) || seq < 1))) fail('presses_invalid')
    if (p > 200000 || c > 20000 || g > 100) fail('presses_too_many')
    this.pushes.push({ ...b })
    let box = this.inbox.get(uid)
    if (!box) this.inbox.set(uid, (box = new Map()))
    let cur = box.get(dev)
    if (!cur) {
      box.set(dev, (cur = { device_id: dev, device_name: b.p_device_name ?? null, presses: 0, clicks: 0, gems: 0, seq: 0, updated_at: this.stamp() }))
    }
    const reply = (applied: boolean): Row => {
      const out: Row = { presses: cur.presses, clicks: cur.clicks, gems: cur.gems ?? 0, seq: cur.seq, applied }
      if (this.oldGems) delete out.gems // 예전 서버는 gems 를 돌려주지 않음
      return out
    }
    if (seq !== null && (seq as number) <= (cur.seq as number)) return reply(false)
    cur.presses = (cur.presses as number) + p
    cur.clicks = (cur.clicks as number) + c
    cur.gems = ((cur.gems as number) ?? 0) + g
    cur.seq = seq ?? cur.seq
    cur.updated_at = this.stamp()
    if (b.p_device_name) cur.device_name = b.p_device_name
    if (this.dropPushReply > 0) {
      this.dropPushReply -= 1
      throw apiErrorFrom(503, { message: '응답을 잃음' })
    }
    return reply(true)
  }

  private touchSave(a: Row, uid: string | null): string | null {
    const row = uid === null ? null : this.users.get(uid)?.save
    if (!row || row.device_id !== a.p_device_id) return null
    row.updated_at = this.stamp()
    return row.updated_at as string
  }
}

/** 열이 없는 줄에 줄 기본값 (서버 열 기본값) */
function defaultOf(table: string, col: string): unknown {
  if (table === 'saves') return col === 'season' ? 1 : col === 'absorbed' || col === 'absorbed_gems' ? {} : null
  if (table === 'press_inbox') return col === 'gems' ? 0 : null
  return null
}

/** PostgREST 필터({열: 'eq.값'})가 이 줄에 맞는지 (eq, neq, gt, gte, lt, lte, in) */
export function matchesFilters(row: Row, filters: Filters): boolean {
  for (const [col, spec] of Object.entries(filters)) {
    const dot = spec.indexOf('.')
    const op = spec.slice(0, dot)
    const want = spec.slice(dot + 1)
    const have = row[col]
    const has = have === undefined || have === null ? '' : String(have)
    const numeric = typeof have === 'number'
    const cmp = (): number => (numeric ? have - Number(want) : has < want ? -1 : has > want ? 1 : 0)
    switch (op) {
      case 'eq':
        if (has !== want) return false
        break
      case 'neq':
        if (has === want) return false
        break
      case 'gt':
        if (!(cmp() > 0)) return false
        break
      case 'gte':
        if (!(cmp() >= 0)) return false
        break
      case 'lt':
        if (!(cmp() < 0)) return false
        break
      case 'lte':
        if (!(cmp() <= 0)) return false
        break
      case 'in': {
        const list = want.replace(/^\(|\)$/g, '').split(',').map((s) => s.replace(/^"|"$/g, ''))
        if (!list.includes(has)) return false
        break
      }
      default:
        throw apiErrorFrom(400, { code: 'PGRST100', message: `알 수 없는 필터 ${op}` })
    }
  }
  return true
}

/** 'kind.asc,sort.asc,id.asc' 순서로 정렬한 새 목록 */
export function sortRows(rows: Row[], order?: string): Row[] {
  if (!order) return [...rows]
  const keys = order.split(',').map((o) => {
    const [col, dir] = o.trim().split('.')
    return { col, sign: dir === 'desc' ? -1 : 1 }
  })
  return [...rows].sort((a, b) => {
    for (const { col, sign } of keys) {
      const x = a[col] as number | string
      const y = b[col] as number | string
      if (x === y) continue
      return (x < y ? -1 : 1) * sign
    }
    return 0
  })
}
