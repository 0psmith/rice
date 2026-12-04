"""쌀먹 - 스킨·글꼴·효과의 보유 상태와 견본 (화면 없이 계산만). 상점(view/shop.py)과 설정 창이 같이 씁니다.
farm 은 core/farm.py 의 농장 데이터이고, 읽기만 합니다."""
from ssalmeok.core.balance.cosmetics import EFFECT_BY_ID, FONT_BY_ID, SKIN_BY_ID
from ssalmeok.core.content import sellable

PREVIEW_KINDS = ("skin", "font", "effect")       # 상점에서 미리보기할 수 있는 종류


def skin_state(farm, sid):
    """'locked'(안 삼) / 'using'(사용 중) / 'owned'(산 것, 적용 가능)"""
    if sid not in farm["skins"]:
        return "locked"
    return "using" if sid == farm["skin"] else "owned"


def font_state(farm, font):
    """'missing'(글꼴 파일이 없음, 산 것이어도 못 씀) / 'locked' / 'using' / 'owned'. font 는 FONTS 항목."""
    if not font["ok"]:
        return "missing"
    if font["id"] not in farm["fonts"]:
        return "locked"
    return "using" if font["id"] == farm["font"] else "owned"


def effect_owned(farm, eid):
    return eid in farm.get("effects", [])


def skin_swatch(skin):
    """스킨 색 견본 4칸: 바탕, 받침, 강조, 글자"""
    c = skin["colors"]
    return [c["BG"], c["PANEL"], c["HOT"], c["TEXT"]]


def can_preview(farm, act, arg):
    """상점 미리보기를 할 수 있는지: 아직 안 산 스킨·글꼴(파일이 있는 것)·효과 중 파는 것(숨기지 않음)만"""
    if act not in PREVIEW_KINDS or not sellable(act, arg):
        return False
    if act == "skin":
        return arg not in farm["skins"]
    if act == "font":
        return FONT_BY_ID[arg]["ok"] and arg not in farm["fonts"]
    return not effect_owned(farm, arg)


def preview_names(preview):
    """미리보기 알림 줄에 보일 이름들 (스킨, 글꼴, 효과 순). preview: {"skin": id 또는 None, "font": ..., "effect": ...}"""
    tables = {"skin": SKIN_BY_ID, "font": FONT_BY_ID, "effect": EFFECT_BY_ID}
    return [tables[k][preview[k]]["name"] for k in PREVIEW_KINDS if preview.get(k) in tables[k]]
