"""쌀먹 - 서버 콘텐츠 규칙 (스킨·효과·글꼴·작물·테두리, Qt 없음). 설계: docs/plans/2026-12-04-서버-콘텐츠.md
콘텐츠 규칙은 모두 여기 한 곳에 있습니다. 서버 캐시(net/content.py), 서버에 저장하기(net/content.py 의 ServerContentStore),
관리 화면, 그림을 불러오는 화면 쪽(ui/theme)이 같이 씁니다.

- 내장 콘텐츠: core/balance/cosmetics.py 의 SKINS / EFFECTS / FONTS, core/balance/crops.py 의 CROPS 와 resources/ 의 그림.
  이 모듈을 처음 import 할 때 그 표를 복사해 내장 목록(_BUILTIN)으로 둡니다 (bundled() 가 돌려주는 것).
- 지금 쓰는 표(SKINS / SKIN_BY_ID, EFFECTS / EFFECT_BY_ID, FONTS / FONT_BY_ID, CROPS / CROP_BY_NAME)는
  '내장 + 서버'를 합친 것입니다. 같은 kind·id 면 서버가 이기고, 서버에만 있는 것은 뒤에 sort 순서로 붙습니다.
  여러 모듈이 그 목록·사전을 import 해 들고 있으므로 core/animals.py 처럼 새 객체로 바꾸지 않고 내용만 바꿉니다 (apply_server, reload).
- 표의 항목에는 원래 키에 더해 "id", "hidden", "server", "rev", "files"({칸: 파일 절대 경로 또는 None})가 붙습니다.
  그림을 불러오는 쪽은 경로를 직접 만들지 않고 file_of(kind, id, 칸) / crop_file(작물 이름, 단계)로 찾습니다.
- 숨긴(hidden) 항목: 표에 그대로 있어서 이미 가진 사람은 계속 쓰고, 상점에서만 빠집니다 (sellable, listed).
- 지킬 것: 기본 스킨(green)과 기본 글꼴(default)은 숨길 수 없고 가격은 0, 처음부터 가지고 시작하는 작물(가격 0, 해금 1)은
  숨길 수 없음, 작물 이름(농장 저장 키)은 한 번 정하면 못 바꿈. 서버 값이 이것을 어겨도 합칠 때 지킵니다.
- 스킨·효과의 선택 칸 thumb_frame(1부터, 없으면 1): 목록·도감 썸네일을 시트의 몇 번째 프레임으로 그릴지 (이슈 #209).
  시트보다 크면 마지막 프레임. 이 칸을 모르는 예전 앱은 validate 가 아는 칸만 읽어서 그냥 무시함.
- 테두리(frame, 이슈 #222): 마이페이지 내 농장 카드에 덮어 그리는 그림 한 장(칸 'frame')과 선택 칸 'thumb'(도감에 보일 정사각형
  썸네일, 64px 또는 128px, 이슈 #266. 없으면 도감도 테두리 그림을 줄여서 보임). 내장 테두리는 없고 서버에만 있으며
  상점에서 팔지 않아 정보는 이름뿐입니다. 그림은 PNG, 가로·세로가 카드 크기 FRAME_W x FRAME_H 의 같은 정수 배(1~FRAME_SCALE_MAX).
  화면은 그 그림을 지금 카드 크기에 맞춰 도트가 흐려지지 않게(가까운 픽셀) 늘이거나 줄여 그립니다 (ui/windows/farm_card.py).
  이 kind 를 모르는 예전 앱은 서버 행을 읽지 않고 건너뜁니다 (net/content.py parse_row).
- 모든 검사 글은 화면에 그대로 보여 줄 수 있는 한국어입니다."""
import copy
import json
import math
import os
import re

from ssalmeok.core.balance import cosmetics as _cos
from ssalmeok.core.balance import crops as _crops
from ssalmeok.core.balance import level_design as _design
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.petfiles import PetError, gif_info_bytes, png_info_bytes
from ssalmeok.paths import resource_path

KINDS = ("skin", "effect", "font", "crop", "frame")
KIND_NAMES = {"skin": "스킨", "effect": "효과", "font": "글꼴", "crop": "작물", "frame": "테두리"}
SLOTS = {"skin": ("normal", "mini"), "effect": ("normal", "mini"), "font": ("font",),
         "crop": ("seed", "growing", "harvest"), "frame": ("frame", "thumb")}
REQUIRED = {"skin": (), "effect": ("normal", "mini"), "font": ("font",), "crop": ("seed", "growing", "harvest"),
            "frame": ("frame",)}
SLOT_NAMES = {"normal": "기본 화면 그림", "mini": "미니 화면 그림", "font": "글꼴 파일",
              "seed": "씨앗 그림", "growing": "자라는 중 그림", "harvest": "수확 가능 그림", "frame": "테두리 그림",
              "thumb": "도감 그림"}
UNSOLD = ("frame",)                     # 상점에서 팔지 않는 종류: 정보에 가격이 없음 (얻는 길은 도전과제 보상·운영 우편)
COLOR_KEYS = ("BG", "PANEL", "LINE", "TEXT", "SUB", "GOLD", "HOT", "HOT_HOVER", "ON_HOT")
PROTECTED = {("skin", _cos.DEFAULT_SKIN), ("font", _cos.DEFAULT_FONT)}     # 숨길 수 없고 가격은 0
ACTIVE, HIDDEN = "active", "hidden"
ID_RE = re.compile(r"^[a-z0-9_]{1,32}$")                     # 서버 content.id 와 같음
FILE_RE = re.compile(r"^[a-z0-9_.-]{1,80}\.(png|gif|ttf|otf)$")  # 버킷 파일 이름 (서버 content_path_ok 와 같음)
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

