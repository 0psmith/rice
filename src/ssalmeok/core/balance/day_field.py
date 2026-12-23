"""쌀먹 - 오락실 '낮의 들판 지키기' 숫자표 (바꿀 수 있는 값). 설계 docs/plans/2026-12-20-낮의-들판-지키기.md

길이는 px, 시간은 초입니다. 자동 플레이(scripts/day_field_balance.py, 봇 devtools/day_field_bot.py)로 맞춘 값이고,
바꾸면 그 스크립트로 끝없는 판 설계의 '밸런스 기준'(단순 봇 3분, good 봇 6~9분·5:00 레벨 13~18·7:00 보스 절반·날마다 점수 ±20% 등)을
다시 잽니다.
점수와 관련된 값(적 처치 점수, 정예·보스 점수, 규칙 배율, 버틴 시간 점수)을 올리면 서버의 점수 확인
(supabase/migrations 의 private.arcade_check_day_field)보다 커질 수 있습니다. 아래 CHECK_* 와 서버를 같이 고칩니다.
맵·규칙·보스의 수나 순서를 바꾸면 날짜마다의 들판이 모두 달라집니다."""

# ── 한 판 (끝없는 판, docs/plans/2026-12-20-낮의-들판-끝없는-판.md) ──
# 0:00~5:00 키우는 구간, 5:00 뒤 한계 구간(1분마다 한계 단계가 오름). 클리어는 없고 쓰러지거나 30분에 끝남.
LIMIT_SECONDS = 1800        # 안전 상한: 30분이면 '해가 졌어요'로 끝남 (점수 그대로)
MID_BOSS_AT = 150           # 2:30 중간 보스
BOSS_AT = 300               # 5:00 오늘의 보스
LIMIT_FROM = 300            # 이때부터 한계 단계 1 (BOSS_AT 과 같음)
LIMIT_BOSS_FROM = 420       # 7:00 부터
LIMIT_BOSS_EVERY = 120      # 2분마다 한계 보스
MAX_ALIVE = 250             # 동시에 살아 있는 적
STEP = 1 / 60               # 규칙이 한 번에 나아가는 시간
MAX_FRAME = 0.05            # 화면이 넘기는 시간의 상한 (느린 컴퓨터에서 한꺼번에 튀지 않게)
CARD_LOCK = 0.4             # 카드가 뜬 뒤 이 시간 동안은 고를 수 없음 (실수로 누르는 것 막기)
VIEW_W, VIEW_H = 480, 400   # 카메라(화면)에 보이는 크기. 적이 나오는 자리와 팝콘이 떨어지는 자리를 정함
SPAWN_RING = (40, 120)      # 적은 카메라 바깥 이만큼(px) 떨어진 고리의 빈자리에서 나옴
SPAWN_STEP = 30             # 아래 표 한 칸의 길이(초). 10칸이 5분
# 칸마다(0~9칸) 초당 나오는 적 수. 처음 3분은 적게(처음 하는 사람이 중간 보스까지 버티게), 3분 뒤 가파르게 늘어 마지막 칸이 한계 구간의 시작값
SPAWN_RATE = (0.45, 0.5, 0.6, 0.7, 0.8, 0.9, 1.6, 2.8, 4.4, 6.5)
SPAWN_FROM = {"aphid": 0, "hopper": 0, "caterpillar": 3, "mouse": 4, "crow": 6, "boar": 8}     # 적마다 처음 나오는 칸
ELITE_EVERY = 30            # 2분부터 이 초마다 정예 하나 (장날은 두 배)
LIMIT_ELITE_EVERY = 20      # 한계 구간에서는 이 초마다
BOSS_EASE_SECONDS = 10.0    # 보스가 나온 뒤 이 시간 동안은
BOSS_EASE = 0.3             # 일반 적이 이 배수만큼만 나옴
# 해충 떼: SURGE_FROM 부터 SURGE_EVERY 마다 (보스가 나오는 때와 SURGE_BOSS_GAP 초 안이면 쉼), 포위와 몰이가 번갈아
SURGE_FROM = 180
SURGE_EVERY = 40
SURGE_BOSS_GAP = 15
SURGE_RING_R = 250          # 포위: 캐릭터 둘레 이 반지름(화면 끝 바로 밖)에 고르게, SURGE_GAP 라디안만큼 틈을 둠
SURGE_RING_N, SURGE_RING_PER_MIN = 18, 10        # 포위 마리 수 = N + 분 x PER_MIN
SURGE_GAP = 0.3
SURGE_RING_KINDS = ("aphid", "hopper")       # 포위는 작은 해충으로 (오늘 많이 나오는 적이면 더 자주)
SURGE_PACK_N, SURGE_PACK_PER_MIN = 8, 6         # 몰이: 지금 나오는 적 중 가장 빠른 것이 한쪽에서 무리로
SURGE_PACK_SPEED = 1.3     # 몰이 무리의 속도 배수 (캐릭터보다 빨라 도망만으로는 못 떼어 냄)
SURGE_PACK_SPREAD = 50      # 몰이 무리가 흩어진 반지름(px)

