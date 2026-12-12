// 웹 쌀먹 한 판 (화면 없이): 콘텐츠 표, 게임, 온라인 서비스, 정책 확인을 묶고 화면이 부를 동작(터치·수확·사기)과 저장 규칙을 둡니다.
// 파이썬 ui/controller.py 의 Controller 자리입니다 (모든 동작의 입구, 바뀐 종류 알리기). 화면(DOM)은 ui/app.ts 가 그립니다.
//
// 규칙:
//  - 입력은 이 탭이 맞추는 탭(잠금을 가짐)이고 로그인해 닉네임까지 정했을 때만 받습니다 (canInput). 다른 탭이 맞추는 중이면(viewOnly)
//    터치·수확·사기 모두 받지 않고 게임 기록도 저장하지 않습니다 (판정 16). 그 탭은 맞추는 탭이 저장한 기록을 storage 알림으로 따라 보입니다.
//  - 이 탭이 잠금을 새로 잡으면(다른 탭이 닫힘) 먼저 이 브라우저에 저장된 기록을 다시 읽습니다 (보기만 하던 동안 바뀐 것).
//  - 로그아웃하거나 로그인한 사람이 바뀌면 탭 안에서 계정을 바꾸지 않고 페이지를 새로 읽습니다 (판정 17).
//  - 터치 1번 = game.press(1): 매크로 막기를 거친 '센 횟수'를 online.count 로 알림 (주 기기면 기록에 실려 다음 올리기에 가고,
//    같이 치는 기기면 밀린 몫으로 보냄. 화면 숫자는 온라인 서비스가 서버 기록 + 밀린 몫으로 맞춤: Game.mirror).
//  - 농장을 바꾸는 동작은 act(): online.guard 로 막고(같이 치는 기기면 묻기), 하면 바로 저장하고 online.farmChanged().
//  - 저장: 터치는 SAVE_SOON_MS 뒤에 모아서, 동작은 바로. 화면을 떠날 때는 온라인 서비스가 저장함 (flush).
//  - 플레이 기록 (app/gameLog.ts, 이슈 #75): 사기·뽑기·팔기·중복 교환을 마치면 한 줄씩 남김 (로그인한 주 기기만, 게임은 막지 않음).
//    화면은 이 동작들을 buy / pull / sell / sellAll / exchange 로 부릅니다 (파이썬 Controller 의 같은 이름).
import { ContentTables } from '../core/content'
import { cleanFarm, newFarm } from '../core/farm'
import { Game, type PullResult } from '../core/game'
import type { Api } from '../net/api'
import type { Auth } from '../net/auth'
import { CLOCK, type ServerClock } from '../net/clock'
import type { LiveTransport } from '../net/live'
import { type StorageLike, SyncStore, browserStorage } from '../net/store'
import { PlayLog, petTotal } from './gameLog'
import { LOGIN_LOST_TEXT, Online, type PageLike, type TabLock } from './online'
import { PolicySync } from './policySync'
import { Once, Repeat, type Scheduler, realScheduler } from './scheduler'

/** 터치 뒤 이만큼 모았다가 이 브라우저에 저장 */
export const SAVE_SOON_MS = 2_000
/** 초당 횟수·부스트 시간·매크로 의심 풀림을 보는 간격 */
export const TICK_MS = 1_000
/** 새로 읽은 뒤 보여 줄 안내를 잠깐 두는 곳 (sessionStorage) */
export const NOTICE_KEY = 'ssalmeok:notice'

/** 화면이 다시 그릴 곳: all 통째로, money 숫자·작물 진행, online 로그인·동기화 상태, rates 배율, animals 동물, look 스킨·글꼴, suspect 매크로 의심 */
export type Refresh = 'all' | 'money' | 'online' | 'rates' | 'animals' | 'look' | 'suspect'

