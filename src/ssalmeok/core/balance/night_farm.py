"""쌀먹 - 오락실 '밤의 농장 지키기' 숫자표 (바꿀 수 있는 값). 설계 docs/plans/2026-12-17-밤의-농장-지키기.md

길이는 맵 칸, 시간은 초, 각도는 라디안입니다.
점수와 관련된 값(적 점수, 정예·콤보·규칙 배율, 웨이브·새벽 보너스, LAST_WAVE)을 올리면 서버의 점수 확인
(supabase/migrations 의 private.arcade_check_night_farm)보다 커질 수 있습니다. 아래 CHECK_* 와 서버를 같이 고칩니다.
맵·규칙·보스의 수나 순서를 바꾸면 날짜마다의 밤이 모두 달라집니다."""

LAST_WAVE = 20              # 이 웨이브를 끝내면 새벽 (판 끝)
MAX_ALIVE = 20              # 동시에 살아 있는 적
BREAK_SECONDS = 2.2         # 강화를 고른 뒤 다음 웨이브까지
PORTAL_SECONDS = 0.75       # 나올 자리가 보인 뒤 적이 나오기까지
SPAWN_GAP = (0.6, 0.04, 0.2)    # 적이 나오는 간격: 처음 - 웨이브마다 줄어듦, 가장 짧게
SPAWN_NEAR, SPAWN_FAR = 5.0, 11.0   # 적이 나오는 거리

# ── 플레이어 ──────────────────────────────────────────────
PLAYER_HP = 100
PLAYER_SPEED = 4.1
PLAYER_R = 0.25
DASH_SPEED, DASH_SECONDS, DASH_COOLDOWN = 15.0, 0.17, 1.0

# ── 무기 (cd 간격, n 알 수, spread 퍼짐, ammo 처음 탄약, pickup 줍는 탄약, wave 얻는 웨이브) ──
GUNS = (
    {"id": "shotgun", "name": "볍씨 산탄총", "cd": 0.72, "dmg": 11, "n": 9, "spread": 0.105, "ammo": -1, "pickup": 0, "wave": 1},
    {"id": "corn", "name": "옥수수 기관총", "cd": 0.068, "dmg": 9, "n": 1, "spread": 0.035, "ammo": 160, "pickup": 60, "wave": 2},
    {"id": "melon", "name": "수박 대포", "cd": 0.85, "dmg": 150, "n": 0, "spread": 0.0, "ammo": 10, "pickup": 4, "wave": 3},
)
FAR, FAR_MULT = 6.0, 0.7            # 이보다 멀면 총알 피해가 줄어듦
MELON_R, MELON_SPEED = 2.6, 10.5

# ── 적 (hp 체력, sp 속도, r 반지름, size 화면 높이, score 점수, dmg 주는 피해, fly 떠 있는 높이, from 나오기 시작하는 웨이브, w 나올 몫) ──
ENEMIES = {
    "hopper": {"name": "메뚜기", "hp": 30, "sp": 2.7, "r": 0.36, "size": 0.95, "score": 100, "dmg": 9, "fly": 0.0, "from": 1, "w": 10},
    "crow": {"name": "허수아비", "hp": 75, "sp": 1.35, "r": 0.40, "size": 1.35, "score": 200, "dmg": 10, "fly": 0.0, "from": 2, "w": 5},
    "wasp": {"name": "말벌", "hp": 36, "sp": 2.3, "r": 0.34, "size": 0.85, "score": 150, "dmg": 7, "fly": 0.38, "from": 3, "w": 6},
    "bomber": {"name": "폭탄먼지벌레", "hp": 20, "sp": 3.3, "r": 0.32, "size": 0.75, "score": 120, "dmg": 18, "fly": 0.0, "from": 4, "w": 5},
    "boar": {"name": "멧돼지", "hp": 140, "sp": 1.7, "r": 0.46, "size": 1.15, "score": 250, "dmg": 18, "fly": 0.0, "from": 6, "w": 3},
    "mole": {"name": "두더지", "hp": 60, "sp": 3.0, "r": 0.38, "size": 1.0, "score": 200, "dmg": 13, "fly": 0.0, "from": 7, "w": 4},
}
BOMB_R, BOMB_DMG = 2.0, 70          # 폭탄먼지벌레가 터질 때 (둘레의 적에게)
CHARGE_SPEED, CHARGE_SECONDS, CHARGE_WAIT, CHARGE_STUN = 8.5, 1.1, 0.6, 1.6     # 멧돼지 돌진
DIG_OUT = 1.6                       # 두더지가 솟는 거리
FAR_SHOTS = {"crow": 5.2, "wasp": 7.0}      # 던지는 탄 속도

# ── 정예 ──────────────────────────────────────────────────
ELITE_FROM = 4
ELITE_CHANCE, ELITE_WAVE_CHANCE = 0.08, 0.30
ELITE_HP, ELITE_SIZE, ELITE_SCORE = 2.5, 1.4, 3

# ── 보스 ──────────────────────────────────────────────────
BOSSES = {
    "pumpkin": {"name": "호박 대왕", "hp": 1500, "sp": 1.25, "r": 0.85, "size": 2.5, "score": 5000, "dmg": 11, "fly": 0.0},
    "queen": {"name": "여왕 말벌", "hp": 1300, "sp": 2.2, "r": 0.75, "size": 2.2, "score": 5000, "dmg": 10, "fly": 0.35},
    "combine": {"name": "녹슨 콤바인", "hp": 1900, "sp": 1.0, "r": 0.90, "size": 2.3, "score": 5000, "dmg": 26, "fly": 0.0},
}
BOSS_HP = (1.0, 1.5, 2.0, 2.6)      # 5·10·15·20웨이브 보스의 체력 배수
BOSS_ADDS = 30                      # 보스 하나가 부르는 부하 상한
BOSS_HOPPERS = 8                    # 보스 웨이브에 같이 나오는 메뚜기
COMBINE_STUN = 3.0                  # 콤바인이 벽에 박고 멈추는 시간 (이때 피해 두 배)

