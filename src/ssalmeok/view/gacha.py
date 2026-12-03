"""쌀먹 Qt - 뽑기 창의 줄 목록 계산 (화면 없이 계산만). Tk 버전 TA.py 의 fill_gacha_features / toggle_animal 과 같은 규칙입니다."""
from ssalmeok.core.animals import ANIMALS
from ssalmeok.core.balance.boosts import LEVEL_BOOSTS
from ssalmeok.core.balance.gacha import SLOT_MAX, WALK_SLOT_MAX


def feature_rows(game):
    """기능 탭 줄 목록: 줄마다 {name, desc, price, act, arg, note, blocked}. act: 'lboost'(arg=배수) / 'slot' / 'walk_slot'"""
    out = []
    cur = game.lboost["mult"] if game.lboost_active() else 0
    for lb in LEVEL_BOOSTS:
        mins, sec = divmod(lb["secs"], 60)
        span = f"{mins}분" + (f" {sec}초" if sec else "")
        if cur == lb["mult"]:
            note, blocked = f"사용 중 (사면 {span} 추가)", ""
        elif cur:
            note, blocked = "", "다른 부스터 사용 중"
        else:
            note, blocked = "", ""
        out.append({"name": lb["name"], "desc": f"{span} 동안 레벨이 {lb['mult']}배로 올라요",
                    "price": lb["gems"], "act": "lboost", "arg": lb["mult"], "note": note, "blocked": blocked})
    farm = game.farm
    n = farm["animal_slots"]
    price = game.slot_price()
    out.append({"name": "화면 안 동물 칸 늘리기",
                "desc": (f"화면 안에 나올 동물 칸이 늘어요 ({n}칸 → {n + 1}칸, 최대 {SLOT_MAX}칸)"
                         if price is not None else f"최대({SLOT_MAX}칸)까지 늘렸어요"),
                "price": price, "act": "slot", "arg": None, "note": "" if price is not None else "최대", "blocked": ""})
    wn = farm["walk_slots"]
    wprice = game.walk_slot_price()
    out.append({"name": "작업표시줄 동물 칸 늘리기",
                "desc": (f"작업표시줄 위를 걸어 다닐 동물 칸이 늘어요 ({wn}칸 → {wn + 1}칸, 최대 {WALK_SLOT_MAX}칸)"
                         if wprice is not None else f"최대({WALK_SLOT_MAX}칸)까지 늘렸어요"),
                "price": wprice, "act": "walk_slot", "arg": None, "note": "" if wprice is not None else "최대", "blocked": ""})
    return out


def feature_sig(game):
    """기능 탭의 '모양' (보석 숫자만 바뀌면 같음: 살 수 있는지와 부스터 사용 중인지만 반영)"""
    gems = game.gems
    return (0, tuple(gems >= lb["gems"] for lb in LEVEL_BOOSTS), gems >= (game.slot_price() or 0),
            gems >= (game.walk_slot_price() or 0), game.lboost["mult"] if game.lboost_active() else 0)


def toggle_on(farm, walk, aid):
    """도감 칸을 눌렀을 때: 켜져 있으면 끄고, 꺼져 있으면 칸이 남았을 때만 켭니다. 화면에 보일 안내 글자를 돌려줍니다 ('' 이면 없음)."""
    on = farm["walk_on" if walk else "animal_on"]
    if aid in on:
        on.remove(aid)
        return ""
    if len(on) >= farm["walk_slots" if walk else "animal_slots"]:
        return ("작업표시줄 칸이 가득 찼어요 (기능 탭에서 칸을 늘릴 수 있어요)" if walk
                else "칸이 가득 찼어요 (기능 탭에서 칸을 늘릴 수 있어요)")
    on.append(aid)
    return ""


def dex_cells(farm, walk):
    """도감 칸 목록: {id, name, n(가진 마릿수), on(이 모드에서 켜져 있는지)}"""
    on = farm["walk_on" if walk else "animal_on"]
    return [{"id": a["id"], "name": a["name"], "n": farm["animals"].get(a["id"], 0), "on": a["id"] in on}
            for a in ANIMALS]
