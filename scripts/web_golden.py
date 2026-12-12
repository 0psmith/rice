"""웹 버전 규칙 점검용 정답 파일 web/test/golden/*.json 을 파이썬 Game 으로 만듭니다 (docs/plans/2026-12-05-웹-버전.md).
웹(TypeScript)의 게임 규칙은 이 파일들을 그대로 다시 돌려 같은 결과가 나와야 합니다. 정답은 늘 파이썬이 정하고, 웹 쪽이 손으로 고치지 않습니다.
Game 규칙이나 숫자·표를 바꾸면 이 스크립트를 다시 돌려 파일을 새로 만듭니다. scripts/check.py 가 파일이 최신인지 확인합니다.
컴퓨터마다 다른 값은 넣지 않아서 어디서 돌려도 같은 글자가 나옵니다 (장면은 내장 표만 씁니다: 서버 콘텐츠 없음).
사용법:  uv run python scripts/web_golden.py

[파일 모양] 장면 하나 = 파일 하나
  {"name", "start": {"total", "farm"}, "rates": {...} | null, ["hide_animals": true,] "rng": [...], "steps": [...], "after": [...]}
  - start: Game 을 만든 직후의 총 횟수와 농장 (Game 이 평생 횟수 counts 를 맞춘 뒤의 모습)
  - rates: 시작할 때 set_rates 로 넣을 배율 (없으면 null)
  - hide_animals: 있으면(true) 내장 펫을 모두 숨긴 목록으로 돌립니다 (뽑을 동물이 없는 뽑기). 없는 장면이 대부분이고 그때는 줄도 없음
  - rng: 난수 목록. 앞에서부터 차례로 하나씩 꺼내 쓰는 값이고, 장면이 쓰는 만큼만 들어 있습니다 (남지도 모자라지도 않음)
  - steps[i] 를 하나씩 실행하고, 그 직후의 상태를 after[i] = {"total", "farm", "result", "suspect"} 로 남겼습니다.
    result 는 파이썬 함수가 돌려준 값을 JSON 으로 (없으면 null, 튜플은 배열로, dict 는 그대로). suspect 는 매크로 의심 상태(bool)입니다.

[단계 op 와 파이썬 대응]
  press{n, at, times?}   -> Game.press(n, now=at, times=times)      결과: 센 횟수. at 은 단조 시계 눈금의 시각 (아래 '시계').
                            times 가 있으면 키마다 누른 시각 목록 (길이 n). 없으면 Game 이 알아서 나눠 놓습니다.
  count{n}               -> Game.count_presses(n)                   결과: 자동 수확한 개수
  harvest{name}          -> Game.harvest(name)                      결과: 바구니에 담긴 값 / "full"(바구니가 꽉 참) / null
  buy{act, arg}          -> Game.buy(act, arg)                      결과: true/false (auto 는 arg 가 null)
  level_boost{mult}      -> 없앤 레벨 부스터를 값 없이 켬 (Game.start_level_boost, 표는 RETIRED_LEVEL_BOOSTS, 이슈 #215)
                            결과: "ok" / "blocked"(다른 배수가 켜져 있음) / null(그런 배수 없음)
  skin{id} / font{id}    -> Game.select_skin / select_font          결과: true(바뀜) / false(이미 그 스킨·글꼴) / null(가지지 않았거나 표에 없어 못 고름)
  slot / walk_slot       -> Game.buy_slot / buy_walk_slot           결과: true/false
  pull                   -> Game.do_pull()                          결과: {"kind":"animal","id","count"} / {"kind":"coin","amount"} /
                                                                    {"kind":"gem","amount"} / null
  pulls{n}               -> Game.do_pulls(n)                        결과: 뽑은 순서대로 결과 목록 / null (보석이 모자라거나 n < 1)
  odds                   -> Game.gacha_odds()                       결과: [동물, 코인, 보석] 확률 (튜플 -> 배열)
  gacha_coins{rate}      -> Game.gacha_coins(rate)                  결과: 코인 수 (rate 가 null 이면 서버 배율)
  auto_count             -> dict(Game.auto_count)                   결과: {작물 이름: 자동 수확한 횟수} (저장 안 하는 화면용 값)
  exchange               -> Game.exchange_dups()                    결과: 바꾼 중복 수
  toggle{walk, aid}      -> Game.toggle_animal(walk, aid)           결과: "on" / "off" / "full" / null
  rates{rates}           -> Game.set_rates(rates)                   결과: 바뀌었으면 true
  remote{presses, clicks, gems} -> Game.remote_input(...)           결과: {"presses","clicks","gems","harvested"} (그대로)
  wait{secs}             -> 가짜 시계를 secs 만큼 앞으로              결과: null
  season{n}              -> Game.replace(0, farm.season_reset(farm, n))   결과: null (전체 초기화: 새 농장 + 번호)
  clean{data}            -> farm.clean_farm_report(data)            결과: {"farm": 정리한 농장, "problems": [문제 이름]} (Game 은 그대로)
  load{total, data}      -> Game.replace(total, farm.clean_farm(data))    결과: null (저장 파일·서버 기록을 읽어 들이는 것과 같음)
  pay_gems{n}            -> Game.pay_gems(n)                        결과: 실제로 뺀 보석 수 (n 은 정수·글자·참거짓만, 5.0 같은 소수는 넣지 않음)
  sell{name, quest?}     -> Game.sell(name, quest)                  결과: 받은 코인 / null (바구니에 그 작물이 없음).
                            quest 가 없으면 true (일일 퀘스트 '판매'를 셈), false 면 세지 않음 (일괄 판매의 둘째 작물부터)
  quest_roll             -> Game.quest_roll()                       결과: 일일 카운터를 새로 셌으면(날짜가 지남, keys0 내림) true
  basket                 -> 바구니 숫자                              결과: {"used", "cap", "free", "value", "price"}
                            (Game.basket_used / basket_cap / basket_free / basket_value / basket_price, 최대면 price null)
  table_moved            -> Game.table_moved                        결과: 바로 앞 load·season 이 레벨디자인 v1 기록을 v2 로 옮긴 결과
                            {"crops": [회수한 작물], "coins": 환불} / null (이미 옮긴 기록). 웹은 game.tableMoved
  rent{kind, id}         -> Game.rent(kind, id)                     결과: 기간제로 샀으면 true (이슈 #159)
  rent_end               -> Game.pop_ended_rent()                   결과: 끝나서 칸에서 뺀 [[종류, id]]
  field{name}            -> Game.toggle_field(name)              결과: "on" / "off" / "full" / "last" / null (밭 고르기, 이슈 #217)
  income                 -> Game.income_per_1000()              결과: 밭 작물의 1,000타당 코인 (소수, 값으로 비교)
  look{kind, id}         -> 기간제 상태                              결과: {"owns", "rented", "left", "price", "ids", "skin"}
                            (Game.owns / rented / rent_left / rent_price / owned_ids / skin_id)

[시계] 가짜 시계 하나가 Game 의 wall 시계와 단조 시계(mono), 퀘스트 하루 경계(day_clock)를 겸합니다. 0.0 에서 시작하고 wait 가 앞으로만 옮깁니다.
  퀘스트 날짜는 이 시계의 한국 시간 날짜입니다 (0.0 은 1970-01-01, 86400 초를 기다리면 다음 날).
  부스트가 끝나는 때는 이 시계로 잽니다 (buy boost / level_boost 때 시계 + secs 까지). press 의 at 은 이 시계와 별개의
  눈금(매크로 막기가 보는 초 칸)이라 서로 영향이 없습니다.

[난수 ScriptRng] 웹도 같은 것을 만들어 씁니다.
  random()                -> rng 목록의 다음 숫자를 꺼냄 (목록이 끝났는데 또 부르면 오류: 장면이 숫자를 모자라게 준 것)
  choices(pool, weights)  -> 파이썬 3.11 random.choices(population, weights, k=1) 과 똑같이, 하나만 골라 [항목] 으로 돌려줌:
        cum = 누적 합 (weights 앞에서부터 더함: cum[i] = cum[i-1] + weights[i], 부동소수 더하기 그대로)
        total = cum[마지막] + 0.0
        index = bisect_right(cum, random() * total, 0, len(pool) - 1)
              (bisect_right: x 보다 큰 첫 칸의 위치. x 가 cum[i] 와 정확히 같으면 i + 1. hi = len(pool) - 1 로 막혀 있음)
        돌려줄 값 = [pool[index]]
  뽑기 한 번(Game._roll)은 random() 한 번 r 을 꺼내: 뽑을 동물이 있고 r < 동물 확률이면 동물(choices 로 random() 한 번 더),
  아니고 r >= 1 - 보석 확률이면 보석, 그 사이는 코인입니다. 뽑을 동물이 없으면 동물 몫도 코인 (random() 은 그래도 한 번).
  do_pulls(n) 은 가격을 먼저 다 빼고 이것을 n 번, do_pull 은 do_pulls(1) 입니다.
  remote_input 의 클릭은 클릭마다 random() 한 번('< 보석 확률')입니다.

[그 밖의 약속]
  - 글꼴 파일이 있는 내장 글꼴은 화면(Qt)이 등록해 봐야 ok 가 켜지는데, 장면은 등록에 성공한 것으로 보고 돌립니다 (웹은 글꼴을 늘 쓸 수 있음).
  - 숫자는 값으로 비교합니다 (파이썬이 5.0 으로 적어도 TS 의 5 와 같음. 문자열로 비교하지 않음).
  - 농장 dict 는 파이썬이 낸 모양 그대로이고 키 순서는 비교에 쓰지 않습니다. 소수는 파이썬 repr 그대로 (0.0 은 0.0 으로 적힘).
  - 파일은 UTF-8(한글 그대로), 줄바꿈 LF, 끝에 줄바꿈 하나. 단계마다 한 줄이라 바뀐 곳을 찾기 쉽습니다."""