NORMAL_W, NORMAL_H = 1008, 400          # 기본 화면 그림 프레임 (시트는 가로로 이어 붙이고, 길면 여러 줄. sheet_grid)
MINI_W = MINI_H = 216                   # 미니 화면 그림 프레임
SHEET_FRAME = {"normal": (NORMAL_W, NORMAL_H), "mini": (MINI_W, MINI_H)}     # 시트 칸 -> 프레임 하나의 크기
MAX_SHEET_PIXELS = 64 * 1024 * 1024     # 시트 한 장의 픽셀 수 상한 (Qt 가 그림 하나에 쓰는 메모리 한도 256MB = 픽셀당 4바이트)
CROP_IMG_MIN, CROP_IMG_MAX = 16, 128    # 작물 그림 한 변 (정사각형)
FRAME_W, FRAME_H = 462, 240             # 테두리 그림 한 배 크기 = 마이페이지 내 농장 카드의 설계 크기 (기획 예시 그림과 같음)
FRAME_SCALE_MAX = 4                     # 테두리 그림은 FRAME_W x FRAME_H 의 1~4 배 (가로·세로 같은 배)
FRAME_THUMB = 64                        # 테두리 도감 그림(칸 'thumb', 이슈 #266)의 도트 크기 = 도감에 그리는 크기
FRAME_THUMB_SIZES = (FRAME_THUMB, FRAME_THUMB * 2)      # 받는 그림 크기 (정사각형, 64px 또는 도트를 2배로 키운 128px)
# 테두리 그림 안의 자리 (한 배 크기 기준). 카드 글자는 이 자리를 피해서 놓입니다 (ui/windows/farm_card.py):
# 위쪽 FRAME_BAND px 띠는 왼쪽 위 장식(왕관·칭호)이 쓰고, 둘레 FRAME_BORDER px 안쪽에는 글자·그림을 놓지 않습니다.
FRAME_BAND = 44
FRAME_BORDER = 14
MAX_FILE_BYTES = 10 * 1024 * 1024       # 파일 하나 (서버 버킷 한도와 같음)
MAX_PRICE = 10 ** 12
MAX_NAME = 40                           # 스킨·효과·글꼴 이름 길이
MAX_CROP_NAME = 20                      # 작물 이름 길이 (서버 검사와 같음)
MAX_LEVELS = max(len(c["levels"]) for c in _design.CROPS)  # 작물 레벨표 줄 수 상한 = 작물 만렙 (v3 20, 이슈 #243). 넘는 서버 행은 쓰지 않음
MAX_STEP = 10 ** 9
FPS_RANGE = (1, 30)
THUMB_KINDS = ("skin", "effect")        # 목록 썸네일을 시트의 몇 번째 프레임으로 그릴지 고를 수 있는 종류 (이슈 #209)
THUMB_FRAME_DEFAULT = 1                 # thumb_frame 의 기본값 (1부터 센 프레임 번호)
THUMB_FRAME_MAX = 500                   # 이보다 큰 번호는 쓰지 않음 (시트가 이보다 짧으면 마지막 프레임을 씀)
SCALE_RANGE = (0.5, 2.0)
PIXEL_RANGE = (6, 64)
EFFECT_GROUPS = ("weather",)            # 지금은 모든 효과가 한 묶음 (저장된 선택과 이어지게)

# ---------- 내장 그림 파일 이름 ----------
SKIN_DIR = "skins"                      # resources/skins/<스킨id>_<normal|mini>_sheet.png
EFFECT_DIR = "effects"                  # resources/effects/<folder 또는 group>/<효과id>_<normal|mini>_sheet.png
FONT_DIR = _cos.FONT_DIR                # resources/fonts/<file>
IMG_DIR = "images"                      # resources/images/<작물 키>_{1_seed,3_growing,4_harvest}.png, 새싹은 sprout.png
SHEET_EXTS = ("png", "jpg", "jpeg", "webp")
# 내장 작물 이름 -> 그림 이름(내장 작물의 id). 서버 작물은 id 가 그림 폴더 이름입니다.
# 레벨디자인 표(core/balance/level_design.py, xlsx 의 '그림 id' 칸)에서 만듭니다 (v3 51종, 예전 12종 중 남은 작물의 id 는 그대로).
CROP_IMG = {c["name"]: c["id"] for c in _design.CROPS}
CROP_SLOT_FILE = {"seed": "{c}_1_seed", "growing": "{c}_3_growing", "harvest": "{c}_4_harvest"}
STAGE_SLOTS = ("seed", None, "growing", "harvest")     # 작물 단계(0~3) -> 그림 칸. 새싹(1)은 모든 작물이 SPROUT 를 같이 씀
SPROUT = "sprout"

