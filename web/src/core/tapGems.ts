// 터치 보석의 규칙 (순수, 화면·네트워크 없음): 농장 화면 터치(매크로 막기로 '센' 것만)가 무작위로 정한 횟수(50~150번) 쌓일 때마다
// 보석 1개를 받습니다. 하루(한국 시간) 20개까지이고 흔들어!(core/shake.ts, 하루 10개)와 따로 셉니다.
// 숫자는 파이썬 core/balance/shake.py 에서 뽑아 낸 값(game-data.json 의 shake)만 씁니다. 여기에 손으로 적지 않습니다.
// 보석 수는 늘 1개입니다 (서버 클릭 보석 배율을 곱하지 않음). 받은 보석을 누구에게 넣을지(주 기기면 farm.gems, 같이 치는 기기면
// 우편함)는 화면이 흔들어!와 같은 길(ui/shakeBand.ts 의 grantGems)로 정합니다.
//
// 기록은 브라우저(localStorage)에만 둡니다 (흔들기와 같은 방식, 농장 기록에 칸을 넣으면 예전 PC 앱의 clean_farm 이 지움).
// 쌓은 터치 수·정해 둔 횟수도 저장해, 새로 고쳐도 이어서 셉니다 (새로 고칠 때마다 처음부터면 자주 새로 고치는 사람은 영영 못 받음).
import { DATA } from './data'
import { type ShakeStore, kstDay } from './shake'

const S = DATA.shake

/** 저장 키 하나에 JSON 글자 하나: {"day": "YYYY-MM-DD"(한국 시간), "claimed": 그날 받은 보석 수, "taps": 쌓은 터치 수, "need": 이번에 채울 횟수} */
export const TAP_GEM_STORE_KEY = 'ssalmeok.tapgems.v1'

export class TapGems {
  private readonly rng: () => number
  private readonly store: ShakeStore
  private readonly now: () => number

  private day: string
  private claimed = 0
  private taps = 0
  private need = 0

  /**
   * @param rng 난수 () => [0, 1). 채울 횟수를 뽑을 때만 씀.
   * @param store 저장소 (getItem/setItem). 시험에서는 가짜를 넣음.
   * @param now 지금 시각 (epoch ms). 한국 시간 날짜를 구할 때만 씀.
   */
  constructor(rng: () => number, store: ShakeStore, now: () => number) {
    this.rng = rng
    this.store = store
    this.now = now
    this.day = kstDay(now())
    this.load()
    this.save()
  }

  /**
   * 센 터치 n번을 알림 (매크로 막기를 지나 실제로 센 횟수만. 입력을 못 받는 화면에서는 부르지 않음).
   * 채울 횟수를 채울 때마다 보석 1개를 받고 새 횟수를 뽑음. 돌려주는 값은 이번에 받은 보석 수 (보통 0 또는 1).
   * 오늘 한도를 다 받았으면 터치를 쌓지도 않음 (받을 수 없는데 쌓아 두었다가 자정에 한꺼번에 받지 않게).
   */
  add(n: number): number {
    this.rollDay()
    if (!Number.isFinite(n) || n <= 0) return 0
    let left = Math.floor(n)
    let gems = 0
    while (left > 0 && this.todayLeft() > 0) {
      const room = this.need - this.taps
      if (left < room) {
        this.taps += left
        left = 0
        break
      }
      left -= room
      this.taps = 0
      this.need = this.drawNeed()
      this.claimed++
      gems++
    }
    if (this.todayLeft() <= 0) this.taps = 0
    this.save()
    return gems
  }

  /** 오늘(한국 시간) 더 받을 수 있는 보석 수 */
  todayLeft(): number {
    this.rollDay()
    return Math.max(0, S.TAP_GEM_DAY_MAX - this.claimed)
  }

  /** 지금까지 쌓은 터치 수 (시험용) */
  progress(): number {
    return this.taps
  }

  /** 이번 보석까지 채울 횟수 (TAP_GEM_MIN..TAP_GEM_MAX) */
  target(): number {
    return this.need
  }

  // ---- 안쪽 ----

  /** TAP_GEM_MIN..TAP_GEM_MAX 사이 무작위 정수 (양 끝 포함) */
  private drawNeed(): number {
    const x = this.rng()
    const r = Number.isFinite(x) ? Math.min(Math.max(x, 0), 0.999999999) : 0.5 // 난수가 NaN 등이면 가운데
    return S.TAP_GEM_MIN + Math.floor(r * (S.TAP_GEM_MAX - S.TAP_GEM_MIN + 1))
  }

  /** 한국 시간 날짜가 바뀌었으면 오늘 받은 수를 0으로 (쌓은 터치는 그대로) */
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
      const text = this.store.getItem(TAP_GEM_STORE_KEY)
      raw = text ? JSON.parse(text) : null
    } catch {
      raw = null
    }
    const o = raw && typeof raw === 'object' && !Array.isArray(raw) ? (raw as Record<string, unknown>) : {}
    const claimed = o.claimed
    if (o.day === this.day && typeof claimed === 'number' && Number.isFinite(claimed)) {
      this.claimed = Math.min(S.TAP_GEM_DAY_MAX, Math.max(0, Math.floor(claimed)))
    }
    const need = o.need
    const okNeed = typeof need === 'number' && Number.isInteger(need) && need >= S.TAP_GEM_MIN && need <= S.TAP_GEM_MAX
    this.need = okNeed ? need : this.drawNeed()
    const taps = o.taps
    // 쌓은 수는 0 이상 채울 횟수 미만의 정수일 때만 믿음. 이상하면 0부터
    this.taps = okNeed && typeof taps === 'number' && Number.isInteger(taps) && taps >= 0 && taps < this.need ? taps : 0
    if (this.claimed >= S.TAP_GEM_DAY_MAX) this.taps = 0
  }

  private save(): void {
    try {
      this.store.setItem(TAP_GEM_STORE_KEY, JSON.stringify({ day: this.day, claimed: this.claimed, taps: this.taps, need: this.need }))
    } catch {
      // 저장소가 막혀 있어도(사생활 보호 모드 등) 이 화면이 열려 있는 동안은 그대로 돌아감
    }
  }
}

/** 브라우저 localStorage (막혀 있으면 null) */
export function browserStore(): ShakeStore | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}
