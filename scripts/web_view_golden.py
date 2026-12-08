"""웹 화면 글자·움직임 점검용 정답 파일 web/test/golden_view/*.json 을 파이썬 view/ 함수로 만듭니다 (docs/plans/2026-12-05-웹-버전.md).
웹(TypeScript)의 web/src/ui/sprites.ts(동물 자르기·크기 맞춤·걷기)와 web/src/ui/view.ts(작물 %·레벨 진행·배율 표시·매크로 경고 글)는
이 파일들과 같은 값을 내야 합니다. 정답은 늘 파이썬이 정하고, 웹 쪽이 손으로 고치지 않습니다.
view/sprites.py, view/progress.py, view/rates.py, view/macro.py (그리고 shop·gacha·online 글, net/account.py 의 닉네임 규칙) 를 바꾸면
이 스크립트를 다시 돌립니다. scripts/check.py 가 파일이 최신인지 확인합니다.
장면은 내장 표만 씁니다 (서버 콘텐츠 없음: scripts/web_golden.py 의 _Tables 와 같음).
사용법:  uv run python scripts/web_view_golden.py

[파일]
  sprites.json   {"consts": {...}, "cut_plan": [...], "fit_plan": [...]}
    - consts: view/sprites.py 의 숫자 (웹 상수와 같아야 함)
    - cut_plan[i] = {"sw", "sh", "want", "empty": [[칸 x, 칸 y], ...], "out": [fs, {상태: [[x0, y0], ...]}] | null}
      empty 는 비어 있는(투명한) 칸 번호 (x0 // fs, y0 // fs)
    - fit_plan[i] = {"w", "h", "target", "out": ["zoom", 배율] | ["shrink", 너비, 높이]}
  walk_<n>.json  {"ids", "frames", "period", "rng", "steps": [{"W", "dt", "idle", "cps"}], "start": 스프라이트들, "after": [{"changed", "sprites"}]}
      ids 순서로 new_sprite(rng) 를 만들고(start), steps 를 차례로 step_sprites 에 넣은 결과입니다.
      frames: "<id>|<상태>|<0 또는 1(좌우 반전)>" -> 그림 이름 목록 (없으면 빈 목록), period: id -> 상태 -> 초 (없으면 null = GIF)
      스프라이트 하나 = {"x", "dir", "speed", "mult", "state", "fi", "ft", "turn", "img", "shown": [그림 이름, int(x)] | null}
  progress.json  {"crops": [{"st", "pct", "stage_text"}], "levels": [{"exp", "total", "lines", "tip", "progress": [레벨, 글자, 비율]}]}
  rates.json     {"names": {...}, "cases": [{"rates", "badge": [글자, 말풍선] | null}]}
  macro.json     {"BAND_TEXT", "MINI_BAND_TEXT", "CARD_TEXT", "SURPRISE", "LOCK"}
  rates.json 의 texts = [[값, rate_text(값)]] (파이썬 .2f 반올림: 이진수로 정확히 반일 때만 짝수 쪽)
  shop.json      {"tabs": SHOP_TAB_SECTIONS, "cases": [{"name", "farm", "total", "pre": [단계], "font_bad": [글꼴 id], "preview",
                  "has_art": [배경 그림이 있는 스킨 id], "items": [탭마다 tab_items 결과]}]}
                  pre 의 단계는 scripts/web_golden.py 와 같은 모양 (buy / level_boost). items 의 튜플(key)은 배열로
  gacha.json     {"odds": [{"rates", "text"}], "farms": [{"farm", "rates", "hide", "pull_info", "multi_tip", "dex_modes",
                  "dex_cells": [화면 안, 작업표시줄], "exchange_question", "exchange_button"}], "results": [{"res", "lines"}],
                  "multi": [{"results", "cells", "summary"}], "dex_hint": [화면 안, 작업표시줄], "toggle": [{"status", "walk", "text"}]}
                  hide: 숨긴 펫 id (그 펫에 hidden 을 붙인 목록으로 돌림)
  ranking.json   view/online.py 의 순위 글자와 net/social.py 의 정리 함수 (날짜는 'YYYY-MM-DD' 글자, 없으면 null)
  basket.json    바구니 화면 (view/basket.py): {"consts": {FULL_NOTE, EMPTY_DETAIL}, "stages": [{"used", "cap", "stage", "image"}],
                  "levels": [{"n", "text"}], "sold": [{"name", "coins", "text"}], "tips": [{"coins", "full", "text"}],
                  "farms": [{"name", "farm", "rates", "hidden": [숨긴 내장 작물 id], "header", "stage", "rows", "sig"}]}
                  farms 의 hidden: 그 작물을 서버에서 숨긴 것처럼 (내장 정보 그대로, status hidden) 표를 합쳐 돌림
                  shop.json 의 cases 에는 설정 화면 목록 "owned": {"skins", "skins_art", "skins_plain", "effects", "fonts"} (id 목록,
                  view/cosmetics.py 의 owned_skins(farm[, has_art, True/False]) / owned_effects / owned_fonts)도 있습니다
  nickname.json  처음 닉네임 정하기: {"consts": {NICK_MIN, NICK_MAX, NICK_PLACEHOLDER, NICK_FREE_NOTE, FIRST_TEXT},
                  "cases": [{"text", "clean", "count", "problem", "check": [닉네임, null] | [null, 오류 글]}]}
                  count = nick_count_text, problem = nick_problem(text) (처음 정하기: current·gems 없음, 빈 칸이면 null),
                  check = net/account.py 의 check_nickname (보내기 전 검사). 바꾸기(보석 NICK_GEMS 개)는 웹에 없음
  game_log.json  플레이 기록 줄 규칙 (net/game_log.py, 웹 web/src/net/gameLog.ts): {"consts": {KINDS, DATA_MAX},
                  "results": [{"res", "out": result_entry}], "gacha": [{"results", "cost", "out": gacha_data}],
                  "fit": [{"data", "out": fit_data}], "rows": [{"row", "problem": row_problem}],
                  "make": [{"kind", "data", "device_id", "at"(epoch 초), "out": make_event(..., '2.10.1', at, 'u1', 정해 둔 cid)}]}

[난수 ScriptRng] 정해 둔 숫자를 차례로 내놓습니다. 웹도 같은 것을 만들어 씁니다.
  random()        -> 다음 숫자
  uniform(a, b)   -> a + (b - a) * random()           (CPython random.uniform 과 같은 식)
  choice(seq)     -> seq[int(random() * len(seq))]    (CPython 의 choice 는 random() 을 쓰지 않으므로 이 정의로 맞춤)

파일은 UTF-8(한글 그대로), 줄바꿈 LF, 끝에 줄바꿈 하나. 항목마다 한 줄입니다."""
import copy
import datetime
import difflib
import importlib.util
import json
import pathlib
import random

