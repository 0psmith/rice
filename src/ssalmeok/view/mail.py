"""쌀먹 - 운영 우편 물건(items, 이슈 #69)의 화면 글자 (화면 없이 계산만). 우편함 줄(view/arcade.py)과 관리 창 '우편' 탭
(view/admin.py, ui/windows/admin.py)이 같이 씁니다. 이름은 지금 표(내장 + 서버 콘텐츠·펫)에서 찾고, 모르는 것은 id 그대로.
물건 모양은 {"kind", "id", "n"} (core/balance/arcade.py 의 MAIL_ITEM_KINDS), 받기 규칙은 core/game.py 의 Game.grant."""
from ssalmeok.core.animals import ANIMAL_BY_ID, ANIMALS
from ssalmeok.core.balance.arcade import MAIL_ITEM_KINDS, MAIL_ITEM_N_MAX, MAIL_ITEM_NO_ID, MAIL_ITEM_ONE
from ssalmeok.core.balance.basket import BASKET_STEP
from ssalmeok.core.balance.boosts import BOOST_BY_ID, BOOSTS, LEVEL_BOOSTS, RETIRED_LEVEL_BOOSTS
from ssalmeok.core.balance.cosmetics import (EFFECT_BY_ID, EFFECTS, FONT_BY_ID, FONTS, FRAME_BY_ID, FRAMES, SKIN_BY_ID,
                                             SKINS)
from ssalmeok.core.balance.crops import CROPS

# 종류 이름 (관리 창 고르기 칸 순서도 이 순서)
KIND_NAMES = {"animal": "동물", "skin": "스킨", "effect": "효과", "font": "글꼴", "crop": "작물", "level": "작물 레벨업",
              "boost": "작물 부스트", "lboost": "레벨 부스터", "auto": "자동 수확", "basket": "바구니 확장",
              "slot": "화면 안 동물 칸", "walk_slot": "작업표시줄 동물 칸", "frame": "테두리"}
KIND_ORDER = ["animal", "skin", "effect", "frame", "font", "crop", "level", "boost", "lboost", "auto", "basket", "slot",
              "walk_slot"]
assert sorted(KIND_ORDER) == sorted(MAIL_ITEM_KINDS)
# 관리 창에서 새로 고를 수 있는 종류: 없앤 레벨 부스터(이슈 #215)는 뺌. 이미 보낸 우편의 글자·받기 결과에만 남음
PICK_KINDS = [k for k in KIND_ORDER if k != "lboost"]

# 받지 못한 까닭 (Game.grant_block)
WHY = {"owned": "이미 가짐", "max": "최대", "busy": "다른 부스트 사용 중", "no_crop": "그 작물이 없음",
       "unknown": "이 앱에 없음", "retired": "받을 수 없음"}


def _n(v):
    return f"{v:,}"


def _crop(id):
    return next((c for c in CROPS if c.get("id") == id), None)


def item_name(kind, id):
    """물건 이름 (모르면 id 그대로). 이름이 없는 종류(자동 수확 등)는 ''"""
    if kind == "animal":
        a = ANIMAL_BY_ID.get(id)
    elif kind == "skin":
        a = SKIN_BY_ID.get(id)
    elif kind == "effect":
        a = EFFECT_BY_ID.get(id)
    elif kind == "font":
        a = FONT_BY_ID.get(id)
    elif kind == "frame":
        a = FRAME_BY_ID.get(id)
    elif kind in ("crop", "level"):
        a = _crop(id)
    elif kind == "boost":
        a = BOOST_BY_ID.get(id)
    elif kind == "lboost":
        a = next((lb for lb in LEVEL_BOOSTS + RETIRED_LEVEL_BOOSTS if str(lb["mult"]) == id), None)
    else:
        return ""
    return (a or {}).get("name") or id


