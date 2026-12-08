"""쌀먹 - 프레스티지(시즌 초기화 보상) 규칙 (이슈 #191, docs/plans/2026-12-08-프레스티지.md). Qt 없음.

관리자가 새 시즌을 시작해 성장이 초기화될 때(core/farm.py 의 season_reset) 초기화 직전 레벨에 따라 코인·보석을 받고 회차가 1 오릅니다.
- 기준 레벨: 초기화 직전 농장 경험치로 센 레벨(level_of(exp))을 10 단위로 내림. 10레벨 미만이면 보상 없음.
- 코인: 표(core/balance/prestige.py 의 PRESTIGE_COINS)의 누적 보상. 보석: 100레벨마다 PRESTIGE_GEMS_PER_100 개.
웹 web/src/core/prestige.ts 의 prestigeReward 도 같은 규칙입니다."""
import math

from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.balance.prestige import PRESTIGE_COINS, PRESTIGE_GEMS_PER_100, PRESTIGE_STEP

COINS_AT = dict(PRESTIGE_COINS)        # 도달 레벨(10 단위) -> 누적 보상 코인


def reward_level(exp):
    """경험치 exp 의 레벨을 10 단위로 내린 기준 레벨 (10레벨 미만이면 0). exp 가 이상하면(숫자가 아님·무한대·음수) 0 으로 봅니다."""
    if isinstance(exp, bool) or not isinstance(exp, (int, float)) or not math.isfinite(exp) or exp < 0:
        exp = 0
    lv = level_of(exp) // PRESTIGE_STEP * PRESTIGE_STEP
    while lv and lv not in COINS_AT:        # 표보다 높은 레벨(앞으로 레벨이 늘어난 표)은 표의 마지막 줄로
        lv -= PRESTIGE_STEP
    return lv


def prestige_reward(exp):
    """경험치 exp 로 초기화할 때 받는 보상: (기준 레벨(10 단위로 내림, 10레벨 미만이면 0), 코인, 보석)"""
    lv = reward_level(exp)
    if lv < PRESTIGE_STEP:
        return 0, 0, 0
    return lv, COINS_AT[lv], lv // 100 * PRESTIGE_GEMS_PER_100
