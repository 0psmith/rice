// "흔들어!" 이벤트의 시간표와 구간(3시간) 한도 (순수 규칙, 화면·센서·네트워크 없음).
// 웹 화면을 열면 1~2분 안에 30초짜리 창이 한 번 열리고, 그 뒤로는 3~5분마다 열립니다. 창 안에 3번 흔들거나(또는 5번 누르면)
// 보석 1~2개(서버 클릭 보석 배율을 곱함)를 받습니다. 화면이 숨겨진 시간(다른 앱·화면 꺼짐)은 절반만 기다림으로 셉니다.
// 숫자는 파이썬 core/balance/shake.py 에서 뽑아 낸 값(game-data.json 의 shake)만 씁니다. 여기에 손으로 적지 않습니다.
// 설계: docs/plans/2026-12-05-웹-버전.md 의 "흔들어! 이벤트".
//
// 이 클래스가 하는 일은 '언제 열리고, 받으면 몇 개이고, 이번 구간에 몇 개 남았나' 까지입니다.
// 받은 보석을 누구에게 넣을지(주 기기면 farm.gems, 같이 치는 기기면 우편함)는 화면(13b)이 정합니다.
import { DATA } from './data'

const S = DATA.shake

/** localStorage 와 같은 모양의 저장소 (getItem/setItem 만 씀). 시험에서는 가짜를 넣습니다. */
export interface ShakeStore {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
}

/** 저장 키 하나에 JSON 글자 하나: {"period": "YYYY-MM-DDTHH"(한국 시간, 구간이 시작한 시), "claimed": 그 구간에 받은 보석 수, "wait": 다음 이벤트까지 남은 시간(ms, 보이는 시간 + 숨긴 시간의 절반)} */
export const SHAKE_STORE_KEY = 'ssalmeok.shake.v1'

const FIRST_MIN_MS = S.SHAKE_FIRST_MIN * 1000
const FIRST_MAX_MS = S.SHAKE_FIRST_MAX * 1000
const GAP_MIN_MS = S.SHAKE_GAP_MIN * 1000
const GAP_MAX_MS = S.SHAKE_GAP_MAX * 1000
/** 저장해 둔 남은 시간으로 믿을 수 있는 가장 큰 값 (처음 기다림·간격 중 더 긴 쪽) */
const WAIT_MAX_MS = Math.max(GAP_MAX_MS, FIRST_MAX_MS)
/** away 한 번에 셀 수 있는 가장 긴 숨김 시간 (ms). 이만큼이면 어떤 기다림도 다 채우므로 더 큰 값은 자름 */
const AWAY_MAX_MS = WAIT_MAX_MS / S.SHAKE_AWAY_RATE
const WINDOW_MS = S.SHAKE_WINDOW * 1000
const KST_OFFSET_MS = 9 * 3_600_000
/** 남은 시간을 이만큼(ms) 이상 줄었을 때만 저장소에 다시 씀 (tick 이 자주 불려도 저장은 가끔) */
const SAVE_STEP_MS = 1000
/** tick 한 번에 셀 수 있는 가장 긴 시간 (ms). 절전에서 깨어나거나 타이머가 늦게 불려 큰 값이 와도 창이 보이지도 않고
 * 지나가지 않게 자름 (창은 늘 끝까지 보임) */
export const TICK_MAX_MS = 5000

const PERIOD_MS = S.GEM_PERIOD_HOURS * 3_600_000

/** 벽시계 ms(epoch) -> 보석 한도 구간 'YYYY-MM-DDTHH' (한국 시간, 구간이 시작한 시). 한국 시간 0시부터 GEM_PERIOD_HOURS(3)시간씩
 * 끊은 고정 구간이라 0·3·6…21시에 바뀝니다. 흔들어!와 터치 보석(core/tapGems.ts)이 같이 씁니다 */
export function gemPeriod(epochMs: number): string {
  const start = Math.floor((epochMs + KST_OFFSET_MS) / PERIOD_MS) * PERIOD_MS
  return new Date(start).toISOString().slice(0, 13)
}

/** 지금 구간이 끝나 한도가 다시 차기까지 남은 시간 (ms, 0 초과 구간 길이 이하). 구간이 막 시작했으면 구간 길이 그대로 */
export function gemPeriodLeftMs(epochMs: number): number {
  const t = epochMs + KST_OFFSET_MS
  return PERIOD_MS - (t - Math.floor(t / PERIOD_MS) * PERIOD_MS)
}

