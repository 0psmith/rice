// 로그인한 사용자 한 명의 기록 맞추기 (파이썬 net/sync.py 의 SyncEngine). 판단은 syncRules.ts, 상태 저장은 store.ts.
// 언제 부를지(60초 올리기, 10초 보내기, 30초 켜 있음 등)와 화면 상태는 이 파일이 아니라 온라인 서비스(app/online.ts)가 정합니다.
// 모든 메서드는 async 이고, 부르는 쪽이 한 번에 하나씩 부릅니다 (파이썬 OnlineService 의 sync_busy 처럼).
//
// 지키는 것 (농장 기록을 잃거나 두 번 세지 않게):
//  - 올리기는 비교 후 쓰기: 마지막으로 본 서버 시각(updated_at)이 그대로일 때만 고칩니다. 아니면 LeaseLostError.
//  - 반영 위치(absorbed, absorbed_gems)는 농장과 같은 줄에 같이 올리고 같이 받습니다.
//  - 우편함 보내기(push)는 보내기 전에 inflight 를 저장하고, 응답을 못 받으면 같은 seq 로 다시 보냅니다 (서버가 한 번만 더함).
//  - 더 새 버전이 쓴 기록은 올리지도 받지도 않습니다 (ServerNewerError). 서버가 save_version_older 로 거절하면
//    (SaveVersionOlderError / MinVersionError) 엔진이 멈춘 상태(halted)가 되어 그 뒤로 기록을 올리지 않습니다 (새로 고쳐야 함).
//
// 파이썬과 다른 점:
//  - 시각은 CLOCK.now() (서버 시각 추정, ms). 폰 시계가 틀려도 120초 판단이 같습니다.
//  - 흔들기 보석: 같이 치는 기기의 밀린 몫(outbox)·보내는 중(inflight)·보낸 누적(pushed)에 gems 칸이 있고, push 가 p_gems 를 보냅니다
//    (보석이 있는 묶음만. 보석이 없으면 p_gems 를 넣지 않아 예전 서버에서도 그대로 동작). p_gems 를 모르는 예전 서버(404 / PGRST202)면
//    보석은 밀린 몫으로 되돌려 이 브라우저에 모아 두고(gemsHeld), 같은 seq 로 횟수만 다시 보냅니다. 그 뒤로 이 엔진은 보석을 보내지 않고
//    (다음에 켜면 다시 해 봄), 보석은 버리지 않습니다.
//  - 밀린 보석(outbox.gems)은 서버가 받은 적 없는 보석입니다. 어느 기록에도 들어 있지 않다고 보고, 지우지 않습니다:
//    받기(download)·켤 때 NOTHING·dropUnsent 는 키 입력·클릭만 지우고 보석은 남깁니다 (counted 의 gems 도 보지 않음).
//    보내는 중인 묶음(inflight)도 같습니다: 키 입력·클릭만 버리고(파이썬과 같음) 보석은 같은 seq 로 남겨 다시 보냅니다. 서버가 그 seq 를
//    이미 받았으면 아무것도 더하지 않고(우편함에 있음), 못 받았으면 보석만 더하므로 어느 쪽이든 한 번입니다. 보석이 없는 묶음은 지우되
//    그 seq 를 쓴 번호로 적어(push_seq) 다음 묶음이 같은 번호로 무시되지 않게 합니다. 일부러 통째로 지우는 곳은 다른 계정으로 바뀔 때
//    (checkOwner)와 로그아웃(forget)뿐입니다.
//    밀린 보석이 서버에 들어가는 길은 둘이고, 어느 길이든 정확히 한 번만 들어가게 합니다.
//    (1) 우편함 길 (보석 칸이 있는 서버): 주 기기여도 tick 이 보석만 담은 묶음을 push 로 보냅니다 (seq 로 한 번만 더함). 그 뒤는
//        다른 기기 보석과 같이, 주 기기가 우편함을 읽어 inboxGemDelta 로 반영합니다 (이 기기 자신의 줄도 읽음). 기록에 넣지 않으므로
//        올리기 응답을 잃어도 두 번 들어가지 않습니다 (push 응답을 잃으면 같은 seq 로 다시). 같이 치던 때의 묶음(키 입력이 든 inflight)이
//        주 기기에 남아 있으면 tick 이 그 키 입력·클릭을 버리고(주 기기 기록에 있거나 파이썬처럼 버린 몫) 보석만 같은 seq 로 보냅니다.
//        보석 보내기가 실패해도 tick 은 키 입력·클릭 올리기를 그대로 하고, 그 오류는 d.pushError 로 알려 줍니다.
//    (2) 기록 길 (예전 서버: gemsHeld 또는 oldGems): upload 가 밀린 보석을 farm.gems 에 넣어 올립니다. 쓰기 전에 표시(gem_fold:
//        {보석, 올리는 기록의 해시, 확인한 서버 시각})를 저장하고, 결과를 알 때만 지웁니다.
//        - 잘 올림: 밀린 몫에서 빼고 '화면에 더할 보석'(gems_owed)으로.
//        - 서버가 거절(4xx·서버 규칙): 들어가지 않았음. 표시만 지움.
//        - 응답을 못 받음(NetError·5xx·탭 닫힘): 표시를 남기고, 다음에 서버 행을 볼 때(checkStart·download·claim·takeOver·upload)
//          정합니다. 서버 기록 해시가 표시의 해시와 같으면 들어감, 서버 시각이 확인한 시각 그대로(또는 행이 그대로 없음)이면 안 들어감,
//          둘 다 아니면(그 사이 다른 기기가 씀) 알 수 없음. 알 수 없으면 두 번 넣지 않으려고 그 보석을 버리고 기록을 남깁니다 (판정 14).
//          이 기기의 '켜 있음'(touch)은 내용은 그대로 두고 시각만 옮기므로, touch 가 돌려준 시각도 표시에 적어(touched) '확인한 시각'처럼
//          봅니다 (해시를 먼저 보므로 넣은 뒤의 touch 도 들어감으로 정함). 그래서 내 touch 만으로 보석을 버리지 않습니다.
//        absorbed_gems 에 이 기기 칸을 따로 두는 방법은 쓰지 않습니다: PC 의 inbox_gem_delta 가 우편함에 없는 칸을 지우고,
//        이 기기 id 칸은 이 기기 우편함 줄의 반영 위치라 뜻이 겹칩니다.
//    '화면에 더할 보석'(gems_owed)은 서버 기록에는 있지만 부르는 쪽의 화면 기록(Game)에는 아직 없는 보석입니다. 올릴 때마다 엔진이
//    다시 넣으므로 서버 기록에서 빠지지 않습니다. 부르는 쪽의 약속 (꺼져도 빠지거나 두 번 들어가지 않게, 한 동기 흐름에서):
//      n 만큼 화면 기록의 gems 에 더함 -> 게임을 저장 -> ackAppliedGems(n).
//      저장 전에 꺼지면 gems_owed 가 남아 다음 올리기가 다시 넣고 다시 알려 줌. 더하지 않았으면 ack 하지 않음 (ack 를 하고 더하지 않으면
//      빠지고, 더하고 ack 를 잊으면 두 번 들어감).
//    n 을 알려 주는 곳 (부르는 쪽은 그 기록을 다룬 뒤 위 약속대로):
//      * tick: d.heldGemsApplied. 화면 기록은 바꿔 끼우지 않고 더하기만 (올리는 동안 친 키 입력이 남게).
//      * claim / resolve / takeOver: 마지막 값. 돌려준 기록이 있으면 그것으로 바꿔 끼운 뒤 더함.
//      * 그 밖에 upload·download 를 바로 부른 뒤: appliedGems().
//    서버 기록으로 바꿔 끼우는 download·claim 은 gems_owed 를 지웁니다 (받은 기록에 이미 있음).
//    화면은 밀린 보석(아직 안 올린 것)을 기록에 굽지 말고 pendingGems 로 더해 보입니다.
//  - count(presses, gems) 는 바로 저장합니다 (파이썬은 몇 초마다 persist).
//  - 백업(store.backup)이나 보내기 전 저장을 못 하면 StoreError 로 멈춥니다 (덮어쓰거나 보내지 않음, 파이썬 write_backup 이 OSError 를 내는 것과 같음).
//  - 백업은 파일이 아니라 store.backup (최근 5벌). 남긴 이름을 돌려줍니다.
//  - 서버 최소 버전 거절(min_version.sql)은 오류 이름이 같은 save_version_older 라 서버가 붙인 안내(hint)로 가립니다.
import { type CropLike, type Farm, isDict } from '../core/farm'
import { levelOf } from '../core/levels'
import { type Api, ApiError, AuthError, NetError, OnlineError, eq, missingFunction } from './api'
import { CLOCK } from './clock'
import { currentSeason } from './feeds'
import { type Backup, type Box, type Inflight, type SyncState, SyncStore } from './store'
import {
  summary,
  type Absorbed,
  type AbsorbedGems,
  type Choice,
  COLUMNS,
  type Decision,
  HELPER,
  INBOX,
  INBOX_COLUMNS,
  INBOX_OLD_COLUMNS,
  LOCAL,
  MAIN,
  META_COLUMNS,
  NOTHING,
  OLD_COLUMNS,
  PUSH_MAX_CLICKS,
  PUSH_MAX_GEMS,
  PUSH_MAX_PRESSES,
  type Role,
  SERVER,
  STALE,
  type SyncRecord,
  type SyncRow,
  TABLE,
  UPLOAD,
  absorbedGemsOf,
  absorbedOf,
  cleanAbsorbed,
  cleanAbsorbedGems,
  countOf,
  decidePeriodic,
  decideStart,
  decision,
  due,
  normalize,
  oldGemColumns,
  recordHash,
  sameTime,
  seasonPlan,
  serverNewer,
} from './syncRules'
import { VERSION } from './version'

