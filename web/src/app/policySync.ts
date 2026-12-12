// 서버 정책 맞추기: 배율·예약, 서버 펫, 지금 초기화 번호, 서버 콘텐츠 (파이썬 ui/pet_sync.py 의 PetSync). 로그인과 상관없이 익명으로 읽습니다.
// 설계: docs/plans/2026-12-04-정책-예약-적용.md, docs/plans/2026-12-05-웹-버전.md "정책·펫·콘텐츠·배율".
//
// 확인:
//  - start(): 받아 둔 배율·펫·콘텐츠를 바로 반영하고(applyCached) 곧바로 전체를 받습니다. 그 뒤 POLICY_CHECK_MS(1분)마다 정책 번호만
//    묻고(policy_head), 마지막으로 다 받아 적용한 번호와 다를 때만 전체를 다시 받습니다. 1분 확인 때 새 웹 버전(version.json)도 봅니다.
//  - 전체: game_policy(지금 배율 + 다음 예약 + 번호 + 서버 시각) -> 펫 행 -> 지금 초기화 번호 -> 콘텐츠 행. 모두 잘 받았을 때만 그 번호를 적습니다.
//  - 예전 서버(policy_head·game_policy 가 없음, 404 / PGRST202): PET_SYNC_EVERY_MS(5분)마다 전체를 받고 배율은 game_rates 로.
// 예약 적용 (서버를 부르지 않음): 배율 예약(next.at)과 콘텐츠의 가장 이른 미래 effective_at 중 이른 때에 타이머를 걸고(길어도 DUE_MAX_MS 마다
//    다시 계산), 그때 받아 둔 값으로 다시 합칩니다. 어느 값을 쓸지는 늘 서버 시각 추정(CLOCK)으로 정합니다.
// 실시간 초인종 (ADR 0006, 파이썬 ui/pet_sync.py 와 같음, 통로는 net/live.ts): 'policy' 채널의 알림(정책 번호가 바뀜)을 받으면
//    0~POLICY_BELL_SPREAD_MS 뒤 정책 번호를 묻습니다 (알림의 번호가 이미 다 받은 번호면 묻지 않음). 채널에 (다시) 들어가면 한 번 묻고,
//    들어가 있는 동안 1분 확인은 서버에 POLICY_LIVE_MS(10분)에 한 번만 묻습니다 (새 웹 버전 확인은 그대로 1분). 끊기면 1분마다.
// 받았다고 알리기: 로그인했으면(online.reportPolicy 가 null 이 아님) 새 번호를 적용한 뒤와 POLICY_SEEN_MS(5분)마다. 서버 번호가 더 크면 바로 다시 받음.
//
// 파이썬과 다른 점:
//  - 파일을 내려받지 않습니다. 그림·글꼴은 공개 주소로 브라우저가 읽고(core/content.ts), 받은 행과 정책은 localStorage 한 칸
//    ('ssalmeok:policy')에 둡니다 (파이썬 rates.json + 콘텐츠·펫 캐시 폴더 대신).
//  - 첫 확인을 3초 미루지 않고 켤 때 바로 합니다 (웹은 화면을 그린 뒤 부르므로 기다릴 까닭이 없음).
//  - 반영은 Game(배율·펫 목록)과 ContentTables(표 바꿔 끼우기 + 작물 레벨 맞추기)에 바로 하고 onChange 로 화면에 알립니다.
import { type Animal, buildAnimals, builtinAnimals } from '../core/animals'
import { type ContentTables, nextChange } from '../core/content'
import { DATA } from '../core/data'
import { fitCrops, isDict } from '../core/farm'
import type { Game } from '../core/game'
import { DEFAULT_RATES, type Rates, cleanRates } from '../core/rates'
import { type Api, NetError, missingFunction } from '../net/api'
import { CLOCK, type ServerClock } from '../net/clock'
import { type Season, cleanSeason, currentSeason, fetchContentRows, fetchPetRows } from '../net/feeds'
import { type LoadedPolicy, type NextRates, type PolicyHead, cleanNext, head, loadPolicy, nextDue, ratesAt } from '../net/policy'
import { type StorageLike, browserStorage } from '../net/store'
import { type LiveHandle, type LiveTransport } from '../net/live'
import { checkNewer as checkNewerVersion } from '../net/version'
import { Bell, Once, Repeat, type Scheduler, Tracker, realScheduler } from './scheduler'