from ssalmeok.core import animals as animal_list
from ssalmeok.core import content
from ssalmeok.core.balance.cosmetics import FONT_BY_ID
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.farm import new_farm
from ssalmeok.core.game import Game
from ssalmeok.net import account, social
from ssalmeok.net import game_log
from ssalmeok.view import basket, cosmetics, gacha, level_design, macro, online, progress, rates, shop, sprites

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "web" / "test" / "golden_view"
HOW = "uv run python scripts/web_view_golden.py"


def _web_golden():
    """scripts/web_golden.py (내장 표만 쓰게 하는 _Tables 를 같이 씀)"""
    spec = importlib.util.spec_from_file_location("web_golden", ROOT / "scripts" / "web_golden.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------- 난수 ----------
class ScriptRng:
    def __init__(self, numbers):
        self.numbers = list(numbers)
        self.used = 0

    def random(self):
        if self.used >= len(self.numbers):
            raise RuntimeError("rng 목록이 모자라요")
        v = self.numbers[self.used]
        self.used += 1
        return v

    def uniform(self, a, b):
        return a + (b - a) * self.random()

    def choice(self, seq):
        return seq[int(self.random() * len(seq))]


def _numbers(seed, n=400):
    r = random.Random(seed)
    return [r.random() for _ in range(n)]


# ---------- 동물 ----------
def sprite_consts():
    return {"SHEET_ROWS": list(sprites.SHEET_ROWS), "SHEET_FPS": sprites.SHEET_FPS, "ANIMAL_BASE": sprites.ANIMAL_BASE,
            "ANIMAL_ZOOM": sprites.ANIMAL_ZOOM, "ANIMAL_DISPLAY": sprites.ANIMAL_DISPLAY,
            "ANIMAL_FACE_RIGHT": sprites.ANIMAL_FACE_RIGHT, "ANIMAL_SPEED_MIN": sprites.ANIMAL_SPEED_MIN,
            "ANIMAL_SPEED_MAX": sprites.ANIMAL_SPEED_MAX, "ANIMAL_SPEED_PER_CPS": sprites.ANIMAL_SPEED_PER_CPS,
            "ANIMAL_ACCEL": sprites.ANIMAL_ACCEL, "ANIMAL_DECEL": sprites.ANIMAL_DECEL,
            "ANIMAL_REST_SEC": sprites.ANIMAL_REST_SEC, "DEFAULT_PERIOD": sprites.DEFAULT_PERIOD}


CUT_CASES = [
    # (sw, sh, want, 빈 칸 [(칸 x, 칸 y)])
    (128, 96, {}, []),
    (128, 96, {}, [(2, 0), (3, 0), (1, 2)]),
    (128, 96, {"walk": 2}, [(0, 0), (1, 0)]),          # 적어 둔 칸 수는 비었어도 그대로
    (128, 96, {"walk": 9, "rest": 1}, []),             # 칸 수보다 많이 적으면 칸 수까지
    (192, 96, {}, [(0, 0), (0, 1)]),                   # 걷기·서기 줄 첫 칸이 비면 None
    (100, 96, {}, [(3, 2)]),                          # 너비가 칸의 배수가 아님
    (128, 2, {}, []),                                 # 칸 한 변 0
    (20, 96, {}, []),                                 # 너비가 한 칸보다 좁음
    (96, 96, {"idle": "2"}, [(1, 1), (2, 1)]),        # 글자 숫자도 int 로
]

FIT_CASES = [(32, 32), (16, 16), (48, 48), (64, 64), (24, 32), (96, 96), (128, 96), (100, 70), (5, 128), (7, 128),
             (0, 10), (10, 0), (33, 65), (200, 128)]


def cut_cases():
    out = []
    for sw, sh, want, empty in CUT_CASES:
        holes = set(empty)

        def is_empty(x0, y0, fs, holes=holes):
            return (x0 // fs, y0 // fs) in holes

        got = sprites.cut_plan(sw, sh, want, is_empty)
        res = None if got is None else [got[0], {k: [list(c) for c in v] for k, v in got[1].items()}]
        out.append({"sw": sw, "sh": sh, "want": want, "empty": [list(e) for e in empty], "out": res})
    return out


def fit_cases():
    return [{"w": w, "h": h, "target": sprites.ANIMAL_DISPLAY, "out": list(sprites.fit_plan(w, h))} for w, h in FIT_CASES] + \
        [{"w": 32, "h": 32, "target": 48, "out": list(sprites.fit_plan(32, 32, 48))},
         {"w": 64, "h": 64, "target": 48, "out": list(sprites.fit_plan(64, 64, 48))}]


# 동물 그림 이름 목록: a 는 시트(걷기 4·서기 2·쉬기 2, 좌우 반전 따로), b 는 GIF 처럼 한 장씩, c 는 걷는 그림이 없음(서기로), d 는 그림 없음
def _frames():
    f = {}
    for flip in (0, 1):
        for state, n in (("walk", 4), ("idle", 2), ("rest", 2)):
            f[f"a|{state}|{flip}"] = [f"a-{state}-{flip}-{i}" for i in range(n)]
            f[f"b|{state}|{flip}"] = [f"b-{state}-{flip}"]
        f[f"c|idle|{flip}"] = [f"c-idle-{flip}-{i}" for i in range(3)]
        f[f"c|rest|{flip}"] = [f"c-rest-{flip}-0"]
    return f


def _steps(seed):
    """dt·cps·쉰 시간을 바꿔 가며 (화면 배치 전 W<100 한 번, 처음엔 멈춤, 빠르게 침, 천천히, 멈춤, 오래 쉼)"""
    r = random.Random(seed)
    steps = [{"W": 50, "dt": 0.05, "idle": 0.0, "cps": 0}]
    t_idle = 0.0
    for i in range(160):
        phase = i // 20
        cps = [0, 12, 12, 3, 0, 0, 25, 1][phase]
        dt = [0.05, 0.05, 0.2, 0.033, 0.05, 0.5, 0.05, 0.016][phase]
        t_idle = 0.0 if cps else t_idle + dt * (6 if phase == 5 else 1)
        W = 390 if i < 120 else 160
        steps.append({"W": W, "dt": dt + r.choice((0.0, 0.001, 0.0005)), "idle": round(t_idle, 3), "cps": cps})
    return steps


def _sprite_json(sp):
    return {"x": sp["x"], "dir": sp["dir"], "speed": sp["speed"], "mult": sp["mult"], "state": sp["state"],
            "fi": sp["fi"], "ft": sp["ft"], "turn": sp["turn"], "img": sp["img"],
            "shown": None if sp["shown"] is None else [sp["img"], sp["shown"][1]]}


def run_case(ids, seed, period):
    frames = _frames()
    # 같은 그림 이름은 같은 객체 (파이썬 id(img) 비교가 이름 비교와 같아짐)
    objs = {k: list(v) for k, v in frames.items()}

    def frames_of(aid, state, flip):
        return objs.get(f"{aid}|{state}|{int(flip)}", [])

    def period_of(aid, state):
        return (period.get(aid) or {}).get(state)

    rng = ScriptRng(_numbers(seed))
    sp = {aid: sprites.new_sprite(rng) for aid in ids}
    start = {aid: _sprite_json(s) for aid, s in sp.items()}
    steps = _steps(seed)
    after = []
    for s in steps:
        changed = sprites.step_sprites(sp, s["W"], s["dt"], s["idle"], s["cps"], frames_of, period_of, rng)
        after.append({"changed": changed, "sprites": {aid: _sprite_json(x) for aid, x in sp.items()}})
    return {"ids": ids, "frames": frames, "period": period, "rng": rng.numbers[:rng.used], "steps": steps,
            "start": start, "after": after}


def build_sprites():
    return {"consts": sprite_consts(), "cut_plan": cut_cases(), "fit_plan": fit_cases()}


WALK_RUNS = {
    "walk_1": (["a", "b", "c", "d"], 11, {"a": {"walk": 1 / 6, "idle": 1 / 6, "rest": 0.25}}),
    "walk_2": (["b", "a"], 23, {}),
    "walk_3": (["a"], 5, {"a": {"walk": 0.1, "idle": 0.5, "rest": 0.5}}),
}


# ---------- 진행 글자 ----------
def build_progress():
    from ssalmeok.core.balance.crops import CROPS
    crops = []
    for c in CROPS:
        steps = c["steps"]
        for stage in range(4):
            if stage == 3:
                crops.append({"id": c["name"], "level": 1, "stage": 3, "progress": 0.0})
                continue
            for prog in (0.0, 1.0, steps[stage] * 0.333, steps[stage] - 0.01, steps[stage] / 2 + 0.7):
                crops.append({"id": c["name"], "level": 2, "stage": stage, "progress": prog})
    rows = [{"st": st, "pct": progress.crop_pct(st), "stage_text": progress.crop_stage_text(st)} for st in crops]

    class G:
        def __init__(self, exp, total):
            self.exp, self.total = exp, total

    from ssalmeok.core.balance.levels import LEVELS
    pairs = [(0, 0), (5, 5), (99, 99), (100, 80), (12345, 12000), (99999, 10), (123456789, 123456789)]
    pairs += [(LEVELS[i], LEVELS[i]) for i in (1, 10, 50)] + [(LEVELS[i] - 1, 0) for i in (2, 30)]
    pairs += [(LEVELS[-1], LEVELS[-1]), (LEVELS[-1] + 5000, 7), (10 ** 12, 10 ** 12 - 3)]
    levels = []
    for exp, total in pairs:
        g = G(exp, total)
        lv, text, ratio = progress.level_progress(exp)
        levels.append({"exp": exp, "total": total, "lines": progress.exp_lines(g), "tip": progress.exp_tip_text(g),
                       "progress": [lv, text, ratio]})
    return {"crops": rows, "levels": levels}


# ---------- 배율 표시 ----------
RATE_CASES = [
    None, {}, {"exp": 1}, {"exp": 2}, {"grow": 1.5}, {"coin": 0.5}, {"gem": 3}, {"gacha_animal": 0.4},
    {"gacha_animal": 0.123}, {"gacha_cost": 0.5}, {"gacha_cost": 2}, {"gacha_coin": 2},
    {"exp": 2, "grow": 2}, {"exp": 2, "grow": 3, "coin": 1.5}, {"exp": 2, "coin": 0.5},
    {"exp": 2, "gacha_animal": 0.3}, {"gacha_animal": 0.5, "gacha_cost": 0.8}, {"exp": 0.25, "grow": 0.25},
    {"exp": 1.25, "grow": 10}, {"exp": "x"}, {"exp": 99}, {"gem": 0.1, "gacha_cost": 10}, {"exp": 1.125}, {"grow": 2.375},
    {"gacha_animal": 0.125}, {"gacha_animal": 0.07},
    {"exp": 1.115}, {"grow": 2.675}, {"gacha_animal": 0.015}, {"gacha_animal": 0.025}, {"gacha_animal": 0.03125},
]

# rate_text 를 바로 보는 값 (이진수로 반에 가깝지만 반이 아닌 값과 정확히 반인 값)
RATE_TEXTS = [1.115, 2.675, 0.015, 0.025, 0.125, 0.375, 1.005, 2.5, 0.045, 9.995, 0.1 + 0.2, 1 / 3, 10.0, 0.0, 1.125, 2.375]


def build_rates():
    cases = []
    for r in RATE_CASES:
        b = rates.rates_badge(r)
        cases.append({"rates": r, "badge": None if b is None else list(b)})
    return {"names": rates.RATE_NAMES, "cases": cases, "texts": [[v, rates.rate_text(v)] for v in RATE_TEXTS]}


def build_macro():
    return {"BAND_TEXT": macro.BAND_TEXT, "MINI_BAND_TEXT": macro.MINI_BAND_TEXT, "CARD_TEXT": macro.CARD_TEXT,
            "SURPRISE": macro.SURPRISE, "LOCK": macro.LOCK}



# ---------- 상점 줄 (view/shop.py) ----------
def _farm(**kw):
    f = new_farm()
    f.update(copy.deepcopy(kw))
    return f


def _crop(name, level=1, stage=0, progress=0.0):
    return {"id": name, "level": level, "stage": stage, "progress": progress}


def _all_crops(level=1):
    from ssalmeok.core.balance.crops import CROPS
    return [_crop(c["name"], level) for c in CROPS]


def _has_art(sid):
    return any(content.file_of("skin", sid, k) for k in ("normal", "mini"))


def _jsonable(v):
    """튜플은 배열로 (dict·list 안까지)"""
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    return v


SHOP_CASES = [
    # (이름, 농장, 총 횟수, 미리 할 단계, 불러오지 못한 글꼴, 미리보기)
    ("new", _farm(), 0, [], [], None),
    ("level3_coins", _farm(coins=5000, exp=900, gems=3), 900, [], [], None),
    ("rich", _farm(coins=10 ** 7, gems=500, exp=5 * 10 ** 6, auto=True, crops=_all_crops(3),
                   skins=["green", "blue", "spring"], skin="spring", fonts=["default", "galmuri"], font="galmuri",
                   effects=["rain"], animal_slots=10, walk_slots=3), 4 * 10 ** 6, [], [], None),
    ("boosts_on", _farm(coins=10 ** 6, gems=20, exp=40000), 40000,
     [{"op": "buy", "act": "boost", "arg": "b2"}, {"op": "level_boost", "mult": 2}], [], None),
    ("max_level_crop", _farm(coins=123, gems=1, exp=200, crops=[_crop("데이지", 99), _crop("쌀", 2)],
                             walk_slots=10, skins=["green", "blue"], skin="green"), 200, [], ["galmuri"],
     {"skin": "spring", "font": "galmuri"}),
    ("preview", _farm(coins=999999, gems=2), 0, [], [], {"skin": "blue", "effect": "rain"}),
    # 작물이 열리는 레벨 바로 밑과 딱 그 레벨 (Lv. 40 인삼): 경계 확인
    ("unlock_below", _farm(coins=10 ** 6, exp=LEVELS[38]), LEVELS[38], [], [], None),
    ("unlock_at", _farm(coins=10 ** 6, exp=LEVELS[39]), LEVELS[39], [], [], None),
    # 바구니 확장 줄: 늘릴 수 있는 칸(1900 -> 2000)과 최대, 효과를 가진 농장(설정 목록), 기본 스킨·글꼴이 목록에 없는 기록
    ("basket_1900", _farm(coins=10 ** 7, effects=["rain", "snow"], basket={"cap": 1900, "crops": {}}), 0, [], [], None),
    ("basket_max", _farm(coins=10, skins=["blue"], skin="blue", fonts=["galmuri"], font="galmuri",
                         basket={"cap": 2000, "crops": {}}), 0, [], ["galmuri"], None),
    # 기간제 (이슈 #159): 빌려 쓰는 중인 스킨(고른 것·안 고른 배경)·효과는 '기간제 · N일 남음', 안 산 것은 가격 위에 기간제 값
    ("rented", _farm(coins=31500), 0,
     [{"op": "wait", "secs": 100.0}, {"op": "rent", "kind": "skin", "id": "pink"}, {"op": "skin", "id": "pink"},
      {"op": "rent", "kind": "effect", "id": "snow"}, {"op": "rent", "kind": "skin", "id": "spring"},
      {"op": "wait", "secs": 3 * 86400 + 7200.0}], [], None),
    # 기간이 끝난 기록을 읽음: 칸은 남아도 안 가진 것, 고른 스킨은 화면에서 기본
    ("rent_ended", _farm(coins=20000, skin="pink", rent={"skin": {"pink": 5}, "effect": {"rain": 5}}), 0,
     [{"op": "wait", "secs": 60.0}], [], None),
]


def build_shop():
    gw = _web_golden()
    cases = []
    for name, farm, total, pre, bad, preview in SHOP_CASES:
        # 글꼴 ok 는 Qt 가 파일을 등록해 본 뒤에야 True 가 되므로(ui/theme/style.register_fonts) 앞서 무엇을 import·실행했는지에 따라
        # 달라짐. 정답 파일이 실행 순서에 따라 바뀌지 않게 bad 만 False, 나머지는 모두 True 로 정해 두고 끝나면 되돌림
        keep = {k: f["ok"] for k, f in FONT_BY_ID.items()}
        try:
            for k, f in FONT_BY_ID.items():
                f["ok"] = k not in bad
            clock = gw.Clock()
            game = Game(copy.deepcopy(farm), clock=clock, rng=gw.ScriptRng([]), total=total)
            start = copy.deepcopy(game.farm)
            for step in pre:
                gw.apply(game, clock, step)
            items = [_jsonable(shop.tab_items(game, t, _has_art, preview)) for t in range(len(shop.SHOP_TAB_SECTIONS))]
        finally:
            for k, ok in keep.items():
                FONT_BY_ID[k]["ok"] = ok
            f = game.farm
            now = game.wall()                       # 기간 중인 기간제도 가진 것 (설정 창과 같음)
            owned = {"skins": [x["id"] for x in cosmetics.owned_skins(f, now=now)],
                     "skins_art": [x["id"] for x in cosmetics.owned_skins(f, _has_art, True, now)],
                     "skins_plain": [x["id"] for x in cosmetics.owned_skins(f, _has_art, False, now)],
                     "effects": [x["id"] for x in cosmetics.owned_effects(f, now)],
                     "fonts": [x["id"] for x in cosmetics.owned_fonts(f)]}
        cases.append({"name": name, "farm": start, "total": total, "pre": pre, "font_bad": bad, "preview": preview,
                      "has_art": [s["id"] for s in content.items("skin") if _has_art(s["id"])], "items": items,
                      "owned": owned})
    return {"tabs": shop.SHOP_TAB_SECTIONS, "cases": cases}


# ---------- 뽑기 글자 (view/gacha.py) ----------
GACHA_ODDS = [None, {"gacha_animal": 0.6}, {"gacha_animal": 1.0}, {"gacha_animal": 0.01}, {"gacha_animal": 0.123},
              {"gacha_animal": 0.333}, {"gacha_animal": 0.07}, {"gacha_animal": 0.015}, {"gacha_animal": 0.025},
              {"gacha_animal": 0.95}, {"gacha_animal": 0.3, "gacha_cost": 2}]

GACHA_FARMS = [
    # (농장, 배율, 숨긴 펫)
    (_farm(), None, []),
    (_farm(gems=5), None, []),
    (_farm(gems=49), None, []),
    (_farm(gems=50, animals={"cat": 1, "dog": 3, "lion": 2}, animal_on=["cat", "dog"], walk_on=["lion"]), None, []),
    (_farm(gems=1234, animals={"cat": 1, "unknown_pet": 4}, animal_on=["unknown_pet", "cat"], animal_slots=5),
     {"gacha_cost": 1.5}, []),
    (_farm(gems=7, animals={"cat": 2, "fox": 1}, walk_on=["fox", "cat"], walk_slots=2), {"gacha_cost": 0.1}, ["cat", "dog"]),
]

GACHA_RESULTS = [
    {"kind": "animal", "id": "cat", "count": 1},
    {"kind": "animal", "id": "dog", "count": 3},
    {"kind": "animal", "id": "no_such_pet", "count": 1},
    {"kind": "gem", "amount": 1},
    {"kind": "gem", "amount": 1200},
    {"kind": "coin", "amount": 12345},
    {"kind": "coin", "amount": 10},
]

GACHA_MULTI = [
    [],
    [{"kind": "coin", "amount": 100}] * 10,
    [{"kind": "animal", "id": "cat", "count": 1}, {"kind": "animal", "id": "cat", "count": 2},
     {"kind": "coin", "amount": 7000}, {"kind": "gem", "amount": 1}, {"kind": "coin", "amount": 5345},
     {"kind": "animal", "id": "fox", "count": 4}, {"kind": "gem", "amount": 1}, {"kind": "coin", "amount": 10},
     {"kind": "animal", "id": "unknown_pet", "count": 1}, {"kind": "coin", "amount": 1000000}],
    [{"kind": "gem", "amount": 1}, {"kind": "gem", "amount": 1}],
]


def build_gacha():
    gw = _web_golden()
    odds = []
    for r in GACHA_ODDS:
        game = Game(_farm(), clock=gw.Clock(), rng=gw.ScriptRng([]))
        if r:
            game.set_rates(r)
        odds.append({"rates": r, "text": gacha.odds_text(game)})
    farms = []
    keep = [dict(a) for a in animal_list.ANIMALS]
    for farm, r, hide in GACHA_FARMS:
        if hide:
            animal_list.set_animals([dict(a, hidden=True) if a["id"] in hide else dict(a) for a in keep])
        try:
            game = Game(copy.deepcopy(farm), clock=gw.Clock(), rng=gw.ScriptRng([]))
            if r:
                game.set_rates(r)
            info = gacha.pull_info(game)
            farms.append({"farm": copy.deepcopy(game.farm), "rates": r, "hide": hide, "pull_info": info,
                          "multi_tip": gacha.multi_tip(info), "dex_modes": _jsonable(gacha.dex_modes(game.farm)),
                          "dex_cells": [gacha.dex_cells(game.farm, False), gacha.dex_cells(game.farm, True)],
                          "exchange_question": gacha.exchange_question(game),
                          "exchange_button": gacha.exchange_button(game)})
        finally:
            if hide:
                animal_list.set_animals(keep)
    results = [{"res": res, "lines": gacha.result_lines(res)} for res in GACHA_RESULTS]
    multi = [{"results": rs, "cells": gacha.multi_cells(rs), "summary": gacha.multi_summary(rs)} for rs in GACHA_MULTI]
    toggle = [{"status": st, "walk": w, "text": gacha.toggle_message(st, w)}
              for st in ("on", "off", "full", None) for w in (False, True)]
    return {"odds": odds, "farms": farms, "results": results, "multi": multi,
            "dex_hint": [gacha.dex_hint(False), gacha.dex_hint(True)], "toggle": toggle}


# ---------- 순위 글자 (view/online.py) · 순위 정리 (net/social.py) ----------
def _day(v):
    """date -> 'YYYY-MM-DD' (dict·list 안까지), 그 밖은 그대로"""
    if isinstance(v, datetime.date):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _day(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_day(x) for x in v]
    return v


RANK_ROWS = [
    {"rank": 1, "user_id": "u1", "nickname": "쌀먹왕", "level": 37, "total": 12345678, "animal_count": 12, "skin": "spring"},
    {"rank": "2", "nickname": "", "level": None, "total": "9999", "animal_count": 0},
    {"rank": 3.7, "nickname": None, "level": 2.9, "total": 10000, "animal_count": 3.2},
    {},
]

PERIOD_ROWS = [
    {"rank": 1, "nickname": "톡톡이", "level": 12, "presses": 4321},
    {"rank": 2, "nickname": None, "presses": "77"},
    {"rank": 3, "presses": -5, "level": 0},
    {"rank": 4, "presses": "x", "nickname": "a"},
    {"rank": 5, "presses": 12.9},
]

PRESSES = [0, 1, 999, 1000, 1234567, None, "", "12", -3, 2.5, "x", True, 10 ** 12]

RANGES = [
    ("day", "2026-12-04", "2026-12-05"), ("week", "2026-11-30", "2026-12-07"), ("month", "2026-12-01", "2027-01-01"),
    ("month", "2026-02-01", "2026-03-01"), ("week", "2026-12-28", "2027-01-04"), ("day", None, "2026-12-05"),
    ("day", "2026-12-05", "2026-12-05"), ("day", "2026-12-05T10:00:00+09:00", "2026-12-06"),
    ("season", "2026-11-01", "2026-12-07"), ("month", "2026-12-03", "2027-01-01"), ("week", "bad", "2026-12-07"),
    ("day", "2026-12-04", "2026-12-04x"),
]

TODAYS = ["2026-12-04", "2026-12-07", "2026-12-06", "2026-01-01", "2026-03-31", "2024-02-29", "2026-12-31"]

MINE = [
    None, {},
    {"day": {"presses": 12}, "week": {"presses": 3456}, "month": {"presses": 78901}},
    {"day": {"presses": 5}},
]

MY_PERIODS_RAW = [
    None, [],
    [{"period": "day", "presses": 12, "d_from": "2026-12-04", "d_to": "2026-12-05"},
     {"period": "week", "presses": "345", "d_from": "2026-11-30", "d_to": "2026-12-07"},
     {"period": "month", "presses": None, "d_from": "2026-12-01T00:00:00", "d_to": "bad"},
     {"period": "day", "presses": 99}, {"period": "season", "presses": 1}, "x", None],
    [{"period": "week", "presses": -3}],
]

PERIOD_RAW = [
    {"rank": 1, "user_id": "u", "nickname": "a", "presses": "1234", "d_from": "2026-12-04", "d_to": "2026-12-05", "level": 3},
    {"presses": None, "d_from": None},
    {"presses": 7.9, "d_from": "2026-13-01", "d_to": "2026-12-01T09:00:00Z"},
    "not a row",
]

SEASON_RAW = [
    None, [], {}, [{"id": 2, "name": " 겨울 시즌 ", "started_at": "2026-11-30T15:00:00+00:00"}],
    {"id": "3", "name": "", "started_at": "2026-12-01"}, {"id": 0, "name": "x"}, {"id": True, "name": "x"},
    {"id": "x"}, [{"id": 4, "name": None, "started_at": "2026-12-01T05:00:00Z"}],
    {"id": 5, "name": 7, "started_at": "2026-12-01T23:30:00"}, {"id": 6, "started_at": "2026-12-01T20:00:00-05:00"},
    {"id": 7, "started_at": "bad"}, {"id": 8, "started_at": 5},
]


def build_ranking():
    o = online
    return {
        "PERIOD_TABS": [list(t) for t in o.PERIOD_TABS], "PERIOD_EMPTY": o.PERIOD_EMPTY,
        "rank_cells": [{"row": r, "cells": list(o.rank_cells(r))} for r in RANK_ROWS],
        "period_cells": [{"row": r, "cells": list(o.period_cells(r))} for r in PERIOD_ROWS],
        "presses_text": [[n, o.presses_text(n)] for n in PRESSES],
        "range_text": [{"period": p, "from": a, "to": b, "text": o.range_text(p, a, b),
                        "head0": o.period_head(p, 0, a, b), "head1": o.period_head(p, 1, a, b)} for p, a, b in RANGES],
        "period_range": [{"period": p, "today": t, "back": b, "out": _day(o.period_range(p, t, b))}
                         for t in TODAYS for p in ("day", "week", "month", "season") for b in (0, 1, 2, 13)],
        "my_periods_text": [{"mine": m, "text": o.my_periods_text(m)} for m in MINE],
        "season_head": [{"season": _day(s), "from": f, "text": o.season_head(s, f)}
                        for s in [None, {}, {"name": "겨울 시즌", "start_day": datetime.date(2026, 12, 1)},
                                  {"name": "", "start_day": None}, {"name": "봄"}]
                        for f in [None, "2026-11-30"]],
        "back": [{"period": p, "back": b, "has": o.has_back(p), "text": o.back_button_text(p, b)}
                 for p in ("day", "week", "month") for b in (0, 1)],
        "clean_my_periods": [{"rows": r, "out": _day(social.clean_my_periods(r))} for r in MY_PERIODS_RAW],
        "clean_period_row": [{"row": r, "out": _day(social.clean_period_row(r))} for r in PERIOD_RAW],
        "clean_season": [{"rows": r, "out": _day(social.clean_season(r))} for r in SEASON_RAW],
    }


NICK_TEXTS = [
    "", "   ", "a", " a ", "ab", "쌀먹", "쌀", "  쌀먹왕  ", "가나다라마바사아자차카타", "가나다라마바사아자차카타파",
    "abcdefghijkl", "abcdefghijklm", " abcdefghijkl ", "\u3000쌀먹\u3000", "탭\t글자", "줄\n바꿈", "보이지\u200b않음",
    "e\u0301", "\u1100\u1161\u11a8", "\U0001f600\U0001f600", "\U0001f600", "a\u00a0b", "x" * 16, "가나다라마바사아자차카타파하",
    "\x85ab\x85", "ab\x7f", None,
]
FIRST_TEXT = "쌀먹에서 쓸 닉네임을 정해 주세요. 친구와 순위표에 이 이름이 보여요."      # ui/windows/account.py fill_first 의 글 앞부분


def _check(text):
    try:
        return [account.check_nickname(text), None]
    except account.AccountError as e:
        return [None, str(e)]


def build_nickname():
    return {
        "consts": {"NICK_MIN": account.NICK_MIN, "NICK_MAX": account.NICK_MAX, "NICK_PLACEHOLDER": online.NICK_PLACEHOLDER,
                   "NICK_FREE_NOTE": online.NICK_FREE_NOTE, "FIRST_TEXT": FIRST_TEXT + " " + online.NICK_FREE_NOTE},
        "cases": [{"text": t, "clean": account.clean_nickname(t), "count": online.nick_count_text(t),
                   "problem": online.nick_problem(t), "check": _check(t)} for t in NICK_TEXTS],
    }


# ---------- 플레이 기록 (net/game_log.py, 웹 web/src/net/gameLog.ts, 이슈 #75) ----------
_CID = "0b7e3c1a-1f2e-4d5c-9a8b-7c6d5e4f3a2b"
_A = {"kind": "animal", "id": "cat", "count": 1}
_C = {"kind": "coin", "amount": 120}
_G = {"kind": "gem", "amount": 1}
GL_RESULTS = [
    _A, {"kind": "animal", "id": "cat", "count": 3}, {"kind": "animal", "id": "cat", "count": 0},
    {"kind": "animal", "id": "cat", "count": 200000}, {"kind": "animal", "id": "Bad-ID", "count": 1},
    {"kind": "animal", "id": "cat", "count": True}, {"kind": "animal", "id": "cat", "count": 1.5},
    {"kind": "animal", "id": "x" * 33, "count": 1}, {"kind": "animal", "count": 1}, _C, {"kind": "coin", "amount": 12.7},
    {"kind": "coin", "amount": 0}, {"kind": "coin", "amount": -5}, {"kind": "coin", "amount": 10 ** 13},
    {"kind": "coin", "amount": True}, {"kind": "coin", "amount": "5"}, _G, {"kind": "gem", "amount": 2000},
    {"kind": "dice", "amount": 1}, "coin", None, [],
]
GL_GACHA = [
    ([_A], 10), ([_C] * 10, 10), ([_C] * 11, 10), ([_A, _C, _G], 10), ([_A, {"kind": "dice"}, _G], 10),
    ([_G] * 10, 0), ([_C] * 10, 2_000_000), ([_C], None), ([_C], 2.7), ([_C], -3), ([], 10), (None, 10),
    ([_A] * 25, 7),
]
GL_FIT = [
    {"item": "crop", "id": "쌀", "price": 100, "cur": "coin", "gems": [5, 5], "coins": [300, 200]},
    {"before": {"lv": 3}, "after": {"lv": 1}, "pets_lost": ["cat"] * 30, "pets_new": ["dog"] * 30},
    {"before": "가" * 1400, "pets_new": ["dog_dog_dog"] * 30},
    {"before": "가" * 1400, "pets_new": ["dog"] * 30, "pets_lost": ["cat"] * 30, "items": ["x" * 50] * 10},
    {"big": "가" * 2000}, {"n": 1.5, "ok": True, "none": None, "list": [1, [2, {"a": "b"}]]},
    [], "text", None, {},
]


def _gl_row(**kw):
    row = {"uid": "u1", "cid": _CID, "device_id": "dev", "app_version": "2.10.1", "at": "2026-12-06T01:02:03+00:00",
           "kind": "buy", "data": {"item": "auto"}}
    row.update(kw)
    return {k: v for k, v in row.items() if v is not _DROP}


_DROP = object()
_GD = {"batch": 1, "cost": 10, "results": [{"kind": "animal", "id": "cat", "n": 1, "dup": False}]}


def _gd(**kw):
    d = copy.deepcopy(_GD)
    d.update(kw)
    return d


def _gl_rows():
    return [
        _gl_row(), _gl_row(uid=_DROP), _gl_row(cid="0B7E3C1A-1F2E-4D5C-9A8B-7C6D5E4F3A2B"), _gl_row(cid="nope"),
        _gl_row(cid=_DROP), _gl_row(cid=5), _gl_row(device_id=None), _gl_row(device_id="d" * 100), _gl_row(device_id="d" * 101),
        _gl_row(device_id=3), _gl_row(app_version="v" * 32), _gl_row(app_version="v" * 33), _gl_row(app_version=_DROP),
        _gl_row(at="2026-12-06T01:02:03Z"), _gl_row(at="nope"), _gl_row(at=""), _gl_row(at=1765000000), _gl_row(at=_DROP),
        _gl_row(kind="dance"), _gl_row(kind=None), _gl_row(data=[]), _gl_row(data=None), _gl_row(data={"s": "가" * 1490}),
        _gl_row(data={"s": "가" * 1491}), _gl_row(kind="sync", data={}),
        _gl_row(kind="gacha", data=_GD), _gl_row(kind="gacha", data={}), _gl_row(kind="gacha", data=_gd(extra=1)),
        _gl_row(kind="gacha", data=_gd(batch=2)), _gl_row(kind="gacha", data=_gd(batch=True)),
        _gl_row(kind="gacha", data=_gd(cost=True)), _gl_row(kind="gacha", data=_gd(cost=-1)),
        _gl_row(kind="gacha", data=_gd(cost=1_000_001)), _gl_row(kind="gacha", data=_gd(cost=1.5)),
        _gl_row(kind="gacha", data=_gd(results=[])), _gl_row(kind="gacha", data=_gd(results={})),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "animal", "id": "cat", "n": 1}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "animal", "id": "cat", "n": 1, "dup": 1}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "animal", "id": "cat", "n": 100001}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "animal", "id": "C", "n": 1}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "animal", "n": 1}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "coin", "n": 10 ** 12}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "coin", "n": 10 ** 12 + 1}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "coin", "n": 5, "id": "x"}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "coin", "n": 5, "dup": False}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "gem", "n": 1000}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "gem", "n": 1001}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "gem", "n": 0}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "gem", "n": True}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "gem", "n": 1, "more": 1}])),
        _gl_row(kind="gacha", data=_gd(results=[{"kind": "dice", "n": 1}])), _gl_row(kind="gacha", data=_gd(results=["x"])),
        _gl_row(kind="gacha", data=_gd(batch=10, cost=100, results=[{"kind": "coin", "n": 7}] * 10)),
        "row", None,
    ]