export class ShakeSchedule {
  private readonly rng: () => number
  private readonly store: ShakeStore
  private readonly now: () => number

  private period: string
  private claimed = 0
  /** 다음 이벤트까지 남은 시간 (ms, 보이는 시간은 그대로·숨긴 시간은 SHAKE_AWAY_RATE 만큼 줄어듦). 창이 열려 있는 동안에는 닫힌 뒤 기다릴 간격을 미리 뽑아 둔 값 */
  private wait = 0
  private isOpen = false
  /** 열린 창의 남은 시간 (ms) */
  private left = 0
  private hits = 0
  private taps = 0
  private lastSavedWait = 0

  /**
   * @param rng 난수 () => [0, 1). 간격과 보석 수를 뽑을 때만 씀.
   * @param store 저장소. 이번 구간에 받은 수(구간과 함께)와 다음 이벤트까지 남은 시간을 새로 고쳐도 남기려고 씀.
   *   남은 시간을 저장하는 까닭: 저장하지 않으면 새로 고칠 때마다 간격이 처음부터 다시 시작해, 자주 새로 고치는 사람은
   *   영영 이벤트가 안 오거나 (반대로 시작할 때 바로 열면) 새로 고쳐서 이벤트를 뽑아낼 수 있음.
   *   (그래도 처음 열 때는 처음 기다림 SHAKE_FIRST_MIN..MAX 보다 길게 남은 시간을 그만큼으로 줄임: 폰에서 잠깐 들어왔다 나가도
   *   1~2분 안에는 한 번 뜨게. 새로 고쳐서 더 자주 뽑을 수는 있지만 구간 한도가 막음.)
   *   열려 있던 창 자체는 저장하지 않음: 새로 고치면 그 창은 놓친 것으로 치고, 닫힌 뒤 기다릴 간격(미리 뽑아 둔 값)부터 다시 셈.
   * @param now 지금 시각 (epoch ms). 한도 구간을 구할 때만 씀 (이벤트 시간은 tick 으로만 흐름).
   */
  constructor(rng: () => number, store: ShakeStore, now: () => number) {
    this.rng = rng
    this.store = store
    this.now = now
    this.period = gemPeriod(now())
    this.load()
    this.wait = Math.min(this.wait, this.drawFirst()) // 들어오면 1~2분 안에 한 번 (남은 시간이 더 짧으면 그대로)
    this.save()
  }

  /** 화면이 숨겨져 있던 시간 hiddenMs(ms)를 알림 (돌아왔을 때 한 번). 그중 SHAKE_AWAY_RATE(절반)만 기다림에서 뺌.
   * 이 함수는 창을 열지 않음: 열리는 것은 늘 보이는 동안 tick 에서만. 창이 열려 있으면 아무것도 안 바꿈 (열린 창은 남은 시간 그대로).
   * 음수·NaN 은 0 으로 봄. 한 번에 AWAY_MAX_MS 까지만 셈. */
  away(hiddenMs: number): void {
    if (this.isOpen) return
    const ms = Number.isFinite(hiddenMs) && hiddenMs > 0 ? Math.min(hiddenMs, AWAY_MAX_MS) : 0
    if (ms <= 0) return
    this.wait = Math.max(0, this.wait - ms * S.SHAKE_AWAY_RATE)
    this.save()
  }