import bisect
import copy
import itertools
import json
import math
import pathlib

from ssalmeok.core import animals, content
from ssalmeok.core.balance.boosts import RETIRED_LEVEL_BOOSTS
from ssalmeok.core.balance.cosmetics import FONT_BY_ID
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.farm import TABLE_VERSION, clean_farm, clean_farm_report, new_crop, new_farm, season_reset
from ssalmeok.core.game import Game

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "web" / "test" / "golden"
HOW = "uv run python scripts/web_golden.py"


# ---------- 난수 ----------
class ScriptRng:
    """정해 둔 숫자를 차례로 내놓는 난수 (모양은 모듈 docstring 의 '난수 ScriptRng')"""

    def __init__(self, numbers):
        self.numbers = list(numbers)
        self.used = 0

    def random(self):
        if self.used >= len(self.numbers):
            raise RuntimeError(f"rng 목록이 모자라요: {len(self.numbers)}개를 다 썼는데 또 불렀어요. 장면에 숫자를 더 주세요")
        v = self.numbers[self.used]
        self.used += 1
        return v

    def choices(self, population, weights=None):
        """random.choices(population, weights, k=1) 와 같음 (CPython 3.11 의 방법 그대로)"""
        n = len(population)
        cum = list(itertools.accumulate(weights))
        total = cum[-1] + 0.0
        return [population[bisect.bisect_right(cum, self.random() * total, 0, n - 1)]]


class Clock:
    """가짜 시계 (wall·mono 겸용). wait 가 앞으로 옮김"""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


# ---------- 장면 짓기 도우미 ----------
def crop(name, level=1, stage=0, progress=0.0):
    c = new_crop(name)
    c.update(level=level, stage=stage, progress=progress)
    return c


def farm_with(**kw):
    """새 농장에 kw 를 덮어씀. 작물을 주고 밭(field)은 안 주면 밭 칸을 빼서 Game 이 기본값(가진 작물 중 표 순서로 앞의 6개)으로 채우게 함"""
    f = new_farm()
    f.update(kw)
    if "crops" in kw and "field" not in kw:
        del f["field"]
    return f


def P(n, at, times=None):
    s = {"op": "press", "n": n, "at": at}
    if times is not None:
        s["times"] = times
    return s


def C(n):
    return {"op": "count", "n": n}


def H(name):
    return {"op": "harvest", "name": name}


def B(act, arg=None):
    return {"op": "buy", "act": act, "arg": arg}


def LB(mult):
    return {"op": "level_boost", "mult": mult}


def SKIN(i):
    return {"op": "skin", "id": i}


def FONT(i):
    return {"op": "font", "id": i}


def TOG(walk, aid):
    return {"op": "toggle", "walk": walk, "aid": aid}


def RATES(**r):
    return {"op": "rates", "rates": r}


def WAIT(secs):
    return {"op": "wait", "secs": secs}


def REMOTE(presses=0, clicks=0, gems=0):
    return {"op": "remote", "presses": presses, "clicks": clicks, "gems": gems}


def PULLS(n):
    return {"op": "pulls", "n": n}


def GCOINS(rate=None):
    return {"op": "gacha_coins", "rate": rate}


PULL = {"op": "pull"}
ODDS = {"op": "odds"}
AUTO = {"op": "auto_count"}
EXCHANGE = {"op": "exchange"}
SLOT = {"op": "slot"}
WALK_SLOT = {"op": "walk_slot"}


def SELL(name, quest=None):
    s = {"op": "sell", "name": name}
    if quest is not None:
        s["quest"] = quest
    return s


ROLL = {"op": "quest_roll"}


def FIELD(name):
    return {"op": "field", "name": name}


INCOME = {"op": "income"}
BASKET = {"op": "basket"}
MOVED = {"op": "table_moved"}


def marked(d):
    """지금 레벨디자인 표시(table = TABLE_VERSION)를 붙인 불러오기용 기록 (표시가 없거나 낮으면 불러올 때 예전 기록으로 보고 옮기므로,
    옮기기가 장면의 뜻이 아니면 붙임)"""
    return dict(d, table=TABLE_VERSION)


def scene(farm, steps, rng=(), rates=None, total=0, hide_animals=False):
    return {"farm": farm, "total": total, "rates": rates, "rng": list(rng), "steps": steps, "hide_animals": hide_animals}


# ---------- 장면 ----------
def crops_grow_harvest():
    """여러 작물이 자라고, 손으로 수확하고, 자동 수확을 사서 한꺼번에 많이 쳐도 다 자랄 때마다 수확하고, 부스트로 자람이 빨라지는 것.
    press 묶음 크기가 다양함: 1, 7, 20 이하 / 21 이상(시각 없이 많이 오면 나눠 놓음) / count 큰 값"""
    farm = farm_with(coins=400000, gems=0, crops=[crop("데이지", 3), crop("쌀"), crop("호두", 2), crop("밤")])
    steps = [
        P(1, 1.0), P(7, 2.0), P(20, 3.0), P(29, 4.5), P(70, 8.0), P(100, 12.0),
        H("데이지"), H("쌀"), H("없는작물"),
        P(250, 30.0), H("데이지"), H("데이지"), H("쌀"),
        C(1), C(299), C(500),
        H("호두"), H("밤"),
        B("auto"), B("auto"),
        C(120), C(1000), P(33, 60.0), C(2000), C(6000),
        B("boost", "b2"), C(100), C(400), WAIT(1801.0), C(100),
        B("boost", "b5"), C(80), C(70), P(45, 100.0), WAIT(181.0), C(60),      # b5(3분 5배)는 없앤 부스트라 못 삼
        C(25000), AUTO,
    ]
    return scene(farm, steps)


def macro_cap():
    """1초에 120번을 쳐도 90번까지만 세는 것(시각을 준 경우), 시각 없이 몰려 오는 경우, 센 창이 지나면 다시 세는 것"""
    farm = farm_with(crops=[crop("데이지"), crop("쌀")])
    sec = [10 + i / 120 for i in range(120)]
    sec2 = [11 + i / 120 for i in range(120)]
    steps = [
        P(120, 10.99, sec),                 # 첫 단계: 120번 중 90번만 셈 (total 90)
        P(120, 11.99, sec2),                # 바로 다음 초: 앞 1초 안의 것이 남아 일부만 셈
        P(15, 13.5),                        # 20 이하는 그 시각에 한꺼번에
        P(200, 20.0),                       # 시각 없이 많이 옴: 지난 입력(13.5) 뒤부터 나눠 놓음
        P(100, 20.001),                     # 곧바로 또 몰려 옴: 사이가 짧아 거의 한 순간 -> 90까지만
        P(100, 20.0005),                    # 시각이 거꾸로 오면 마지막 시각으로
        P(5, 22.0),
        P(90, 30.0, [30 + i / 90 for i in range(90)]),
        P(90, 30.99, [30.5 + i / 180 for i in range(90)]),      # 앞 입력과 겹침
        P(0, 31.0), P(-3, 31.0),            # 0 이하는 무시
        P(25, 40.0, [40.0] * 25),           # 같은 시각 25번 (한 묶음)
    ]
    return scene(farm, steps)


def suspect():
    """빠른 입력이 오래 이어지면 의심이 켜지고(그 뒤로는 하나도 안 셈), 조용한 초가 이어지면 풀리고,
    풀린 뒤 곧 다시 빠르게 치면 바로 다시 켜지고, 오래 쉬어 지난 기록이 밀려나면 풀리는 것"""
    farm = farm_with(crops=[crop("데이지"), crop("쌀")])
    steps = [P(30, k + 0.99) for k in range(1, 156)]           # 초마다 30번: 빠른 초 150개가 되는 순간 켜짐
    steps += [P(1, 156.0 + k + 0.5) for k in range(1, 8)]       # 초마다 1번: 5초 조용하면 풀림
    steps += [P(30, 170.5, [170.5] * 30), P(30, 171.5, [171.5] * 30)]      # 바로 다시 빠르게: 다시 켜짐 (지난 빠른 초가 아직 많음)
    steps += [P(1, 175.5), P(1, 400.5), P(1, 401.5)]            # 오래 쉬어 지난 빠른 초가 밀려나고 풀림
    return scene(farm, steps)


def rates_fraction():
    """exp 1.3, coin 0.7, grow 2.5: 경험치·코인의 소수점 아래를 모았다가 1이 되면 더하고, 자람은 소수로 쌓이는 것"""
    farm = farm_with(auto=True, gems=10, crops=[crop("데이지", 2), crop("쌀", 3), crop("호두"), crop("밤", 2)])
    steps = [C(1) for _ in range(8)]
    steps += [C(3), C(40), P(7, 5.0), C(130), H("호두"), C(200), C(1000),
              LB(2), C(10), C(10), C(333),
              REMOTE(presses=1000), REMOTE(presses=77),
              RATES(exp=0.1, coin=0.1, grow=0.1), C(50), C(500), C(5000),
              RATES(exp=99, coin="x", grow=True, gem=-1),                    # 이상한 값은 기본값
              C(10), RATES(exp=1.3, coin=0.7, grow=2.5), RATES(exp=1.3, coin=0.7, grow=2.5),
              C(999), WAIT(301.0), C(60)]
    return scene(farm, steps, rates={"exp": 1.3, "coin": 0.7, "grow": 2.5})


