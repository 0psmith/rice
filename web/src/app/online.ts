// 온라인 서비스: 언제 서버와 맞출지(시간표)와 화면에 보일 상태 (파이썬 ui/online.py 의 OnlineService 웹판).
// 판단과 서버 일은 기록 맞추기 엔진(net/syncEngine.ts)이 하고, 여기서는 그것을 시간표대로 부르고 결과를 화면 상태로 바꿉니다.
// 설계: docs/plans/2026-12-05-웹-버전.md "기록 맞추기", "흔들기 보석 보내기", "버전". 파이썬 흐름을 그대로 따릅니다:
//  - 켤 때·로그인 직후: 프로필을 받고 켤 때 판단(checkStart -> planStart). 평소 / 같이 치기로(HELP) / 같이 치던 기기가 이어 받기(RESUME).
//  - 주 기기: 60초마다 바뀐 기록만 올리기(tick), 농장을 바꾸면 3초 뒤 올리기, 10초(같이 치는 기기가 있으면)·30초마다 우편함 읽기(absorb),
//    30초마다 '켜 있음'(touch_save). 다른 기기가 이어 받았으면 다시 판단해 같이 치기로.
//  - 같이 치는 기기: 10초마다 밀린 횟수 보내기(없으면 60초마다 '같이 치는 중' 알림), 20초마다 서버 기록으로 화면 맞추기(mirror).
//    주 기기가 꺼져 2분이 지나면 이어 받기. 농장을 바꾸는 동작은 guard() 가 막고 묻기.
//  - 1시간마다 report_device. 화면을 떠날 때(visibilitychange -> hidden, pagehide) 한 번 올리기(같이 치는 기기면 보내기).
//
// 엔진 약속 (net/syncEngine.ts 맨 위 설명):
//  - 엔진은 한 번에 하나만 부릅니다: 모든 엔진 일은 한 줄(queue)로 섭니다. 타이머는 일이 줄에 있으면(syncBusy) 파이썬처럼 건너뛰고,
//    화면을 떠날 때·로그아웃처럼 꼭 해야 하는 일은 줄 뒤에 섭니다. 올릴 기록은 줄에서 자기 차례가 됐을 때 찍습니다(snapshot).
//  - 엔진이 알려 준 '화면에 더할 보석'(appliedGems)은 기록을 다룬 뒤 더함 -> 게임 저장 -> ackAppliedGems 순서로 (settleGems).
//  - 주 기기는 우편함을 읽을 때 이 기기 자신의 줄도 읽습니다 (흔들기 보석은 주 기기에서도 우편함으로 갈 수 있음). 농장을 먼저 저장하고
//    그다음 반영 위치를 적습니다 (파이썬 _absorb_done 순서).
//  - 밀린 보석은 기록에 굽지 않고 displayGems() 로 화면에만 더해 보입니다. tick 의 pushError 는 던지지 않고 error 로 보입니다.
//
// 웹에서 더한 것:
//  - stale_web: 서버가 save_version_older(최소 버전 포함)로 거절했거나, 정책 확인이 새 웹 버전을 찾음(newVersion). 이 페이지가 살아 있는 동안
//    올리기·보내기를 모두 멈추고(엔진의 halted + 시간표 멈춤) "새 버전이 있어요 [새로 고침]" 을 보입니다.
//  - 탭 두 개: 같은 브라우저(같은 device_id)의 탭 중 하나만 엔진을 돌립니다 (Web Locks). 다른 탭은 "다른 탭에서 쌀먹이 열려 있어요"
//    만 보이고 맞추지 않으며, 1분마다 다시 잡아 봅니다.
//  - 타이머는 주입한 Scheduler, 시각은 서버 시각 추정(CLOCK)으로.
//
// 실시간 초인종 (ADR 0006, 파이썬 ui/live.py 와 같은 규칙. 통로는 net/live.ts):
//  - 프로필을 받고 역할이 정해지면 'user:<내 id>' 채널에 들어갑니다. 같이 치는 기기는 saves 바뀜 → 곧 mirror,
//    주 기기는 press_inbox 바뀜 → 곧 absorb (몰리면 모아서 한 번, 엔진 일이 줄에 있으면 조금 뒤). 주 기기는 saves 를 듣지 않습니다.
//  - 채널에 (다시) 들어가면 한 번 읽어 끊긴 사이를 메우고, 들어가 있는 동안 mirror·absorb 주기 조회는 2분으로 늘립니다.
//    끊기면 원래 간격 그대로입니다. 쓰기(올리기·보내기·touch)는 모두 REST 그대로입니다.
//  - Presence(키 = 기기 id): 주 기기가 빠지면 같이 치는 기기가 바로 한 번 읽고 그 뒤는 원래 간격(이어 받기 기준은 updated_at 2분 그대로),
//    다른 기기가 주 기기로 나타나면 주 기기가 바로 touch 로 확인합니다.
import { seasonOf, type Farm } from '../core/farm'
import type { Game } from '../core/game'
import { type Api, ApiError, AuthError, NetError, OnlineError } from '../net/api'
import type { Auth, AuthUser } from '../net/auth'
import { CLOCK, type ServerClock } from '../net/clock'
import { type LiveHandle, type LiveTransport, type PresenceState } from '../net/live'
import { type PolicyHead, policySeen } from '../net/policy'
import { SyncStore } from '../net/store'
import {
  GEMS_HELD_TEXT,
  LeaseLostError,
  SaveVersionOlderError,
  SeasonChangedError,
  ServerNewerError,
  SyncEngine,
} from '../net/syncEngine'
import {
  ABSORB_EVERY_MS,
  ABSORB_IDLE_EVERY_MS,
  ABSORB_LIVE_EVERY_MS,
  type Choice,
  DOWNLOAD,
  type Decision,
  HELP,
  HELPER,
  LOCAL,
  MIRROR_EVERY_MS,
  MIRROR_LIVE_EVERY_MS,
  NOTHING,
  OUTDATED,
  PRESENCE_EVERY_MS,
  PUSH_EVERY_MS,
  type Plan,
  RESUME,
  SERVER,
  type Summary,
  type SyncRecord,
  type SyncRow,
  TOUCH_EVERY_MS,
  UPLOAD,
  UPLOAD_EVERY_MS,
  activeDevices,
  countOf,
  due,
  inboxDelta,
  inboxGemDelta,
  normalize,
  otherDeviceActive,
  planStart,
  recordHash,
  serverNewer,
} from '../net/syncRules'
import { VERSION } from '../net/version'
import { prestigeLine } from '../view/prestigeText'
import type { PlayLog } from './gameLog'
import { Bell, Once, Repeat, type Scheduler, Tracker, realScheduler } from './scheduler'

// ---------- 숫자 (파이썬 ui/online.py 와 같은 값. 엔진 쪽 간격은 net/sync.py 에서 뽑은 syncRules 의 *_EVERY_MS) ----------
/** 켜 있는 동안 동기화 확인 간격 (파이썬 SYNC_EVERY_MS) */
export const SYNC_EVERY_MS = UPLOAD_EVERY_MS
/** 같이 치기 일(보내기·맞추기·우편함 읽기·켜 있음)을 볼 간격 (파이썬 FAST_MS) */
export const FAST_MS = 5_000
/** 주 기기: 농장을 바꾸면 1분을 기다리지 않고 이만큼 뒤에 올림 (파이썬 SOON_MS, 연달아 사면 모아서 한 번) */
export const SOON_MS = 3_000
/** 기기 버전 알리기 간격 (파이썬 REPORT_EVERY) */
export const REPORT_EVERY_MS = 60 * 60 * 1000
/** 시즌 때문에 올리기를 거절당했을 때 켤 때 판단을 다시 하는 횟수 */
const SEASON_TRIES = 1

// ---------- 화면 글 ----------
export const SEASON_NOTICE = '새 시즌이 시작됐어요! 레벨·코인·작물은 처음부터 시작하고, 동물·스킨·보석은 그대로예요.'
export const OTHER_TAB_TEXT = '다른 탭에서 쌀먹이 열려 있어요'
export const LOGIN_LOST_TEXT = '로그인이 풀렸어요. 다시 로그인해 주세요.'

/** 새 버전 안내 (stale_web) */
export function staleText(version: string | null): string {
  return version ? `새 버전(v${version})이 있어요. 새로 고쳐 주세요.` : '새 버전이 있어요. 새로 고쳐 주세요.'
}

/** 같이 치는 중에 사기·뽑기 등을 누르면 보여 줄 글 (파이썬 view/online.py helper_block_text) */
export function helperBlockText(mainName: string): string {
  return (
    `지금은 주 기기(${mainName || '이름 모름'})의 농장에 같이 치는 중이에요. ` +
    '사기·수확·뽑기·꾸미기는 주 기기에서 하거나, 이 기기를 주 기기로 바꿔 주세요.'
  )
}

/** 고르지 않은 기록을 남겼다는 안내 (남긴 이름이 없으면 '') */
export function backupText(name: string | null | undefined): string {
  return name ? '고르지 않은 기록은 이 브라우저에 따로 남겨 두었어요.' : ''
}

/** 오류를 화면에 보여 줄 한국어로 (파이썬 message) */
export function message(err: unknown): string {
  if (err instanceof ApiError) return err.text
  if (err instanceof OnlineError) return err.message
  return `알 수 없는 문제가 생겼어요 (${err instanceof Error ? err.name : typeof err})`
}

// ---------- 화면과 주고받는 모양 ----------
/** 동기화 상태 (파이썬 view/online.py STATUSES + 웹의 stale_web) */
export type Status = 'off' | 'synced' | 'syncing' | 'offline' | 'conflict' | 'outdated' | 'helper' | 'stale_web'