# 지금 쓰는 표 (core/balance 의 같은 객체)
SKINS, SKIN_BY_ID = _cos.SKINS, _cos.SKIN_BY_ID
EFFECTS, EFFECT_BY_ID = _cos.EFFECTS, _cos.EFFECT_BY_ID
FONTS, FONT_BY_ID = _cos.FONTS, _cos.FONT_BY_ID
CROPS, CROP_BY_NAME = _crops.CROPS, _crops.CROP_BY_NAME
FRAMES, FRAME_BY_ID = _cos.FRAMES, _cos.FRAME_BY_ID

_BUILTIN = {"skin": copy.deepcopy(SKINS), "effect": copy.deepcopy(EFFECTS),
            "font": copy.deepcopy(FONTS), "crop": copy.deepcopy(CROPS), "frame": copy.deepcopy(FRAMES)}
_server = []                            # 마지막으로 합친 서버 항목 (apply_server 의 인자 모양)
_generation = 0


# ---------- 숫자 읽기 ----------
def _int(v):
    """정수 (정수 값인 실수도). bool·NaN·무한대·글자는 None"""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and math.isfinite(v) and v.is_integer():
        return int(v)
    return None


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def _name(v, limit, errors, what="이름"):
    s = v.strip() if isinstance(v, str) else ""
    if not s:
        errors.append(f"{what}을 적어 주세요")
    elif len(s) > limit:
        errors.append(f"{what}은 {limit}자까지 쓸 수 있어요")
    return s


def _price(v, errors):
    n = _int(v)
    if n is None or n < 0:
        errors.append("가격은 0 이상의 정수로 적어 주세요")
        return 0
    if n > MAX_PRICE:
        errors.append("가격이 너무 커요")
    return n


def _rent_price(v, errors):
    n = _int(v)
    if n is None or n < 0:
        errors.append("기간제 가격은 0 이상의 정수로 적어 주세요 (0 이면 기간제로 팔지 않아요)")
        return 0
    if n > MAX_PRICE:
        errors.append("기간제 가격이 너무 커요")
    return n


def _thumb_frame(v, errors):
    """썸네일 프레임 번호 (1부터). 없으면 기본값. 예전 앱은 이 칸을 모르고 무시합니다 (validate 가 아는 칸만 돌려줌)"""
    n = _int(v)
    if n is None or not 1 <= n <= THUMB_FRAME_MAX:
        errors.append(f"썸네일 프레임은 1~{THUMB_FRAME_MAX} 사이의 정수로 적어 주세요")
        return THUMB_FRAME_DEFAULT
    return n


def clamp_frame(frame, count):
    """썸네일 프레임 번호(1부터)를 시트 프레임 수(count)에 맞춤: 1 아래·이상한 값은 1, 시트보다 크면 마지막 프레임"""
    n = _int(frame)
    n = THUMB_FRAME_DEFAULT if n is None or n < 1 else n
    return min(n, max(1, _int(count) or 1))


def thumb_frame_of(kind, id):
    """지금 표의 스킨·효과가 썸네일로 쓸 프레임 번호 (1부터, 없으면 1). 시트 길이에 맞추는 것은 clamp_frame 이 함"""
    if kind not in THUMB_KINDS:
        return THUMB_FRAME_DEFAULT
    e = get(kind, id)
    n = _int(e.get("thumb_frame", THUMB_FRAME_DEFAULT)) if e is not None else None
    return n if n is not None and 1 <= n <= THUMB_FRAME_MAX else THUMB_FRAME_DEFAULT


def rent_price_of(kind, id):
    """기간제(RENT_DAYS 일) 값 (이슈 #159). 기간제로 팔지 않으면 None: 스킨·효과가 아님, 표에 없음, 숨김, 값(price)이 0(기본 스킨 등),
    rent_price 가 0. rent_price 가 없는 항목은 RENT_PRICE."""
    if kind not in _cos.RENT_KINDS or not sellable(kind, id):
        return None
    e = get(kind, id)
    price, rent = _int(e.get("price")), _int(e.get("rent_price", _cos.RENT_PRICE))
    if not price or price < 0 or not rent or rent < 0:
        return None
    return rent


# ---------- 정보 검사 ----------
def validate(kind, data, id=None):
    """종류별 정보(data)를 검사하고 정리합니다. (정리한 data, 문제 글 목록). 문제가 없으면 목록이 비어 있습니다.
    id 를 주면 그 항목에 걸린 규칙도 봅니다: 기본 스킨·글꼴의 가격 0, 작물 이름 못 바꿈, 다른 작물과 이름 겹침."""
    errors = []
    if kind not in KINDS:
        return {}, ["모르는 종류예요"]
    if not isinstance(data, dict):
        return {}, ["정보가 비어 있어요"]
    if kind == "crop":
        clean = _validate_crop(data, errors)
    elif kind in UNSOLD:                            # 테두리: 이름만 (팔지 않음)
        clean = {"name": _name(data.get("name"), MAX_NAME, errors)}
    else:
        clean = {"name": _name(data.get("name"), MAX_NAME, errors), "price": _price(data.get("price"), errors)}
        if kind in _cos.RENT_KINDS:                 # 기간제 값 (이슈 #159): 없으면 기본값, 0 이면 기간제로 팔지 않음
            clean["rent_price"] = _rent_price(data.get("rent_price", _cos.RENT_PRICE), errors)
        if kind in THUMB_KINDS:                     # 목록 썸네일 프레임 (이슈 #209): 없으면 1
            clean["thumb_frame"] = _thumb_frame(data.get("thumb_frame", THUMB_FRAME_DEFAULT), errors)
        if kind == "skin":
            clean["colors"] = _colors(data.get("colors"), errors)
        elif kind == "effect":
            fps = _int(data.get("fps"))
            if fps is None or not FPS_RANGE[0] <= fps <= FPS_RANGE[1]:
                errors.append(f"초당 프레임 수(fps)는 {FPS_RANGE[0]}~{FPS_RANGE[1]} 사이의 정수로 적어 주세요")
            clean["fps"] = fps if fps is not None else 1
            group = data.get("group", EFFECT_GROUPS[0])
            if group not in EFFECT_GROUPS:
                errors.append("효과 묶음은 지금은 weather 만 쓸 수 있어요")
            clean["group"] = EFFECT_GROUPS[0]
        elif kind == "font":
            clean.update(_font_fields(data, errors))
    if id is not None:
        if (kind, id) in PROTECTED and clean.get("price") != 0:
            errors.append(f"기본 {KIND_NAMES[kind]}의 가격은 0 이어야 해요")
        if kind == "crop" and not errors:
            errors.extend(_crop_name_rules(id, clean["name"]))
    return clean, errors