def build_game_log():
    return {
        "consts": {"KINDS": list(game_log.KINDS), "DATA_MAX": game_log.DATA_MAX},
        "results": [{"res": r, "out": game_log.result_entry(r)} for r in GL_RESULTS],
        "gacha": [{"results": r, "cost": c, "out": game_log.gacha_data(r, c)} for r, c in GL_GACHA],
        "fit": [{"data": d, "out": game_log.fit_data(d)} for d in GL_FIT],
        "rows": [{"row": r, "problem": game_log.row_problem(r)} for r in _gl_rows()],
        "make": [{"kind": k, "data": d, "device_id": dev, "at": at,
                  "out": game_log.make_event(k, d, dev, "2.10.1", at, "u1", new_cid=lambda: _CID)}
                 for k, d, dev, at in [("buy", {"item": "auto"}, "dev", 1765000000.4), ("sell", {}, "", 1765000000.5),
                                       ("sync", [], None, 1765000001.6), ("dance", {}, "dev", 0), ("gacha", _GD, "d", 0)]],
    }


# ---------- 바구니 (view/basket.py) ----------
BASKET_STAGES = [(0, 100), (29, 100), (30, 100), (59, 100), (60, 100), (99, 100), (100, 100), (150, 100), (0, 0), (5, 0),
                 (1, 3), (2, 3), (299, 1000), (300, 1000), (599, 1000), (600, 1000), (1999, 2000), (2000, 2000)]