/** 화면에 묻는 일: 충돌 고르기 / 새 시즌 안내(답 없음) / 같이 치는 중 막힌 동작 */
export type AskKind = 'conflict' | 'season' | 'blocked'
export interface ConflictInfo {
  /** 이 기기 기록 요약 (time: 이 기기 시각 ms) */
  local: Summary | null
  /** 서버 기록 요약 (time: 서버 updated_at 글자) */
  server: Summary | null
}
export interface SeasonInfo {
  text: string
}
export interface BlockedInfo {
  text: string
  /** 주 기기 이름 */
  otherName: string
  /** guard 에 넘긴 동작 이름 */
  action: string
}
export type AskInfo = ConflictInfo | SeasonInfo | BlockedInfo
/** 'blocked' 에서 이 값을 돌려주면 이 기기가 주 기기가 됩니다 */
export const TAKE_OVER = 'take_over'
/** 묻는 곳: conflict 면 'local' | 'server' | null(나중에), blocked 면 TAKE_OVER | null, season 은 답을 보지 않음 */
export type Asker = (kind: AskKind, info: AskInfo) => Promise<string | null>

/** 게임 기록이 바뀐 종류: 'all' 통째로 바뀜(받기·맞추기·시즌), 'money' 숫자만 (보석·우편함 반영) */
export type GameChange = 'all' | 'money'

// ---------- 페이지와 탭 ----------
/** 페이지 수명 (document.visibilityState, visibilitychange, pagehide) */
export interface PageLike {
  visibility(): string
  on(type: 'visibilitychange' | 'pagehide', cb: () => void): () => void
}

/** 브라우저의 페이지 (없으면 null: Node 등) */
export function browserPage(): PageLike | null {
  const doc = (globalThis as { document?: Document }).document
  const win = (globalThis as { window?: Window }).window
  if (!doc || !win) return null
  return {
    visibility: () => doc.visibilityState,
    on(type, cb) {
      const target: EventTarget = type === 'pagehide' ? win : doc
      target.addEventListener(type, cb)
      return () => target.removeEventListener(type, cb)
    },
  }
}

/** Web Locks (navigator.locks) 에서 쓰는 부분 */
export interface LockManagerLike {
  request<T>(name: string, options: { ifAvailable?: boolean }, cb: (lock: { name: string } | null) => Promise<T> | T): Promise<T>
}

/** 같은 브라우저의 탭 중 하나만 갖는 잠금 */
export interface TabLock {
  readonly held: boolean
  /** 잡아 봄 (기다리지 않음). 이 탭이 가졌으면 true */
  tryAcquire(): Promise<boolean>
  release(): void
}

export const LOCK_NAME = 'ssalmeok-sync'

/** Web Locks 로 만든 잠금. 잠금을 모르는 브라우저면 늘 이 탭이 가짐 (막을 수 없음) */
export function webLock(locks?: LockManagerLike | null, name: string = LOCK_NAME): TabLock {
  const mgr =
    locks === undefined ? ((globalThis as { navigator?: { locks?: unknown } }).navigator?.locks as LockManagerLike | undefined) : locks
  let held = false
  let release: (() => void) | null = null
  return {
    get held() {
      return held
    },
    tryAcquire() {
      if (held) return Promise.resolve(true)
      if (!mgr) {
        held = true
        return Promise.resolve(true)
      }
      return new Promise<boolean>((resolve) => {
        mgr
          .request(name, { ifAvailable: true }, (lock) => {
            if (!lock) {
              resolve(false)
              return undefined
            }
            held = true
            resolve(true)
            return new Promise<void>((r) => {
              release = r // 놓을 때까지 잡고 있음 (탭이 닫히면 브라우저가 놓음)
            })
          })
          .catch(() => resolve(false))
      })
    },
    release() {
      const r = release
      release = null
      held = false
      r?.()
    },
  }
}

// ---------- 서비스 ----------
export interface OnlineOptions {
  /** 서버 통로 (로그인하면 그 사람 이름으로 부름) */
  api: Api
  auth: Auth
  /** 지금 게임 (기록을 바꿀 때는 이 객체를 그 자리에서 고침: replace / mirror) */
  game: Game
  /** 게임 기록을 이 브라우저에 저장 (기본: store.saveRecord). 성공하면 true */
  saveGame?: () => boolean
  /** 동기화 상태 저장소 (기본 localStorage) */
  store?: SyncStore
  scheduler?: Scheduler
  /** 서버 시각 추정 (기본 CLOCK) */
  clock?: ServerClock
  /** 페이지 수명 (기본 브라우저, 없으면 떠날 때 올리기 없음) */
  page?: PageLike | null
  /** 탭 하나만 맞추게 하는 잠금 (기본 webLock()) */
  lock?: TabLock
  deviceName?: string
  appVersion?: string
  log?: (message: string) => void
  /** 실시간 초인종 통로 (net/live.ts, 없으면 주기 조회만) */
  live?: LiveTransport | null
}

/** 사용자 채널의 역할 (Presence 의 role) */
export type LiveRole = 'main' | 'helper' | 'watch'

/** 줄에서 차례가 왔을 때 할 일이 아니게 됨 (역할이 바뀜 등): 뒤처리(done)도 하지 않음 */
const SKIP: unique symbol = Symbol('skip')
type Skip = typeof SKIP

interface StartResult {
  plan: Plan
  d: Decision
  server: SyncRow | null
  got: SyncRecord | [number, Farm, number] | null
  backup: string | null
}

/** 반영 위치 비교 (키 순서와 상관없이) */
function sameJson(a: unknown, b: unknown): boolean {
  const norm = (v: unknown): unknown =>
    v !== null && typeof v === 'object' && !Array.isArray(v)
      ? Object.fromEntries(
          Object.keys(v)
            .sort()
            .map((k) => [k, norm((v as Record<string, unknown>)[k])]),
        )
      : v
  return JSON.stringify(norm(a)) === JSON.stringify(norm(b))
}

export class Online {
  readonly api: Api
  readonly auth: Auth
  readonly game: Game
  readonly store: SyncStore
  readonly clock: ServerClock
  readonly appVersion: string
  private readonly scheduler: Scheduler
  private readonly page: PageLike | null
  private readonly lock: TabLock
  private readonly deviceName: string | undefined
  private readonly log: (message: string) => void
  private readonly save: () => boolean

  // ----- 화면 상태 -----
  user: AuthUser | null = null
  /** {user_id, nickname, role, public_rank} (없으면 null) */
  profile: Record<string, unknown> | null = null
  /** 로그인했지만 프로필이 없음 (처음 로그인: 닉네임 정하기) */
  needProfile = false
  /** 주 기기 이름 (같이 치는 중) */
  otherName = ''
  /** 서버 기록을 쓴 더 새 버전 (outdated) */
  serverVersion = ''
  /** 찾은 새 웹 버전 (stale_web, 모르면 null) */
  staleVersion: string | null = null
  /** 마지막 실패 글 */
  error = ''
  /** 마지막 안내 글 */
  notice = ''
  /** 같이 치는 기기로 도는 중 */
  helping = false
  /** 주 기기: 지금 같이 치는 다른 기기 이름 */
  helpers: string[] = []
  /** 고르기를 기다리는 충돌 */
  conflict: { d: Decision; server: SyncRow | null } | null = null
  /** 이 탭이 맞추는 탭 (잠금을 가짐) */
  leader = false
  /** 다른 탭이 맞추고 있어 이 탭은 쉼 */
  otherTab = false
  /** 기록 맞추기 엔진 (처음 로그인해 맞출 때 만듦: 로그인하지 않으면 동기화 상태를 만들지 않음) */
  engine: SyncEngine | null = null
  /** 플레이 기록 (app/gameLog.ts, Session 이 넣음. 없으면 남기지 않음) */
  playLog: PlayLog | null = null

  // ----- 안쪽 상태 -----
  private syncStatus: Exclude<Status, 'stale_web'> = 'off'
  private stale = false
  /** 이번 로그인에서 켤 때 판단을 마쳐 주기적으로 올려도 됨 */
  started = false
  private dismissed = false
  private asking = false
  private stopped = false
  private running = false
  private loggingOut = false
  private profileBusy = false
  private wasMain = false
  private seasonTries = 0
  private gemsHeldNoted = false
  private reportedAt: number | null = null
  private lastPush: number | null = null
  private lastMirror: number | null = null
  private lastAbsorb: number | null = null
  /** hurryGems 를 불렀고 아직 그 보석을 실은 올리기가 시작되지 않음 (주 기기) */
  private hurryPending = false
  /** 지금 도는 올리기가 hurryGems 의 보석을 실었음: 끝나면 우편함을 곧 읽음 */
  private hurryCarried = false
  private mirrorHash: string | null = null
  private mirrorRow: SyncRow | null = null
  private flushing: Promise<void> | null = null
  /** 로그인 상태를 처음 알았음 (auth.onUser 의 첫 알림) */
  private userKnown = false
  /** 로그인 상태·탭 잠금 결과를 알기 전에 흔든 보석 (기록에 넣지 않고 들고 있다가 releaseShake 가 길을 정함) */
  private heldShake = 0
  /** 일이 있어 미뤄 둔 사용자 선택 (줄이 비면 함) */
  private deferred: (() => void) | null = null
  /** 떠 있는 안내 상자 (새 시즌): 닫힌 뒤 다음 질문을 띄움 */
  private openAsk: Promise<unknown> | null = null
  private queue: Promise<void> = Promise.resolve()
  /** 판단하는 동안 동작이 있었음 (synced 에서 곧 올리기, 이슈 #178) */
  private actedWaiting = false
  private pendingWork = 0
  private asker: Asker | null = null
  private readonly listeners = new Set<() => void>()
  private readonly gameListeners = new Set<(kind: GameChange) => void>()
  private readonly unsubs: (() => void)[] = []
  private readonly tracker = new Tracker()
  private readonly timer: Repeat
  private readonly fast: Repeat
  private readonly soon: Once
  // ----- 실시간 초인종 -----
  private readonly live: LiveTransport | null
  private liveCh: LiveHandle | null = null
  /** 들어간(들어갈) 사용자 채널 이름과 역할 */
  liveName: string | null = null
  liveRole: LiveRole | null = null
  /** 사용자 채널에 들어가 있음 */
  liveJoined = false
  /** 같이 치는 기기: Presence 에서 주 기기가 빠졌고 아직 돌아오지 않음 */
  mainGone = false
  private liveMains = new Set<string>()
  private liveSeq = 0
  private readonly bellMirror: Bell
  private readonly bellAbsorb: Bell
  private readonly bellTouch: Bell