def _colors(v, errors):
    out = {}
    v = v if isinstance(v, dict) else {}
    for k in COLOR_KEYS:
        c = v.get(k)
        if isinstance(c, str) and COLOR_RE.match(c.strip()):
            out[k] = c.strip().lower()
        else:
            errors.append(f"색 {k} 는 #rrggbb 모양으로 적어 주세요")
            out[k] = "#000000"
    return out


def _font_fields(data, errors):
    family = data.get("family")
    family = family.strip() if isinstance(family, str) else ""
    if not family:
        errors.append("글꼴 이름(family)이 비어 있어요")
    elif len(family) > 100:
        errors.append("글꼴 이름(family)이 너무 길어요")
    pixel = data.get("pixel")
    if pixel is not None:
        pixel = _int(pixel)
        if pixel is None or not PIXEL_RANGE[0] <= pixel <= PIXEL_RANGE[1]:
            errors.append(f"도트 크기(pixel)는 비워 두거나 {PIXEL_RANGE[0]}~{PIXEL_RANGE[1]} 사이로 적어 주세요")
            pixel = None
    scale = _num(data.get("scale", 1.0))
    if scale is None or not SCALE_RANGE[0] <= scale <= SCALE_RANGE[1]:
        errors.append(f"크기 배율(scale)은 {SCALE_RANGE[0]}~{SCALE_RANGE[1]:g} 사이로 적어 주세요")
        scale = 1.0
    bold = data.get("bold", False)
    if not isinstance(bold, bool):
        errors.append("굵게(bold)는 켜기/끄기로 정해 주세요")
        bold = False
    return {"family": family, "pixel": pixel, "scale": scale, "bold": bold}


def _validate_crop(data, errors):
    name = data.get("name")
    name = name.strip() if isinstance(name, str) else ""
    if not 1 <= len(name) <= MAX_CROP_NAME:
        errors.append(f"작물 이름은 1~{MAX_CROP_NAME}자로 적어 주세요")
    unlock = _int(data.get("unlock"))
    if unlock is None or not 1 <= unlock <= len(LEVELS):
        errors.append(f"해금 레벨은 1~{len(LEVELS)} 사이로 적어 주세요")
        unlock = 1
    price = _price(data.get("price"), errors)
    steps = data.get("steps")
    clean_steps = []
    if isinstance(steps, (list, tuple)) and len(steps) == 3:
        clean_steps = [_int(s) for s in steps]
    if len(clean_steps) != 3 or any(s is None or not 0 < s <= MAX_STEP for s in clean_steps):
        errors.append("자라는 데 필요한 타자 수(steps)는 양의 정수 3개로 적어 주세요")
        clean_steps = [1, 1, 1]
    levels = data.get("levels")
    clean_levels = []
    if not isinstance(levels, (list, tuple)) or not 1 <= len(levels) <= MAX_LEVELS:
        errors.append(f"작물 레벨표(levels)는 1~{MAX_LEVELS}줄로 적어 주세요")
    else:
        for i, row in enumerate(levels):               # 처음 틀린 줄 하나만 알려 줌
            coin, cost = [_int(x) for x in row] if isinstance(row, (list, tuple)) and len(row) == 2 else (None, None)
            bad = None
            if coin is None or coin <= 0 or coin > MAX_PRICE:
                bad = f"레벨 {i + 1}: 수확 코인은 1 이상의 정수로 적어 주세요"
            elif cost is None or cost < 0 or cost > MAX_PRICE:
                bad = f"레벨 {i + 1}: 올리는 비용은 0 이상의 정수로 적어 주세요"
            elif i == 0 and cost != 0:
                bad = "레벨 1 의 올리는 비용은 0 이어야 해요"
            if bad:
                errors.append(bad)
                break
            clean_levels.append([coin, cost])
    clean_levels = clean_levels or [[1, 0]]
    return {"name": name, "unlock": unlock, "price": price, "steps": clean_steps, "levels": clean_levels}


