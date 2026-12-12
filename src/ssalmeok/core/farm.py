"""쌀먹 - 농장 저장 데이터 만들기와 정리 (저장 형식). 예전 저장 파일이 깨지지 않게 항목마다 따로 확인합니다.
농장 데이터에 항목을 추가하면 new_farm() 과 clean_farm_report() 를 같이 고칩니다.

'dev' 표시 (선택 항목, 새 농장에는 없음): 디버그 메뉴로 숫자를 바꾼 농장은 "debug", 저장 파일이 앱 밖에서 바뀐 농장은 "edited".
서버는 이 표시가 있는 기록을 전체 순위에서 뺍니다 (supabase/migrations/20261210000000_tamper_guard.sql).
한 번 붙으면 초기화(new_farm) 전까지 남고, "edited" 가 "debug" 보다 강합니다 (mark_dev). 시즌 초기화(season_reset)에도 남습니다.

'season' (1부터): 이 농장이 어느 시즌의 기록인지. 예전 저장 파일(항목 없음)은 1. 로그인해 동기화할 때 서버의 지금 시즌보다
작으면 성장만 처음으로 돌립니다 (season_reset, 동물·꾸미기·보석은 남김, docs/plans/2026-12-04-관리자-기능.md).
로그인하지 않은 기록은 바뀌지 않습니다.

서버 콘텐츠(core/content.py): 지금 표에 없는 작물·스킨·글꼴·효과(서버에서 받기 전, 다른 버전에서 생김 등)도 기록에서
지우지 않고 그대로 둡니다 (산 것이 사라지지 않게). 작물은 known_crops 로 표에 있는 것만 보이고 자라며,
스킨·글꼴은 고른 것이 표에 없으면 화면만 기본 모양으로 보입니다. 표가 바뀌면 fit_crops 로 작물 레벨을 표에 맞춥니다.

'counts' {"keys": 정수, "clicks": 정수}: 평생 센 키 입력·클릭 횟수 (통계·명예의 전당용, 주인 결정 2026-12-04).
keys 는 매크로 막기를 거친 '센' 키 입력, clicks 는 초당 CLICK_CAP 안에서 센 클릭(보석이 나왔는지와 상관없음)입니다.
시즌 초기화에도 남고(SEASON_KEEP), 기록 초기화(new_farm)에서만 0이 됩니다. 늘 keys >= 총 키 입력 횟수(total)이도록
fit_counts 가 맞춥니다 (이 항목이 생기기 전 기록은 지금 total 부터 시작, 클릭은 0부터).
예전 저장 파일(항목 없음)은 0으로 읽습니다. 이 항목을 모르는 예전 앱은 읽을 때 조용히 빼므로, 예전 앱이 저장하거나
올린 기록에는 이 항목이 없습니다 (알고 있는 빈틈: 그 뒤 새 앱에서 keys 는 total 부터, clicks 는 0부터 다시 셉니다).

'life' {"harvest": {작물 이름: 정수}, "animals": {동물 id: 정수}, "coins": 정수, "gems": 정수}: 평생 누적 기록 (이슈 #152,
도감·마이페이지용). harvest 는 작물별로 바구니에 담은 수(손·자동·같이 치는 기기, Game._store 기준, 꽉 차서 못 담은 것은 셈하지 않음),
animals 는 동물별로 얻은 수(뽑기·우편·디버그, 중복 포함), coins·gems 는 얻은 코인·보석 합(쓴 것은 빼지 않음, Game.earn_coins/earn_gems).
시즌 초기화에도 남고(SEASON_KEEP), 기록 초기화(new_farm)에서만 0이 됩니다. 예전 저장 파일(항목 없음)은 0부터 세고, 동물만은
늘 animals[id] >= 지금 가진 수이도록 fit_life 가 맞춥니다 (이 항목이 생기기 전 기록은 지금 가진 수부터).
표에 없는 작물 이름·동물 id 도 지우지 않습니다. 이 항목을 모르는 예전 앱은 읽을 때 버립니다 (counts 와 같은 알고 있는 빈틈).

'arcade' {"day": 'YYYY-MM-DD'(한국 시간) 또는 "", "gems": 정수, "claimed": [정수, ...], "by_game": {게임 id: 정수}}: 미니게임 오락실의 보석 셈.
day 날짜에 오락실로 번 보석 수(gems)와 이미 받은 주간 보너스 번호(claimed, 최근 CLAIMED_KEEP 개만, 같은 보너스를 두 번 받지 않게).
하루 상한은 게임마다 따로 세므로 by_game {게임 id: 그 게임으로 day 에 번 보석 수}도 있습니다 (날짜가 오늘이 아니면 0으로 봄, 어느 칸이든
gems 를 넘지 않음). by_game 이 없는 기록(예전 저장 파일)은 2.9.0 전에는 단어 소나기뿐이었으므로 gems 전부를
word_rain 으로 번 것으로 읽습니다(min_app_version 2.9.0 이라 이 칸을 모르는 예전 앱이 지우는 일은 없음). 시즌 초기화에도 남습니다(SEASON_KEEP). 예전 저장 파일(항목 없음)은 기본값.

'basket' {"cap": 칸 수, "crops": {작물 이름: {"n": {"레벨": 개수}, "coins": 다 팔면 받는 코인}}}: 바구니 (이슈 #31,
docs/plans/2026-12-06-바구니.md). 수확한 작물은 코인 대신 여기에 쌓이고, 바구니 창에서 작물마다 한꺼번에 팔 때 coins 가 코인이 됩니다.
n 은 수확할 때의 작물 레벨 -> 개수, coins 는 수확할 때 정해진 값(서버 코인 배율 포함)의 합이라 나중에 레벨을 올려도 바뀌지 않습니다.
작물 이름은 farm["crops"][].id 와 같은 저장 키이고, 표에 없는 작물(서버 콘텐츠를 아직 못 받음 등)도 지우지 않습니다(값이 있어 팔 수 있음).
cap 은 BASKET_START 부터 BASKET_STEP 씩 BASKET_MAX 까지 (core/balance/basket.py, 상점에서 코인으로 늘림).
시즌 초기화에서는 코인처럼 내용·칸 모두 처음으로 돌아갑니다 (SEASON_KEEP 에 없음, 주인 결정 D4).
예전 저장 파일(항목 없음)은 빈 바구니. 이 항목을 모르는 예전 앱은 읽을 때 버립니다 (counts·arcade 와 같은 알고 있는 빈틈).

'boosts' {"crop": {"id": 부스트 id, "until": 끝나는 시각}, "level": {"mult": 배수, "until": 끝나는 시각}} (둘 다 선택, 기본 {}):
진행 중인 작물 부스트·레벨 부스터 (이슈 #179). 산 부스트가 껐다 켜기·서버 기록 받기·주 기기 넘기기·같이 치는 기기 맞추기로
사라지지 않게, 기기 사이로도 이어 줍니다. until 은 남은 시간이 아니라 끝나는 벽시계 시각(epoch 초, 정수로 내림)이라 저장할 때마다
값이 바뀌지 않습니다. PC·웹 모두 서버 시각 추정값(net/policy.py 의 server_now, 웹 net/clock.ts)으로 정해, 기기 시계가 달라도
같은 때 끝납니다. 사기·늘리기·이어 켜기 때만 적고, 켜 둔 것이 끝나면 Game 이 뺍니다 (Game.boost_active / lboost_active).
Game 은 만들 때와 replace 때 이 칸에서 남은 시간(until - 지금)만큼 켜고, 배수·시간은 규칙 표로 확인합니다(모르는 id·배수는 켜지 않음,
남은 시간은 그 부스트 시간까지만). 여기서는 모양만 보고(_read_boosts), 이미 끝났거나 이 앱이 모르는 부스트도 지우지 않습니다
(시각을 모르고, 켤 때 지우면 껐다 켠 것만으로 기록이 바뀌어 동기화 충돌이 생김). 시즌 초기화에도 남습니다(SEASON_KEEP, 값을 내고 산
짧은 효과). 예전 저장 파일(항목 없음)은 빈 것. 이 항목을 모르는 예전 앱은 읽을 때 버립니다 (counts·basket 과 같은 알고 있는 빈틈).
'table' (정수): 이 기록이 어느 레벨디자인 표에 맞춰져 있는지 (이슈 #153·#216, docs/plans/2026-12-08-레벨디자인-v2.md·2026-12-12-레벨디자인-v3.md).
새 농장은 TABLE_VERSION(3). v2(2) 기록은 fit_table 이 작물 레벨만 새 표의 만렙(20) 안으로 맞추고 3 을 적습니다 (v2 -> v3 환불은 없음:
v3 게시와 함께 관리자 전체 초기화를 하므로, 주인 결정 2026-12-12).
항목이 없으면(예전 기록, 이 항목을 모르는 예전 앱이 쓴 기록) v1 표 기록이라 fit_table 이 한 번 지금 표로 옮기고 표시를 적습니다:
새 표로 계산한 플레이어 레벨이 새 해금 레벨에 못 미치는 작물(예전 표에도 있던 작물만, 처음부터 주는 작물은 빼고)을 회수하고,
예전 표의 구입가 + 그 작물 레벨까지 올리는 데 쓴 비용을 코인으로 돌려줍니다. 그 밖의 작물·바구니·칸·자동 수확은 그대로.
시즌 초기화(new_farm 의 값)에도 TABLE_VERSION 입니다. 이 항목을 모르는 예전 앱은 읽을 때 버리므로, 그 앱이 다시 올린 기록은
다음에 한 번 더 옮겨집니다 (예전 앱이 예전 값으로 산 작물만 다시 회수·환불되므로 같은 코인이 두 번 들어오지 않음).

'quest' {"day": 'YYYY-MM-DD'(한국 시간) 또는 "", "keys0": 정수, "n": {종류: 정수}, "seen": [이름, ...]}: 일일 퀘스트·도전과제 진행도
(이슈 #160·#161, docs/plans/2026-12-08-일일-퀘스트와-도전과제.md 2.4절). day 날짜에 센 수 n(gacha 뽑은 횟수, harvest 바구니에 담은 수,
sell 판매 동작 수)과 그날 처음 본 counts.keys(keys0, 타자 진행도 = counts.keys - keys0), 평생 표시 seen(auto 자동 수확을 가진 적 있음,
basket_full 바구니를 꽉 채운 적 있음). 날짜가 바뀌면 Game.quest_roll 이 새로 셉니다. 받은 기록은 서버에 있으므로 이 칸이 되돌아가도
다시 받지 못합니다. n 의 칸·seen 의 값은 모르는 것도 이름 모양([a-z][a-z0-9_]{0,31})이면 남깁니다(종류가 늘어도 지우지 않게).
시즌 초기화에도 남고(SEASON_KEEP), 예전 저장 파일(항목 없음)은 빈 기본값(fit_quest 가 지금 농장에서 seen 을 채움).
이 항목을 모르는 예전 앱은 읽을 때 버립니다 (counts 와 같은 알고 있는 빈틈: 잃는 것은 오늘 진행도뿐).

'rent' {"skin": {스킨 id: 끝나는 시각}, "effect": {효과 id: 끝나는 시각}}: 기간제로 가진 스킨·효과 (이슈 #159).
끝나는 시각은 epoch 초(정수로 내림)이고 PC·웹 모두 서버 시각 추정값(Game.wall)으로 적고 비교합니다 (boosts 와 같음).
기간제로 가진 것은 영구 목록(skins / effects)에 넣지 않고 이 칸에만 둡니다: 이 칸을 모르는 예전 앱이 칸을 버려도 기간제가 사라질 뿐
영구로 남지 않게. 기간 중인지(rent_active, owned_looks, look_skin)는 늘 지금 시각으로 보고, 여기서는 모양만 봅니다(_read_rent):
id 는 콘텐츠 id 모양, 끝나는 시각은 boost_until 과 같은 규칙. 이미 끝났거나 표에 없는 id 도 지우지 않습니다(켤 때 지우면 껐다 켠
것만으로 기록이 바뀌어 동기화 충돌이 생김, boosts 와 같은 까닭). 영구로도 가진 id 는 조용히 뺍니다. 고른 스킨(skin)은 영구 목록이나
이 칸에 있으면 그대로 둡니다(끝난 기간제면 화면만 기본 스킨, look_skin). 끝난 것은 그 순간을 본 Game 이 칸에서 빼고 고른 스킨을
기본으로 돌립니다(Game.pop_ended_rent). 시즌 초기화에도 남습니다(SEASON_KEEP, 값을 내고 산 짧은 효과). 예전 저장 파일(항목 없음)은 빈 것.
이 항목을 모르는 예전 앱은 읽을 때 버립니다 (boosts 와 같은 알고 있는 빈틈: 기간제로 산 것이 그 앱에서는 사라짐).

'prestige' {"n": 회차, "last": {"season", "level", "coins", "gems"}}: 프레스티지 (시즌 초기화 보상, 이슈 #191,
docs/plans/2026-12-08-프레스티지.md). n 은 실제로 시즌 초기화를 겪은 횟수(0 ~ PRESTIGE_N_MAX), last 는 마지막 초기화 때의
새 시즌 번호·초기화 직전 레벨·받은 코인·보석(선택, 안내·기록 확인용). season_reset 이 보상을 새 농장에 더하고 n 을 올리고 last 를 적습니다
(core/prestige.py). 시즌 초기화에도 남습니다(SEASON_KEEP). 예전 저장 파일(항목 없음)은 {"n": 0}.
이 항목을 모르는 예전 앱은 읽을 때 버립니다 (시즌 시작이 최소 버전을 올리므로 잃는 것은 시즌 사이에 예전 앱으로 되돌린 경우뿐)."""
import copy
import math
import re