  constructor(options: OnlineOptions) {
    this.api = options.api
    this.auth = options.auth
    this.game = options.game
    this.store = options.store ?? new SyncStore()
    this.clock = options.clock ?? CLOCK
    this.appVersion = options.appVersion ?? VERSION
    this.scheduler = options.scheduler ?? realScheduler
    this.page = options.page === undefined ? browserPage() : options.page
    this.lock = options.lock ?? webLock()
    this.deviceName = options.deviceName
    this.log = options.log ?? ((m) => console.warn(m))
    this.save = options.saveGame ?? (() => this.store.saveRecord(this.game.total, this.game.farm))
    this.timer = new Repeat(this.scheduler, () => this.tick())
    this.fast = new Repeat(this.scheduler, () => this.fastTick())
    this.soon = new Once(this.scheduler, () => this.uploadSoon())
    this.live = options.live ?? null
    this.bellMirror = new Bell(this.scheduler, () => this.ringMirror())
    this.bellAbsorb = new Bell(this.scheduler, () => this.ringAbsorb())
    this.bellTouch = new Bell(this.scheduler, () => this.ringTouch())
  }

  // ---------- 읽기 ----------
  get status(): Status {
    return this.stale ? 'stale_web' : this.syncStatus
  }

  get loggedIn(): boolean {
    return this.user !== null
  }

  /** 엔진 일이 줄에 있음 (파이썬 sync_busy) */
  get syncBusy(): boolean {
    return this.pendingWork > 0
  }

  /** 화면에 보일 보석: 기록의 보석 + 아직 기록에 들어가지 않은 이 기기의 흔들기 보석 (밀린 것·보냈지만 주 기기가 아직 반영하지 않은 것).
   * 밀린 보석은 기록에 굽지 않습니다 (구우면 두 번 들어감) */
  displayGems(): number {
    const base = this.game.gems + this.heldShake
    const e = this.engine
    if (e === null || this.user === null) return base
    const row = this.helping ? (this.mirrorRow ?? {}) : { absorbed_gems: e.absorbedGems() }
    return base + e.pendingGems(row)
  }

  // ---------- 알림 ----------
  /** 온라인 상태가 바뀔 때 부름. 돌려준 함수로 그만 받음 */
  onChange(cb: () => void): () => void {
    this.listeners.add(cb)
    return () => this.listeners.delete(cb)
  }

  /** 게임 기록이 바뀔 때 부름 (서버 기록 받기·맞추기는 'all', 보석·우편함 반영은 'money') */
  onGame(cb: (kind: GameChange) => void): () => void {
    this.gameListeners.add(cb)
    return () => this.gameListeners.delete(cb)
  }

  /** 화면에 묻는 곳 (하나만. 없으면 묻지 않음: 충돌은 상태만 conflict) */
  onAsk(cb: Asker): () => void {
    this.asker = cb
    return () => {
      if (this.asker === cb) this.asker = null
    }
  }

  private changed(): void {
    this.updateLive() // 로그인·역할에 맞춰 사용자 채널을 열고 닫음
    for (const cb of [...this.listeners]) {
      try {
        cb()
      } catch (e) {
        this.log(`[온라인] 알림 처리 중 오류: ${String(e)}`)
      }
    }
  }

  private emitGame(kind: GameChange): void {
    for (const cb of [...this.gameListeners]) {
      try {
        cb(kind)
      } catch (e) {
        this.log(`[온라인] 게임 알림 처리 중 오류: ${String(e)}`)
      }
    }
  }

  /** 시험용: 하던 일이 모두 끝날 때까지 기다림 (파이썬 wait_idle) */
  idle(): Promise<void> {
    return this.tracker.idle()
  }

  // ---------- 켜고 끄기 ----------
  /** 켭니다: 탭 잠금을 잡아 보고, 로그인을 지켜보고, 시간표를 겁니다. 잠금을 잡아 본 뒤 끝남 */
  start(): Promise<void> {
    if (this.running || this.stopped) return Promise.resolve()
    this.running = true
    this.unsubs.push(this.auth.onUser((u) => this.onUser(u)))
    if (this.page) {
      const page = this.page
      this.unsubs.push(
        page.on('visibilitychange', () => {
          if (page.visibility() === 'hidden') void this.flush()
        }),
      )
      this.unsubs.push(page.on('pagehide', () => void this.flush()))
    }
    this.timer.start(SYNC_EVERY_MS)
    this.fast.start(FAST_MS)
    return this.tracker.track(this.acquire()).then(() => undefined)
  }

  /** 멈춥니다 (시간표·알림을 끄고 탭 잠금을 놓음). 다시 켜지 않습니다 */
  stop(): void {
    if (this.stopped) return
    this.stopped = true
    this.hurryPending = false
    this.hurryCarried = false
    this.timer.stop()
    this.fast.stop()
    this.soon.stop()
    this.bellMirror.stop()
    this.bellAbsorb.stop()
    this.bellTouch.stop()
    this.leaveLive()
    for (const u of this.unsubs.splice(0)) u()
    if (this.leader) this.lock.release()
    this.leader = false
  }

  private async acquire(): Promise<boolean> {
    try {
      return await this.acquireLock()
    } finally {
      this.releaseShake()
    }
  }

  private async acquireLock(): Promise<boolean> {
    if (this.leader) return true
    const got = await this.lock.tryAcquire()
    if (this.stopped) {
      if (got) this.lock.release()
      return false
    }
    if (!got) {
      if (!this.otherTab) {
        this.otherTab = true
        this.notice = OTHER_TAB_TEXT
        this.changed()
      }
      return false
    }
    this.leader = true
    if (this.otherTab) {
      this.otherTab = false
      if (this.notice === OTHER_TAB_TEXT) this.notice = ''
    }
    this.changed()
    if (this.profile !== null) this.gotProfile(this.profile)
    else if (this.user !== null && !this.needProfile) this.loadProfile()
    return true
  }

  // ---------- 로그인 ----------
  /** 로그인 화면으로 보냅니다 (돌아오면 onUser 가 알림) */
  async login(provider: string): Promise<void> {
    this.error = ''
    try {
      await this.auth.signIn(provider)
    } catch (e) {
      this.error = message(e)
      this.changed()
    }
  }

  /** 처음 로그인: 닉네임을 정해 프로필을 만듭니다. 오류 글 또는 '' (닉네임 칸 아래에 보임) */
  async createProfile(nickname: string): Promise<string> {
    try {
      const p = await this.auth.createProfile(nickname)
      this.gotProfile(p)
      return ''
    } catch (e) {
      return message(e)
    }
  }

  /** 로그아웃: 바뀐 기록을 먼저 올려 보고(같이 치는 중이면 밀린 횟수를 보냄, 실패해도 괜찮음) 로그인 정보를 지웁니다. 이 기기 기록은 그대로 */
  async logout(): Promise<void> {
    if (this.user === null) return
    this.loggingOut = true
    this.hurryPending = false
    this.hurryCarried = false
    const engine = this.engine
    const helping = this.helping
    const upload = this.started && (this.syncStatus === 'synced' || this.syncStatus === 'offline') && !helping
    try {
      if (engine !== null && this.leader && !this.stale && (helping || upload)) {
        await this.serial(async () => {
          try {
            if (helping) await engine.push()
            else {
              const [t, f] = this.snapshot()
              const counted = engine.unsent()
              if (await this.needsUpload(t, f)) await engine.tick(t, f, { force: true, counted })
              this.settleGems()
            }
          } catch {
            // 다음에 로그인할 때 다시 맞춤
          }
        })
      }
      this.user = null // 아래 로그아웃 알림을 '로그인이 풀림'으로 보지 않게
      this.signedOut(true)
      try {
        await this.auth.signOut()
      } catch {
        // 이 브라우저의 로그인은 지워짐
      }
    } finally {
      this.loggingOut = false
      this.notice = '로그아웃했어요. 이 기기의 기록은 그대로예요.'
      this.changed()
    }
  }

  /** 닉네임 정하기 화면의 [다른 계정으로 로그인]: 방금 만들어진 빈 계정(프로필 없음)을 서버에서 지우고(PC 의 '빈 계정 지우기',
   * cleanup_new) 로그아웃합니다. 이미 쓰던 계정(not_new)이거나 서버에 닿지 않으면 지우지 않고 로그아웃만 합니다 (빈 계정은 해가 없음) */
  async leaveNewAccount(): Promise<void> {
    if (this.user !== null && this.needProfile) {
      try {
        await this.auth.cleanupNew()
      } catch (e) {
        this.log(`[온라인] 빈 계정을 지우지 못함: ${message(e)}`)
      }
    }
    await this.logout()
  }

  private onUser(user: AuthUser | null): void {
    if (this.stopped) return
    this.userKnown = true
    try {
      this.userChanged(user)
    } finally {
      this.releaseShake()
    }
  }

  private userChanged(user: AuthUser | null): void {
    const prev = this.user?.id ?? null
    const next = user?.id ?? null
    this.user = user
    if (prev === next) return // 토큰 새로 받기 등
    if (prev !== null) {
      this.signedOut(false)
      if (next === null && !this.loggingOut) this.error = LOGIN_LOST_TEXT
    }
    if (next !== null) this.loadProfile()
    this.changed()
  }

  private loadProfile(): void {
    if (this.profileBusy || this.user === null) return
    this.profileBusy = true
    const uid = this.user.id
    void this.tracker.track(
      this.auth.myProfile().then(
        (p) => {
          this.profileBusy = false
          if (this.user?.id === uid) this.gotProfile(p)
        },
        (e) => {
          this.profileBusy = false
          if (this.user?.id !== uid) return
          this.syncStatus = 'offline' // 오프라인이면 조용히 상태만 (60초마다 다시)
          if (!(e instanceof NetError)) this.error = message(e)
          this.changed()
        },
      ),
    )
  }