  /** 보이는 시간 visibleMs(ms)가 흘렀다고 알림. 화면이 숨겨진 시간은 넘기지 않음(그 시간은 away). 부른 뒤 창이 열려 있으면 'open'.
   * 한 번에 TICK_MAX_MS 까지만 셈 (그보다 큰 값은 잘림). */
  tick(visibleMs: number): 'idle' | 'open' {
    this.rollPeriod()
    let rest = Number.isFinite(visibleMs) && visibleMs > 0 ? Math.min(visibleMs, TICK_MAX_MS) : 0
    if (!this.isOpen) {
      if (rest < this.wait) {
        this.wait -= rest
        this.saveIfMoved()
        return 'idle'
      }
      rest -= this.wait
      if (this.periodLeft() <= 0) {
        // 이번 구간 한도를 다 받음: 열지 않고 간격을 새로 잼 (구간이 바뀐 뒤의 첫 이벤트도 이 간격 뒤)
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
   * 이번 구간에 받은 수에 더한 뒤 창을 닫음. 아니면 0을 돌려주고 아무것도 바꾸지 않음.
   * 보석 수 = min(max(1, floor(기본 수 * rate + 0.5)), periodLeft()). 기본 수는 SHAKE_GEMS_MIN..MAX(1~2) 사이 무작위,
   * rate 는 서버 클릭 보석 배율(숫자가 아니면 1로 봄).
   * 이 보석을 누구에게 넣을지는 부른 쪽이 정함 (이 클래스는 숫자만 돌려줌).
   */
  claim(rate: number): number {
    this.rollPeriod()
    if (!this.isOpen || this.progress() < 1) return 0
    const r = Number.isFinite(rate) ? rate : 1
    const gems = Math.min(Math.max(1, Math.floor(this.drawGems() * r + 0.5)), this.periodLeft())
    if (gems <= 0) return 0
    this.claimed += gems
    this.close()
    return gems
  }

  /** 이번 구간(gemPeriod, 3시간)에 더 받을 수 있는 보석 수. 구간이 바뀌었으면 다시 SHAKE_PERIOD_MAX */
  periodLeft(): number {
    this.rollPeriod()
    return Math.max(0, S.SHAKE_PERIOD_MAX - this.claimed)
  }

  /** 이번 구간에 이미 받은 보석 수 (0..SHAKE_PERIOD_MAX). 구간이 바뀌었으면 0 */
  periodClaimed(): number {
    this.rollPeriod()
    return this.claimed
  }

  // ---- 안쪽 ----

  /** 난수 하나를 [0, 1) 로 고름 (NaN 등이면 가운데) */
  private draw(): number {
    const x = this.rng()
    return Number.isFinite(x) ? Math.min(Math.max(x, 0), 0.999999999) : 0.5
  }

  /** SHAKE_GAP_MIN..SHAKE_GAP_MAX 초 사이 무작위 간격 (ms) */
  private drawGap(): number {
    return Math.floor(GAP_MIN_MS + this.draw() * (GAP_MAX_MS - GAP_MIN_MS))
  }

  /** SHAKE_FIRST_MIN..SHAKE_FIRST_MAX 초 사이 무작위 처음 기다림 (ms) */
  private drawFirst(): number {
    return Math.floor(FIRST_MIN_MS + this.draw() * (FIRST_MAX_MS - FIRST_MIN_MS))
  }

  /** SHAKE_GEMS_MIN..SHAKE_GEMS_MAX 사이 무작위 기본 보석 수 (배율을 곱하기 전) */
  private drawGems(): number {
    return S.SHAKE_GEMS_MIN + Math.floor(this.draw() * (S.SHAKE_GEMS_MAX - S.SHAKE_GEMS_MIN + 1))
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

  /** 한도 구간이 바뀌었으면 받은 수를 0으로 */
  private rollPeriod(): void {
    const cur = gemPeriod(this.now())
    if (cur !== this.period) {
      this.period = cur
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
    // 예전 기록({"day": 날짜})은 period 가 없어 받은 수 0부터 (하루 한도였던 때의 수를 3시간 구간에 넘기지 않음)
    if (o.period === this.period && typeof claimed === 'number' && Number.isFinite(claimed)) {
      this.claimed = Math.min(S.SHAKE_PERIOD_MAX, Math.max(0, Math.floor(claimed)))
    }
    const wait = o.wait
    // 남은 시간은 0 이상 WAIT_MAX_MS 이하일 때만 믿음. 아니면 새로 뽑음
    this.wait =
      typeof wait === 'number' && Number.isFinite(wait) && wait >= 0 && wait <= WAIT_MAX_MS ? wait : this.drawGap()
  }

  private save(): void {
    this.lastSavedWait = this.wait
    try {
      this.store.setItem(SHAKE_STORE_KEY, JSON.stringify({ period: this.period, claimed: this.claimed, wait: this.wait }))
    } catch {
      // 저장소가 막혀 있어도(사생활 보호 모드 등) 이벤트는 이 화면이 열려 있는 동안 그대로 돌아감
    }
  }

  /** 남은 시간만 줄었을 때는 SAVE_STEP_MS 이상 달라졌을 때만 저장 */
  private saveIfMoved(): void {
    if (Math.abs(this.lastSavedWait - this.wait) >= SAVE_STEP_MS) this.save()
  }
}
