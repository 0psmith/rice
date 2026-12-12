"""쌀먹 - 게임 상태와 규칙 (Game 클래스). 화면(Qt)을 전혀 모릅니다."""
import heapq
import math
import random
import time
from collections import deque

from ssalmeok.core.animals import ANIMAL_BY_ID, gacha_pool
from ssalmeok.core.arcade import kst_day
from ssalmeok.core.balance.arcade import CLAIMED_KEEP, MAIL_ITEM_KINDS, MAIL_ITEM_N_MAX, MAIL_ITEM_ONE
from ssalmeok.core.balance.basket import BASKET_MAX, BASKET_PRICES, BASKET_START, BASKET_STEP
from ssalmeok.core.balance.boosts import (BOOST_BY_ID, CLICK_CAP, GEM_CHANCE, LEVEL_BOOSTS, RETIRED_BOOSTS,
                                          RETIRED_LEVEL_BOOSTS)
from ssalmeok.core.balance.cosmetics import DEFAULT_SKIN, EFFECT_BY_ID, FONT_BY_ID, RENT_KINDS, RENT_SECS, SKIN_BY_ID
from ssalmeok.core.balance.crops import AUTO_PRICE, CROP_BY_NAME, CROPS
from ssalmeok.core.balance.gacha import (COIN_GEM_SPLIT, DUP_GEMS, GACHA_COIN_RATIO, GACHA_COST, GACHA_GEMS, SLOT_MAX,
                                         SLOT_PRICES, SLOT_START, WALK_SLOT_MAX, WALK_SLOT_PRICES, WALK_SLOT_START)
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.balance.macro import CLEAR_SECONDS, FAST_RATE, PRESS_CAP, SUSPECT_SECONDS, SUSPECT_WINDOW
from ssalmeok.core.balance.rates import DEFAULT_RATES, clean_rates
from ssalmeok.core.content import ID_RE as _ID_RE, rent_price_of, sellable
from ssalmeok.core.farm import (FIELD_MAX, RENT_LIST, RENT_UNTIL_MAX, boost_until, fit_arcade, fit_basket, fit_boosts,
                                fit_counts, fit_field, fit_life, fit_quest, fit_rent, fit_table, known_crops, look_skin,
                                new_crop, new_farm,
                                owned_looks, rent_active, rent_until)
from ssalmeok.core.fmt import round_price


CARRY_LEVEL_MAX_SECS = 24 * 3600     # 넘겨받는(업데이트·농장 boosts 칸) 레벨 부스터 시간의 상한 (같은 걸 거듭 사면 시간이 쌓이므로 넉넉히)
REMOTE_MAX_PRESSES = 1_000_000       # 같이 치는 기기에서 온 키 입력을 한 번에 반영하는 상한 (넘는 것은 다음 번에)
REMOTE_MAX_CLICKS = 100_000          # 같이 치는 기기에서 온 클릭을 한 번에 반영하는 상한
REMOTE_MAX_GEMS = 1000               # 같이 치는 기기에서 온 (흔들기) 보석을 한 번에 반영하는 상한
BATCH_SPREAD_MAX = 10.0              # 시각 없이 한 번에 많이 온 키 입력을 나눠 놓는 가장 긴 시간(초). Game.press 참고
# 넘겨받은 부스트(업데이트 carry.json, 농장 boosts 칸)를 확인하는 표: 지금 파는 것 + 없앤 것 (없앤 5배도 남은 시간까지는 이어 켬)
_CARRY_BOOST_BY_ID = {**{b["id"]: b for b in RETIRED_BOOSTS}, **BOOST_BY_ID}
_CARRY_LEVEL_BOOSTS = LEVEL_BOOSTS + RETIRED_LEVEL_BOOSTS


def crop_name(crop_id):
    """작물 콘텐츠 id(예: rice) -> 농장 저장 키인 작물 이름 (지금 표에 없으면 None). 우편 물건은 id 로 적음."""
    return next((c["name"] for c in CROPS if c.get("id") == crop_id), None) if crop_id else None


def level_boost_of(key):
    """우편 물건의 레벨 부스터 id (배수 글자, 예: "2") -> LEVEL_BOOSTS 항목 (팔지 않는 배수면 None)"""
    return next((lb for lb in LEVEL_BOOSTS if str(lb["mult"]) == key), None)


def _left_secs(left, elapsed, cap):
    """넘겨받은 남은 시간(초)에서 흐른 시간을 빼고 cap 으로 자른 값. 숫자가 아니거나 유한하지 않으면 0."""
    if isinstance(left, bool) or not isinstance(left, (int, float)) or not math.isfinite(left):
        return 0
    return min(left - max(0.0, elapsed), cap)


def _group_times(times):
    """정렬된 시각 목록을 [(시각, 그 시각의 개수)] 로 묶습니다."""
    out = []
    for t in times:
        if out and out[-1][0] == t:
            out[-1][1] += 1
        else:
            out.append([t, 1])
    return out


def _advance(st, amount, steps):
    """작물 하나를 amount 만큼 키움 (Game.grow 의 작물 하나 부분과 같음: 남는 진행은 다음 단계로, 다 자라면 진행 0)"""
    if st["stage"] >= 3:
        return
    st["progress"] += amount
    while st["stage"] < 3 and st["progress"] >= steps[st["stage"]]:
        st["progress"] -= steps[st["stage"]]
        st["stage"] += 1
    if st["stage"] >= 3:
        st["progress"] = 0.0