def shop_all():
    """작물·레벨업·자동·부스트·스킨·글꼴·효과 사기 (레벨 부스터는 팔지 않아 level_boost 단계로 값 없이 켬). 레벨이 모자라서 / 코인이 모자라서 / 이미 가져서 / 없어서 못 사는 경우"""
    farm = farm_with(coins=710000, gems=10, exp=667400, crops=[crop("데이지"), crop("쌀")])     # 레벨 150
    steps = [
        B("crop", "고추"),                                                        # 코인은 넉넉하지만 레벨 모자람 (해금 190)
        B("crop", "마늘"), B("crop", "마늘"), B("crop", "오이"), B("crop", "양파"), B("crop", "대파"), B("crop", "시금치"),
        B("crop", "상추"), B("crop", "호박"), B("crop", "별"), B("crop", "구아바"),  # 코인 모자람 / 레벨 모자람 x2 / 표에 없음
        B("level", "데이지"), B("level", "데이지"), B("level", "쌀"), B("level", "마늘"), B("level", "마늘"),
        B("level", "고추"), B("level", "구아바"),                                 # 없는 작물
        B("auto"), B("auto"),
        B("boost", "b2"), B("boost", "b2"), B("boost", "b5"),
        WAIT(1801.0), B("boost", "b5"), WAIT(181.0), B("boost", "b2"),
        LB(2), LB(5), LB(2), LB(99), WAIT(301.0), LB(5), WAIT(301.0), LB(5), LB(2), WAIT(181.0), LB(2),
        B("skin", "blue"), B("skin", "blue"), B("skin", "study"), B("skin", "nope"),
        SKIN("blue"), SKIN("blue"), SKIN("pink"), SKIN("study"), SKIN("nope"),
        B("font", "galmuri"), B("font", "galmuri"), B("font", "nope"), B("font", "default"),
        FONT("galmuri"), FONT("galmuri"), FONT("dohyeon"), FONT("default"),
        B("effect", "rain"), B("effect", "rain"), B("effect", "glow_large"), B("effect", "nope"),
        B("crop", "밤"), B("skin", "green"), B("skin", "xmas_indoor"),
        B("level", "마늘"), B("level", "마늘"), B("level", "마늘"), B("level", "마늘"), B("level", "마늘"),
        B("level", "마늘"), B("level", "마늘"), B("level", "마늘"),       # 코인이 모자라 못 삼
        B("nope", "x"),
    ]
    return scene(farm, steps)


def round_price_half_even():
    """뽑기 코인(1,000타당 수입 x GACHA_COIN_RATIO x 배율)이 정확히 x.5 가 되는 가격: 파이썬 round 는 짝수쪽(10.5 -> 10, 17.5 -> 18).
    웹의 Math.round 는 위쪽(10.5 -> 11)이라 이 장면이 둘을 구별함. 데이지 6레벨(9코인, 300타)만 가진 농장의 1,000타당 수입은 30,
    GACHA_COIN_RATIO 는 1/3 이라 배율 1 이면 10 (레벨디자인 v3). 난수 0.5 는 동물(0.2 미만)도 보석(0.9 이상)도 아닌 코인 자리"""
    farm = farm_with(gems=500)
    farm["crops"][0]["level"] = 6
    rates = [1.05, 1.15, 1.25, 1.45, 1.75, 1.85, 2.05, 2.15]
    steps = []
    for r in rates:
        steps += [RATES(gacha_coin=r, gacha_animal=0.2), PULL, GCOINS(r)]
    return scene(farm, steps, rng=[0.5] * len(rates))


def _boundary_picks():
    """뽑기 고르기에서 난수 x 에 대해 x * 합 이 누적 가중치와 정확히 같아지는 x (bisect_right 의 경계)와 그 바로 아래 값"""
    pool = animals.gacha_pool()
    w = [a.get("weight", 1.0) for a in pool]
    cum = list(itertools.accumulate(w))
    total = cum[-1] + 0.0
    for k in range(5, len(cum) - 1):
        x = cum[k] / total
        if x * total == cum[k]:
            return x, math.nextafter(x, 0.0)
    raise RuntimeError("경계 난수를 찾지 못했어요")


def gacha():
    """뽑기(동물/코인/보석), 중복, 교환, 칸 늘리기, 켜고 끄기. 배율 gacha_cost 1.5(7.5 -> 8), gacha_animal 0.5, gacha_coin 2.
    보석 확률은 0.5 x 1/8 = 0.0625 라서 난수 0.9375 이상이 보석 (0.99)"""
    on, below = _boundary_picks()
    # 뽑기 한 번 = [동물이 나올지 난수, (나오면) 고르는 난수]
    pulls = [
        (0.1, 0.001), (0.2, 0.001), (0.3, 0.001),            # 같은 동물 세 번 (중복)
        (0.9, None), (0.5, None),                            # 코인 (0.5 는 < 0.5 가 아니라서 코인, 0.9 는 보석 자리 아래)
        (0.49, 0.5), (0.0, 0.5),                             # 가운데쯤 같은 동물 두 번
        (0.1, 0.999), (0.1, on), (0.1, below),               # 맨 끝 / 가중치 경계 / 경계 바로 아래
        (0.4, 0.2),
        (0.99, None), (0.01, 0.7),                           # 0.99 는 보석
    ]
    rng = [x for p in pulls for x in p if x is not None]
    farm = farm_with(gems=140, coins=0, crops=[crop("데이지", 4), crop("쌀", 2), crop("호두")])
    steps = [PULL] * len(pulls)
    # 중복 교환과 칸 늘리기 + 켜고 끄기는 뽑은 동물이 정해진 뒤에 gacha_fill 이 채움
    return scene(farm, steps, rng=rng, rates={"gacha_cost": 1.5, "gacha_animal": 0.5, "gacha_coin": 2})


def gacha_fill(sc):
    """gacha 장면의 켜고 끄는 단계를 실제로 뽑힌 동물로 채워 완성 (한 번 돌려 어떤 동물이 나왔는지 보고 정함)"""
    first = run(sc, name="_probe")
    got = [a["result"]["id"] for s, a in zip(sc["steps"], first["after"])
           if s["op"] == "pull" and a["result"] and a["result"]["kind"] == "animal"]
    ids = []
    for g in got:
        if g not in ids:
            ids.append(g)
    a1, a2, a3, a4 = ids[0], ids[1], ids[2], ids[3]
    sc["steps"] += [
        EXCHANGE, EXCHANGE,                                                   # 중복을 한 마리씩 남기고 보석으로, 두 번째는 바꿀 게 없음
        TOG(False, a1), TOG(False, a2), TOG(False, a3), TOG(False, a4),      # 화면 칸 3개: 네 번째는 가득 참
        SLOT, SLOT, SLOT, TOG(False, a4), TOG(False, a1), TOG(False, a1), TOG(False, "nobody"),
        TOG(True, a2), TOG(True, a3),                                         # 작업표시줄 칸 1개: 두 번째는 가득 참
        WALK_SLOT, WALK_SLOT, TOG(True, a3), TOG(True, a4), TOG(True, a2), TOG(True, "nobody"),
        PULL, PULL, PULL, PULL, PULL, PULL, PULL, PULL, PULL, PULL, PULL, PULL,      # 보석이 바닥나면 null
    ]
    sc["rng"] += [0.1, 0.5] * 12
    return sc


def remote_gems():
    """같이 치는 기기에서 온 키 입력·클릭·보석 반영: 자동 수확, 클릭마다 보석 확률(난수), 받은 보석 그대로, 한 번에 받는 상한"""
    farm = farm_with(auto=True, gems=3, crops=[crop("데이지"), crop("쌀", 2), crop("호두"), crop("밤")])
    n_clicks = 200 + 100 + 50 + 30 + 30
    rng = [0.005 if i % 37 == 0 else (0.019 if i % 53 == 0 else 0.5) for i in range(n_clicks)]
    steps = [
        REMOTE(presses=1500), REMOTE(presses=300, clicks=200), REMOTE(gems=5), REMOTE(gems=5000),
        REMOTE(presses=2_000_000), REMOTE(presses=-4, clicks=-9, gems=-3), REMOTE(presses=None, clicks=None, gems=None),
        RATES(gem=5), REMOTE(clicks=100, gems=2),
        RATES(gem=10, grow=3, exp=2, coin=1.5), REMOTE(presses=999, clicks=50, gems=1),
        B("boost", "b2"), LB(2), REMOTE(presses=500, clicks=30),
        RATES(gem=0.1), REMOTE(presses=10, clicks=30, gems=0), AUTO,
    ]
    return scene(farm, steps, rng=rng)


def season_reset_scene():
    """관리자 전체 초기화(ADR 0007): 농장이 통째로 새 농장(new_farm)이 되고 번호(season)만 남음. 보석·동물·스킨·평생 횟수·dev 도 처음으로,
    총 횟수·부스트·모은 소수점은 0. 예전 기록의 프레스티지 칸(prestige)은 문제 없이 빠짐"""
    farm = farm_with(coins=12345, gems=9, exp=777, auto=True, skins=["green", "blue", "neon_x"], skin="blue", effects=["rain", "hail"],
                     fonts=["default", "galmuri"], font="galmuri", animals={"cat": 2, "dog": 1}, animal_slots=5,
                     animal_on=["cat"], walk_slots=2, walk_on=["dog"], season=3, dev="debug",
                     crops=[crop("데이지", 5, 2, 10.0), crop("쌀", 2), crop("호두", 3, 1, 40.0)],
                     counts={"keys": 5000, "clicks": 321})
    steps = [{"op": "clean", "data": dict(farm, prestige={"n": 4, "last": {"season": 3, "level": 412, "coins": 6003240, "gems": 0}})},
             C(100), B("boost", "b2"), LB(2),
             {"op": "season", "n": 4},
             C(50), C(10), {"op": "season", "n": 4}, {"op": "season", "n": 0}, C(30), {"op": "season", "n": 2}, REMOTE(presses=10)]
    return scene(farm, steps, rates={"exp": 1.3})