const { POLICY_CHECK_MS, POLICY_SEEN_MS, DUE_MAX_MS, PET_SYNC_EVERY_MS, POLICY_LIVE_MS, POLICY_BELL_SPREAD_MS } = DATA.policy

/** 상태 글자 (파이썬 pet_sync 와 같음) */
export const CHECKING = '확인 중'
export const UP_TO_DATE = '최신이에요'
export const OFFLINE = '서버에 연결하지 못했어요'
export const FAILED = '확인하지 못했어요'
/** 서버 모양: 정책 번호를 앎 / 예전 서버 (5분마다 전체) */
export type Mode = 'policy' | 'legacy'
/** 예약 시각 바로 뒤에 깨도록 조금 늦게 (ms) */
const DUE_SLACK_MS = 30
const CACHE_KEY = 'ssalmeok:policy'

/** 바뀐 것 (화면이 다시 그릴 곳) */
export type PolicyChange = 'rates' | 'animals' | 'content' | 'season' | 'version' | 'status'

/** 정책 확인이 온라인 쪽에 알리는 곳 (app/online.ts 의 Online 이 맞음) */
export interface PolicyListener {
  /** 로그인했으면 policy_seen(번호) 를 보내고 서버 답, 로그인하지 않았거나 실패하면 null */
  reportPolicy?(version: number): Promise<PolicyHead | null>
  /** 지금 초기화 번호 번호를 알게 됨 */
  seasonSeen?(season: number): void
  /** 이 웹보다 새 버전이 올라와 있음 */
  newVersion?(version: string): void
}

/** 받아 둔 것 (localStorage) */
interface Cached {
  rates: Rates
  next: NextRates | null
  version: number | null
  offset: number | null
  season: Season | null
  pets: unknown[] | null
  content: unknown[] | null
}

export interface PolicySyncOptions {
  /** 서버 통로 (익명이어도 됨) */
  api: Api
  /** 지금 쓰는 콘텐츠 표 (서버 콘텐츠를 받으면 그 자리에서 바꿔 끼움) */
  tables: ContentTables
  /** 지금 게임 (없으면 null: 받은 배율·펫은 들고만 있다가 rates() / animals 로 읽힘) */
  game?: () => Game | null
  scheduler?: Scheduler
  clock?: ServerClock
  /** 받아 둔 것을 둘 곳 (기본 localStorage) */
  storage?: StorageLike
  online?: PolicyListener | null
  /** 새 웹 버전 찾기 (기본 net/version.ts checkNewer) */
  checkNewer?: () => Promise<string | null>
  log?: (message: string) => void
  /** 실시간 초인종 통로 (net/live.ts, 없으면 1분 확인만) */
  live?: LiveTransport | null
  /** 알림 뒤 흔들기 (시험용, 기본 Math.random) */
  rng?: () => number
}

function same(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b)
}

export class PolicySync {
  readonly api: Api
  readonly tables: ContentTables
  private readonly gameOf: () => Game | null
  private readonly scheduler: Scheduler
  readonly clock: ServerClock
  private readonly storage: StorageLike
  online: PolicyListener | null
  private readonly findNewer: () => Promise<string | null>
  private readonly log: (message: string) => void
  private readonly listeners = new Set<(kinds: PolicyChange[]) => void>()
  private readonly tracker = new Tracker()