  /** 프로필을 받은 뒤: 없으면 닉네임 정하기를 기다리고, 있으면 (이 탭이 맞추는 탭이면) 동기화를 시작합니다 */
  private gotProfile(profile: Record<string, unknown> | null, ask = true): void {
    this.profile = profile
    this.needProfile = profile === null
    this.started = false
    this.dismissed = false
    this.helping = false
    this.helpers = []
    if (profile === null || !this.leader || this.stale) {
      this.syncStatus = 'off'
      this.changed()
      return
    }
    this.ensureEngine()
    this.changed()
    this.reportDevice()
    this.beginSync(ask)
  }

  private signedOut(forget: boolean): void {
    const engine = this.engine
    if (forget && engine !== null) this.serial(async () => engine.forget()).catch(() => {})
    this.profile = null
    this.needProfile = false
    this.actedWaiting = false
    this.started = false
    this.dismissed = false
    this.syncStatus = 'off'
    this.otherName = ''
    this.serverVersion = ''
    this.conflict = null
    this.helping = false
    this.helpers = []
    this.reportedAt = null
    this.mirrorHash = null
    this.mirrorRow = null
    this.wasMain = false
    this.soon.stop()
  }

  private ensureEngine(): SyncEngine {
    if (this.engine === null) {
      this.engine = new SyncEngine({
        api: this.api,
        userId: () => this.user?.id ?? null,
        store: this.store,
        deviceName: this.deviceName,
        clock: this.clock,
        appVersion: this.appVersion,
        crops: () => this.game.tables.cropRows(),
        log: this.log,
      })
    }
    return this.engine
  }

  // ---------- 한 줄 ----------
  /** 엔진 일을 줄 뒤에 세웁니다 (한 번에 하나). 결과 그대로 */
  private serial<T>(fn: () => Promise<T>): Promise<T> {
    const p = this.queue.then(fn)
    this.queue = p.then(
      () => undefined,
      () => undefined,
    )
    return this.tracker.track(p)
  }

  /** 동기화 일 (파이썬 _sync_job): work 가 끝나면 syncBusy 를 풀고 done(결과, 오류). done 도 같은 줄 차례 안에서 돌아
   * 엔진 상태를 다른 일과 섞지 않습니다 (done 이 새 일을 부르면 그 일은 이 뒤에 섬) */
  private syncJob<T>(
    name: string,
    work: () => Promise<T | Skip>,
    done: (res: T | null, err: unknown) => void | Promise<void>,
  ): Promise<void> {
    this.pendingWork++
    return this.serial(async () => {
      if (this.stale) {
        // 줄에서 기다리는 사이 새 버전을 알게 됨: 이 페이지에서는 더 올리거나 보내지 않음
        this.pendingWork--
        return
      }
      let res: T | Skip | null = null
      let err: unknown = null
      try {
        res = await work()
      } catch (e) {
        err = e ?? new Error('알 수 없는 오류')
      }
      this.pendingWork--
      try {
        if (res !== SKIP) await done(res, err)
      } catch (e) {
        this.log(`[온라인] ${name} 뒤처리 중 오류: ${String(e)}`)
      }
      this.runDeferred()
    })
  }

  /** 줄이 비면, 일이 있어 미뤄 둔 사용자 선택(충돌 고르기·여기를 주 기기로)을 합니다 (버리지 않음) */
  private runDeferred(): void {
    if (this.pendingWork > 0 || this.deferred === null) return
    const f = this.deferred
    this.deferred = null
    f()
  }

  /** 지금 이 기기가 주 기기로 올려도 되는지 (줄에서 차례가 왔을 때 다시 봄: 앞의 일이 같이 치기로 바꿨을 수 있음) */
  private mainTurn(engine: SyncEngine): boolean {
    return !this.helping && engine.role !== HELPER
  }

  /** 주 기기 올리기 일 (60초·3초·지금 동기화·떠날 때). 차례가 왔을 때 같이 치는 기기가 됐으면 올리지 않고,
   * 떠날 때(leave)면 밀린 몫만 보냄 */
  private async uploadWork(engine: SyncEngine, opts: { leave?: boolean; force?: boolean } = {}): Promise<Decision | null | Skip> {
    if (!this.mainTurn(engine)) {
      if (opts.leave && this.helping) {
        const u = engine.unsent()
        if (u.presses || u.clicks || u.gems) await engine.push()
      }
      return SKIP
    }
    if (this.hurryPending && engine.unsent().gems > 0) {
      // 이 올리기가 hurryGems 의 보석을 실음 (그 전에 시작한 올리기는 싣지 않았으므로 표시를 쓰지 않음)
      this.hurryPending = false
      this.hurryCarried = true
    }
    const [t, f] = this.snapshot()
    const counted = engine.unsent()
    if (!opts.force && !(await this.needsUpload(t, f))) return null
    return engine.tick(t, f, { force: true, counted })
  }

  /** 올리거나 비교할 지금 기록 (먼저 저장). 줄에서 자기 차례가 된 일 안에서 부릅니다 */
  private snapshot(): [number, Farm] {
    this.saveGame()
    return [this.game.total, structuredClone(this.game.farm)]
  }

  private saveGame(): boolean {
    try {
      return this.save()
    } catch (e) {
      this.log(`[온라인] 게임을 저장하지 못했어요: ${String(e)}`)
      return false
    }
  }

  /** 엔진이 서버 기록에 넣은 보석(appliedGems)을 화면 기록에 더함 -> 게임 저장 -> 알림(ack). 같이 치는 중에는 하지 않음
   * (화면 기록이 서버 기록의 복사본이라 곧 바뀜: 다음에 주 기기로 올릴 때 엔진이 다시 넣고 다시 알려 줌) */
  private settleGems(): void {
    const e = this.engine
    if (e === null || this.helping) return
    const n = e.appliedGems()
    if (n <= 0) return
    this.game.addGems(n)
    this.saveGame()
    e.ackAppliedGems(n)
    this.emitGame('money')
  }

  private noteGemsHeld(): void {
    if (this.engine?.gemsHeld && !this.gemsHeldNoted) {
      this.gemsHeldNoted = true
      this.notice = GEMS_HELD_TEXT
      this.changed()
    }
  }

  /** 마지막 동기화 뒤 올릴 것이 있는지: 기록이 바뀜, 밀린 보석(우편함 길·기록 길), 아직 화면에 더하지 않은 보석 */
  private async needsUpload(total: number, farm: Farm): Promise<boolean> {
    const e = this.engine
    if (e === null) return false
    if (e.unsent().gems > 0 || e.appliedGems() > 0) return true
    return (await recordHash(total, farm, this.game.tables.cropRows())) !== e.state.last_synced_local_hash
  }

  // ---------- 화면 쪽 입구 ----------
  /** 같이 치기 동안 셀 때인지: 같이 치는 중이거나, 주 기기로 동기화 중일 때 */
  private counting(): boolean {
    if (this.engine === null || !this.leader || this.user === null || this.profile === null) return false
    if (this.helping) return true
    if (this.stale) return this.started
    return this.syncStatus === 'synced' || this.syncStatus === 'syncing' || this.syncStatus === 'offline'
  }

  /** 다른 탭이 맞추고 있어 이 탭은 보기만 함 (count 는 하지 않고 guard 는 막음) */
  get viewOnly(): boolean {
    return this.otherTab && !this.leader
  }

  /** 흔들기 보석을 엔진의 밀린 몫으로 보낼 때인지: 로그인해 맞추는 탭이면 늘 (프로필을 받기 전·주 기기·같이 치기·판단 중·충돌·
   * 오프라인·새 버전 모두). 판단 전이나 판단 중에 기록에 바로 더하면, 그 판단이 서버 기록으로 바꿔 끼울 때(같이 치기·받기·이어 받기)
   * 보석이 사라짐. 엔진이 없으면 만듦 (밀린 몫은 계정별: countOwn) */
  private gemRoute(): boolean {
    return this.user !== null && this.leader
  }

  /** 로그인 상태나 탭 잠금 결과를 아직 모름: 흔든 보석의 길을 정할 수 없음 */
  private shakePending(): boolean {
    return !this.stopped && (!this.userKnown || (!this.leader && !this.otherTab))
  }

  /** 들고 있던 보석의 길을 정합니다 (로그인 상태·탭 잠금 결과를 알게 될 때마다 부름) */
  private releaseShake(): void {
    if (this.heldShake <= 0 || this.shakePending()) return
    const g = this.heldShake
    this.heldShake = 0
    if (this.viewOnly) {
      this.log(`[온라인] 다른 탭이 맞추는 중이라 이 탭에서 흔든 보석 ${g}개는 넣지 않았어요`)
      this.emitGame('money')
      return
    }
    this.count(0, g)
  }

  /** 터치(센 키 입력)와 흔들기 보석을 알립니다. 키 입력은 Game.press 가 이미 기록에 넣은 것이고, 같이 치기 동안 밀린 몫에도 더해
   * localStorage 에 바로 씁니다 (같이 치는 기기면 우편함으로 보내고, 주 기기면 다른 기기로 넘길 때 보낼 몫).
   * 흔들기 보석은 이것 하나로 넘깁니다 (화면이 game.addGems 를 따로 부르지 않음). 로그인해 맞추는 중이면 역할과 상관없이 밀린 몫으로
   * 보내고(주 기기도 우편함 길: 보석만 보낸 뒤 자기 우편함 줄을 읽어 기록에 넣음), 화면에는 displayGems 로 더해 보입니다.
   * 로그인하지 않았으면 기록에 바로 더하고 저장합니다. 다른 탭이 맞추는 중이면(viewOnly) 아무것도 하지 않습니다.
   * 로그인 상태나 탭 잠금 결과를 아직 모르면 보석을 들고 있다가(displayGems 에는 보임) 알게 되면 위 길로 보냅니다 */
  count(presses: number, gems = 0): void {
    if (this.viewOnly) return
    const g = countOf(gems)
    if (g > 0) {
      if (this.shakePending()) {
        this.heldShake += g // 로그인 상태·탭 잠금 결과를 알면 길을 정함 (그 전에 기록에 넣으면 판단이 바꿔 끼울 때 사라질 수 있음)
        this.emitGame('money')
      } else if (this.gemRoute()) {
        this.ensureEngine().countOwn(0, g)
        this.changed()
        this.emitGame('money') // 보이는 보석(displayGems)이 바뀜
        this.farmChanged() // 주 기기면 곧 보냄
      } else {
        this.game.addGems(g)
        this.saveGame()
        this.emitGame('money')
      }
    }
    const p = countOf(presses)
    if (p > 0 && this.counting()) this.engine?.count(p, 0)
  }

