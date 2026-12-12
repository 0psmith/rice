"""쌀먹 - 바구니 창 글자 계산 (화면 없이 계산만, 이슈 #31, docs/plans/2026-12-06-바구니.md).
game 은 core.game.Game 이고 읽기만 합니다. 창(ui/windows/basket.py)과 작물 카드·미니 화면 말풍선이 같이 씁니다.
목록 규칙 (주인 결정 D6·D7):
- 지금 작물 표(내장 + 서버 콘텐츠) 순서로 모두 보입니다. 아직 사지 않은 작물은 흐리게 '잠김'입니다.
- 판매는 창 머리의 [판매] 하나로 담긴 작물을 모두 팝니다 (작물별 판매 없음, 이슈 #166). 담긴 것이 없으면 눌리지 않습니다.
- 숨긴 작물은 가지고 있거나 바구니에 남아 있을 때만 보입니다.
- 표에 없는 작물(서버 콘텐츠를 아직 못 받음 등)은 바구니에 남아 있을 때만 맨 아래에 이름만 보이고, 값이 적혀 있어 팔 수 있습니다.
- 줄 위의 'Lv5  915코인' 은 지금 작물 레벨과 지금 수확하면 담기는 값(카드와 같음), '판매 시' 는 담긴 값의 합입니다.
밭 고르기 (이슈 #217): 가진 작물 줄마다 체크 칸이 있고, 목록 맨 위 '밭' 구역에 고른 작물(밭 순서, field_rows)이, 그 아래에 위 순서의
전체 목록이 옵니다. 머리 글은 '수확할 작물을 골라주세요 (n/6)' (field_head). 밭이 가득 차면 고르지 않은 칸은, 밭에 하나만 남으면
그 칸은 누를 수 없습니다 (check_state)."""
from ssalmeok.core.balance.basket import BASKET_EMPTY, BASKET_FULL, BASKET_STAGES
from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME
from ssalmeok.core.farm import FIELD_MAX

FULL_NOTE = "바구니가 꽉 찼어요. 바구니에서 팔아 주세요"       # 꽉 찼을 때 수확하면 잠깐 보이는 안내·카드 말풍선
EMPTY_DETAIL = "담긴 작물이 없어요"
FULL_HEAD = "바구니가 꽉 찼어요. 팔아야 다시 수확할 수 있어요"     # 바구니 창 머리 안내 (꽉 참)
SELL_HINT = "[판매]를 누르면 담긴 작물을 모두 팔아요"              # 담긴 것이 있을 때
EMPTY_HEAD = "바구니가 비어 있어요. 작물을 수확하면 여기에 담겨요"  # 비었을 때


def basket_header(game):
    """머리의 저장량 글자: '30/100' (담긴 수 / 칸)"""
    return f"{game.basket_used():,}/{game.basket_cap():,}"


def basket_stage(used, cap):
    """바구니 그림 단계 (D8): 담긴 수 / 칸이 50% 미만 'empty', 50% 이상 'half', 꽉 차면 'full'"""
    if cap <= 0 or used >= cap:
        return BASKET_FULL
    ratio = used / cap
    for lo, name in BASKET_STAGES:
        if ratio >= lo:
            return name
    return BASKET_EMPTY


def basket_image(stage):
    """단계의 그림 이름 (resources/images/<이름>.png)"""
    return f"sack_{stage}_64px"


def level_text(n):
    """레벨별 개수 {"5": 1, "4": 4} -> 'Lv5 1개, Lv4 4개 소지중' (높은 레벨부터). 비었으면 EMPTY_DETAIL"""
    parts = [f"Lv{lv} {k:,}개" for lv, k in sorted(n.items(), key=lambda kv: -int(kv[0])) if k > 0]
    return ", ".join(parts) + " 소지중" if parts else EMPTY_DETAIL