/** 다른 사람에게 보여 줄 이 기기 이름 (기본) */
export const DEFAULT_DEVICE_NAME = '폰 (웹)'
/** 보석을 보낼 수 없는 서버일 때 화면에 보일 글 */
export const GEMS_HELD_TEXT = '서버가 아직 보석 보내기를 몰라요. 보석은 이 브라우저에 모아 두었다가 서버가 준비되면 보낼게요.'
/** 서버 최소 버전 거절의 안내 글 (min_version.sql 의 hint 첫머리) */
const MIN_VERSION_HINT = '이 버전으로는'

// ---------- 오류 ----------
/** 기록을 올리려는데 마지막으로 본 뒤 다른 기기가 서버 기록을 썼음 (다른 기기가 주 기기가 됐을 수 있음). 올리지 않았습니다 */
export class LeaseLostError extends OnlineError {
  constructor() {
    super('다른 기기가 먼저 기록을 저장했어요. 잠시 뒤 다시 맞춰요.')
  }
}

/** 서버 기록을 이 앱보다 새 버전이 썼음. 올리거나 받으면 새 버전에서 산 것이 지워지므로 멈춥니다. version: 그 버전 */
export class ServerNewerError extends OnlineError {
  constructor(
    readonly version: string,
    message: string = `다른 기기에서 더 새 버전(v${version})으로 저장한 기록이 있어요. 쌀먹을 새로 고쳐 주세요.`,
  ) {
    super(message)
  }
}

/** 서버가 기록 올리기를 save_version_older 로 거절함 (확인과 올리기 사이에 더 새 버전이 씀). 엔진이 멈춥니다.
 * version: 서버가 알려 준 버전 (detail). ServerNewerError 의 한 갈래라 그것으로 잡아도 됩니다 */
export class SaveVersionOlderError extends ServerNewerError {}

/** 서버가 이 앱 버전이 최소 버전보다 낮다고 거절함 (같은 save_version_older, detail = 최소 버전). 엔진이 멈춥니다 */
export class MinVersionError extends SaveVersionOlderError {
  constructor(version: string) {
    super(version, `이 버전으로는 기록을 올릴 수 없어요 (v${version} 이상 필요). 쌀먹을 새로 고쳐 주세요.`)
  }
}

/** 이 브라우저 저장소에 쓰지 못했음 (저장 공간이 모자람 등). 기록을 덮어쓰거나 보내기 전에 멈춥니다 */
export class StoreError extends OnlineError {
  constructor(message: string = '이 브라우저에 기록을 남기지 못했어요. 저장 공간을 확인해 주세요.') {
    super(message)
  }
}

/** 관리자가 전체 초기화를 해 서버가 지난 번호 기록 올리기를 거절함 ('season_changed', 번호가 더 크면 'season_invalid').
 * season: 서버의 지금 초기화 번호 번호 (모르면 null). 부르는 쪽은 켤 때 판단(checkStart)을 한 번 다시 합니다 */
export class SeasonChangedError extends OnlineError {
  constructor(
    readonly season: number | null = null,
    readonly invalid = false,
  ) {
    super('기록이 초기화됐어요. 새 농장으로 바꿔서 다시 올릴게요.')
  }
}

// ---------- 엔진 ----------
export interface EngineOptions {
  /** 로그인한 사람의 서버 통로 */
  api: Api
  /** 지금 로그인한 사람 id (없으면 null: 서버를 부르지 않고 AuthError) */
  userId: () => string | null
  store?: SyncStore
  /** 다른 기기에 보여 줄 이 기기 이름 (기본 '폰 (웹)') */
  deviceName?: string
  /** 서버 시각 추정 (기본 CLOCK) */
  clock?: { now(): number }
  /** 이 앱 버전 (기본 VERSION) */
  appVersion?: string
  /** 지금 작물 표 (서버 작물과 합친 것). 안 주면 앱에 들어 있는 기본 표 */
  crops?: () => readonly CropLike[]
  /** 남길 기록 한 줄 (기본 console.warn) */
  log?: (message: string) => void
}

export interface Unsent {
  presses: number
  clicks: number
  gems: number
}

const zeroBox = (): Box => ({ presses: 0, clicks: 0, gems: 0 })

function boxOf(v: unknown): Box {
  return isDict(v) ? { presses: countOf(v.presses), clicks: countOf(v.clicks), gems: countOf(v.gems) } : zeroBox()
}

