// 플레이 기록 통신 (파이썬 net/game_log.py 의 웹판, 이슈 #75). 로그인해서 한 중요한 일(뽑기·구매·판매·중복 교환·기록이 통째로 바뀐 일)을
// 서버 game_log 에 한 줄씩 남깁니다: '뽑았던 펫이 없어졌다', '산 것이 사라졌다' 같은 문의를 관리 창 '기록' 탭에서 확인하려고요.
// 줄 모양·종류·검사는 파이썬과 똑같습니다 (정답: test/golden_view/game_log.json, scripts/web_view_golden.py 가 만듦). 숫자는 game-data.json.
// 서버 약속 (supabase/migrations/20261223000000_game_log.sql):
//  - log_events(p_rows) -> 새로 저장한 줄 수. 줄 {cid(uuid), device_id, app_version, at(ISO), kind(KINDS), data(객체, 2048자 이하)}.
//    한 번에 1~20줄, 같은 cid 는 한 번만 저장(다시 보내도 늘지 않음), 사람당 24시간에 3000줄.
//    오류: game_log_invalid (모양이 틀림, 통째로 거절), game_log_limit (하루 상한).
// 보내기 전에 모은 줄은 이 브라우저 localStorage 의 'ssalmeok:game_log' 에 둡니다 (파이썬 저장 폴더의 game_log.json 자리):
// 오프라인·서버 오류면 남겨 두었다가 다음에 보내고, 게임은 막지 않습니다. 줄마다 uid(올릴 사용자)를 붙여 사용자마다 따로 보냅니다.
// 줄은 QUEUE_MAX 개까지이고, 웹은 글자 수도 QUEUE_CHARS_MAX 까지만 둡니다 (게임 기록과 같은 저장소를 쓰므로 공간을 다 쓰지 않게).
// 넘으면 가장 오래된 것부터 버립니다. 이 기능이 없는 예전 서버(404 / PGRST202)면 줄은 그대로 두고 이 페이지에서는 더 보내지 않습니다.
// data 에는 결과·값(개수, 가격, 바뀌기 전후 요약)만 적고, 누른 위치 같은 것은 어디에도 없습니다.
import { pyInt } from '../core/farm'
import { roundHalfEven } from '../core/fmt'
import { parseTime } from '../core/time'
import { DATA } from '../core/data'
import { type Api, ApiError, AuthError, missingFunction } from './api'
import type { StorageLike } from './store'

/** game-data.json 의 game_log (파이썬 net/game_log.py 의 숫자) */
export interface GameLogConsts {
  KINDS: string[]
  RESULT_KINDS: string[]
  BATCHES: number[]
  QUEUE_VERSION: number
  QUEUE_MAX: number
  SEND_MAX: number
  FLUSH_ROUNDS: number
  COIN_MAX: number
  ANIMAL_N_MAX: number
  GEM_N_MAX: number
  COST_MAX: number
  DATA_MAX: number
  FIRST_MS: number
  EVERY_MS: number
  ID_RE: string
  CID_RE: string
}

export const GAME_LOG: GameLogConsts = DATA.game_log
export const KINDS: readonly string[] = GAME_LOG.KINDS
/** 웹이 기록하는 종류 (PC 에만 있는 우편·오락실·불러오기·초기화·되돌림·디버그는 웹에 없음) */
export type WebKind = 'gacha' | 'buy' | 'sell' | 'exchange' | 'sync' | 'season'
/** 모아 둔 줄을 두는 칸 (prefix 뒤) */
export const QUEUE_KEY = 'game_log'
/** 모아 둔 줄의 글자 수 상한 (웹에만 있음: localStorage 는 게임 기록과 같이 쓰고 보통 5MB 까지라 넘치지 않게) */
export const QUEUE_CHARS_MAX = 400_000

const ID_RE = new RegExp(GAME_LOG.ID_RE)
const CID_RE = new RegExp(GAME_LOG.CID_RE)

/** 보낼 줄 (uid 는 이 줄을 올릴 사용자: 보낼 때 거르고 서버에는 보내지 않음) */
export interface LogRow {
  uid: string
  cid: string
  device_id: string | null
  app_version: string
  at: string
  kind: string
  data: Record<string, unknown>
}

type Dict = Record<string, unknown>

function isDict(v: unknown): v is Dict {
  return v !== null && typeof v === 'object' && !Array.isArray(v)
}

/** 파이썬 isinstance(v, int) (bool 아님, 정수인 숫자). JSON 에서 온 1.0 도 정수로 봄 (JS 에서는 가를 수 없음) */
function isInt(v: unknown): v is number {
  return typeof v === 'number' && Number.isInteger(v)
}

