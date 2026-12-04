"""쌀먹 - 뽑기 창의 줄과 글자 계산 (화면 없이 계산만). Tk 버전 TA.py 의 fill_gacha_features / toggle_animal 과 같은 글자입니다.
game 은 core.game.Game 이고, 읽기만 합니다. 상태를 바꾸는 규칙(뽑기, 칸 사기, 동물 켜기, 중복 교환)은 Game 에 있습니다."""
from ssalmeok.core.animals import ANIMAL_BY_ID, visible_animals
from ssalmeok.core.balance.boosts import LEVEL_BOOSTS
from ssalmeok.core.balance.gacha import SLOT_MAX, WALK_SLOT_MAX


def feature_rows(game):
    """기능 탭 줄 목록: 줄마다 {name, desc, price, act, arg, note, blocked, can}. act: 'lboost'(arg=배수) / 'slot' / 'walk_slot'
    can: 보석이 충분한지 (가격이 없으면 None)"""
    out = []
    gems = game.gems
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
    for r in out:
        r["can"] = None if r["price"] is None else gems >= r["price"]
    return out


def features_shape(game):
    """기능 탭의 '모양': 보이는 글자, 가격, 살 수 있는지를 모두 담습니다 (보석 숫자만 바뀌면 같음).
    줄에 보이는 것을 모두 담으므로 칸 수나 가격이 바뀌면 다시 그립니다."""
    return tuple(tuple(sorted(r.items())) for r in feature_rows(game))


def pull_info(game):
    """뽑기 탭 아래 줄: {can(보석이 충분한지), cost, got(모은 동물 종류 수), total, odds(확률 글자)}.
    가격·확률은 서버 뽑기 값(core/balance/rates.py)을 반영한 Game.gacha_cost / animal_chance 그대로입니다 (뽑을 때 빼는 값과 같음)."""
    owned = game.farm["animals"]
    shown = visible_animals(owned)              # 숨긴 펫은 가진 사람에게만 셈
    got = sum(1 for a in shown if owned.get(a["id"], 0) > 0)
    cost = game.gacha_cost()
    pa = round(game.animal_chance() * 100, 2)
    return {"can": game.gems >= cost, "cost": cost, "got": got, "total": len(shown),
            "odds": f"동물 {pa:g}% · 코인 {round(100 - pa, 2):g}%"}


def pull_shape(game):
    """뽑기 탭의 '모양' (보석 숫자만 바뀌면 같음)"""
    return tuple(sorted(pull_info(game).items()))


def result_lines(res):
    """뽑기 결과 글자: {"title": 큰 글자, "sub": 작은 글자 또는 "", "new": 새 동물인지}. res 는 Game.do_pull 결과."""
    if res["kind"] == "animal":
        info = ANIMAL_BY_ID.get(res["id"])
        name = info["name"] if info else res["id"]
        new = res["count"] == 1
        return {"title": f"{name}를 뽑았어요!",
                "sub": "새로운 동물이에요!" if new else f"이미 있는 동물이에요 (지금 {res['count']}마리)", "new": new}
    return {"title": f"코인 {res['amount']:,}을 받았어요!", "sub": "", "new": False}


def dex_modes(farm):
    """도감 위 선택 버튼: [(이름, 켜 둔 수, 칸 수)] 화면 안 / 작업표시줄"""
    def n(key):                                 # 목록에 없어 안 보이는 동물은 세지 않음
        return sum(1 for a in farm[key] if a in ANIMAL_BY_ID)
    return [("화면 안", n("animal_on"), farm["animal_slots"]),
            ("작업표시줄", n("walk_on"), farm["walk_slots"])]


def dex_hint(walk):
    return ("칸을 눌러 작업표시줄 위를 걸을 동물을 고르세요" if walk
            else "칸을 눌러 화면 안에 나올 동물을 고르세요")


def toggle_message(status, walk):
    """Game.toggle_animal 결과에 맞는 안내 글자 ('' 이면 없음)"""
    if status == "full":
        return ("작업표시줄 칸이 가득 찼어요 (기능 탭에서 칸을 늘릴 수 있어요)" if walk
                else "칸이 가득 찼어요 (기능 탭에서 칸을 늘릴 수 있어요)")
    return ""


def exchange_question(game):
    """중복 교환 확인 글자 (중복이 없으면 None)"""
    dup = game.dup_count()
    if not dup:
        return None
    return f"중복 {dup}마리를 보석 {game.dup_reward()}개로 바꿀까요?\n(동물은 종류마다 한 마리씩 남아요)"


def dex_cells(farm, walk):
    """도감 칸 목록: {id, name, n(가진 마릿수), on(이 모드에서 켜져 있는지)}. 숨긴 펫은 가진 사람에게만 보임"""
    on = farm["walk_on" if walk else "animal_on"]
    return [{"id": a["id"], "name": a["name"], "n": farm["animals"].get(a["id"], 0), "on": a["id"] in on}
            for a in visible_animals(farm["animals"])]
