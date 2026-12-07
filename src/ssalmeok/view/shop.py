"""쌀먹 - 상점 줄 목록 계산 (화면 없이 계산만). Tk 버전 TA.py 의 shop_entries / shop_sig 와 같은 결과입니다.
game 은 core.game.Game 이고, 읽기만 합니다. 스킨에 배경 그림이 있는지(has_art)는 그림 파일을 아는 화면 쪽이 넘겨 줍니다.
작물·스킨·효과·글꼴은 지금 표(내장 + 서버 콘텐츠, core/content.py)를 씁니다. 숨긴 것은 이미 가진 것만 보입니다(새로 팔지 않음)."""
from ssalmeok.core.balance.basket import BASKET_MAX, BASKET_STEP
from ssalmeok.core.balance.boosts import BOOSTS, LEVEL_BOOSTS
from ssalmeok.core.balance.gacha import SLOT_MAX, WALK_SLOT_MAX
from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME
from ssalmeok.core.content import listed
from ssalmeok.core.balance.levels import level_of
from ssalmeok.view.cosmetics import effect_owned, font_state, rent_desc, rent_tag, skin_state, skin_swatch

# 탭마다 보여 줄 구역 id (ui.theme.consts.SHOP_TABS 와 같은 순서: 배경 탭은 스킨만, 효과는 따로 효과 탭). 구역 제목 글자를 고쳐도 탭 연결은 그대로
SHOP_TAB_SECTIONS = ["crop_new", "crop_level", "feature", "color", "background", "effect", "font"]

# 줄의 act -> 산 뒤에도 같은 줄을 찾는 열쇠의 종류 (사면 act 가 skin -> equip 처럼 바뀌어도 같은 줄)
ITEM_OF_ACT = {"crop": "crop", "level": "level", "auto": "auto", "basket": "basket", "boost": "boost", "lboost": "lboost",
               "slot": "slot", "walk_slot": "walk_slot",
               "skin": "skin", "equip": "skin", "font": "font", "equip_font": "font", "font_missing": "font",
               "effect": "effect", "effect_have": "effect"}


def item_key(act, arg):
    """줄을 가리키는 열쇠 (산 줄을 반짝이게 찾을 때). 사기 전과 산 뒤의 줄이 같은 열쇠를 가집니다."""
    return (ITEM_OF_ACT.get(act, act), arg)