# ── 캐릭터 ────────────────────────────────────────────────
PLAYER_HP = 150
PLAYER_SPEED = 120          # 초당 px
PLAYER_R = 10               # 몸 반지름 (장애물·적에 닿는 크기)
PICKUP_R = 64               # 줍는 범위
REGEN = 0.3                 # 초당 체력 회복 (맞은 상처가 금방 낫지 않게)
IFRAME = 0.5                # 피해를 받은 뒤 무적
SLOT_MAX = 4                # 무기 4개, 보조 4개까지 (따로 셈)
ITEM_MAX = 5                # 무기·보조의 최고 단계

# ── 경험치 ────────────────────────────────────────────────
XP_BASE, XP_STEP = 3, 10    # 레벨에 필요한 경험치 = XP_BASE + 레벨 x XP_STEP
GEM_VALUES = (1, 5, 25)     # 경험치 보석 세 가지
GEM_MAX = 300               # 바닥에 이보다 많으면 오래된 것을 큰 보석으로 합침
GEM_MERGE = 50              # 합칠 때 한꺼번에 합치는 오래된 보석 수 (프레임마다 하나씩 합치지 않게)
ELITE_GEM = 25              # 정예가 떨어뜨리는 보석 값
BOSS_GEMS = 4               # 보스가 떨어뜨리는 큰 보석(25) 수
FOOD_CHANCE = 0.012         # 적을 잡았을 때 주먹밥이 떨어질 확률 (무더위는 두 배)
MAGNET_CHANCE = 0.003       # 자석(맵의 보석을 모두 끌어옴)이 떨어질 확률

# ── 정예·보스 ─────────────────────────────────────────────
ELITE_FROM = 120            # 2분부터 정예
ELITE_HP = 5                # 정예 체력 배수
ELITE_SIZE = 1.5            # 정예 크기 배수
ELITE_SCORE = 5             # 정예 처치 점수 배수
BOSS_SCORE = 1000           # 이번 판에서 n번째로 잡은 보스는 BOSS_SCORE x n
FINAL_BOSS_HP = 0.5         # 5:00 오늘의 보스와 한계 보스의 체력 배수 (한계 보스는 여기에 LIMIT_BOSS_HP^k)
MID_BOSS_HP = 0.6           # 2:30 중간 보스의 체력 배수 (몸풀기)
MID_BOSS_DMG = 0.4          # 2:30 중간 보스가 주는 모든 피해(몸·내려앉기·깃털)의 배수 (1 이면 처음 하는 사람이 2:40 에 쓰러짐)
MINION_MAX = 30             # 오늘의 보스가 부르는 부하 상한 (살아 있는 부하 수)
ENEMY_HP_PER_MIN = 0.25     # 1분마다 적 체력이 오르는 비율
# 한계 단계 n 마다 곱하는 값 (일반 적·정예·부하만. 보스는 LIMIT_BOSS_HP 만)
LIMIT_SPAWN = 1.2           # 나오는 양 (곧 MAX_ALIVE 에 닿아 체력·피해가 더 셈)
LIMIT_HP = 1.4              # 체력
LIMIT_DMG = 1.4             # 닿으면 주는 피해
LIMIT_SPEED = 0.04          # 속도 (+4%씩, LIMIT_SPEED_MAX 배에서 멈춤)
LIMIT_SPEED_MAX = 1.4
LIMIT_BOSS_HP = 1.4         # k번째 한계 보스의 체력 = 오늘의 보스 체력 x LIMIT_BOSS_HP^k
HOT_WEIGHT = 1.5            # 오늘 많이 나오는 적 2종의 비중 배수
BIG_CHEST_FIVE = 1 / 3      # 큰 상자가 5칸일 확률 (아니면 3칸)