def _crop_name_rules(cid, name):
    out = []
    locked = locked_name("crop", cid)
    if locked is not None and locked != name:
        out.append(f"작물 이름은 바꿀 수 없어요 (저장 기록이 '{locked}' 이름을 써요)")
    for c in _crop_entries():
        if c["name"] == name and c["id"] != cid:
            out.append(f"'{name}' 은 이미 다른 작물이 쓰는 이름이에요")
            break
    return out


def _crop_entries():
    """지금 표의 작물 + 내장 작물 ({"id", "name"})"""
    out = [{"id": c.get("id") or CROP_IMG.get(c["name"]), "name": c["name"]} for c in CROPS]
    out += [{"id": CROP_IMG.get(c["name"]), "name": c["name"]} for c in _BUILTIN["crop"]]
    return out


def check_id(id):
    """id 모양 검사 (영문 소문자·숫자·밑줄 1~32자). 문제 글 또는 None"""
    if not isinstance(id, str) or not ID_RE.match(id):
        return "코드값(id)은 영문 소문자·숫자·밑줄로 32자까지 적어 주세요"
    return None


# ---------- 지킬 것 ----------
def is_starter(data):
    """처음부터 가지고 시작하는 작물인지 (가격 0, 해금 1)"""
    return isinstance(data, dict) and data.get("price") == 0 and data.get("unlock") == 1


def hide_error(kind, id, data=None):
    """숨길 수 없으면 그 이유 글, 숨길 수 있으면 None. data: 숨길 때의 정보 (없으면 지금 표의 값만 봄)"""
    if (kind, id) in PROTECTED:
        return f"기본 {KIND_NAMES[kind]}은 숨길 수 없어요"
    if kind == "crop":
        cur = get("crop", id)
        builtin = next((c for c in _BUILTIN["crop"] if CROP_IMG.get(c["name"]) == id), None)
        if any(is_starter(d) for d in (data, cur, builtin) if d is not None):
            return "처음부터 가지고 시작하는 작물은 숨길 수 없어요"
    return None


def can_hide(kind, id, data=None):
    return hide_error(kind, id, data) is None


def locked_name(kind, id):
    """한 번 정해서 못 바꾸는 이름 (작물이 내장이거나 서버에 이미 있으면 그 이름), 없으면 None"""
    if kind != "crop":
        return None
    for c in _BUILTIN["crop"]:
        if CROP_IMG.get(c["name"]) == id:
            return c["name"]
    cur = get("crop", id)
    if cur is not None:
        return cur["name"]
    for it in _server:
        if it.get("kind") == "crop" and it.get("id") == id and isinstance(it.get("data"), dict):
            return it["data"].get("name")
    return None


def name_locked(kind, id):
    return locked_name(kind, id) is not None


def missing_slots(kind, id, present):
    """꼭 있어야 하는데 없는 그림 칸 목록. present: 있는 칸들 (기본 글꼴은 파일 없이 시스템 글꼴을 씀)"""
    if kind == "font" and id == _cos.DEFAULT_FONT:
        return []
    return [s for s in REQUIRED.get(kind, ()) if s not in set(present)]


# ---------- 파일 검사 ----------
def sniff(data):
    """파일 내용으로 {"format": "png"/"gif"/"ttf"/"otf"/None, "w", "h", "bytes"} 를 돌려줍니다 (글꼴은 w, h 가 0)."""
    data = bytes(data or b"")
    info = {"format": None, "w": 0, "h": 0, "bytes": len(data)}
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            p = png_info_bytes(data)
            info.update(format="png", w=p["width"], h=p["height"])
        elif data[:6] in (b"GIF87a", b"GIF89a"):
            g = gif_info_bytes(data)
            info.update(format="gif", w=g["width"], h=g["height"])
        else:
            info["format"] = font_format(data)
    except PetError:
        info["format"] = None
    return info


def font_format(data):
    """TTF/OTF 머리(첫 4바이트)로 'ttf' / 'otf', 아니면 None (글꼴 묶음 .ttc 는 쓰지 않음)"""
    head = bytes(data[:4])
    if len(data) < 12:
        return None
    if head in (b"\x00\x01\x00\x00", b"true"):
        return "ttf"
    if head == b"OTTO":
        return "otf"
    return None


def file_info(path):
    """파일 경로의 sniff 결과. 못 읽으면 format None"""
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_FILE_BYTES + 1)
    except OSError:
        return {"format": None, "w": 0, "h": 0, "bytes": 0}
    info = sniff(data)
    try:
        info["bytes"] = os.path.getsize(path)
    except OSError:
        pass
    return info


def sheet_grid(w, h, frame):
    """스킨·효과 시트(w x h)의 (한 줄 프레임 수, 줄 수). frame: 프레임 하나의 크기 (SHEET_FRAME).
    가로·세로가 모두 프레임 크기의 배수면 여러 줄 시트(이슈 #265), 그 밖에는 한 줄로 보고 가로/세로 비율로 셉니다 (최소 1장).
    비율만으로는 여러 줄인지 알 수 없어서(8064x1600 은 4줄 32장인데 한 줄 2장과 비율이 같음) 크기로 판단합니다."""
    fw, fh = frame
    if w <= 0 or h <= 0:
        return 1, 1
    if h > fh and w % fw == 0 and h % fh == 0:
        return w // fw, h // fh
    return max(1, round(w * fh / (h * fw))), 1