def shop_entries(game, has_art):
    """상점에 보여 줄 줄 목록. ('header', 구역 id, 제목) / ('sub', 제목) / ('row', {...}).
    row 안: name, desc, act, arg, note(있으면 버튼 대신 표시), btn(가격 없이 누르는 버튼 이름), swatch(색 견본), crop, sample(글꼴 견본),
    cur(값을 치르는 재화 'coin' / 'gem'), tag(살 수 있을 때 가격 위에 붙는 작은 글자, 예: 사용 중 (사면 5분 추가)),
    rent(기간제 값 또는 None: 스킨·효과 줄만. 있으면 [구매]가 기간제/영구 고르기 상자를 띄우고 price 는 영구 값, 이슈 #159)
    has_art(스킨 id): 그 스킨에 배경 그림이 있는지 (있으면 배경 구역, 없으면 색상 구역)"""
    farm = game.farm
    lv = level_of(game.exp)
    out = []

    def row(name, desc, act, arg=None, note="", btn="", swatch=None, crop=None, sample=None, cur="coin", tag="", rent=None):
        out.append(("row", {"name": name, "desc": desc, "act": act, "arg": arg,
                            "note": note, "btn": btn, "swatch": swatch, "crop": crop,
                            "sample": sample, "cur": cur, "tag": tag, "rent": rent}))

    new_crops = [c for c in CROPS if not c.get("hidden") and game.crop_state(c["name"]) is None]
    if new_crops:
        out.append(("header", "crop_new", "신규 작물"))
        for c in new_crops:
            note = f"Lv. {c['unlock']}에 열려요" if lv < c["unlock"] else ""
            row(c["name"],
                f"수확 {c['levels'][0][0]:,}코인 · 타자 {sum(c['steps']):,}번이면 다 자라요",
                "crop", c["name"], note, crop=c["name"])
    out.append(("header", "crop_level", "작물 레벨업"))
    for st in game.crops():
        levels = CROP_BY_NAME[st["id"]]["levels"]
        cur = game.base_coins(st)
        if st["level"] >= len(levels):
            row(st["id"], f"작물 Lv. {st['level']} · 수확 {cur:,}코인", "level", st["id"], "최고 레벨",
                crop=st["id"])
        else:
            nxt = levels[st["level"]][0]
            row(st["id"],
                f"작물 Lv. {st['level']} → Lv. {st['level'] + 1} · 수확 {cur:,} → {nxt:,}코인",
                "level", st["id"], crop=st["id"])
    out.append(("header", "feature", "기능"))
    out.append(("sub", "작물"))                      # 코인으로 삼
    row("자동 수확", "다 자란 작물을 알아서 바구니에 담아요 (모든 작물)", "auto", None,
        "구매 완료" if farm["auto"] else "")
    cap = game.basket_cap()                         # 바구니 확장 (#31): 코인으로 칸을 늘림, 시즌이 바뀌면 처음으로
    row("바구니 확장",
        (f"바구니를 확장합니다.({cap:,}칸→{cap + BASKET_STEP:,}칸)" if game.basket_price() is not None
         else f"최대({BASKET_MAX:,}칸)까지 늘렸어요"),
        "basket", None, "" if game.basket_price() is not None else "최대")
    for b in BOOSTS:
        note = ""
        if game.boost_active():
            note = "사용 중" if game.boost["id"] == b["id"] else "다른 부스트 사용 중"
        row(b["name"],
            f"{b['secs'] // 60}분 동안 작물이 {b['mult']}배 빨리 자라요",
            "boost", b["id"], note)
    out.append(("sub", "레벨 부스터"))               # 여기부터 보석으로 삼 (예전 뽑기 > 기능 탭)
    on_mult = game.lboost["mult"] if game.lboost_active() else 0
    for lb in LEVEL_BOOSTS:
        mins, sec = divmod(lb["secs"], 60)
        span = f"{mins}분" + (f" {sec}초" if sec else "")
        note, tag = "", ""
        if on_mult == lb["mult"]:
            tag = f"사용 중 (사면 {span} 추가)"
        elif on_mult:
            note = "다른 부스터 사용 중"
        row(lb["name"], f"{span} 동안 레벨이 {lb['mult']}배로 올라요", "lboost", lb["mult"], note,
            cur="gem", tag=tag)
    out.append(("sub", "동물 칸"))
    n, price = farm["animal_slots"], game.slot_price()
    row("화면 안 동물 칸 늘리기",
        (f"화면 안에 나올 동물 칸이 늘어요 ({n}칸 → {n + 1}칸, 최대 {SLOT_MAX}칸)"
         if price is not None else f"최대({SLOT_MAX}칸)까지 늘렸어요"),
        "slot", None, "" if price is not None else "최대", cur="gem")
    n, price = farm["walk_slots"], game.walk_slot_price()
    row("작업표시줄 동물 칸 늘리기",
        (f"작업표시줄 위를 걸어 다닐 동물 칸이 늘어요 ({n}칸 → {n + 1}칸, 최대 {WALK_SLOT_MAX}칸)"
         if price is not None else f"최대({WALK_SLOT_MAX}칸)까지 늘렸어요"),
        "walk_slot", None, "" if price is not None else "최대", cur="gem")

    now = game.wall()                               # 기간제(이슈 #159)는 서버 시각 추정값으로 기간 중인지 봄

    def rent_of(kind, iid):
        """(기간제 값 또는 None, 기간제로 남은 초: 영구로 가졌거나 기간 중이 아니면 0)"""
        rp = game.rent_price(kind, iid)
        return rp, game.rent_left(kind, iid) if game.rented(kind, iid) else 0

    def skin_rows(with_art):
        for s in listed("skin", game.owned_ids("skin")):
            if bool(has_art(s["id"])) != with_art:
                continue
            swatch = skin_swatch(s)
            state = skin_state(farm, s["id"], now)
            rp, left = rent_of("skin", s["id"])
            tag = rent_tag(rp) if rp else ""
            if left > 0:                            # 기간제로 기간 중: 또 사면 연장, 영구로 살 수도 있음
                using = state == "using"
                row(s["name"], rent_desc(left, "지금 쓰고 있어요" if using else ""), "skin", s["id"],
                    "사용 중" if using and game.price_for("skin", s["id"]) is None else "", swatch=swatch, tag=tag, rent=rp)
            elif state == "locked":
                desc = "화면 전체 색과 배경 그림이 바뀌어요" if with_art else "화면 전체 색이 바뀌어요"
                row(s["name"], desc, "skin", s["id"], swatch=swatch, tag=tag, rent=rp)
            elif state == "using":
                row(s["name"], "지금 쓰고 있어요", "equip", s["id"], "사용 중", swatch=swatch)
            else:
                row(s["name"], "산 스킨이에요", "equip", s["id"], btn="적용", swatch=swatch)

    out.append(("header", "color", "색상"))
    skin_rows(False)
    out.append(("header", "background", "배경"))     # 배경 스킨만 (효과는 아래 '효과' 탭)
    skin_rows(True)
    out.append(("header", "effect", "효과"))         # Qt 버전 전용
    for e in listed("effect", game.owned_ids("effect")):
        rp, left = rent_of("effect", e["id"])
        tag = rent_tag(rp) if rp else ""
        if effect_owned(farm, e["id"]):             # 영구로 가짐
            row(e["name"], "설정의 효과 탭에서 켜고 끌 수 있어요", "effect_have", e["id"], "구매 완료")
        elif left > 0:
            row(e["name"], rent_desc(left, "설정의 효과 탭에서 켜고 끌 수 있어요"), "effect", e["id"], tag=tag, rent=rp)
        else:
            row(e["name"], "화면 위에 움직이는 효과가 겹쳐요 (기본·미니 화면 모두)", "effect", e["id"], tag=tag, rent=rp)
    out.append(("header", "font", "글꼴"))
    for f in listed("font", farm["fonts"]):
        state = font_state(farm, f)
        if state == "missing":
            row(f["name"], "글꼴 파일(fonts 폴더)을 찾지 못했어요", "font_missing", f["id"],
                "사용 불가", sample=f["id"])
        elif state == "locked":
            row(f["name"], "화면 전체 글꼴이 바뀌어요", "font", f["id"], sample=f["id"])
        elif state == "using":
            row(f["name"], "지금 쓰고 있어요", "equip_font", f["id"], "사용 중", sample=f["id"])
        else:
            row(f["name"], "산 글꼴이에요", "equip_font", f["id"], btn="적용", sample=f["id"])
    return out