export class SyncEngine {
  readonly api: Api
  readonly store: SyncStore
  readonly deviceName: string
  readonly appVersion: string
  private readonly userIdOf: () => string | null
  private readonly clock: { now(): number }
  private readonly cropsOf: () => readonly CropLike[] | undefined
  private readonly log: (message: string) => void
  state: SyncState
  /** 마지막으로 올린 시각 (서버 시각 추정 ms) */
  lastUpload: number | null = null
  /** 마지막으로 '켜 있음'을 새로 한 시각 */
  lastTouch: number | null = null
  /** 서버의 지금 초기화 번호 번호 (fetchSeason / 거절 응답으로 앎, 모르면 null) */
  season: number | null = null
  /** 서버에 보석 칸(absorbed_gems, 우편함 gems)이 없음 (예전 서버, 한 번 알면 기억) */
  oldGems = false
  /** 서버 push_presses 가 p_gems 를 모름: 보석을 보내지 않고 이 브라우저에 모아 둠 (GEMS_HELD_TEXT) */
  gemsHeld = false
  /** 응답을 잃은 보석 넣기를 정하지 못해 버린 보석 수 (판정 14, 기록용) */
  droppedGems = 0
  /** 서버가 save_version_older 로 거절해 멈춘 상태 (그 오류). 그 뒤 upload·tick 은 서버에 가지 않고 이 오류를 던짐 */
  halted: SaveVersionOlderError | null = null
  private savedOutbox: string

  constructor(options: EngineOptions) {
    this.api = options.api
    this.store = options.store ?? new SyncStore()
    this.deviceName = options.deviceName || DEFAULT_DEVICE_NAME
    this.appVersion = options.appVersion ?? VERSION
    this.userIdOf = options.userId
    this.clock = options.clock ?? CLOCK
    const crops = options.crops
    this.cropsOf = crops ? () => crops() : () => undefined
    this.log = options.log ?? ((m) => console.warn(m))
    this.state = this.store.load()
    this.savedOutbox = this.outboxKey()
  }

  get deviceId(): string {
    return this.state.device_id
  }

  private now(): number {
    return this.clock.now()
  }

  private crops(): readonly CropLike[] | undefined {
    return this.cropsOf()
  }

  private user(): string {
    const uid = this.userIdOf()
    if (!uid) throw new AuthError(401, 'not_authenticated', 'not_authenticated')
    return uid
  }

  /** 상태 쓰기 */
  private save(): boolean {
    const ok = this.store.save(this.state)
    this.savedOutbox = this.outboxKey()
    return ok
  }

  private normalize(total: unknown, farm: unknown): SyncRecord {
    return normalize(total, farm, this.crops())
  }

  private hash(total: unknown, farm: unknown): Promise<string> {
    return recordHash(total, farm, this.crops())
  }

  // ----- 같이 치기: 역할과 밀린 횟수 -----
  get role(): Role {
    return this.state.role === HELPER ? HELPER : MAIN
  }

  private outboxKey(): string {
    return JSON.stringify([boxOf(this.state.outbox), this.state.inflight ?? null])
  }

  /** 이 기기에서 친 횟수와 흔들기 보석을 밀린 몫(outbox)에 더하고 바로 저장합니다 */
  count(presses: number = 0, gems: number = 0): void {
    const p = countOf(presses)
    const g = countOf(gems)
    if (p <= 0 && g <= 0) return
    const b = boxOf(this.state.outbox)
    b.presses += p
    b.gems += g
    this.state.outbox = b
    this.save()
  }

  /** 지금 로그인한 계정의 밀린 몫으로 셉니다: 다른 계정의 같이 치기 정보가 남아 있으면 먼저 지우고 이 계정으로 적은 뒤 count.
   * (그냥 count 하면 다음 서버 일의 계정 확인이 방금 센 몫까지 지움.) 로그인하지 않았으면 AuthError */
  countOwn(presses: number = 0, gems: number = 0): void {
    this.checkOwner(this.user())
    this.count(presses, gems)
    this.save()
  }

  /** 아직 서버에 닿지 않은 몫: 밀린 것 + 보내는 중(응답을 못 받은 것) */
  unsent(): Unsent {
    const b = boxOf(this.state.outbox)
    const fl = boxOf(this.state.inflight)
    return { presses: b.presses + fl.presses, clicks: b.clicks + fl.clicks, gems: b.gems + fl.gems }
  }

  /** 올린 기록에 들어간 몫만큼 밀린 몫에서 뺍니다 (올리는 동안 더 친 것은 남김) */
  private uncount(counted: Partial<Unsent> | null | undefined): void {
    if (!counted) return
    const b = boxOf(this.state.outbox)
    b.presses = Math.max(0, b.presses - countOf(counted.presses))
    b.clicks = Math.max(0, b.clicks - countOf(counted.clicks))
    b.gems = Math.max(0, b.gems - countOf(counted.gems))
    this.state.outbox = b
  }

  /** 키 입력·클릭의 밀린 몫과 보내는 중인 묶음의 키 입력·클릭을 지웁니다. 밀린 보석과 보내는 중인 보석은 남김
   * (서버가 받은 적 없거나, 받았어도 우편함에만 있고 같은 seq 로 다시 보내면 서버가 더하지 않음) */
  private clearOutbox(): void {
    this.state.outbox = { ...zeroBox(), gems: boxOf(this.state.outbox).gems }
    this.dropInflightCounts()
  }

  /** 보내는 중인 묶음에서 키 입력·클릭만 버립니다 (파이썬 _clear_outbox 와 같은 몫). 보석은 같은 seq 로 남겨 다시 보냅니다:
   * 서버가 그 seq 를 이미 받았으면 아무것도 더하지 않고, 못 받았으면 보석만 더함 (어느 쪽이든 한 번).
   * 보석이 없으면 묶음을 지우되 그 seq 는 쓴 것으로 적음: 서버가 이미 받았을 수 있어, 다음 묶음이 같은 번호로 무시되지 않게 */
  private dropInflightCounts(): void {
    const fl = this.state.inflight
    if (!isDict(fl)) {
      delete this.state.inflight
      return
    }
    const seq = countOf(fl.seq)
    const gems = countOf(fl.gems)
    if (gems > 0 && seq > 0) {
      this.state.inflight = { seq, presses: 0, clicks: 0, gems }
      return
    }
    delete this.state.inflight
    if (seq > countOf(this.state.push_seq)) this.state.push_seq = seq
    if (gems > 0) {
      // 번호가 없는 묶음은 보낸 적이 없음: 보석은 밀린 몫으로
      const b = boxOf(this.state.outbox)
      b.gems += gems
      this.state.outbox = b
    }
  }

  /** 보내는 중인 묶음이 키 입력·클릭을 담고 있음 (같이 치던 때의 것) */
  private inflightHasCounts(): boolean {
    const fl = this.state.inflight
    return isDict(fl) && (countOf(fl.presses) > 0 || countOf(fl.clicks) > 0)
  }

  /** 밀린 보석 (서버가 받은 적 없음) */
  heldGems(): number {
    return boxOf(this.state.outbox).gems
  }

  /** 서버 기록에는 넣었지만 부르는 쪽이 아직 화면 기록에 더하지 않은 보석 */
  private owedGems(): number {
    return countOf(this.state.gems_owed)
  }

  /** 서버 기록에는 넣었지만 아직 화면 기록에 더하지 않은 보석 (지우지 않음). 부르는 쪽은 더하고 저장한 뒤 ackAppliedGems(n) */
  appliedGems(): number {
    return this.owedGems()
  }