def unknown_ids():
    """서버 콘텐츠를 아직 못 받은 기록(모르는 작물·스킨·글꼴·효과·동물, dev)은 규칙을 돌려도 지워지거나 바뀌지 않음.
    모르는 작물은 자라지도 수확되지도 않고, 모르는 스킨·글꼴은 못 고름"""
    farm = farm_with(
        coins=1000, gems=1, dev="edited", skins=["green", "neon_x"], skin="neon_x", effects=["hail"],
        fonts=["default", "mystery"], font="mystery", animals={"cat": 1, "ghost_cat": 2}, animal_slots=3,
        animal_on=["ghost_cat", "ghost_dog", "ghost_cat2"], walk_on=["ghost_cat"],
        crops=[crop("데이지"), crop("구아바", 3, 1, 5.0), crop("쌀")])
    steps = [
        C(500), H("구아바"), B("crop", "구아바"), B("level", "구아바"), B("skin", "neon_x"), B("effect", "hail"), B("font", "mystery"),
        SKIN("neon_x"), FONT("mystery"), SKIN("green"),
        TOG(False, "cat"),                  # 칸이 가득 차서 모르는 동물을 칸에서 내리고 켬
        TOG(False, "ghost_cat"), TOG(False, "ghost_cat"), TOG(False, "ghost_dog"),
        TOG(True, "cat"), TOG(True, "ghost_cat"),
        EXCHANGE, EXCHANGE,
        REMOTE(presses=200), P(40, 5.0), C(1000),
    ]
    return scene(farm, steps)


def gacha_multi():
    """10연속 뽑기(do_pulls): 가격을 먼저 다 빼고 한 번씩 뽑음. 동물·코인·보석이 섞인 결과, 확률 경계(동물 0.2 / 보석 0.9),
    보석이 모자라거나 n < 1 이면 아무것도 바뀌지 않음, 뽑기 확률(gacha_odds)과 코인(gacha_coins, 배율을 따로 주기), 배율을 바꾼 뒤.
    난수는 단계마다 따로 적음: 동물이 나오는 칸(A) 바로 뒤의 수는 어느 동물인지 고르는 난수"""
    below_animal = math.nextafter(0.2, 0.0)              # 동물 확률 바로 아래: 동물
    below_gem = math.nextafter(0.9, 0.0)                 # 보석 자리(1 - 0.1) 바로 아래: 코인
    farm = farm_with(gems=113, coins=0, crops=[crop("데이지", 4), crop("쌀", 2), crop("호두")])
    plan = [
        (ODDS, []), (GCOINS(), []), (GCOINS(2.5), []), (GCOINS(0.1), []),
        # 10연속 (가격 50): A, 코인, 보석, 보석(경계 0.9), 코인(경계 바로 아래), 코인(동물 경계 0.2), A(바로 아래), A(0), 코인, 코인
        (PULLS(10), [0.05, 0.3, 0.5, 0.95, 0.9, below_gem, 0.2, below_animal, 0.999, 0.0, 0.0, 0.6, 0.85]),
        (PULLS(10), [0.99, 0.1, 0.4, 0.89, 0.3, 0.7, 0.91, 0.15, 0.6, 0.45, 0.25, 0.8]),
        (PULLS(10), []), (PULLS(0), []), (PULLS(-2), []),        # 보석 모자람 / n < 1: 아무것도 안 바뀜
        (PULL, [0.5]), (PULL, [0.92]), (PULL, [0.1, 0.55]), (PULL, []),     # 코인, 보석, A, 모자람
        (RATES(gacha_cost=1.5, gacha_animal=0.6, gacha_coin=3), []), (ODDS, []), (GCOINS(), []), (GCOINS(1), []),
        (REMOTE(gems=100), []), (EXCHANGE, []),
        (PULLS(3), [0.59, 0.5, 0.6, 0.97]),                      # 가격 8 x 3: A, 코인, 보석 (보석 자리 0.95)
        (RATES(gacha_animal=1.0), []), (ODDS, []),               # 동물 확률 1: 보석 확률 0
        (PULLS(2), [0.999, 0.25, 0.0, 0.75]),
        (RATES(gacha_animal=0.01, gacha_cost=0.1), []), (ODDS, []),         # 가격 1, 보석 0.99/8
        (PULLS(10), [0.005, 0.5, 0.01, 0.2, 0.876, 0.8763, 0.9, 0.99, 0.3, 0.123, 0.0099, 0.7]),
    ]
    steps = [st for st, _ in plan]
    rng = [x for _, xs in plan for x in xs]
    return scene(farm, steps, rng=rng)


def gacha_empty_pool():
    """뽑을 동물이 없을 때(내장 펫을 모두 숨김): 동물 몫도 코인이고 난수는 그래도 한 번씩, 보석 자리는 그대로.
    gacha_odds 는 펫 목록을 보지 않으므로 그대로 (0.2, 0.7, 0.1)"""
    farm = farm_with(gems=70, coins=0, crops=[crop("데이지", 2), crop("쌀")])
    plan = [
        (ODDS, []), (PULL, [0.0]), (PULL, [0.19]), (PULL, [0.95]),
        (PULLS(10), [0.05, 0.5, 0.9, 0.89, 0.1, 0.999, 0.2, 0.3, 0.91, 0.0]),
        (PULLS(1), [0.92]), (PULLS(2), []),
    ]
    steps = [st for st, _ in plan]
    rng = [x for _, xs in plan for x in xs]
    return scene(farm, steps, rng=rng, hide_animals=True)


def farm_arcade():
    """농장 오락실 셈의 게임별 칸(arcade.by_game) 정리와 유지, 보석 쓰기(pay_gems).
    by_game 이 있을 때(그대로), 없을 때(예전 기록: word_rain 이 gems 만큼 번 것으로 채움, 문제 아님), 망가졌을 때(채우고 문제),
    gems 보다 클 때(gems 로 줄임, 문제 아님), 이상한 키·값(그 칸만 빼고 문제). 웹이 이 칸을 지우면 웹이 올린 기록이 PC 의 셈을 지우므로
    읽어 들인 뒤 규칙을 돌려도 그대로 남는지, 전체 초기화로 처음이 되는지 봄"""
    day = "2026-12-05"
    ok = {"day": day, "gems": 12, "claimed": [3], "by_game": {"whack": 7, "word_rain": 5}}
    cases = [
        {"arcade": ok},
        {"arcade": {"day": day, "gems": 12, "claimed": []}},                          # 예전 기록 (by_game 없음)
        {"arcade": {"day": day, "gems": 12, "claimed": [], "by_game": "oops"}},       # 망가짐
        {"arcade": {"day": "", "gems": 0, "claimed": [], "by_game": [1]}},
        {"arcade": {"day": day, "gems": 5, "by_game": None}},
        {"arcade": {"day": day, "gems": 5, "by_game": 5}},
        {"arcade": {"day": "", "gems": 4, "claimed": [], "by_game": {"whack": 9}}},  # gems 보다 큼: 줄임
        {"arcade": {"day": "", "gems": 4, "claimed": [],
                    "by_game": {"whack": -1, "Bad Id": 3, "word_rain": 2.5, "x": 5}}},
        {"arcade": {"day": day, "gems": 10000, "by_game": {
            "_x": 1, "9a": 1, "a" * 33: 1, "b" + "c" * 31: 2, "Whack": 1, "w-r": 1, "whack2": True, "s": "3", "n": None,
            "big": 10001, "top": 10000, "f": 3.0, "z": 0, "constructor": 4, "__proto__": 6, "toString": 1}}},
        {"arcade": {"gems": -3, "day": 5, "claimed": ["x", 2]}},                      # gems 망가짐 + by_game 없음: 0 으로 채움
        {"arcade": {"day": "12/05", "gems": 2, "by_game": {"whack": 1}}},
        {"arcade": {}}, {"arcade": None}, {"arcade": "x"}, {},
        {"arcade": {"day": day, "gems": 3, "claimed": [], "by_game": {}}},
    ]
    old = {"coins": 100, "gems": 40, "arcade": {"day": day, "gems": 12, "claimed": [1]}}
    steps = [{"op": "clean", "data": c} for c in cases] + [
        {"op": "load", "total": 30, "data": old}, C(20), {"op": "pay_gems", "n": 10},
        {"op": "load", "total": 0, "data": {"gems": 9, "arcade": ok}}, C(5),
        {"op": "pay_gems", "n": 3}, {"op": "pay_gems", "n": 0}, {"op": "pay_gems", "n": -2}, {"op": "pay_gems", "n": True},
        {"op": "pay_gems", "n": "3"}, {"op": "pay_gems", "n": None}, {"op": "pay_gems", "n": 100}, {"op": "pay_gems", "n": 1},
        {"op": "season", "n": 2},
    ]
    return scene(new_farm(), steps)


def _basket_of(n, name="쌀", level="1", coins_each=10):
    """작물 하나가 n개 담긴 바구니 crops 칸 (불러오기 장면용)"""
    return {name: {"n": {level: n}, "coins": n * coins_each}}


