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
  harvest{name}          -> Game.harvest(name)                      결과: 얻은 코인 / null
  buy{act, arg}          -> Game.buy(act, arg)                      결과: true/false (auto 는 arg 가 null)
  level_boost{mult}      -> Game.buy_level_boost(mult)              결과: "ok" / "blocked" / null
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
  season{n}              -> Game.replace(0, farm.season_reset(farm, n))   결과: null
  clean{data}            -> farm.clean_farm_report(data)            결과: {"farm": 정리한 농장, "problems": [문제 이름]} (Game 은 그대로)
  load{total, data}      -> Game.replace(total, farm.clean_farm(data))    결과: null (저장 파일·서버 기록을 읽어 들이는 것과 같음)
  pay_gems{n}            -> Game.pay_gems(n)                        결과: 실제로 뺀 보석 수 (n 은 정수·글자·참거짓만, 5.0 같은 소수는 넣지 않음)

[시계] 가짜 시계 하나가 Game 의 wall 시계와 단조 시계(mono)를 겸합니다. 0.0 에서 시작하고 wait 가 앞으로만 옮깁니다.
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
from ssalmeok.core.balance.cosmetics import FONT_BY_ID
from ssalmeok.core.farm import clean_farm, clean_farm_report, new_crop, new_farm, season_reset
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
    f = new_farm()
    f.update(kw)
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
    """작물·레벨업·자동·부스트·레벨 부스터·스킨·글꼴·효과 사기. 레벨이 모자라서 / 코인이 모자라서 / 이미 가져서 / 없어서 못 사는 경우"""
    farm = farm_with(coins=1500000, gems=10, exp=3000000, crops=[crop("데이지"), crop("쌀")])
    steps = [
        B("crop", "호두"), B("crop", "호두"), B("crop", "밤"), B("crop", "딸기"), B("crop", "인삼"),
        B("crop", "고추"), B("crop", "별"), B("crop", "망고"),                  # 레벨 모자람 x2 / 표에 없음
        B("level", "데이지"), B("level", "데이지"), B("level", "쌀"), B("level", "인삼"), B("level", "인삼"),
        B("level", "고추"), B("level", "망고"),                                 # 없는 작물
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
        B("level", "인삼"), B("level", "인삼"), B("level", "인삼"), B("level", "인삼"), B("level", "인삼"),
        B("level", "인삼"), B("level", "인삼"), B("level", "인삼"),       # 코인이 모자라 못 삼
        B("nope", "x"),
    ]
    return scene(farm, steps)


def round_price_half_even():
    """뽑기 코인(1,000타당 수입 x GACHA_COIN_RATIO x 배율)이 정확히 x.5 가 되는 가격: 파이썬 round 는 짝수쪽(10.5 -> 10, 17.5 -> 18).
    웹의 Math.round 는 위쪽(10.5 -> 11)이라 이 장면이 둘을 구별함. 새 농장의 1,000타당 수입은 700/9, GACHA_COIN_RATIO 는 1.
    난수 0.5 는 동물(0.2 미만)도 보석(0.9 이상)도 아닌 코인 자리"""
    farm = farm_with(gems=500)
    rates = [0.135, 0.225, 0.495, 0.675, 1.35, 2.25, 4.95, 7.65]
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
    """시즌 초기화: 성장(코인·작물·자동 수확·경험치)만 처음으로, 보석·동물·스킨·글꼴·효과·평생 횟수·dev 는 남음. 총 횟수·부스트·모은 소수점은 0"""
    farm = farm_with(coins=12345, gems=9, exp=777, auto=True, skins=["green", "blue", "neon_x"], skin="blue", effects=["rain", "hail"],
                     fonts=["default", "galmuri"], font="galmuri", animals={"cat": 2, "dog": 1}, animal_slots=5,
                     animal_on=["cat"], walk_slots=2, walk_on=["dog"], season=3, dev="debug",
                     crops=[crop("데이지", 5, 2, 10.0), crop("쌀", 2), crop("호두", 3, 1, 40.0)],
                     counts={"keys": 5000, "clicks": 321})
    steps = [C(100), B("boost", "b2"), LB(2),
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
        crops=[crop("데이지"), crop("망고", 3, 1, 5.0), crop("쌀")])
    steps = [
        C(500), H("망고"), B("crop", "망고"), B("level", "망고"), B("skin", "neon_x"), B("effect", "hail"), B("font", "mystery"),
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
    by_game 이 있을 때(그대로), 없을 때(예전 기록: 모든 게임이 gems 만큼 쓴 것으로 채움, 문제 아님), 망가졌을 때(채우고 문제),
    gems 보다 클 때(gems 로 줄임, 문제 아님), 이상한 키·값(그 칸만 빼고 문제). 웹이 이 칸을 지우면 웹이 올린 기록이 PC 의 셈을 지우므로
    읽어 들인 뒤 규칙을 돌리고 시즌을 넘겨도 그대로 남는지 봄"""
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
        {"op": "load", "total": 0, "data": {"gems": 9, "arcade": ok}}, C(5), {"op": "season", "n": 2},
        {"op": "pay_gems", "n": 3}, {"op": "pay_gems", "n": 0}, {"op": "pay_gems", "n": -2}, {"op": "pay_gems", "n": True},
        {"op": "pay_gems", "n": "3"}, {"op": "pay_gems", "n": None}, {"op": "pay_gems", "n": 100}, {"op": "pay_gems", "n": 1},
    ]
    return scene(new_farm(), steps)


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
        return game.buy_level_boost(step["mult"])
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
