"""쌀먹 - 일일 퀘스트·도전과제 숫자표 (설계 docs/plans/2026-12-08-일일-퀘스트와-도전과제.md, 이슈 #160·#161).
목표·보상은 서버 설정(app_config 'quests', 관리 창)이 정하고, 여기 값은 서버 설정이 없거나 이상할 때 쓰는 기본값과 허용 범위입니다.
서버 마이그레이션(supabase/migrations/20261231000000_quests.sql, 고친 것은 20261231000010_quest_stage.sql·20270101000040_quest_items.sql 의
private.quest_default·범위 함수)에 같은 표가 있고,
tests/test_server_rules.py 가 둘이 같은지 확인합니다. 설정 검사는 core/quest.py 의 clean_config 가 맡습니다."""

# 기본 설정 (서버 설정이 없거나 JSON 이 아닐 때). 줄 모양:
#  일일 {"id", "type", "name", "target", "gems"[, "hidden"]}, 도전과제 {"id", "type", "name", "step", "gems"[, "max"][, "hidden"]}
#  만렙 찍은 작물 개수(crop_max, 이슈 #207)는 max 를 적지 않습니다: 앱이 지금 작물 표의 작물 수를 최대 단계로 씁니다
#  (core/quest.py 의 ach_rows. 작물 표가 바뀌어도 저절로 맞음, 서버는 진행도가 작물 수를 넘지 못하므로 따로 막지 않음).
#  도전과제 줄에는 보상 물건 "items" 를 더할 수 있습니다 (이슈 #224, 운영 우편 물건과 같은 모양 [{"kind", "id", "n"}], 종류는 QUEST_ITEM_KINDS).
#  한 단계마다 보석과 물건을 같이 받습니다. 1회성 과제(ONE_TIME_KINDS)는 단계 1·최대 1 이고 도전과제 탭 맨 위에 보입니다.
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
        # 순서 = 도전과제 탭 순서 (1회성 과제는 어차피 맨 위, 이슈 #256). 레벨 달성·작물 레벨업은 받은 기록이 id 를 가리켜 지우지 않고 숨김
        {"id": "keys_reach", "type": "keys_reach", "name": "타자 950,914회 달성", "step": 950914, "gems": 0, "max": 1,
         "items": [{"kind": "animal", "id": "flying_squirrel", "n": 1}]},
        {"id": "animal_screen", "type": "animal_screen", "name": "화면 안 동물 등록해보기", "step": 1, "gems": 5, "max": 1},
        {"id": "animal_taskbar", "type": "animal_taskbar", "name": "작업표시줄 동물 등록해보기", "step": 1, "gems": 5, "max": 1},
        {"id": "friend_first", "type": "friend_first", "name": "처음으로 친구 등록해보기", "step": 1, "gems": 5, "max": 1},
        {"id": "friend_visit", "type": "friend_visit", "name": "친구농장 구경해보기", "step": 1, "gems": 5, "max": 1},
        {"id": "showcase_animal", "type": "showcase_animal", "name": "대표동물 등록해보기", "step": 1, "gems": 5, "max": 1},
        {"id": "showcase_crop", "type": "showcase_crop", "name": "대표작물 등록해보기", "step": 1, "gems": 5, "max": 1},
        {"id": "frame_set", "type": "frame_set", "name": "테두리 적용해보기", "step": 1, "gems": 5, "max": 1},
        {"id": "animals", "type": "animals", "name": "동물 모으기", "step": 10, "gems": 5},
        {"id": "crops", "type": "crops", "name": "작물 모으기", "step": 1, "gems": 10},
        {"id": "backgrounds", "type": "backgrounds", "name": "배경 모으기", "step": 5, "gems": 5},
        {"id": "effects", "type": "effects", "name": "효과 모으기", "step": 5, "gems": 5},
        {"id": "keys", "type": "keys", "name": "타자 치기", "step": 100000, "gems": 30},
        {"id": "auto", "type": "auto", "name": "자동 수확을 구매함", "step": 1, "gems": 20, "max": 1},
        {"id": "basket", "type": "basket", "name": "바구니 확장", "step": 1, "gems": 10},
        {"id": "basket_full", "type": "basket_full", "name": "바구니를 꽉 채워 봤음", "step": 1, "gems": 20, "max": 1},
        {"id": "crop_max", "type": "crop_max", "name": "작물 만렙까지 키우기", "step": 1, "gems": 10},
        {"id": "level", "type": "level", "name": "레벨 달성", "step": 10, "gems": 10, "hidden": True},
        {"id": "crop_levels", "type": "crop_levels", "name": "작물 레벨업", "step": 1, "gems": 2, "hidden": True},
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
    # 1회성 과제 (이슈 #224): 목표 타자 수는 고를 수 있고, 나머지는 한 번 해 보면 끝 (단계 1)
    "keys_reach": (10_000, 100_000_000),
    "showcase_animal": (1, 1),
    "showcase_crop": (1, 1),
    "frame_set": (1, 1),
    "animal_screen": (1, 1),
    "animal_taskbar": (1, 1),
    "friend_first": (1, 1),
    "friend_visit": (1, 1),
}