export interface SessionDeps {
  /** 서버 통로 (로그인했으면 그 사람 이름으로, 아니면 익명) */
  api: Api
  auth: Auth
  /** 게임 기록·동기화 상태·정책 캐시를 둘 곳 (기본 localStorage) */
  storage?: StorageLike
  store?: SyncStore
  scheduler?: Scheduler
  clock?: ServerClock
  page?: PageLike | null
  lock?: TabLock
  /** 새 웹 버전 찾기 (기본 version.json) */
  checkNewer?: () => Promise<string | null>
  /** 페이지 새로 읽기 (기본 location.reload) */
  reload?: () => void
  /** 다른 탭이 저장소를 바꿨다는 알림 (기본 window 'storage'). 돌려준 함수로 그만 받음 */
  onStorage?: ((cb: (key: string | null) => void) => () => void) | null
  /** 새로 읽은 뒤에도 남길 안내 (기본 sessionStorage) */
  notes?: StorageLike | null
  /** 게임 시계 (시험용) */
  gameClock?: { clock?: () => number; mono?: () => number; wall?: () => number }
  deviceName?: string
  log?: (message: string) => void
  /** 실시간 초인종 통로 (net/live.ts supabaseLive, 없으면 주기 조회만) */
  live?: LiveTransport | null
}

function browserStorageEvents(cb: (key: string | null) => void): () => void {
  const win = (globalThis as { window?: Window }).window
  if (!win) return () => {}
  const fn = (e: StorageEvent) => cb(e.key)
  win.addEventListener('storage', fn)
  return () => win.removeEventListener('storage', fn)
}

function sessionNotes(): StorageLike | null {
  try {
    return globalThis.sessionStorage ?? null
  } catch {
    return null
  }
}

export class Session {
  readonly tables = new ContentTables()
  readonly store: SyncStore
  readonly policy: PolicySync
  readonly game: Game
  readonly online: Online
  /** 플레이 기록 (로그인한 주 기기에서 한 일을 서버 game_log 에) */
  readonly playLog: PlayLog
  readonly auth: Auth
  /** 로그인 상태를 처음 알았음 (그 전에는 '불러오는 중') */
  authKnown = false
  /** 새로 읽기 전에 보여 줄 안내 (지난 페이지가 남긴 것, 한 번만) */
  readonly carried: string
  private readonly scheduler: Scheduler
  private readonly live: LiveTransport | null
  private readonly reloadPage: () => void
  private readonly onStorage: ((cb: (key: string | null) => void) => () => void) | null
  private readonly notes: StorageLike | null
  private readonly listeners = new Set<(kinds: ReadonlySet<Refresh>) => void>()
  private readonly harvestListeners = new Set<() => void>()
  private readonly unsubs: (() => void)[] = []
  private readonly saveTimer: Once
  private readonly ticker: Repeat
  private userId: string | null = null
  private wasLeader = false
  private leaving = false
  private loggingOut = false
  private suspect = false
  private recordText: string | null