from ssalmeok.core.balance import level_design as _design
from ssalmeok.core.balance.arcade import ARCADE_GEMS_MAX, CLAIMED_KEEP
from ssalmeok.core.balance.basket import BASKET_LEVEL_MAX, BASKET_MAX, BASKET_SANE_MAX, BASKET_START, BASKET_STEP
from ssalmeok.core.balance.cosmetics import DEFAULT_FONT, DEFAULT_SKIN, EFFECT_BY_ID, FONT_BY_ID, RENT_KINDS, SKIN_BY_ID
from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME
from ssalmeok.core.balance.gacha import SLOT_MAX, SLOT_START, WALK_SLOT_MAX, WALK_SLOT_START
from ssalmeok.core.balance.legacy_v1 import LEGACY_BY_NAME, refund_of
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.balance.quests import ID_PATTERN as QUEST_ID_PATTERN, SEEN_MAX
from ssalmeok.core.content import ID_RE
from ssalmeok.core.prestige import prestige_reward


UNKNOWN_CROP_NAME = 40              # 표에 없는 작물 이름을 남기는 최대 길이 (이보다 길면 작물 이름이 아니라고 봄)
DEV_MARKS = ("debug", "edited")     # 농장 'dev' 표시. 뒤에 있을수록 강함 (edited > debug)
COUNT_KEYS = ("keys", "clicks")     # 농장 'counts' 의 칸 (평생 센 키 입력·클릭)
ARCADE_DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")   # 농장 'arcade' 의 day 모양
LEGACY_ARCADE_GAME = "word_rain"  # 2.9.0 전 유일한 게임: by_game 이 없는 예전 기록의 보석은 모두 이 게임으로 번 것
ARCADE_GAME_RE = re.compile(r"[a-z][a-z0-9_]{0,31}")  # 농장 'arcade' by_game 의 게임 id 모양
BASKET_LEVEL_RE = re.compile(r"[1-9]\d{0,2}")         # 농장 'basket' n 의 레벨 열쇠 모양 ("1" ~ "999")
QUEST_NAME_RE = re.compile(QUEST_ID_PATTERN)          # 농장 'quest' n 의 칸·seen 의 값 모양
COUNT_MAX = 10 ** 12                # 'counts' 한 칸의 상한. 넘으면 이상한 값으로 보고 0 (사람이 100년 동안 쉬지 않고 쳐도 1천억 아래)
# 코인 값의 상한 (바구니 작물마다의 coins, 평생 얻은 코인 life.coins). 레벨디자인 v2 에서는 별 50레벨 수확 3.39억 x 바구니 2,000칸이
# 6.8천억이고 서버 코인 배율(최대 10배)까지 곱하면 COUNT_MAX 를 넘으므로 따로 크게 둡니다 (웹의 정수 한계 2^53 ≈ 9천조 안쪽).
COIN_MAX = 10 ** 15
LIFE_MAPS = ("harvest", "animals")  # 농장 'life' 의 {이름: 정수} 칸 (작물별 수확 수, 동물별 얻은 수)
LIFE_SUMS = ("coins", "gems")       # 농장 'life' 의 정수 칸 (얻은 코인·보석 합). 칸마다 상한은 COUNT_MAX
BOOST_KINDS = ("crop", "level")     # 농장 'boosts' 의 칸 (작물 부스트, 레벨 부스터)
BOOST_UNTIL_MAX = 10 ** 11          # 'boosts' 끝나는 시각(epoch 초)의 상한. 넘으면 이상한 값 (서기 5000년 무렵)
BOOST_MULT_MAX = 100                # 'boosts' 레벨 부스터 배수의 상한 (모양 확인용. 켤지는 Game 이 규칙 표로 봄)
RENT_UNTIL_MAX = BOOST_UNTIL_MAX    # 'rent' 끝나는 시각(epoch 초)의 상한 (boosts 와 같음)
RENT_LIST = {"skin": "skins", "effect": "effects"}   # 'rent' 의 종류 -> 영구로 가진 목록 칸
LIFE_SUMS = ("coins", "gems")       # 농장 'life' 의 정수 칸 (얻은 코인·보석 합). 상한은 coins 가 COIN_MAX, gems 가 COUNT_MAX
LIFE_MAX = {"coins": COIN_MAX, "gems": COUNT_MAX}
TABLE_VERSION = 3                   # 농장 'table': 지금 레벨디자인 표의 판 번호 (v3, 이슈 #216). 없거나 더 작으면 fit_table 이 옮김
TABLE_MAX = 10 ** 6                 # 'table' 로 받아 두는 가장 큰 번호 (더 새 판을 쓰는 앱의 기록도 지우지 않게)
PRESTIGE_N_MAX = 10 ** 4            # 'prestige' 회차 n 의 상한 (서버도 0~10,000 정수만 믿음)
PRESTIGE_SEASON_MAX = 10 ** 6       # 'prestige' last.season 의 상한 (모양 확인용)
PRESTIGE_LEVEL_MAX = 10 ** 6        # 'prestige' last.level 의 상한 (모양 확인용: 앞으로 레벨이 늘어도 지우지 않게)
PRESTIGE_LAST_KEYS = ("season", "level", "coins", "gems")   # 'prestige' last 의 칸
# 옮길 때 보는 새 표 (앱에 든 표 그대로: 서버 콘텐츠가 값을 바꿔도 앱·웹·서버 기록이 같은 결과가 나오게)
_TABLE_CROPS = {c["name"]: c for c in _design.CROPS}