  /** 농장을 바꾸는 동작(사기·뽑기·켜기·스킨/글꼴 고르기 등) 앞에서 부릅니다. true 면 해도 됨.
   * 같이 치는 기기면 false 를 돌려주고 화면에 묻습니다 ('blocked'): TAKE_OVER 를 고르면 이 기기가 주 기기가 됩니다.
   * 다른 탭이 맞추는 중이면(viewOnly) 묻지 않고 false */
  guard(action = ''): boolean {
    if (this.viewOnly) return false // 다른 탭이 맞추는 중: 이 탭은 보기만
    if (!this.helping) return true
    if (!this.asking && this.asker !== null) void this.tracker.track(this.askBlocked(action))
    return false
  }

  /** 흔들기 보석을 count 로 넘긴 직후: 그 보석이 기록에 빨리 들어가 쓸 수 있게 합니다 (화면에는 displayGems 로 이미 보임).
   * 같이 치는 기기면 다음 5초 확인에서 바로 우편함으로 보내고, 주 기기면 3초 뒤 올리기(보석만 우편함으로 보냄)가 끝난 뒤
   * 다음 5초 확인에서 바로 자기 우편함 줄을 읽어 기록에 넣습니다 (보통 30초 간격을 기다리지 않음) */
  hurryGems(): void {
    if (this.stopped || this.stale || !this.leader || this.user === null) return
    if (this.helping) {
      this.lastPush = null
      return
    }
    // 올리기는 count 가 이미 farmChanged 로 3초 뒤에 걸어 둠. 여기서는 그 올리기가 끝난 뒤 우편함을 곧 읽게 표시만
    this.hurryPending = true
  }

  /** 주 기기에서 농장을 바꿈 (산 것 등): 1분을 기다리지 않고 곧 올립니다 */
  farmChanged(): void {
    if (this.stopped || this.stale || !this.leader || this.user === null || this.helping) return
    if (!this.started) {
      // 켤 때 판단·다시 판단하는 중: 끝나면(synced) 곧 올리도록 기억 (이슈 #178, 파이썬과 같음)
      this.actedWaiting = true
      return
    }
    this.soon.start(SOON_MS)
  }

  /** 지금 동기화 (계정 화면의 버튼): 막혀 있던 질문도 다시 합니다 */
  syncNow(): void {
    if (this.user === null || this.profile === null || this.syncBusy || this.stale || !this.leader) return
    this.dismissed = false
    this.error = ''
    const engine = this.engine
    if (engine === null) return
    if (this.helping && this.syncStatus !== 'outdated') {
      this.pushNow(() => this.mirror())
      return
    }
    if (this.syncStatus === 'conflict') {
      // 서버 기록을 새로 읽고 다시 판단해 물음: 저장해 둔 충돌은 그 사이 다른 기기가 올렸으면 낡았을 수 있음 (이슈 #178)
      this.beginSync(true)
    } else if (this.started && this.syncStatus !== 'outdated') {
      this.syncStatus = 'syncing'
      this.changed()
      void this.syncJob(
        'sync-now',
        () => this.uploadWork(engine, { force: true }),
        (d, err) => this.periodicDone(d, err),
      )
    } else {
      this.beginSync(true)
    }
  }

  /** 정책 확인이 새 웹 버전을 찾음: 올리기를 멈추고 새로 고침을 안내합니다 */
  newVersion(version: string): void {
    this.markStale(version, staleText(version))
  }

  /** 정책 확인(익명)에서 지금 시즌 번호를 알게 됨. 주 기기로 동기화 중이고 이 기록이 지난 시즌이면 바로 다시 판단합니다 */
  seasonSeen(season: number): void {
    if (!Number.isInteger(season) || season < 1) return
    if (this.stopped || this.stale || this.user === null || this.profile === null || !this.started || this.helping) return
    if (this.syncBusy || this.asking || this.syncStatus === 'outdated' || this.syncStatus === 'conflict') return
    if (seasonOf(this.game.farm) >= season) return
    this.started = false
    this.beginSync(!this.dismissed)
  }

  /** 받은 정책 번호를 서버에 알립니다 (로그인했을 때만, app/policySync.ts 가 부름). 서버 답, 아니면 null */
  async reportPolicy(version: number): Promise<PolicyHead | null> {
    if (this.stopped || this.user === null) return null
    try {
      return await policySeen(this.api, version, this.appVersion, this.clock)
    } catch {
      return null
    }
  }

  /** 화면을 떠날 때 한 번 (visibilitychange -> hidden, pagehide): 주 기기면 바뀐 기록을 올리고, 같이 치는 기기면 밀린 몫을 보냅니다.
   * 둘이 같이 와도 한 번만 (하는 중이면 그 일을 돌려줌) */
  flush(): Promise<void> {
    this.saveGame() // 먼저 이 브라우저에 (pagehide 뒤 비동기 일은 끝나지 못할 수 있음)
    if (this.flushing !== null) return this.flushing
    const engine = this.engine
    if (engine === null || !this.leader || this.stale || this.stopped || this.user === null || this.profile === null || !this.started) {
      return Promise.resolve()
    }
    engine.persist()
    if (this.helping) {
      const u = engine.unsent()
      if (!(u.presses || u.clicks || u.gems)) return Promise.resolve()
    } else if (!(this.syncStatus === 'synced' || this.syncStatus === 'offline' || this.syncStatus === 'syncing')) {
      return Promise.resolve()
    }
    // 무엇을 할지(올리기 / 밀린 몫 보내기)는 줄에서 차례가 왔을 때 역할을 보고 정함 (앞의 판단이 역할을 바꿀 수 있음)
    const p = this.syncJob(
      'leave',
      () => this.uploadWork(engine, { leave: true }),
      (d, err) => this.periodicDone(d, err),
    )
    const f = p.finally(() => {
      this.flushing = null
    })
    this.flushing = f
    return f
  }

  // ---------- 시간표 ----------
  /** 60초마다: 다른 탭이 맞추던 중이면 잠금을 다시 잡아 보고, 프로필 다시 받기 / 기기 버전 알리기 / 시작 판단 다시 / 바뀐 기록 올리기 */
  private tick(): void {
    if (this.stopped || this.stale) return
    if (!this.leader) {
      void this.tracker.track(this.acquire())
      return
    }
    if (this.syncBusy || this.asking || this.user === null) return
    if (this.profile === null) {
      if (!this.needProfile) this.loadProfile()
      return
    }
    if (this.reportedAt === null || this.clock.now() - this.reportedAt >= REPORT_EVERY_MS) this.reportDevice()
    if (!this.started) {
      if (this.syncStatus === 'outdated') return // 이 앱이 바뀌지 않는 한 그대로
      this.beginSync(!this.dismissed)
      return
    }
    if (this.helping) return
    this.periodic()
  }

  /** 5초마다: 역할에 맞는 같이 치기 일을 하나 (각 일의 간격은 net/sync.py 의 *_EVERY) */
  private fastTick(): void {
    if (this.stopped || this.stale || !this.leader) return
    const engine = this.engine
    if (engine === null) return
    engine.persist()
    if (this.syncBusy || this.asking || this.user === null || this.profile === null || !this.started) return
    const now = this.clock.now()
    if (this.helping) {
      const u = engine.unsent()
      if (due(this.lastPush, now, u.presses || u.clicks || u.gems ? PUSH_EVERY_MS : PRESENCE_EVERY_MS)) this.pushNow()
      else if (this.syncStatus !== 'outdated' && due(this.lastMirror, now, this.mirrorEvery())) this.mirror()
      return
    }
    if (this.syncStatus !== 'synced' && this.syncStatus !== 'offline') return
    if (due(this.lastAbsorb, now, this.absorbEvery())) {
      this.absorb()
      return
    }
    const seen = [engine.lastUpload, engine.lastTouch].filter((t): t is number => t !== null)
    if (due(seen.length ? Math.max(...seen) : null, now, TOUCH_EVERY_MS)) this.touch()
  }

  // ---------- 실시간 초인종 ----------
  /** 같이 치는 기기가 서버 기록을 읽는 간격: saves 알림이 살아 있으면 길게 (주 기기가 Presence 에서 빠졌으면 원래대로) */
  mirrorEvery(): number {
    return this.liveJoined && this.liveRole === 'helper' && !this.mainGone ? MIRROR_LIVE_EVERY_MS : MIRROR_EVERY_MS
  }

  absorbEvery(): number {
    if (this.liveJoined && this.liveRole === 'main') return ABSORB_LIVE_EVERY_MS
    return this.helpers.length ? ABSORB_EVERY_MS : ABSORB_IDLE_EVERY_MS
  }

  /** 지금 열어야 할 사용자 채널 ([이름, 역할]), 닫아야 하면 null, 그대로 두면 'keep' */
  private wantLive(): [string, LiveRole] | null | 'keep' {
    if (!this.leader || this.stale || this.stopped || this.user === null || this.profile === null || this.engine === null) return null
    const name = `user:${this.user.id}`
    if (this.helping) return [name, 'helper']
    if (this.started) return [name, 'main']
    if (name === this.liveName) return 'keep' // 다시 판단하는 중: 끝날 때까지 그대로
    if (this.syncStatus === 'conflict' || this.syncStatus === 'outdated') return [name, 'watch']
    return 'keep' // 켤 때 판단 중: 역할이 정해지면 엶
  }