  constructor(deps: SessionDeps) {
    const storage = deps.storage ?? deps.store?.storage ?? browserStorage()
    this.store = deps.store ?? new SyncStore(storage)
    this.auth = deps.auth
    this.scheduler = deps.scheduler ?? realScheduler
    this.live = deps.live ?? null
    this.reloadPage = deps.reload ?? (() => globalThis.location.reload())
    this.onStorage = deps.onStorage === undefined ? browserStorageEvents : deps.onStorage
    this.notes = deps.notes === undefined ? sessionNotes() : deps.notes
    this.carried = this.takeNote()
    const log = deps.log ?? ((m: string) => console.warn(m))
    this.policy = new PolicySync({
      api: deps.api,
      tables: this.tables,
      game: () => this.game ?? null,
      scheduler: this.scheduler,
      clock: deps.clock,
      storage,
      checkNewer: deps.checkNewer,
      log,
      live: deps.live,
    })
    this.policy.applyCached() // 서버 작물로 산 것이 바로 보이게 농장을 읽기 전에 (파이썬 Controller.from_disk 의 apply_cached)
    this.recordText = this.rawRecord()
    const rec = this.store.loadRecord()
    const farm = rec !== null ? cleanFarm(rec.farm, false, this.tables.cropRows()) : newFarm(this.tables.cropRows())
    // 부스트가 끝나는 시각(농장 boosts)은 서버 시각 추정값으로 적고 읽음: 기기 시계가 달라도 같은 때 끝나게 (이슈 #179).
    // 받아 둔 서버 시각 차이는 위 applyCached 가 이미 넣음. 시험이 벽시계를 넣으면 그 시계 (파이썬 from_disk 와 같음)
    const server = deps.clock ?? CLOCK
    this.game = new Game(farm, {
      total: rec?.total ?? 0,
      tables: this.tables,
      animals: this.policy.animals,
      // 부스트 끝 시각과 퀘스트 하루 경계(한국 시간 날짜)는 서버 시각 추정값. 시계를 넣은 시험은 그 시계
      ...(deps.gameClock?.clock ? {} : { wall: () => server.now() / 1000, dayClock: () => server.now() / 1000 }),
      ...deps.gameClock,
    })
    this.game.setRates(this.policy.rates())
    this.online = new Online({
      api: deps.api,
      auth: deps.auth,
      game: this.game,
      store: this.store,
      scheduler: this.scheduler,
      clock: deps.clock,
      page: deps.page,
      lock: deps.lock,
      deviceName: deps.deviceName,
      log,
      saveGame: () => this.save(),
      live: deps.live,
    })
    this.policy.online = this.online
    this.playLog = new PlayLog({ online: this.online, scheduler: this.scheduler, log })
    this.online.playLog = this.playLog
    this.saveTimer = new Once(this.scheduler, () => this.save())
    this.ticker = new Repeat(this.scheduler, () => this.tick())
  }

  // ---------- 알림 ----------
  /** 화면이 다시 그릴 곳을 받습니다. 돌려준 함수로 그만 받음 */
  onRefresh(cb: (kinds: ReadonlySet<Refresh>) => void): () => void {
    this.listeners.add(cb)
    return () => this.listeners.delete(cb)
  }

  /** 이 탭에서 작물을 바구니에 담았을 때 (손 수확, 터치로 자라 자동 수확). 설치 안내 띠가 '첫 수확'을 알려고 씀 (ui/install.ts).
   * 돌려준 함수로 그만 받음 */
  onHarvest(cb: () => void): () => void {
    this.harvestListeners.add(cb)
    return () => this.harvestListeners.delete(cb)
  }

  private harvested(): void {
    for (const cb of [...this.harvestListeners]) cb()
  }

  private emit(...kinds: Refresh[]): void {
    const set = new Set(kinds)
    for (const cb of [...this.listeners]) cb(set)
  }

  // ---------- 켜고 끄기 ----------
  /** 켭니다: 온라인 서비스(탭 잠금·로그인 감시), 정책 확인, 1초 시계. 탭 잠금을 잡아 본 뒤 끝남 */
  start(): Promise<void> {
    this.unsubs.push(this.online.onChange(() => this.onlineChanged()))
    this.unsubs.push(this.online.onGame((kind) => (kind === 'all' ? this.emit('all') : this.emit('money'))))
    this.unsubs.push(
      this.policy.onChange((kinds) => {
        const out: Refresh[] = []
        if (kinds.includes('rates')) out.push('rates', 'money')
        if (kinds.includes('animals')) out.push('animals')
        if (kinds.includes('content')) out.push('all')
        if (kinds.includes('season') || kinds.includes('version') || kinds.includes('status')) out.push('online')
        if (out.length) this.emit(...out)
      }),
    )
    const started = this.online.start() // 온라인 서비스가 먼저 로그인 알림을 받게 (아래 authKnown 은 그 뒤)
    this.unsubs.push(
      this.auth.onUser(() => {
        if (this.authKnown) return
        this.authKnown = true
        this.emit('online')
      }),
    )
    if (this.onStorage) this.unsubs.push(this.onStorage((key) => this.storageChanged(key)))
    this.policy.start()
    this.playLog.start()
    this.ticker.start(TICK_MS)
    return started
  }