def mark_dev(farm, kind):
    """농장에 'dev' 표시(kind: "debug" / "edited")를 남깁니다. 이미 같거나 더 강한 표시가 있으면 그대로 둡니다
    (예: "edited" 를 "debug" 로 낮추지 않음). 표시가 바뀌었으면 True."""
    if kind not in DEV_MARKS:
        raise ValueError(f"모르는 표시: {kind!r}")
    cur = farm.get("dev")
    if cur in DEV_MARKS and DEV_MARKS.index(cur) >= DEV_MARKS.index(kind):
        return False
    farm["dev"] = kind
    return True


def new_crop(name):
    return {"id": name, "level": 1, "stage": 0, "progress": 0.0}


def known_crops(farm):
    """농장 작물 중 지금 표(CROP_BY_NAME)에 있는 것만 (보이고 자라는 작물). 표에 없는 작물은 기록에만 남아 있음"""
    return [st for st in farm["crops"] if st.get("id") in CROP_BY_NAME]


def fit_crops(farm):
    """표가 바뀐 뒤(서버 콘텐츠) 작물 레벨을 표의 최고 레벨 안으로 맞춥니다. 바꾼 게 있으면 True"""
    changed = False
    for st in known_crops(farm):
        top = len(CROP_BY_NAME[st["id"]]["levels"])
        if st["level"] > top:
            st["level"] = top
            changed = True
    return changed


def starter_names():
    return [c["name"] for c in CROPS if c["price"] == 0 and c["unlock"] <= 1]


def new_farm():
    return {"coins": 0, "crops": [new_crop(n) for n in starter_names()], "auto": False,
            "skins": [DEFAULT_SKIN], "skin": DEFAULT_SKIN, "effects": [],
            "fonts": [DEFAULT_FONT], "font": DEFAULT_FONT, "gems": 0, "exp": 0,
            "animals": {}, "animal_slots": SLOT_START, "animal_on": [],
            "walk_slots": WALK_SLOT_START, "walk_on": [], "season": 1, "counts": new_counts(),
            "arcade": new_arcade(), "basket": new_basket(), "life": new_life(), "boosts": new_boosts(), "quest": new_quest(),
            "table": TABLE_VERSION, "rent": new_rent(), "prestige": new_prestige()}


def new_prestige():
    return {"n": 0}


def prestige_n(farm):
    """농장의 프레스티지 회차 (없거나 이상하면 0)"""
    p = farm.get("prestige") if isinstance(farm, dict) else None
    n = p.get("n") if isinstance(p, dict) else None
    return n if isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= PRESTIGE_N_MAX else 0


def new_boosts():
    return {}


def new_rent():
    return {k: {} for k in RENT_KINDS}


def fit_rent(farm):
    """농장 'rent' 가 없거나 모양이 이상하면 빈 것으로 채웁니다 (손으로 만든 농장·예전 기록이 KeyError 를 내지 않게).
    farm 을 그 자리에서 고치고 rent dict 를 돌려줍니다. 안의 값은 clean_farm 이 정리했다고 봅니다."""
    r = farm.get("rent")
    if not isinstance(r, dict):
        r = farm["rent"] = new_rent()
    for k in RENT_KINDS:
        if not isinstance(r.get(k), dict):
            r[k] = {}
    return r


def rent_until(farm, kind, id):
    """기간제 id 의 끝나는 시각 (정수 초) 또는 None (기간제로 산 적이 없음, 모양이 이상함)"""
    r = farm.get("rent") if isinstance(farm, dict) else None
    m = r.get(kind) if isinstance(r, dict) else None
    v = m.get(id) if isinstance(m, dict) and isinstance(id, str) else None
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def rent_active(farm, kind, id, now):
    """기간제 id 가 지금(now, 서버 시각 추정값 epoch 초) 기간 중인지. now 가 None 이면 False (영구만 볼 때)"""
    until = rent_until(farm, kind, id)
    return until is not None and now is not None and until > now


def owned_looks(farm, kind, now=None):
    """가진 스킨·효과 id 목록 (kind: 'skin' / 'effect'): 영구로 가진 것(목록 순서) 뒤에 지금 기간 중인 기간제(칸 순서).
    now 가 None 이면 영구만 (보유 통계는 영구만 셈, 이슈 #159)."""
    out = list(farm.get(RENT_LIST[kind]) or [])
    r = farm.get("rent") if now is not None else None
    for i in (r.get(kind) or {}) if isinstance(r, dict) and isinstance(r.get(kind), dict) else ():
        if i not in out and rent_active(farm, kind, i, now):
            out.append(i)
    return out


def look_skin(farm, now=None):
    """화면에 입힐 스킨 id: 고른 스킨(skin)을 영구로 가졌거나 지금 기간 중이면 그것, 아니면(기간제가 끝남) 기본 스킨"""
    s = farm.get("skin")
    if s in (farm.get("skins") or ()) or rent_active(farm, "skin", s, now):
        return s
    return DEFAULT_SKIN