  private updateLive(): void {
    if (this.live === null) return
    const want = this.wantLive()
    if (want === 'keep') return
    if (want === null) return this.leaveLive()
    if (want[0] === this.liveName && want[1] === this.liveRole) return
    this.leaveLive()
    this.openLive(want[0], want[1])
  }

  private openLive(name: string, role: LiveRole): void {
    const live = this.live as LiveTransport
    const engine = this.engine as SyncEngine
    const seq = ++this.liveSeq
    const mine = () => this.liveSeq === seq
    const filter = `user_id=eq.${name.slice('user:'.length)}`
    const key = engine.deviceId
    this.liveName = name
    this.liveRole = role
    this.liveJoined = false
    this.mainGone = false
    this.liveMains = new Set()
    const tables = role === 'helper' ? [{ table: 'saves', filter }] : role === 'main' ? [{ table: 'press_inbox', filter }] : []
    const handle = live.open(
      { name, tables, presenceKey: key },
      {
        status: (st) => {
          if (!mine()) return
          const was = this.liveJoined
          this.liveJoined = st === 'joined'
          if (!this.liveJoined || was) return
          this.liveCh?.track({ device: key, name: this.deviceName ?? '', role, app: this.appVersion })
          if (role === 'helper') this.bellMirror.ring() // (다시) 들어감: 끊긴 사이 놓친 것을 한 번 읽어 메움
          else if (role === 'main') this.bellAbsorb.ring()
        },
        change: (table) => {
          if (!mine()) return
          if (table === 'saves' && role === 'helper') this.bellMirror.ring()
          else if (table === 'press_inbox' && role === 'main') this.bellAbsorb.ring()
        },
        presence: (state) => {
          if (mine()) this.onPresence(state, key, role)
        },
      },
    )
    if (mine()) this.liveCh = handle
  }

  private leaveLive(): void {
    this.liveSeq++
    const ch = this.liveCh
    this.liveCh = null
    this.liveName = null
    this.liveRole = null
    this.liveJoined = false
    this.mainGone = false
    this.liveMains = new Set()
    ch?.leave()
  }

  private onPresence(state: PresenceState, me: string, role: LiveRole): void {
    const mains = new Set(
      Object.entries(state)
        .filter(([k, metas]) => k !== me && metas.some((m) => m.role === 'main'))
        .map(([k]) => k),
    )
    if (role === 'helper') {
      if (this.liveMains.size && !mains.size) {
        this.mainGone = true
        this.bellMirror.ring() // 주 기기가 빠짐: 바로 한 번 읽고, 그 뒤는 원래 간격으로
      } else if (mains.size && this.mainGone) this.mainGone = false
    } else if (role === 'main' && [...mains].some((k) => !this.liveMains.has(k))) {
      this.bellTouch.ring() // 다른 기기가 주 기기라고 함: 이어 받겼는지 바로 확인
    }
    this.liveMains = mains
  }

  /** 주 기기로 우편함 읽기·touch 를 할 때인지 */
  private mainReady(): boolean {
    return (
      !this.stopped &&
      !this.stale &&
      this.leader &&
      !this.helping &&
      this.started &&
      !this.asking &&
      this.user !== null &&
      this.profile !== null &&
      (this.syncStatus === 'synced' || this.syncStatus === 'offline')
    )
  }

  private ringMirror(): boolean {
    if (this.stopped || this.stale || !this.helping || !this.started || this.asking || this.syncStatus === 'outdated') return true
    if (this.syncBusy) return false
    this.mirror()
    return true
  }

  private ringAbsorb(): boolean {
    if (!this.mainReady()) return true
    if (this.syncBusy) return false
    this.absorb()
    return true
  }

  private ringTouch(): boolean {
    if (!this.mainReady()) return true
    if (this.syncBusy) return false
    this.touch()
    return true
  }

  private uploadSoon(): void {
    if (this.stopped || this.stale || this.asking || this.helping || !this.started || this.syncStatus === 'outdated') return
    if (this.syncBusy) {
      this.soon.start(SOON_MS) // 다른 동기화가 끝나면 다시
      return
    }
    this.periodic()
  }

  /** 기기 버전 알리기 (실패는 조용히, 알린 시각은 보내기 전에 적어 실패해도 1시간 뒤에 다시) */
  private reportDevice(): void {
    const engine = this.engine
    if (engine === null || this.stopped || !this.leader || this.user === null || this.profile === null) return
    this.reportedAt = this.clock.now()
    this.serial(() => engine.reportDevice()).catch(() => {})
  }

  // ---------- 켤 때 판단 ----------
  /** 켤 때·로그인 직후·주 기기가 바뀐 것 같을 때: 서버 기록 전체를 받아 할 일을 정합니다. ask: 충돌이면 바로 묻기 */
  beginSync(ask = true): void {
    if (this.syncBusy || this.stopped || this.stale || !this.leader || this.user === null || this.profile === null) return
    const engine = this.ensureEngine()
    const was = { main: this.wasMain, helping: this.helping }
    this.syncStatus = 'syncing'
    this.changed()
    void this.syncJob<StartResult>(
      'start',
      async () => {
        const [total, farm] = this.snapshot()
        const counted = engine.unsent()
        const [d0, server] = await engine.checkStart(total, farm, this.clock.now())
        let d = d0
        const plan = planStart(d, server, engine.role, engine.deviceId, this.clock.now())
        if (plan === HELP) {
          // 다른 기기가 주 기기: 같이 치기로 (주 기기였으면 올리지 못한 것은 백업). 더 새 버전이 주 기기면 역할도 적지 않음
          if (d.action === OUTDATED) return { plan, d, server, got: null, backup: null }
          return { plan, d, server, got: null, backup: await engine.becomeHelper(total, farm) }
        }
        if (plan === RESUME) return { plan, d, server, got: await this.claimLoop(server as SyncRow, false), backup: null }
        let got: SyncRecord | null = null
        if (d.localReset) d = { ...d, backup: engine.seasonBackup(d.oldSeason, total, farm) } // 초기화하기 전에 남김
        const rec = d.record ?? [total, farm]
        if (d.action === UPLOAD) {
          if (engine.role === HELPER || d.localReset) {
            // 같이 치던 기기인데 서버 기록이 없음 / 새 시즌으로 초기화한 기록: 밀린 횟수는 더 쓸 데가 없음
            engine.dropUnsent()
            await engine.upload(rec[0], rec[1])
          } else {
            await engine.upload(rec[0], rec[1], { counted })
          }
        } else if (d.action === DOWNLOAD) {
          got = await engine.download(server)
        }
        return { plan, d, server, got, backup: null }
      },
      (res, err) => this.startDone(res, err, ask, was),
    )
  }

  /** 같이 치던 이 기기가 주 기기가 됨: 밀린 몫을 먼저 우편함에 보내고(주 기기로서 거기서 반영), 서버 기록을 이 기기 이름으로 적습니다.
   * 그 사이 다른 기기가 쓰면 다시 읽어 세 번까지. force 가 아니면(저절로 이어 받기) 그 사이 다른 기기가 주 기기가 됐을 때 멈춤 */
  private async claimLoop(server: SyncRow, force: boolean): Promise<[number, Farm, number]> {
    const engine = this.engine as SyncEngine
    await engine.push()
    let row = server
    for (let i = 0; i < 3; i++) {
      try {
        return await engine.claim(row)
      } catch (e) {
        if (!(e instanceof LeaseLostError)) throw e
        const fresh = await engine.fetchServer()
        if (i === 2 || !fresh || (!force && otherDeviceActive(fresh, engine.deviceId, this.clock.now()))) throw e
        row = fresh
      }
    }
    throw new LeaseLostError()
  }

  private async startDone(res: StartResult | null, err: unknown, ask: boolean, was: { main: boolean; helping: boolean }): Promise<void> {
    if (err !== null || res === null) return this.syncFailed(err)
    const { plan, d, server, got, backup } = res
    if (plan === HELP) {
      await this.becameHelper(server, d, backup, was.main && !was.helping, was.helping)
      return
    }
    if (plan === RESUME) {
      this.becameMain(got as [number, Farm, number])
      this.seasonNotice(d, d.stale)
      return
    }
    this.helping = false
    if (d.action === OUTDATED) {
      this.outdated(d.serverVersion)
      return
    }
    if (d.action === UPLOAD || d.action === DOWNLOAD || d.action === NOTHING) {
      if (got !== null) this.applySynced(got as SyncRecord)
      else if (d.moved) this.applyRecord(d) // 새 시즌으로 바꾼 이 기기 기록 (방금 올린 것과 같음)
      this.settleGems() // 올리거나 받은 뒤 (받으면 엔진이 지움)
      this.synced()
      this.seasonNotice(d, d.localReset || (got !== null && d.stale))
      this.noteGemsHeld()
      return
    }
    if (d.moved) {
      // 고르기 전에 이 기기 기록부터 새 시즌으로 (고르는 두 기록이 같은 시즌)
      this.applyRecord(d)
      this.seasonNotice(d, d.localReset)
    }
    this.started = false
    this.syncStatus = 'conflict'
    this.conflict = { d, server }
    this.changed()
    if (ask && !this.dismissed) {
      const open = this.openAsk ?? Promise.resolve() // 새 시즌 안내가 떠 있으면 닫힌 뒤에
      void this.tracker.track(open.then(() => this.askConflict()))
    }
  }

  // ----- 기록 바꾸기 -----
  /** 서버에서 받은 기록으로 바꿉니다 (불러오기와 같은 길: replace, 저장, 'all'). why: 플레이 기록의 종류 (sync 서버 기록 받기,
   * season 시즌 초기화. 파이썬 Controller.apply_synced / apply_season): 바뀌기 전후 요약과 줄거나 새로 생긴 동물을 남깁니다 */
  private applySynced(rec: SyncRecord | [number, Farm, number], why: 'sync' | 'season' = 'sync'): void {
    const before = this.playLog?.capture(this.game) ?? null
    this.game.replace(Math.trunc(rec[0]), rec[1])
    this.saveGame()
    this.emitGame('all')
    if (before !== null) this.playLog?.replaced(why, before, this.game)
  }