  stop(): void {
    this.ticker.stop()
    this.saveTimer.stop()
    for (const u of this.unsubs.splice(0)) u()
    this.policy.stop()
    this.playLog.stop()
    this.online.stop()
    this.live?.close()
  }

  // ---------- 상태 ----------
  /** 다른 탭이 맞추는 중이라 이 탭은 보기만 함 */
  get viewOnly(): boolean {
    return this.online.viewOnly
  }

  /** 터치·수확·사기를 받을 수 있음: 이 탭이 맞추는 탭이고, 로그인해 닉네임까지 정함 */
  canInput(): boolean {
    const o = this.online
    return !this.leaving && o.leader && o.user !== null && !o.needProfile
  }

  // ---------- 동작 ----------
  /** 화면 터치 1번 (= PC 키 입력 1번). 센 횟수 (매크로 의심 중·입력을 받지 않으면 0). at: 게임 단조 시계 눈금 (생략하면 지금) */
  press(at: number | null = null): number {
    if (!this.canInput()) return 0
    const used = this.game.basketUsed()
    const n = this.game.press(1, at)
    if (n > 0) {
      this.online.count(n, 0)
      if (!this.saveTimer.active) this.saveTimer.start(SAVE_SOON_MS)
    }
    this.checkSuspect()
    this.emit('money')
    if (this.game.basketUsed() > used) this.harvested() // 자동 수확으로 담김
    return n
  }

  /** 농장을 바꾸는 동작 (사기·수확·뽑기·켜기·꾸미기). fn 이 true 를 돌려주면 저장하고 곧 올림. 막혔거나 못 했으면 false.
   * 같이 치는 기기면 온라인 서비스가 화면에 묻습니다 ('blocked': [여기를 주 기기로]) */
  act(action: string, fn: () => boolean): boolean {
    if (!this.canInput()) return false
    if (!this.online.guard(action)) return false
    const ok = fn()
    if (ok) {
      this.save()
      this.online.farmChanged()
      this.emit('all')
    }
    return ok
  }

  /** 다 자란 작물을 손으로 수확해 바구니에 담음. 담긴 값, 바구니가 꽉 찼으면 'full'(아무것도 바뀌지 않아 저장하지 않음,
   * 화면이 짧은 안내를 띄움), 못 하면(다 자라지 않음, 막힘) null */
  harvest(name: string): number | 'full' | null {
    let got: number | 'full' | null = null
    this.act('harvest', () => {
      got = this.game.harvest(name)
      return typeof got === 'number'
    })
    if (typeof got === 'number') this.harvested()
    return got
  }

  /** 바구니의 작물 name 을 한꺼번에 팖 (파이썬 Controller.sell). 받은 코인, 팔 게 없거나 막혔으면 null */
  sell(name: string): number | null {
    let got: number | null = null
    this.act('sell', () => {
      got = this.sellOne(name)
      return got !== null
    })
    return got
  }

  /** 작물 하나를 팔고 플레이 기록(sell)을 남김 (파이썬 Controller.sell: 판 수, 받은 코인, 앞뒤 코인) */
  private sellOne(name: string, quest = true): number | null {
    const e = Object.hasOwn(this.game.farm.basket.crops, name) ? this.game.farm.basket.crops[name] : null
    const count = e ? Object.values(e.n).reduce((a, b) => a + b, 0) : 0
    const coins0 = this.game.farm.coins
    const coins = this.game.sell(name, quest)
    if (coins === null) return null
    this.playLog.record('sell', { crop: name, count, coins, bal: [coins0, this.game.farm.coins] })
    return coins
  }