  /** 부르는 쪽이 n 개를 화면 기록에 더하고 게임을 저장했음: 그만큼 gems_owed 에서 뺍니다 (그 사이 받기로 줄었으면 0 까지만) */
  ackAppliedGems(n: number): void {
    const k = countOf(n)
    if (!k) return
    const left = Math.max(0, this.owedGems() - k)
    if (left) this.state.gems_owed = left
    else delete this.state.gems_owed
    this.save()
  }

  /** 밀린 보석을 우편함으로 보낼 수 없는 서버 (보석은 기록 길로 넣음) */
  private noGemRoute(): boolean {
    return this.gemsHeld || this.oldGems
  }

  /** upload 가 기록에 넣을 밀린 보석 (우편함 길이 있으면 0) */
  private foldable(): number {
    return this.noGemRoute() ? this.heldGems() : 0
  }

  /** 응답을 받지 못한 보석 넣기(gem_fold)가 서버에 들어갔는지 이 서버 행(전체 행 또는 null)으로 정하고 표시를 지웁니다 */
  private async settleFold(row: SyncRow | null): Promise<void> {
    const m = this.state.gem_fold
    if (!isDict(m)) return
    const gems = countOf(m.gems)
    const base = typeof m.base === 'string' && m.base ? m.base : null
    const touched = typeof m.touched === 'string' && m.touched ? m.touched : null
    const seen = row && typeof row.updated_at === 'string' && row.updated_at ? row.updated_at : null
    if (row && (await this.hash(...this.normalize(row.total, row.farm))) === m.hash) {
      // 들어감: 서버 기록에 있음. 화면 기록에는 없으므로 '화면에 더할 보석'으로 (받아 바꿔 끼우면 download·claim 이 지움)
      this.uncount({ gems })
      this.state.gems_owed = this.owedGems() + gems
    } else if ((row === null && base === null) || (row !== null && seen !== null && (seen === base || seen === touched))) {
      // 안 들어감: 서버 행이 그대로 (확인한 시각이거나, 이 기기의 '켜 있음'만 시각을 옮김: touch 는 내용을 바꾸지 않고, 이 기기 이름일 때만
      // 되므로 그때 내용은 넣기 전 기록 아니면 넣은 기록. 해시가 다르니 넣기 전 기록). 밀린 몫에 그대로 남음
    } else {
      // 알 수 없음 (그 사이 다른 기기가 씀): 두 번 넣지 않으려고 버림 (판정 14)
      this.uncount({ gems })
      this.droppedGems += gems
      this.log(`[sync] 응답을 받지 못한 보석 ${gems}개가 서버에 들어갔는지 알 수 없어 버렸어요 (두 번 넣지 않으려고)`)
    }
    delete this.state.gem_fold
    this.save()
  }

  /** 백업을 남기고 이름을 돌려줌. 못 남기면 StoreError (덮어쓰기 전에 멈춤) */
  private backupOrThrow(label: string, total: number, farm: unknown): string {
    const name = this.store.backup(label, total, farm)
    if (name === null) throw new StoreError('고르지 않은 기록을 이 브라우저에 남기지 못해서 바꾸지 않았어요. 저장 공간을 확인해 주세요.')
    return name
  }

  /** 밀린 키 입력·클릭을 버립니다 (그 몫이 이미 들어 있는 이 기기 기록을 통째로 올릴 때). 밀린 보석은 남김 */
  dropUnsent(): void {
    this.clearOutbox()
    this.save()
  }

  /** 밀린 몫이 바뀌었으면 씁니다. 썼으면 true (count 가 바로 쓰므로 보통은 false) */
  persist(): boolean {
    if (this.outboxKey() === this.savedOutbox) return false
    this.save()
    return true
  }

  /** 주 기기: 기기마다 반영한 위치 (복사본) */
  absorbed(): Absorbed {
    return cleanAbsorbed(this.state.absorbed)
  }

  /** 주 기기: 기기마다 보석을 반영한 위치 (복사본) */
  absorbedGems(): AbsorbedGems {
    return cleanAbsorbedGems(this.state.absorbed_gems)
  }

  /** 주 기기: 키 입력·클릭 반영 위치와 보석 반영 위치를 한 번에 씁니다 (안 준 쪽은 그대로) */
  setPositions(absorbed?: unknown, absorbedGems?: unknown): void {
    if (absorbed !== undefined && absorbed !== null) this.state.absorbed = cleanAbsorbed(absorbed)
    if (absorbedGems !== undefined && absorbedGems !== null) this.state.absorbed_gems = cleanAbsorbedGems(absorbedGems)
    this.save()
  }

  /** 같이 치는 기기: 이 기기에서 쳤지만 서버 기록(row)에 아직 들어가지 않은 키 입력 수 (화면에만 더해 보여 줌) */
  pending(row: unknown): number {
    const mine = absorbedOf(row, this.deviceId).presses
    return Math.max(0, boxOf(this.state.pushed).presses - mine) + this.unsent().presses
  }

  /** 같이 치는 기기: 보냈지만 서버 기록(row)에 아직 들어가지 않은 흔들기 보석 + 밀린 보석 (화면에만 더해 보여 줌) */
  pendingGems(row: unknown): number {
    const mine = absorbedGemsOf(row, this.deviceId)
    return Math.max(0, boxOf(this.state.pushed).gems - mine) + this.unsent().gems
  }

  /** 다른 사용자의 같이 치기 정보(밀린 몫 등)가 남아 있으면 지움 (다른 계정으로 로그인) */
  private checkOwner(uid: string): void {
    const owner = this.state.multi_user
    if (owner !== undefined && owner !== null && owner !== uid) {
      for (const k of ['role', 'outbox', 'inflight', 'push_seq', 'pushed', 'absorbed', 'absorbed_gems', 'gems_owed', 'gem_fold'] as const) {
        delete this.state[k]
      }
    }
    this.state.multi_user = uid
  }

  setRole(role: Role): void {
    const uid = this.user()
    this.checkOwner(uid)
    this.state.role = role
    this.save()
  }

  /** 같이 치기로 바뀝니다. 이 기기가 주 기기였고 서버에 올리지 않은 것이 있으면 이 기기 기록을 백업으로 남깁니다.
   * 남긴 이름 또는 null */
  async becomeHelper(total: number, farm: unknown): Promise<string | null> {
    const uid = this.user()
    this.checkOwner(uid)
    let name: string | null = null
    const was = this.state.role
    const base = this.state.last_synced_local_hash
    if (was !== HELPER && total && (await this.hash(total, farm)) !== base) {
      name = this.backupOrThrow('local', total, farm)
    }
    this.setRole(HELPER)
    return name
  }

  // ----- 서버 -----
  /** 보석 칸을 넣어 읽고, 예전 서버(그 칸이 없음)면 예전 칸으로 다시 읽습니다 (그 뒤로는 바로 예전 칸으로) */
  private async selectNew(table: string, columns: string, oldColumns: string, uid: string, extra: { limit?: number; order?: string }) {
    const opts = { filters: { user_id: eq(uid) }, ...extra }
    if (!this.oldGems) {
      try {
        return await this.api.select(table, columns, opts)
      } catch (e) {
        if (!oldGemColumns(e)) throw e
        this.oldGems = true
      }
    }
    return this.api.select(table, oldColumns, opts)
  }

