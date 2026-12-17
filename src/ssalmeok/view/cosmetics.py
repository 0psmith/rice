"""쌀먹 - 스킨·글꼴·효과의 보유 상태와 견본 (화면 없이 계산만). 상점(view/shop.py)과 설정 창이 같이 씁니다.
farm 은 core/farm.py 의 농장 데이터이고, 읽기만 합니다.
기간제 스킨·효과(농장 'rent', 이슈 #159)는 now(서버 시각 추정값 epoch 초, 화면은 Game.wall())를 줄 때만 기간 중인 것을 가진 것으로 봅니다.
now 를 주지 않으면 영구로 가진 것만 봅니다 (보유 통계처럼)."""
import math

from ssalmeok.core.balance.cosmetics import DEFAULT_FONT, DEFAULT_SKIN, EFFECT_BY_ID, FONT_BY_ID, RENT_DAYS, SKIN_BY_ID
from ssalmeok.core.content import listed, sellable
from ssalmeok.core.farm import look_skin, owned_looks

PREVIEW_KINDS = ("skin", "font", "effect")       # 상점에서 미리보기할 수 있는 종류
OWNED_EMPTY = "아직 가진 게 없어요 · 상점에서 살 수 있어요"   # 설정 창·마이페이지 효과 탭 목록에 가진 것이 하나도 없을 때 보이는 안내 한 줄
RENT_TAG = "기간제"                               # 기간제 줄 설명 앞에 붙는 글


def skin_state(farm, sid, now=None):
    """'locked'(안 삼) / 'using'(사용 중) / 'owned'(산 것, 적용 가능). now 를 주면 기간 중인 기간제도 가진 것으로 봅니다.
    사용 중은 화면에 입힌 스킨(look_skin: 기간제가 끝났으면 기본 스킨)입니다."""
    if sid not in owned_looks(farm, "skin", now):
        return "locked"
    return "using" if sid == look_skin(farm, now) else "owned"


def font_state(farm, font):
    """'missing'(글꼴 파일이 없음, 산 것이어도 못 씀) / 'locked' / 'using' / 'owned'. font 는 FONTS 항목."""
    if not font["ok"]:
        return "missing"
    if font["id"] not in farm["fonts"]:
        return "locked"
    return "using" if font["id"] == farm["font"] else "owned"


def effect_owned(farm, eid, now=None):
    """효과를 가졌는지 (now 를 주면 기간 중인 기간제도)"""
    return eid in owned_looks(farm, "effect", now)


def owned_skins(farm, has_art=None, with_art=None, now=None):
    """설정 창에 보일 스킨: 가진 것만(현재 표 순서). 기본 스킨은 늘 가진 것으로 봅니다. now 를 주면 기간 중인 기간제도.
    has_art(스킨 id)와 with_art 를 주면 배경 그림이 있는 스킨(True) / 없는 스킨(False)만 고릅니다."""
    have = set(owned_looks(farm, "skin", now)) | {DEFAULT_SKIN}
    return [s for s in listed("skin", have)
            if s["id"] in have and (with_art is None or bool(has_art(s["id"])) == with_art)]


def owned_effects(farm, now=None):
    """설정 창에 보일 효과: 가진 것만(현재 표 순서). now 를 주면 기간 중인 기간제도."""
    have = owned_looks(farm, "effect", now)
    return [e for e in listed("effect", have) if e["id"] in have]


def owned_fonts(farm):
    """설정 창에 보일 글꼴: 가진 것만(현재 표 순서). 기본 글꼴은 늘 가진 것으로 봅니다.
    산 글꼴인데 파일이 없으면(font_state 'missing') 그래도 목록에 남겨 안내합니다."""
    have = set(farm["fonts"]) | {DEFAULT_FONT}
    return [f for f in listed("font", have) if f["id"] in have]


def skin_swatch(skin):
    """스킨 색 견본 4칸: 바탕, 받침, 강조, 글자"""
    c = skin["colors"]
    return [c["BG"], c["PANEL"], c["HOT"], c["TEXT"]]