def _row(name, crop, top, entry, owned, locked, unknown, field=None):
    n = entry["n"] if entry else {}
    count = sum(n.values())
    coins = entry["coins"] if entry else 0
    return {"name": name, "crop": crop, "top": top, "sell": f"판매 시 {coins:,}", "detail": level_text(n),
            "count": count, "coins": coins, "can_sell": count > 0, "owned": owned, "locked": locked, "unknown": unknown,
            "field": field}


FIELD_HEAD = "수확할 작물을 골라주세요"
FIELD_FULL_TIP = f"밭이 가득 찼어요 ({FIELD_MAX}칸). 먼저 다른 작물을 빼 주세요"
FIELD_LAST_TIP = "밭에는 작물이 하나는 있어야 해요"
FIELD_ON_TIP = "밭에서 빼면 자라지 않아요 (레벨·자라던 정도·바구니는 그대로)"
FIELD_OFF_TIP = "밭에 심으면 타자를 칠 때 자라요"
FIELD_EMPTY = "밭에 심은 작물이 없어요"


def field_head(game):
    """밭 고르기 머리 글: '수확할 작물을 골라주세요 (2/6)'"""
    return f"{FIELD_HEAD} ({len(game.farm['field'])}/{FIELD_MAX})"


def check_state(game, name):
    """작물 줄 체크 칸의 (켜짐, 누를 수 있음, 말풍선). 가지지 않았거나 표에 없는 작물은 None (체크 칸 없음)."""
    if game.crop_state(name) is None:
        return None
    field = game.farm["field"]
    if name in field:
        if len(field) <= 1:
            return True, False, FIELD_LAST_TIP
        return True, True, FIELD_ON_TIP
    if len(field) >= FIELD_MAX:
        return False, False, FIELD_FULL_TIP
    return False, True, FIELD_OFF_TIP


def basket_rows(game):
    """바구니 창의 줄 목록. 줄마다 name(작물 이름 = 판매 열쇠), crop(그림을 찾을 작물 이름, 표에 없으면 None),
    top(위 줄 글자), sell('판매 시 1,430'), detail(펼친 글자), count(담긴 수), coins(판매 값), can_sell(담긴 것이 있음),
    owned(가진 작물), locked(표에 있지만 아직 사지 않음: 흐리게), unknown(표에 없는 작물)."""
    farm = game.farm
    inside = farm["basket"]["crops"]
    owned = {st.get("id") for st in farm["crops"]}
    field = set(farm["field"])
    rows = []
    for c in CROPS:
        name = c["name"]
        entry = inside.get(name)
        if c.get("hidden") and name not in owned and not entry:
            continue
        st = game.crop_state(name)
        if st is not None:
            top = f"{name}  Lv{st['level']}  {game.harvest_coins(st):,}코인"
        else:
            top = f"{name}  -  잠김"
        rows.append(_row(name, name, top, entry, st is not None, st is None, False,
                         (name in field) if st is not None else None))
    for name, entry in inside.items():
        if name not in CROP_BY_NAME:
            rows.append(_row(name, None, name, entry, name in owned, False, True))
    return rows


def field_rows(game, rows=None):
    """목록 맨 위 '밭' 구역의 줄: 밭(농장 'field') 순서로, basket_rows 의 줄 중 밭에 있는 것 (rows 를 주면 그 줄에서 고름)"""
    by = {r["name"]: r for r in (rows if rows is not None else basket_rows(game)) if r["field"]}
    return [by[n] for n in game.farm["field"] if n in by]


def rows_sig(rows):
    """줄 구성의 '모양' (같으면 줄을 다시 만들지 않고 글자만 고침): 작물 이름·잠김·표에 없음·밭에 있는지
    (밭 순서는 창이 따로 봄)"""
    return tuple((r["name"], r["locked"], r["unknown"], r["field"]) for r in rows)


def _object_particle(name):
    """목적격 조사: 받침이 있으면 '을', 없으면 '를' (한글이 아니면 '을(를)')"""
    last = name[-1:] or " "
    if "가" <= last <= "힣":
        return "을" if (ord(last) - 0xAC00) % 28 else "를"
    return "을(를)"