  /** 내 서버 기록 (없으면 null) */
  async fetchServer(): Promise<SyncRow | null> {
    const rows = await this.selectNew(TABLE, COLUMNS, OLD_COLUMNS, this.user(), { limit: 1 })
    const r = rows[0]
    return isDict(r) ? r : null
  }

  /** 내 서버 기록의 기기·시각·버전만 (없으면 null) */
  async fetchMeta(): Promise<SyncRow | null> {
    const rows = await this.api.select(TABLE, META_COLUMNS, { filters: { user_id: eq(this.user()) }, limit: 1 })
    const r = rows[0]
    return isDict(r) ? r : null
  }

  /** 서버의 지금 초기화 번호 번호 (this.season 에도 적음). 번호를 모르는 서버·이상한 답이면 지난번에 안 값(없으면 null).
   * 서버에 닿지 않으면 NetError 그대로 */
  async fetchSeason(): Promise<number | null> {
    let info = null
    try {
      info = await currentSeason(this.api)
    } catch (e) {
      if (e instanceof NetError || !(e instanceof OnlineError)) throw e
      info = null
    }
    if (info !== null) this.season = info.id
    return this.season
  }

  /** 지난 번호 기록을 'season-<번호>' 백업으로 남깁니다. 남긴 이름 (못 남기면 StoreError: 초기화하기 전에 멈춤) */
  seasonBackup(oldSeason: number, total: unknown, farm: unknown): string {
    const [t, f] = this.normalize(total, farm)
    return this.backupOrThrow(`season-${oldSeason}`, t, f)
  }

  /** 남긴 기록들 */
  backups(): Backup[] {
    return this.store.backups()
  }

  /** 초기화 안내를 보여 줄지: 이 번호를 처음 보면 적고 true, 이미 안내했으면 false */
  noteSeason(season: number): boolean {
    if (countOf(this.state.season_notice) >= season) return false
    this.state.season_notice = season
    this.save()
    return true
  }

  /** 주 기기: 내 우편함 줄 목록 (기기마다 누적 presses·clicks·gems, 예전 서버면 gems 없음) */
  async fetchInbox(): Promise<SyncRow[]> {
    const rows = await this.selectNew(INBOX, INBOX_COLUMNS, INBOX_OLD_COLUMNS, this.user(), { order: 'device_id.asc' })
    return (rows ?? []).filter(isDict)
  }

  /** 이 기기의 앱 버전·운영체제·판을 알립니다 (웹: os·edition 모두 'web') */
  async reportDevice(): Promise<void> {
    this.user()
    await this.api.rpc('report_device', {
      p_device_id: this.deviceId,
      p_device_name: this.deviceName,
      p_app_version: this.appVersion,
      p_os: 'web',
      p_edition: 'web',
    })
  }

  // ----- 판단 -----
  /** 켤 때·로그인 직후: [Decision, 서버 행]. 서버 행은 DOWNLOAD/CONFLICT 처리에 그대로 넘깁니다.
   * 지금 초기화 번호도 읽어 seasonPlan 으로 맞춥니다 (그때 서버 행은 지금 초기화 번호 것으로 바꾼 복사본일 수 있음) */
  async checkStart(total: number, farm: unknown, localTime: unknown = null): Promise<[Decision, SyncRow | null]> {
    const uid = this.user()
    this.checkOwner(uid)
    let server = await this.fetchServer()
    await this.settleFold(server) // 지난번 응답을 잃은 보석 넣기를 먼저 정함
    const season = await this.fetchSeason()
    const state = { ...this.state }
    let d = await decideStart(state, total, farm, server, this.deviceId, uid, this.now(), localTime, this.appVersion, this.crops())
    ;[d, server] = await seasonPlan(d, state, total, farm, server, season, uid, this.crops())
    if (d.action === NOTHING && this.foldable() + this.owedGems() > 0) {
      // 기록은 같아도 기록 길로 넣을 보석이 있음: UPLOAD 로 (같이 치던 기기면 planStart 가 RESUME -> claim).
      // 기록은 바꾸지 않음: upload 가 저절로 보석을 넣으므로 부르는 쪽은 평소처럼 올리고 appliedGems 만큼 더함
      this.clearOutbox() // NOTHING 과 같이: 밀린 키 입력은 서버 기록에 이미 있음 (보석은 남김)
      this.save()
      d = { ...d, action: UPLOAD }
    }
    if (d.action === NOTHING && server) {
      this.mark(uid, server.updated_at, await this.hash(total, farm))
      this.clearOutbox() // 서버와 같음: 이 기기에서 친 것은 모두 서버 기록에 있음 (밀린 보석은 남김)
      this.state.role = MAIN
      this.save()
    }
    return [d, server]
  }

  private async periodic(total: number, farm: unknown): Promise<[Decision, SyncRow | null]> {
    const uid = this.user()
    const meta = await this.fetchMeta()
    const state = { ...this.state }
    const d = await decidePeriodic(state, total, farm, meta, this.deviceId, uid, this.now(), this.appVersion, this.crops())
    return [d, meta]
  }

  /** 60초마다·떠날 때: Decision (서버에서는 기기·시각·버전만 읽음) */
  async checkPeriodic(total: number, farm: unknown): Promise<Decision> {
    return (await this.periodic(total, farm))[0]
  }

  /** 시간표가 부르는 한 번: 때가 됐고(force 면 늘) 할 일이 UPLOAD 면 올립니다. Decision 을 돌려줌.
   * 밀린 보석을 서버 기록에 넣었으면 d.heldGemsApplied 가 그 수입니다: 부르는 쪽은 화면 기록의 gems 에 그만큼 **더하기만** 합니다
   * (기록을 바꿔 끼우지 않음. 올리는 동안 친 키 입력은 화면 기록에 그대로 있고 다음 올리기에 들어감)
   * (OTHER_DEVICE / CONFLICT / OUTDATED 면 올리지 않았으니 부르는 쪽이 묻기·알리기).
   * 밀린 보석을 우편함으로 보내다 실패하면 던지지 않고 d.pushError 에 담고 올리기는 그대로 합니다 (보석은 남아 다음 tick 에 다시).
   * 올리기가 실패하면 그 오류를 던집니다.
   * counted: 이 기록에 들어 있는 밀린 몫 (올리면 밀린 몫에서 뺌). 멈춘 상태(halted)면 서버에 가지 않고 그 오류 */
  async tick(total: number, farm: unknown, options: { force?: boolean; counted?: Partial<Unsent> | null } = {}): Promise<Decision> {
    if (this.halted) throw this.halted
    if (!options.force && !due(this.lastUpload, this.now())) return decision(NOTHING)
    this.checkOwner(this.user()) // 다른 계정의 밀린 보석이 이 계정 기록에 들어가지 않게
    if (this.role === MAIN && this.inflightHasCounts()) {
      // 같이 치던 때 응답을 못 받은 묶음이 주 기기에 남음: 그 키 입력·클릭은 주 기기 기록에 있음(claim 약속) 또는 버린 몫(파이썬과 같음)
      // 이라 다시 보내지 않고, 보석만 같은 seq 로 남겨 아래에서 보냄 (그대로 두면 보석이 영영 못 감)
      this.dropInflightCounts()
      this.save()
    }
    const fl = this.state.inflight
    const gemOnly = isDict(fl) && !this.inflightHasCounts() && countOf(fl.gems) > 0
    let pushError: unknown = null
    if (gemOnly || (!this.noGemRoute() && this.heldGems() > 0 && !isDict(fl))) {
      // 우편함 길: 보석만 보냄. 예전 서버로 아는 중이어도 보내던 보석 묶음은 같은 seq 로 한 번 (예전 서버면 함수를 찾지 못해
      // 밀린 몫으로 돌아와 기록 길로 감). 실패해도 보석은 밀린 몫·보내는 중에 남고, 키 입력·클릭 올리기는 그대로 함
      try {
        await this.push({ gemsOnly: true, maxBatches: this.noGemRoute() ? 1 : 3 })
      } catch (e) {
        pushError = e
      }
    }
    let [d, meta] = await this.periodic(total, farm)
    if (d.action === NOTHING && this.foldable() + this.owedGems() > 0) d = decision(UPLOAD) // 기록은 같아도 넣을 보석이 있음
    if (d.action === UPLOAD) {
      await this.upload(total, farm, { checked: meta, counted: options.counted }) // 방금 읽은 행으로 확인
      d = { ...d, heldGemsApplied: this.appliedGems() }
    }
    if (pushError !== null) {
      d = { ...d, pushError }
      this.log(`[sync] 보석을 우편함으로 보내지 못했어요 (다음에 다시): ${pushError instanceof Error ? pushError.message : String(pushError)}`)
    }
    return d
  }