def can_preview(farm, act, arg, now=None):
    """상점 미리보기를 할 수 있는지: 아직 안 산 스킨·글꼴(파일이 있는 것)·효과 중 파는 것(숨기지 않음)만.
    now 를 주면 기간 중인 기간제는 이미 가진 것으로 봅니다."""
    if act not in PREVIEW_KINDS or not sellable(act, arg):
        return False
    if act == "skin":
        return arg not in owned_looks(farm, "skin", now)
    if act == "font":
        return FONT_BY_ID[arg]["ok"] and arg not in farm["fonts"]
    return not effect_owned(farm, arg, now)


def preview_names(preview):
    """미리보기 알림 줄에 보일 이름들 (스킨, 글꼴, 효과 순). preview: {"skin": id 또는 None, "font": ..., "effect": ...}"""
    tables = {"skin": SKIN_BY_ID, "font": FONT_BY_ID, "effect": EFFECT_BY_ID}
    return [tables[k][preview[k]]["name"] for k in PREVIEW_KINDS if preview.get(k) in tables[k]]


def preview_note(preview, left):
    """상점 미리보기 알림 줄의 글 (left: 남은 초). 미리보기 중이 아니면 빈 글"""
    names = preview_names(preview)
    return f"미리보기 중 ({left}초): " + " · ".join(names) if names else ""


# ---------- 기간제 글자 (이슈 #159) ----------
def rent_left_text(secs):
    """남은 기간 글: 하루 이상이면 'N일 남음', 한 시간 이상이면 'N시간 남음', 아니면 'N분 남음' (모두 올림. 끝났으면 '기간 끝남')"""
    if secs <= 0:
        return "기간 끝남"
    for unit, name in ((86400, "일"), (3600, "시간")):
        if secs >= unit:
            return f"{math.ceil(secs / unit)}{name} 남음"
    return f"{max(1, math.ceil(secs / 60))}분 남음"


def rent_desc(secs, extra=""):
    """기간제 줄 설명: '기간제 · 3일 남음' (extra 가 있으면 ' · ' 로 이어 붙임)"""
    return " · ".join(t for t in (RENT_TAG, rent_left_text(secs), extra) if t)


def rent_tag(rent_price):
    """상점 줄 가격 위의 작은 글: '기간제 7일 10,000코인' (아래 가격은 영구 값)"""
    return f"{RENT_TAG} {RENT_DAYS}일 {rent_price:,}코인"


def rent_choice(name, price, rent_price, left, coins):
    """[구매]를 눌렀을 때 고르기 상자 글자: (제목, 설명, [(버튼 글자, 값 'rent'/'perm'/None, 모양, 누를 수 있는지)]).
    left: 지금 기간제로 남은 초 (0 이면 기간제가 아님). coins: 가진 코인 (모자란 쪽 버튼은 막음)."""
    if left > 0:
        text = (f"지금 기간제로 쓰고 있어요 ({rent_left_text(left)}). 기간제로 또 사면 남은 기간에 {RENT_DAYS}일이 더해지고, "
                f"영구로 사면 계속 가져요.")
        rent_label = f"{RENT_DAYS}일 연장 · {rent_price:,}코인"
    else:
        text = f"기간제는 {RENT_DAYS}일 동안 쓸 수 있고, 영구로 사면 계속 가져요."
        rent_label = f"기간제 {RENT_DAYS}일 · {rent_price:,}코인"
    return (f"{name} 사기", text,
            [("취소", None, "ghost", True),
             (rent_label, "rent", "buy", coins >= rent_price),
             (f"영구 · {price:,}코인", "perm", "buy", coins >= price)])


def rent_end_note(names):
    """기간제가 끝났을 때 말풍선 한 줄: '벚꽃 분홍 기간이 끝났어요' (여럿이면 ', ' 로 이어서)"""
    return f"{', '.join(names)} 기간이 끝났어요" if names else ""