def fit_boosts(farm):
    """농장 'boosts' 가 없거나 dict 가 아니면 빈 것으로 채웁니다 (손으로 만든 농장·예전 기록이 KeyError 를 내지 않게).
    farm 을 그 자리에서 고치고 boosts dict 를 돌려줍니다. 안의 값은 clean_farm 이 정리했다고 보고, 켤지는 Game 이 다시 확인합니다."""
    b = farm.get("boosts")
    if not isinstance(b, dict):
        b = farm["boosts"] = new_boosts()
    return b


def table_of(farm):
    """농장의 레벨디자인 표 판 번호 (없거나 이상하면 1: 표시가 생기기 전 기록은 v1 표)"""
    v = farm.get("table") if isinstance(farm, dict) else None
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        return 1
    return v


def fit_table(farm):
    """예전 레벨디자인 표 기록을 지금 표(v3)로 한 번 옮깁니다 (이슈 #153·#216). farm 을 그 자리에서 고칩니다.
    v1 표 기록(table 표시 없음, 주인 결정 2026-12-07):
    - 플레이어 레벨은 지금 표로 셉니다 (level_of(exp)).
    - 가진 작물 중 예전 표(legacy_v1)에도 있고 지금 표(앱에 든 표)에도 있는 작물만 봅니다. 지금 표에서 처음부터 주는 작물(가격 0·해금 1)은
      두고, 플레이어 레벨이 새 해금 레벨보다 낮은 작물은 농장에서 빼고(회수), 예전 구입가 + 그 작물 레벨까지 올리는 데 쓴 예전 비용을
      코인으로 돌려줍니다(refund_of). 해금 레벨에 닿은 작물은 레벨·자람 그대로 두고 값만 새 표를 씁니다.
    - 예전 표에 없는 작물(서버 콘텐츠로만 있던 작물 등)은 건드리지 않습니다. 바구니(회수한 작물이 담긴 것 포함)·바구니 칸·자동 수확도 그대로.
    - 환불 코인은 번 코인이 아니라 평생 얻은 코인(life.coins)에 더하지 않습니다.
    v2 표 기록(table 2): 회수·환불 없음 (v3 게시와 함께 관리자 전체 초기화를 함, 주인 결정 2026-12-12).
    v1·v2 모두 남은 작물의 레벨을 지금 표의 만렙(앱에 든 표의 레벨표 길이, v3 은 20) 안으로 내립니다 (v2 는 만렙 50).
    지금 표에 없는 작물은 그대로 둡니다 (기록에만 남는 작물, known_crops).
    끝나면 table 을 TABLE_VERSION 으로 적습니다 (회수한 것이 없어도). 이미 TABLE_VERSION 이상이면 아무것도 하지 않습니다.
    옮겼으면 {"crops": [회수한 작물 이름, 농장 순서], "coins": 환불 코인}, 이미 옮긴 기록이면 None."""
    old = table_of(farm)
    if old >= TABLE_VERSION:
        return None
    exp = farm.get("exp", 0)
    level = level_of(exp if isinstance(exp, (int, float)) and not isinstance(exp, bool) else 0)
    crops = farm.get("crops") if isinstance(farm.get("crops"), list) else []   # 손으로 만든 농장도 오류 없이
    keep, taken, refund = [], [], 0
    for st in crops:
        name = st.get("id") if isinstance(st, dict) else None
        new = _TABLE_CROPS.get(name) if isinstance(name, str) else None
        lv = st.get("level", 1) if new is not None else None
        lv = lv if isinstance(lv, int) and not isinstance(lv, bool) else 1
        if old < 2 and new is not None and name in LEGACY_BY_NAME and not (new["price"] == 0 and new["unlock"] <= 1) \
                and level < new["unlock"]:
            refund += refund_of(name, lv)
            taken.append(name)
            continue
        if new is not None and lv > len(new["levels"]):         # 지금 표의 만렙 안으로 (v2 50 -> v3 20)
            st["level"] = len(new["levels"])
        keep.append(st)
    if taken:
        farm["crops"] = keep
        farm["coins"] = farm.get("coins", 0) + refund
    farm["table"] = TABLE_VERSION
    return {"crops": taken, "coins": refund}


def new_life():
    return {"harvest": {}, "animals": {}, "coins": 0, "gems": 0}


def fit_life(farm):
    """농장 'life' 를 맞춥니다: 없거나 모양이 이상하면 기본값으로 채우고, 동물은 늘 지금 가진 수 이상으로
    (이 항목이 생기기 전 기록은 지금 가진 수부터 셉니다). farm 을 그 자리에서 고치고 life dict 를 돌려줍니다.
    안의 값은 clean_farm 이 이미 정리했다고 보고, 모양만 봅니다 (손으로 만든 농장·예전 기록이 KeyError 를 내지 않게)."""
    life = farm.get("life")
    if not isinstance(life, dict):
        life = farm["life"] = new_life()
    for k in LIFE_MAPS:
        if not isinstance(life.get(k), dict):
            life[k] = {}
    for k in LIFE_SUMS:
        v = life.get(k)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            life[k] = 0
    got = life["animals"]
    owned = farm.get("animals")
    for aid, n in (owned.items() if isinstance(owned, dict) else ()):
        if isinstance(aid, str) and not isinstance(n, bool) and isinstance(n, int) and n > 0:
            have = got.get(aid)
            if isinstance(have, bool) or not isinstance(have, int) or have < n:
                got[aid] = n
    return life


def new_basket():
    return {"cap": BASKET_START, "crops": {}}


def fit_basket(farm):
    """농장 'basket' 이 없거나 모양이 이상하면 기본값으로 채웁니다 (손으로 만든 농장·예전 기록이 KeyError 를 내지 않게).
    farm 을 그 자리에서 고치고 basket dict 를 돌려줍니다. 안의 값은 clean_farm 이 이미 정리했다고 보고 건드리지 않습니다."""
    b = farm.get("basket")
    if not isinstance(b, dict):
        b = farm["basket"] = new_basket()
    if isinstance(b.get("cap"), bool) or not isinstance(b.get("cap"), int):
        b["cap"] = BASKET_START
    if not isinstance(b.get("crops"), dict):
        b["crops"] = {}
    return b


def new_arcade():
    return {"day": "", "gems": 0, "claimed": [], "by_game": {}}


def fit_arcade(farm):
    """농장 'arcade' 가 없거나 dict 가 아니면 기본값으로 채웁니다 (손으로 만든 농장·예전 기록이 KeyError 를 내지 않게).
    farm 을 그 자리에서 고치고 arcade dict 를 돌려줍니다. 안의 값은 clean_farm 이 이미 정리했다고 보고 건드리지 않습니다."""
    a = farm.get("arcade")
    if not isinstance(a, dict):
        a = farm["arcade"] = new_arcade()
    for k, v in new_arcade().items():
        a.setdefault(k, v)
    return a


def new_quest():
    return {"day": "", "keys0": 0, "n": {}, "seen": []}