BASKET_LEVELS = [{}, {"5": 1, "4": 4}, {"1": 0}, {"1": 0, "2": 3}, {"10": 2, "9": 3, "100": 1}, {"2": 1234567},
                 {"1٣": 2, "12": 1, "3": 5}, {"999": 1, "1": 1}]
BASKET_SOLD = [("딸기", 5989), ("쌀", 10), ("호두", 0), ("데이지", 12345678), ("고구마", 1), ("abc", 1), ("A밤", 3), ("밤A", 3),
               ("", 3), ("\U0001f600", 7), ("힣", 2), ("가", 2)]
BASKET_TIPS = [(915, False), (915, True), (0, False), (1234567, False), (12, True)]


def _bk(**crops):
    return crops


def _entry(n, coins):
    return {"n": n, "coins": coins}


BASKET_FARMS = [
    # (이름, 농장, 배율, 서버에서 숨긴 내장 작물 id)
    ("new", _farm(), None, []),
    ("mixed", _farm(coins=50, crops=[_crop("데이지", 3), _crop("쌀", 1, 3), _crop("호두", 2)],
                    basket={"cap": 300, "crops": {
                        "쌀": _entry({"1": 12, "2": 3}, 150), "데이지": _entry({"3": 4, "2": 1, "10": 2}, 1234567),
                        "딸기": _entry({"5": 1}, 915), "구아바": _entry({"4": 2}, 777), "두리안": _entry({"1": 1}, 0)}}),
     {"coin": 1.5}, []),
    ("full", _farm(crops=[_crop("데이지", 20), _crop("쌀", 7)], basket={"cap": 100, "crops": {"쌀": _entry({"7": 100}, 9000)}}),
     None, []),
    ("hidden", _farm(crops=[_crop("데이지"), _crop("쌀"), _crop("밤", 2)],
                     basket={"cap": 200, "crops": {"딸기": _entry({"2": 3}, 2298)}}),
     None, ["strawberry", "chestnut", "pepper"]),
]


