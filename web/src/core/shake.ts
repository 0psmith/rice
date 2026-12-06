// "흔들어!" 이벤트의 시간표와 하루 한도 (순수 규칙, 화면·센서·네트워크 없음).
// 웹 화면이 보이는 동안 8~12분마다 30초짜리 창이 열리고, 그 안에 3번 흔들거나(또는 5번 누르면) 보석을 받습니다.
// 숫자는 파이썬 core/balance/shake.py 에서 뽑아 낸 값(game-data.json 의 shake)만 씁니다. 여기에 손으로 적지 않습니다.
// 설계: docs/plans/2026-12-05-웹-버전.md 의 "흔들어! 이벤트".
//
// 이 클래스가 하는 일은 '언제 열리고, 받으면 몇 개이고, 오늘 몇 개 남았나' 까지입니다.
// 받은 보석을 누구에게 넣을지(주 기기면 farm.gems, 같이 치는 기기면 우편함)는 화면(13b)이 정합니다.
import { DATA } from './data'

const S = DATA.shake

/** localStorage 와 같은 모양의 저장소 (getItem/setItem 만 씀). 시험에서는 가짜를 넣습니다. */
export interface ShakeStore {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
}

/** 저장 키 하나에 JSON 글자 하나: {"day": "YYYY-MM-DD"(한국 시간), "claimed": 그날 받은 보석 수, "wait": 다음 이벤트까지 남은 보이는 시간(ms)} */
export const SHAKE_STORE_KEY = 'ssalmeok.shake.v1'

const GAP_MIN_MS = S.SHAKE_GAP_MIN * 1000
const GAP_MAX_MS = S.SHAKE_GAP_MAX * 1000
const WINDOW_MS = S.SHAKE_WINDOW * 1000
const KST_OFFSET_MS = 9 * 3_600_000
const DAY_RE = /^\d{4}-\d{2}-\d{2}$/
/** 남은 시간을 이만큼(ms) 이상 줄었을 때만 저장소에 다시 씀 (tick 이 자주 불려도 저장은 가끔) */
const SAVE_STEP_MS = 1000
/** tick 한 번에 셀 수 있는 가장 긴 시간 (ms). 절전에서 깨어나거나 타이머가 늦게 불려 큰 값이 와도 창이 보이지도 않고
 * 지나가지 않게 자름 (창은 늘 끝까지 보임) */
export const TICK_MAX_MS = 5000

/** 벽시계 ms(epoch) -> 한국 시간 날짜 'YYYY-MM-DD' (파이썬 core/arcade kst_day 와 같은 글자 모양, 한국 시간 자정에 바뀜) */
export function kstDay(epochMs: number): string {
  return new Date(epochMs + KST_OFFSET_MS).toISOString().slice(0, 10)
}

export class ShakeSchedule {
  private readonly rng: () => number
  private readonly store: ShakeStore
  private readonly now: () => number

  private day: string
  private claimed = 0
  /** 다음 이벤트까지 남은 '보이는' 시간 (ms). 창이 열려 있는 동안에는 닫힌 뒤 기다릴 간격을 미리 뽑아 둔 값 */
  private wait = 0
  private isOpen = false
  /** 열린 창의 남은 시간 (ms) */
  private left = 0
  private hits = 0
  private taps = 0
  private lastSavedWait = 0

  /**
   * @param rng 난수 () => [0, 1). 간격을 뽑을 때만 씀.
   * @param store 저장소. 오늘 받은 수(한국 시간 날짜와 함께)와 다음 이벤트까지 남은 시간을 새로 고쳐도 남기려고 씀.
   *   남은 시간을 저장하는 까닭: 저장하지 않으면 새로 고칠 때마다 간격이 처음부터 다시 시작해, 자주 새로 고치는 사람은
   *   영영 이벤트가 안 오거나 (반대로 시작할 때 바로 열면) 새로 고쳐서 이벤트를 뽑아낼 수 있음.
   *   열려 있던 창 자체는 저장하지 않음: 새로 고치면 그 창은 놓친 것으로 치고, 닫힌 뒤 기다릴 간격(미리 뽑아 둔 값)부터 다시 셈.
   * @param now 지금 시각 (epoch ms). 한국 시간 날짜를 구할 때만 씀 (이벤트 시간은 tick 으로만 흐름).
   */
  constructor(rng: () => number, store: ShakeStore, now: () => number) {
    this.rng = rng
    this.store = store
    this.now = now
    this.day = kstDay(now())
    this.load()
    this.save()
  }

  /** 보이는 시간 visibleMs(ms)가 흘렀다고 알림. 화면이 숨겨진 시간은 넘기지 않음. 부른 뒤 창이 열려 있으면 'open'.
   * 한 번에 TICK_MAX_MS 까지만 셈 (그보다 큰 값은 잘림). */
  tick(visibleMs: number): 'idle' | 'open' {
    this.rollDay()
    let rest = Number.isFinite(visibleMs) && visibleMs > 0 ? Math.min(visibleMs, TICK_MAX_MS) : 0
    if (!this.isOpen) {
      if (rest < this.wait) {
        this.wait -= rest
        this.saveIfMoved()
        return 'idle'
      }
      rest -= this.wait
      if (this.todayLeft() <= 0) {
        // 오늘 한도를 다 받음: 열지 않고 간격을 새로 잼 (한국 시간 자정이 지난 뒤의 첫 이벤트도 이 간격 뒤)
        this.wait = this.drawGap()
        this.save()
        return 'idle'
      }
      this.openWindow()
    }
    this.left -= rest
    if (this.left <= 0) this.close()
    return this.isOpen ? 'open' : 'idle'
  }

