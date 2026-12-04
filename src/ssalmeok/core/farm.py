"""쌀먹 - 농장 저장 데이터 만들기와 정리 (저장 형식). 예전 저장 파일이 깨지지 않게 항목마다 따로 확인합니다.
농장 데이터에 항목을 추가하면 new_farm() 과 clean_farm_report() 를 같이 고칩니다.

'dev' 표시 (선택 항목, 새 농장에는 없음): 디버그 메뉴로 숫자를 바꾼 농장은 "debug", 저장 파일이 앱 밖에서 바뀐 농장은 "edited".
서버는 이 표시가 있는 기록을 전체 순위에서 뺍니다 (supabase/migrations/20261210000000_tamper_guard.sql).
한 번 붙으면 초기화(new_farm) 전까지 남고, "edited" 가 "debug" 보다 강합니다 (mark_dev). 시즌 초기화(season_reset)에도 남습니다.

'season' (1부터): 이 농장이 어느 시즌의 기록인지. 예전 저장 파일(항목 없음)은 1. 로그인해 동기화할 때 서버의 지금 시즌보다
작으면 성장만 처음으로 돌립니다 (season_reset, 동물·꾸미기·보석은 남김, docs/plans/2026-12-04-관리자-기능.md).
로그인하지 않은 기록은 바뀌지 않습니다."""
import copy
import math

from ssalmeok.core.balance.cosmetics import DEFAULT_FONT, DEFAULT_SKIN, EFFECT_BY_ID, FONT_BY_ID, SKIN_BY_ID
from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME
from ssalmeok.core.balance.gacha import SLOT_MAX, SLOT_START, WALK_SLOT_MAX, WALK_SLOT_START


DEV_MARKS = ("debug", "edited")     # 농장 'dev' 표시. 뒤에 있을수록 강함 (edited > debug)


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


def starter_names():
    return [c["name"] for c in CROPS if c["price"] == 0 and c["unlock"] <= 1]


def new_farm():
    return {"coins": 0, "crops": [new_crop(n) for n in starter_names()], "auto": False,
            "skins": [DEFAULT_SKIN], "skin": DEFAULT_SKIN, "effects": [],
            "fonts": [DEFAULT_FONT], "font": DEFAULT_FONT, "gems": 0, "exp": 0,
            "animals": {}, "animal_slots": SLOT_START, "animal_on": [],
            "walk_slots": WALK_SLOT_START, "walk_on": [], "season": 1}


# 시즌 초기화(성장만)에서 남기는 항목. 나머지(coins, crops, auto, exp)는 new_farm() 의 값으로 돌아가고 season 은 새 번호.
# 총 키 입력 횟수(Game.total, 농장 밖)는 0, 부스트(저장 안 함)는 Game.replace 가 끕니다.
SEASON_KEEP = ("skins", "skin", "effects", "fonts", "font", "gems",
               "animals", "animal_slots", "animal_on", "walk_slots", "walk_on", "dev")


def season_of(farm):
    """농장의 시즌 번호 (없거나 이상하면 1)"""
    v = farm.get("season", 1) if isinstance(farm, dict) else 1
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        return 1
    return v


def season_reset(farm, season):
    """새 시즌 season 의 농장 (새 dict, farm 은 그대로): 성장(코인·작물·자동 수확·경험치)만 처음으로 돌리고
    동물·동물 칸·켜 둔 동물·스킨·글꼴·효과·보석·'dev' 표시는 남깁니다. 총 횟수는 부른 쪽이 0으로 합니다."""
    out = new_farm()
    for k in SEASON_KEEP:
        if k in farm:
            out[k] = copy.deepcopy(farm[k])
    out["season"] = max(1, int(season))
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
    """id 목록 (스킨·글꼴·효과): first(기본으로 가진 것)로 시작해, 아는 id만 한 번씩. 글자가 아닌 항목은 problems 에."""
    out = list(first)
    for i, v in enumerate(_read_list(d, key, problems)):
        if not isinstance(v, str):
            problems.append(f"{key}[{i}]")
        elif v in known and v not in out:      # 모르는 id(다른 버전에서 생긴 것)는 조용히 뺌
            out.append(v)
    return out


def _read_crops(d, problems):
    """작물 목록. 이상한 작물 하나는 그 작물만 빼고, 빠진 기본 작물은 뒤에 채웁니다."""
    crops, seen = [], set()
    for i, st in enumerate(_read_list(d, "crops", problems)):
        if not isinstance(st, dict):
            problems.append(f"crops[{i}]")
            continue
        name = st.get("id")
        if not isinstance(name, str) or name not in CROP_BY_NAME or name in seen:
            continue
        seen.add(name)
        top = len(CROP_BY_NAME[name]["levels"])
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


def clean_farm_report(d):
    """clean_farm 과 같지만 (정리한 농장, 기본값으로 바꾼 항목 이름 목록)을 돌려줍니다.
    항목마다 따로 확인하므로, 이상한 값은 그 항목(또는 그 작물·동물 하나)만 기본값이 되고 나머지는 그대로 남습니다."""
    problems = []
    if not isinstance(d, dict):
        return new_farm(), ["farm"]
    crops = _read_crops(d, problems)
    skins = _read_ids(d, "skins", SKIN_BY_ID, [DEFAULT_SKIN], problems)
    skin = d.get("skin") if d.get("skin") in skins else DEFAULT_SKIN
    fonts = _read_ids(d, "fonts", FONT_BY_ID, [DEFAULT_FONT], problems)   # 예전 저장 파일에는 글꼴 항목이 없어도 됨
    font = d.get("font") if d.get("font") in fonts else DEFAULT_FONT
    effects = _read_ids(d, "effects", EFFECT_BY_ID, [], problems)        # 산 효과 (예전 저장 파일에는 없어도 됨)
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
    if d.get("dev") in DEV_MARKS:           # 디버그·파일 변경 표시. 모르는 값은 조용히 뺌 (문제 목록에 넣지 않음)
        farm["dev"] = d["dev"]
    return farm, problems


def clean_farm(d, strict=False):
    """저장된 농장 데이터를 읽되, 설정표가 바뀌어도 깨지지 않게 정리합니다.
    strict=True(기록 불러오기)면 값이 이상한 항목이 하나라도 있을 때 조용히 고치지 않고 ValueError(항목 이름들)를 냅니다.
    모르는 id(다른 버전의 작물·스킨 등)는 어느 쪽이든 조용히 뺍니다."""
    farm, problems = clean_farm_report(d)
    if strict and problems:
        raise ValueError(", ".join(problems))
    return farm