def build_basket():
    gw = _web_golden()
    farms = []
    for name, farm, rates_, hidden in BASKET_FARMS:
        keep = content.server_items()
        try:
            server = []
            for cid in hidden:
                b = content.bundled_item("crop", cid)
                files = {k: v for k, v in b["files"].items() if v}
                server.append({"kind": "crop", "id": cid, "data": copy.deepcopy(b["data"]), "files": files,
                               "status": content.HIDDEN, "sort": 0, "rev": 1})
            content.apply_server(server)
            game = Game(copy.deepcopy(farm), clock=gw.Clock(), rng=gw.ScriptRng([]))
            if rates_:
                game.set_rates(rates_)
            rows = basket.basket_rows(game)
            farms.append({"name": name, "farm": copy.deepcopy(game.farm), "rates": rates_, "hidden": hidden,
                          "header": basket.basket_header(game),
                          "stage": basket.basket_stage(game.basket_used(), game.basket_cap()),
                          "rows": rows, "sig": _jsonable(basket.rows_sig(rows))})
        finally:
            content.apply_server(keep)
    return {
        "consts": {"FULL_NOTE": basket.FULL_NOTE, "EMPTY_DETAIL": basket.EMPTY_DETAIL},
        "stages": [{"used": u, "cap": c, "stage": basket.basket_stage(u, c),
                    "image": basket.basket_image(basket.basket_stage(u, c))} for u, c in BASKET_STAGES],
        "levels": [{"n": n, "text": basket.level_text(n)} for n in BASKET_LEVELS],
        "sold": [{"name": n, "coins": c, "text": basket.sold_text(n, c)} for n, c in BASKET_SOLD],
        "tips": [{"coins": c, "full": f, "text": basket.harvest_tip(c, f)} for c, f in BASKET_TIPS],
        "farms": farms,
    }


