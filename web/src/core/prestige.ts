// 프레스티지(시즌 초기화 보상) 규칙 (이슈 #191, docs/plans/2026-12-08-프레스티지.md). 파이썬 core/prestige.py 를 그대로 옮긴 것입니다.
// 관리자가 새 시즌을 시작해 성장이 초기화될 때(farm.ts 의 seasonReset) 초기화 직전 레벨에 따라 코인·보석을 받고 회차가 1 오릅니다.
//  - 기준 레벨: 초기화 직전 경험치로 센 레벨(levelOf(exp))을 10 단위로 내림. 10레벨 미만이면 보상 없음.
//  - 코인: 표(PRESTIGE_COINS)의 누적 보상. 보석: 100레벨마다 PRESTIGE_GEMS_PER_100 개.
import { PRESTIGE } from './data'
import { levelOf } from './levels'

const STEP = PRESTIGE.PRESTIGE_STEP
/** 도달 레벨(10 단위) -> 누적 보상 코인 */
const COINS_AT = new Map(PRESTIGE.PRESTIGE_COINS.map(([lv, coins]) => [lv, coins]))

/** 경험치 exp 의 레벨을 10 단위로 내린 기준 레벨 (10레벨 미만이면 0). exp 가 이상하면(숫자가 아님·음수) 0 으로 봅니다 (파이썬 reward_level) */
export function rewardLevel(exp: unknown): number {
  const e = typeof exp === 'number' && Number.isFinite(exp) && exp >= 0 ? exp : 0
  let lv = Math.floor(levelOf(e) / STEP) * STEP
  while (lv && !COINS_AT.has(lv)) lv -= STEP // 표보다 높은 레벨(앞으로 레벨이 늘어난 표)은 표의 마지막 줄로
  return lv
}

/** 경험치 exp 로 초기화할 때 받는 보상: [기준 레벨(10 단위로 내림, 10레벨 미만이면 0), 코인, 보석] (파이썬 prestige_reward) */
export function prestigeReward(exp: unknown): [number, number, number] {
  const lv = rewardLevel(exp)
  if (lv < STEP) return [0, 0, 0]
  return [lv, COINS_AT.get(lv) as number, Math.floor(lv / 100) * PRESTIGE.PRESTIGE_GEMS_PER_100]
}
