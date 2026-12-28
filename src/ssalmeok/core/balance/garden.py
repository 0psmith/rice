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

# ----- 두더지 밭·바람 부는 밭 -----
MOLE_EVERY = 10         # 이만큼 놓을 때마다 두더지가 침
MOLE_WARN = 3           # 칠 자리를 이만큼 전에 알림
MOLE_DELAY = 0.5        # 마지막 것을 놓고 칠 때까지(초)
MOLE_WAIT = 1.2         # 마지막 것을 놓고 다음을 놓을 수 있을 때까지(초)
MOLE_CALM = 1.5         # 친 뒤 이만큼은 넘침을 세지 않음(초)
MOLE_REACH = 60         # 친 자리에서 작물 가장자리까지 이 안이면 튐(px)
MOLE_KICK = 400.0       # 바로 위의 작물이 튀는 빠르기(px/초)
MOLE_EDGE = 40          # 칠 자리는 벽에서 이만큼 안쪽(px)
WIND_EVERY = 5          # 이만큼 놓을 때마다 바람이 반대로
WIND_WAIT = 1.0         # 바람이 바뀌기 전 마지막 것을 놓고 다음을 놓을 수 있을 때까지(초). 떨어지는 중에 바람이 뒤집히지 않게

# ----- 서버 점수 확인 -----
DPS_DEFAULT = 2         # 초당 최대 놓기 (core/balance/arcade.py 의 GAME_DEFAULTS 와 같음. COOLDOWN 이면 1.67개까지 나옴)

# ----- 날마다 바뀌는 텃밭 -----
# 순서와 수를 바꾸면 날짜마다의 텃밭이 달라집니다(게시한 뒤에는 바꾸지 않음). 숫자는 바꿔도 됩니다.
# gx: 옆으로 쏠리는 힘(px/초²), weights: 떨어지는 다섯 종류가 나올 비율, width: 텃밭 폭, peg: 박힌 돌 (x, y, 반지름) 또는 None
# (돌은 바닥에 반쯤 묻음. 떠 있으면 큰 작물이 돌과 벽 사이에 쐐기처럼 끼어 작은 작물을 찌그러뜨림)
# mole: 두더지가 침, wind: 번갈아 부는 바람의 힘(px/초²), twin: 두 개씩 떨어짐, valley: 바닥 가운데가 양 끝보다 낮은 깊이(px)
# 폭은 270 까지 (더 넓으면 왼쪽 나무 틀이 화면 밖으로 나감)
RULE_IDS = ("plain", "tilt", "slip", "bounce", "chestnut", "narrow", "stone")
NEW_IDS = ("mole", "wind", "twin", "valley")        # 아직 날짜에 나오지 않음. 디버그 창에서만 고름 (이슈 #317)


def _rule(name, desc, *, gx=0.0, friction=0.4, elasticity=0.1, weights=(1, 1, 1, 1, 1), width=W, peg=None,
          mole=False, wind=0.0, twin=False, valley=0):
    return {"name": name, "desc": desc, "gx": gx, "friction": friction, "elasticity": elasticity, "weights": weights,
            "width": width, "peg": peg, "mole": mole, "wind": wind, "twin": twin, "valley": valley}


RULES = {
    "plain": _rule("보통 밭", "평평하고 얌전한 밭이에요."),
    "tilt": _rule("기운 밭", "밭이 기울어서 오른쪽으로 굴러가요.", gx=60.0),
    "slip": _rule("미끄러운 밭", "비가 와서 작물이 잘 미끄러져요.", friction=0.02),
    "bounce": _rule("통통 튀는 밭", "작물이 통통 튀어요.", elasticity=0.4),
    "chestnut": _rule("밤 풍년", "밤이 자주 나와요.", weights=(2, 4, 2, 2, 2)),
    "narrow": _rule("좁은 밭", "밭이 좁은 대신 작은 작물이 자주 나와요.", weights=(2, 2, 2, 1, 1), width=240),
    "stone": _rule("돌멩이 밭", "바닥 가운데에 돌이 박혀 있어요.", peg=(W / 2, H, 30)),
    "mole": _rule("두더지 밭", "두더지가 바닥을 쿵 쳐서 작물이 튀어 올라요.", mole=True, width=246),
    "wind": _rule("바람 부는 밭", "다섯 번 놓을 때마다 바람 방향이 바뀌어요.", wind=150.0, weights=(5, 5, 5, 4, 4), width=270),
    "twin": _rule("쌍둥이 밭", "작물이 두 개씩 나란히 떨어져요.", twin=True, weights=(2, 2, 2, 1, 1), width=270),
    "valley": _rule("골짜기 밭", "바닥이 파여서 가운데로 모여요.", valley=45, weights=(5, 5, 5, 4, 4), width=270),
}
