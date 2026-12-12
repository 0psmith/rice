"""쌀먹 - 바구니 숫자표 (이슈 #31, docs/plans/2026-12-06-바구니.md).
수확한 작물은 코인이 아니라 바구니에 쌓이고, 바구니 창에서 작물마다 한꺼번에 팔 때 코인이 들어옵니다.
칸이 꽉 차면 수확(손·자동)이 멈춥니다 (주인 결정 D1·D2). 칸은 상점 > 기능에서 코인으로 늘립니다 (D5)."""
from ssalmeok.core.balance import level_design as _design

BASKET_START = 100                  # 처음 칸 수 (새 농장, 관리자 전체 초기화)
BASKET_STEP = 100                   # 한 번 늘릴 때 더하는 칸 수
BASKET_MAX = 2000                   # 최대 칸 수
BASKET_CURRENCY = "coin"            # 확장에 드는 재화 (D5: 코인. 전체 초기화 때 칸도 처음으로 돌아감)

# 확장 가격 (코인): BASKET_PRICES[i] 는 (BASKET_START + i x BASKET_STEP)칸에서 다음 칸으로 늘리는 값.
# 레벨디자인 v2 (이슈 #153, xlsx '상점 가격' 시트): 100 -> 200칸 1,800 ... 1900 -> 2000칸 110,000,000 (누적 206,369,300).
# 이미 넓힌 칸은 그대로이고 남은 확장만 새 가격입니다.
BASKET_PRICES = tuple(_design.BASKET_PRICES)
assert len(BASKET_PRICES) == (BASKET_MAX - BASKET_START) // BASKET_STEP

# 바구니 그림 단계 (D8, 이슈 #218에서 자루 3단계 0·50·100%로): 담긴 수 / 칸이 이 값 이상이면 그 그림. 위에서부터 봅니다 (꽉 참은 담긴 수 >= 칸일 때만)
BASKET_STAGES = ((0.5, "half"),)
BASKET_FULL, BASKET_EMPTY = "full", "empty"

BASKET_LEVEL_MAX = 999              # 바구니에 적힌 작물 레벨의 상한 (저장 파일 정리 규칙)
BASKET_SANE_MAX = BASKET_MAX * 10   # 담긴 수 합이 이보다 많으면 망가진 기록으로 보고 내용을 비움