def basket_rules():
    """바구니 (이슈 #31): 손으로 수확하면 코인이 아니라 바구니에 담기고(값은 수확할 때의 레벨 x 수확 코인 배율), 꽉 차면 'full' 로
    작물은 다 자란 채 남음. 자동 수확(grow: 키 한 번씩 / remote_input: 한꺼번에 계산)도 꽉 차면 멈추고, 칸이 모자라면 (입력 번호, 작물 순서)
    차례로 앞의 것만 담음(처음부터 다 자란 작물끼리 같은 때면 작물 순서). 팔기(작물마다 한꺼번에, 표에 없는 작물도), 칸 늘리기(가격표 끝까지,
    최대에서 못 삼), 레벨을 올려도 이미 담긴 값은 그대로, 수확 코인 배율의 소수점 아래는 작물마다 따로 모음, 전체 초기화로 바구니가 처음으로"""
    farm = farm_with(coins=10 ** 6, crops=[crop("데이지", 3), crop("쌀", 1), crop("호두", 2)])
    near_full = marked({"coins": 3 * 10 ** 8, "auto": False, "exp": 50000,   # 바구니 칸을 끝까지 늘릴 코인 (합 206,369,300)
                    "crops": [crop("데이지", 3), crop("쌀", 1, 2, 5.0), crop("호두", 2)],
                    "basket": {"cap": 100, "crops": _basket_of(98)}})
    tie = marked({"coins": 0, "auto": True, "crops": [crop("데이지", 1, 3), crop("쌀", 1, 3), crop("호두", 1, 3)],
              "basket": {"cap": 100, "crops": _basket_of(99)}})
    unknown = {"coins": 5, "crops": [crop("데이지")],
               "basket": {"cap": 300, "crops": {"구아바": {"n": {"4": 2}, "coins": 777}, "데이지": {"n": {"1": 3}, "coins": 30}}}}
    steps = [
        BASKET, C(30), H("데이지"), H("쌀"), H("없는작물"), BASKET,
        C(400), H("데이지"), H("쌀"), H("호두"), BASKET,
        B("level", "데이지"), C(450), H("데이지"), BASKET,               # 레벨을 올린 뒤 담긴 것은 새 값, 앞의 것은 그대로
        SELL("데이지"), SELL("데이지"), SELL("없는작물"), BASKET,
        {"op": "load", "total": 1000, "data": near_full}, BASKET,
        C(5000), H("데이지"), H("호두"), H("쌀"), BASKET,              # 98/100: 두 개만 담기고 셋째는 'full'
        C(10), B("auto"), C(1), C(500), AUTO, BASKET,                  # 꽉 참: 자동 수확도 멈춤 (다 자란 채)
        SELL("쌀"), C(1), AUTO, BASKET,                                # 판 뒤 다음 입력에서 담김
        SELL("쌀"), SELL("데이지"), SELL("호두"), BASKET,
        REMOTE(presses=3000), AUTO, BASKET,                            # 한꺼번에(계산으로): 칸이 넉넉해 모두 담김
        SELL("쌀"), SELL("데이지"), SELL("호두"),
        REMOTE(presses=50), AUTO, BASKET,                              # 다 자라기 전: 담긴 것 없음
        {"op": "load", "total": 0, "data": dict(near_full, auto=True, basket={"cap": 100, "crops": _basket_of(95)})},
        REMOTE(presses=3000), AUTO, BASKET,                            # 남은 칸 5: (입력 번호, 작물 순서) 차례로 앞의 5개만
        SELL("쌀"), SELL("데이지"), SELL("호두"),
        REMOTE(presses=1000000), AUTO, BASKET,                         # 아주 많이: 꽉 찰 때까지만
        C(3), BASKET,
    ]
    steps += [B("basket")] * 20 + [BASKET, B("basket"), BASKET]        # 100 -> 2000칸 (19번) 뒤로는 최대라 못 삼
    steps += [
        SELL("쌀"), SELL("데이지"), SELL("호두"), REMOTE(presses=200000), AUTO, BASKET,
        {"op": "load", "total": 0, "data": tie}, BASKET, REMOTE(presses=1), BASKET,     # 셋 다 처음부터 다 자람, 남은 칸 1: 작물 순서로 데이지만
        C(1), BASKET, {"op": "load", "total": 0, "data": tie}, C(1), BASKET,           # 키 한 번씩(grow)도 작물 순서
        {"op": "load", "total": 0, "data": unknown}, BASKET, C(100), SELL("구아바"), SELL("구아바"), BASKET,
        {"op": "load", "total": 0, "data": marked({"coins": 0, "auto": True, "crops": [crop("데이지", 4), crop("쌀", 3)]})},
        RATES(coin=0.7), C(1), C(25), C(300), BASKET, H("쌀"), RATES(coin=1.3), C(500), BASKET,
        REMOTE(presses=777), BASKET, SELL("데이지"), BASKET,
        {"op": "season", "n": 5}, BASKET, C(100), BASKET,             # 전체 초기화: 바구니 내용·칸 모두 처음으로
    ]
    return scene(farm, steps, rates=None)


def farm_basket():
    """농장 바구니(basket) 정리: 없음·망가짐·칸(배수가 아님, 최대보다 큼, 처음보다 작음, 정수가 아님)·작물 이름·n 의 레벨 열쇠와 개수·coins
    범위·담긴 수 합이 BASKET_SANE_MAX 를 넘으면 비움, 표에 없는 작물 이름은 남김. 그 뒤 불러온 기록으로 규칙을 돌리고 전체 초기화"""
    k = lambda n, coins=10: {"n": n, "coins": coins}        # noqa: E731
    long40 = "가" * 40
    emoji40 = "\U0001f600" * 40
    cases = [{}, {"basket": None}, {"basket": "x"}, {"basket": [1]}, {"basket": {}}, {"basket": {"crops": {}}}]
    cases += [{"basket": {"cap": c, "crops": {}}} for c in (
        100, 150, 250, 2000, 2100, 5000, 99, 0, -100, 100.0, 1900.0, 200.5, "200", True, False, None, 10 ** 12, 10 ** 13, 1e300, [200])]
    cases += [{"basket": {"cap": 200, "crops": c}} for c in ("x", [], None, 5)]
    cases += [{"basket": {"cap": 200, "crops": {name: k({"1": 2})}}} for name in (
        "", "   ", "\u3000", "\t", long40, long40 + "가", emoji40, emoji40 + "\U0001f600", "구아바", "__proto__", "constructor", "toString", "7")]
    cases += [{"basket": {"cap": 200, "crops": {"쌀": e}}} for e in (
        5, None, [], "x", {}, {"n": {"1": 2}}, {"coins": 3}, k({"1": 2}, -1), k({"1": 2}, 1.5), k({"1": 2}, "3"), k({"1": 2}, True),
        k({"1": 2}, None), k({"1": 2}, 10 ** 12 + 1), k({"1": 2}, 10 ** 12), k({"1": 2}, 0), k({"1": 2}, 7.0),
        {"n": [], "coins": 1}, {"n": "x", "coins": 1}, {"n": None, "coins": 1}, k({}), k({"1": 0, "2": 0}, 50))]
    cases += [{"basket": {"cap": 200, "crops": {"쌀": k({lv: 3})}}} for lv in (
        "0", "01", "1000", "999", "1", "12", "٣", "1٣", "1٣٤", "１", " 1", "1 ", "1\n", "a", "", "1.0", "-1", "+1")]
    cases += [{"basket": {"cap": 200, "crops": {"쌀": k({"2": v})}}} for v in (
        0, -1, 1.5, "2", True, False, None, 3.0, 10 ** 12, 10 ** 12 + 1, [], {})]
    cases += [
        {"basket": {"cap": 200, "crops": {"쌀": k({"1": 2, "x": 1, "3": -1, "5": 4}, 70)}}},        # 이상한 칸만 빼고 남김 (문제)
        {"basket": {"cap": 100, "crops": {"쌀": k({"1": 150}, 1500)}}},                              # 칸보다 많아도 지우지 않음
        {"basket": {"cap": 300, "crops": {"쌀": k({"1": 20000}), "데이지": k({"2": 1})}}},           # 합 20001: 비움
        {"basket": {"cap": 300, "crops": {"쌀": k({"1": 19999}), "데이지": k({"2": 1})}}},           # 합 20000: 그대로
        {"basket": {"cap": 300, "crops": {"쌀": k({"1": 30000}), "": k({"1": 1})}}},                 # 이름 문제 + 너무 많음
        {"basket": {"cap": 250, "crops": {"쌀": k({"1": 2}), "구아바": k({"3": 1}, 99), "밤": 1, "  ": k({"1": 1})}}, "coins": "x"},
        {"basket": {"cap": 200, "crops": {"쌀": k({"1": 2}), "extra": 1}, "junk": True}},             # 모르는 칸은 조용히
    ]
    keep = {"coins": 10, "crops": [crop("데이지")], "basket": {"cap": 500, "crops": {
        "구아바": k({"7": 2}, 900), "__proto__": k({"1": 1}, 5), "데이지": k({"1": 4, "2": 1}, 60)}}}
    steps = [{"op": "clean", "data": c} for c in cases] + [
        {"op": "load", "total": 0, "data": keep}, C(50), BASKET, SELL("__proto__"), BASKET,
        {"op": "load", "total": 0, "data": {"basket": {"cap": 150}}}, BASKET, B("basket"),
        {"op": "load", "total": 0, "data": {"coins": 10 ** 6, "basket": {"cap": 2100}}}, BASKET, B("basket"),
        {"op": "load", "total": 0, "data": keep}, {"op": "season", "n": 3}, BASKET,
    ]
    return scene(new_farm(), steps)