  /** 켤 때 판단이 지금 시즌으로 바꾼 이 기기 기록(d.record)을 씁니다. 성장을 초기화했으면 통째로(밀린 횟수도 버림), 번호만 바뀌었으면 번호만 */
  private applyRecord(d: Decision): void {
    const rec = d.record
    if (rec === null) return
    if (d.localReset || rec[0] !== this.game.total) {
      this.applySynced(rec, 'season')
      this.engine?.dropUnsent()
    } else {
      this.game.farm.season = seasonOf(rec[1])
      this.saveGame()
    }
  }

  // ----- 시즌 -----
  private seasonRefused(err: SeasonChangedError): void {
    if (this.seasonTries >= SEASON_TRIES) {
      this.syncStatus = 'offline'
      this.error = message(err)
      this.changed()
      return
    }
    this.seasonTries += 1
    this.started = false
    this.beginSync(!this.dismissed)
  }

  /** 화면 기록의 성장이 새 시즌으로 초기화됐으면(reset) 안내를 한 번 (시즌마다 한 번) */
  private seasonNotice(d: Decision, reset: boolean): void {
    const engine = this.engine
    if (!reset || !d.season || engine === null || !engine.noteSeason(d.season)) return
    const line = prestigeLine(this.game.farm, d.season) // 지난 시즌 프레스티지 보상 한 줄 (이슈 #191)
    const text = SEASON_NOTICE + (line ? '\n' + line : '')
    this.notice = text + (d.backup ? ' 지난 시즌 기록은 이 브라우저에 따로 남겨 두었어요.' : '')
    this.changed()
    if (this.asker !== null && !this.stopped && !this.asking) {
      // 다른 상자(충돌 고르기 등) 위에 겹쳐 띄우지 않음. 이 상자가 닫힐 때까지 다음 질문은 기다림 (openAsk)
      this.asking = true
      const p = this.asker('season', { text })
        .catch(() => null)
        .finally(() => {
          this.asking = false
          this.openAsk = null
        })
      this.openAsk = p
      void this.tracker.track(p)
    }
  }

  // ----- 같이 치기 -----
  private async becameHelper(server: SyncRow | null, d: Decision, backup: string | null, inSession: boolean, quiet: boolean): Promise<void> {
    this.actedWaiting = false // 이 기기 기록은 서버 기록으로 바뀜: 올릴 것이 없음
    this.wasMain = false
    this.helping = true
    this.started = true
    this.conflict = null
    this.dismissed = false
    this.helpers = []
    this.otherName = String(server?.device_name || '')
    this.lastPush = null // 밀린 것이 있으면 곧 보냄
    this.lastMirror = this.clock.now()
    if (d.action === OUTDATED || server === null) {
      this.serverVersion = d.serverVersion
      this.syncStatus = 'outdated'
    } else {
      this.serverVersion = ''
      await this.applyMirror(server, true)
      this.syncStatus = 'helper'
    }
    if (!quiet) {
      const name = this.otherName || '이름 모름'
      let note = inSession
        ? `다른 기기(${name})가 주 기기가 돼서 이 기기는 같이 치기로 바꿨어요. `
        : `다른 기기(${name})에서 하고 있어서 같이 치기로 켰어요. `
      note += '여기서 친 횟수도 같은 농장에 더해져요.'
      const back = backupText(backup)
      this.notice = note + (back ? ` ${back}` : '')
    }
    this.changed()
  }

  /** 같이 치는 기기: 서버 기록(row)으로 화면을 맞춥니다. 아직 반영되지 않은 이 기기 키 입력은 화면에만 더함 (보석은 displayGems).
   * 서버 기록이 지난번과 같으면(force 가 아니면) 그대로. 맞췄으면 true */
  private async applyMirror(row: SyncRow, force = false): Promise<boolean> {
    const engine = this.engine as SyncEngine
    const crops = this.game.tables.cropRows()
    this.mirrorRow = row
    const h = await recordHash(row.total, row.farm, crops)
    if (!force && h === this.mirrorHash) return false
    const [total, farm] = normalize(row.total, row.farm, crops)
    this.game.mirror(total, farm, engine.pending(row))
    this.mirrorHash = h
    this.saveGame()
    this.emitGame('all')
    return true
  }

  /** 같이 치던 이 기기가 주 기기가 됨: 받은 기록을 쓰고, 그 사이 친 것(밀린 횟수)을 더하고, 넣은 보석을 더하고, 바로 우편함을 읽습니다.
   * gone: 꺼진 주 기기 이름 (저절로 이어 받았을 때 안내) */
  private becameMain(got: [number, Farm, number] | null, gone?: string): void {
    const engine = this.engine as SyncEngine
    this.helping = false
    this.mirrorHash = null
    this.mirrorRow = null
    if (got !== null) {
      this.applySynced(got)
      const u = engine.unsent() // 이어 받는 동안 친 것: 주 기기의 '올리지 않은 몫'이 되도록 기록에 더함
      if (u.presses || u.clicks) {
        this.game.remoteInput(u.presses, u.clicks)
        this.saveGame()
        this.emitGame('money')
      }
      this.settleGems() // claim 이 넣은 밀린 보석 (돌려준 기록에는 없음)
    }
    if (gone !== undefined) this.notice = `주 기기(${gone || '이름 모름'})가 꺼져서 이 기기가 이어 받았어요.`
    this.synced()
    this.noteGemsHeld()
    this.absorb()
  }

  private pushNow(after?: () => void): void {
    const engine = this.engine
    if (engine === null || this.syncBusy || this.stale) return
    this.lastPush = this.clock.now()
    const u = engine.unsent()
    void this.syncJob(
      'push',
      // 차례가 왔을 때 주 기기가 됐으면 보내지 않음 (주 기기의 밀린 키 입력은 이미 기록에 있어 보내면 두 번 셈)
      async () => (this.helping ? engine.push({ presence: !(u.presses || u.clicks || u.gems) }) : SKIP),
      (_, err) => {
        if (err !== null) return this.onlineFailed(err)
        this.noteGemsHeld()
        if (this.helping && (this.syncStatus === 'offline' || this.syncStatus === 'syncing')) {
          this.syncStatus = 'helper'
          this.changed()
        }
        after?.()
      },
    )
  }

  /** 같이 치는 기기: 서버 기록을 받아 화면을 맞춥니다. 주 기기가 꺼졌으면(2분 넘게 소식 없음) 이어 받습니다 */
  private mirror(): void {
    const engine = this.engine
    if (engine === null || this.syncBusy || this.stale) return
    this.lastMirror = this.clock.now()
    void this.syncJob(
      'mirror',
      () => engine.fetchServer(),
      async (row, err) => {
        if (err !== null) return this.onlineFailed(err)
        await this.mirrorDone(row)
      },
    )
  }

  private async mirrorDone(row: SyncRow | null): Promise<void> {
    const engine = this.engine as SyncEngine
    if (!this.helping) return
    if (row === null) {
      this.beginSync(false) // 서버 기록이 사라짐 (계정 초기화 등)
      return
    }
    const newer = serverNewer(row, engine.appVersion)
    if (newer) {
      this.serverVersion = newer
      this.syncStatus = 'outdated'
      this.changed()
      return
    }
    const dev = engine.deviceId
    if (otherDeviceActive(row, dev, this.clock.now())) {
      this.otherName = String(row.device_name || '')
      await this.applyMirror(row)
      this.syncStatus = 'helper'
      this.serverVersion = ''
      this.changed()
      return
    }
    // 주 기기가 꺼짐 (또는 이미 이 기기로 적혀 있음): 이어 받기
    this.takeOver(row.device_id !== dev ? String(row.device_name || '') : undefined)
  }

  /** 주 기기: 우편함을 읽어 같이 치는 기기(와 이 기기 자신)의 횟수·보석을 반영하고, 반영했으면 바로 올립니다 */
  private absorb(): void {
    const engine = this.engine
    if (engine === null || this.syncBusy || this.helping || this.stale) return
    this.lastAbsorb = this.clock.now()
    void this.syncJob(
      'absorb',
      () => engine.fetchInbox(),
      (rows, err) => {
        if (err !== null) return this.onlineFailed(err)
        this.absorbDone(rows ?? [])
      },
    )
  }

  private absorbDone(rows: SyncRow[]): void {
    const engine = this.engine as SyncEngine
    if (this.helping || !this.started) return
    if (this.syncStatus === 'offline') {
      this.syncStatus = 'synced'
      this.changed()
    }
    const helpers = activeDevices(rows, engine.deviceId, this.clock.now())
    const old = engine.absorbed()
    const [dp, dc, nw] = inboxDelta(rows, old)
    const oldG = engine.absorbedGems()
    const [dg, nwG] = inboxGemDelta(rows, oldG) // 흔들기 보석 (이 기기 자신의 줄 포함, 예전 서버면 늘 0)
    if (dp || dc || dg) {
      this.game.remoteInput(dp, dc, dg)
      this.saveGame() // 반영한 농장을 먼저 저장하고, 그다음 반영 위치를 적음
    }
    const moved = !sameJson(nw, old)
    const movedG = !sameJson(nwG, oldG)
    if (moved || movedG) engine.setPositions(moved ? nw : null, movedG ? nwG : null) // 두 반영 위치를 한 번에 씀
    // 알림은 반영 위치까지 적은 뒤에: 그 전에 알리면 화면이 기록의 보석 + 아직 밀린 것으로 본 같은 보석을 두 번 셈 (displayGems)
    if (dp || dc || dg) this.emitGame('money')
    if (!sameJson(helpers, this.helpers)) {
      this.helpers = helpers
      this.changed()
    }
    if (dp || dc || dg) this.periodic()
  }