def sold_text(name, coins):
    """판 뒤 머리에 보일 글: '딸기를 팔아 5,989코인을 받았어요'"""
    return f"{name}{_object_particle(name)} 팔아 {coins:,}코인을 받았어요"


def sold_all_text(coins):
    """[판매](모두 팔기) 뒤 머리에 보일 글: '모두 팔아 6,289코인을 받았어요' (웹 [모두 팔기]와 같은 글)"""
    return f"모두 팔아 {coins:,}코인을 받았어요"


def head_note(used, cap, sold=""):
    """바구니 창 머리 안내 한 줄: 꽉 참 > 마지막으로 판 글 > 팔기 안내 / 비어 있음"""
    if is_full(used, cap):
        return FULL_HEAD
    return sold or (SELL_HINT if used > 0 else EMPTY_HEAD)


def sell_all_tip(used, value):
    """머리 [판매] 버튼 말풍선: 담긴 수와 다 팔면 받는 코인. 비었으면 안내"""
    if used <= 0:
        return "바구니에 담긴 것이 없어요"
    return f"담긴 작물 {used:,}개를 모두 팔아요 ({value:,}코인)"


def harvest_tip(coins, full):
    """작물 카드의 수확 버튼·코인 줄 말풍선 (coins: 지금 수확하면 담기는 값). 꽉 찼으면 안내"""
    if full:
        return FULL_NOTE
    return f"수확하면 바구니에 1개 ({int(coins):,}코인)"


# ----- 기본·미니 화면의 바구니 알림 (이슈 #56): 담길 때 카드에서 '+N 🧺', 상단 바 '36/100', 꽉 차면 강조와 카드 덧칠 -----
BASKET_ICON = "🧺"
CARD_FULL_TEXT = "바구니 가득"     # 꽉 차서 멈춘(다 자랐지만 담지 못한) 작물 카드에 겹치는 글자


def is_full(used, cap):
    """바구니가 꽉 찼는지 (칸이 0 이하이거나 담긴 수가 칸 이상). basket_stage 가 'full' 인 것과 같음"""
    return cap <= 0 or used >= cap


def badge_text(used, cap, icon=False):
    """상단 바 바구니 표시 글자: '36/100'. icon 이 참이면(바구니 그림이 없을 때) 앞에 '🧺 '"""
    text = f"{used:,}/{cap:,}"
    return f"{BASKET_ICON} {text}" if icon else text


def badge_tip(used, cap):
    """상단 바·미니 바구니 표시의 말풍선 (누르면 바구니 창)"""
    if is_full(used, cap):
        return f"바구니가 꽉 찼어요 ({used:,}/{cap:,})\n팔아야 다시 수확해요 · 누르면 바구니 창"
    return f"바구니 {used:,}/{cap:,}칸\n누르면 바구니 창"


def pop_text(n, icon=True):
    """카드에서 떠오르는 글자: 한 번에 담긴 수 n -> '+1 🧺', '+1,200 🧺'. icon 이 거짓이면(바구니 그림을 옆에 그릴 때) '+1'"""
    text = f"+{int(n):,}"
    return f"{text} {BASKET_ICON}" if icon else text


def stored_delta(seen, counts):
    """작물마다 새로 담긴 수. seen: 지난번에 본 {작물 이름: 담은 개수}(Game.basket_count) 또는 None(처음 봄),
    counts: 지금 값. 처음 보는 것이면(seen None) 알리지 않으므로 빈 dict. 줄어든 것은 알리지 않음."""
    if seen is None:
        return {}
    out = {}
    for name, n in counts.items():
        d = n - seen.get(name, 0)
        if d > 0:
            out[name] = d
    return out


def card_blocked(st, full):
    """작물 카드에 '바구니 가득' 을 겹칠지: 바구니가 꽉 찼고 이 작물이 다 자란 채 멈춤"""
    return bool(full) and st["stage"] >= 3
