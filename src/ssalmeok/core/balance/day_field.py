"""쌀먹 - 오락실 '낮의 들판 지키기' 숫자표 (바꿀 수 있는 값). 설계 docs/plans/2026-12-20-낮의-들판-지키기.md

길이는 px, 시간은 초입니다. 모두 시작값이고 자동 플레이(scripts/day_field_balance.py)로 맞춥니다.
점수와 관련된 값(적 처치 점수, 정예·보스 점수, 규칙 배율, 버틴 시간·클리어 점수)을 올리면 서버의 점수 확인
(supabase/migrations 의 private.arcade_check_day_field)보다 커질 수 있습니다. 아래 CHECK_* 와 서버를 같이 고칩니다.
맵·규칙·보스의 수나 순서를 바꾸면 날짜마다의 들판이 모두 달라집니다."""

# ── 한 판 ─────────────────────────────────────────────────
FIELD_SECONDS = 600         # 10분을 버티면 클리어
MID_BOSS_AT = 300           # 5:00 중간 보스
BOSS_AT = 540               # 9:00 오늘의 보스
CALM_SECONDS = 120          # 처음 2분은 진딧물·메뚜기만 적게
MAX_ALIVE = 250             # 동시에 살아 있는 적
STEP = 1 / 60               # 규칙이 한 번에 나아가는 시간
MAX_FRAME = 0.05            # 화면이 넘기는 시간의 상한 (느린 컴퓨터에서 한꺼번에 튀지 않게)
CARD_LOCK = 0.4             # 카드가 뜬 뒤 이 시간 동안은 고를 수 없음 (실수로 누르는 것 막기)

# ── 캐릭터 ────────────────────────────────────────────────
PLAYER_HP = 100
PLAYER_SPEED = 120          # 초당 px
PICKUP_R = 48               # 줍는 범위
REGEN = 0.5                 # 초당 체력 회복
IFRAME = 0.5                # 피해를 받은 뒤 무적
SLOT_MAX = 4                # 무기 4개, 보조 4개까지 (따로 셈)
ITEM_MAX = 5                # 무기·보조의 최고 단계

# ── 경험치 ────────────────────────────────────────────────
XP_BASE, XP_STEP = 5, 6     # 레벨에 필요한 경험치 = XP_BASE + 레벨 x XP_STEP
GEM_VALUES = (1, 5, 25)     # 경험치 보석 세 가지
GEM_MAX = 300               # 바닥에 이보다 많으면 오래된 것을 큰 보석으로 합침

# ── 정예·보스 ─────────────────────────────────────────────
ELITE_FROM = 120            # 2분부터 정예
ELITE_HP = 5                # 정예 체력 배수
ELITE_SCORE = 5             # 정예 처치 점수 배수
BOSS_SCORE = 1000
FINAL_BOSS_HP = 2           # 9:00 오늘의 보스의 체력 배수
MINION_MAX = 30             # 오늘의 보스가 부르는 부하 상한
ENEMY_HP_PER_MIN = 0.10     # 1분마다 적 체력이 오르는 비율
HOT_WEIGHT = 1.5            # 오늘 많이 나오는 적 2종의 비중 배수
BIG_CHEST_FIVE = 1 / 3      # 큰 상자가 5칸일 확률 (아니면 3칸)

# ── 점수 ──────────────────────────────────────────────────
ALIVE_POINTS = 10           # 버틴 시간 초당
CLEAR_BONUS = 5000
HP_POINTS = 30              # 클리어 때 남은 체력 1%당

# ── 서버 점수 확인 (앱과 서버가 같은 식. 한쪽만 고치면 안 됨) ──
CHECK_RULE_MULT = 1.2       # 규칙 배율의 가장 큰 값 (모든 규칙 mult 는 이 안)
CHECK_KILL_POINTS = 5       # 처치 점수의 가장 큰 값 (멧돼지)
CHECK_ELITE_EXTRA = 20      # 정예가 더 받는 점수 (5 x 5 - 5)
KPS_DEFAULT = 40            # 초당 최대 처치 (서버 설정 swarm_kps 의 기본값)

# ── 오늘의 들판 ───────────────────────────────────────────
MAP_IDS = ("paddy", "orchard", "greenhouse", "creek", "sunflower")      # 논두렁 과수원 비닐하우스 개울가 해바라기밭
BOSS_IDS = ("crow_king", "toad", "beetle")                              # 까마귀 대장 왕두꺼비 장수풍뎅이
# mult 점수 배율. 나머지 칸은 규칙마다의 세기 (없으면 기본)
RULES = {
    "sunny": {"name": "맑은 날", "desc": "아무 일도 없는 평범한 날이에요.", "mult": 1.0},
    "harvest": {"name": "풍년", "desc": "경험치 보석이 1.5배, 적도 1.2배 많이 나와요.", "mult": 1.05, "gem": 1.5, "spawn": 1.2},
    "shower": {"name": "소나기", "desc": "물웅덩이에 들어간 적이 느려지고 물뿌리개 범위가 넓어져요.", "mult": 1.0,
               "puddle_slow": 0.5, "spray_range": 1.3},     # 웅덩이 속도 배수 0.5 는 시작값 (설계에 숫자 없음)
    "windy": {"name": "바람 부는 날", "desc": "투사체가 바람 쪽으로 휘고 줍는 범위가 넓어져요.", "mult": 1.05,
              "wind": 0.15, "pickup": 1.5},                 # 바람 세기(휘는 정도) 0.15 는 시작값
    "market": {"name": "장날", "desc": "정예와 상자가 두 배로 나와요.", "mult": 1.1, "elite": 2.0},
    "heat": {"name": "무더위", "desc": "적이 10% 빠르고 주먹밥이 두 배로 떨어져요.", "mult": 1.1, "speed": 1.1, "food": 2.0},
}

# ── 적 (hp 체력, speed 초당 px, r 반지름 px, points 처치 점수, dmg 닿으면 주는 피해, weight 나올 몫) ──
# 숫자는 모두 시작값입니다 (설계에는 점수만 있음). 작업 5에서 자동 플레이로 맞춥니다.
ENEMIES = {
    "aphid": {"name": "진딧물", "hp": 3, "speed": 50, "r": 8, "points": 1, "dmg": 4, "weight": 10},
    "hopper": {"name": "메뚜기", "hp": 5, "speed": 90, "r": 10, "points": 2, "dmg": 6, "weight": 8},
    "caterpillar": {"name": "송충이", "hp": 20, "speed": 35, "r": 14, "points": 3, "dmg": 8, "weight": 5},
    "mouse": {"name": "들쥐", "hp": 8, "speed": 105, "r": 11, "points": 2, "dmg": 6, "weight": 6},
    "crow": {"name": "까마귀", "hp": 10, "speed": 80, "r": 12, "points": 3, "dmg": 8, "weight": 5},
    "boar": {"name": "멧돼지", "hp": 40, "speed": 55, "r": 18, "points": 5, "dmg": 14, "weight": 3},
}