  /** 주 기기: '켜 있음'만 새로 합니다. 다른 기기가 이어 받았으면(서버가 null) 다시 판단해 같이 치기로 바뀝니다 */
  private touch(): void {
    const engine = this.engine
    if (engine === null || this.syncBusy || this.stale) return
    void this.syncJob(
      'touch',
      async () => (this.mainTurn(engine) ? engine.touch() : SKIP),
      (t, err) => {
        if (err !== null) return this.onlineFailed(err)
        if (t === null && !this.helping) {
          this.started = false
          this.beginSync(!this.dismissed)
        }
      },
    )
  }

  // ----- 주 기기 올리기 -----
  /** 주 기기: 바뀐 기록이 있으면 올립니다 (그 사이 다른 기기가 주 기기가 됐으면 다시 판단) */
  private periodic(): void {
    const engine = this.engine
    if (engine === null || this.helping || this.syncBusy || this.stale || !this.leader) return
    void this.syncJob(
      'periodic',
      () => this.uploadWork(engine),
      (d, err) => this.periodicDone(d, err),
    )
  }

  private periodicDone(d: Decision | null, err: unknown): void {
    const carried = this.hurryCarried
    this.hurryCarried = false
    if (carried && (err !== null || this.helping)) this.hurryPending = true // 못 보냄: 다음 올리기가 다시 실음
    if (this.helping) {
      // 떠날 때 일이 같이 치는 기기로서 밀린 몫을 보냄 (uploadWork)
      if (err !== null) this.onlineFailed(err)
      return
    }
    if (err !== null) return this.syncFailed(err)
    if (carried) {
      this.lastAbsorb = null // 흔들기 보석을 방금 보냄: 다음 5초 확인에서 바로 우편함을 읽음 (hurryGems)
      if (d !== null && d.pushError !== undefined && d.pushError !== null) this.hurryPending = true // 보석은 못 감: 다음 올리기에
    }
    if (d === null) {
      // 올릴 것이 없음
      if (this.syncStatus !== 'synced') {
        this.syncStatus = 'synced'
        this.changed()
      }
      return
    }
    this.settleGems() // d.heldGemsApplied: 화면 기록에 더하기만 (바꿔 끼우지 않음)
    if (d.pushError !== undefined && d.pushError !== null) {
      this.error = message(d.pushError) // 보석은 남아 다음에 다시 감, 올리기는 됨
    }
    this.noteGemsHeld()
    if (d.action === UPLOAD || d.action === NOTHING) {
      this.synced()
      return
    }
    if (d.action === OUTDATED) {
      this.outdated(d.serverVersion)
      return
    }
    // OTHER_DEVICE: 다른 기기가 이어 받음 -> 켤 때 판단이 같이 치기로 / CONFLICT: 두 기록을 보여 주고 고르게
    this.started = false
    this.beginSync(!this.dismissed)
  }

  // ----- 묻기 -----
  /** 충돌 고르기를 (다시) 묻습니다 */
  async askConflict(): Promise<void> {
    if (this.asking || this.conflict === null || this.asker === null) return
    const { d } = this.conflict
    this.asking = true
    let choice: string | null = null
    try {
      choice = await this.asker('conflict', { local: d.local, server: d.server })
    } catch {
      choice = null
    } finally {
      this.asking = false
    }
    if (choice === LOCAL || choice === SERVER) this.resolve(choice)
    else {
      this.dismissed = true
      this.changed()
    }
  }

  private async askBlocked(action: string): Promise<void> {
    if (this.asking || !this.helping || this.asker === null) return
    this.asking = true
    let go: string | null = null
    try {
      go = await this.asker('blocked', { text: helperBlockText(this.otherName), otherName: this.otherName, action })
    } catch {
      go = null
    } finally {
      this.asking = false
    }
    if (go === TAKE_OVER) this.takeOver()
  }

  /** 충돌에서 고른 쪽으로 맞춥니다. 고르지 않은 쪽은 이 브라우저에 남깁니다 */
  resolve(choice: Choice): void {
    const engine = this.engine
    const conflict = this.conflict
    if (engine === null || conflict === null || this.stale) return
    if (this.syncBusy) {
      // 하던 일이 끝나면. 그 사이 고른 충돌이 새 충돌로 바뀌었으면 지난 답은 쓰지 않고 다시 묻기
      this.deferred = () => {
        if (this.conflict === conflict) this.resolve(choice)
        else if (this.conflict !== null && this.syncStatus === 'conflict') void this.tracker.track(this.askConflict())
      }
      return
    }
    this.syncStatus = 'syncing'
    this.changed()
    void this.syncJob(
      'resolve',
      async () => {
        const [t, f] = this.snapshot()
        const counted = engine.unsent()
        return engine.resolve(choice, t, f, conflict.server, { counted })
      },
      (res, err) => {
        if (err !== null || res === null) return this.syncFailed(err)
        const [got, name] = res
        if (got !== null) this.applySynced(got)
        this.settleGems()
        this.notice = backupText(name)
        this.synced()
      },
    )
  }

  /** 여기를 주 기기로 합니다.
   * - 같이 치는 중: 밀린 몫을 먼저 보내고 서버 기록을 이 기기 이름으로 적어 이어 받습니다 (화면은 서버 기록의 복사본이라 백업하지 않음).
   *   gone: 주 기기가 꺼져 저절로 이어 받을 때 그 기기 이름 (그 사이 다른 기기가 먼저 이어 받았으면 그대로 같이 치기).
   * - 그 밖: 이 기기 기록을 백업하고 서버 기록을 받아 바로 이 기기 이름으로 올립니다 */
  takeOver(gone?: string): void {
    if (this.stopped || this.stale || !this.leader || this.user === null || this.profile === null) return
    if (this.syncBusy) {
      // 하던 일이 끝나면. 그 사이 역할이 바뀌었으면(이미 이어 받음 등) 고를 때의 뜻과 달라지므로 하지 않음
      const helping = this.helping
      this.deferred = () => {
        if (this.helping === helping) this.takeOver(gone)
      }
      return
    }
    const engine = this.ensureEngine()
    this.syncStatus = 'syncing'
    this.changed()
    if (this.helping) {
      const auto = gone !== undefined
      void this.syncJob(
        'take-over',
        async () => {
          const server = await engine.fetchServer()
          if (!server) return null
          const newer = serverNewer(server, engine.appVersion)
          if (newer) throw new ServerNewerError(newer)
          return this.claimLoop(server, !auto)
        },
        (got, err) => {
          if (err !== null) {
            if (err instanceof LeaseLostError) {
              // 그 사이 다른 기기가 주 기기가 됨: 그대로 같이 치기
              this.syncStatus = 'helper'
              this.lastMirror = null
              this.changed()
              return
            }
            return this.onlineFailed(err)
          }
          if (got === null) {
            this.beginSync(true) // 서버 기록이 없음: 켤 때 판단으로
            return
          }
          this.becameMain(got, gone)
        },
      )
      return
    }
    void this.syncJob(
      'take-over',
      async () => {
        const [t, f] = this.snapshot()
        return engine.takeOver(t, f, { claim: true })
      },
      (res, err) => {
        if (err !== null || res === null) return this.syncFailed(err)
        const [got, name] = res
        if (got !== null) this.applySynced(got)
        this.settleGems()
        this.notice = backupText(name)
        this.synced()
      },
    )
  }

  // ----- 상태 -----
  private synced(): void {
    if (this.actedWaiting) {
      // 판단하는 동안 한 동작(사기·팔기)이 있음: 1분을 기다리지 않고 곧 올림 (이슈 #178)
      this.actedWaiting = false
      this.soon.start(SOON_MS)
    }
    this.seasonTries = 0
    this.wasMain = true
    this.started = true
    this.dismissed = false
    this.conflict = null
    this.helping = false
    this.otherName = ''
    this.serverVersion = ''
    this.syncStatus = 'synced'
    this.changed()
  }

  /** 서버 기록을 더 새 버전이 썼음: 올리기를 멈추고 상태만 (같이 치는 중이면 그대로 횟수만 보냄) */
  private outdated(version: string): void {
    this.conflict = null
    this.serverVersion = version || ''
    this.syncStatus = 'outdated'
    if (!this.helping) {
      this.started = false
      this.otherName = ''
    }
    this.changed()
  }

  /** 이 웹이 낡음 (stale_web): 이 페이지가 살아 있는 동안 올리기·보내기를 모두 멈춥니다 (밀린 몫은 이 브라우저에 남아 새로 고친 뒤 감) */
  private markStale(version: string | null, text: string): void {
    this.stale = true
    if (version) this.staleVersion = version
    this.notice = text
    this.timer.stop()
    this.fast.stop()
    this.soon.stop()
    this.changed()
  }

  private syncFailed(err: unknown): void {
    if (err instanceof SaveVersionOlderError) return this.markStale(this.staleVersion, err.message) // 최소 버전 거절 포함
    if (err instanceof ServerNewerError) return this.outdated(err.version)
    if (err instanceof SeasonChangedError) return this.seasonRefused(err)
    if (err instanceof LeaseLostError) {
      // 올리는 사이 다른 기기가 씀 (주 기기가 바뀌었을 수 있음): 다시 판단
      this.started = false
      this.beginSync(!this.dismissed)
      return
    }
    this.syncStatus = 'offline'
    if (!(err instanceof NetError)) this.error = message(err)
    this.changed()
  }

  /** 같이 치기 일이 실패: 오프라인이면 상태만, 그 밖에는 오류 글 */
  private onlineFailed(err: unknown): void {
    if (err instanceof SaveVersionOlderError) return this.markStale(this.staleVersion, err.message)
    if (err instanceof ServerNewerError) return this.outdated(err.version)
    if (err instanceof SeasonChangedError) return this.seasonRefused(err)
    if (err instanceof NetError) {
      if (this.syncStatus !== 'offline') {
        this.syncStatus = 'offline'
        this.changed()
      }
      return
    }
    if (err instanceof AuthError) return // 로그인 풀림은 onUser 가 처리
    const text = message(err)
    if (this.error !== text) {
      this.error = text
      this.changed()
    }
  }
}
