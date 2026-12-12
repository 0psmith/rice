// 플레이 기록 서비스 (파이썬 ui/game_log.py 의 GameLogService 웹판, 이슈 #75). 로그인해서 한 중요한 일을 서버에 한 줄씩 남깁니다:
// 뽑기(gacha)·구매(buy)·판매(sell)·중복 교환(exchange)·서버 기록으로 바뀜(sync)·관리자 전체 초기화(season). 관리 창 '기록' 탭에서 봅니다.
// 줄 만들기·모아 두기·보내기는 net/gameLog.ts 에 있고, 여기서는 Session·Online 이 일을 마친 뒤 부르는 입구(record)와 보내는 때만 정합니다.
// 파이썬과 같은 규칙이고, **게임을 막지 않습니다**:
//  - 로그인하지 않았거나 같이 치는 기기면 아무것도 모으지 않습니다 (서버에 아무것도 묻지 않는 원칙). 다른 탭이 맞추는 중인 탭(보기만)도.
//  - 모으면 바로 보내 보고, 켠 지 FIRST_MS(1분) 뒤 한 번, 그 뒤 EVERY_MS(5분)마다 남은 줄을 보냅니다 (보낼 줄이 있을 때만 서버를 부름).
//  - 오프라인·서버 오류면 줄을 이 브라우저(localStorage 'ssalmeok:game_log')에 두었다가 다음에 보냅니다. 다음에 켤 때도.
//  - 이 기능이 없는 예전 서버면 이 페이지에서는 더 보내지 않습니다 (줄은 그대로).
// 같은 줄을 두 번 보내도 서버가 한 번만 저장하므로(줄마다 cid) 겹쳐 보내거나 응답을 잃어도 늘지 않습니다.
// 기기 이름은 서버가 devices 표(report_device: 웹은 '폰 (웹)', os·edition 'web')에서 붙여 관리 창에 보이므로 웹에서 한 일로 알아볼 수 있습니다.
import { type Farm, seasonOf } from '../core/farm'
import type { Game } from '../core/game'
import { GAME_LOG, GameLogQueue, GameLogSender, QUEUE_KEY, type WebKind, gachaData, makeEvent } from '../net/gameLog'
import type { StorageLike } from '../net/store'
import type { Online } from './online'
import { Once, Repeat, type Scheduler, Tracker, realScheduler } from './scheduler'

export interface PlayLogOptions {
  /** 온라인 서비스 (로그인한 사람·같이 치는지·맞추는 탭인지·서버 통로·기기 id·서버 시각을 읽음) */
  online: Online
  /** 모아 둔 줄을 둘 곳과 칸 이름 앞 글자 (기본: 온라인 서비스의 동기화 저장소와 같은 곳·같은 앞 글자) */
  storage?: StorageLike
  prefix?: string
  scheduler?: Scheduler
  log?: (message: string) => void
  /** 줄 번호 만들기 (기본 crypto.randomUUID, 시험용) */
  uuid?: () => string
}

/** 기록이 통째로 바뀌기 전에 적어 두는 것 (바뀐 뒤와 견줌) */
export interface Before {
  snap: Snap
  animals: Record<string, number>
}

/** 기록이 통째로 바뀔 때 앞뒤를 견줄 요약 (파이썬 Controller._snap): 레벨, 총 입력, 보석, 코인, 가진 동물 종류·마릿수, 바구니에 담긴 수, 초기화 번호 */
export interface Snap {
  lv: number
  total: number
  gems: number
  coins: number
  animals: number
  pets: number
  basket: number
  season: number
}

function petCounts(farm: Farm): number[] {
  return Object.values(farm.animals).filter((v) => Number.isInteger(v) && v > 0)
}

export function snapOf(game: Game): Snap {
  const pets = petCounts(game.farm)
  return {
    lv: game.level(),
    total: game.total,
    gems: game.gems,
    coins: game.farm.coins,
    animals: pets.length,
    pets: pets.reduce((a, b) => a + b, 0),
    basket: game.basketUsed(),
    season: seasonOf(game.farm),
  }
}

/** 가진 동물 마릿수 합 */
export function petTotal(farm: Farm): number {
  return petCounts(farm).reduce((a, b) => a + b, 0)
}

/** 바뀌기 전후 data (파이썬 Controller._replace): 앞뒤 요약, 줄거나 사라진 동물, 새로 생기거나 는 동물 (각 30개까지, 이름순) */
export function replaceData(before: Before, game: Game): Record<string, unknown> {
  const old = before.animals
  const now = game.farm.animals
  const has = (o: Record<string, number>, k: string) => (Object.hasOwn(o, k) ? o[k] : 0)
  const ok = (v: unknown): v is number => Number.isInteger(v) && (v as number) > 0
  const lost = Object.keys(old)
    .filter((k) => ok(old[k]) && has(now, k) < old[k])
    .sort()
  const fresh = Object.keys(now)
    .filter((k) => ok(now[k]) && has(old, k) < now[k])
    .sort()
  return { before: before.snap, after: snapOf(game), pets_lost: lost.slice(0, 30), pets_new: fresh.slice(0, 30) }
}