class Game:
    """게임 상태와 규칙. 화면(Qt)을 전혀 모르므로 화면 없이 테스트할 수 있습니다.
    - farm: 저장되는 농장 데이터(dict). boost / lboost: 진행 중인 부스트 (농장 'boosts' 칸에 끝나는 시각이 같이 적힘, 아래)
    - 시계는 셋입니다 (테스트 때 가짜 시계를 넣을 수 있음).
      mono(): 단조 시계. 부스트가 끝나는 때, 초당 입력·클릭 제한처럼 "얼마나 지났나"를 재는 데만 씁니다.
              사용자나 NTP가 벽시계를 돌려도 영향을 받지 않습니다. 나중에 읽을 값은 아니므로 저장하지 않습니다.
      clock(): 벽시계. 화면에 보이는 시각 비교(마지막 키 입력 시각 last_press, boost_info 의 끝나는 시각, 오락실 날짜)에 씁니다.
      wall(): 부스트가 끝나는 시각을 농장에 적는 벽시계 (생략하면 clock). PC 는 서버 시각 추정값(net/policy.py 의 server_now)을
              넣어 기기 시계가 달라도 같은 끝 시각이 되고, 시계를 되돌려 부스트를 늘리는 것을 줄입니다 (core 는 net 을 모르므로 넣어 줌).
      시계를 하나만 넣으면 모두 그 시계를 씁니다 (테스트가 간단해짐).
    - 부스트 (농장 'boosts', core/farm.py, 이슈 #179): 진행 중에는 mono 기준(until)으로 재고, 끝나는 벽시계 시각(at, 정수 초)도 같이
      들고 있다가 농장 칸에 적습니다. 끝나는 시각은 사기·늘리기·이어 켜기 때만 정하고 저장·해시 때 다시 계산하지 않습니다
      (값이 매번 달라지면 기록이 늘 바뀐 것으로 보임). 만들 때와 replace 때 농장 칸에서 남은 시간(at - wall())만큼 다시 켜고
      (_load_boosts, 배수·시간은 규칙 표로 확인), 시간이 다 돼 끝나면 칸에서 뺍니다.
    - 부스트가 시간이 다 돼서 끝나면 expired 에 'boost' / 'lboost' 를 적어 둡니다.
      화면 쪽(App)이 pop_expired()로 꺼내 봐서 화면을 고칩니다.
    - 구매·뽑기 등은 성공 여부(또는 결과)만 돌려줍니다. 화면 갱신·저장은 App이 합니다.
    - 매크로 막기 (숫자는 core/balance/macro.py): 키 입력은 최근 1초(움직이는 1초 창)에 PRESS_CAP 번까지만 셉니다.
      1초 칸(mono 의 정수 초)마다 실제 누른 횟수를 적어, FAST_RATE 를 넘은 '빠른 초'가 최근 SUSPECT_WINDOW 초 중
      SUSPECT_SECONDS 초 이상이면 suspect(매크로 의심)가 켜지고, 켜진 동안은 하나도 세지 않습니다 (작물이 멈춤).
      빠르지 않은 초가 CLEAR_SECONDS 초 이어지면 풀립니다. 짧게 몰아 치는 것(손바닥으로 문지르기)은 자르기만 하고 의심하지 않습니다.
      초당 횟수·최고 기록(recent, best)은 자르기 전 실제 횟수입니다.
    - 배율 (rates, core/balance/rates.py, 서버에서 받음. 저장 안 함): 경험치(exp)·작물 자람(grow)·수확 코인(coin)·클릭 보석(gem).
      총 횟수(total)는 배율과 상관없습니다. 경험치·코인은 정수라서, 배율을 곱해 생긴 소수점 아래는 따로 모았다가(_exp_frac,
      작물별 _coin_frac) 1이 될 때 더합니다 (반올림으로 늘 1씩 덜 주거나 더 주지 않게. 모은 것은 저장하지 않아 끄면 1 미만이 사라짐).
      배율이 모두 1이면 계산은 배율이 없던 때와 똑같습니다 (정수 그대로).
    - 바구니 (농장 'basket', 숫자는 core/balance/basket.py, 이슈 #31): 수확(손·자동·같이 치는 기기)은 코인 대신 바구니에 담깁니다(_store).
      담기는 값은 수확할 때의 작물 레벨 값 x 수확 코인 배율로 정해져 저장되고(주인 결정 D3), sell 로 그 작물을 한꺼번에 팔 때 코인이 됩니다.
      칸(basket_cap)이 꽉 차면 수확하지 않고 다 자란 채 멈춥니다(D1·D2). 칸은 price_for/buy('basket') 로 코인을 내고 늘립니다.
    - 퀘스트 진행도 (농장 'quest', core/quest.py, 이슈 #160·#161): 하루(한국 시간) 카운터(뽑은 횟수·바구니에 담은 수·판매 동작 수,
      하루 시작 때의 평생 키 입력)와 평생 표시(seen). 날짜는 day_clock()(벽시계 초, 기본은 clock. 앱은 서버 시각 추정값을 넣음)으로 정하고,
      카운터를 늘리기 전마다 quest_roll() 이 날짜가 지났으면 새로 셉니다.
    - 기간제 스킨·효과 (농장 'rent', 이슈 #159): rent() 로 RENT_DAYS 일 동안 가지고(기간 중이면 연장), 기간 중인지는 wall() 로 봅니다
      (owns, owned_ids, skin_id). 이 앱이 켜 있는 동안 끝나면 pop_ended_rent() 가 칸에서 빼고, 부르는 쪽이 안내합니다."""

    def __init__(self, farm, clock=None, rng=random, mono=None, total=0, wall=None, day_clock=None):
        self.farm = farm
        self.clock = clock or time.time
        self.day_clock = day_clock or self.clock    # 퀘스트 하루 경계 (한국 시간 날짜를 정하는 벽시계)
        self.mono = mono or clock or time.monotonic
        self.wall = wall or self.clock  # 부스트가 끝나는 시각을 농장에 적는 벽시계 (PC 는 서버 시각 추정값)
        self.rng = rng                  # 난수 (테스트 때 고정된 값을 넣을 수 있음)
        # 진행 중인 부스트 {"id","mult","until","at"} / 레벨 부스터 {"mult","until","at"}.
        # until 은 mono() 기준(끝나는 때를 잼), at 은 wall() 기준 끝나는 시각(정수 초, 농장 'boosts' 칸에 적는 값)
        self.boost = None
        self.lboost = None
        self.expired = set()
        self.total = total              # 총 키 입력 횟수 (저장됨, 관리자 전체 초기화 때 0)
        self.best = 0                   # 초당 최고 입력 횟수 (저장 안 함)
        self.recent = deque()           # 최근 1초 안의 키 입력 시각 (mono 기준)
        self.last_press = self.clock()  # 마지막으로 키를 누른 시각 (벽시계. 동물이 쉬는지 볼 때 화면이 clock() 과 비교함)
        self._last_press_mono = self.mono()
        self.cur_cps = 0                # 지금 초당 입력 횟수
        self.click_recent = deque()     # 최근 1초 안의 클릭 시각 (mono 기준, 초당 CLICK_CAP 제한용)
        # 매크로 막기 (이 컴퓨터의 키 입력 상태라 기록을 바꿔도(replace) 그대로 둠, 저장 안 함)
        self.suspect = False            # 매크로 의심 중 (의심 중에는 키 입력을 세지 않음)
        self.suspect_pinned = False     # 디버그: 의심 상태를 붙잡아 둠 (디버그 창의 '매크로 경고 보기')
        self._counted = deque()         # 최근 1초 안에 센 키 입력 시각 (mono 기준, 초당 PRESS_CAP 제한용)
        self._secs = deque()            # 최근 SUSPECT_WINDOW 초의 [초(정수), 실제 누른 횟수] (누른 초만, 최대 SUSPECT_WINDOW 칸)
        self._fast = 0                  # _secs 중 빠른 초(FAST_RATE 초과)의 수
        self._input_t = -math.inf       # 마지막으로 받은 키 입력 시각 (mono 기준, 시각이 거꾸로 가지 않게)
        self.rates = dict(DEFAULT_RATES)   # 서버 배율·뽑기 값 (core/balance/rates.py, set_rates, 저장 안 함, replace 해도 그대로)
        self._exp_frac = 0.0            # 배율로 생긴 경험치 소수점 아래 (1이 되면 exp 에 더함)
        self._coin_frac = {}            # 작물 이름 -> 배율로 생긴 수확 값 소수점 아래 (작물마다 따로: 다른 작물 값으로 넘어가지 않게)
        self.auto_count = {}            # 작물 이름 -> 자동 수확한 횟수 (저장 안 함, 화면이 수확 그림을 잠깐 보이려고 늘어난 것을 봄)
        self.basket_count = {}          # 작물 이름 -> 바구니에 담은 개수 (손·자동·같이 치는 기기 모두, 저장 안 함, 이슈 #56:
                                        # 화면이 늘어난 만큼 카드에서 '+N 🧺' 을 띄움. 판다고 줄지 않음)
        fit_counts(self.farm, self.total)   # 평생 횟수: 없으면 0, keys 는 total 이상 (core/farm.py)
        fit_arcade(self.farm)               # 오락실 보석 셈: 없으면 기본값
        fit_basket(self.farm)               # 바구니: 없으면 빈 바구니
        fit_life(self.farm)                 # 평생 누적: 없으면 0, 동물은 가진 수 이상 (core/farm.py)
        fit_quest(self.farm)                # 퀘스트 진행도: 없으면 기본값, 평생 표시는 지금 농장에서 (core/farm.py)
        fit_boosts(self.farm)               # 진행 중인 부스트: 없으면 빈 것
        fit_rent(self.farm)                 # 기간제 스킨·효과: 없으면 빈 것 (이슈 #159)
        self._rent_live = set()             # 기간 중으로 본 기간제 {(종류, id)}: 이 앱이 켜 있는 동안 끝나는 순간을 알아채려고 (저장 안 함)
        self._watch_rent()
        self._load_boosts()                 # 농장에 남은 부스트를 남은 시간만큼 이어 켬 (이슈 #179)
        # 레벨디자인 v1·v2 기록이면 지금 표(v3)로 한 번 옮김 (이슈 #153·#216, core/farm.py). 옮긴 결과는 화면이 한 번 안내하고 비움 (저장 안 함)
        self.table_moved = fit_table(self.farm)
        fit_field(self.farm)                # 밭: 없으면 가진 작물 중 표 순서로 앞의 6개 (회수한 작물은 뺌, 이슈 #217)

    # ----- 자주 쓰는 값 -----
    @property
    def exp(self):
        return self.farm["exp"]

    @exp.setter
    def exp(self, v):
        self.farm["exp"] = v

    @property
    def gems(self):
        return self.farm["gems"]

    @gems.setter
    def gems(self, v):
        self.farm["gems"] = v

    @property
    def keys(self):
        """평생 센 키 입력 횟수 (농장 'counts', 관리자 전체 초기화·기록 초기화에서만 0)"""
        return self.farm["counts"]["keys"]

    @property
    def clicks(self):
        """평생 센 클릭 횟수 (농장 'counts', 초당 CLICK_CAP 안에서 센 것. 보석이 나왔는지와 상관없음)"""
        return self.farm["counts"]["clicks"]

    def _add_counts(self, keys=0, clicks=0):
        c = self.farm["counts"]
        c["keys"] += keys
        c["clicks"] += clicks

    # ----- 평생 누적 (농장 'life', core/farm.py). 코인·보석·동물이 늘어나는 길은 모두 여기를 거칩니다 -----
    def earn_coins(self, n):
        """코인 n개를 얻음: 코인과 평생 얻은 코인(life.coins)에 같이 더합니다 (0 이하는 아무것도 안 함)"""
        if n > 0:
            self.farm["coins"] += n
            self.farm["life"]["coins"] += n

    def earn_gems(self, n):
        """보석 n개를 얻음: 보석과 평생 얻은 보석(life.gems)에 같이 더합니다 (0 이하는 아무것도 안 함)"""
        if n > 0:
            self.gems += n
            self.farm["life"]["gems"] += n

    def gain_animal(self, aid):
        """동물 aid 를 한 마리 얻음 (뽑기·우편·디버그): 가진 수 +1, 평생 얻은 수(life.animals)도 +1 (늘 가진 수 이상). 새 가진 수"""
        n = self.farm["animals"].get(aid, 0) + 1
        self.farm["animals"][aid] = n
        got = self.farm["life"]["animals"]
        got[aid] = max(got.get(aid, 0) + 1, n)
        return n

    # ----- 퀘스트 진행도 (농장 'quest', core/farm.py·core/quest.py) -----
    def quest_today(self):
        """퀘스트 하루의 오늘 날짜 'YYYY-MM-DD' (한국 시간, day_clock 기준)"""
        return kst_day(self.day_clock())

    def quest_roll(self):
        """날짜가 지났으면 일일 카운터를 새로 셉니다: day 를 오늘로, keys0 를 지금 평생 키 입력으로, n 을 비움.
        day 가 오늘보다 뒤면(시계를 뒤로 돌림) 그대로 둡니다(오락실 arcade.day 와 같은 규칙). keys0 가 지금 평생 키 입력보다 크면
        (초기화·예전 기록 불러오기) 내립니다. 카운터를 늘리기 전마다 부르고, 서버에 받기를 묻기 전에도 부릅니다. 바뀌었으면 True."""
        q = self.farm["quest"]
        keys = self.farm["counts"]["keys"]
        today = self.quest_today()
        if q["day"] < today:
            q["day"], q["keys0"], q["n"] = today, keys, {}
            return True
        if q["keys0"] > keys:
            q["keys0"] = keys
            return True
        return False

    def _quest_add(self, kind, k=1):
        """오늘 카운터 kind('gacha' / 'harvest' / 'sell')에 k 를 더함 (먼저 quest_roll)"""
        self.quest_roll()
        n = self.farm["quest"]["n"]
        n[kind] = n.get(kind, 0) + k

    def _quest_seen(self, name):
        """평생 표시(seen)에 name 을 남김 ('auto' 자동 수확을 가진 적 있음, 'basket_full' 바구니를 꽉 채운 적 있음)"""
        seen = self.farm["quest"]["seen"]
        if name not in seen:
            seen.append(name)

    def pop_expired(self):
        out, self.expired = self.expired, set()
        return out

    def crops(self):
        """보이고 자라는 작물 (농장 작물 중 지금 표에 있는 것, 농장 순서). 표에 없는 작물(서버 콘텐츠를 아직 못 받음 등)은
        기록에만 남고 자라지 않습니다 (core/farm.py)."""
        return known_crops(self.farm)

    def field_crops(self):
        """밭 작물 (이슈 #217): 밭(농장 'field')에 심은 작물 중 지금 표에 있는 것, 밭 순서. 키 입력·자동 수확·같이 치는 기기 입력은
        이 작물만 키우고, 기본·미니 화면 칸도 이것만 보입니다. 밭에서 뺀 작물은 레벨·진행도·바구니가 그대로이고 자라지만 않습니다."""
        by = {st["id"]: st for st in self.crops()}
        return [by[n] for n in self.farm["field"] if n in by]

    def in_field(self, name):
        return name in self.farm["field"]

    def toggle_field(self, name):
        """밭에 작물 name 을 넣거나 뺍니다 (바구니 창의 체크 칸). 'on'(넣음) / 'off'(뺌) / 'full'(밭이 가득 참) /
        'last'(마지막 한 칸은 뺄 수 없음) / None(가지지 않았거나 표에 없는 작물)."""
        if self.crop_state(name) is None:
            return None
        field = self.farm["field"]
        if name in field:
            if len(field) <= 1:
                return "last"
            field.remove(name)
            return "off"
        if len(field) >= FIELD_MAX:
            return "full"
        field.append(name)
        return "on"

    def crop_state(self, name):
        """가진 작물 name 의 상태 (표에 없는 작물은 None)"""
        for st in self.crops():
            if st["id"] == name:
                return st
        return None

    def base_coins(self, st):
        """작물 표에 적힌 수확 코인 (배율 없음). 가격 계산(부스트·뽑기 코인)은 이것을 씁니다.
        레벨이 표보다 높으면(서버에서 레벨표가 줄어듦) 표의 마지막 레벨 값."""
        levels = CROP_BY_NAME[st["id"]]["levels"]
        return levels[max(0, min(st["level"], len(levels)) - 1)][0]

    def harvest_coins(self, st):
        """화면에 보일 수확 코인: 표의 값에 수확 코인 배율을 곱해 반올림 (배율 1이면 표의 값 그대로).
        실제로 받는 코인은 소수점 아래를 모아 주므로 평균이 정확히 '표의 값 x 배율'입니다 (_earn_coins)."""
        base = self.base_coins(st)
        r = self.rates["coin"]
        return base if r == 1 else int(math.floor(base * r + 0.5))

    def income_per_1000(self):
        """밭 작물이 타자 1,000번 동안 평균으로 버는 코인 (밭 6칸 합계, 이슈 #217. 배율 없이 - 가격이 배율로 흔들리지 않게)."""
        total = 0.0
        for st in self.field_crops():
            total += self.base_coins(st) / sum(CROP_BY_NAME[st["id"]]["steps"]) * 1000
        return total

    # ----- 배율 (서버, core/balance/rates.py) -----
    def set_rates(self, rates):
        """배율을 바꿉니다 (이상한 값은 1). 바뀌었으면 True"""
        new = clean_rates(rates)
        if new == self.rates:
            return False
        self.rates = new
        return True

    def grow_mult(self):
        """키 입력 1번에 자라는 양: 작물 부스트 배수 x 작물 자람 배율 (배율 1이면 부스트 배수 그대로, 정수)"""
        r = self.rates["grow"]
        m = self.boost_mult()
        return m if r == 1 else m * r

    def gem_chance(self):
        """클릭 1번에 보석을 얻을 확률: GEM_CHANCE x 클릭 보석 배율 (1을 넘지 않음)"""
        r = self.rates["gem"]
        return GEM_CHANCE if r == 1 else min(1.0, GEM_CHANCE * r)

    def _add_exp(self, n):
        """키 입력 n번만큼 경험치를 더합니다 (레벨 부스터 배수 x 경험치 배율, 소수점 아래는 모아서)"""
        amount = n * self.lvl_mult()
        r = self.rates["exp"]
        if r == 1:
            self.exp += amount
            return
        self._exp_frac += amount * r
        whole = math.floor(self._exp_frac + 1e-9)       # 0.1 * 3 이 0.29999.. 가 되는 것 같은 오차는 1로 침
        self._exp_frac = max(0.0, self._exp_frac - whole)
        if whole:
            self.exp += whole

    def _coin_value(self, name, base):
        """작물 name 의 수확 값 base(표의 값 합)에 수확 코인 배율을 곱한 정수 (소수점 아래는 작물마다 모아서 1이 되면 더함)"""
        r = self.rates["coin"]
        if r == 1:
            return base
        frac = self._coin_frac.get(name, 0.0) + base * r
        whole = math.floor(frac + 1e-9)
        self._coin_frac[name] = max(0.0, frac - whole)
        return whole

    # ----- 바구니 (농장 'basket', core/balance/basket.py) -----
    def basket_used(self):
        """바구니에 담긴 작물 수 (모든 작물·레벨 합)"""
        return sum(sum(e["n"].values()) for e in self.farm["basket"]["crops"].values())

    def basket_cap(self):
        """바구니 칸 수"""
        return self.farm["basket"]["cap"]

    def basket_free(self):
        """바구니에 더 담을 수 있는 수 (꽉 찼거나 넘쳤으면 0)"""
        return max(0, self.basket_cap() - self.basket_used())

    def basket_value(self):
        """바구니를 다 팔면 받는 코인 (모든 작물 합)"""
        return sum(e["coins"] for e in self.farm["basket"]["crops"].values())

    def _store(self, st, k=1):
        """다 자란 작물(st) k개를 바구니에 담고 담긴 값을 돌려줍니다 (코인에는 더하지 않음). 칸은 부르는 쪽이 봅니다.
        값은 지금 작물 레벨의 수확 값 x 수확 코인 배율이고, 담긴 뒤에는 레벨을 올려도 바뀌지 않습니다.
        꽉 찼을 때의 규칙을 바꾸려면(예: 넘친 것을 깎아서 바로 코인) 여기와 harvest / _grow_many 의 칸 확인만 고치면 됩니다."""
        name = st["id"]
        e = self.farm["basket"]["crops"].setdefault(name, {"n": {}, "coins": 0})
        lv = str(st["level"])
        e["n"][lv] = e["n"].get(lv, 0) + k
        value = self._coin_value(name, k * self.base_coins(st))
        e["coins"] += value
        self.basket_count[name] = self.basket_count.get(name, 0) + k
        life = self.farm["life"]["harvest"]
        life[name] = life.get(name, 0) + k             # 평생 수확 수 (담은 것만: 꽉 차서 못 담은 것은 여기까지 오지 않음)
        self._quest_add("harvest", k)                  # 일일 퀘스트 '수확' (손·자동·같이 치는 기기 모두)
        if self.basket_used() >= self.basket_cap():
            self._quest_seen("basket_full")            # 도전과제 '바구니를 꽉 채워 봤음'
        return value

    def sell(self, name, quest=True):
        """바구니의 작물 name 을 한꺼번에 팝니다 (그 작물이 지금 표에 없어도 값이 적혀 있어 팔 수 있음).
        받은 코인을 돌려주고, 담긴 것이 없으면 None. quest: 일일 퀘스트 '판매'를 한 번 셀지 (판매 동작마다 한 번:
        일괄 판매가 작물마다 부를 때는 첫 작물만 True)."""
        e = self.farm["basket"]["crops"].pop(name, None)
        if e is None:
            return None
        self.earn_coins(e["coins"])
        if quest:
            self._quest_add("sell")
        return e["coins"]

    def basket_price(self):
        """바구니 칸을 BASKET_STEP 만큼 늘리는 데 드는 코인 (이미 최대면 None)"""
        cap = self.basket_cap()
        if cap >= BASKET_MAX:
            return None
        return BASKET_PRICES[max(0, min((cap - BASKET_START) // BASKET_STEP, len(BASKET_PRICES) - 1))]

    def boost_price(self, bid):
        return round_price(self.income_per_1000() * BOOST_BY_ID[bid]["ratio"])

    def slot_price(self):
        """동물 칸을 하나 늘리는 데 드는 보석 (이미 최대면 None)"""
        n = self.farm["animal_slots"]
        if n >= SLOT_MAX:
            return None
        return SLOT_PRICES[min(n - SLOT_START, len(SLOT_PRICES) - 1)]

    def walk_slot_price(self):
        """작업표시줄 동물 칸을 하나 늘리는 데 드는 보석 (이미 최대면 None)"""
        n = self.farm["walk_slots"]
        if n >= WALK_SLOT_MAX:
            return None
        return WALK_SLOT_PRICES[min(n - WALK_SLOT_START, len(WALK_SLOT_PRICES) - 1)]

    def dup_count(self):
        return sum(n - 1 for n in self.farm["animals"].values() if n > 1)

    def dup_reward(self):
        """지금 중복 동물을 모두 바꾸면 받는 보석 수"""
        return self.dup_count() * DUP_GEMS

    # ----- 부스트 (작물 성장 / 레벨 경험치) -----
    def boost_active(self):
        """진행 중인 작물 부스트가 있으면 True (시간이 다 됐으면 여기서 끝내고 expired에 적음)."""
        if self.boost is None:
            return False
        if self.mono() >= self.boost["until"]:
            self.boost = None
            self.expired.add("boost")
            self._boost_field("crop", None)     # 끝난 부스트는 농장 칸에서도 뺌
            return False
        return True

    def boost_mult(self):
        return self.boost["mult"] if self.boost_active() else 1

    def lboost_active(self):
        """레벨 부스터가 켜져 있으면 True (시간이 다 됐으면 여기서 끝내고 expired에 적음)."""
        if self.lboost is None:
            return False
        if self.mono() >= self.lboost["until"]:
            self.lboost = None
            self.expired.add("lboost")
            self._boost_field("level", None)
            return False
        return True

    def lvl_mult(self):
        return self.lboost["mult"] if self.lboost_active() else 1

    def boost_left(self, kind):
        """부스트가 끝나기까지 남은 초 (켜져 있지 않으면 0). kind: 'crop'(작물) / 'level'(레벨)"""
        if kind == "crop":
            b = self.boost if self.boost_active() else None
        else:
            b = self.lboost if self.lboost_active() else None
        return max(0.0, b["until"] - self.mono()) if b else 0.0

    def boost_info(self, kind):
        """(배수, 끝나는 시각) 또는 None. kind: 'crop'(작물) / 'level'(레벨)
        끝나는 시각은 clock() 과 같은 눈금이라 화면이 `info[1] - game.clock()` 으로 남은 시간을 구할 수 있습니다
        (부스트 자체는 단조 시계로 재므로, 이 값은 부를 때마다 남은 시간에서 다시 계산합니다)."""
        left = self.boost_left(kind)
        if left <= 0:
            return None
        b = self.boost if kind == "crop" else self.lboost
        return b["mult"], self.clock() + left

    def start_boost(self, bid):
        b = BOOST_BY_ID[bid]
        self.boost = {"id": bid, "mult": b["mult"], "until": self.mono() + b["secs"], "at": self._ends(b["secs"])}
        self._boost_field("crop", self.boost)

    def start_level_boost(self, lb):
        """레벨 부스터를 켭니다. 같은 부스터가 이미 켜져 있으면 남은 시간에 그 부스터의 시간을 더합니다."""
        if self.lboost_active():
            self._extend(self.lboost, lb["secs"])
        else:
            self.lboost = {"mult": lb["mult"], "until": self.mono() + lb["secs"], "at": self._ends(lb["secs"])}
        self._boost_field("level", self.lboost)

    def extend_boost(self, secs):
        """켜져 있는 작물 부스트를 secs 초 늘립니다 (우편으로 같은 부스트를 또 받음). 켜져 있지 않으면 아무것도 안 함."""
        if self.boost_active():
            self._extend(self.boost, secs)
            self._boost_field("crop", self.boost)

    # ----- 부스트를 농장 'boosts' 칸에 적기·읽기 (이슈 #179) -----
    def _ends(self, secs):
        """지금부터 secs 초 뒤의 끝나는 시각 (wall() 기준, 아래로 내린 정수 초: 웹·서버를 거쳐도 같은 글자로 적히게)"""
        return math.floor(self.wall() + secs)

    @staticmethod
    def _extend(b, secs):
        """진행 중인 부스트 b 를 secs 초 늘림 (단조 시계 끝과 농장에 적는 끝나는 시각을 같이)"""
        b["until"] += secs
        b["at"] += secs

    def _boost_field(self, kind, b):
        """농장 'boosts' 의 kind('crop' / 'level') 칸을 진행 중인 부스트 b 로 적습니다 (None 이면 뺌)"""
        field = fit_boosts(self.farm)
        if b is None:
            field.pop(kind, None)
        elif kind == "crop":
            field["crop"] = {"id": b["id"], "until": b["at"]}
        else:
            field["level"] = {"mult": b["mult"], "until": b["at"]}

    def _load_boosts(self):
        """농장 'boosts' 칸에서 부스트를 켭니다 (만들 때·replace). 남은 시간 = 끝나는 시각 - wall() 이고, 0 이하면 켜지 않습니다.
        id·배수는 restore_carry 처럼 규칙 표(없앤 부스트 포함)로 확인하고(모르는 것은 켜지 않음), 남은 시간은 작물 부스트는 그 부스트 시간,
        레벨 부스터는 CARRY_LEVEL_MAX_SECS 까지만 씁니다. 농장 칸은 고치지 않습니다: 끝났거나 모르는 칸을 여기서 지우면 껐다 켠 것만으로
        기록이 바뀌어 동기화가 이 기기에서 친 것으로 보고(다른 기기가 바꾼 서버 기록과 충돌), 시계가 틀린 기기가 남의 부스트를 지울 수 있어서입니다.
        그런 칸은 그대로 두었다가 다음에 사면 덮어씁니다. 켠 것이 끝나면 boost_active / lboost_active 가 칸에서 뺍니다."""
        self.boost = self.lboost = None
        field = fit_boosts(self.farm)
        now, mono = self.wall(), self.mono()
        crop, level = field.get("crop"), field.get("level")
        cid = crop.get("id") if isinstance(crop, dict) else None
        b = _CARRY_BOOST_BY_ID.get(cid) if isinstance(cid, str) else None
        at = boost_until(crop.get("until")) if b else None
        if at is not None and at - now > 0:
            self.boost = {"id": b["id"], "mult": b["mult"], "until": mono + min(at - now, b["secs"]), "at": at}
        lmult = level.get("mult") if isinstance(level, dict) else None
        lb = next((x for x in _CARRY_LEVEL_BOOSTS if not isinstance(lmult, bool) and x["mult"] == lmult), None)
        at = boost_until(level.get("until")) if lb else None
        if at is not None and at - now > 0:
            self.lboost = {"mult": lb["mult"], "until": mono + min(at - now, CARRY_LEVEL_MAX_SECS), "at": at}

    # ----- 업데이트로 다시 켤 때 부스트 넘기기 (carry.json. 농장 칸에 없던 것만 켬) -----
    def carry_state(self):
        """지금 진행 중인 부스트의 남은 시간. 다시 켜질 프로그램에 넘길 값입니다 (없으면 빈 dict).
        {"crop": {"id", "left"}, "level": {"mult", "left"}}  (left 는 남은 초)"""
        out = {}
        left = self.boost_left("crop")
        if left > 0:
            out["crop"] = {"id": self.boost["id"], "left": left}
        left = self.boost_left("level")
        if left > 0:
            out["level"] = {"mult": self.lboost["mult"], "left": left}
        return out

    def restore_carry(self, state, elapsed=0.0):
        """carry_state 로 넘어온 부스트를 이어서 켭니다. 그동안 흐른 시간(elapsed 초)은 뺍니다.
        배수와 시간은 파일 값을 믿지 않고 규칙 표에서 확인합니다 (모르는 부스트나 이상한 값은 건너뜀).
        이미 켜져 있는 종류(농장 'boosts' 칸에서 이어 켠 것)는 건너뛰어 두 번 늘지 않습니다. 켠 것은 농장 칸에도 적습니다
        (이 칸이 없던 예전 버전에서 업데이트한 경우). 이어 붙인 종류('crop' / 'level')의 목록을 돌려줍니다."""
        done = []
        if not isinstance(state, dict):
            return done
        crop, level = state.get("crop"), state.get("level")
        cid = crop.get("id") if isinstance(crop, dict) else None
        b = _CARRY_BOOST_BY_ID.get(cid) if isinstance(cid, str) else None
        left = _left_secs(crop.get("left"), elapsed, b["secs"]) if b else 0
        if left > 0 and not self.boost_active():
            self.boost = {"id": b["id"], "mult": b["mult"], "until": self.mono() + left, "at": self._ends(left)}
            self._boost_field("crop", self.boost)
            done.append("crop")
        lb = next((x for x in _CARRY_LEVEL_BOOSTS if isinstance(level, dict) and x["mult"] == level.get("mult")), None)
        left = _left_secs(level.get("left"), elapsed, CARRY_LEVEL_MAX_SECS) if lb else 0
        if left > 0 and not self.lboost_active():
            self.lboost = {"mult": lb["mult"], "until": self.mono() + left, "at": self._ends(left)}
            self._boost_field("level", self.lboost)
            done.append("level")
        return done

    def pay_gems(self, n):
        """보석 n개를 씁니다 (닉네임 바꾸기처럼 다른 곳에서 이미 끝난 일의 값). 가진 것보다 많으면 가진 만큼만 빼고
        0 아래로 내리지 않습니다. 실제로 뺀 수를 돌려줍니다. 살 수 있는지는 부르는 쪽이 먼저 봅니다."""
        if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            return 0
        paid = min(n, max(0, self.gems))
        self.gems -= paid
        return paid

    def buy_level_boost(self, mult):
        """보석으로 레벨 부스터 구매. 'ok' 샀음 / 'blocked' 다른 배수가 켜져 있어 못 삼 / None 살 수 없음."""
        lb = next((b for b in LEVEL_BOOSTS if b["mult"] == mult), None)
        if lb is None or self.gems < lb["gems"]:
            return None
        if self.lboost_active() and self.lboost["mult"] != mult:
            return "blocked"
        self.gems -= lb["gems"]
        self.start_level_boost(lb)
        return "ok"

    # ----- 성장 / 수확 -----
    def grow(self, presses):
        """키를 누른 횟수만큼 밭 작물을 키웁니다 (field_crops, 이슈 #217. 부스트 중이면 성장만 배로, 작물 자람 배율도 곱함).
        자동 수확이 켜져 있으면 다 자란 밭 작물을 밭 순서대로 바구니에 담고, 담은 개수를 돌려줍니다.
        바구니가 꽉 차면 담지 못한 작물은 다 자란 채 멈춥니다 (자라지 않음, 팔고 나면 다음 키 입력에서 담김)."""
        presses = presses * self.grow_mult()
        field = self.field_crops()
        for st in field:
            if st["stage"] >= 3:
                continue
            steps = CROP_BY_NAME[st["id"]]["steps"]
            st["progress"] += presses
            while st["stage"] < 3 and st["progress"] >= steps[st["stage"]]:
                st["progress"] -= steps[st["stage"]]
                st["stage"] += 1
            if st["stage"] >= 3:
                st["progress"] = 0.0
        harvested = 0
        if self.farm["auto"]:
            for st in field:
                if st["stage"] >= 3 and isinstance(self.harvest(st["id"]), int):
                    self.auto_count[st["id"]] = self.auto_count.get(st["id"], 0) + 1
                    harvested += 1
        return harvested

    def harvest(self, name):
        """다 자란 작물을 수확해 바구니에 담습니다. 담긴 값(수확 코인 배율 반영, 코인에는 아직 안 더함)을 돌려주고,
        수확할 게 없으면(다 자라지 않음, 표에 없는 작물) None, 바구니가 꽉 찼으면 'full' (작물은 다 자란 채 그대로)."""
        st = self.crop_state(name)
        if st is None or st["stage"] < 3:
            return None
        if self.basket_free() <= 0:
            return "full"
        value = self._store(st)
        st["stage"] = 0           # 수확하면 바로 다시 자라기 시작합니다
        st["progress"] = 0.0
        return value

    # ----- 상점 (코인) -----
    def price_for(self, act, arg=None):
        """값 (살 수 없으면 None). 작물·스킨·효과·글꼴은 지금 표(내장 + 서버 콘텐츠)의 가격이고,
        표에 없거나 숨긴 것(core/content.py 의 sellable)은 살 수 없습니다. 이미 산 것에는 가격이 바뀌어도 영향 없음."""
        f = self.farm
        if act == "crop":
            return None if self.crop_state(arg) or not sellable("crop", arg) else CROP_BY_NAME[arg]["price"]
        if act == "level":
            st = self.crop_state(arg)
            if st is None:
                return None
            levels = CROP_BY_NAME[arg]["levels"]
            if st["level"] >= len(levels):
                return None
            return levels[st["level"]][1]       # 다음 레벨로 올리는 비용
        if act == "auto":
            return None if f["auto"] else AUTO_PRICE
        if act == "basket":
            return self.basket_price()
        if act == "skin":
            return None if arg in f["skins"] or not sellable("skin", arg) else SKIN_BY_ID[arg]["price"]
        if act == "effect":
            return None if arg in f.get("effects", []) or not sellable("effect", arg) else EFFECT_BY_ID[arg]["price"]
        if act == "font":
            if arg in f["fonts"] or not sellable("font", arg) or not FONT_BY_ID[arg]["ok"]:     # 산 글꼴 / 파일이 없는 글꼴은 못 삼
                return None
            return FONT_BY_ID[arg]["price"]
        if act == "boost":
            if self.boost_active() or arg not in BOOST_BY_ID:              # 사용 중엔 못 삼, 없앤 부스트(b5)도 못 삼
                return None
            return self.boost_price(arg)
        return None

    def buy(self, act, arg=None):
        """코인으로 구매. 샀으면 True. 코인 차감과 데이터 변경까지만 하고, 화면 반영은 App이 합니다."""
        price = self.price_for(act, arg)
        if price is None or self.farm["coins"] < price:
            return False
        if act == "crop" and level_of(self.exp) < CROP_BY_NAME[arg]["unlock"]:
            return False
        self.farm["coins"] -= price
        self._give(act, arg)
        return True

    def _give(self, act, arg=None):
        """산 것(또는 우편으로 받은 것)을 농장에 넣음. 값 확인과 차감은 부른 쪽이 함 (buy, grant)."""
        if act == "crop":
            self.farm["crops"].append(new_crop(arg))
            if len(self.farm["field"]) < FIELD_MAX and arg not in self.farm["field"]:
                self.farm["field"].append(arg)  # 밭이 6칸보다 적으면 새 작물은 자동으로 밭에 (이슈 #217)
        elif act == "level":
            self.crop_state(arg)["level"] += 1
        elif act == "auto":
            self.farm["auto"] = True
            self._quest_seen("auto")            # 도전과제 '자동 수확을 구매함' (자동 수확을 잃어도 남음)
        elif act == "basket":
            self.farm["basket"]["cap"] += BASKET_STEP
        elif act == "skin":
            self.farm["skins"].append(arg)
            self._drop_rent("skin", arg)        # 기간 중에 영구로 사면 기간제 표시는 지움 (값은 영구 값 그대로)
        elif act == "font":
            self.farm["fonts"].append(arg)
        elif act == "effect":
            self.farm.setdefault("effects", []).append(arg)
            self._drop_rent("effect", arg)
        elif act == "boost":
            self.start_boost(arg)
        elif act == "slot":
            self.farm["animal_slots"] += 1
        elif act == "walk_slot":
            self.farm["walk_slots"] += 1

    # ----- 기간제 스킨·효과 (농장 'rent', 이슈 #159) -----
    # 끝나는 시각은 wall()(PC 는 서버 시각 추정값) 기준 정수 초. 기간 중인지는 늘 지금 시각으로 보므로, 끝난 칸이 남아 있어도
    # 가진 것으로 보지 않습니다. 이 앱이 켜 있는 동안 끝나는 순간을 본 것만 pop_ended_rent 가 칸에서 빼고 고른 스킨을 기본으로 돌립니다.
    def rent_left(self, kind, id):
        """기간제 id 의 남은 초 (기간 중이 아니면 0)"""
        until = rent_until(self.farm, kind, id)
        return max(0.0, until - self.wall()) if until is not None else 0.0

    def rented(self, kind, id):
        """기간제로 지금 기간 중인지 (영구로 가졌으면 False)"""
        return id not in self.farm.get(RENT_LIST.get(kind, ""), ()) and rent_active(self.farm, kind, id, self.wall())

    def owns(self, kind, id):
        """그 스킨·효과를 지금 쓸 수 있는지: 영구로 가졌거나 기간 중 (기본 스킨은 늘)"""
        if kind == "skin" and id == DEFAULT_SKIN:
            return True
        return id in self.farm.get(RENT_LIST[kind], ()) or rent_active(self.farm, kind, id, self.wall())

    def owned_ids(self, kind):
        """지금 쓸 수 있는 스킨·효과 id 목록 (영구 + 기간 중인 기간제, core/farm.py 의 owned_looks)"""
        return owned_looks(self.farm, kind, self.wall())

    def skin_id(self):
        """화면에 입힐 스킨: 고른 스킨이 기간제로 끝났으면 기본 스킨 (core/farm.py 의 look_skin)"""
        return look_skin(self.farm, self.wall())

    def rent_price(self, kind, id):
        """기간제 값 (살 수 없으면 None): 영구로 가진 것, 기간제로 팔지 않는 것(core/content.py 의 rent_price_of)은 None.
        기간 중이어도 값이 있습니다 (또 사면 남은 기간에 RENT_SECS 를 더함)."""
        if kind not in RENT_KINDS or id in self.farm.get(RENT_LIST[kind], ()):
            return None
        return rent_price_of(kind, id)

    def rent(self, kind, id):
        """기간제로 사기 (코인). 기간 중이면 남은 기간에 RENT_SECS 를 더하고, 아니면 지금부터 RENT_SECS. 샀으면 True.
        고르기·저장·알림은 부르는 쪽(Controller)이 합니다."""
        price = self.rent_price(kind, id)
        if price is None or self.farm["coins"] < price:
            return False
        self.farm["coins"] -= price
        now = int(math.floor(self.wall()))
        until = rent_until(self.farm, kind, id)
        start = until if until is not None and until > now else now
        fit_rent(self.farm)[kind][id] = min(start + RENT_SECS, RENT_UNTIL_MAX)
        self._rent_live.add((kind, id))
        return True

    def _drop_rent(self, kind, id):
        fit_rent(self.farm)[kind].pop(id, None)
        self._rent_live.discard((kind, id))

    def _watch_rent(self):
        """지금 농장에서 기간 중인 기간제를 지켜볼 목록에 넣습니다 (만들 때·replace). 이미 끝난 칸은 고치지 않습니다:
        켤 때 지우면 껐다 켠 것만으로 기록이 바뀌어 동기화 충돌이 생기므로(boosts 와 같은 까닭) 화면만 기본 모양으로 봅니다."""
        now = self.wall()
        rent = fit_rent(self.farm)
        self._rent_live = {(k, i) for k in RENT_KINDS for i in rent[k] if rent_active(self.farm, k, i, now)}

    def pop_ended_rent(self):
        """지켜보던 기간제 중 지금 끝난 것을 칸에서 빼고 [(종류, id)] 로 돌려줍니다 (끝난 차례대로가 아니라 종류·id 순).
        그 스킨을 고른 채였으면 고른 스킨을 기본 스킨으로 돌립니다 (효과 켜짐은 창 설정이라 부르는 쪽이 끔). 저장·알림은 부르는 쪽."""
        if not self._rent_live:
            return []
        now = self.wall()
        out = []
        for kind, i in sorted(self._rent_live):
            until = rent_until(self.farm, kind, i)
            if until is not None and until > now:
                continue
            self._rent_live.discard((kind, i))
            if until is None or i in self.farm.get(RENT_LIST[kind], ()):
                continue                                    # 그 사이 영구로 샀거나 칸이 바뀜: 끝난 것이 아님
            del self.farm["rent"][kind][i]
            if kind == "skin" and self.farm.get("skin") == i:
                self.farm["skin"] = DEFAULT_SKIN
            out.append((kind, i))
        return out

    # ----- 우편으로 받는 물건 (운영 우편, 이슈 #69) -----
    def grant_block(self, kind, id=""):
        """그 물건을 지금 한 개 더 받을 수 없는 까닭 (받을 수 있으면 None). 상점 규칙과 같되 값·레벨 조건·숨김은 보지 않음:
        'owned' 이미 가짐, 'max' 최대, 'busy' 다른 부스트(부스터) 사용 중, 'no_crop' 그 작물이 없음(레벨업),
        'unknown' 이 앱이 모르는 것(작물 표에 없는 작물, 없앤 부스트, 모르는 종류)."""
        f = self.farm
        if kind == "animal":
            return None if isinstance(id, str) and _ID_RE.match(id) else "unknown"
        if kind in ("skin", "effect", "font"):
            if not (isinstance(id, str) and _ID_RE.match(id)):
                return "unknown"
            owned = f["skins"] if kind == "skin" else f["fonts"] if kind == "font" else f.get("effects", [])
            return "owned" if id in owned else None
        if kind in ("crop", "level"):
            name = crop_name(id)
            if name is None:
                return "unknown"
            if kind == "crop":
                return "owned" if any(st.get("id") == name for st in f["crops"]) else None
            st = self.crop_state(name)
            if st is None:
                return "no_crop"
            return "max" if st["level"] >= len(CROP_BY_NAME[name]["levels"]) else None
        if kind == "auto":
            return "owned" if f["auto"] else None
        if kind == "basket":
            return "max" if self.basket_price() is None else None
        if kind == "slot":
            return "max" if self.slot_price() is None else None
        if kind == "walk_slot":
            return "max" if self.walk_slot_price() is None else None
        if kind == "boost":
            if id not in BOOST_BY_ID:
                return "unknown"
            return "busy" if self.boost_active() and self.boost["id"] != id else None
        if kind == "lboost":
            lb = level_boost_of(id)
            if lb is None:
                return "unknown"
            return "busy" if self.lboost_active() and self.lboost["mult"] != lb["mult"] else None
        return "unknown"

    def grant(self, items):
        """우편 물건 목록([{"kind", "id", "n"}])을 값 없이 농장에 넣음. 줄마다 {"kind", "id", "n", "got": 실제로 넣은 수,
        "why": 다 넣지 못한 까닭(grant_block) 또는 None} 목록을 돌려줌. 상점에서 사는 것과 같은 길(_give, start_level_boost)이고:
        - 동물: 뽑기처럼 마릿수 +1 씩 (이미 가졌으면 중복이 되고, 중복은 뽑기 창의 교환 규칙 그대로). 이 앱이 모르는 동물(아직 못
          받은 서버 펫)도 기록에 넣음 (농장은 모르는 id 를 지우지 않으므로 펫을 받으면 보임).
        - 스킨·효과·글꼴: 없으면 넣음 (숨긴 것·아직 못 받은 서버 콘텐츠도 id 로 넣음), 이미 가졌으면 'owned'.
        - 작물: 레벨 조건 없이 엶 (이미 가졌으면 'owned', 이 앱 표에 없는 작물이면 'unknown': 작물은 이름으로 저장하므로).
        - 레벨업·바구니·동물 칸: n 번까지 하나씩, 최대에 닿으면 남은 것은 'max'. 자동 수확: 한 번.
        - 작물 부스트: 꺼져 있으면 켜고, 같은 부스트가 켜져 있으면 그 시간만큼 늘림 (n 번), 다른 부스트가 켜져 있으면 'busy'.
          레벨 부스터: 상점과 같이 같은 배수면 늘리고 다른 배수가 켜져 있으면 'busy'. 부스트는 산 것과 같이 농장 'boosts' 칸에 적힘.
        이상한 줄(모르는 종류, n 이 1~100 정수가 아님)은 got 0, why 'unknown'. 저장·알림은 하지 않음."""
        out = []
        for it in items or []:
            kind = it.get("kind") if isinstance(it, dict) else None
            id = it.get("id") if isinstance(it, dict) else None
            n = it.get("n") if isinstance(it, dict) else None
            res = {"kind": kind, "id": id, "n": n, "got": 0, "why": None}
            out.append(res)
            if (kind not in MAIL_ITEM_KINDS or not isinstance(id, str) or isinstance(n, bool) or not isinstance(n, int)
                    or not 1 <= n <= MAIL_ITEM_N_MAX):
                res["why"] = "unknown"
                continue
            for _ in range(1 if kind in MAIL_ITEM_ONE else n):
                why = self.grant_block(kind, id)
                if why:
                    res["why"] = why
                    break
                self._grant_one(kind, id)
                res["got"] += 1
        return out

    def _grant_one(self, kind, id):
        if kind == "animal":
            self.gain_animal(id)
        elif kind in ("crop", "level"):
            self._give(kind, crop_name(id))
        elif kind == "boost":
            if self.boost_active():
                self.extend_boost(BOOST_BY_ID[id]["secs"])
            else:
                self.start_boost(id)
        elif kind == "lboost":
            self.start_level_boost(level_boost_of(id))
        else:
            self._give(kind, id or None)

    # ----- 키 입력 / 클릭 / 초기화 / 스킨·글꼴 선택 -----
    def press(self, n, now=None, times=None):
        """키를 새로 n번 눌렀을 때. 센 횟수(매크로 막기로 자른 뒤)를 돌려줍니다.
        센 만큼만 총 횟수, 경험치(레벨 부스터 중이면 배로), 작물 성장에 들어가고(count_presses), 초당 횟수·최고 기록과
        매크로 의심 판단에는 실제로 누른 횟수가 그대로 들어갑니다.
        now: mono() 눈금의 시각 (생략하면 지금). 벽시계 값을 넣으면 안 됩니다.
        times: 키마다 실제로 누른 시각 (mono 눈금, n 개). Mac 처럼 다른 스레드에서 모아 두었다가 한 번에 넘기는 곳이 줍니다
               (화면 스레드가 잠깐 멈췄다 풀리면 여러 초 동안 누른 것이 한 번에 오므로, 시각이 있어야 1초에 몰아 친 것으로 보지 않음).
        times 없이 FAST_RATE 보다 많이 한 번에 오면 (10ms 마다 보는 Windows 에서는 거의 생기지 않음) 언제 눌렀는지 모르므로
        지난번 입력 뒤부터 지금까지(최대 BATCH_SPREAD_MAX 초)에 고르게 나눠 놓고 봅니다. 사이가 짧으면 그대로 몰아 친 것이 됩니다."""
        n = int(n)
        if n <= 0:
            return 0
        if now is None:
            now = self.mono()
        if times is not None and len(times) == n:
            groups = _group_times(sorted(times))
        elif n > FAST_RATE:
            lo = max(self._input_t, now - BATCH_SPREAD_MAX)
            span = max(0.0, now - lo)
            groups = _group_times([now - span + span * (i + 1) / n for i in range(n)])
        else:
            groups = [(now, n)]
        counted = 0
        for t, k in groups:
            counted += self._take_presses(k, t)
        self.last_press = self.clock()
        self._last_press_mono = max(self._last_press_mono, self._input_t)
        if counted:
            self.count_presses(counted)
        return counted

    def count_presses(self, n):
        """키 입력 n번을 그대로 셉니다 (매크로 막기 없음): 총 횟수, 평생 키 입력, 경험치(레벨 부스터 중이면 배로), 작물 성장.
        자동 수확한 개수를 돌려줍니다. 이 컴퓨터의 키 입력은 press() 를 거쳐 옵니다."""
        self.quest_roll()                       # 오늘 처음 친 키면 하루 시작 값(keys0)을 이 키 전으로 적음
        self.total += n
        self._add_counts(keys=n)
        self._add_exp(n)
        return self.grow(n)

    def _take_presses(self, k, t):
        """t 에 실제로 누른 키 k번을 적고, 그중 셀 수 있는 수를 돌려줍니다 (의심 중이면 0, 아니면 최근 1초에 PRESS_CAP 까지)."""
        t = max(t, self._input_t)                       # 시각이 거꾸로 오면 마지막 시각으로
        self._input_t = t
        self.recent.extend([t] * k)
        sec = math.floor(t)
        secs = self._secs
        if secs and secs[-1][0] == sec:
            before = secs[-1][1]
            secs[-1][1] += k
        else:
            before = 0
            secs.append([sec, k])
        if before <= FAST_RATE < before + k:            # 이 초가 방금 빠른 초가 됨: 의심을 켜는 것은 이때만
            self._fast += 1
            self._trim_secs(sec)
            if self._fast >= SUSPECT_SECONDS:
                self.suspect = True
        if self.check_suspect(t):
            return 0
        cr = self._counted
        while cr and t - cr[0] > 1:
            cr.popleft()
        take = max(0, min(k, PRESS_CAP - len(cr)))
        cr.extend([t] * take)
        return take

    def check_suspect(self, now=None):
        """매크로 의심을 켜거나 풉니다 (키를 누를 때와, 풀리는 것을 보려고 화면 쪽이 0.1초마다 부름). 지금 의심 중이면 True.
        now: mono() 눈금 (생략하면 지금)."""
        if now is None:
            now = self.mono()
        sec = math.floor(now)
        self._trim_secs(sec)
        if self.suspect_pinned:
            self.suspect = True
        elif self.suspect:
            # 지난 CLEAR_SECONDS 초와 지금 초가 모두 빠르지 않으면 풀림 (의심을 켠 초는 빠른 초이므로 그 뒤로 조용한 초가 이어져야 함).
            # 지난 기록(_secs)은 비우지 않습니다: 풀린 뒤 곧 다시 빠르게 치면 최근 SUSPECT_WINDOW 초에 빠른 초가 아직 많으므로
            # 새 빠른 초 하나로 바로 다시 의심합니다 (잠깐 쉬었다 다시 켜는 매크로). 의심을 켜는 것은 빠른 초가 새로 생길 때만이라
            # 쉬는 동안 다시 켜지지는 않습니다.
            calm = True
            for s, raw in reversed(self._secs):
                if s < sec - CLEAR_SECONDS:
                    break
                if raw > FAST_RATE:
                    calm = False
                    break
            if calm:
                self.suspect = False
        return self.suspect

    def _trim_secs(self, sec):
        """SUSPECT_WINDOW 초보다 오래된 1초 칸을 버립니다 (빠른 초 수도 같이)."""
        secs = self._secs
        while secs and secs[0][0] <= sec - SUSPECT_WINDOW:
            if secs.popleft()[1] > FAST_RATE:
                self._fast -= 1

    def pin_suspect(self, on):
        """디버그: 의심 상태를 켜서 붙잡아 두거나(True), 풀고 지난 기록을 비웁니다(False)."""
        self.suspect_pinned = bool(on)
        self.suspect = bool(on)
        if not on:
            self._secs.clear()
            self._fast = 0

    def remote_input(self, presses, clicks=0, gems=0):
        """같이 치는 다른 기기에서 온 키 입력·클릭 '횟수'를 이 기록에 반영합니다 (주 기기만 부름, 어떤 키인지는 원래 모름).
        키 입력은 이 컴퓨터에서 한 번씩 친 것과 같게 셉니다: 총 횟수, 평생 키 입력, 경험치(지금 켜진 레벨 부스터 배수),
        작물 성장(지금 켜진 작물 부스트), 자동 수확(한 번에 많이 와도 다 자랄 때마다 바구니에 담음, 꽉 차면 멈춤). 배율도 이 기기(주 기기)의 것을 씁니다.
        클릭은 평생 클릭에 더하고, 클릭마다 gem_chance() 확률로 보석 1개입니다. 초당 클릭 제한(CLICK_CAP)은 그 기기가 셀 때 이미 걸렀으므로
        여기서는 보지 않고, 한 번에 받는 양만 REMOTE_MAX_PRESSES / REMOTE_MAX_CLICKS 로 자릅니다.
        gems: 같이 치는 기기(폰 흔들기)가 보낸 보석. 확률 없이 그대로 더하고(한 번에 REMOTE_MAX_GEMS 까지), 평생 클릭에는 넣지 않습니다.
        초당 횟수·최고 기록·마지막 입력 시각은 이 컴퓨터에서 친 것만 보여 주므로 바꾸지 않습니다.
        반영한 양 {"presses", "clicks", "gems", "harvested"(실제로 바구니에 담은 수)} 를 돌려줍니다 (gems = 클릭으로 나온 보석 + 받은 보석)."""
        presses = max(0, min(int(presses or 0), REMOTE_MAX_PRESSES))
        clicks = max(0, min(int(clicks or 0), REMOTE_MAX_CLICKS))
        sent_gems = max(0, min(int(gems or 0), REMOTE_MAX_GEMS))
        harvested = 0
        self.quest_roll()                       # 타자 진행도의 하루 시작 값은 이 입력 전 (count_presses 와 같음)
        if presses:
            self.total += presses
            self._add_exp(presses)
            harvested = self._grow_many(presses)
        self._add_counts(keys=presses, clicks=clicks)
        gems = 0
        chance = self.gem_chance()
        for _ in range(clicks):
            if self.rng.random() < chance:
                gems += 1
        gems += sent_gems
        self.earn_gems(gems)
        return {"presses": presses, "clicks": clicks, "gems": gems, "harvested": harvested}

    def _grow_many(self, n):
        """키 n번을 한 번씩 grow(1) 한 것과 같은 결과를 계산으로 냅니다 (n 이 커도 빠름). 자동 수확(바구니에 담은) 개수.
        작물마다 수확이 일어나는 입력 번호(첫 수확, 그 뒤 한 바퀴마다)를 셉니다. 바구니 남은 칸이 그 수보다 적으면
        (입력 번호, 밭 순서) 차례로 앞의 것만 담고, 담지 못한 작물은 처음 막힌 때부터 다 자란 채 멈춥니다 (grow 와 같은 규칙).
        밭 작물만 키웁니다 (field_crops, 이슈 #217)."""
        if not self.farm["auto"]:
            self.grow(n)                        # 자동 수확이 없으면 다 자란 뒤 멈추므로 한 번에 키워도 같음
            return 0
        m = self.grow_mult()
        plans = []                              # 작물마다 (st, steps, 첫 수확 입력 번호, 한 바퀴 입력 수, 수확 횟수)
        for st in self.field_crops():
            steps = CROP_BY_NAME[st["id"]]["steps"]
            cycle = math.ceil(sum(steps) / m)   # 빈 밭 -> 수확 한 바퀴에 드는 입력 수
            if st["stage"] >= 3:                # 다 자란 채 남아 있던 작물: 첫 입력에서 (자라지 않고) 수확
                first = 1
            else:
                need = (steps[st["stage"]] - st["progress"]) + sum(steps[st["stage"] + 1:3])
                first = math.ceil(need / m)     # 다 자라기까지 필요한 입력 수
            count = 0 if first > n else 1 + (n - first) // cycle
            plans.append((st, steps, first, cycle, count))
        free = self.basket_free()
        took = [p[4] for p in plans]
        stuck = [False] * len(plans)
        if sum(took) > free:                    # 칸이 모자람: 차례대로 앞의 free 개만 담음 (꺼내는 수는 free + 작물 수 이하)
            took = [0] * len(plans)
            heap = [(p[2], i) for i, p in enumerate(plans) if p[4]]
            heapq.heapify(heap)
            while heap:
                t, i = heapq.heappop(heap)
                if free > 0:
                    free -= 1
                    took[i] += 1
                    if took[i] < plans[i][4]:
                        heapq.heappush(heap, (t + plans[i][3], i))
                else:
                    stuck[i] = True             # 이 입력에서 다 자랐지만 담지 못함: 끝까지 다 자란 채
        harvested = 0
        for (st, steps, first, cycle, count), h, blocked in zip(plans, took, stuck):
            if blocked:
                st["stage"], st["progress"] = 3, 0.0
            else:
                left = n
                if st["stage"] >= 3:            # 첫 입력에서 수확: 그 뒤는 빈 밭에서 한 바퀴씩
                    st["stage"], st["progress"] = 0, 0.0
                    left -= 1
                    first = cycle
                if left >= first:
                    left = (left - first) % cycle
                    st["stage"], st["progress"] = 0, 0.0
                if left:
                    _advance(st, left * m, steps)
            if h:
                self._store(st, h)
                self.auto_count[st["id"]] = self.auto_count.get(st["id"], 0) + h
                harvested += h
        return harvested

    def idle_secs(self):
        """마지막 키 입력 뒤로 지난 초 (단조 시계)"""
        return max(0.0, self.mono() - self._last_press_mono)

    def update_cps(self, now=None):
        """최근 1초 안의 입력 횟수(초당 횟수)와 최고 기록을 갱신하고 돌려줍니다. now: mono() 눈금 (생략하면 지금)."""
        if now is None:
            now = self.mono()
        while self.recent and now - self.recent[0] > 1:
            self.recent.popleft()
        cps = len(self.recent)
        self.cur_cps = cps
        self.best = max(self.best, cps)
        return cps

    def click(self, now=None):
        """마우스 클릭 1번: 1초에 CLICK_CAP번까지만 세고(센 클릭은 평생 클릭에 더함), 클릭마다 확률로 보석 1개를 얻습니다.
        보석을 얻었으면 True (센 클릭인지는 clicks 가 늘었는지로 봄). now: mono() 눈금의 시각 (생략하면 지금)."""
        if now is None:
            now = self.mono()
        cc = self.click_recent
        while cc and now - cc[0] > 1:
            cc.popleft()
        if len(cc) >= CLICK_CAP:
            return False
        cc.append(now)
        self._add_counts(clicks=1)
        if self.rng.random() < self.gem_chance():
            self.earn_gems(1)
            return True
        return False

    def replace(self, total, farm):
        """기록을 통째로 바꿉니다 (초기화와 불러오기가 같이 씀). 총 횟수와 농장을 넣고,
        저장하지 않는 진행 상태(최고 기록, 최근 입력·클릭, 끝난 부스트 표시, 배율로 모은 소수점 아래)는 처음으로 돌립니다.
        부스트는 새 농장의 'boosts' 칸에서 남은 시간만큼 다시 켭니다 (칸에 없으면 꺼짐, 이슈 #179).
        배율(rates)은 서버에서 받은 값이라 그대로 둡니다.
        (창 설정은 Game 밖이라 그대로. 매크로 막기 상태도 이 컴퓨터의 키 입력 상태라 그대로: 같이 치는 기기가 20초마다
        서버 기록으로 맞춰도 의심이 풀리지 않게)
        평생 횟수(farm 'counts')는 없으면 0으로 만들고, keys 는 total 이상으로 맞춥니다.
        레벨디자인 v1 기록(farm 'table' 없음)이면 v2 표로 옮기고 결과를 table_moved 에 둡니다 (core/farm.py 의 fit_table)."""
        self.total = total
        self.farm = farm
        fit_counts(farm, total)
        fit_arcade(farm)
        fit_basket(farm)
        fit_life(farm)
        fit_quest(farm)
        fit_boosts(farm)
        fit_rent(farm)
        self._watch_rent()                      # 새 농장에서 기간 중인 기간제만 지켜봄 (끝난 것은 칸 그대로, 화면만 기본)
        self.table_moved = fit_table(farm)      # 레벨디자인 v1·v2 기록이면 v3 로 옮김 (불러오기·서버 기록 받기, core/farm.py)
        fit_field(farm)                         # 밭: 회수한 작물은 빼고, 없으면 기본값 (이슈 #217)
        self.best = 0
        self.cur_cps = 0
        self.recent.clear()
        self.click_recent.clear()
        self._load_boosts()
        self.expired = set()
        self._exp_frac = 0.0
        self._coin_frac = {}

    def reset(self):
        """기록 초기화: 총 횟수, 최고 기록, 농장, 부스터를 처음으로."""
        self.replace(0, new_farm())

    # ----- 오락실 우편 보상 (저장과 화면 알림은 부르는 쪽(Controller)이 합니다) -----
    # 판마다 주던 보석과 하루 상한(arcade_left·arcade_reward)은 없앴습니다(이슈 #162). 농장 arcade 의 day·gems·by_game 칸은
    # 예전 앱 호환으로 남겨 두지만 더 세지 않습니다(clean_farm 정리 규칙은 그대로).
    def arcade_bonus(self, reward_id, gems, coins=0):
        """오락실 주간 1~3등 보석(또는 보석·코인만 있는 우편)을 한 번만 더함 (mail_bonus 를 물건 없이). 더했으면 True."""
        return self.mail_bonus(reward_id, gems, coins) is not None

    def mail_bonus(self, reward_id, gems, coins=0, items=()):
        """우편 보상(오락실 주간 1~3등 보석, 운영 우편의 보석·코인·물건)을 한 번만 더합니다.
        번호(reward_id: 오락실은 우편 번호, 운영 우편은 MAIL_KEY_BASE + 우편 번호)를 이미 받았으면 None(더하지 않음).
        받은 번호는 농장 arcade.claimed 에 최근 CLAIMED_KEEP 개만 남깁니다. 번호나 보석·코인 수가 이상해도 None.
        더했으면 물건 결과 목록(grant, 물건이 없으면 빈 목록). 저장·알림은 하지 않습니다."""
        if (isinstance(reward_id, bool) or not isinstance(reward_id, int) or reward_id < 0
                or isinstance(gems, bool) or not isinstance(gems, int) or gems < 0
                or isinstance(coins, bool) or not isinstance(coins, int) or coins < 0):
            return None
        claimed = self.farm["arcade"]["claimed"]
        if reward_id in claimed:
            return None
        claimed.append(reward_id)
        del claimed[:-CLAIMED_KEEP]
        self.earn_gems(gems)
        self.earn_coins(coins)
        return self.grant(items)

    def select_skin(self, skin_id):
        """산 스킨(기간 중인 기간제 포함)을 고릅니다. 못 쓰는 스킨이면 None, 바뀌었으면 True, 이미 그 스킨이면 False."""
        if not self.owns("skin", skin_id) or skin_id not in SKIN_BY_ID:
            return None
        changed = self.farm["skin"] != skin_id
        self.farm["skin"] = skin_id
        return changed

    def select_font(self, font_id):
        """산 글꼴을 고릅니다. 못 쓰는 글꼴이면 None, 바뀌었으면 True, 이미 그 글꼴이면 False."""
        if font_id not in self.farm["fonts"] or font_id not in FONT_BY_ID:
            return None
        changed = self.farm["font"] != font_id
        self.farm["font"] = font_id
        return changed

    # ----- 뽑기 / 동물 칸 (보석) -----
    def buy_slot(self):
        price = self.slot_price()
        if price is None or self.gems < price:
            return False
        self.gems -= price
        self.farm["animal_slots"] += 1
        return True

    def buy_walk_slot(self):
        price = self.walk_slot_price()
        if price is None or self.gems < price:
            return False
        self.gems -= price
        self.farm["walk_slots"] += 1
        return True

    def gacha_cost(self):
        """뽑기 1회 가격(보석): GACHA_COST x 뽑기 가격 배율을 반올림(0.5 는 올림), 1보다 작게 하지 않음.
        화면에 보이는 가격(view/gacha.py)과 실제로 빼는 가격이 모두 이 값입니다."""
        r = self.rates["gacha_cost"]
        if r == 1:
            return GACHA_COST
        return max(1, int(math.floor(GACHA_COST * r + 0.5 + 1e-9)))

    def animal_chance(self):
        """뽑기에서 동물이 나올 확률: 서버 값 gacha_animal 그대로 (기본은 ANIMAL_CHANCE)"""
        return self.rates["gacha_animal"]

    def gacha_gem_chance(self):
        """뽑기에서 보석(GACHA_GEMS개)이 나올 확률: 동물이 안 나온 나머지(1 - 동물 확률)를 코인 : 보석 = COIN_GEM_SPLIT 로 나눈 보석 몫.
        기본 0.8 x 1/8 = 10%. 나머지는 코인입니다."""
        coin, gem = COIN_GEM_SPLIT
        return max(0.0, 1.0 - self.animal_chance()) * gem / (coin + gem)

    def gacha_odds(self):
        """뽑기 결과 확률 (동물, 코인, 보석). 셋을 더하면 1"""
        a, g = self.animal_chance(), self.gacha_gem_chance()
        return a, max(0.0, 1.0 - a - g), g

    def gacha_coins(self, rate=None):
        """뽑기에서 코인이 나왔을 때 받는 코인: 지금 1,000타당 수입 x GACHA_COIN_RATIO x 뽑기 코인 배율 (읽기 쉬운 값으로 반올림).
        rate 를 주면 서버 배율 대신 그 배율로 셉니다 (관리 창 미리보기)."""
        r = self.rates["gacha_coin"] if rate is None else rate
        return round_price(self.income_per_1000() * GACHA_COIN_RATIO * r)

    def _roll(self):
        """보석을 뺀 뒤의 뽑기 한 번. 난수 하나로 [0, 동물) 동물, [1 - 보석, 1) 보석, 그 사이는 코인.
        뽑을 동물이 없으면(모두 숨김) 동물 몫도 코인입니다."""
        r = self.rng.random()
        pool = gacha_pool()                     # 숨긴 펫(서버에서 hidden)은 뽑기에서 빠짐
        if pool and r < self.animal_chance():
            aid = self.rng.choices(pool, weights=[a.get("weight", 1.0) for a in pool])[0]["id"]
            n = self.gain_animal(aid)
            return {"kind": "animal", "id": aid, "count": n}
        if r >= 1.0 - self.gacha_gem_chance():
            self.earn_gems(GACHA_GEMS)
            return {"kind": "gem", "amount": GACHA_GEMS}
        amount = self.gacha_coins()
        self.earn_coins(amount)
        return {"kind": "coin", "amount": amount}

    def do_pull(self):
        """뽑기 1회. 결과 {"kind": "animal", "id", "count"} / {"kind": "coin", "amount"} / {"kind": "gem", "amount"},
        보석이 모자라면 None."""
        res = self.do_pulls(1)
        return res[0] if res else None

    def do_pulls(self, n):
        """뽑기 n회를 한 번에. 가격(gacha_cost x n)이 모자라면 아무것도 바꾸지 않고 None,
        아니면 먼저 다 빼고 1회와 같은 규칙으로 n번 뽑은 결과 목록(뽑은 순서)을 돌려줍니다."""
        n = int(n)
        cost = self.gacha_cost() * n
        if n < 1 or self.gems < cost:
            return None
        self.gems -= cost
        out = [self._roll() for _ in range(n)]
        self._quest_add("gacha", n)             # 일일 퀘스트 '뽑기': 뽑은 횟수 (10연속은 10)
        return out

    def exchange_dups(self):
        """중복 동물을 한 마리씩만 남기고 보석으로 바꿉니다(보상은 dup_reward). 교환한 중복 수를 돌려줍니다."""
        dup = self.dup_count()
        if not dup:
            return 0
        reward = self.dup_reward()
        for k in list(self.farm["animals"]):
            self.farm["animals"][k] = 1         # 평생 얻은 수(life.animals)는 그대로
        self.earn_gems(reward)
        return dup

    def toggle_animal(self, walk, aid):
        """동물을 켜거나 끕니다. walk: True면 작업표시줄 칸(walk_on), False면 화면 안 칸(animal_on).
        켜져 있으면 끄고('off'), 꺼져 있으면 칸이 남았을 때만 켭니다('on', 칸이 가득 찼으면 'full').
        가지지 않은 동물은 켤 수 없습니다(None). 이미 켜져 있던 것은 가지지 않았어도 끌 수 있습니다.
        칸이 가득 찼는데 목록에 없는 동물(화면에 안 보임)이 칸을 차지하고 있으면 그 칸을 비우고 켭니다."""
        on = self.farm["walk_on" if walk else "animal_on"]
        if aid in on:
            on.remove(aid)
            return "off"
        if self.farm["animals"].get(aid, 0) <= 0:
            return None
        slots = self.farm["walk_slots" if walk else "animal_slots"]
        if len(on) >= slots:
            # 목록에서 사라진 펫(이 컴퓨터에 없는 서버 펫 등)이 칸을 차지하고 있으면 그것부터 칸에서 내림 (가진 기록은 그대로)
            on[:] = [k for k in on if k in ANIMAL_BY_ID]
        if len(on) >= slots:
            return "full"
        on.append(aid)
        return "on"