# ── 점수 ──────────────────────────────────────────────────
ALIVE_POINTS = 10           # 버틴 시간 초당
HEAT_PER_MIN = 0.5          # 시간 배율: 일반 적·정예 처치 점수 x (1 + HEAT_PER_MIN x 지난 분)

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
    "shower": {"name": "소나기", "desc": "경험치 보석이 1.2배, 웅덩이에서 적이 느려지고 물뿌리개가 넓어져요.", "mult": 1.0,
               "puddle_slow": 0.5, "spray_range": 1.3, "gem": 1.2},   # 웅덩이 속도·물뿌리개 범위·경험치 배수 (자동 플레이로 다른 날과 맞춤)
    "windy": {"name": "바람 부는 날", "desc": "볍씨가 바람 쪽으로 휘고 줍는 범위가 넓어져요.", "mult": 1.05,
              "wind": 0.15, "pickup": 1.5},                 # 바람 세기(휘는 정도) 0.15 는 시작값
    "market": {"name": "장날", "desc": "정예와 상자가 두 배로 나와요.", "mult": 1.1, "elite": 2.0},
    "heat": {"name": "무더위", "desc": "적이 5% 빠르고 주먹밥이 세 배로 떨어져요.", "mult": 1.1, "speed": 1.05, "food": 3.0},
}

# ── 적 (hp 체력, speed 초당 px, r 반지름 px, points 처치 점수, dmg 닿으면 주는 피해, weight 나올 몫, xp 떨어뜨리는 보석 값) ──
# 설계에는 점수만 있음. 진딧물·메뚜기·들쥐의 피해와 메뚜기·들쥐 속도는 자동 플레이로 낮춤 (처음 3분에 단순 봇이 쓰러지던 까닭).
ENEMIES = {
    "aphid": {"name": "진딧물", "hp": 3, "speed": 50, "r": 8, "points": 1, "dmg": 3.5, "weight": 10, "xp": 1},
    "hopper": {"name": "메뚜기", "hp": 5, "speed": 75, "r": 10, "points": 2, "dmg": 4.5, "weight": 8, "xp": 1},
    "caterpillar": {"name": "송충이", "hp": 20, "speed": 35, "r": 14, "points": 3, "dmg": 9, "weight": 5, "xp": 5},
    "mouse": {"name": "들쥐", "hp": 8, "speed": 95, "r": 11, "points": 2, "dmg": 6, "weight": 6, "xp": 1},
    "crow": {"name": "까마귀", "hp": 10, "speed": 80, "r": 12, "points": 3, "dmg": 9, "weight": 5, "xp": 1},
    "boar": {"name": "멧돼지", "hp": 40, "speed": 55, "r": 18, "points": 5, "dmg": 16, "weight": 3, "xp": 5},
}
COLLIDE_R = 14              # 장애물에 부딪히는 몸 크기의 상한 (큰 적·보스도 폭 2칸 길을 지나게. 그림은 장애물에 조금 겹쳐 보임)
CROW_SPIN = 0.8             # 까마귀가 다가오며 옆으로 도는 몫 (원을 그리며 다가옴)
HOP_SECONDS = 0.45          # 메뚜기가 멈칫하는 시간과 뛰는 시간 (뛸 때는 두 배 빠르기)
BOAR_CHARGE = {"near": 200, "windup": 0.7, "time": 0.8, "speed": 3.5, "rest": 3.0}   # 멧돼지: 이 거리 안이면 땅을 긁고 돌진