export class PlayLog {
  readonly queue: GameLogQueue
  private readonly online: Online
  private readonly log: (message: string) => void
  private readonly uuid: (() => string) | undefined
  private readonly first: Once
  private readonly every: Repeat
  private readonly tracker = new Tracker()
  private sender: GameLogSender | null = null
  private busy = false
  private stopped = false
  /** 보내기를 마친 수 (시험용) */
  flushes = 0

  constructor(options: PlayLogOptions) {
    this.online = options.online
    const store = options.online.store
    this.queue = new GameLogQueue(options.storage ?? store.storage, (options.prefix ?? store.prefix) + QUEUE_KEY)
    this.log = options.log ?? ((m) => console.warn(m))
    this.uuid = options.uuid
    const scheduler = options.scheduler ?? realScheduler
    this.first = new Once(scheduler, () => this.flush())
    this.every = new Repeat(scheduler, () => this.flush())
  }

  // ---------- 켜고 끄기 ----------
  /** 켠 지 FIRST_MS 뒤 한 번, 그 뒤 EVERY_MS 마다 남은 줄을 보냅니다 (Session.start 가 부름) */
  start(): void {
    this.first.start(GAME_LOG.FIRST_MS)
    this.every.start(GAME_LOG.EVERY_MS)
  }

  stop(): void {
    this.stopped = true
    this.first.stop()
    this.every.stop()
  }

  /** 보내는 일이 끝날 때까지 (시험용) */
  idle(): Promise<void> {
    return this.tracker.idle()
  }

  // ---------- 읽기 ----------
  /** 기록을 서버에 남길 수 있는 사용자 id: 로그인했고 이 탭이 맞추는 탭 (아니면 null) */
  private uid(): string | null {
    const o = this.online
    if (this.stopped || !o.leader) return null
    return o.user?.id || null
  }

  /** 지금 로그인한 사용자의 아직 보내지 못한 줄 수 */
  pending(): number {
    const uid = this.uid()
    return uid ? this.queue.countFor(uid) : 0
  }

  /** 맞추는 탭이 됨: 그사이 다른 탭이 모아 둔 줄을 다시 읽음 */
  reload(): void {
    this.queue.reload()
  }

  // ---------- 모으기 ----------
  /** 일을 한 줄 모음 (Session·Online 이 일을 마친 뒤 부름). data: 값. 모았으면 true.
   * 로그인하지 않았거나 같이 치는 기기면 아무것도 하지 않음. 오류는 게임으로 올리지 않습니다 */
  record(kind: WebKind, data: Record<string, unknown>, send = true): boolean {
    try {
      const uid = this.uid()
      if (!uid || this.online.helping) return false
      const o = this.online
      const deviceId = o.engine?.deviceId ?? o.store.deviceId()
      const row = makeEvent(kind, data, deviceId, o.appVersion, o.clock.now() / 1000, uid, this.uuid)
      if (row === null || !this.queue.add([row])) return false
      if (send) this.flush()
      return true
    } catch (e) {
      this.log(`[플레이 기록] 모으지 못함: ${String(e)}`)
      return false
    }
  }

  /** 뽑기를 마친 뒤: Game.doPulls 결과 목록을 gacha 줄로 (10개씩 batch 10, 남는 것은 1회씩). costEach: 한 번에 쓴 보석. 모은 줄 수 */
  recordGacha(results: readonly unknown[], costEach: number): number {
    let n = 0
    for (const d of gachaData(results, costEach)) n += Number(this.record('gacha', { ...d }, false))
    if (n) this.flush()
    return n
  }

  /** 기록을 통째로 바꾸기 전에 (Online 이 서버 기록을 받을 때) */
  capture(game: Game): Before {
    return { snap: snapOf(game), animals: { ...game.farm.animals } }
  }

  /** 기록이 통째로 바뀐 뒤: why 줄 (sync 서버 기록으로 바뀜, season 관리자 전체 초기화) */
  replaced(why: 'sync' | 'season', before: Before, game: Game): boolean {
    try {
      return this.record(why, replaceData(before, game))
    } catch (e) {
      this.log(`[플레이 기록] 모으지 못함: ${String(e)}`)
      return false
    }
  }

  // ---------- 보내기 ----------
  /** 모은 줄을 보냅니다. 보낼 줄이 없거나 로그인하지 않았거나 이미 보내는 중이면 서버를 부르지 않고 false.
   * 보낸 줄이 있고 아직 남았으면 이어서 보냅니다 (못 보내면 멈춤: 5분마다 확인이 다시 부름) */
  flush(): boolean {
    const uid = this.uid()
    if (this.busy || !uid || !this.queue.countFor(uid)) return false
    if (this.sender === null) this.sender = new GameLogSender(this.online.api, this.queue)
    const sender = this.sender
    if (sender.unsupported) return false
    this.busy = true
    void this.tracker.track(
      sender
        .flush(uid)
        .catch((e: unknown) => {
          this.log(`[플레이 기록] 보내지 못함: ${String(e)}`)
          return 0
        })
        .then((sent) => {
          this.busy = false
          this.flushes += 1
          if (sent && this.pending()) this.flush()
        }),
    )
    return true
  }
}