# ---------- 레벨디자인 v2 로 옮긴 뒤 안내 (view/level_design.py, 웹 web/src/view/levelDesignText.ts, 이슈 #153) ----------
MOVED_CASES = [None, {}, {"crops": [], "coins": 0}, {"crops": ["호두"], "coins": 2400},
               {"crops": ["호두", "고구마", "별"], "coins": 452590300}, {"crops": ["쌀", "호두", "밤", "딸기"], "coins": 1234567},
               {"crops": ["쌀"], "coins": 0}, {"crops": ["쌀"]}, {"crops": ["쌀"], "coins": None}]


def build_level_design():
    return {"cases": [{"moved": m, "text": level_design.moved_note(m)} for m in MOVED_CASES]}


# ---------- 새 시즌 안내의 프레스티지 줄 (view/online.py 의 prestige_line, 웹 web/src/view/prestigeText.ts, 이슈 #191) ----------
_LAST = {"season": 4, "level": 412, "coins": 6003240, "gems": 0}
PRESTIGE_CASES = [
    (None, None), ({}, None), ({"prestige": {"n": 0}}, None),
    ({"prestige": {"n": 4, "last": _LAST}}, None), ({"prestige": {"n": 4, "last": _LAST}}, 4),
    ({"prestige": {"n": 4, "last": _LAST}}, 5),
    ({"prestige": {"n": 2, "last": dict(_LAST, level=1000, coins=817853240, gems=30)}}, None),
    ({"prestige": {"n": 1, "last": dict(_LAST, level=7, coins=0, gems=0)}}, 4),
    ({"prestige": {"n": 1, "last": dict(_LAST, coins=0, gems=3)}}, None),
    ({"prestige": {"n": 1, "last": dict(_LAST, level="412")}}, None), ({"prestige": {"n": True, "last": _LAST}}, None),
    ({"prestige": {"n": 3, "last": dict(_LAST, coins=-1)}}, None), ({"prestige": {"n": 3, "last": {"season": 4}}}, None),
    ({"prestige": {"last": _LAST}}, None), ({"prestige": "x"}, None),
]