/** 파이썬 json.dumps(..., allow_nan=False) 처럼 글자로 (NaN·무한대·JSON 으로 쓸 수 없는 값이면 null) */
function toJson(v: unknown): string | null {
  let bad = false
  let text: string | undefined
  try {
    text = JSON.stringify(v, (_k, x: unknown) => {
      if (typeof x === 'number' && !Number.isFinite(x)) bad = true
      else if (typeof x === 'bigint' || typeof x === 'function' || typeof x === 'symbol' || x === undefined) bad = true
      return x
    })
  } catch {
    return null
  }
  return bad || text === undefined ? null : text
}

/** 글자 수 (파이썬 len: 코드 포인트) */
function codeLen(s: string): number {
  let n = 0
  for (const _ of s) n++
  return n
}

// ---------- 줄 만들기 (순수) ----------
/** 기록에 적을 data 를 서버 규칙에 맞춤 (파이썬 fit_data): JSON 으로 쓸 수 없는 값이면 {error: 'data'}, DATA_MAX 글자를 넘으면
 * 덜 중요한 칸(pets_new, pets_lost, items)부터 빼고, 그래도 넘으면 {truncated: true} */
export function fitData(data: unknown): Dict {
  let d: Dict = isDict(data) ? data : {}
  for (const drop of [[], ['pets_new'], ['pets_lost'], ['items']]) {
    d = Object.fromEntries(Object.entries(d).filter(([k]) => !drop.includes(k)))
    const text = toJson(d)
    if (text === null) return { error: 'data' }
    if (codeLen(text) <= GAME_LOG.DATA_MAX) return JSON.parse(text) as Dict
  }
  return { truncated: true }
}

/** epoch 초 -> 서버에 보낼 ISO 글자 (UTC, 초 단위, 파이썬 iso_time: '2026-12-06T01:02:03+00:00') */
export function isoTime(secs: number): string {
  return new Date(roundHalfEven(secs) * 1000).toISOString().replace(/\.\d{3}Z$/, '+00:00')
}

/** 기록 한 줄 (파이썬 make_event). at: epoch 초. kind 가 KINDS 에 없으면 null */
export function makeEvent(
  kind: string,
  data: unknown,
  deviceId: string | null | undefined,
  appVersion: string,
  at: number,
  uid: string,
  newCid: () => string = () => crypto.randomUUID(),
): LogRow | null {
  if (!KINDS.includes(kind)) return null
  return {
    uid,
    cid: newCid(),
    device_id: typeof deviceId === 'string' && deviceId ? deviceId : null,
    app_version: appVersion,
    at: isoTime(at),
    kind,
    data: fitData(data),
  }
}

/** Game.doPulls 결과 한 칸 -> 서버 결과 칸 (파이썬 result_entry, 모르는 모양이면 null) */
export function resultEntry(res: unknown): Dict | null {
  if (!isDict(res)) return null
  const kind = res.kind
  if (kind === 'animal') {
    const aid = res.id
    const count = res.count
    if (typeof aid !== 'string' || !ID_RE.test(aid) || !isInt(count)) return null
    const n = Math.min(Math.max(count, 1), GAME_LOG.ANIMAL_N_MAX)
    return { kind: 'animal', id: aid, n, dup: n > 1 }
  }
  if (kind === 'coin' || kind === 'gem') {
    const amount = res.amount
    if (typeof amount !== 'number' || Number.isNaN(amount)) return null
    const max = kind === 'gem' ? GAME_LOG.GEM_N_MAX : GAME_LOG.COIN_MAX
    const whole = Number.isFinite(amount) ? Math.trunc(amount) : amount > 0 ? max : 1
    return { kind, n: Math.min(Math.max(whole, 1), max) }
  }
  return null
}

/** gacha 한 줄의 data */
export interface GachaData {
  batch: number
  cost: number
  results: Dict[]
}

/** Game.doPulls 결과 목록 -> gacha 기록의 data 목록 (파이썬 gacha_data, 뽑은 순서). 10개씩 묶어 batch 10, 남는 것은 batch 1 한 칸씩.
 * costEach: 한 번에 쓴 보석. 모르는 모양의 결과는 뺍니다 (서버가 거절해 다른 줄까지 막히지 않게) */