def farm_life():
    """평생 누적(life, 이슈 #152): 정리 규칙(없음·망가짐·칸마다 이상한 값·모르는 칸·표에 없는 이름은 남김·0 은 뺌), 예전 기록(항목 없음)을
    읽으면 동물은 지금 가진 수부터(fit_life), 그 뒤 손·자동·같이 치는 기기 수확(바구니에 담은 것만, 꽉 차면 세지 않음), 판매 코인,
    뽑기(동물·코인·보석), 중복 교환 보석, 같이 치는 기기 보석이 쌓이고, 쓴 것은 빼지 않으며 전체 초기화로 처음으로"""
    long40 = "가" * 40
    cases = [{}, {"life": None}, {"life": "x"}, {"life": [1]}, {"life": {}},
             {"life": {"harvest": "x", "animals": [], "coins": -1, "gems": 1.5}},
             {"life": {"harvest": None, "animals": None, "coins": None, "gems": True}},
             {"life": {"coins": 10 ** 12, "gems": 10 ** 12 + 1}},
             {"life": {"coins": 7.0, "gems": "3", "junk": 5}},
             {"life": {"harvest": {"쌀": 3, "구아바": 9, "": 1, "  ": 2, long40: 1, long40 + "가": 1, "__proto__": 4, "데이지": 0},
                       "animals": {"cat": 2, "ghost": 5, "": 1, "dog": 0, "x": -1, "y": 2.5, "z": "3", "constructor": 1, "w": True}}},
             {"life": {"harvest": {"쌀": 10 ** 12 + 1, "데이지": None}, "animals": {"cat": 10 ** 12}}},
             {"animals": {"cat": 3}, "life": {"animals": {"cat": 1}}}]
    old = marked({"coins": 10 ** 6, "gems": 200, "auto": False, "animals": {"cat": 3, "ghost_cat": 2},
              "crops": [crop("데이지", 2), crop("쌀"), crop("호두")], "basket": {"cap": 100, "crops": _basket_of(98)}})
    plan = [
        (C(5000), []), (H("데이지"), []), (H("쌀"), []), (H("호두"), []),          # 98/100: 둘만 담기고 셋째는 꽉 참 (세지 않음)
        (SELL("쌀"), []), (SELL("데이지"), []), (H("호두"), []),
        (B("auto"), []), (C(3000), []), (REMOTE(presses=5000, clicks=20, gems=3), [0.5] * 20),
        (PULLS(10), [0.05, 0.3, 0.1, 0.5, 0.95, 0.15, 0.0, 0.85, 0.99, 0.6, 0.12, 0.3, 0.97, 0.5]),  # 동물 4 (중복 포함)·보석 3·코인 3
        (EXCHANGE, []), (EXCHANGE, []), (LB(2), []),                                 # 쓴 보석은 빼지 않음
        ({"op": "season", "n": 2}, []), (C(10), []),
        ({"op": "load", "total": 0, "data": {"gems": 10, "animals": {"cat": 4},
                                             "life": {"animals": {"cat": 9, "dog": 2}, "coins": 5}}}, []),
        (PULL, [0.1, 0.0]),
    ]
    steps = [{"op": "clean", "data": c} for c in cases] + [{"op": "load", "total": 500, "data": old}] + [st for st, _ in plan]
    rng = [x for _, xs in plan for x in xs]
    return scene(new_farm(), steps, rng=rng)


def farm_boosts():
    """진행 중인 부스트(boosts, 이슈 #179): 정리 규칙(없음·망가짐·칸마다 이상한 값·모르는 칸, 모르는 id·끝난 것도 모양이 맞으면 남김),
    사면 끝나는 시각(정수 초)이 적히고 레벨 부스터를 늘리면 그만큼 늘어남, 같은 칸으로 다시 읽으면(새로 고침·서버 기록 받기) 남은 시간만큼
    이어 켜지고 끝나면 칸에서 빠짐, 없앤 부스트(b5·레벨 5배)도 남은 시간까지, 레벨 부스터 남은 시간은 하루까지, 모르는 id·배수는 켜지 않고
    칸은 그대로, 다시 사면 덮어씀, 전체 초기화로 처음으로"""
    cases = [{}, {"boosts": None}, {"boosts": "x"}, {"boosts": []}, {"boosts": {}},
             {"boosts": {"crop": {"id": "b2", "until": 1800}, "level": {"mult": 2, "until": 300.7}, "junk": 1}},
             {"boosts": {"crop": {"id": "B2!", "until": 1}, "level": {"mult": 0, "until": 1}}},
             {"boosts": {"crop": {"id": "b2", "until": "1"}, "level": {"mult": True, "until": 1}}},
             {"boosts": {"crop": {"id": "b2", "until": -1}, "level": {"mult": 2, "until": 10 ** 11 + 1}}},
             {"boosts": {"crop": None, "level": "x"}},
             {"boosts": {"crop": {"id": "nope", "until": 5}, "level": {"mult": 2.5, "until": 5}}}]
    crops = [crop("데이지"), crop("쌀")]
    base = {"coins": 10 ** 6, "gems": 50, "crops": crops}
    steps = [{"op": "clean", "data": c} for c in cases] + [
        B("boost", "b2"), LB(2), WAIT(100.0), LB(2), C(50),                # 작물 1800, 레벨 300 -> 600
        {"op": "load", "total": 0, "data": dict(base, boosts={"crop": {"id": "b2", "until": 1800},
                                                              "level": {"mult": 2, "until": 600}})},   # 다시 읽음: 그대로 이어짐
        C(50), B("boost", "b2"), WAIT(1000.0), C(10),                       # 켜져 있으면 다시 못 삼 / 레벨 부스터 끝남(1100 > 600)
        WAIT(800.0), C(10),                                                 # 작물 부스트 끝남 (1900 > 1800)
        {"op": "load", "total": 0, "data": dict(base, boosts={"crop": {"id": "b5", "until": 2000},
                                                              "level": {"mult": 5, "until": 1900 + 90000}})},
        C(10), WAIT(150.0), C(10),                                          # 없앤 5배: 남은 100초만 / 레벨 5배는 하루까지
        {"op": "load", "total": 0, "data": dict(base, boosts={"crop": {"id": "nope", "until": 9000},
                                                              "level": {"mult": 3, "until": 9000}})},
        C(10), B("boost", "b2"), LB(2), C(10),                              # 모르는 것은 켜지 않고 칸 그대로, 사면 덮어씀
        {"op": "load", "total": 0, "data": dict(base, boosts={"crop": {"id": "b2", "until": 100}})},   # 이미 끝난 시각
        C(10), {"op": "season", "n": 2}, C(10),
    ]
    return scene(farm_with(**copy.deepcopy(base)), steps)


def farm_table():
    """레벨디자인 v1·v2 기록을 지금 표(v3)로 옮기기 (이슈 #153·#216, core/farm.py 의 fit_table): 표시(table) 정리 규칙, 표시가 없거나 이상한 기록을 불러오면
    새 표로 센 레벨이 새 해금 레벨에 못 미치는 작물(예전 표에도 있던 것, 처음부터 주는 데이지는 빼고)을 회수하고 예전 구입가 + 예전 레벨업 비용을
    돌려줌 (레벨은 예전 표 최고 20 까지로 셈). 해금 레벨에 닿은 작물·예전 표에 없는 작물(보리·감자·모르는 작물)·바구니·칸·자동 수확·평생 코인은
    그대로. 한 번만 (표시가 있으면 그대로), 해금 레벨 경계, 전체 초기화 뒤에도 표시가 있음(새 농장).
    v2 기록(table 2)은 회수·환불 없이 표시만 바뀜 (작물 레벨은 정리가 만렙 20 안으로, 이슈 #216)"""
    lv5 = LEVELS[4]                               # 레벨 5 가 되는 경험치 (쌀 해금, v3)
    cases = [{}, {"table": 2}, {"table": 1}, {"table": 3}, {"table": 10 ** 6}, {"table": 10 ** 6 + 1}, {"table": 0},
             {"table": -1}, {"table": 2.0}, {"table": 2.5}, {"table": "2"}, {"table": True}, {"table": None}, {"table": [2]}]
    old = {"coins": 1000, "exp": LEVELS[24], "auto": True,        # 레벨 25
           "crops": [crop("데이지", 5), crop("쌀", 3, 2, 7.0), crop("호두", 3, 1, 2.0), crop("고구마", 2), crop("별", 45),
                     crop("감자", 2), crop("구아바", 3)],
           "basket": {"cap": 300, "crops": {"호두": {"n": {"3": 2}, "coins": 300}}},
           "life": {"coins": 77, "harvest": {"호두": 2}}}
    steps = [{"op": "clean", "data": c} for c in cases] + [
        {"op": "load", "total": 100, "data": old}, MOVED, BASKET,
        {"op": "load", "total": 100, "data": marked(old)}, MOVED,                 # 표시가 있으면 옮기지 않음
        {"op": "load", "total": 100, "data": dict(old, table="x")}, MOVED,     # 이상한 표시는 없는 것으로
        {"op": "load", "total": 100, "data": dict(old, table=1)}, MOVED,
        {"op": "season", "n": 2}, MOVED,                                     # 전체 초기화: 새 농장이라 표시가 있음
        {"op": "load", "total": 0, "data": {"exp": 30000000, "crops": [crop("별", 20), crop("인삼", 3)]}}, MOVED,
        {"op": "load", "total": 0, "data": {}}, MOVED,                         # 옮길 것이 없어도 표시는 남음
        {"op": "load", "total": 0, "data": {"table": 2, "crops": [crop("데이지", 45), crop("국화", 33), crop("호두", 3)]}},
        MOVED,                                                                 # v2 기록: 회수·환불 없음
        {"op": "load", "total": 0, "data": {"exp": lv5, "crops": [crop("쌀", 4)]}}, MOVED,           # 해금 레벨 그대로: 둠
        {"op": "load", "total": 0, "data": {"exp": lv5 - 1, "crops": [crop("쌀", 4)]}}, MOVED,       # 한 레벨 모자람: 회수
        {"op": "load", "total": 0, "data": {"coins": 5, "crops": [crop("쌀"), crop("데이지", 50)]}}, MOVED,  # 예전 처음 작물 쌀: 0 코인
        C(500), H("데이지"),
    ]
    return scene(new_farm(), steps)