def build_prestige():
    return {"cases": [{"farm": f, "season": sn, "text": online.prestige_line(f, sn)} for f, sn in PRESTIGE_CASES]}


def build_all():
    with _web_golden()._Tables():
        out = {"sprites": build_sprites(), "progress": build_progress(), "rates": build_rates(), "macro": build_macro(),
               "shop": build_shop(), "gacha": build_gacha(), "ranking": build_ranking(), "nickname": build_nickname(),
               "game_log": build_game_log(),
               "basket": build_basket(), "level_design": build_level_design(), "prestige": build_prestige()}
        for name, (ids, seed, period) in WALK_RUNS.items():
            out[name] = run_case(ids, seed, period)
        return out


# ---------- 파일 ----------
def _j(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


def dump(g):
    """맨 위 칸마다 한 줄, 목록 칸은 항목마다 한 줄"""
    parts = []
    for k, v in g.items():
        if isinstance(v, list):
            parts.append(_j(k) + ": [\n" + ",\n".join(_j(x) for x in v) + "\n]")
        else:
            parts.append(_j(k) + ": " + _j(v))
    return "{\n" + ",\n".join(parts) + "\n}\n"


def stale_message():
    """커밋된 파일이 지금 파이썬으로 다시 만든 것과 같으면 None, 다르거나 없으면 한국어 안내 글"""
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
            # 어디가 다른지 몇 줄 보여 줌 (자동 점검에서만 다를 때 원인을 찾게)
            diff = list(difflib.unified_diff(have.splitlines(), dump(g).splitlines(), "커밋된 것", "다시 만든 것", n=1, lineterm=""))
            bad.append(f"{path.relative_to(ROOT).as_posix()} 가 파이썬 view/ 와 달라요\n" + "\n".join(diff[:30]))
    extra = sorted(p.name for p in OUT_DIR.glob("*.json") if p.stem not in built) if OUT_DIR.is_dir() else []
    bad += [f"web/test/golden_view/{n} 은 만들지 않는 파일이에요" for n in extra]
    if bad:
        return "웹 화면 정답 파일: " + "; ".join(bad) + f". `{HOW}` 를 돌려 주세요"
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
    print(f"정답 파일 {len(built)}개를 web/test/golden_view/ 에 썼어요")


if __name__ == "__main__":
    main()
