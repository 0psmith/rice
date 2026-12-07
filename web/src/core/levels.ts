// 플레이어 레벨표와 레벨 계산 (파이썬 core/balance/levels.py 의 level_of / next_level_info).
// 레벨표 숫자는 파이썬에서 뽑은 game-data.json 에서만 읽습니다 (data.ts).
import { DATA } from './data'

/** LEVELS[n-1] = 레벨 n 이 되는 데 필요한 레벨 경험치 */
export const LEVELS: readonly number[] = DATA.levels

/** 경험치 exp 의 레벨 (1부터). 파이썬 max(1, bisect_right(LEVELS, exp)) 와 같음 (레벨이 1000 개라 반씩 나눠 찾음, NaN 은 1) */
export function levelOf(exp: number): number {
  let lo = 0
  let hi = LEVELS.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (exp >= LEVELS[mid]) lo = mid + 1
    else hi = mid
  }
  return Math.max(1, lo)
}

/** [지금 레벨이 시작한 경험치, 다음 레벨에 필요한 경험치]. 최고 레벨이면 null */
export function nextLevelInfo(exp: number): [number, number] | null {
  const lv = levelOf(exp)
  if (lv >= LEVELS.length) return null
  return [LEVELS[lv - 1], LEVELS[lv]]
}