def fit_quest(farm):
    """농장 'quest' 를 맞춥니다: 없거나 모양이 이상하면 기본값으로 채우고, 평생 표시(seen)를 지금 농장에서 채웁니다
    (자동 수확이 켜져 있으면 'auto', 바구니가 꽉 차 있으면 'basket_full': 기능이 생기기 전 기록도 바로 받을 수 있게).
    keys0 가 counts.keys 보다 크면(초기화·예전 기록 불러오기) counts.keys 로 내립니다(타자 진행도가 음수가 되지 않게).
    farm 을 그 자리에서 고치고 quest dict 를 돌려줍니다. 안의 값은 clean_farm 이 이미 정리했다고 보고 모양만 봅니다."""
    q = farm.get("quest")
    if not isinstance(q, dict):
        q = farm["quest"] = new_quest()
    if not isinstance(q.get("day"), str):
        q["day"] = ""
    if isinstance(q.get("keys0"), bool) or not isinstance(q.get("keys0"), int) or q["keys0"] < 0:
        q["keys0"] = 0
    if not isinstance(q.get("n"), dict):
        q["n"] = {}
    if not isinstance(q.get("seen"), list):
        q["seen"] = []
    seen = q["seen"]
    if farm.get("auto") is True and "auto" not in seen:
        seen.append("auto")
    b = farm.get("basket")
    if isinstance(b, dict) and isinstance(b.get("crops"), dict) and isinstance(b.get("cap"), int) and "basket_full" not in seen:
        used = sum(sum(e["n"].values()) for e in b["crops"].values() if isinstance(e, dict) and isinstance(e.get("n"), dict))
        if used >= b["cap"]:
            seen.append("basket_full")
    c = farm.get("counts")
    keys = c.get("keys") if isinstance(c, dict) else None
    if isinstance(keys, int) and not isinstance(keys, bool) and q["keys0"] > keys:
        q["keys0"] = keys
    return q


def new_counts():
    return dict.fromkeys(COUNT_KEYS, 0)


def fit_counts(farm, total):
    """농장 'counts' 를 맞춥니다: 없거나 모양이 이상하면 0으로 만들고, keys 는 총 키 입력 횟수(total) 이상으로.
    (이 항목이 생기기 전 기록은 지금 total 부터 시작합니다.) farm 을 그 자리에서 고치고 counts dict 를 돌려줍니다."""
    c = farm.get("counts")
    if not isinstance(c, dict):
        c = farm["counts"] = new_counts()
    for k in COUNT_KEYS:
        v = c.get(k)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            c[k] = 0
    try:
        t = max(0, int(total))
    except (TypeError, ValueError, OverflowError):
        t = 0
    c["keys"] = max(c["keys"], t)
    return c


# 시즌 초기화(성장만)에서 남기는 항목. 나머지(coins, crops, auto, exp, basket)는 new_farm() 의 값으로 돌아가고 season 은 새 번호.
# 총 키 입력 횟수(Game.total, 농장 밖)는 0. 평생 횟수(counts)·평생 누적(life)·진행 중인 부스트(boosts, 값을 내고 산 짧은 효과)는 남깁니다.
# 퀘스트 진행도(quest)도 남깁니다 (seen 은 평생 표시, 일일 카운터는 날짜로만 바뀜). 기간제 스킨·효과(rent)도 스킨·효과처럼 남깁니다.
# 프레스티지(prestige)는 남긴 뒤 season_reset 이 회차를 올리고 보상을 적습니다.
SEASON_KEEP = ("skins", "skin", "effects", "fonts", "font", "gems",
               "animals", "animal_slots", "animal_on", "walk_slots", "walk_on", "dev", "counts", "arcade", "life", "boosts",
               "quest", "rent", "prestige")


def season_of(farm):
    """농장의 시즌 번호 (없거나 이상하면 1)"""
    v = farm.get("season", 1) if isinstance(farm, dict) else 1
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        return 1
    return v


def season_reset(farm, season, reward=True):
    """새 시즌 season 의 농장 (새 dict, farm 은 그대로): 성장(코인·작물·자동 수확·경험치·바구니 내용과 칸)만 처음으로 돌리고
    동물·동물 칸·켜 둔 동물·스킨·글꼴·효과·보석·'dev' 표시·평생 횟수(counts)·오락실 보석 셈(arcade)·평생 누적(life)·
    진행 중인 부스트(boosts)와 퀘스트 진행도(quest)는 남깁니다. 총 횟수는 부른 쪽이 0으로 합니다.
    reward 면 프레스티지(이슈 #191): 초기화 직전 경험치(farm 의 exp)로 센 보상(core/prestige.py)을 새 농장의 코인·보석과 평생 누적
    (life.coins·life.gems, 상한까지)에 더하고, 회차(prestige.n)를 1 올리고 last 에 {새 시즌, 초기화 직전 레벨, 코인, 보석}을 적습니다.
    보상이 0 이어도(10레벨 미만) 회차는 오릅니다. reward=False 는 '초기화해도 잃는 것이 없는지' 비교할 때만 씁니다 (net/sync.py)."""
    out = new_farm()
    for k in SEASON_KEEP:
        if k in farm:
            out[k] = copy.deepcopy(farm[k])
    out["season"] = max(1, int(season))
    if reward:
        exp = farm.get("exp", 0)
        exp = exp if isinstance(exp, (int, float)) and not isinstance(exp, bool) and math.isfinite(exp) and exp >= 0 else 0
        _, coins, gems = prestige_reward(exp)
        out["coins"] = min(COIN_MAX, out["coins"] + coins)
        gem_now = out.get("gems")
        out["gems"] = (gem_now if isinstance(gem_now, int) and not isinstance(gem_now, bool) and gem_now > 0 else 0) + gems
        life = out.get("life")
        if not isinstance(life, dict):
            life = out["life"] = new_life()
        for k, add in (("coins", coins), ("gems", gems)):      # 평생 얻은 코인·보석 (다른 칸은 그대로: 맞추는 것은 Game 의 fit_life)
            v = life.get(k)
            v = v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
            life[k] = min(LIFE_MAX[k], v + add)
        out["prestige"] = {"n": min(PRESTIGE_N_MAX, prestige_n(farm) + 1),
                           "last": {"season": out["season"], "level": level_of(exp), "coins": coins, "gems": gems}}
    return out


def read_count(v, default, problems, name):
    """0 이상의 정수 하나를 읽습니다. 숫자가 아니거나(NaN·무한대 포함) 음수면 default 를 쓰고 problems 에 이름을 적습니다."""
    try:
        n = int(v)
    except (TypeError, ValueError, OverflowError):
        n = -1
    if n < 0:
        problems.append(name)
        return default
    return n


def _read_float(v, default, problems, name):
    """0 이상의 유한한 실수 하나 (아니면 default, problems 에 이름)"""
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        x = -1.0
    if not math.isfinite(x) or x < 0:
        problems.append(name)
        return default
    return x


def _read_list(d, key, problems):
    """목록 항목. 없으면 빈 목록, 목록이 아니면(null 등) 빈 목록으로 하고 problems 에 이름을 적습니다."""
    v = d.get(key, [])
    if isinstance(v, list):
        return v
    problems.append(key)
    return []


def _read_ids(d, key, known, first, problems):
    """id 목록 (스킨·글꼴·효과): first(기본으로 가진 것)로 시작해 한 번씩. 글자가 아닌 항목은 problems 에.
    표에 없는 id 도 콘텐츠 id 모양(영문 소문자·숫자·밑줄)이면 남깁니다 (서버 콘텐츠를 아직 받지 않았어도 산 것이 사라지지 않게).
    그 모양도 아니면 조용히 뺍니다."""
    out = list(first)
    for i, v in enumerate(_read_list(d, key, problems)):
        if not isinstance(v, str):
            problems.append(f"{key}[{i}]")
        elif (v in known or ID_RE.match(v)) and v not in out:
            out.append(v)
    return out


def _read_crops(d, problems):
    """작물 목록. 이상한 작물 하나는 그 작물만 빼고, 빠진 기본 작물은 뒤에 채웁니다.
    표에 없는 작물(서버 작물을 아직 받지 않음, 숨김 등)도 지우지 않고 그대로 남깁니다 (레벨은 표가 없어 위를 자르지 않음)."""
    crops, seen = [], set()
    for i, st in enumerate(_read_list(d, "crops", problems)):
        if not isinstance(st, dict):
            problems.append(f"crops[{i}]")
            continue
        name = st.get("id")
        if not isinstance(name, str) or not name.strip() or len(name) > UNKNOWN_CROP_NAME or name in seen:
            continue
        seen.add(name)
        top = len(CROP_BY_NAME[name]["levels"]) if name in CROP_BY_NAME else 10 ** 9
        stage = min(3, read_count(st.get("stage", 0), 0, problems, f"crops[{i}].stage"))
        progress = _read_float(st.get("progress", 0), 0.0, problems, f"crops[{i}].progress")
        crops.append({"id": name,
                      "level": max(1, min(top, read_count(st.get("level", 1), 1, problems, f"crops[{i}].level"))),
                      "stage": stage,
                      "progress": 0.0 if stage >= 3 else progress})
    for name in starter_names():
        if name not in seen:
            crops.append(new_crop(name))
    return crops