# ── 보스 3종 (hp 체력, speed 초당 px, r 반지름 px, dmg 닿으면 주는 피해) ──
# 숫자는 모두 시작값입니다. 9:00 의 오늘의 보스는 체력이 FINAL_BOSS_HP 배이고 부하를 부릅니다.
BOSSES = {
    "crow_king": {"name": "까마귀 대장", "hp": 1500, "speed": 70, "r": 36, "dmg": 15},
    "toad": {"name": "왕두꺼비", "hp": 2000, "speed": 40, "r": 40, "dmg": 20},
    "beetle": {"name": "장수풍뎅이", "hp": 1800, "speed": 50, "r": 38, "dmg": 18},
}
# 까마귀 대장: ring 만큼 떨어져 돌다가 every 초마다 windup 동안 신호 뒤 깃털 n 개를 gap 라디안 간격 부채꼴로 (speed, dmg, life),
# call 초마다 까마귀 calls 마리를 부름
CROW_KING = {"ring": 170, "every": 3.5, "windup": 0.8, "n": 7, "gap": 0.3, "speed": 150, "dmg": 8, "life": 3.0, "call": 9.0, "calls": 4}
# 왕두꺼비: every 초마다 crouch 동안 웅크린 뒤 그때 캐릭터 자리(그림자)로 jump 초 동안 뛰어 내려앉으며 반지름 r 충격파
TOAD = {"every": 4.0, "crouch": 0.6, "jump": 1.0, "r": 100}
# 장수풍뎅이: near 안이면 every 초마다 windup 동안 뿔을 내리고 speed 로 time 초 동안 돌진. 장애물에 박으면 stun 초 기절
BEETLE = {"near": 320, "every": 4.5, "windup": 0.9, "speed": 300, "time": 1.5, "stun": 3.0}
MINION_EVERY = 6.0          # 오늘의 보스가 부하를 부르는 간격(초)
MINION_CALLS = 5            # 한 번에 부르는 부하 수
MINION_KINDS = ("aphid", "hopper")

# ── 규칙에 딸린 것 ────────────────────────────────────────
PUDDLES = 24                # 소나기 날 물웅덩이 수 (자리는 날짜로 정해짐)
PUDDLE_R = 40               # 물웅덩이 반지름

# ── 무기 10종 (자동 공격, 5단계) ────────────────────────────────
# WEAPONS[id][단계 - 1] -> 그 단계의 숫자 dict (단계마다 이미 합친 값이라 규칙이 그대로 읽음).
# 공통: damage 한 번 맞을 때 피해, cooldown 공격 간격(초). 나머지 칸은 무기마다 다름.
# 뒤의 네 종은 docs/plans/2026-12-23-낮의-들판-무기-늘리기.md.
# 설계에는 '단계마다 알 수·관통', '개수·속도' 같은 방향만 있음. 볍씨는 첫 카드가 보조만 나오는 날에도 버티게 자동 플레이로 올림.
WEAPON_IDS = ("seed", "sickle", "can", "popcorn", "bees", "scarecrow", "ducks", "pumpkin", "pepper", "spark")
PASSIVE_IDS = ("rice", "feet", "magnet", "compost", "busy", "wide", "hat", "clover")
# 오늘의 시작 무기: {무기: 시작 단계}. 날짜로 하나씩 돌아감(today.py). 이 무기 하나로 처음 3분을 버티는 것만 넣고,
# 1단계로 모자란 것은 2단계로 시작 (자동 플레이로 정함). 수나 순서를 바꾸면 날짜마다의 시작 무기가 달라짐
START_WEAPONS = {"seed": 1, "sickle": 2, "popcorn": 2, "bees": 1, "scarecrow": 2, "ducks": 2, "pumpkin": 2, "pepper": 1, "spark": 2}
FOOD_ID = "riceball"            # 카드·상자의 마지막 수단 (체력 회복)
FOOD_HEAL = 30
NAMES = {
    "seed": "볍씨 튕기기", "sickle": "회전 낫", "can": "물뿌리개", "popcorn": "팝콘 폭죽", "bees": "꿀벌통", "scarecrow": "허수아비",
    "ducks": "오리 떼", "pumpkin": "호박 굴리기", "pepper": "고춧가루", "spark": "마른번개",
    "rice": "밥심", "feet": "잰걸음", "magnet": "자석 바구니", "compost": "거름", "busy": "부지런함", "wide": "넓은 밭",
    "hat": "밀짚모자", "clover": "네잎클로버",
    FOOD_ID: "주먹밥",
}