def farm_quest():
    """퀘스트 진행도(quest, 이슈 #160·#161) 정리 규칙: 없음·망가짐·칸마다 이상한 값·모르는 칸 이름도 모양이 맞으면 남김·0 은 뺌·
    seen 은 같은 값 한 번·SEEN_MAX 까지, 예전 기록(항목 없음)을 읽으면 지금 농장에서 seen 을 채움(fit_quest: 자동 수확, 꽉 찬 바구니),
    keys0 가 평생 키 입력보다 크면 내림, 전체 초기화로 처음으로"""
    day = "2026-12-08"
    many = [f"s{i}" for i in range(70)]
    cases = [{}, {"quest": None}, {"quest": "x"}, {"quest": [1]}, {"quest": {}},
             {"quest": {"day": day, "keys0": 5, "n": {"gacha": 3, "harvest": 41, "sell": 1}, "seen": ["auto", "basket_full"]}},
             {"quest": {"day": "12/08", "keys0": -1, "n": "x", "seen": "auto"}},
             {"quest": {"day": 5, "keys0": 1.5, "n": None, "seen": None}},
             {"quest": {"day": day, "keys0": 10 ** 12, "n": {}, "seen": []}},
             {"quest": {"day": day, "keys0": 10 ** 12 + 1, "junk": 1}},
             {"quest": {"day": day, "keys0": "3", "n": {"gacha": "2", "harvest": True, "sell": 0, "Bad": 1, "9a": 2,
                                                       "new_kind": 7, "a" * 33: 1, "__proto__": 3, "constructor": 4,
                                                       "x": 10 ** 12 + 1, "y": -1, "z": 2.0}}},
             {"quest": {"seen": ["auto", "auto", 3, "Bad", "future_mark", "", None, "toString"]}},
             {"quest": {"seen": many}},
             {"quest": {"day": "2026-13-45", "keys0": 0}}]
    steps = [{"op": "clean", "data": c} for c in cases] + [
        {"op": "load", "total": 100, "data": marked({"auto": True, "basket": {"cap": 100, "crops": _basket_of(100)}})},
        {"op": "load", "total": 100, "data": marked({"auto": False, "basket": {"cap": 200, "crops": _basket_of(100)}})},
        {"op": "load", "total": 100, "data": marked({"counts": {"keys": 300, "clicks": 0},
                                                 "quest": {"day": day, "keys0": 900, "n": {"gacha": 2}, "seen": ["x"]}})},
        {"op": "season", "n": 2},
    ]
    return scene(new_farm(), steps)


def quest_counters():
    """퀘스트 일일 카운터 (Game.quest_roll 과 세는 곳): 첫 입력에 날짜·keys0 를 적고, 손·자동·같이 치는 기기 수확(바구니에 담은 수),
    뽑은 횟수(10연속은 10, 보석이 모자라면 세지 않음), 판매 동작(quest false 는 세지 않음), 자동 수확을 사면 seen 'auto',
    바구니가 꽉 차면 seen 'basket_full'(꽉 차서 못 담은 수확은 세지 않음). 하루가 지나면(86400 초) 새로 셈, 같은 날 두 번 roll 은 그대로,
    날짜가 미래인 기록은 그대로 두고 거기에 셈, 전체 초기화로 처음으로"""
    farm = marked(farm_with(coins=10 ** 7, gems=60, crops=[crop("데이지", 2), crop("쌀")]))
    plan = [
        (ROLL, []), (ROLL, []),
        (C(5000), []), (H("데이지"), []), (H("쌀"), []),
        (PULLS(10), [0.5] * 10), (PULL, [0.5]), (PULLS(10), []),          # 보석이 모자람: 세지 않음
        (SELL("데이지"), []), (SELL("쌀", False), []), (SELL("없는작물"), []),
        (B("auto"), []), (C(3000), []),
        (WAIT(86400), []), (C(1), []), (REMOTE(presses=4000, clicks=3), [0.9] * 3),
        (WAIT(86400), []), (ROLL, []), (ROLL, []),
        ({"op": "load", "total": 0, "data": marked({"coins": 50, "auto": True, "counts": {"keys": 10, "clicks": 0},
                                                 "crops": [crop("데이지", 1, 3)],
                                                 "basket": {"cap": 100, "crops": _basket_of(99)},
                                                 "quest": {"day": "2099-01-01", "keys0": 4, "n": {"sell": 2}}})}, []),
        (ROLL, []), (H("데이지"), []), (C(5000), []),
        ({"op": "season", "n": 2}, []), (C(10), []),
    ]
    steps = [st for st, _ in plan]
    rng = [x for _, xs in plan for x in xs]
    return scene(farm, steps, rng=rng)


def RENT(kind, iid):
    return {"op": "rent", "kind": kind, "id": iid}


def LOOK(kind, iid):
    """기간제 상태 한눈에: 가졌는지·기간제인지·남은 초·기간제 값, 지금 가진 id 목록, 화면에 입힐 스킨"""
    return {"op": "look", "kind": kind, "id": iid}


RENT_END = {"op": "rent_end"}


def farm_rent():
    """기간제 스킨·효과(rent, 이슈 #159): 정리 규칙(없음·망가짐·종류마다·줄마다 이상한 값·모르는 칸, 끝난 것·모르는 id 도 남김,
    영구로 가진 id 는 뺌, 고른 스킨은 기간제 칸에 있으면 남김), 사기(코인, 7일, 정수 초)·연장(남은 기간에 더함)·영구로 사면 칸에서 뺌·
    코인 부족·값 0 인 기본 스킨·글꼴은 기간제 없음, 기간 중에는 가진 것으로 보이고 끝나면 켜 있던 동안 본 것만 칸에서 빠지며 고른 스킨은 기본으로,
    끝난 칸을 읽으면(다시 켬) 칸은 그대로 두고 화면 스킨만 기본, 전체 초기화로 처음으로"""
    cases = [{}, {"rent": None}, {"rent": "x"}, {"rent": []}, {"rent": {}},
             {"rent": {"skin": {"pink": 604800, "neon_x": 5}, "effect": {"snow": 100.9}, "junk": 1}},
             {"rent": {"skin": "x", "effect": None}},
             {"rent": {"skin": {"Bad!": 5, "blue": -1, "lemon": "5", "paper": True, "yellow": 10 ** 11 + 1}}},
             {"skins": ["green"], "skin": "pink", "rent": {"skin": {"pink": 5}}},
             {"skins": ["green"], "skin": "pink"},
             {"skins": ["green", "pink"], "skin": "pink", "rent": {"skin": {"pink": 5}}},
             {"effects": ["snow"], "rent": {"effect": {"snow": 5, "rain": 5}}}]
    base = {"coins": 50000, "crops": [crop("데이지")]}
    week = 7 * 86400
    steps = [{"op": "clean", "data": c} for c in cases] + [
        WAIT(100.5), RENT("skin", "pink"), LOOK("skin", "pink"), SKIN("pink"),       # 기간제로 사서 고름
        WAIT(3600.0), RENT("skin", "pink"), LOOK("skin", "pink"),                     # 기간 중 또 사면 연장
        RENT("effect", "snow"), LOOK("effect", "snow"),
        RENT("skin", "green"), RENT("font", "dunggeun"), RENT("skin", "nope"),        # 기간제 없음
        B("skin", "pink"), LOOK("skin", "pink"), RENT("skin", "pink"),                # 영구로 사면 칸에서 빠지고 더 못 빌림
        RENT("skin", "blue"), SKIN("blue"), WAIT(week + 1.0), LOOK("skin", "blue"), RENT_END, LOOK("skin", "blue"),
        RENT_END,
        {"op": "load", "total": 0, "data": dict(base, coins=5, skins=["green"], skin="lemon",
                                                rent={"skin": {"lemon": 10}, "effect": {"rain": 10 ** 7}})},
        LOOK("skin", "lemon"), LOOK("effect", "rain"), RENT_END, RENT("skin", "paper"),   # 끝난 칸은 그대로, 코인 부족
        {"op": "season", "n": 2}, LOOK("effect", "rain"),
    ]
    return scene(farm_with(**copy.deepcopy(base)), steps)


def field_scene():
    """밭 6칸 (이슈 #217): 밭 칸이 없는 기록은 가진 작물 중 표 순서로 앞의 6개, 밭 작물만 자라고(키 입력·자동 수확·같이 치는 기기),
    밭에서 뺀 작물은 레벨·진행도·바구니가 그대로. 넣고 빼기(가득 참·마지막 한 칸), 새로 산 작물은 밭이 6개보다 적을 때만 자동으로,
    1,000타당 코인과 뽑기 코인은 밭 작물로만. 불러오기 정리(목록이 아님·글자가 아님·7개·겹침·가지지 않은 작물·표에 없는 작물·빈 목록)"""
    names = ["데이지", "쌀", "보리", "감자", "고구마", "옥수수", "콩", "당근"]
    farm = farm_with(coins=10 ** 7, exp=60000, auto=True,      # 레벨 10 남짓
                     crops=[crop(n, 2 if i % 2 else 1, 1 if i == 3 else 0, 5.0 if i == 3 else 0.0)
                            for i, n in enumerate(reversed(names))])
    few = marked({"coins": 10 ** 6, "exp": 10 ** 6, "crops": [crop("데이지"), crop("쌀"), crop("보리")], "field": ["보리", "데이지"]})
    full = marked({"coins": 10 ** 7, "exp": 10 ** 7, "crops": [crop(n) for n in names[:6]], "field": names[:6]})
    one = marked({"coins": 0, "crops": [crop("데이지"), crop("쌀")], "field": ["쌀"]})
    steps = [
        INCOME, GCOINS(), C(80), C(200), AUTO,
        FIELD("콩"), FIELD("데이지"), FIELD("콩"), FIELD("감자"), FIELD("당근"), FIELD("무"), FIELD("구아바"),
        C(150), INCOME, GCOINS(), REMOTE(presses=333), BASKET,
        {"op": "load", "total": 0, "data": few}, B("crop", "감자"), INCOME,
        {"op": "load", "total": 0, "data": full}, B("crop", "콩"), INCOME, C(90),
        {"op": "load", "total": 0, "data": one}, FIELD("쌀"), FIELD("데이지"), FIELD("쌀"), FIELD("쌀"),
        {"op": "load", "total": 0, "data": marked({"crops": [crop("데이지"), crop("쌀")], "field": "x"})},
        {"op": "clean", "data": {"crops": [crop("데이지"), crop("쌀")], "field": "x"}},
        {"op": "clean", "data": {"crops": [crop("데이지"), crop("쌀")], "field": [1, "쌀", None]}},
        {"op": "clean", "data": {"crops": [crop(n) for n in names], "field": list(reversed(names))[:7]}},
        {"op": "clean", "data": {"crops": [crop(n) for n in names], "field": ["쌀", "쌀", "콩", "무", "쌀"]}},
        {"op": "clean", "data": {"crops": [crop("데이지"), crop("구아바"), crop("쌀")], "field": ["구아바"]}},
        {"op": "clean", "data": {"crops": [crop("구아바"), crop("쌀"), crop("데이지")], "field": []}},
        {"op": "clean", "data": {"crops": [crop(n) for n in reversed(names)]}},
        {"op": "season", "n": 2},
    ]
    return scene(farm, steps)