  private refuseNewer(row: unknown): void {
    const newer = serverNewer(row, this.appVersion)
    if (newer) throw new ServerNewerError(newer)
  }

  // ----- 하기 -----
  /** 이 기기 기록을 서버에 올리고 동기화 상태를 고칩니다. 서버가 돌려준 행.
   * checked: 방금 읽은 서버 행(전체 또는 기기·시각·버전, 없으면 null). 안 주면(undefined) 올리기 전에 새로 읽습니다.
   * 서버 행이 있으면 그 시각이 그대로일 때만 고치고(아니면 LeaseLostError), 없으면 새로 넣습니다.
   * 반영 위치(absorbed, 예전 서버가 아니면 absorbed_gems)도 같이 올리고 이 기기를 주 기기로 적습니다.
   * counted: 이 기록에 들어 있는 밀린 키 입력·클릭 (gems 는 보지 않음, 올리기가 잘 됐을 때만 밀린 몫에서 뺌).
   * 아직 화면에 더하지 않은 보석(gems_owed)과, 예전 서버면 밀린 보석도 저절로 farm.gems 에 넣어 올립니다 (위 설명의 기록 길:
   * 쓰기 전에 gem_fold 를 저장하고, 잘 올렸을 때 밀린 보석을 gems_owed 로 옮김). 부르는 쪽은 뒤에 appliedGems() 를 약속대로 더합니다
   * (넘긴 기록은 고치지 않음). 지난번 응답을 잃은 표시가 있으면 먼저 서버 행 전체를 읽어 정합니다. */
  async upload(total: number, farm: unknown, options: { checked?: SyncRow | null; counted?: Partial<Unsent> | null } = {}): Promise<SyncRow> {
    if (this.halted) throw this.halted
    const uid = this.user()
    this.checkOwner(uid) // 다른 계정의 밀린 보석은 이미 지움 (이 계정 기록에 넣지 않음)
    if (isDict(this.state.gem_fold)) await this.settleFold(await this.fetchServer()) // 두 번 넣기 전에 지난번 것을 정함
    const checked = options.checked === undefined ? await this.fetchMeta() : options.checked
    this.refuseNewer(checked)
    const [t, f] = this.normalize(total, farm)
    const held = this.foldable() // 기록 길로 넣을 밀린 보석 (서버가 받은 적 없음)
    const owed = this.owedGems() // 서버 기록에는 있지만 화면 기록에는 아직 없는 보석 (빠지지 않게 다시 넣음)
    f.gems += held + owed
    f.life.gems += held + owed // 평생 얻은 보석도 (화면 기록이 뒤에 Game.addGems 로 더할 때와 같은 모양)
    const hash = await this.hash(t, f)
    if (held > 0) {
      // 쓰기 전에 표시를 남김: 응답을 잃어도 다음에 들어갔는지 정함. 못 남기면 보내지 않음
      const base = isDict(checked) && typeof checked.updated_at === 'string' && checked.updated_at ? checked.updated_at : null
      this.state.gem_fold = { gems: held, hash, base }
      if (!this.save()) {
        delete this.state.gem_fold
        throw new StoreError()
      }
    }
    const row: SyncRow = {
      user_id: uid,
      farm: f,
      level: levelOf(f.exp),
      total: t,
      app_version: this.appVersion,
      device_id: this.deviceId,
      device_name: this.deviceName,
      absorbed: this.absorbed(),
    }
    if (!this.oldGems) row.absorbed_gems = this.absorbedGems()
    if (this.season !== null || f.season !== 1) row.season = f.season // 초기화 번호를 아는 서버에만 (예전 서버에는 이 칸이 없음)
    let rows: unknown[]
    try {
      try {
        rows = await this.write(uid, row, checked)
      } catch (e) {
        if (!('absorbed_gems' in row) || !oldGemColumns(e)) throw e
        this.oldGems = true // 예전 서버: 그 칸을 빼고 한 번 더 (실패한 쓰기는 아무것도 바꾸지 않음)
        delete row.absorbed_gems
        rows = await this.write(uid, row, checked)
      }
    } catch (e) {
      const answered = !(e instanceof NetError) && !(e instanceof ApiError && e.status >= 500)
      if (held > 0 && answered) {
        delete this.state.gem_fold // 서버가 답하고 거절함: 들어가지 않았음 (밀린 몫에 그대로)
        this.save()
      }
      if (e instanceof ApiError && e.matches('save_version_older')) {
        const v = e.details === null || e.details === undefined || e.details === '' ? '?' : String(e.details)
        this.halted = String(e.hint ?? '').startsWith(MIN_VERSION_HINT) ? new MinVersionError(v) : new SaveVersionOlderError(v)
        throw this.halted
      }
      if (e instanceof ApiError && e.matches('season_changed', 'season_invalid')) {
        const cur = countOf(e.details) || null // detail = 지금 초기화 번호 번호
        if (cur) this.season = cur
        throw new SeasonChangedError(cur, e.matches('season_invalid'))
      }
      throw e
    }
    const back = isDict(rows[0]) ? rows[0] : {}
    this.mark(uid, back.updated_at, hash)
    if (options.counted) this.uncount({ presses: options.counted.presses, clicks: options.counted.clicks })
    if (held > 0) {
      this.uncount({ gems: held }) // 서버가 받음: 밀린 몫에서 빼고 '화면에 더할 보석'으로
      this.state.gems_owed = owed + held
      delete this.state.gem_fold
    }
    this.state.role = MAIN
    this.state.multi_user = uid
    this.save()
    this.lastUpload = this.now()
    return back
  }

  /** 서버 기록 쓰기: 본 행이 있으면 시각이 그대로일 때만 고치고(아니면 LeaseLostError), 없으면 새로 넣음 */
  private async write(uid: string, row: SyncRow, checked: SyncRow | null): Promise<unknown[]> {
    const seen = isDict(checked) ? checked.updated_at : null
    if (seen) {
      const { user_id: _drop, ...values } = row
      const rows = await this.api.update(TABLE, values, { user_id: eq(uid), updated_at: eq(String(seen)) })
      if (!rows.length) throw new LeaseLostError()
      return rows
    }
    return this.api.upsert(TABLE, row, { onConflict: 'user_id' })
  }