export function gachaData(results: readonly unknown[] | null | undefined, costEach: unknown): GachaData[] {
  const entries = (results ?? []).map(resultEntry).filter((e): e is Dict => e !== null)
  const each = Math.min(Math.max((costEach ? pyInt(costEach) : 0) ?? 0, 0), GAME_LOG.COST_MAX)
  const out: GachaData[] = []
  let i = 0
  while (i < entries.length) {
    const n = entries.length - i >= 10 ? 10 : 1
    out.push({ batch: n, cost: Math.min(each * n, GAME_LOG.COST_MAX), results: entries.slice(i, i + n) })
    i += n
  }
  return out
}

/** gacha 의 data 가 서버 규칙(private.gacha_data_ok)에 맞는지: 맞으면 null, 아니면 까닭 글자 (파이썬 gacha_problem) */
export function gachaProblem(d: unknown): string | null {
  if (!isDict(d)) return 'shape'
  const keys = Object.keys(d)
  if (keys.length !== 3 || !['batch', 'cost', 'results'].every((k) => keys.includes(k))) return 'shape'
  const { batch, cost, results } = d
  if (typeof batch !== 'number' || !GAME_LOG.BATCHES.includes(batch)) return 'batch'
  if (!isInt(cost) || cost < 0 || cost > GAME_LOG.COST_MAX) return 'cost'
  if (!Array.isArray(results) || results.length !== batch) return 'results'
  for (const e of results) {
    if (!isDict(e) || Object.keys(e).some((k) => !['kind', 'id', 'n', 'dup'].includes(k))) return 'results'
    const n = e.n
    if (!GAME_LOG.RESULT_KINDS.includes(e.kind as string) || !isInt(n) || n < 1) return 'results'
    if (e.kind === 'animal') {
      if (typeof e.id !== 'string' || !ID_RE.test(e.id) || n > GAME_LOG.ANIMAL_N_MAX || ('dup' in e && typeof e.dup !== 'boolean'))
        return 'results'
    } else if ('id' in e || 'dup' in e || n > (e.kind === 'gem' ? GAME_LOG.GEM_N_MAX : GAME_LOG.COIN_MAX)) {
      return 'results'
    }
  }
  return null
}

/** 줄이 서버 규칙에 맞는지: 맞으면 null, 아니면 까닭 글자 (파이썬 row_problem, 앞쪽 uid 는 보지 않음). 저장소를 읽을 때 거르는 데 씀 */
export function rowProblem(row: unknown): string | null {
  if (!isDict(row)) return 'shape'
  if (typeof row.cid !== 'string' || !CID_RE.test(row.cid)) return 'cid'
  for (const [key, limit] of [
    ['device_id', 100],
    ['app_version', 32],
  ] as const) {
    const v = row[key]
    if (v !== null && v !== undefined && (typeof v !== 'string' || codeLen(v) > limit)) return key
  }
  if (typeof row.at !== 'string' || parseTime(row.at) === null) return 'at'
  const { kind, data } = row
  if (typeof kind !== 'string' || !KINDS.includes(kind)) return 'kind'
  if (!isDict(data)) return 'data'
  const text = toJson(data)
  if (text === null || codeLen(text) > GAME_LOG.DATA_MAX) return 'data'
  if (kind === 'gacha') return gachaProblem(data)
  return null
}

/** 서버에 보낼 줄 (앞쪽 uid 를 뺌) */
export function wireRow(row: LogRow): Omit<LogRow, 'uid'> {
  const { uid: _uid, ...rest } = row
  return rest
}

function goodRow(r: unknown): r is LogRow {
  return isDict(r) && typeof r.uid === 'string' && r.uid !== '' && rowProblem(r) === null
}

// ---------- 모아 두는 줄 ----------
/** 이 브라우저의 'ssalmeok:game_log': {version: 1, rows: [uid 가 붙은 줄]} (파이썬 GameLogQueue).
 * 쓰지 못하면(저장 공간이 모자람 등) 이 페이지에서는 메모리에 남아 있습니다. 읽지 못하는 값은 빈 목록으로 시작.
 * 같은 브라우저의 탭 중 맞추는 탭만 줄을 더하고 보내므로, 맞추는 탭이 되면 reload() 로 다시 읽습니다 */
export class GameLogQueue {
  rows: LogRow[] = []

  constructor(
    readonly storage: StorageLike,
    readonly key: string = 'ssalmeok:' + QUEUE_KEY,
  ) {
    this.reload()
  }

  /** 저장소에서 다시 읽음 (모양이 틀린 줄·같은 cid 는 뺌) */
  reload(): void {
    let d: unknown = null
    try {
      const text = this.storage.getItem(this.key)
      d = text === null ? null : JSON.parse(text)
    } catch {
      d = null
    }
    const rows = isDict(d) && Array.isArray(d.rows) ? d.rows : []
    const seen = new Set<string>()
    const out: LogRow[] = []
    for (const r of rows) {
      if (goodRow(r) && !seen.has(r.cid)) {
        seen.add(r.cid)
        out.push(r)
      }
    }
    this.rows = out.slice(-GAME_LOG.QUEUE_MAX)
  }