# 1회성 과제 종류: 최대 단계는 늘 1 (설정에 다른 값을 적어도 1), 도전과제 탭 맨 위에 보임
ONE_TIME_KINDS = ("keys_reach", "showcase_animal", "showcase_crop", "frame_set", "animal_screen", "animal_taskbar",
                  "friend_first", "friend_visit")
# 진행도를 서버 기록으로 세는 종류 (대표 showcase 줄, 친구 friendships, 친구 농장을 본 표시 quest_marks).
# 앱은 quest_state 의 progress 로 받아 보이고, 받을 때도 서버가 다시 셉니다
SERVER_KINDS = ("showcase_animal", "showcase_crop", "frame_set", "friend_first", "friend_visit")
# 도전과제 보상 물건 종류 (운영 우편 물건 중 동물·스킨(배경)·효과·테두리, Game.grant 가 넣음)와 한 줄의 물건 수 한도
QUEST_ITEM_KINDS = ("animal", "skin", "effect", "frame")
QUEST_ITEMS_MAX = 5

# 세트 도전과제 (이슈 #262, 설계 docs/plans/2026-12-17-세트-도전과제.md): 관리자가 정한 아이템을 모으면 한 번 받음.
# 내장 세트는 없고 서버 표 quest_sets 에만 있습니다 (supabase/migrations/20270101000060_collect_sets.sql 과 같은 범위)
SET_NEED_KINDS = ("animal", "skin", "effect", "frame")      # 모을 수 있는 종류
SET_NEED_MAX = 30                                           # 한 세트의 모을 것 수
SETS_MAX = 40                                               # 세트 수 (quest_claim 한 번에 받는 64개 안)
SET_ID_PATTERN = r"set_[1-9][0-9]{0,17}"                    # 서버가 매기는 id

GEMS_RANGE = (0, 1000)          # 한 줄(일일 한 번, 도전과제 한 단계)의 보석
MAX_RANGE = (1, 100_000)        # 도전과제 최대 단계 수 (없으면 끝없음)
NAME_MAX = 20                   # 이름 글자 수 (1자 이상)
LINES_MAX = 12                  # 일일·주간 줄 수 한도
ID_PATTERN = r"[a-z][a-z0-9_]{0,31}"    # 퀘스트·과제 id, 농장 quest.n 의 칸·quest.seen 의 값 모양

# 기능을 켠 때부터 세는(소급하지 않는) 도전과제 종류 (주인 결정 4번). 서버가 그 사람의 첫 조회 때 upto 를 그때 진행도로 채웁니다.
NO_RETRO = ("keys",)

# 농장 'quest' 칸
QUEST_COUNTERS = ("gacha", "harvest", "sell")   # 그날 센 수 n 의 칸 (앱이 세는 것: 뽑은 횟수, 바구니에 담은 수, 판매 동작 수)
# 평생 표시 seen (자동 수확을 가진 적 있음, 바구니를 꽉 채운 적 있음, 화면 안·작업표시줄 동물을 켠 적 있음(이슈 #224))
SEEN_KEYS = ("auto", "basket_full", "animal_screen", "animal_taskbar")
SEEN_MAX = 64                                   # seen 에 남기는 값 수 (넘는 것은 이상한 값)

# [수령]으로 받은 보석을 농장 arcade.claimed 에 적을 때 서버 grant 번호에 더하는 수 (오락실 우편 번호·운영 우편 MAIL_KEY_BASE 10^12 와 겹치지 않게)
QUEST_KEY_BASE = 2 * 10 ** 12
