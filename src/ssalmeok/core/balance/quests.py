"""쌀먹 - 일일 퀘스트·도전과제 숫자표 (설계 docs/plans/2026-12-08-일일-퀘스트와-도전과제.md, 이슈 #160·#161).
목표·보상은 서버 설정(app_config 'quests', 관리 창)이 정하고, 여기 값은 서버 설정이 없거나 이상할 때 쓰는 기본값과 허용 범위입니다.
서버 마이그레이션(supabase/migrations/20261231000000_quests.sql, 고친 것은 20261231000010_quest_stage.sql 의 private.quest_default·범위 함수)에 같은 표가 있고,
tests/test_server_rules.py 가 둘이 같은지 확인합니다. 설정 검사는 core/quest.py 의 clean_config 가 맡습니다."""

# 기본 설정 (서버 설정이 없거나 JSON 이 아닐 때). 줄 모양:
#  일일 {"id", "type", "name", "target", "gems"[, "hidden"]}, 도전과제 {"id", "type", "name", "step", "gems"[, "max"][, "hidden"]}
#  만렙 찍은 작물 개수(crop_max, 이슈 #207)는 max 를 적지 않습니다: 앱이 지금 작물 표의 작물 수를 최대 단계로 씁니다
#  (core/quest.py 의 ach_rows. 작물 표가 바뀌어도 저절로 맞음, 서버는 진행도가 작물 수를 넘지 못하므로 따로 막지 않음).
DEFAULT_QUESTS = {
    "v": 1,
    "daily": [
        {"id": "login", "type": "login", "name": "로그인하기", "target": 1, "gems": 1},
        {"id": "gacha", "type": "gacha", "name": "뽑기 1회 하기", "target": 1, "gems": 5},
        {"id": "keys1", "type": "keys", "name": "타자치기 (1)", "target": 10000, "gems": 10},
        {"id": "keys2", "type": "keys", "name": "타자치기 (2)", "target": 20000, "gems": 10},
        {"id": "keys3", "type": "keys", "name": "타자치기 (3)", "target": 30000, "gems": 10},
        {"id": "arcade", "type": "arcade", "name": "오락실 3회 완료", "target": 3, "gems": 30},
        {"id": "harvest", "type": "harvest", "name": "작물 1번 수확하기", "target": 1, "gems": 5},
        {"id": "sell", "type": "sell", "name": "바구니 판매 1회 하기", "target": 1, "gems": 5},
    ],
    "weekly": [],
    "achievements": [
        {"id": "animals", "type": "animals", "name": "동물 모음", "step": 10, "gems": 5},
        {"id": "backgrounds", "type": "backgrounds", "name": "배경 모음", "step": 5, "gems": 5},
        {"id": "effects", "type": "effects", "name": "효과 모음", "step": 5, "gems": 5},
        {"id": "crops", "type": "crops", "name": "작물 모음", "step": 10, "gems": 10},
        {"id": "keys", "type": "keys", "name": "타자치기", "step": 100000, "gems": 30},
        {"id": "level", "type": "level", "name": "레벨 달성", "step": 10, "gems": 10},
        {"id": "auto", "type": "auto", "name": "자동 수확을 구매함", "step": 1, "gems": 20, "max": 1},
        {"id": "basket", "type": "basket", "name": "바구니 확장", "step": 1, "gems": 10},
        {"id": "basket_full", "type": "basket_full", "name": "바구니를 꽉 채워 봤음", "step": 1, "gems": 30, "max": 1},
        {"id": "crop_levels", "type": "crop_levels", "name": "작물 레벨업", "step": 1, "gems": 2},
        {"id": "crop_max", "type": "crop_max", "name": "만렙 찍은 작물 개수", "step": 1, "gems": 10},
    ],
}

# 일일(주간도 같은 규칙) 퀘스트 종류 -> 목표(target) 범위 (작은 값, 큰 값). login 은 1 고정
DAILY_TARGETS = {
    "login": (1, 1),
    "gacha": (1, 100),
    "keys": (1000, 1_000_000),
    "arcade": (1, 20),
    "harvest": (1, 10_000),
    "sell": (1, 100),
}

# 도전과제 종류 -> 단계 간격(step) 범위
ACH_STEPS = {
    "animals": (1, 100),
    "backgrounds": (1, 100),
    "effects": (1, 100),
    "crops": (1, 100),
    "keys": (10_000, 10_000_000),
    "level": (1, 100),
    "auto": (1, 100),
    "basket": (1, 100),
    "basket_full": (1, 100),
    "crop_levels": (1, 100),
    "crop_max": (1, 100),
}

GEMS_RANGE = (0, 1000)          # 한 줄(일일 한 번, 도전과제 한 단계)의 보석
MAX_RANGE = (1, 100_000)        # 도전과제 최대 단계 수 (없으면 끝없음)
NAME_MAX = 20                   # 이름 글자 수 (1자 이상)
LINES_MAX = 12                  # 일일·주간 줄 수 한도
ID_PATTERN = r"[a-z][a-z0-9_]{0,31}"    # 퀘스트·과제 id, 농장 quest.n 의 칸·quest.seen 의 값 모양

# 기능을 켠 때부터 세는(소급하지 않는) 도전과제 종류 (주인 결정 4번). 서버가 그 사람의 첫 조회 때 upto 를 그때 진행도로 채웁니다.
NO_RETRO = ("keys",)

# 농장 'quest' 칸
QUEST_COUNTERS = ("gacha", "harvest", "sell")   # 그날 센 수 n 의 칸 (앱이 세는 것: 뽑은 횟수, 바구니에 담은 수, 판매 동작 수)
SEEN_KEYS = ("auto", "basket_full")             # 평생 표시 seen (자동 수확을 가진 적 있음, 바구니를 꽉 채운 적 있음)
SEEN_MAX = 64                                   # seen 에 남기는 값 수 (넘는 것은 이상한 값)

# [수령]으로 받은 보석을 농장 arcade.claimed 에 적을 때 서버 grant 번호에 더하는 수 (오락실 우편 번호·운영 우편 MAIL_KEY_BASE 10^12 와 겹치지 않게)
QUEST_KEY_BASE = 2 * 10 ** 12