  /** 아는 배율과 다음 예약 (정책 번호는 version 과 따로) */
  policy: { rates: Rates; next: NextRates | null; version: number | null } = { rates: { ...DEFAULT_RATES }, next: null, version: null }
  /** 마지막으로 다 받아 적용한 정책 번호 (모르면 null) */
  version: number | null = null
  mode: Mode = 'policy'
  /** 지금 펫 목록 (내장 + 서버). 게임이 있으면 game.animals 도 이것 */
  animals: Animal[] = builtinAnimals()
  /** 지금 초기화 번호 (모르면 null) */
  season: Season | null = null
  /** 찾은 새 웹 버전 (없으면 null) */
  newVersion: string | null = null
  /** 다음 예약 시각 (서버 시각 ms, 없으면 null) */
  dueAt: number | null = null
  /** 마지막 상태 글자 */
  status = ''
  /** policy_head 를 물은 수 (확인용) */
  heads = 0
  private petRows: unknown[] | null = null
  private contentRows: unknown[] | null = null
  private busy = false
  private again = false
  private againFull = false
  private lastFull: number | null = null
  private logged: string | null = null
  private readonly timer: Repeat
  private readonly seenTimer: Repeat
  private readonly due: Once
  private readonly live: LiveTransport | null
  private liveCh: LiveHandle | null = null
  /** 'policy' 채널에 들어가 있음 */
  liveJoined = false
  /** 마지막으로 서버에 물은(확인을 시작한) 때 (이 기기 시계 ms) */
  private lastAsk: number | null = null
  private readonly bell: Bell

  constructor(options: PolicySyncOptions) {
    this.api = options.api
    this.tables = options.tables
    this.gameOf = options.game ?? (() => null)
    this.scheduler = options.scheduler ?? realScheduler
    this.clock = options.clock ?? CLOCK
    this.storage = options.storage ?? browserStorage()
    this.online = options.online ?? null
    this.findNewer = options.checkNewer ?? (() => checkNewerVersion())
    this.log = options.log ?? ((m) => console.warn(m))
    this.timer = new Repeat(this.scheduler, () => void this.tick())
    this.seenTimer = new Repeat(this.scheduler, () => void this.reportSeen())
    this.due = new Once(this.scheduler, () => this.applySchedule())
    this.live = options.live ?? null
    this.bell = new Bell(this.scheduler, () => (void this.check(false), true), 0, POLICY_BELL_SPREAD_MS, options.rng)
  }

  /** 바뀐 것을 알려 줄 곳을 더합니다. 돌려준 함수로 그만 받음 */
  onChange(cb: (kinds: PolicyChange[]) => void): () => void {
    this.listeners.add(cb)
    return () => this.listeners.delete(cb)
  }

  private emit(kinds: PolicyChange[]): void {
    if (!kinds.length) return
    for (const cb of [...this.listeners]) {
      try {
        cb(kinds)
      } catch (e) {
        this.log(`[정책] 알림 처리 중 오류: ${String(e)}`)
      }
    }
  }

  private setStatus(text: string): void {
    if (this.status === text) return
    this.status = text
    this.emit(['status'])
  }

  /** 시험용: 하던 확인이 모두 끝날 때까지 기다림 */
  idle(): Promise<void> {
    return this.tracker.idle()
  }

  // ----- 시작 -----
  /** 받아 둔 것을 반영하고, 바로 서버 확인을 시작합니다 (그 뒤 1분마다). this */
  start(): this {
    this.applyCached()
    this.timer.start(POLICY_CHECK_MS)
    this.seenTimer.start(POLICY_SEEN_MS)
    this.arm()
    this.openLive()
    void this.checkNow()
    void this.checkVersion()
    return this
  }

  stop(): void {
    this.timer.stop()
    this.seenTimer.stop()
    this.due.stop()
    this.bell.stop()
    this.liveCh?.leave()
    this.liveCh = null
    this.liveJoined = false
  }

