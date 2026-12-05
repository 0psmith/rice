"""쌀먹 - 뽑기 창의 줄과 글자 계산 (화면 없이 계산만). Tk 버전 TA.py 의 fill_gacha_features / toggle_animal 과 같은 글자입니다.
game 은 core.game.Game 이고, 읽기만 합니다. 상태를 바꾸는 규칙(뽑기, 칸 사기, 동물 켜기, 중복 교환)은 Game 에 있습니다."""
from ssalmeok.core.animals import ANIMAL_BY_ID, visible_animals
from ssalmeok.core.balance.boosts import LEVEL_BOOSTS
from ssalmeok.core.balance.gacha import MULTI_PULL, SLOT_MAX, WALK_SLOT_MAX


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


def odds_text(game):
    """뽑기 확률 글자: '동물 20% · 코인 70% · 보석 10%' (Game.gacha_odds 그대로, 셋을 더하면 100%)"""
    a, _, g = game.gacha_odds()
    pa, pg = round(a * 100, 2), round(g * 100, 2)
    return f"동물 {pa:g}% · 코인 {round(100 - pa - pg, 2):g}% · 보석 {pg:g}%"


def pull_info(game):
    """뽑기 탭 아래 줄: {can(보석이 충분한지), cost, multi(연속 횟수), multi_can, multi_cost, got(모은 동물 종류 수), total,
    odds(확률 글자)}. 가격·확률은 서버 뽑기 값(core/balance/rates.py)을 반영한 Game.gacha_cost / gacha_odds 그대로입니다
    (뽑을 때 빼는 값과 같음). 연속 뽑기 가격은 1회 x 횟수 (Game.do_pulls 와 같음)."""
    owned = game.farm["animals"]
    shown = visible_animals(owned)              # 숨긴 펫은 가진 사람에게만 셈
    got = sum(1 for a in shown if owned.get(a["id"], 0) > 0)
    cost = game.gacha_cost()
    multi_cost = cost * MULTI_PULL
    return {"can": game.gems >= cost, "cost": cost, "multi": MULTI_PULL, "multi_cost": multi_cost,
            "multi_can": game.gems >= multi_cost, "got": got, "total": len(shown), "odds": odds_text(game)}


def pull_shape(game):
    """뽑기 탭의 '모양' (보석 숫자만 바뀌면 같음)"""
    return tuple(sorted(pull_info(game).items()))


def multi_tip(info):
    """연속 뽑기 버튼 말풍선 (pull_info 결과로)"""
    if info["multi_can"]:
        return f"보석 {info['multi_cost']:,}개로 {info['multi']}번 뽑아요"
    return f"보석이 모자라요 ({info['multi']}회에 보석 {info['multi_cost']:,}개가 있어야 해요)"


def animal_name(aid):
    info = ANIMAL_BY_ID.get(aid)
    return info["name"] if info else aid


def result_lines(res):
    """뽑기 결과 글자: {"title": 큰 글자, "sub": 작은 글자 또는 "", "new": 새 동물인지}. res 는 Game.do_pull 결과."""
    if res["kind"] == "animal":
        name = animal_name(res["id"])
        new = res["count"] == 1
        return {"title": f"{name}를 뽑았어요!",
                "sub": "새로운 동물이에요!" if new else f"이미 있는 동물이에요 (지금 {res['count']}마리)", "new": new}
    if res["kind"] == "gem":
        return {"title": f"보석 {res['amount']:,}개를 받았어요!", "sub": "", "new": False}
    return {"title": f"코인 {res['amount']:,}을 받았어요!", "sub": "", "new": False}


def multi_cells(results):
    """연속 뽑기 결과 칸 목록 (뽑은 순서): {kind, id(동물만), name, sub, new}.
    같은 판에서 처음 나온 새 동물만 '새 동물', 그 뒤에 또 나오면 '중복'입니다 (Game 이 센 마릿수 그대로)."""
    out = []
    for r in results:
        if r["kind"] == "animal":
            new = r["count"] == 1
            out.append({"kind": "animal", "id": r["id"], "name": animal_name(r["id"]),
                        "sub": "새 동물!" if new else "중복", "new": new})
        elif r["kind"] == "gem":
            out.append({"kind": "gem", "id": None, "name": "보석", "sub": f"+{r['amount']:,}", "new": False})
        else:
            out.append({"kind": "coin", "id": None, "name": "코인", "sub": f"+{r['amount']:,}", "new": False})
    return out


def multi_summary(results):
    """연속 뽑기 결과 요약: {"title": '10번 뽑았어요!', "line": '새 동물 1 · 중복 1 · 코인 7 · 보석 1',
    "total": '코인 +12,345 · 보석 +1' (받은 것이 없으면 '')}. 0인 묶음은 뺍니다."""
    cells = multi_cells(results)
    new = sum(1 for c in cells if c["new"])
    dup = sum(1 for c in cells if c["kind"] == "animal" and not c["new"])
    coin_n = sum(1 for r in results if r["kind"] == "coin")
    gem_n = sum(1 for r in results if r["kind"] == "gem")
    parts = [(n, t) for n, t in ((new, "새 동물"), (dup, "중복"), (coin_n, "코인"), (gem_n, "보석")) if n]
    coins = sum(r["amount"] for r in results if r["kind"] == "coin")
    gems = sum(r["amount"] for r in results if r["kind"] == "gem")
    total = " · ".join(t for t in ((f"코인 +{coins:,}" if coin_n else ""), (f"보석 +{gems:,}" if gem_n else "")) if t)
    return {"title": f"{len(results)}번 뽑았어요!", "line": " · ".join(f"{t} {n}" for n, t in parts), "total": total}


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
