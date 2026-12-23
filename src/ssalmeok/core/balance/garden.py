"""오락실 '또르르 텃밭'의 숫자 (Qt 없음). 규칙은 core/arcade/garden/, 설계 docs/plans/2026-12-23-또르르-텃밭.md

작물 종류(kind)는 0(블루베리) ~ 10(호박)입니다. 크기는 화면 px(마당 480x400 기준)입니다.
숫자를 바꾸면 scripts/garden_balance.py 로 날마다 규칙의 점수 차이를 다시 봅니다."""

# ----- 작물 -----
CROPS = ("블루베리", "밤", "딸기", "귤", "감", "사과", "배", "참외", "복숭아", "수박", "호박")      # 합치면 다음 것. 호박 둘은 사라짐
RADII = (9, 13, 17, 21, 26, 32, 39, 47, 56, 66, 78)                                         # 판정 반지름
POINTS = tuple(k * (k + 1) // 2 * 10 for k in range(1, len(CROPS) + 1))                     # 그 작물 둘을 합칠 때 점수
DROP_KINDS = 5          # 떨어지는 것은 앞의 다섯 (블루베리 ~ 감)

# ----- 텃밭과 시간 -----
W, H = 260, 330         # 텃밭 안쪽 폭(보통)·높이. 높이 0 이 넘침 선
STEP = 1 / 120          # 규칙·물리 한 스텝의 시간(초). 화면 속도와 상관없이 늘 이 간격
MAX_FRAME = 0.05        # 화면 한 프레임에 보내는 가장 긴 시간(초)
COOLDOWN = 0.6          # 떨어뜨린 뒤 다음을 놓을 수 있을 때까지(초)
GRACE = 1.0             # 떨어뜨린(생긴) 지 이만큼 안 된 작물은 넘침으로 세지 않음(초)
OVER_SECONDS = 2.0      # 한 작물이 넘침 선에 이만큼 이어서 걸치면 끝(초)
CHAIN_SECONDS = 1.0     # 합쳐서 생긴 작물이 이 안에 또 합쳐지면 연쇄(초)
LIMIT_SECONDS = 3600    # 게임 시간 상한(초)

# ----- 서버 점수 확인 -----
DPS_DEFAULT = 2         # 초당 최대 놓기 (core/balance/arcade.py 의 GAME_DEFAULTS 와 같음. COOLDOWN 이면 1.67개까지 나옴)

# ----- 날마다 바뀌는 텃밭 -----
# 순서와 수를 바꾸면 날짜마다의 텃밭이 달라집니다(게시한 뒤에는 바꾸지 않음). 숫자는 바꿔도 됩니다.
# gx: 옆으로 쏠리는 힘(px/초²), weights: 떨어지는 다섯 종류가 나올 비율, width: 텃밭 폭, peg: 박힌 돌 (x, y, 반지름) 또는 None
# (돌은 바닥에 반쯤 묻음. 떠 있으면 큰 작물이 돌과 벽 사이에 쐐기처럼 끼어 작은 작물을 찌그러뜨림)
RULE_IDS = ("plain", "tilt", "slip", "bounce", "chestnut", "narrow", "stone")


def _rule(name, desc, *, gx=0.0, friction=0.4, elasticity=0.1, weights=(1, 1, 1, 1, 1), width=W, peg=None):
    return {"name": name, "desc": desc, "gx": gx, "friction": friction, "elasticity": elasticity, "weights": weights,
            "width": width, "peg": peg}


RULES = {
    "plain": _rule("보통 밭", "평평하고 얌전한 밭이에요."),
    "tilt": _rule("기운 밭", "밭이 기울어서 오른쪽으로 굴러가요.", gx=60.0),
    "slip": _rule("미끄러운 밭", "비가 와서 작물이 잘 미끄러져요.", friction=0.02),
    "bounce": _rule("통통 튀는 밭", "작물이 통통 튀어요.", elasticity=0.4),
    "chestnut": _rule("밤 풍년", "밤이 자주 나와요.", weights=(2, 4, 2, 2, 2)),
    "narrow": _rule("좁은 밭", "밭이 좁은 대신 작은 작물이 자주 나와요.", weights=(2, 2, 2, 1, 1), width=240),
    "stone": _rule("돌멩이 밭", "바닥 가운데에 돌이 박혀 있어요.", peg=(W / 2, H, 30)),
}
