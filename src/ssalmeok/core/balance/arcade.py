"""쌀먹 - 오락실 숫자표 (바꿀 수 있는 값). 서버(관리 창)가 보내는 설정이 이상하면 여기 기본값을 씁니다.
설정 검사와 범위는 core/arcade/__init__.py 의 clean_config 가 맡습니다."""

# 오락실 공통 설정의 기본값 (서버 설정이 없거나 이상할 때).
# 판마다 주던 보석(점수당 보석 gem_score, 하루 상한 daily_cap)은 없앴습니다(이슈 #162, 일일 퀘스트가 대신함).
# 서버 설정에는 그 칸이 예전 앱을 위해 남아 있지만(daily_cap 0) 이 앱은 읽지 않습니다(clean_config 가 뺌).
DEFAULT_CONFIG = {
    "weekly_bonus": 50,     # 주간 1등 보너스 보석 수
    "weekly_bonus_2": 30,   # 주간 2등 보너스
    "weekly_bonus_3": 15,   # 주간 3등 보너스
    "min_seconds": 10,      # 이 시간(초)보다 짧게 한 판은 일일 퀘스트 '오락실' 판 수에 들어가지 않음 (서버가 셈)
}

# 설정 값의 허용 범위 (이 밖이면 기본값): 이름 -> (작은 값, 큰 값)
CONFIG_RANGES = {
    "weekly_bonus": (0, 1000),
    "weekly_bonus_2": (0, 1000),
    "weekly_bonus_3": (0, 1000),
    "min_seconds": (0, 600),
}

# 주간 보상 칸: 1등, 2등, 3등 차례 (서버는 1등 >= 2등 >= 3등만 받음)
BONUS_KEYS = ("weekly_bonus", "weekly_bonus_2", "weekly_bonus_3")

# 게임마다 서버가 정할 수 있는 값의 기본값 (게임 id -> {이름: 값})
GAME_DEFAULTS = {
    "whack": {"max_cps": 8},                            # 초당 클릭 수 한계
    "night_farm": {"max_kps": 8},                       # 초당 처치 수 한계 (그 밖의 숫자는 balance/night_farm.py)
    "day_field": {"swarm_kps": 40},                     # 초당 처치 수 한계 (떼로 몰려오므로 밤의 농장보다 큼. 그 밖의 숫자는 balance/day_field.py)
    "garden": {"max_dps": 2},                           # 초당 놓는 수 한계 (그 밖의 숫자는 balance/garden.py)
    "crate": {"max_bps": 2},                            # 초당 묶는 수 한계 (그 밖의 숫자는 balance/crate.py)
}
# 오락실에서 뺀 게임의 기본값 (core/arcade 의 RETIRED_GAMES)
RETIRED_DEFAULTS = {
    "word_rain": {"max_lps": 10, "stage_words": 15},    # 초당 글자 수 한계, 단계가 오르는 단어 수
}

# 게임 설정 값의 허용 범위: 이름 -> (작은 값, 큰 값)
GAME_RANGES = {
    "max_lps": (1, 30),
    "stage_words": (5, 100),
    "max_cps": (1, 30),
    "max_kps": (1, 30),
    "swarm_kps": (1, 100),
    "max_bps": (1, 5),
    "max_dps": (2, 10),          # 게임이 초당 1.67개까지 놓게 하므로 2보다 작으면 멀쩡한 판이 걸림
}

CLAIMED_KEEP = 50           # 농장 arcade.claimed 에 남기는 받은 보상 번호 수 (최근 것만). 오락실 우편·운영 우편·퀘스트(QUEST_KEY_BASE)가 같이 씀
#                             (20 에서 50 으로 올림, 이슈 #160. 이 수를 모르는 예전 앱은 읽을 때 20 으로 자르지만 이미 서버에 알린 번호라 문제 없음)
MAIL_KEY_BASE = 10 ** 12    # 운영 우편(이슈 #69)을 arcade.claimed 에 적을 때 우편 번호에 더하는 수 (오락실 주간 보상 번호와 겹치지 않게).
#                             새 칸을 만들지 않고 이 목록을 같이 써서 예전 앱·웹도 그대로 남김 (0 이상 정수만 보므로). docs/plans/2026-12-06-운영-우편.md
# 운영 우편 물건(items: [{"kind", "id", "n"}]) 종류. 서버 private.mail_items_ok 와 같은 목록 (Game.grant 가 더함).
# id 가 있는 종류: 동물·스킨·효과·글꼴·테두리(이슈 #222)·작물(콘텐츠 id, 예: rice)·작물 레벨업(작물 id)·작물 부스트(BOOST id)·레벨 부스터(배수 글자, 예: "2").
# id 가 없는 종류('' ): 자동 수확·바구니 확장·화면 안 동물 칸·작업표시줄 동물 칸.
MAIL_ITEM_KINDS = ("animal", "skin", "effect", "font", "crop", "level", "auto", "basket", "boost", "lboost", "slot",
                   "walk_slot", "frame")
MAIL_ITEM_NO_ID = ("auto", "basket", "slot", "walk_slot")
MAIL_ITEM_ONE = ("skin", "effect", "font", "crop", "auto", "frame")      # 한 번만 의미가 있음 (n 은 1)
MAIL_ITEMS_MAX = 20         # 우편 하나의 물건 줄 수
MAIL_ITEM_N_MAX = 100       # 한 줄의 개수
ARCADE_GEMS_MAX = 10000     # 농장 arcade.gems(오늘 번 보석) 읽을 때 상한. 넘으면 이상한 값으로 보고 0
#                             (판 보석은 없앴지만 칸은 예전 앱 호환으로 남겨 정리만 함, 이슈 #162)