def item_text(it, n=None):
    """물건 한 줄 글: '스킨: 벚꽃', '동물: 핫도그 ×2', '작물 레벨업: 쌀 +3', '바구니 확장 +200칸', '화면 안 동물 칸 +1',
    '작물 부스트: 30분 2배 ×2', '자동 수확'. n 을 주면 그 개수로 (받은 수)"""
    kind = it.get("kind")
    n = it.get("n", 1) if n is None else n
    label = KIND_NAMES.get(kind, kind or "")
    if kind == "auto":
        return label
    if kind == "basket":
        return f"{label} +{_n(n * BASKET_STEP)}칸"
    if kind in ("slot", "walk_slot"):
        return f"{label} +{_n(n)}"
    text = f"{label}: {item_name(kind, it.get('id'))}"
    if kind == "level":
        return f"{text} +{_n(n)}"
    return text + (f" ×{_n(n)}" if n > 1 and kind not in MAIL_ITEM_ONE else "")


def items_text(items, game=None):
    """우편함 줄에 보일 물건 글 ('스킨: 벚꽃 · 동물: 핫도그 ×2'). game 을 주면 지금 받을 수 없는 물건에 까닭을 붙임
    ('스킨: 벚꽃 (이미 가짐)', Game.grant_block 의 한 개째 기준)"""
    out = []
    for it in items or []:
        t = item_text(it)
        why = game.grant_block(it.get("kind"), it.get("id")) if game is not None else None
        out.append(f"{t} ({WHY.get(why, why)})" if why else t)
    return " · ".join(out)


def granted_text(results):
    """받은 결과(Game.grant) 글: 다 받은 줄은 그대로, 일부만이면 받은 수와 까닭, 못 받았으면 까닭
    ('바구니 확장 +300칸 (최대)', '스킨: 벚꽃 (이미 가짐)')"""
    out = []
    for r in results or []:
        if r.get("got") and not r.get("why"):
            out.append(item_text(r))
        elif r.get("got"):
            out.append(f"{item_text(r, r['got'])} ({WHY.get(r['why'], r['why'])})")
        else:
            out.append(f"{item_text(r)} ({WHY.get(r.get('why'), r.get('why'))})")
    return " · ".join(out)


def item_choices(kind):
    """관리 창 고르기 칸: 그 종류에서 고를 수 있는 [(id, 보일 이름)] (지금 표 순서, 숨긴 것은 '(숨김)'을 붙여 넣음).
    id 가 없는 종류는 [("", 종류 이름)]. 없앤 부스트는 넣지 않음"""
    if kind in MAIL_ITEM_NO_ID:
        return [("", KIND_NAMES[kind])]

    def named(rows, key="id"):
        return [(r[key], r["name"] + (" (숨김)" if r.get("hidden") else "")) for r in rows if r.get(key)]
    if kind == "animal":
        return named(ANIMALS)
    if kind == "skin":
        return named(SKINS)
    if kind == "effect":
        return named(EFFECTS)
    if kind == "font":
        return named(FONTS)
    if kind == "frame":
        return named(FRAMES)
    if kind in ("crop", "level"):
        return named(CROPS)
    if kind == "boost":
        return named(BOOSTS)
    return []


def has_count(kind):
    """개수 칸이 의미가 있는 종류인지 (스킨·효과·글꼴·테두리·작물·자동 수확은 한 번뿐)"""
    return kind in MAIL_ITEM_KINDS and kind not in MAIL_ITEM_ONE


def add_item(items, kind, id, n):
    """관리 창 물건 목록에 하나 더함 (같은 종류·id 가 있으면 개수를 더함, 한 번뿐인 종류는 1, 개수는 100까지). 새 목록"""
    n = 1 if not has_count(kind) else min(MAIL_ITEM_N_MAX, max(1, int(n)))
    out = [dict(it) for it in items or []]
    for it in out:
        if it["kind"] == kind and it["id"] == id:
            it["n"] = 1 if not has_count(kind) else min(MAIL_ITEM_N_MAX, it["n"] + n)
            return out
    out.append({"kind": kind, "id": id, "n": n})
    return out