  /** 지금 창이 열려 있나 */
  open(): boolean {
    return this.isOpen
  }

  /** 열린 창이 닫히기까지 남은 보이는 시간 (ms). 닫혀 있으면 0 */
  windowLeft(): number {
    return this.isOpen ? Math.max(0, this.left) : 0
  }

  /** 받기까지 얼마나 왔나, 0~1 (흔들기와 누르기 중 더 많이 온 쪽). 열려 있지 않으면 0. 1이면 claim 할 수 있음 */
  progress(): number {
    if (!this.isOpen) return 0
    return Math.min(1, Math.max(this.hits / S.SHAKE_NEED, this.taps / S.SHAKE_TAP_NEED))
  }

  /** 흔들기 한 번. 열려 있을 때만 셈 (문턱값·0.3초 간격은 감지하는 쪽(13b) 몫) */
  hit(): void {
    if (this.isOpen && this.hits < S.SHAKE_NEED) this.hits++
  }

  /** 누르기 한 번 (흔들기를 못 쓸 때 대신). 열려 있을 때만 셈. 흔들기 횟수와 합치지 않음 */
  tap(): void {
    if (this.isOpen && this.taps < S.SHAKE_TAP_NEED) this.taps++
  }

  /**
   * 받기. 창이 열려 있고 흔들기 SHAKE_NEED번 또는 누르기 SHAKE_TAP_NEED번을 채웠을 때만 보석 수를 돌려주고,
   * 오늘 받은 수에 더한 뒤 창을 닫음. 아니면 0을 돌려주고 아무것도 바꾸지 않음.
   * 보석 수 = min(max(1, floor(rate + 0.5)), todayLeft()). rate 는 서버 클릭 보석 배율(숫자가 아니면 1로 봄).
   * 이 보석을 누구에게 넣을지는 부른 쪽이 정함 (이 클래스는 숫자만 돌려줌).
   */
  claim(rate: number): number {
    this.rollDay()
    if (!this.isOpen || this.progress() < 1) return 0
    const r = Number.isFinite(rate) ? rate : 1
    const gems = Math.min(Math.max(1, Math.floor(r + 0.5)), this.todayLeft())
    if (gems <= 0) return 0
    this.claimed += gems
    this.close()
    return gems
  }

  /** 오늘(한국 시간) 더 받을 수 있는 보석 수. 날짜가 바뀌었으면 다시 SHAKE_DAY_MAX */
  todayLeft(): number {
    this.rollDay()
    return Math.max(0, S.SHAKE_DAY_MAX - this.claimed)
  }

  // ---- 안쪽 ----

  /** SHAKE_GAP_MIN..SHAKE_GAP_MAX 초 사이 무작위 간격 (ms) */
  private drawGap(): number {
    const x = this.rng()
    const r = Number.isFinite(x) ? Math.min(Math.max(x, 0), 0.999999999) : 0.5 // 난수가 NaN 등이면 가운데
    return Math.floor(GAP_MIN_MS + r * (GAP_MAX_MS - GAP_MIN_MS))
  }

  /** 창을 열고, 닫힌 뒤 기다릴 간격을 미리 뽑아 둠 */
  private openWindow(): void {
    this.isOpen = true
    this.left = WINDOW_MS
    this.hits = 0
    this.taps = 0
    this.wait = this.drawGap()
    this.save()
  }

  /** 창을 닫음 (받았거나 시간이 다 됨). 기다릴 간격은 열 때 뽑아 둔 값이 이어서 흐름 */
  private close(): void {
    this.isOpen = false
    this.left = 0
    this.hits = 0
    this.taps = 0
    this.save()
  }

  /** 한국 시간 날짜가 바뀌었으면 오늘 받은 수를 0으로 */
  private rollDay(): void {
    const today = kstDay(this.now())
    if (today !== this.day) {
      this.day = today
      this.claimed = 0
      this.save()
    }
  }

  private load(): void {
    let raw: unknown = null
    try {
      const text = this.store.getItem(SHAKE_STORE_KEY)
      raw = text ? JSON.parse(text) : null
    } catch {
      raw = null
    }
    const o = raw && typeof raw === 'object' && !Array.isArray(raw) ? (raw as Record<string, unknown>) : {}
    const claimed = o.claimed
    if (o.day === this.day && typeof claimed === 'number' && Number.isFinite(claimed)) {
      this.claimed = Math.min(S.SHAKE_DAY_MAX, Math.max(0, Math.floor(claimed)))
    }
    const wait = o.wait
    // 남은 시간은 0 이상 최대 간격 이하일 때만 믿음. 아니면 새로 뽑음
    this.wait =
      typeof wait === 'number' && Number.isFinite(wait) && wait >= 0 && wait <= GAP_MAX_MS ? wait : this.drawGap()
  }

  private save(): void {
    this.lastSavedWait = this.wait
    try {
      this.store.setItem(SHAKE_STORE_KEY, JSON.stringify({ day: this.day, claimed: this.claimed, wait: this.wait }))
    } catch {
      // 저장소가 막혀 있어도(사생활 보호 모드 등) 이벤트는 이 화면이 열려 있는 동안 그대로 돌아감
    }
  }

  /** 남은 시간만 줄었을 때는 SAVE_STEP_MS 이상 달라졌을 때만 저장 */
  private saveIfMoved(): void {
    if (Math.abs(this.lastSavedWait - this.wait) >= SAVE_STEP_MS) this.save()
  }
}