def _read_animals(d, problems):
    """가진 동물 {id: 마릿수}. 목록에서 빠진 id도 기록은 지우지 않음. 마릿수가 이상한 동물만 뺌."""
    raw = d.get("animals", {})
    if not isinstance(raw, dict):
        problems.append("animals")
        return {}
    animals = {}
    for k, v in raw.items():
        n = read_count(v, 0, problems, f"animals.{k}")
        if isinstance(k, str) and n >= 1:
            animals[k] = n
    return animals


def _read_on(d, key, animals, slots, problems):
    """켜 둔 동물 (가진 것만, 칸 수까지)"""
    on = []
    for k in _read_list(d, key, problems):
        if isinstance(k, str) and k in animals and k not in on and len(on) < slots:
            on.append(k)
    return on


def _read_counts(d, problems):
    """평생 횟수 {"keys", "clicks"}. 없으면(예전 저장 파일) 0. dict 가 아니면 0으로 하고 problems 에 'counts'.
    칸마다 0 이상 COUNT_MAX 이하의 정수만 (참/거짓, 소수, 글자, 음수, 너무 큰 값은 그 칸만 0, problems 에 'counts.<칸>').
    모르는 칸은 조용히 뺍니다. keys >= total 은 total 을 아는 쪽(Game, 저장 파일 읽기)이 fit_counts 로 맞춥니다."""
    raw = d.get("counts")
    out = new_counts()
    if raw is None:
        return out
    if not isinstance(raw, dict):
        problems.append("counts")
        return out
    for k in COUNT_KEYS:
        v = raw.get(k, 0)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v < 0 or v > COUNT_MAX or v != int(v):
            problems.append(f"counts.{k}")
            continue
        out[k] = int(v)
    return out


def _read_arcade(d, problems):
    """오락실 {"day", "gems", "claimed", "by_game"}. 없으면(예전 저장 파일) 기본값. 이상하면 그 칸만 기본값으로 하고 problems 에 'arcade'
    (한 번만). day 는 'YYYY-MM-DD' 모양이거나 "", gems 는 0 이상 ARCADE_GEMS_MAX 이하의 정수, claimed 는 0 이상의 정수 목록
    (이상한 항목은 빼고, 같은 번호는 한 번만, 뒤에서 CLAIMED_KEEP 개). 모르는 칸은 조용히 뺍니다.
    by_game 은 게임 id 모양의 키와 0 이상 ARCADE_GEMS_MAX 이하의 정수 값만 남기고(아닌 칸만 빼고 문제), gems 보다 큰 값은 gems 로 줄입니다
    (조용히). by_game 이 아예 없으면(예전 저장 파일) 2.9.0 전에는 단어 소나기뿐이었으므로 {"word_rain": gems} 로 채웁니다
    (문제로 적지 않음). dict 가 아니게 망가졌을 때도 같게 채우되 문제로 적습니다.
    판 보석은 없앴으므로(이슈 #162) day·gems·by_game 은 더 세지 않고 예전 앱 호환으로 정리해 남기기만 합니다."""
    raw = d.get("arcade")
    out = new_arcade()
    if raw is None:
        return out
    if not isinstance(raw, dict):
        problems.append("arcade")
        return out
    bad = False
    day = raw.get("day", "")
    if isinstance(day, str) and (day == "" or ARCADE_DAY_RE.fullmatch(day)):
        out["day"] = day
    else:
        bad = True
    gems = raw.get("gems", 0)
    if (isinstance(gems, bool) or not isinstance(gems, (int, float)) or gems != gems or gems < 0
            or gems > ARCADE_GEMS_MAX or gems != int(gems)):
        bad = True
    else:
        out["gems"] = int(gems)
    claimed = raw.get("claimed", [])
    if not isinstance(claimed, list):
        bad = True
        claimed = []
    for v in claimed:
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            bad = True
        elif v not in out["claimed"]:
            out["claimed"].append(v)
    out["claimed"] = out["claimed"][-CLAIMED_KEEP:]
    if "by_game" not in raw:
        out["by_game"] = {LEGACY_ARCADE_GAME: out["gems"]}
    elif not isinstance(raw["by_game"], dict):
        bad = True                                                # 망가진 by_game 도 없는 것처럼 채움
        out["by_game"] = {LEGACY_ARCADE_GAME: out["gems"]}
    else:
        for gid, v in raw["by_game"].items():
            if (not isinstance(gid, str) or not ARCADE_GAME_RE.fullmatch(gid) or isinstance(v, bool)
                    or not isinstance(v, (int, float)) or v != v or v < 0 or v > ARCADE_GEMS_MAX or v != int(v)):
                bad = True
            else:
                out["by_game"][gid] = min(int(v), out["gems"])
    if bad:
        problems.append("arcade")
    return out


def _whole(v, lo, hi):
    """lo 이상 hi 이하의 정수 값이면 int, 아니면 None (참/거짓, 소수, 글자, NaN·무한대는 None)"""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (math.inf, -math.inf):
        return None
    if v != int(v) or not lo <= v <= hi:
        return None
    return int(v)