  /** 바구니에 담긴 작물을 모두 팖 (웹의 [모두 팔기]: 작물마다 Game.sell 을 차례로 부름, 저장·올리기는 한 번).
   * 받은 코인 합, 팔 게 없거나 막혔으면 null */
  sellAll(): number | null {
    let got: number | null = null
    this.act('sell', () => {
      const names = Object.keys(this.game.farm.basket.crops)
      if (!names.length) return false
      let total = 0
      names.forEach((name, i) => (total += this.sellOne(name, i === 0) ?? 0)) // 작물마다 한 줄씩 기록, 일일 퀘스트 '판매'는 한 번
      got = total
      return true
    })
    return got
  }

  /** 바구니 판의 체크 칸: 밭에 작물을 넣거나 뺌 (파이썬 Controller.toggle_field, 이슈 #217. 같이 치는 기기면 막고 묻기).
   * Game.toggleField 의 결과 ('on'/'off'/'full'/'last'/null), 막혔으면 null */
  toggleField(name: string): 'on' | 'off' | 'full' | 'last' | null {
    let got: 'on' | 'off' | 'full' | 'last' | null = null
    this.act('field', () => {
      got = this.game.toggleField(name)
      return got === 'on' || got === 'off'
    })
    return got
  }

  /** 상점에서 사기 (파이썬 Controller.buy / buy_level_boost / buy_slot): act 는 상점 줄의 act (lboost 는 arg 가 배수,
   * slot·walk_slot 은 arg 없음). 스킨·글꼴은 사면 바로 적용. 샀으면 플레이 기록(buy: 값, 재화, 앞뒤 코인·보석)을 남기고 true */
  buy(act: string, arg: string | number | null): boolean {
    const g = this.game
    const coins0 = g.farm.coins
    const gems0 = g.gems
    const ok = this.act(`buy_${act}`, () => {
      if (act === 'lboost') return g.buyLevelBoost(Number(arg)) === 'ok'
      if (act === 'slot') return g.buySlot()
      if (act === 'walk_slot') return g.buyWalkSlot()
      const id = arg === null ? null : String(arg)
      if (!g.buy(act, id)) return false
      if (act === 'skin' && id) g.selectSkin(id)
      if (act === 'font' && id) g.selectFont(id)
      return true
    })
    if (ok) {
      const id = act === 'slot' || act === 'walk_slot' ? '' : arg === null ? null : String(arg)
      const dg = gems0 - g.gems
      const dc = coins0 - g.farm.coins
      this.playLog.record('buy', {
        item: act,
        id,
        price: dg || dc,
        cur: dg ? 'gem' : 'coin',
        gems: [gems0, g.gems],
        coins: [coins0, g.farm.coins],
        ...(act === 'skin' || act === 'effect' ? { term: 'perm' } : {}), // 영구 구매 (기간제는 PC 앱에서만, 이슈 #159)
      })
    }
    return ok
  }

  /** 뽑기 n회 (파이썬 Controller.pull / pull_many): 결과 목록, 보석이 모자라거나 막혔으면 null. 뽑았으면 플레이 기록(gacha) */
  pull(n: number): PullResult[] | null {
    let res: PullResult[] | null = null
    this.act(n > 1 ? 'pull_many' : 'pull', () => {
      res = this.game.doPulls(n)
      return res !== null
    })
    if (res !== null) this.playLog.recordGacha(res, this.game.gachaCost())
    return res
  }

  /** 중복 동물을 보석으로 바꿈 (파이썬 Controller.exchange_dups): 받은 보석 수, 바꿀 게 없거나 막혔으면 null.
   * 바꿨으면 플레이 기록(exchange: 중복 수, 받은 보석, 앞뒤 보석·마릿수) */
  exchange(): number | null {
    const g = this.game
    const before = g.gems
    const pets0 = petTotal(g.farm)
    let dup = 0
    if (!this.act('exchange', () => (dup = g.exchangeDups()) > 0)) return null
    this.playLog.record('exchange', { dups: dup, gems: g.gems - before, gems_bal: [before, g.gems], pets: [pets0, petTotal(g.farm)] })
    return g.gems - before
  }