# ── 웨이브가 갈수록 ───────────────────────────────────────
GROW_FROM = 5
HP_GROW, DMG_GROW = 0.06, 0.04      # 이 웨이브 뒤로 웨이브마다 적 체력·피해가 늘어나는 비율
SPEED_GROW, SPEED_GROW_MAX = 0.02, 0.30
COUNT_BASE, COUNT_STEP = 6, 3       # 적 수 = 6 + 3 x 웨이브

# 웨이브 종류: mult 적 수 배수, gap 나오는 간격 배수
WAVES = {
    "normal": {"name": "해충 떼", "mult": 1.0, "gap": 1.0},
    "swarm": {"name": "물밀듯이", "mult": 1.4, "gap": 0.7},
    "siege": {"name": "포위", "mult": 0.8, "gap": 0.0},
    "elite": {"name": "정예", "mult": 0.6, "gap": 1.2},
    "supply": {"name": "보급", "mult": 0.6, "gap": 1.0},
    "boss": {"name": "보스", "mult": 0.0, "gap": 1.0},
}
SWARM_KINDS = ("hopper", "bomber")
SIEGE_GROUP = 6                     # 포위 웨이브에서 한 번에 나오는 적
SUPPLY_CRATES = 4                   # 보급 웨이브에 놓이는 상자

# ── 점수 ──────────────────────────────────────────────────
COMBO_SECONDS = 3.2
COMBO_STEP, COMBO_MAX = 5, 5        # 5마리마다 배수 +1, 최대 5
WAVE_BONUS = 500                    # x 웨이브
DAWN_BONUS = 20000

# ── 아이템 ────────────────────────────────────────────────
DROP_CHANCE = 0.22
ITEM_SECONDS = 25
HEAL = 20
BARRELS, BARRELS_PER_WAVE, BARRELS_MAX = 5, 2, 7
BARREL = {"hp": 25, "r": 0.32, "size": 0.8, "dmg": 130, "boom": 2.7}

# ── 오늘의 밤 ─────────────────────────────────────────────
MAP_IDS = ("paddy", "orchard", "green", "barn", "snow")
RULES = {
    "calm": {"name": "고요한 달밤", "desc": "떨어지는 아이템이 두 배예요.", "mult": 1.0, "drop": 2.0},
    "barrels": {"name": "폭발통 잔치", "desc": "폭발통이 세 배로 놓이고 웨이브마다 다시 채워져요.", "mult": 1.1, "barrels": 3},
    "rain": {"name": "폭우", "desc": "땅이 미끄러워요. 날아오는 탄은 느려져요.", "mult": 1.05, "slip": 0.28, "shot": 0.75},
    "elites": {"name": "큰 놈들의 밤", "desc": "정예가 세 배로 나와요.", "mult": 1.15, "elite": 3.0},
    "fog": {"name": "짙은 안개", "desc": "일곱 칸 너머가 보이지 않아요.", "mult": 1.2, "fog": 7.0},
    "angry": {"name": "성난 떼", "desc": "적이 20% 빨라요. 콤보는 더 오래 이어져요.", "mult": 1.1, "speed": 1.2, "combo": 0.4},
}

# ── 강화 ──────────────────────────────────────────────────
UPGRADES = {
    "pellets": {"name": "볍씨 한 줌 더", "desc": "산탄총 알 +3", "max": 3},
    "pump": {"name": "빠른 손", "desc": "산탄총 간격 -15%", "max": 3},
    "pierce": {"name": "꿰뚫는 옥수수", "desc": "옥수수가 한 마리를 더 뚫음", "max": 2},
    "bigmelon": {"name": "왕수박", "desc": "수박 폭발 범위 +20%", "max": 3},
    "burn": {"name": "불붙은 볍씨", "desc": "산탄에 맞은 적이 3초 동안 탐", "max": 2},
    "wisp": {"name": "도깨비불", "desc": "잡으면 25% 확률로 가까운 적에게 번개", "max": 3},
    "pouch": {"name": "넉넉한 망태", "desc": "줍는 탄약 +50%", "max": 2},
    "swift": {"name": "잰걸음", "desc": "이동 속도 +10%", "max": 2},
    "bash": {"name": "들이받기", "desc": "대시로 부딪힌 적에게 피해 40", "max": 2},
    "hearty": {"name": "밥심", "desc": "최대 체력 +25, 바로 25 회복", "max": 3},
    "groove": {"name": "흥겨운 가락", "desc": "콤보가 0.8초 더 이어짐", "max": 3},
    "tough": {"name": "농부의 끈기", "desc": "웨이브가 끝날 때 체력 12 회복", "max": 3},
}
OFFERS = 3
BURN_DPS, BURN_SECONDS = 12, 3.0
WISP_CHANCE, WISP_DMG, WISP_R = 0.25, 35, 5.0
BASH_DMG = 40

# ── 서버 점수 확인과 같은 값 (private.arcade_check_night_farm) ──────
CHECK_KILLS_PER_WAVE = 100
CHECK_WAVE_SECONDS = 6
CHECK_KILL_POINTS, CHECK_ELITE_POINTS, CHECK_BOSS_POINTS = 250, 500, 5000
CHECK_RULE_MULT = 1.25