def sheet_cell(w, h, grid, i):
    """시트(w x h, grid = sheet_grid 결과)의 i 번째(0부터) 프레임 자리 (x, y, 너비, 높이). 왼쪽 위부터 오른쪽으로, 줄이 끝나면 다음 줄"""
    cols, rows = grid
    fw, fh = w // cols, h // rows
    return (i % cols) * fw, (i // cols) * fh, fw, fh


def check_file(kind, slot, info):
    """그림·글꼴 파일 하나가 그 칸에 맞는지. 문제 글 또는 None.
    info: {"format": "png"/"gif"/"ttf"/"otf", "w", "h", "bytes"} (sniff / file_info 결과)"""
    if kind not in SLOTS or slot not in SLOTS[kind]:
        return "모르는 그림 칸이에요"
    what = SLOT_NAMES[slot]
    if not isinstance(info, dict):
        return f"{what}: 파일을 읽지 못했어요"
    fmt, w, h, size = info.get("format"), _int(info.get("w")) or 0, _int(info.get("h")) or 0, _int(info.get("bytes"))
    if size is None or size <= 0:
        return f"{what}: 빈 파일이에요"
    if size > MAX_FILE_BYTES:
        return f"{what}: 파일이 너무 커요 ({MAX_FILE_BYTES // (1024 * 1024)}MB 까지)"
    if kind == "font":
        return None if fmt in ("ttf", "otf") else f"{what}: TTF 또는 OTF 글꼴 파일만 쓸 수 있어요"
    if fmt != "png":
        return f"{what}: PNG 파일만 쓸 수 있어요"
    if kind == "frame" and slot == "thumb":
        if w != h or w not in FRAME_THUMB_SIZES:
            return f"{what}: 정사각형 {' 또는 '.join(f'{n}x{n}' for n in FRAME_THUMB_SIZES)}px 이어야 해요 (지금 {w}x{h}px)"
        return None
    if kind == "frame":
        k = w // FRAME_W if w > 0 and w % FRAME_W == 0 else 0
        if not (1 <= k <= FRAME_SCALE_MAX and h == k * FRAME_H):
            return (f"{what}: {FRAME_W}x{FRAME_H}px 이거나 그 정수 배(가로·세로 같은 배, {FRAME_SCALE_MAX}배까지)여야 해요 "
                    f"(지금 {w}x{h}px)")
        return None
    if kind == "crop":
        if w != h:
            return f"{what}: 정사각형이어야 해요 (지금 {w}x{h}px)"
        if not CROP_IMG_MIN <= w <= CROP_IMG_MAX:
            return f"{what}: {CROP_IMG_MIN}~{CROP_IMG_MAX}px 이어야 해요 (지금 {w}px)"
        return None
    fw, fh = SHEET_FRAME[slot]
    if h <= 0 or h % fh:
        return f"{what}: 세로가 {fh}px 의 배수여야 해요 (지금 {h}px, 한 줄이면 {fh}px)"
    if w <= 0 or w % fw:
        return f"{what}: 가로가 {fw}px 의 배수여야 해요 (지금 {w}px, 프레임을 가로로 이어 붙임)"
    if w * h > MAX_SHEET_PIXELS:
        return f"{what}: 프레임이 너무 많아요 ({MAX_SHEET_PIXELS // (fw * fh)}개까지, 지금 {w * h // (fw * fh)}개)"
    return None


def frames_of(kind, slot, info):
    """시트 그림의 프레임 수 (스킨·효과 그림, 크기가 맞을 때). 그 밖에는 0"""
    if kind not in ("skin", "effect") or check_file(kind, slot, info):
        return 0
    cols, rows = sheet_grid(info["w"], info["h"], SHEET_FRAME[slot])
    return cols * rows


# ---------- 내장 콘텐츠 ----------
def _first_existing(paths):
    for p in paths:
        if os.path.isfile(p):
            return p
    return None


def _builtin_files(kind, entry):
    """내장 항목의 {칸: 파일 절대 경로 또는 None}"""
    iid = _entry_id(kind, entry)
    if kind == "skin":
        return {s: _first_existing(resource_path(os.path.join(SKIN_DIR, f"{iid}_{s}_sheet.{e}")) for e in SHEET_EXTS)
                for s in SLOTS[kind]}
    if kind == "effect":
        folder = entry.get("folder") or entry.get("group", "")
        return {s: _first_existing(resource_path(os.path.join(EFFECT_DIR, folder, f"{iid}_{s}_sheet.{e}"))
                                   for e in SHEET_EXTS)
                for s in SLOTS[kind]}
    if kind == "font":
        f = entry.get("file")
        return {"font": _first_existing([resource_path(os.path.join(FONT_DIR, f))]) if f else None}
    if kind == "frame":
        return {s: None for s in SLOTS[kind]}       # 내장 테두리는 없음 (자리만)
    return {s: _first_existing([resource_path(os.path.join(IMG_DIR, CROP_SLOT_FILE[s].format(c=iid) + ".png"))])
            for s in SLOTS[kind]}


def _entry_id(kind, entry):
    if kind == "crop":
        return entry.get("id") or CROP_IMG.get(entry["name"]) or entry["name"]
    return entry["id"]


def _entry_data(kind, e):
    """표 항목 -> 종류별 정보 (서버 data 모양)"""
    if kind == "crop":
        return {"name": e["name"], "unlock": e["unlock"], "price": e["price"], "steps": list(e["steps"]),
                "levels": [list(x) for x in e["levels"]]}
    if kind in UNSOLD:
        return {"name": e["name"]}
    out = {"name": e["name"], "price": e["price"]}
    if kind in _cos.RENT_KINDS:
        out["rent_price"] = e.get("rent_price", _cos.RENT_PRICE)
    if kind in THUMB_KINDS:
        out["thumb_frame"] = e.get("thumb_frame", THUMB_FRAME_DEFAULT)
    if kind == "skin":
        out["colors"] = dict(e["colors"])
    elif kind == "effect":
        out.update(fps=e["fps"], group=e.get("group", EFFECT_GROUPS[0]))
    else:
        out.update(family=e["family"], pixel=e.get("pixel"), scale=e.get("scale", 1.0), bold=bool(e.get("bold")))
    return out


def bundled(kind):
    """앱에 들어 있는 그 종류의 항목 목록 (내장 순서): [{"id", "data", "files": {칸: 절대 경로 또는 None}}]"""
    return [{"id": _entry_id(kind, e), "data": _entry_data(kind, e), "files": _builtin_files(kind, e)}
            for e in _BUILTIN[kind]]


def bundled_item(kind, id):
    """내장 항목 하나 (bundled 모양) 또는 None"""
    return next((b for b in bundled(kind) if b["id"] == id), None) if kind in KINDS else None


# ---------- 합치기 ----------
def _live(kind, id, data, files, hidden, server, rev, base=None):
    """지금 쓰는 표의 항목 하나. base: 내장 항목(효과 folder, 글꼴 file 같은 내장 전용 키를 이어 받음)"""
    out = dict(base or {})
    out.update(copy.deepcopy(data))
    if kind == "crop":
        out["levels"] = [tuple(x) for x in out["levels"]]
        out["steps"] = list(out["steps"])
    out.update(id=id, hidden=bool(hidden), server=bool(server), rev=rev,
               files={s: files.get(s) for s in SLOTS[kind]})
    if kind == "font":
        path = out["files"].get("font")
        if server:
            out["file"] = os.path.basename(path) if path else None
        out.setdefault("file", None)
        out["ok"] = not out.get("file")        # 파일이 있는 글꼴은 화면 쪽이 등록해 본 뒤 ok (ui/theme/style.register_fonts)
    return out


def _server_ok(it):
    """서버 항목(apply_server 의 인자)이 쓸 만한지: 종류·id 모양, 정보 검사, 꼭 있어야 할 그림"""
    if not isinstance(it, dict) or it.get("kind") not in KINDS or not isinstance(it.get("id"), str):
        return None
    kind, iid = it["kind"], it["id"]
    if not ID_RE.match(iid):
        return None
    data, errors = validate(kind, it.get("data"))
    if errors:
        return None
    files = {s: p for s, p in (it.get("files") or {}).items() if s in SLOTS[kind] and isinstance(p, str) and p}
    if missing_slots(kind, iid, files):
        return None
    if (kind, iid) in PROTECTED:
        data["price"] = 0
    try:
        rev = int(it.get("rev") or 0)
        sort = int(it.get("sort") or 0)
    except (TypeError, ValueError):
        rev = sort = 0
    return {"kind": kind, "id": iid, "data": data, "files": files, "hidden": it.get("status") == HIDDEN,
            "rev": rev, "sort": sort}


def merge(kind, server):
    """그 종류의 내장 항목과 서버 항목을 합친 표 (새 목록, 원래 것은 그대로).
    내장 순서를 두고 같은 id 는 그 자리에서 서버 것으로(서버가 이김), 서버에만 있는 것은 뒤에 (sort, id) 순서로 붙입니다.
    지킬 것: 기본 스킨·글꼴은 숨기지 않고 가격 0, 처음부터 가진 작물은 숨기지 않음, 작물 이름은 내장 이름 그대로,
    다른 작물과 이름이 겹치는 서버 작물은 뺍니다."""
    srv = {}
    for it in server:
        ok = _server_ok(it)
        if ok is not None and ok["kind"] == kind:
            srv[ok["id"]] = ok
    out, seen, names = [], set(), set()
    for e in _BUILTIN[kind]:
        iid = _entry_id(kind, e)
        if iid in seen:
            continue
        seen.add(iid)
        s = srv.get(iid)
        if s is None:
            out.append(_live(kind, iid, _entry_data(kind, e), _builtin_files(kind, e), False, False, 0, base=e))
        else:
            data = dict(s["data"])
            if kind == "crop":
                data["name"] = e["name"]               # 작물 이름은 저장 키라서 내장 이름 그대로
            out.append(_live(kind, iid, data, s["files"], s["hidden"], True, s["rev"], base=e))
        if kind == "crop":
            names.add(e["name"])
    for s in sorted((s for i, s in srv.items() if i not in seen), key=lambda s: (s["sort"], s["id"])):
        if kind == "crop":
            if s["data"]["name"] in names:
                continue
            names.add(s["data"]["name"])
        out.append(_live(kind, s["id"], s["data"], s["files"], s["hidden"], True, s["rev"]))
    for e in out:                                   # 지킬 것: 숨기지 못하는 항목
        if e["hidden"] and not can_hide(kind, e["id"], e):
            e["hidden"] = False
    return out


def _tables(kind):
    if kind == "skin":
        return SKINS, SKIN_BY_ID, "id"
    if kind == "effect":
        return EFFECTS, EFFECT_BY_ID, "id"
    if kind == "font":
        return FONTS, FONT_BY_ID, "id"
    if kind == "frame":
        return FRAMES, FRAME_BY_ID, "id"
    return CROPS, CROP_BY_NAME, "name"


def _signature(entries):
    return json.dumps([{k: v for k, v in e.items() if k != "ok"} for e in entries],
                      ensure_ascii=False, sort_keys=True, default=str)


def _set(kind, entries):
    """그 종류의 표를 entries 로 그 자리에서 바꿔 끼웁니다 (같은 객체 그대로). 글꼴은 같은 파일이면 등록 결과(ok)를 이어 받음"""
    lst, by, key = _tables(kind)
    if kind == "font":
        for e in entries:
            old = by.get(e["id"])
            if old is not None and old.get("ok") and e.get("file") and \
                    (old.get("files") or {}).get("font") == e["files"].get("font"):
                e["ok"] = True
    lst[:] = entries
    by.clear()
    by.update({e[key]: e for e in entries})


def _rebuild(server):
    """서버 항목으로 모든 표를 다시 채웁니다. 표가 바뀌었으면 True"""
    global _generation
    changed = False
    for kind in KINDS:
        merged = merge(kind, server)
        lst = _tables(kind)[0]
        if _signature(lst) != _signature(merged):
            _set(kind, merged)
            changed = True
    if changed:
        _generation += 1
    return changed


def apply_server(items):
    """서버 항목 목록(net.content.ContentCache.items() 모양: {"kind", "id", "data", "files": {칸: 절대 경로},
    "status", "sort", "rev"})을 내장과 합쳐 표를 그 자리에서 바꿔 끼웁니다.
    바뀐(새로 생기거나, 고쳐지거나, 빠진) 서버 항목의 (kind, id) 목록을 돌려줍니다. 전과 같으면 []."""
    global _server
    items = [dict(it) for it in (items or []) if isinstance(it, dict)]

    def sig(it):
        return json.dumps(it, ensure_ascii=False, sort_keys=True, default=str)

    old = {(it.get("kind"), it.get("id")): sig(it) for it in _server}
    new = {(it.get("kind"), it.get("id")): sig(it) for it in items}
    changed = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    _server = items
    if not _rebuild(items) and not changed:
        return []
    return changed or sorted(new)


def server_items():
    """마지막으로 합친 서버 항목 (복사본)"""
    return [dict(it) for it in _server]


def reload():
    """내장 표와 마지막 서버 항목으로 지금 표를 다시 채웁니다 (바뀌었으면 True)."""
    return _rebuild(_server)


def generation():
    """표를 바꿔 끼운 횟수 (그림 캐시·화면이 다시 읽을 때를 알려고 봄)"""
    return _generation


# ---------- 읽기 ----------
def items(kind):
    """지금 쓰는 표 (core/balance 의 그 목록 객체)"""
    return _tables(kind)[0]


def get(kind, id):
    """지금 표의 항목 (kind, id) 또는 None. 작물도 id(그림 이름)로 찾습니다 (작물 이름으로는 CROP_BY_NAME)."""
    if kind not in KINDS:
        return None
    if kind == "crop":
        return next((c for c in CROPS if c.get("id") == id), None)
    return _tables(kind)[1].get(id)


def known(kind, id):
    return get(kind, id) is not None


def sellable(kind, id):
    """상점에서 팔 수 있는지 (표에 있고 숨기지 않음). 작물은 이름으로 봄. 테두리는 팔지 않음"""
    if kind in UNSOLD:
        return False
    e = CROP_BY_NAME.get(id) if kind == "crop" else get(kind, id)
    return e is not None and not e.get("hidden")


def listed(kind, owned, entries=None):
    """목록에 보일 항목 (지금 표 순서): 숨기지 않은 것 + 숨겼어도 이미 가진 것.
    owned: 가진 것들 (스킨·효과·글꼴은 id, 작물은 이름). entries: 생략하면 지금 표"""
    owned = set(owned or ())
    key = "name" if kind == "crop" else "id"
    return [e for e in (items(kind) if entries is None else entries) if not e.get("hidden") or e[key] in owned]


def file_of(kind, id, slot):
    """그 항목의 그림·글꼴 파일 절대 경로 (있을 때만), 없으면 None. 그림을 불러오는 쪽은 모두 이것을 씁니다."""
    e = get(kind, id)
    path = (e.get("files") or {}).get(slot) if e is not None else None
    return path if path and os.path.isfile(path) else None


def crop_file(crop_name, stage):
    """작물(이름)의 단계(0~3) 그림 파일 경로. 새싹(1)은 공용 그림. 모르는 작물이거나 파일이 없으면 None"""
    c = CROP_BY_NAME.get(crop_name)
    if c is None or not 0 <= stage < len(STAGE_SLOTS):
        return None
    slot = STAGE_SLOTS[stage]
    if slot is None:
        return _first_existing([resource_path(os.path.join(IMG_DIR, SPROUT + ".png"))])
    path = (c.get("files") or {}).get(slot)
    return path if path and os.path.isfile(path) else None


_rebuild([])                                # 처음부터 표 항목에 id·hidden·files 를 붙여 둠
