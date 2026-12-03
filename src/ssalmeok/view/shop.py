"""쌀먹 Qt - 상점 줄 목록 계산 (화면 없이 계산만). Tk 버전 TA.py 의 shop_entries / shop_sig 와 같은 결과입니다.
game 은 game.Game 이고, 읽기만 합니다."""
from ssalmeok.core.balance.boosts import BOOSTS
from ssalmeok.core.balance.cosmetics import EFFECTS, FONTS, SKINS
from ssalmeok.core.balance.crops import CROPS
from ssalmeok.core.balance.levels import level_of

SHOP_TAB_HEADERS = ["신규 작물", "작물 레벨업", "기능", "색상", "배경", "글꼴"]   # 탭마다 shop_entries 의 구역 제목 (ui.theme.consts.SHOP_TABS와 같은 순서)


def shop_entries(game, has_art=None):
    """상점에 보여 줄 줄 목록. ('header', 제목) / ('sub', 제목) / ('row', {...}).
    row 안: name, desc, act, arg, note(있으면 버튼 대신 표시), btn(가격 없이 누르는 버튼 이름), swatch(색 견본), crop, sample(글꼴 견본)"""
    from ssalmeok.core.balance.crops import CROP_BY_NAME
    if has_art is None:                        # 스킨에 배경 그림이 있으면 배경 구역, 없으면 색상 구역
        try:
            # TODO(4단계): view 가 ui 를 import 하는 층 위반. has_art 를 부르는 쪽(ui)이 넘기게 바꿔서 없앰
            from ssalmeok.ui.theme.skinart import ART
            has_art = ART.has_art
        except Exception:                      # 화면 없이 계산만 할 때(테스트)는 그림 없음으로 봄
            has_art = lambda sid: False
    farm = game.farm
    lv = level_of(game.exp)
    out = []

    def row(name, desc, act, arg=None, note="", btn="", swatch=None, crop=None, sample=None):
        out.append(("row", {"name": name, "desc": desc, "act": act, "arg": arg,
                            "note": note, "btn": btn, "swatch": swatch, "crop": crop,
                            "sample": sample}))

    new_crops = [c for c in CROPS if game.crop_state(c["name"]) is None]
    if new_crops:
        out.append(("header", "신규 작물"))
        for c in new_crops:
            note = f"Lv. {c['unlock']}에 열려요" if lv < c["unlock"] else ""
            row(c["name"],
                f"수확 {c['levels'][0][0]:,}코인 · 타자 {sum(c['steps']):,}번이면 다 자라요",
                "crop", c["name"], note, crop=c["name"])
    out.append(("header", "작물 레벨업"))
    for st in farm["crops"]:
        levels = CROP_BY_NAME[st["id"]]["levels"]
        cur = levels[st["level"] - 1][0]
        if st["level"] >= len(levels):
            row(st["id"], f"작물 Lv. {st['level']} · 수확 {cur:,}코인", "level", st["id"], "최고 레벨",
                crop=st["id"])
        else:
            nxt = levels[st["level"]][0]
            row(st["id"],
                f"작물 Lv. {st['level']} → Lv. {st['level'] + 1} · 수확 {cur:,} → {nxt:,}코인",
                "level", st["id"], crop=st["id"])
    out.append(("header", "기능"))
    row("자동 수확", "다 자란 작물을 알아서 수확해요 (모든 작물)", "auto", None,
        "구매 완료" if farm["auto"] else "")
    for b in BOOSTS:
        note = ""
        if game.boost_active():
            note = "사용 중" if game.boost["id"] == b["id"] else "다른 부스트 사용 중"
        row(b["name"],
            f"{b['secs'] // 60}분 동안 작물이 {b['mult']}배 빨리 자라요",
            "boost", b["id"], note)

    def skin_rows(with_art):
        for s in SKINS:
            if bool(has_art(s["id"])) != with_art:
                continue
            c = s["colors"]
            swatch = [c["BG"], c["PANEL"], c["HOT"], c["TEXT"]]
            if s["id"] not in farm["skins"]:
                row(s["name"], "화면 전체 색이 바뀌어요", "skin", s["id"], swatch=swatch)
            elif s["id"] == farm["skin"]:
                row(s["name"], "지금 쓰고 있어요", "equip", s["id"], "사용 중", swatch=swatch)
            else:
                row(s["name"], "산 스킨이에요", "equip", s["id"], btn="적용", swatch=swatch)

    out.append(("header", "색상"))
    skin_rows(False)
    out.append(("header", "배경"))
    out.append(("sub", "배경 스킨"))
    skin_rows(True)
    out.append(("sub", "효과"))                     # Qt 버전 전용
    for e in EFFECTS:
        if e["id"] not in farm.get("effects", []):
            row(e["name"], "화면 위에 움직이는 효과가 겹쳐요 (기본·미니 화면 모두)", "effect", e["id"])
        else:
            row(e["name"], "설정의 배경 탭에서 켜고 끌 수 있어요", "effect_have", e["id"], "구매 완료")
    out.append(("header", "글꼴"))
    for f in FONTS:
        if not f["ok"]:
            row(f["name"], "글꼴 파일(fonts 폴더)을 찾지 못했어요", "font_missing", f["id"],
                "사용 불가", sample=f["id"])
        elif f["id"] not in farm["fonts"]:
            row(f["name"], "화면 전체 글꼴이 바뀌어요", "font", f["id"], sample=f["id"])
        elif f["id"] == farm["font"]:
            row(f["name"], "지금 쓰고 있어요", "equip_font", f["id"], "사용 중", sample=f["id"])
        else:
            row(f["name"], "산 글꼴이에요", "equip_font", f["id"], btn="적용", sample=f["id"])
    return out


def tab_items(game, tab, has_art=None):
    """선택한 탭(번호)에 보일 항목: ('sub', 제목) / ('row', {...}). 줄마다 price(없으면 None)를 채워 줍니다."""
    cur, want, items = None, SHOP_TAB_HEADERS[tab], []
    for entry in shop_entries(game, has_art):
        if entry[0] == "header":
            cur = entry[1]
            continue
        if cur != want:
            continue
        if entry[0] == "row":
            r = dict(entry[1])
            r["price"] = game.price_for(r["act"], r["arg"])
            items.append(("row", r))
        else:
            items.append(entry)
    return items


def tab_sig(game, tab, pv_skin, pv_font, pv_effect=None, has_art=None):
    """줄의 '모양'을 나타내는 값. 같으면 줄을 다시 만들 필요가 없습니다 (코인이 모자란 숫자는 제외).
    코인으로 살 수 있는지(구매 버튼 / 부족 표시)는 모양에 들어갑니다."""
    coins = game.farm["coins"]
    rows = []
    for kind, r in tab_items(game, tab, has_art):
        if kind == "sub":
            rows.append(r)
            continue
        price = r["price"]
        rows.append((r["name"], r["desc"], r["note"], r["btn"], r["act"], r["arg"], price,
                     None if price is None else coins >= price))
    return (tab, pv_skin, pv_font, pv_effect, tuple(rows))