def _read_basket(d, problems):
    """바구니 {"cap", "crops"}. 없으면(예전 저장 파일) 빈 바구니. dict 가 아니면 빈 바구니로 하고 problems 에 'basket'.
    cap: BASKET_START ~ BASKET_MAX 의 BASKET_STEP 배수인 정수만 그대로. 정수가 아니거나 BASKET_START 보다 작으면 BASKET_START,
    더 크거나 배수가 아니면 아래로 맞춘 배수(최대 BASKET_MAX)로 하고(산 칸을 되도록 잃지 않게) 어느 쪽이든 problems 에 'basket.cap'.
    crops: dict 가 아니면 빈 것('basket.crops'). 작물 이름은 글자, 공백만이 아님, UNKNOWN_CROP_NAME 자 이하 (아니면 빼고 'basket.crops').
    표에 없는 이름도 남깁니다. n 은 레벨 열쇠("1"~"999") -> 1 이상의 정수 (이상한 칸만 빼고 'basket.<이름>', 0 은 조용히 뺌).
    n 이 dict 가 아니거나 coins 가 0 이상 COIN_MAX 이하의 정수가 아니면 그 작물을 빼고 'basket.<이름>'.
    담긴 수가 0인 작물과 모르는 칸은 조용히 뺍니다. 담긴 수가 cap 보다 많아도 지우지 않습니다(그동안 수확만 막힘).
    담긴 수 합이 BASKET_SANE_MAX 를 넘으면 망가진 기록으로 보고 내용을 비우고 'basket'."""
    raw = d.get("basket")
    out = new_basket()
    if raw is None:
        return out
    if not isinstance(raw, dict):
        problems.append("basket")
        return out
    cap = _whole(raw.get("cap", BASKET_START), 0, COUNT_MAX)
    if cap is None or cap < BASKET_START:
        problems.append("basket.cap")
    else:
        fixed = min(BASKET_MAX, BASKET_START + (cap - BASKET_START) // BASKET_STEP * BASKET_STEP)
        if fixed != cap:
            problems.append("basket.cap")
        out["cap"] = fixed
    crops = raw.get("crops", {})
    if not isinstance(crops, dict):
        problems.append("basket.crops")
        return out
    total = 0
    for name, e in crops.items():
        if not isinstance(name, str) or not name.strip() or len(name) > UNKNOWN_CROP_NAME:
            problems.append("basket.crops")
            continue
        bad = f"basket.{name}"
        coins = _whole(e.get("coins"), 0, COIN_MAX) if isinstance(e, dict) else None
        if coins is None or not isinstance(e.get("n"), dict):
            problems.append(bad)
            continue
        n, broken = {}, False
        for lv, k in e["n"].items():
            cnt = _whole(k, 0, COUNT_MAX)
            if not isinstance(lv, str) or not BASKET_LEVEL_RE.fullmatch(lv) or int(lv) > BASKET_LEVEL_MAX or cnt is None:
                broken = True
            elif cnt:
                n[lv] = cnt
        if broken:
            problems.append(bad)
        if n:
            out["crops"][name] = {"n": n, "coins": coins}
            total += sum(n.values())
    if total > BASKET_SANE_MAX:
        problems.append("basket")
        out["crops"] = {}
    return out


def _read_life(d, problems):
    """평생 누적 {"harvest", "animals", "coins", "gems"}. 없으면(예전 저장 파일) 기본값. dict 가 아니면 기본값으로 하고 problems 에 'life'.
    harvest·animals: dict 가 아니면 빈 것('life.<칸>'). 열쇠는 harvest 면 작물 이름 모양(글자, 공백만이 아님, UNKNOWN_CROP_NAME 자 이하),
    animals 면 글자(농장 animals 와 같음). 값은 0 이상 COUNT_MAX 이하의 정수 (이상한 열쇠·값은 그 칸만 빼고 'life.<칸>.<열쇠>',
    0 은 조용히 뺌). 표에 없는 작물 이름·동물 id 도 남깁니다. coins·gems: 0 이상 LIFE_MAX(coins 는 COIN_MAX, gems 는 COUNT_MAX) 이하의 정수만 (아니면 0, 'life.<칸>').
    모르는 칸은 조용히 뺍니다. 동물이 지금 가진 수 이상인지는 fit_life 가 맞춥니다."""
    raw = d.get("life")
    out = new_life()
    if raw is None:
        return out
    if not isinstance(raw, dict):
        problems.append("life")
        return out
    for k in LIFE_MAPS:
        m = raw.get(k, {})
        if not isinstance(m, dict):
            problems.append(f"life.{k}")
            continue
        for key, v in m.items():
            n = _whole(v, 0, COUNT_MAX)
            ok = isinstance(key, str) and (k == "animals" or (key.strip() and len(key) <= UNKNOWN_CROP_NAME))
            if not ok or n is None:
                problems.append(f"life.{k}.{key}")
            elif n:
                out[k][key] = n
    for k in LIFE_SUMS:
        n = _whole(raw.get(k, 0), 0, LIFE_MAX[k])
        if n is None:
            problems.append(f"life.{k}")
        else:
            out[k] = n
    return out


def _read_quest(d, problems):
    """퀘스트 진행도 {"day", "keys0", "n", "seen"}. 없으면(예전 저장 파일) 기본값. dict 가 아니면 기본값으로 하고 problems 에 'quest'.
    day: 'YYYY-MM-DD' 모양이거나 "" (아니면 "", 'quest.day'). keys0: 0 이상 COUNT_MAX 이하의 정수 (아니면 0, 'quest.keys0').
    n: dict 가 아니면 빈 것('quest.n'). 칸 이름은 이름 모양([a-z][a-z0-9_]{0,31}), 값은 0 이상 COUNT_MAX 이하의 정수
    (이상한 칸만 빼고 'quest.n', 0 은 조용히 뺌). 모르는 칸 이름도 모양이 맞으면 남깁니다.
    seen: 목록이 아니면 빈 것('quest.seen'). 값은 이름 모양의 글자, 같은 값은 한 번만, SEEN_MAX 개까지 (아닌 값은 빼고 'quest.seen').
    모르는 칸은 조용히 뺍니다. 지금 농장에서 나오는 seen(자동 수확·꽉 찬 바구니)은 fit_quest 가 채웁니다."""
    raw = d.get("quest")
    out = new_quest()
    if raw is None:
        return out
    if not isinstance(raw, dict):
        problems.append("quest")
        return out
    day = raw.get("day", "")
    if isinstance(day, str) and (day == "" or ARCADE_DAY_RE.fullmatch(day)):
        out["day"] = day
    else:
        problems.append("quest.day")
    keys0 = _whole(raw.get("keys0", 0), 0, COUNT_MAX)
    if keys0 is None:
        problems.append("quest.keys0")
    else:
        out["keys0"] = keys0
    n = raw.get("n", {})
    if not isinstance(n, dict):
        problems.append("quest.n")
    else:
        bad = False
        for k, v in n.items():
            cnt = _whole(v, 0, COUNT_MAX)
            if not isinstance(k, str) or not QUEST_NAME_RE.fullmatch(k) or cnt is None:
                bad = True
            elif cnt:
                out["n"][k] = cnt
        if bad:
            problems.append("quest.n")
    seen = raw.get("seen", [])
    if not isinstance(seen, list):
        problems.append("quest.seen")
    else:
        bad = False
        for v in seen:
            if not isinstance(v, str) or not QUEST_NAME_RE.fullmatch(v) or len(out["seen"]) >= SEEN_MAX:
                bad = True
            elif v not in out["seen"]:
                out["seen"].append(v)
        if bad:
            problems.append("quest.seen")
    return out


def boost_until(v):
    """'boosts' 의 끝나는 시각: 0 이상 BOOST_UNTIL_MAX 이하의 유한한 수면 아래로 내린 정수 초, 아니면 None (참/거짓, 글자, NaN·무한대는 None)"""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= BOOST_UNTIL_MAX:
        return None
    return int(math.floor(v))


def _boost_mult(v):
    """'boosts' 레벨 부스터 배수: 0 보다 크고 BOOST_MULT_MAX 이하의 유한한 수면 그 값(정수 값이면 int), 아니면 None"""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 < v <= BOOST_MULT_MAX:
        return None
    return int(v) if v == int(v) else float(v)


def _read_boosts(d, problems):
    """진행 중인 부스트 {"crop": {"id", "until"}, "level": {"mult", "until"}} (둘 다 선택). 없으면(예전 저장 파일) 빈 것.
    dict 가 아니면 빈 것으로 하고 problems 에 'boosts'. 칸마다 모양만 봅니다: crop 은 id 가 콘텐츠 id 모양(ID_RE)의 글자, level 은
    mult 가 0 보다 크고 BOOST_MULT_MAX 이하의 수, 둘 다 until 은 0 이상 BOOST_UNTIL_MAX 이하의 수(아래로 내린 정수 초로 적음).
    아니면 그 칸만 빼고 'boosts.<칸>' (null 은 없는 것과 같음). 이 앱 규칙 표에 없는 부스트(다른 버전)·이미 끝난 부스트도 모양이 맞으면
    남깁니다 (켤지는 Game 이 규칙 표와 시계로 봄). 모르는 칸은 조용히 뺍니다."""
    raw = d.get("boosts")
    out = new_boosts()
    if raw is None:
        return out
    if not isinstance(raw, dict):
        problems.append("boosts")
        return out
    for kind in BOOST_KINDS:
        e = raw.get(kind)
        if e is None:
            continue
        until = boost_until(e.get("until")) if isinstance(e, dict) else None
        if kind == "crop":
            v = e.get("id") if isinstance(e, dict) else None
            v = v if isinstance(v, str) and ID_RE.match(v) else None
        else:
            v = _boost_mult(e.get("mult")) if isinstance(e, dict) else None
        if until is None or v is None:
            problems.append(f"boosts.{kind}")
            continue
        out[kind] = {"id" if kind == "crop" else "mult": v, "until": until}
    return out


def _read_rent(d, problems):
    """기간제 {"skin": {id: 끝나는 시각}, "effect": {...}}. 없으면(예전 저장 파일) 빈 것. dict 가 아니면 빈 것으로 하고 problems 에 'rent'.
    종류 칸이 dict 가 아니면 그 칸만 빈 것('rent.<종류>', null 은 없는 것과 같음). id 는 콘텐츠 id 모양(ID_RE)의 글자, 끝나는 시각은
    boost_until 규칙(0 이상 RENT_UNTIL_MAX 이하의 수, 아래로 내린 정수 초)이어야 하고 아니면 그 줄만 빼고 'rent.<종류>.<id>'.
    이미 끝난 것·표에 없는 id 도 모양이 맞으면 남깁니다 (기간 중인지는 지금 시각으로 봄). 모르는 칸은 조용히 뺍니다.
    영구로도 가진 id 는 clean_farm_report 가 뺍니다."""
    raw = d.get("rent")
    out = new_rent()
    if raw is None:
        return out
    if not isinstance(raw, dict):
        problems.append("rent")
        return out
    for kind in RENT_KINDS:
        m = raw.get(kind)
        if m is None:
            continue
        if not isinstance(m, dict):
            problems.append(f"rent.{kind}")
            continue
        for i, v in m.items():
            until = boost_until(v)                  # RENT_UNTIL_MAX 는 BOOST_UNTIL_MAX 와 같음
            if not isinstance(i, str) or not ID_RE.match(i) or until is None:
                problems.append(f"rent.{kind}.{i}")
                continue
            out[kind][i] = until
    return out


def _read_prestige(d, problems):
    """프레스티지 {"n", "last"}. 없으면(예전 저장 파일) 기본값 {"n": 0}. dict 가 아니면 기본값으로 하고 problems 에 'prestige'.
    n: 0 이상 PRESTIGE_N_MAX 이하의 정수 (아니면 0, 'prestige.n'). last(선택, null 은 없는 것과 같음): dict 이고 칸마다
    season 1 이상 PRESTIGE_SEASON_MAX, level 0 이상 PRESTIGE_LEVEL_MAX, coins 0 이상 COIN_MAX, gems 0 이상 COUNT_MAX 의 정수여야 하고
    아니면 last 를 빼고 'prestige.last'. 모르는 칸은 조용히 뺍니다."""
    raw = d.get("prestige")
    out = new_prestige()
    if raw is None:
        return out
    if not isinstance(raw, dict):
        problems.append("prestige")
        return out
    n = _whole(raw.get("n", 0), 0, PRESTIGE_N_MAX)
    if n is None:
        problems.append("prestige.n")
    else:
        out["n"] = n
    last = raw.get("last")
    if last is not None:
        limits = {"season": (1, PRESTIGE_SEASON_MAX), "level": (0, PRESTIGE_LEVEL_MAX), "coins": (0, COIN_MAX),
                  "gems": (0, COUNT_MAX)}
        got = {k: _whole(last.get(k), *limits[k]) for k in PRESTIGE_LAST_KEYS} if isinstance(last, dict) else None
        if got is None or any(v is None for v in got.values()):
            problems.append("prestige.last")
        else:
            out["last"] = got
    return out


def clean_farm_report(d):
    """clean_farm 과 같지만 (정리한 농장, 기본값으로 바꾼 항목 이름 목록)을 돌려줍니다.
    항목마다 따로 확인하므로, 이상한 값은 그 항목(또는 그 작물·동물 하나)만 기본값이 되고 나머지는 그대로 남습니다."""
    problems = []
    if not isinstance(d, dict):
        return new_farm(), ["farm"]
    crops = _read_crops(d, problems)
    skins = _read_ids(d, "skins", SKIN_BY_ID, [DEFAULT_SKIN], problems)
    fonts = _read_ids(d, "fonts", FONT_BY_ID, [DEFAULT_FONT], problems)   # 예전 저장 파일에는 글꼴 항목이 없어도 됨
    font = d.get("font") if d.get("font") in fonts else DEFAULT_FONT
    effects = _read_ids(d, "effects", EFFECT_BY_ID, [], problems)        # 산 효과 (예전 저장 파일에는 없어도 됨)
    rent = _read_rent(d, problems)                  # 기간제 스킨·효과 (예전 저장 파일에는 없음: 빈 것)
    for kind, have in (("skin", skins), ("effect", effects)):
        for i in [i for i in rent[kind] if i in have]:
            del rent[kind][i]                       # 영구로도 가진 것은 기간제 표시가 뜻이 없음 (조용히 뺌)
    want = d.get("skin")                            # 고른 스킨: 영구로 가졌거나 기간제 칸에 있으면 그대로 (끝났으면 화면만 기본)
    skin = want if want in skins or (isinstance(want, str) and want in rent["skin"]) else DEFAULT_SKIN
    animals = _read_animals(d, problems)
    slots = max(SLOT_START, min(SLOT_MAX, read_count(d.get("animal_slots", SLOT_START), SLOT_START, problems, "animal_slots")))
    wslots = max(WALK_SLOT_START, min(WALK_SLOT_MAX,
                                      read_count(d.get("walk_slots", WALK_SLOT_START), WALK_SLOT_START, problems, "walk_slots")))
    auto = d.get("auto", False)
    if not isinstance(auto, (bool, int)):
        problems.append("auto")
        auto = False
    farm = {"coins": read_count(d.get("coins", 0), 0, problems, "coins"), "crops": crops,
            "auto": bool(auto), "skins": skins, "skin": skin, "effects": effects,
            "fonts": fonts, "font": font,
            "gems": read_count(d.get("gems", 0), 0, problems, "gems"),     # 보석 (희귀 재료)
            "exp": read_count(d.get("exp", 0), 0, problems, "exp"),        # 레벨 경험치 (레벨 부스터 때문에 총 타자 수와 따로)
            "animals": animals, "animal_slots": slots,
            "animal_on": _read_on(d, "animal_on", animals, slots, problems),    # 화면에 나올 동물
            "walk_slots": wslots,
            "walk_on": _read_on(d, "walk_on", animals, wslots, problems)}       # 작업표시줄 위를 걸을 동물
    season = read_count(d.get("season", 1), 1, problems, "season")    # 시즌 번호 (예전 저장 파일에는 없음: 1)
    farm["season"] = max(1, season)
    farm["counts"] = _read_counts(d, problems)      # 평생 센 키 입력·클릭 (예전 저장 파일에는 없음: 0)
    farm["arcade"] = _read_arcade(d, problems)      # 오락실 보석 셈 (예전 저장 파일에는 없음: 기본값)
    farm["basket"] = _read_basket(d, problems)      # 바구니 (예전 저장 파일에는 없음: 빈 바구니)
    farm["life"] = _read_life(d, problems)          # 평생 누적 (예전 저장 파일에는 없음: 0. 동물은 fit_life 가 가진 수부터)
    farm["boosts"] = _read_boosts(d, problems)      # 진행 중인 부스트 (예전 저장 파일에는 없음: 빈 것)
    farm["quest"] = _read_quest(d, problems)        # 퀘스트 진행도 (예전 저장 파일에는 없음: 기본값. seen 은 fit_quest 가 채움)
    farm["rent"] = rent                             # 기간제 스킨·효과 (이슈 #159)
    farm["prestige"] = _read_prestige(d, problems)  # 프레스티지 회차·마지막 보상 (이슈 #191, 예전 저장 파일에는 없음: n 0)
    if "table" in d:                                # 레벨디자인 표 판 번호. 없으면(예전 기록) 그대로 없게 둠: fit_table 이 옮김
        t = _whole(d["table"], 1, TABLE_MAX)
        if t is None:
            problems.append("table")                # 이상한 값은 없는 것으로 (옮기기 규칙은 예전 표에서 산 작물만 보므로 안전)
        else:
            farm["table"] = t
    if d.get("dev") in DEV_MARKS:           # 디버그·파일 변경 표시. 모르는 값은 조용히 뺌 (문제 목록에 넣지 않음)
        farm["dev"] = d["dev"]
    return farm, problems


def clean_farm(d, strict=False):
    """저장된 농장 데이터를 읽되, 설정표가 바뀌어도 깨지지 않게 정리합니다.
    strict=True(기록 불러오기)면 값이 이상한 항목이 하나라도 있을 때 조용히 고치지 않고 ValueError(항목 이름들)를 냅니다.
    지금 표에 없는 작물·스킨 등(서버 콘텐츠, 다른 버전)은 문제로 보지 않고 그대로 남깁니다."""
    farm, problems = clean_farm_report(d)
    if strict and problems:
        raise ValueError(", ".join(problems))
    return farm