  /** 'policy' 채널 (로그인과 상관없이) */
  private openLive(): void {
    if (this.live === null || this.liveCh !== null) return
    this.liveCh = this.live.open(
      { name: 'policy', events: ['policy'] },
      {
        status: (st) => {
          const was = this.liveJoined
          this.liveJoined = st === 'joined'
          if (this.liveJoined && !was && this.version !== null) this.bell.ring() // (다시) 들어감: 끊긴 사이 바뀌었을 수 있음
        },
        broadcast: (event, payload) => {
          if (event !== 'policy') return
          const v = isDict(payload) ? payload.version : undefined
          if (typeof v === 'number' && this.version !== null && v === this.version) return // 이미 다 받은 번호
          this.bell.ring()
        },
      },
    )
  }

  /** 지금 배율 (예약 시각이 지났으면 예약 값). 게임을 만들 때 넣음 */
  rates(): Rates {
    return ratesAt(this.policy, this.clock.now())
  }

  /** localStorage 에 받아 둔 배율·예약·서버 시각 차이·펫·콘텐츠를 반영합니다 (네트워크 없음). 초기화 번호는 알리지 않음
   * (지난번 값이라 지금과 다를 수 있음: 번호는 로그인한 동기화가 서버에서 직접 봄) */
  applyCached(): void {
    const c = this.loadCache()
    if (c === null) {
      this.applyRates()
      return
    }
    if (c.offset !== null) this.clock.restore(c.offset)
    this.policy = { rates: c.rates, next: c.next, version: c.version }
    this.petRows = c.pets
    this.contentRows = c.content
    const kinds: PolicyChange[] = []
    if (this.petRows !== null && this.applyPets(this.petRows)) kinds.push('animals')
    if (this.applyRates()) kinds.push('rates')
    if (this.applyContent()) kinds.push('content')
    this.emit(kinds)
  }

