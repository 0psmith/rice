"""쌀먹 - 게임 상태와 규칙 (Game 클래스). 화면(Qt)을 전혀 모릅니다."""
import random
import time
from collections import deque

from ssalmeok.core.animals import ANIMALS
from ssalmeok.core.balance.boosts import BOOST_BY_ID, CLICK_CAP, GEM_CHANCE, LEVEL_BOOSTS
from ssalmeok.core.balance.cosmetics import EFFECT_BY_ID, FONT_BY_ID, SKIN_BY_ID
from ssalmeok.core.balance.crops import AUTO_PRICE, CROP_BY_NAME
from ssalmeok.core.balance.gacha import (ANIMAL_CHANCE, DUP_GEMS, GACHA_COIN_RATIO, GACHA_COST, SLOT_MAX, SLOT_PRICES,
                                         SLOT_START, WALK_SLOT_MAX, WALK_SLOT_PRICES, WALK_SLOT_START)
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.farm import new_crop, new_farm
from ssalmeok.core.fmt import round_price


class Game:
    """게임 상태와 규칙. 화면(Qt)을 전혀 모르므로 화면 없이 테스트할 수 있습니다.
    - farm: 저장되는 농장 데이터(dict). boost / lboost: 진행 중인 부스트 (저장 안 함)
    - 시간은 clock()으로 받습니다 (테스트 때 가짜 시계를 넣을 수 있음)
    - 부스트가 시간이 다 돼서 끝나면 expired 에 'boost' / 'lboost' 를 적어 둡니다.
      화면 쪽(App)이 pop_expired()로 꺼내 봐서 화면을 고칩니다.
    - 구매·뽑기 등은 성공 여부(또는 결과)만 돌려줍니다. 화면 갱신·저장은 App이 합니다."""

    def __init__(self, farm, clock=time.time, rng=random):
        self.farm = farm
        self.clock = clock
        self.rng = rng                  # 난수 (테스트 때 고정된 값을 넣을 수 있음)
        self.boost = None               # 진행 중인 부스트 {"id","mult","until"}
        self.lboost = None              # 레벨 부스터 {"mult","until"}
        self.expired = set()
        self.total = 0                  # 총 키 입력 횟수 (저장됨)
        self.best = 0                   # 초당 최고 입력 횟수 (저장 안 함)
        self.recent = deque()           # 최근 1초 안의 키 입력 시각
        self.last_press = clock()       # 마지막으로 키를 누른 시각
        self.cur_cps = 0                # 지금 초당 입력 횟수
        self.click_recent = deque()     # 최근 1초 안의 클릭 시각 (초당 CLICK_CAP 제한용)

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

    def pop_expired(self):
        out, self.expired = self.expired, set()
        return out

    def crop_state(self, name):
        for st in self.farm["crops"]:
            if st["id"] == name:
                return st
        return None

    def harvest_coins(self, st):
        return CROP_BY_NAME[st["id"]]["levels"][st["level"] - 1][0]

    def income_per_1000(self):
        """가진 작물이 타자 1,000번 동안 평균으로 버는 코인 (모든 작물 합계)."""
        total = 0.0
        for st in self.farm["crops"]:
            total += self.harvest_coins(st) / sum(CROP_BY_NAME[st["id"]]["steps"]) * 1000
        return total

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
        if self.clock() >= self.boost["until"]:
            self.boost = None
            self.expired.add("boost")
            return False
        return True

    def boost_mult(self):
        return self.boost["mult"] if self.boost_active() else 1

    def lboost_active(self):
        """레벨 부스터가 켜져 있으면 True (시간이 다 됐으면 여기서 끝내고 expired에 적음)."""
        if self.lboost is None:
            return False
        if self.clock() >= self.lboost["until"]:
            self.lboost = None
            self.expired.add("lboost")
            return False
        return True

    def lvl_mult(self):
        return self.lboost["mult"] if self.lboost_active() else 1

    def boost_info(self, kind):
        """(배수, 끝나는 시각) 또는 None. kind: 'crop'(작물) / 'level'(레벨)"""
        if kind == "crop":
            return (self.boost["mult"], self.boost["until"]) if self.boost_active() else None
        return (self.lboost["mult"], self.lboost["until"]) if self.lboost_active() else None

    def start_boost(self, bid):
        b = BOOST_BY_ID[bid]
        self.boost = {"id": bid, "mult": b["mult"], "until": self.clock() + b["secs"]}

    def end_boost(self):
        self.boost = None

    def start_level_boost(self, lb):
        """레벨 부스터를 켭니다. 같은 부스터가 이미 켜져 있으면 남은 시간에 그 부스터의 시간을 더합니다."""
        now = self.clock()
        if self.lboost_active():
            self.lboost["until"] += lb["secs"]
        else:
            self.lboost = {"mult": lb["mult"], "until": now + lb["secs"]}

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
        """키를 누른 횟수만큼 가진 모든 작물을 키웁니다 (부스트 중이면 성장만 배로).
        자동 수확이 켜져 있으면 다 자란 작물을 수확하고, 수확한 개수를 돌려줍니다."""
        presses = presses * self.boost_mult()
        for st in self.farm["crops"]:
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
            for st in self.farm["crops"]:
                if st["stage"] >= 3:
                    self.harvest(st["id"])
                    harvested += 1
        return harvested

    def harvest(self, name):
        """다 자란 작물을 수확합니다. 얻은 코인을 돌려주고, 수확할 게 없으면 None."""
        st = self.crop_state(name)
        if st is None or st["stage"] < 3:
            return None
        coins = self.harvest_coins(st)
        self.farm["coins"] += coins
        st["stage"] = 0           # 수확하면 바로 다시 자라기 시작합니다
        st["progress"] = 0.0
        return coins

    # ----- 상점 (코인) -----
    def price_for(self, act, arg=None):
        f = self.farm
        if act == "crop":
            return None if self.crop_state(arg) else CROP_BY_NAME[arg]["price"]
        if act == "level":
            st = self.crop_state(arg)
            levels = CROP_BY_NAME[arg]["levels"]
            if st is None or st["level"] >= len(levels):
                return None
            return levels[st["level"]][1]       # 다음 레벨로 올리는 비용
        if act == "auto":
            return None if f["auto"] else AUTO_PRICE
        if act == "skin":
            return None if arg in f["skins"] else SKIN_BY_ID[arg]["price"]
        if act == "effect":
            return None if arg in f.get("effects", []) or arg not in EFFECT_BY_ID else EFFECT_BY_ID[arg]["price"]
        if act == "font":
            if arg in f["fonts"] or not FONT_BY_ID[arg]["ok"]:     # 산 글꼴 / 파일이 없는 글꼴은 못 삼
                return None
            return FONT_BY_ID[arg]["price"]
        if act == "boost":
            return None if self.boost_active() else self.boost_price(arg)   # 사용 중엔 못 삼
        return None

    def buy(self, act, arg=None):
        """코인으로 구매. 샀으면 True. 코인 차감과 데이터 변경까지만 하고, 화면 반영은 App이 합니다."""
        price = self.price_for(act, arg)
        if price is None or self.farm["coins"] < price:
            return False
        if act == "crop" and level_of(self.exp) < CROP_BY_NAME[arg]["unlock"]:
            return False
        self.farm["coins"] -= price
        if act == "crop":
            self.farm["crops"].append(new_crop(arg))
        elif act == "level":
            self.crop_state(arg)["level"] += 1
        elif act == "auto":
            self.farm["auto"] = True
        elif act == "skin":
            self.farm["skins"].append(arg)
        elif act == "font":
            self.farm["fonts"].append(arg)
        elif act == "effect":
            self.farm.setdefault("effects", []).append(arg)
        elif act == "boost":
            self.start_boost(arg)
        return True

    # ----- 키 입력 / 클릭 / 초기화 / 스킨·글꼴 선택 -----
    def press(self, n, now):
        """키를 새로 n번 눌렀을 때: 총 횟수, 경험치(레벨 부스터 중이면 배로), 작물 성장. 자동 수확한 개수를 돌려줍니다."""
        self.recent.extend([now] * n)
        self.last_press = now
        self.total += n
        self.exp += n * self.lvl_mult()
        return self.grow(n)

    def update_cps(self, now):
        """최근 1초 안의 입력 횟수(초당 횟수)와 최고 기록을 갱신하고 돌려줍니다."""
        while self.recent and now - self.recent[0] > 1:
            self.recent.popleft()
        cps = len(self.recent)
        self.cur_cps = cps
        self.best = max(self.best, cps)
        return cps

    def click(self, now):
        """마우스 클릭 1번: 1초에 CLICK_CAP번까지만 세고, 클릭마다 확률로 보석 1개를 얻습니다. 보석을 얻었으면 True."""
        cc = self.click_recent
        while cc and now - cc[0] > 1:
            cc.popleft()
        if len(cc) >= CLICK_CAP:
            return False
        cc.append(now)
        if self.rng.random() < GEM_CHANCE:
            self.gems += 1
            return True
        return False

    def replace(self, total, farm):
        """기록을 통째로 바꿉니다 (초기화와 불러오기가 같이 씀). 총 횟수와 농장을 넣고,
        저장하지 않는 진행 상태(최고 기록, 최근 입력·클릭, 부스터, 끝난 부스트 표시)는 처음으로 돌립니다.
        (창 설정은 Game 밖이라 그대로)"""
        self.total = total
        self.farm = farm
        self.best = 0
        self.cur_cps = 0
        self.recent.clear()
        self.click_recent.clear()
        self.boost = None
        self.lboost = None
        self.expired = set()

    def reset(self):
        """기록 초기화: 총 횟수, 최고 기록, 농장, 부스터를 처음으로."""
        self.replace(0, new_farm())

    def select_skin(self, skin_id):
        """산 스킨을 고릅니다. 못 쓰는 스킨이면 None, 바뀌었으면 True, 이미 그 스킨이면 False."""
        if skin_id not in self.farm["skins"] or skin_id not in SKIN_BY_ID:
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

    def do_pull(self):
        """뽑기 1회. 결과 {"kind": "animal", "id", "count"} 또는 {"kind": "coin", "amount"}, 보석이 모자라면 None."""
        if self.gems < GACHA_COST:
            return None
        self.gems -= GACHA_COST
        if ANIMALS and self.rng.random() < ANIMAL_CHANCE:
            aid = self.rng.choices(ANIMALS, weights=[a.get("weight", 1.0) for a in ANIMALS])[0]["id"]
            n = self.farm["animals"].get(aid, 0) + 1
            self.farm["animals"][aid] = n
            return {"kind": "animal", "id": aid, "count": n}
        amount = round_price(self.income_per_1000() * GACHA_COIN_RATIO)
        self.farm["coins"] += amount
        return {"kind": "coin", "amount": amount}

    def exchange_dups(self):
        """중복 동물을 한 마리씩만 남기고 보석으로 바꿉니다(보상은 dup_reward). 교환한 중복 수를 돌려줍니다."""
        dup = self.dup_count()
        if not dup:
            return 0
        reward = self.dup_reward()
        for k in list(self.farm["animals"]):
            self.farm["animals"][k] = 1
        self.gems += reward
        return dup

    def toggle_animal(self, walk, aid):
        """동물을 켜거나 끕니다. walk: True면 작업표시줄 칸(walk_on), False면 화면 안 칸(animal_on).
        켜져 있으면 끄고('off'), 꺼져 있으면 칸이 남았을 때만 켭니다('on', 칸이 가득 찼으면 'full').
        가지지 않은 동물은 켤 수 없습니다(None). 이미 켜져 있던 것은 가지지 않았어도 끌 수 있습니다."""
        on = self.farm["walk_on" if walk else "animal_on"]
        if aid in on:
            on.remove(aid)
            return "off"
        if self.farm["animals"].get(aid, 0) <= 0:
            return None
        if len(on) >= self.farm["walk_slots" if walk else "animal_slots"]:
            return "full"
        on.append(aid)
        return "on"