  private save(): void {
    // 글자 수가 넘치면 오래된 것부터 버림
    let text = JSON.stringify({ version: GAME_LOG.QUEUE_VERSION, rows: this.rows })
    while (text.length > QUEUE_CHARS_MAX && this.rows.length) {
      this.rows.splice(0, Math.max(1, Math.ceil(this.rows.length / 10)))
      text = JSON.stringify({ version: GAME_LOG.QUEUE_VERSION, rows: this.rows })
    }
    try {
      if (this.rows.length) this.storage.setItem(this.key, text)
      else this.storage.removeItem(this.key)
    } catch {
      // 저장하지 못해도 이 페이지에서는 메모리에 남아 있음 (게임을 막지 않음)
    }
  }

  get length(): number {
    return this.rows.length
  }

  /** 줄을 더함 (QUEUE_MAX 를 넘으면 오래된 것부터 버림). 더한 줄 수 */
  add(rows: readonly LogRow[]): number {
    const good = rows.filter(goodRow)
    if (!good.length) return 0
    this.rows.push(...good)
    if (this.rows.length > GAME_LOG.QUEUE_MAX) this.rows.splice(0, this.rows.length - GAME_LOG.QUEUE_MAX)
    this.save()
    return good.length
  }

  /** uid 의 보낼 줄 (오래된 것부터 n 줄) */
  pending(uid: string, n: number = GAME_LOG.SEND_MAX): LogRow[] {
    return this.rows.filter((r) => r.uid === uid).slice(0, n)
  }

  countFor(uid: string): number {
    return this.rows.filter((r) => r.uid === uid).length
  }

  /** 보냈거나 버릴 줄을 지움 (cid 로 찾음) */
  drop(rows: readonly LogRow[]): void {
    const gone = new Set(rows.map((r) => r.cid))
    const before = this.rows.length
    this.rows = this.rows.filter((r) => !gone.has(r.cid))
    if (this.rows.length !== before) this.save()
  }
}

// ---------- 서버 ----------
/** 모은 줄 보내기 (파이썬 GameLog.flush). api: 로그인한 사람의 통로 */
export class GameLogSender {
  /** 서버에 log_events 가 없음 (이 페이지에서는 더 보내지 않음) */
  unsupported = false

  constructor(
    private readonly api: Api,
    readonly queue: GameLogQueue,
  ) {}

  private async send(rows: readonly LogRow[]): Promise<void> {
    await this.api.rpc('log_events', { p_rows: rows.map(wireRow) })
  }

  /** uid 의 모은 줄을 SEND_MAX 줄씩 모두 보냄 -> 보내서 지운 줄 수. 못 보내면(오프라인·서버 오류·로그인 풀림·하루 상한·이 기능이 없는 서버)
   * 남은 줄은 그대로 두고 멈춥니다 (오류를 던지지 않음: 게임에는 영향이 없음).
   * 모양이 틀려 서버가 거절한 줄은 하나씩 다시 보내 거절된 줄만 버립니다 (한 줄 때문에 막히지 않게) */
  async flush(uid: string | null): Promise<number> {
    if (this.unsupported || !uid) return 0
    let sent = 0
    for (let round = 0; round < GAME_LOG.FLUSH_ROUNDS; round++) {
      const rows = this.queue.pending(uid)
      if (!rows.length) break
      try {
        await this.send(rows)
      } catch (e) {
        if (e instanceof AuthError) break
        if (missingFunction(e)) {
          this.unsupported = true
          break
        }
        if (e instanceof ApiError && e.matches('game_log_invalid')) {
          if (rows.length > 1) sent += await this.sendEach(rows)
          else this.queue.drop(rows) // 이 줄은 서버가 받지 않음 (다시 보내도 같음)
          continue
        }
        break // game_log_limit·오프라인 등: 줄은 두고 다음에
      }
      this.queue.drop(rows)
      sent += rows.length
    }
    return sent
  }

  private async sendEach(rows: readonly LogRow[]): Promise<number> {
    let sent = 0
    for (const r of rows) {
      try {
        await this.send([r])
      } catch (e) {
        if (e instanceof ApiError && e.matches('game_log_invalid')) {
          this.queue.drop([r])
          continue
        }
        return sent // 오프라인·하루 상한 등: 남은 줄은 다음에
      }
      this.queue.drop([r])
      sent += 1
    }
    return sent
  }
}