SCENARIOS = {
    "crops_grow_harvest": crops_grow_harvest,
    "macro_cap": macro_cap,
    "suspect": suspect,
    "rates_fraction": rates_fraction,
    "shop_all": shop_all,
    "round_price_half_even": round_price_half_even,
    "gacha": lambda: gacha_fill(gacha()),
    "remote_gems": remote_gems,
    "season_reset": season_reset_scene,
    "unknown_ids": unknown_ids,
    "gacha_multi": gacha_multi,
    "gacha_empty_pool": gacha_empty_pool,
    "farm_arcade": farm_arcade,
    "basket_rules": basket_rules,
    "farm_basket": farm_basket,
    "farm_life": farm_life,
    "farm_boosts": farm_boosts,
    "farm_table": farm_table,
    "farm_quest": farm_quest,
    "quest_counters": quest_counters,
    "farm_rent": farm_rent,
    "field": field_scene,
}


# ---------- 돌리기 ----------
def apply(game, clock, step):
    """단계 하나를 Game 에 적용하고 결과(JSON 으로 쓸 수 있는 값)를 돌려줌"""
    op = step["op"]
    if op == "press":
        return game.press(step["n"], now=step["at"], times=step.get("times"))
    if op == "count":
        return game.count_presses(step["n"])
    if op == "harvest":
        return game.harvest(step["name"])
    if op == "buy":
        return game.buy(step["act"], step["arg"])
    if op == "level_boost":
        lb = next((b for b in RETIRED_LEVEL_BOOSTS if b["mult"] == step["mult"]), None)
        if lb is None:
            return None
        if game.lboost_active() and game.lboost["mult"] != lb["mult"]:
            return "blocked"
        game.start_level_boost(lb)
        return "ok"
    if op == "skin":
        return game.select_skin(step["id"])
    if op == "font":
        return game.select_font(step["id"])
    if op == "slot":
        return game.buy_slot()
    if op == "walk_slot":
        return game.buy_walk_slot()
    if op == "pull":
        return game.do_pull()
    if op == "pulls":
        return game.do_pulls(step["n"])
    if op == "odds":
        return list(game.gacha_odds())
    if op == "gacha_coins":
        return game.gacha_coins(step["rate"])
    if op == "auto_count":
        return dict(game.auto_count)
    if op == "exchange":
        return game.exchange_dups()
    if op == "toggle":
        return game.toggle_animal(step["walk"], step["aid"])
    if op == "rates":
        return game.set_rates(step["rates"])
    if op == "remote":
        return game.remote_input(step["presses"], step["clicks"], step["gems"])
    if op == "wait":
        clock.t += step["secs"]
        return None
    if op == "season":
        game.replace(0, season_reset(game.farm, step["n"]))
        return None
    if op == "clean":
        farm, problems = clean_farm_report(copy.deepcopy(step["data"]))
        return {"farm": farm, "problems": problems}
    if op == "load":
        game.replace(step["total"], clean_farm(copy.deepcopy(step["data"])))
        return None
    if op == "pay_gems":
        return game.pay_gems(step["n"])
    if op == "sell":
        return game.sell(step["name"], step.get("quest", True))
    if op == "quest_roll":
        return game.quest_roll()
    if op == "basket":
        return {"used": game.basket_used(), "cap": game.basket_cap(), "free": game.basket_free(),
                "value": game.basket_value(), "price": game.basket_price()}
    if op == "table_moved":
        return game.table_moved
    if op == "rent":
        return game.rent(step["kind"], step["id"])
    if op == "rent_end":
        return [list(x) for x in game.pop_ended_rent()]
    if op == "field":
        return game.toggle_field(step["name"])
    if op == "income":
        return game.income_per_1000()
    if op == "look":
        k, i = step["kind"], step["id"]
        return {"owns": game.owns(k, i), "rented": game.rented(k, i), "left": game.rent_left(k, i),
                "price": game.rent_price(k, i), "ids": game.owned_ids(k), "skin": game.skin_id()}
    raise ValueError(f"모르는 단계: {op}")


def run(sc, name):
    """장면(scene 이 만든 dict)을 파이썬 Game 으로 돌려 골든 dict 를 만듦. 쓴 난수만 rng 에 남김"""
    clock = Clock()
    rng = ScriptRng(sc["rng"])
    hide = sc.get("hide_animals", False)
    keep = [dict(a) for a in animals.ANIMALS]
    if hide:
        animals.set_animals([dict(a, hidden=True) for a in keep])      # 뽑을 동물이 없는 목록 (끝나면 되돌림)
    try:
        game = Game(copy.deepcopy(sc["farm"]), clock=clock, rng=rng, total=sc["total"])
        if sc["rates"]:
            game.set_rates(sc["rates"])
        start = {"total": game.total, "farm": copy.deepcopy(game.farm)}
        after = []
        for step in sc["steps"]:
            result = apply(game, clock, step)
            after.append({"total": game.total, "farm": copy.deepcopy(game.farm), "result": result,
                          "suspect": game.suspect})
    finally:
        if hide:
            animals.set_animals(keep)
    out = {"name": name, "start": start, "rates": sc["rates"], "rng": sc["rng"][:rng.used],
           "steps": sc["steps"], "after": after}
    if hide:
        out["hide_animals"] = True
    return out


class _Tables:
    """장면을 돌리는 동안만: 내장 표만 쓰고(서버 콘텐츠 없음), 글꼴은 등록에 성공한 것으로 침. 끝나면 되돌림"""

    def __enter__(self):
        self.fonts = {k: v["ok"] for k, v in FONT_BY_ID.items()}
        self.server = content.server_items()
        self.animals = animals.server_animals()
        content.apply_server([])
        animals.apply_server([])
        for f in FONT_BY_ID.values():
            f["ok"] = True
        return self

    def __exit__(self, *exc):
        content.apply_server(self.server)
        animals.apply_server(self.animals)
        for k, ok in self.fonts.items():
            if k in FONT_BY_ID:
                FONT_BY_ID[k]["ok"] = ok


def build_all():
    """장면 이름 -> 골든 dict (같은 입력이면 같은 값)"""
    out = {}
    with _Tables():
        for name, make in SCENARIOS.items():
            out[name] = run(make(), name)
    return out


# ---------- 파일 ----------
def _j(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


def dump(g):
    """파일에 쓸 글자: 한글 그대로, 맨 위 칸마다 한 줄, 단계·결과는 한 줄씩, 끝에 줄바꿈 하나"""
    lines = ['{"name": ' + _j(g["name"]) + ',',
             '"start": ' + _j(g["start"]) + ',',
             '"rates": ' + _j(g["rates"]) + ',']
    if g.get("hide_animals"):
        lines.append('"hide_animals": true,')
    lines += ['"rng": ' + _j(g["rng"]) + ',',
             '"steps": [']
    lines.append(",\n".join(_j(s) for s in g["steps"]))
    lines.append('],')
    lines.append('"after": [')
    lines.append(",\n".join(_j(a) for a in g["after"]))
    lines.append(']}')
    return "\n".join(lines) + "\n"


def stale_message():
    """커밋된 파일이 지금 파이썬 규칙으로 다시 만든 것과 같으면 None, 다르거나 없으면 한국어 안내 글 (줄바꿈 모양 CRLF/LF 는 무시)"""
    built = build_all()
    bad = []
    for name, g in built.items():
        path = OUT_DIR / f"{name}.json"
        try:
            have = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        except OSError:
            bad.append(f"{path.relative_to(ROOT).as_posix()} 가 없어요")
            continue
        if have != dump(g):
            bad.append(f"{path.relative_to(ROOT).as_posix()} 가 파이썬 규칙과 달라요")
    extra = sorted(p.name for p in OUT_DIR.glob("*.json") if p.stem not in built) if OUT_DIR.is_dir() else []
    bad += [f"web/test/golden/{n} 은 어떤 장면에도 없는 파일이에요" for n in extra]
    if bad:
        return "웹 정답 파일: " + "; ".join(bad) + f". `{HOW}` 를 돌려 주세요"
    return None


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    built = build_all()
    for p in OUT_DIR.glob("*.json"):
        if p.stem not in built:
            p.unlink()
    for name, g in built.items():
        with open(OUT_DIR / f"{name}.json", "w", encoding="utf-8", newline="\n") as f:
            f.write(dump(g))
    print(f"정답 파일 {len(built)}개를 web/test/golden/ 에 썼어요")


if __name__ == "__main__":
    main()