  private loadCache(): Cached | null {
    let raw: unknown
    try {
      const text = this.storage.getItem(CACHE_KEY)
      raw = text === null ? null : JSON.parse(text)
    } catch {
      return null
    }
    if (!isDict(raw)) return null
    const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)
    const list = (v: unknown) => (Array.isArray(v) ? v : null)
    return {
      rates: cleanRates(raw.rates),
      next: isDict(raw.next) && typeof raw.next.at === 'number' ? cleanNext({ rates: raw.next.rates, at: new Date(raw.next.at) }) : null,
      version: num(raw.version) !== null && Number.isSafeInteger(raw.version) ? (raw.version as number) : null,
      offset: num(raw.offset),
      season: cleanSeason(raw.season),
      pets: list(raw.pets),
      content: list(raw.content),
    }
  }

  private saveCache(): void {
    const c: Cached = {
      rates: this.policy.rates,
      next: this.policy.next,
      version: this.policy.version,
      offset: this.clock.known ? this.clock.offset : null,
      season: this.season,
      pets: this.petRows,
      content: this.contentRows,
    }
    try {
      this.storage.setItem(CACHE_KEY, JSON.stringify(c))
    } catch {
      // 저장 공간이 모자람: 이번 실행은 그대로 (다음에 켤 때 서버에서 다시 받음)
    }
  }

  // ----- 확인 -----
  /** 1분 타이머: 새 웹 버전 확인 + 정책 번호만 묻기. 예전 서버면 5분마다 전체 */
  tick(): Promise<boolean> {
    void this.checkVersion()
    if (this.mode === 'legacy') {
      if (this.lastFull !== null && this.clock.local() - this.lastFull < PET_SYNC_EVERY_MS - 1000) return Promise.resolve(false)
      return this.check(true)
    }
    if (this.liveJoined && this.lastAsk !== null && this.clock.local() - this.lastAsk < POLICY_LIVE_MS - 1000) {
      return Promise.resolve(false) // 알림이 살아 있음: 서버에는 10분에 한 번만
    }
    return this.check(false)
  }

  /** 지금 서버에서 전체를 받습니다. 이미 확인 중이면 끝난 뒤 한 번 더 */
  checkNow(): Promise<boolean> {
    return this.check(true)
  }

  /** full: 정책 번호와 상관없이 전체. 아니면 번호만 묻고 바뀌었을 때만 전체. 시작했으면 true */
  check(full = true): Promise<boolean> {
    if (this.busy) {
      this.again = true
      this.againFull = this.againFull || full
      return Promise.resolve(false)
    }
    this.busy = true
    this.lastAsk = this.clock.local()
    if (full) this.lastFull = this.clock.local()
    this.setStatus(CHECKING)
    return this.tracker.track(
      this.work(full)
        .catch((e) => {
          this.fail('failed', `${e instanceof Error ? e.name : 'Error'}: ${String(e)}`)
        })
        .finally(() => {
          this.busy = false
          if (this.again) {
            const f = this.againFull
            this.again = this.againFull = false
            void this.check(f)
          }
        })
        .then(() => true),
    )
  }

  private fail(kind: 'offline' | 'failed', text: string): void {
    const key = kind === 'offline' ? 'offline' : text
    if (this.logged !== key) {
      this.log(kind === 'offline' ? `[정책] 오프라인: ${text}` : `[정책] 확인 실패: ${text}`)
      this.logged = key
    }
    this.setStatus(kind === 'offline' ? OFFLINE : FAILED)
  }

  private async work(full: boolean): Promise<void> {
    let legacy: boolean | null = null
    if (!full && this.mode === 'policy') {
      this.heads += 1
      try {
        const h = await head(this.api, this.clock)
        if (this.version !== null && h.version === this.version) {
          this.logged = null
          this.setStatus(UP_TO_DATE)
          return
        }
      } catch (e) {
        if (e instanceof NetError) return this.fail('offline', e.message)
        if (!missingFunction(e)) return this.fail('failed', String(e))
        legacy = true // 예전 서버: 예전처럼 전체
      }
    }
    let pol: LoadedPolicy | null = null
    try {
      pol = await loadPolicy(this.api, this.clock)
      legacy = pol.legacy
    } catch (e) {
      if (e instanceof NetError) return this.fail('offline', e.message)
      // 이상한 답: 배율은 받아 둔 것 그대로, 펫·콘텐츠는 받음
    }
    let error: string | null = null
    let pets: unknown[] | null = null
    try {
      pets = await fetchPetRows(this.api)
    } catch (e) {
      if (e instanceof NetError) {
        this.finishPolicy(pol, legacy)
        return this.fail('offline', e.message)
      }
      error = `펫: ${String(e)}`
    }
    let season: Season | null = null
    try {
      season = await currentSeason(this.api)
    } catch {
      season = null // 번호를 모르는 서버·이상한 답: 조용히
    }
    let content: unknown[] | null = null
    try {
      content = await fetchContentRows(this.api)
    } catch (e) {
      error = error ?? `콘텐츠: ${String(e)}`
    }
    // ----- 반영 -----
    this.finishPolicy(pol, legacy)
    const kinds: PolicyChange[] = []
    if (season !== null) {
      const changed = this.season?.id !== season.id
      this.season = season
      if (changed) kinds.push('season')
      this.online?.seasonSeen?.(season.id)
    }
    if (pets !== null) {
      this.petRows = pets
      if (this.applyPets(pets)) kinds.push('animals')
    }
    if (content !== null) this.contentRows = content
    kinds.push(...this.applySchedule(false))
    this.saveCache()
    this.emit(kinds)
    if (error !== null) return this.fail('failed', error)
    this.logged = null
    this.setStatus(UP_TO_DATE)
    if (pol !== null && !pol.legacy && pets !== null && content !== null) {
      this.version = pol.version // 다 받았음: 이 번호까지 적용
      void this.reportSeen()
    }
  }

  /** 받은 정책을 기억하고 서버 모양(policy / legacy)을 정합니다 */
  private finishPolicy(pol: LoadedPolicy | null, legacy: boolean | null): void {
    if (legacy === true) this.mode = 'legacy'
    else if (legacy === false) this.mode = 'policy'
    if (pol !== null) this.policy = { rates: pol.rates, next: pol.next, version: pol.version }
  }

  /** 새 웹 버전이 올라와 있는지 봅니다 (조용히, 실패하면 아무것도 안 함) */
  checkVersion(): Promise<void> {
    return this.tracker.track(
      this.findNewer()
        .then((v) => {
          if (v === null || v === this.newVersion) return
          this.newVersion = v
          this.online?.newVersion?.(v)
          this.emit(['version'])
        })
        .catch(() => {}),
    )
  }

  // ----- 반영 -----
  /** 지금 서버 시각에 맞는 배율을 게임에 넣습니다. 바뀌었으면 true */
  private applyRates(): boolean {
    const game = this.gameOf()
    return game !== null && game.setRates(this.rates())
  }

  /** 펫 행을 내장 펫과 합쳐 바꿔 끼웁니다. 바뀌었으면 true */
  private applyPets(rows: readonly unknown[]): boolean {
    let next: Animal[]
    try {
      next = buildAnimals(builtinAnimals(), rows)
    } catch (e) {
      this.log(`[정책] 펫을 반영하지 못했어요: ${String(e)}`)
      return false
    }
    const game = this.gameOf()
    if (same(next, this.animals) && (game === null || game.animals === this.animals)) return false
    this.animals = next
    if (game !== null) game.animals = next
    return true
  }

  /** 받아 둔 콘텐츠 행을 지금 서버 시각에 맞게 합칩니다. 표가 바뀌면 작물 레벨을 표 안으로 맞춤. 바뀌었으면 true */
  private applyContent(): boolean {
    if (this.contentRows === null) return false
    let changed = false
    try {
      changed = this.tables.applyRows(this.contentRows, new Date(this.clock.now()))
    } catch (e) {
      this.log(`[정책] 콘텐츠를 반영하지 못했어요: ${String(e)}`)
      return false
    }
    const game = this.gameOf()
    if (changed && game !== null) fitCrops(game.farm, this.tables.cropRows())
    return changed
  }

  /** 받아 둔 배율·콘텐츠를 지금 서버 시각에 맞게 다시 합치고 다음 예약에 타이머를 겁니다 (서버를 부르지 않음).
   * notify 가 아니면 알리지 않고 바뀐 것을 돌려줌 */
  applySchedule(notify = true): PolicyChange[] {
    const kinds: PolicyChange[] = []
    if (this.applyRates()) kinds.push('rates')
    if (this.applyContent()) kinds.push('content')
    this.arm()
    if (notify) this.emit(kinds)
    return kinds
  }

  /** 가장 이른 미래 예약(배율·콘텐츠)에 타이머를 겁니다 (길어도 DUE_MAX_MS 뒤에 다시 계산). 예약 시각 또는 null */
  arm(): number | null {
    const now = this.clock.now()
    const dues: number[] = []
    const r = nextDue(this.policy, now)
    if (r !== null) dues.push(r)
    if (this.contentRows !== null) {
      try {
        const cAt = nextChange(this.contentRows, new Date(now))
        if (cAt !== null) dues.push(cAt.getTime())
      } catch {
        // 이상한 행: 예약 없음으로
      }
    }
    if (!dues.length) {
      this.due.stop()
      this.dueAt = null
      return null
    }
    this.dueAt = Math.min(...dues)
    const ms = Math.max(0, this.dueAt - now + DUE_SLACK_MS)
    this.due.start(Math.min(ms, DUE_MAX_MS))
    return this.dueAt
  }

  // ----- 받았다고 알리기 -----
  /** 로그인했으면 적용한 정책 번호를 서버에 알립니다. 서버 번호가 더 크면 바로 다시 받음. 보냈으면 true */
  reportSeen(): Promise<boolean> {
    const version = this.version
    const report = this.online?.reportPolicy
    if (version === null || !report) return Promise.resolve(false)
    return this.tracker.track(
      report
        .call(this.online, version)
        .then((got) => {
          if (got === null) return false
          if (this.version !== null && got.version > this.version) void this.checkNow()
          return true
        })
        .catch(() => false),
    )
  }
}