  /** 이 브라우저에 게임 기록을 저장 (맞추는 탭만. 다른 탭이 맞추는 중이면 저장하지 않음: 판정 16). 저장했으면 true */
  save(): boolean {
    this.saveTimer.stop()
    if (!this.online.leader || this.leaving) return false
    const ok = this.store.saveRecord(this.game.total, this.game.farm)
    if (ok) this.recordText = this.rawRecord()
    return ok
  }

  /** 로그아웃: 바뀐 기록을 먼저 올려 보고 로그인 정보를 지운 뒤 페이지를 새로 읽습니다 (판정 17).
   * dropNew: 닉네임을 정하기 전이면 방금 만들어진 빈 계정을 서버에서 지우고 나감 (닉네임 화면의 [다른 계정으로 로그인]) */
  async logout(dropNew = false): Promise<void> {
    if (this.leaving) return
    this.loggingOut = true
    this.save()
    try {
      await (dropNew ? this.online.leaveNewAccount() : this.online.logout())
      await this.online.idle()
    } finally {
      this.leave('')
    }
  }

  // ---------- 안쪽 ----------
  /** 1초마다: 초당 횟수, 끝난 부스트, 매크로 의심이 풀렸는지 */
  tick(): void {
    this.game.updateCps()
    this.game.popExpired()
    this.checkSuspect()
    this.emit('money')
  }

  private checkSuspect(): void {
    const s = this.game.checkSuspect()
    if (s !== this.suspect) {
      this.suspect = s
      this.emit('suspect')
    }
  }

  private onlineChanged(): void {
    const o = this.online
    const uid = o.user?.id ?? null
    if (this.userId !== null && uid !== this.userId && !this.leaving) {
      // 로그아웃·로그인이 풀림·다른 계정: 탭 안에서 계정을 바꾸지 않고 새로 읽음
      this.leave(uid === null && !this.loggingOut ? (o.error || LOGIN_LOST_TEXT) : '')
      return
    }
    if (uid !== null) this.userId = uid
    if (o.leader && !this.wasLeader) {
      this.wasLeader = true
      this.playLog.reload() // 그사이 다른 탭이 모아 둔 플레이 기록도
      this.reloadRecord() // 보기만 하던 탭이 맞추는 탭이 됨: 그사이 다른 탭이 저장한 기록부터 (켤 때는 같은 기록이라 그대로)
    }
    this.emit('online')
  }

  private leave(note: string): void {
    if (this.leaving) return
    this.save()
    this.leaving = true
    if (note) {
      try {
        this.notes?.setItem(NOTICE_KEY, note)
      } catch {
        // 안내만 못 남김
      }
    }
    this.stop()
    this.reloadPage()
  }

  private takeNote(): string {
    try {
      const n = this.notes?.getItem(NOTICE_KEY) ?? ''
      this.notes?.removeItem(NOTICE_KEY)
      return n
    } catch {
      return ''
    }
  }

  private rawRecord(): string | null {
    try {
      return this.store.storage.getItem(this.store.prefix + 'record')
    } catch {
      return null
    }
  }

  /** 이 브라우저에 저장된 기록이 지금 화면 기록과 다르면(다른 탭이 저장함) 다시 읽습니다 */
  private reloadRecord(): void {
    const text = this.rawRecord()
    if (text === this.recordText) return
    this.recordText = text
    const rec = this.store.loadRecord()
    if (rec === null) return
    this.game.replace(rec.total, cleanFarm(rec.farm, false, this.tables.cropRows()))
    this.emit('all')
  }

  private storageChanged(key: string | null): void {
    if (this.online.leader || this.leaving) return // 맞추는 탭은 자기 기록이 기준
    if (key === null || key === this.store.prefix + 'record') this.reloadRecord()
  }
}