def row_price(game, act, arg):
    """줄의 값 (살 수 없으면 None). 보석 줄(lboost / slot / walk_slot, 줄의 cur 'gem')은 보석 수,
    나머지는 Game.price_for 의 코인. 보석 줄은 controller.buy_level_boost / buy_slot 으로 삽니다 (코인 buy 아님)."""
    if act == "lboost":
        return next((lb["gems"] for lb in LEVEL_BOOSTS if lb["mult"] == arg), None)
    if act == "slot":
        return game.slot_price()
    if act == "walk_slot":
        return game.walk_slot_price()
    return game.price_for(act, arg)


def tab_items(game, tab, has_art, preview=None):
    """선택한 탭(번호)에 보일 항목: ('sub', 제목) / ('row', {...}).
    줄마다 price(없으면 None, 단위는 줄의 cur), can_buy(그 재화가 충분한지, 가격이 없으면 None), key(item_key),
    previewing(지금 미리보기 중인 줄인지)를 채워 줍니다. preview: {"skin": id, "font": id, "effect": id} (없으면 미리보기 없음)"""
    preview = preview or {}
    have = {"coin": game.farm["coins"], "gem": game.gems}
    cur, want, items = None, SHOP_TAB_SECTIONS[tab], []
    for entry in shop_entries(game, has_art):
        if entry[0] == "header":
            cur = entry[1]
            continue
        if cur != want:
            continue
        if entry[0] == "row":
            r = dict(entry[1])
            r["price"] = row_price(game, r["act"], r["arg"])
            need = r["price"] if r["rent"] is None or r["price"] is None else min(r["price"], r["rent"])   # 기간제가 더 싸면 그것만 돼도 누름
            r["can_buy"] = None if r["price"] is None else have[r["cur"]] >= need
            r["key"] = item_key(r["act"], r["arg"])
            r["previewing"] = r["act"] in preview and preview[r["act"]] == r["arg"]
            items.append(("row", r))
        else:
            items.append(entry)
    return items


def tab_sig(game, tab, has_art, preview=None):
    """줄의 '모양'을 나타내는 값. 같으면 줄을 다시 만들 필요가 없습니다 (코인·보석이 모자란 숫자는 제외).
    코인·보석으로 살 수 있는지(구매 버튼 / 부족 표시)와 미리보기 중인지는 모양에 들어갑니다."""
    preview = preview or {}
    rows = []
    for kind, r in tab_items(game, tab, has_art, preview):
        if kind == "sub":
            rows.append(r)
            continue
        rows.append((r["name"], r["desc"], r["note"], r["tag"], r["btn"], r["act"], r["arg"], r["cur"], r["price"],
                     r["rent"], r["can_buy"], r["previewing"]))
    return (tab, tuple(sorted(preview.items())), tuple(rows))