def _levels(keys, rows):
    """칸 이름과 단계별 값 줄 -> 단계마다의 dict 5개"""
    return tuple(dict(zip(keys, row)) for row in rows)


WEAPONS = {
    # 볍씨 튕기기: 가장 가까운 적에게 쏨. count 한 번에 쏘는 알 수, pierce 뚫는 적 수, speed 초당 px, range 날아가는 거리 px
    "seed": _levels(("damage", "cooldown", "count", "pierce", "speed", "range"), (
        (5, 0.7, 1, 0, 260, 300),
        (5, 0.66, 2, 0, 260, 300),
        (6, 0.62, 2, 1, 280, 320),
        (6, 0.58, 3, 1, 280, 320),
        (7, 0.54, 4, 2, 300, 340))),
    # 회전 낫: 캐릭터 둘레를 돎. count 낫 수, spin 초당 도는 각도(라디안), radius 도는 반지름 px, hit_gap 같은 적을 다시 베는 간격(초)
    "sickle": _levels(("damage", "cooldown", "count", "spin", "radius", "hit_gap"), (
        (4, 0, 1, 3.0, 60, 0.4),
        (4, 0, 2, 3.0, 60, 0.4),
        (5, 0, 2, 3.6, 66, 0.38),
        (5, 0, 3, 3.6, 72, 0.36),
        (6, 0, 4, 4.2, 80, 0.33))),
    # 물뿌리개: 바라보는 쪽 부채꼴. arc 부채꼴 각도(도), range 길이 px, push 밀어내는 거리 px, time 물줄기가 머무는 시간(초)
    "can": _levels(("damage", "cooldown", "arc", "range", "push", "time"), (
        (2, 1.4, 60, 110, 30, 0.4),
        (3, 1.3, 70, 120, 36, 0.4),
        (3, 1.2, 80, 135, 42, 0.45),
        (4, 1.1, 90, 150, 48, 0.45),
        (5, 1.0, 100, 170, 56, 0.5))),
    # 팝콘 폭죽: 화면 안 무작위 자리에 떨어져 터짐. count 한 번에 떨어지는 수, radius 터지는 반지름 px
    "popcorn": _levels(("damage", "cooldown", "count", "radius"), (
        (6, 2.0, 1, 50),
        (7, 1.9, 2, 52),
        (8, 1.8, 2, 56),
        (9, 1.7, 3, 60),
        (10, 1.6, 4, 66))),
    # 꿀벌통: 꿀벌이 가까운 적을 쫓음. count 한 번에 날리는 벌 수, speed 초당 px, life 날아다니는 시간(초)
    "bees": _levels(("damage", "cooldown", "count", "speed", "life"), (
        (3, 1.6, 1, 200, 3.0),
        (3, 1.5, 2, 200, 3.0),
        (4, 1.4, 2, 220, 3.5),
        (4, 1.3, 3, 220, 3.5),
        (5, 1.2, 4, 240, 4.0))),
    # 허수아비: 근처에 세움. pull 적을 끌어모으는 반지름 px, life 터지기까지(초), radius 터지는 반지름 px
    "scarecrow": _levels(("damage", "cooldown", "pull", "life", "radius"), (
        (11, 6.5, 160, 2.3, 70),
        (14, 6.0, 170, 2.3, 76),
        (15, 5.8, 180, 2.7, 82),
        (17, 5.6, 190, 2.7, 90),
        (21, 5.2, 200, 3.0, 100))),
    # 오리 떼: 화면 옆에서 줄지어 나와 가로지름. count 마리 수, speed 초당 px, radius 치는 반지름 px
    "ducks": _levels(("damage", "cooldown", "count", "speed", "radius"), (
        (6, 6.0, 3, 200, 14),
        (7, 5.6, 4, 210, 14),
        (10, 5.0, 5, 220, 15),
        (13, 4.5, 6, 230, 15),
        (16, 4.0, 7, 240, 16))),
    # 호박 굴리기: 바라보는 쪽으로 굴러 장애물에 튕김. life 구르는 시간(초), hit_gap 같은 적을 다시 치는 간격(초)
    "pumpkin": _levels(("damage", "cooldown", "count", "speed", "life", "radius", "hit_gap"), (
        (7, 2.5, 1, 170, 2.2, 16, 0.4),
        (7, 2.3, 2, 180, 2.4, 16, 0.4),
        (10, 2.1, 2, 185, 2.7, 17, 0.4),
        (12.5, 1.9, 3, 190, 3.0, 18, 0.4),
        (15, 1.7, 3, 200, 3.3, 19, 0.4))),
    # 고춧가루: 지나온 자리에 뿌려 둠. cooldown 뿌리는 간격, life 남는 시간(초), hit_gap 밟은 적이 다시 피해를 받는 간격(초)
    "pepper": _levels(("damage", "cooldown", "radius", "life", "hit_gap"), (
        (2, 0.5, 22, 2.5, 0.5),
        (2.5, 0.5, 24, 3.0, 0.5),
        (3.4, 0.5, 27, 3.5, 0.5),
        (4, 0.5, 28, 3.8, 0.5),
        (4.6, 0.5, 30, 4.2, 0.5))),
    # 마른번개: 가까운 적에 떨어져 옆 적으로 튐. count 맞는 적 수, range 처음 떨어지는 거리 px, jump 튀는 거리 px
    "spark": _levels(("damage", "cooldown", "count", "range", "jump"), (
        (5, 1.8, 3, 200, 80),
        (7, 1.6, 4, 210, 88),
        (11, 1.5, 5, 220, 95),
        (14, 1.3, 6, 230, 102),
        (17, 1.2, 8, 240, 110))),
}