  /** 서버 기록을 [total, farm] 으로 받아 동기화 상태를 고칩니다 (화면은 Game.replace 와 저장을 함).
   * server 를 주면 다시 받지 않고 그 행을 씀. 서버 기록이 없으면 null. 반영 위치도 그 기록의 것으로 바꾸고 밀린 몫은 지웁니다.
   * server 가 seasonPlan 이 지금 초기화 번호으로 바꾼 행(STALE)이면 받은 기록을 바로 다시 올립니다.
   * 부르는 쪽의 약속: 받은 기록으로 바꿔 끼운 뒤 appliedGems() 를 약속대로 더함 (다시 올릴 때 넣은 밀린 보석, 없으면 0). */
  async download(server?: SyncRow | null): Promise<SyncRecord | null> {
    const uid = this.user()
    this.checkOwner(uid) // 아래에서 적는 반영 위치를 뒤의 upload 가 다른 계정 것으로 보고 지우지 않게
    const row = server || (await this.fetchServer())
    if (!row) return null
    this.refuseNewer(row) // 모르는 것을 지운 채 이 기기에 쓰지 않음
    if (!row[STALE]) await this.settleFold(row) // (STALE 행은 checkStart 가 바꾸기 전 행으로 이미 정함)
    const [t, f] = this.normalize(row.total, row.farm)
    this.mark(uid, row.updated_at, await this.hash(t, f))
    this.state.absorbed = cleanAbsorbed(row.absorbed)
    this.state.absorbed_gems = cleanAbsorbedGems(row.absorbed_gems)
    this.clearOutbox()
    delete this.state.gems_owed // 부르는 쪽이 서버 기록(그 보석이 들어 있음)으로 바꿔 끼우므로 더할 것이 없음
    this.save()
    this.lastUpload = this.now()
    // 지난 번호 기록이면 새 번호로 다시 올림 (예전 서버면 밀린 보석은 upload 가 넣음: 부르는 쪽은 appliedGems 를 약속대로 더함).
    // 주 기기가 없는 행(device_id 없음: 관리자 전체 초기화가 비움)도 바로 올려 이 기기를 주 기기로 적음 (파이썬 download 와 같음)
    if (row[STALE] || !row.device_id) await this.upload(t, f, { checked: row })
    return [t, f]
  }

  /** CONFLICT 에서 고른 쪽으로 맞춥니다. 고르지 않은 쪽은 백업으로 남깁니다.
   * LOCAL: 서버 기록을 남기고 이 기기 기록을 올림 -> [null, 남긴 이름, 넣은 보석]
   * SERVER: 이 기기 기록을 남기고 서버 기록을 받음 -> [[total, farm], 남긴 이름, 넣은 보석]
   * 부르는 쪽의 약속: 돌려준 기록이 있으면(SERVER) 화면 기록을 그것으로 바꿔 끼운 뒤(파이썬과 같음), 세 번째 값(넣은 보석)만큼
   * 화면 기록의 gems 에 더함. LOCAL 이면 화면 기록은 그대로 두고 보석만 더함 (고르는 동안 친 키 입력도 그대로 남음).
   * 백업을 못 남기면 아무것도 하지 않고 StoreError
   * 고르는 사이 더 새 버전이 썼거나 server 가 더 새 버전의 것이면 아무것도 하지 않고 ServerNewerError */
  async resolve(
    choice: Choice,
    total: number,
    farm: unknown,
    server: SyncRow | null,
    options: { counted?: Partial<Unsent> | null } = {},
  ): Promise<[SyncRecord | null, string | null, number]> {
    this.checkOwner(this.user())
    if (choice === LOCAL) {
      const meta = await this.fetchMeta() // 고르는 동안 시간이 지났을 수 있음: 올리기 전에 버전을 다시 봄
      this.refuseNewer(meta)
      if (meta && !(server && sameTime(meta.updated_at, server.updated_at))) {
        // 고르는 사이 서버 기록이 바뀜(다른 기기가 올림): 상자에 보인 것과 다른 기록을 덮지 않음.
        // LeaseLostError 로 켤 때 판단을 다시 해 지금 서버 기록으로 다시 묻거나 같이 치기로 (이슈 #178, 파이썬과 같음)
        throw new LeaseLostError()
      }
      let name: string | null = null
      if (server) {
        const [st, sf] = this.normalize(server.total, server.farm)
        name = this.backupOrThrow('server', st, sf)
      }
      await this.upload(total, farm, { checked: meta, counted: options.counted })
      return [null, name, this.appliedGems()]
    }
    if (choice === SERVER) {
      this.refuseNewer(server)
      const name = this.backupOrThrow('local', total, farm)
      const got = await this.download(server)
      return [got, name, this.appliedGems()]
    }
    throw new Error(`choice 는 '${LOCAL}' / '${SERVER}' 중 하나예요`)
  }

  /** 다른 기기에서 하던 것을 이 기기에서 이어 합니다: 이 기기 기록을 백업하고 서버 기록을 받습니다.
   * claim: 받은 기록(없으면 이 기기 기록)을 바로 이 기기 이름으로 올려 '여기서 하는 중'으로 표시.
   * [받은 기록 또는 null, 남긴 이름, 넣은 보석]. 서버 기록을 더 새 버전이 썼으면 아무것도 하지 않고 ServerNewerError.
   * 부르는 쪽의 약속: 받은 기록이 있으면 화면 기록을 그것으로 바꿔 끼우고(파이썬과 같음. 그동안 친 키 입력은 파이썬처럼 빠질 수 있음),
   * 넣은 보석만큼 gems 에 더함. 받은 기록이 없으면 화면 기록은 그대로 두고 보석만 더함. */
  async takeOver(
    total: number,
    farm: unknown,
    options: { claim?: boolean } = {},
  ): Promise<[SyncRecord | null, string | null, number]> {
    this.checkOwner(this.user()) // 로그인 확인 (백업을 만들기 전에)
    const server = await this.fetchServer()
    this.refuseNewer(server)
    await this.settleFold(server)
    const name = this.backupOrThrow('local', total, farm)
    const got = server ? await this.download(server) : null
    if (options.claim) {
      const [t, f] = got ?? [total, farm]
      await this.upload(t, f, { checked: server }) // 밀린 보석은 upload 가 넣음
    }
    return [got, name, this.appliedGems()]
  }

