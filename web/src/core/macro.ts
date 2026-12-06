// 매크로 막기 (파이썬 core/game.py 의 Game.press 의 나눠 놓기, _take_presses, check_suspect, _trim_secs 를 옮긴 것).
// 숫자는 파이썬에서 뽑은 game-data.json 의 macro 와 game.BATCH_SPREAD_MAX 에서만 읽습니다 (data.ts).
// 이 숫자들은 화면 어디에도 쓰지 않습니다 (기준이 드러나면 그 바로 아래로 맞춘 매크로가 생기므로).
//
// - 키 입력은 최근 1초(움직이는 1초 창)에 PRESS_CAP 번까지만 셉니다.
// - 1초 칸(정수 초)마다 실제 누른 횟수를 적어, FAST_RATE 를 넘은 '빠른 초'가 최근 SUSPECT_WINDOW 초 중 SUSPECT_SECONDS 초
//   이상이면 suspect(매크로 의심)가 켜지고, 켜진 동안은 하나도 세지 않습니다.
// - 빠르지 않은 초가 CLEAR_SECONDS 초 이어지면 풀립니다. 짧게 몰아 치는 것은 자르기만 하고 의심하지 않습니다.
// 시각은 모두 Game 의 mono 눈금(초)입니다. 이 기기의 키 입력 상태라 기록을 바꿔도(Game.replace) 그대로 둡니다.
import { DATA } from './data'

const { PRESS_CAP, FAST_RATE, SUSPECT_WINDOW, SUSPECT_SECONDS, CLEAR_SECONDS } = DATA.macro
const BATCH_SPREAD_MAX = DATA.game.BATCH_SPREAD_MAX

/** 정렬된 시각 목록을 [시각, 그 시각의 개수] 묶음으로 */
function groupTimes(times: readonly number[]): [number, number][] {
  const out: [number, number][] = []
  for (const t of times) {
    const last = out[out.length - 1]
    if (last !== undefined && last[0] === t) last[1] += 1
    else out.push([t, 1])
  }
  return out
}

export class MacroGuard {
  /** 매크로 의심 중 (의심 중에는 키 입력을 세지 않음) */
  suspect = false
  private counted: number[] = [] // 최근 1초 안에 센 키 입력 시각 (PRESS_CAP 제한용)
  private secs: [number, number][] = [] // 최근 SUSPECT_WINDOW 초의 [초(정수), 실제 누른 횟수] (누른 초만)
  private fast = 0 // secs 중 빠른 초(FAST_RATE 초과)의 수
  private inputT = -Infinity // 마지막으로 받은 키 입력 시각 (시각이 거꾸로 가지 않게)

  /** 마지막으로 받은 키 입력 시각 (아직 없으면 -Infinity) */
  get lastInput(): number {
    return this.inputT
  }

  /** 새로 누른 키 n번(n > 0)을 [시각, 개수] 묶음으로 나눕니다. times: 키마다 누른 시각 (n 개일 때만 씀).
   * times 없이 FAST_RATE 보다 많이 한 번에 오면 언제 눌렀는지 모르므로 지난번 입력 뒤부터 now 까지(최대 BATCH_SPREAD_MAX 초)에
   * 고르게 나눠 놓습니다. 사이가 짧으면 그대로 몰아 친 것이 됩니다. */
  groups(n: number, now: number, times: readonly number[] | null): [number, number][] {
    if (times !== null && times.length === n) return groupTimes([...times].sort((a, b) => a - b))
    if (n > FAST_RATE) {
      const lo = Math.max(this.inputT, now - BATCH_SPREAD_MAX)
      const span = Math.max(0.0, now - lo)
      return groupTimes(Array.from({ length: n }, (_, i) => now - span + (span * (i + 1)) / n))
    }
    return [[now, n]]
  }

  /** t 에 실제로 누른 키 k번을 적고, 그중 셀 수 있는 수 (의심 중이면 0, 아니면 최근 1초에 PRESS_CAP 까지).
   * 시각이 거꾸로 오면 마지막 시각으로 봅니다 (실제로 쓴 시각은 lastInput). */
  take(k: number, t: number): number {
    t = Math.max(t, this.inputT)
    this.inputT = t
    const sec = Math.floor(t)
    const secs = this.secs
    const last = secs[secs.length - 1]
    let before: number
    if (last !== undefined && last[0] === sec) {
      before = last[1]
      last[1] += k
    } else {
      before = 0
      secs.push([sec, k])
    }
    if (before <= FAST_RATE && FAST_RATE < before + k) {
      // 이 초가 방금 빠른 초가 됨: 의심을 켜는 것은 이때만
      this.fast += 1
      this.trim(sec)
      if (this.fast >= SUSPECT_SECONDS) this.suspect = true
    }
    if (this.check(t)) return 0
    const cr = this.counted
    let drop = 0
    while (drop < cr.length && t - cr[drop] > 1) drop++
    cr.splice(0, drop)
    const take = Math.max(0, Math.min(k, PRESS_CAP - cr.length))
    for (let i = 0; i < take; i++) cr.push(t)
    return take
  }

  /** 매크로 의심을 풉니다 (키를 누를 때와, 풀리는 것을 보려고 화면 쪽이 자주 부름). 지금 의심 중이면 true.
   * 지난 CLEAR_SECONDS 초와 지금 초가 모두 빠르지 않으면 풀립니다. 지난 기록은 비우지 않아서, 풀린 뒤 곧 다시 빠르게 치면
   * 새 빠른 초 하나로 바로 다시 의심합니다. 쉬는 동안 다시 켜지지는 않습니다. */
  check(now: number): boolean {
    const sec = Math.floor(now)
    this.trim(sec)
    if (this.suspect) {
      let calm = true
      for (let i = this.secs.length - 1; i >= 0; i--) {
        const [s, raw] = this.secs[i]
        if (s < sec - CLEAR_SECONDS) break
        if (raw > FAST_RATE) {
          calm = false
          break
        }
      }
      if (calm) this.suspect = false
    }
    return this.suspect
  }

  /** SUSPECT_WINDOW 초보다 오래된 1초 칸을 버립니다 (빠른 초 수도 같이) */
  private trim(sec: number): void {
    const secs = this.secs
    while (secs.length && secs[0][0] <= sec - SUSPECT_WINDOW) {
      if ((secs.shift() as [number, number])[1] > FAST_RATE) this.fast -= 1
    }
  }
}