# ── 보조 8종 (5단계) ──────────────────────────────────────────
# PASSIVES[id][단계 - 1] -> 그 단계의 효과 하나. 단계마다 더한 합계입니다 (밥심 +20 이면 5단계는 +100).
# hp 는 더해지는 최대 체력, 나머지는 곱하는 배수 (speed 이동, pickup 줍는 범위, damage 모든 피해, cooldown 공격 간격, area 공격 범위,
# hurt 받는 피해, food 주먹밥 확률, luck 자석 확률). 주먹밥은 후반 회복의 대부분이라 네잎클로버로도 조금만 늘림.
PASSIVES = {
    "rice": _levels(("hp",), [(20 * n,) for n in range(1, ITEM_MAX + 1)]),
    "feet": _levels(("speed",), [(round(1 + 0.08 * n, 2),) for n in range(1, ITEM_MAX + 1)]),
    "magnet": _levels(("pickup",), [(round(1 + 0.25 * n, 2),) for n in range(1, ITEM_MAX + 1)]),
    "compost": _levels(("damage",), [(round(1 + 0.10 * n, 2),) for n in range(1, ITEM_MAX + 1)]),
    "busy": _levels(("cooldown",), [(round(1 - 0.08 * n, 2),) for n in range(1, ITEM_MAX + 1)]),
    "wide": _levels(("area",), [(round(1 + 0.10 * n, 2),) for n in range(1, ITEM_MAX + 1)]),
    "hat": _levels(("hurt",), [(round(1 - 0.08 * n, 2),) for n in range(1, ITEM_MAX + 1)]),
    "clover": _levels(("food", "luck"), [(round(1 + 0.10 * n, 2), round(1 + 0.30 * n, 2)) for n in range(1, ITEM_MAX + 1)]),
}