  // ----- 같이 치기 -----
  /** 밀린 몫을 우편함에 보냅니다 (같이 치는 기기). 한 번에 PUSH_MAX_* 씩, 응답을 못 받은 묶음은 같은 seq 로 다시 보내
   * 서버가 한 번만 더하게 합니다. 보내기 전에 늘 inflight 를 저장합니다. presence: 밀린 것이 없어도 0 을 보내 '같이 치는 중'을 알림.
   * 보석은 있을 때만 p_gems 로 보냅니다 (위 설명의 gemsHeld 참고). 보낸 뒤 이 기기의 서버 누적 */
  async push(options: { maxBatches?: number; presence?: boolean; gemsOnly?: boolean } = {}): Promise<Box> {
    const uid = this.user()
    this.checkOwner(uid)
    let presence = options.presence ?? false
    for (let i = 0; i < (options.maxBatches ?? 10); i++) {
      let fl: Inflight | null = isDict(this.state.inflight) ? { ...boxOf(this.state.inflight), seq: countOf(this.state.inflight.seq) } : null
      if (fl === null) {
        const b = boxOf(this.state.outbox)
        const gems = this.gemsHeld ? 0 : Math.min(b.gems, PUSH_MAX_GEMS)
        // gemsOnly: 주 기기가 밀린 보석만 우편함 길로 (키 입력·클릭은 부르는 쪽이 이미 기록에 더함)
        const presses = options.gemsOnly ? 0 : Math.min(b.presses, PUSH_MAX_PRESSES)
        const clicks = options.gemsOnly ? 0 : Math.min(b.clicks, PUSH_MAX_CLICKS)
        if (!(presses || clicks || gems || presence)) break
        fl = { seq: countOf(this.state.push_seq) + 1, presses, clicks, gems }
        this.uncount(fl)
        this.state.inflight = fl
      }
      // 보내기 전에 적어 둠: 응답 전에 꺼져도 다음에 같은 번호로 다시. 못 적으면 보내지 않음 (다시 켰을 때 두 번 셀 수 있으므로)
      if (!this.save()) throw new StoreError()
      const askedPresence = presence
      presence = false
      const args: Record<string, unknown> = {
        p_device_id: this.deviceId,
        p_device_name: this.deviceName,
        p_presses: fl.presses,
        p_clicks: fl.clicks,
        p_seq: fl.seq,
      }
      if (fl.gems > 0) args.p_gems = fl.gems // 보석이 없으면 넣지 않음 (p_gems 를 모르는 예전 서버에서도 그대로 동작)
      let res: unknown
      try {
        res = await this.api.rpc('push_presses', args)
      } catch (e) {
        if (fl.gems > 0 && missingFunction(e)) {
          // p_gems 를 모르는 예전 서버: 함수를 찾지 못해 아무것도 더하지 않았음. 보석은 밀린 몫으로 되돌려 모아 두고(버리지 않음),
          // 횟수가 있으면 같은 번호로 횟수만 다시 보냄
          this.gemsHeld = true
          const b = boxOf(this.state.outbox)
          b.gems += fl.gems
          this.state.outbox = b
          if (fl.presses || fl.clicks) this.state.inflight = { ...fl, gems: 0 }
          else {
            delete this.state.inflight
            presence = askedPresence
          }
          this.save()
          continue
        }
        throw e
      }
      const r = isDict(res) ? res : {}
      const seq = countOf(r.seq)
      if (r.applied === true || (seq && seq === fl.seq)) {
        // 더했음 / 지난번에 이미 더했음
        this.state.push_seq = seq || fl.seq
        this.state.pushed = { presses: countOf(r.presses), clicks: countOf(r.clicks), gems: countOf(r.gems) }
        delete this.state.inflight
      } else if (seq > fl.seq) {
        // 이 기기 번호가 서버보다 뒤처짐 (상태를 잃음): 번호만 맞춰 다시
        this.state.push_seq = seq
        this.state.inflight = { ...fl, seq: seq + 1 }
      } else {
        throw new ApiError(200, 'bad_push', '응답 모양이 이상해요')
      }
      this.save()
    }
    return boxOf(this.state.pushed)
  }

  /** 주 기기가 '켜 있음'만 새로 합니다 (기록은 그대로). 새 서버 시각, 이 기기가 주 기기가 아니면(다른 기기가 이어 받음) null */
  async touch(): Promise<string | null> {
    const uid = this.user()
    const t = await this.api.rpc('touch_save', { p_device_id: this.deviceId })
    this.lastTouch = this.now()
    if (typeof t !== 'string' || !t) return null
    if (this.state.user_id === uid) {
      // 서버 내용은 그대로이므로 시각 기준점만 옮김
      this.state.last_synced_server_updated_at = t
      // 응답을 잃은 보석 넣기가 있으면 이 시각도 적음: 서버 시각이 이것 그대로면 내용은 넣기 전 그대로이거나 넣은 기록 (해시로 정함).
      // 적지 않으면 내 '켜 있음'만으로 '알 수 없음'이 되어 들어가지 않은 보석을 버리게 됨
      const fold = this.state.gem_fold
      if (isDict(fold)) this.state.gem_fold = { ...fold, touched: t }
      this.save()
    }
    return t
  }

  /** 같이 치던 이 기기가 주 기기가 됩니다: 서버 기록(server, 방금 읽은 전체 행)을 그대로 이 기기 이름으로 올려
   * (그 사이 다른 기기가 쓰지 않았을 때만, 아니면 LeaseLostError) 그 기록 [total, farm] 을 돌려줍니다.
   * 반영 위치도 그 기록의 것을 이어 씁니다. 밀린 몫은 먼저 push 해 두면 주 기기로서 우편함에서 반영합니다.
   * 돌려주는 값: [서버 기록 total, farm, 넣은 보석]. 부르는 쪽의 약속 (파이썬 _became_main 과 같음): 화면 기록을 이 기록으로
   * 바꿔 끼우고, 아직 보내지 못한 키 입력(unsent().presses)을 remoteInput 으로 더하고, 넣은 보석만큼 gems 에 더함.
   * 돌려주는 farm 에는 넣은 보석이 없습니다 (두 번 더하지 않게). */
  async claim(server: SyncRow): Promise<[total: number, farm: Farm, heldGemsApplied: number]> {
    this.checkOwner(this.user()) // 아래에서 적는 반영 위치를 upload 의 계정 확인이 지우지 않게 먼저
    this.refuseNewer(server)
    await this.settleFold(server)
    const [t, f] = this.normalize(server.total, server.farm)
    this.state.absorbed = cleanAbsorbed(server.absorbed)
    this.state.absorbed_gems = cleanAbsorbedGems(server.absorbed_gems)
    delete this.state.gems_owed // 부르는 쪽이 서버 기록(지난번에 넣은 보석이 들어 있음)으로 바꿔 끼움
    // 밀린 보석(예전 서버라 보내지 못한 것 등)은 upload 가 넣어 올리고, 잘 올렸을 때만 밀린 몫에서 뺌
    await this.upload(t, f, { checked: server })
    return [t, f, this.appliedGems()]
  }

  /** 동기화 기준점을 고칩니다 (쓰기는 부른 쪽이 함) */
  private mark(uid: string, serverUpdatedAt: unknown, localHash: string): void {
    this.state.user_id = uid
    this.state.last_synced_server_updated_at = typeof serverUpdatedAt === 'string' ? serverUpdatedAt : null
    this.state.last_synced_local_hash = localHash
  }

  /** 로그아웃·계정 삭제 뒤: 사용자 기준점과 같이 치기 정보를 지웁니다 (device_id 는 그대로).
   * 멈춘 상태도 풉니다 (최소 버전 거절은 앱 자체의 문제라 그대로 둠) */
  forget(): void {
    this.state = { version: this.state.version, device_id: this.deviceId }
    this.save()
    this.lastUpload = null
    this.lastTouch = null
    if (!(this.halted instanceof MinVersionError)) this.halted = null
  }
}

