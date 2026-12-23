"""낮의 들판 지키기 - 무기·보조 목록, 레벨업 카드, 보물상자 (Qt 없음)

카드와 상자는 점수를 주지 않습니다(서버 점수 확인을 단순하게 두려는 것). 단계별 숫자는 core/balance/day_field.py 의 WEAPONS·PASSIVES 입니다.
owned 는 {무기·보조 id: 지금 단계}, deck 은 판마다 하나씩 뽑는 카드 열쇠(World.deck)입니다.
카드와 상자는 날짜가 아니라 deck 으로 정해져 같은 날에도 판마다 다릅니다(이슈 #314)."""
from ssalmeok.core.arcade.seed import chance, shuffled
from ssalmeok.core.balance import day_field as B

ITEMS = {i: {"name": B.NAMES[i], "kind": kind, "max": B.ITEM_MAX}
         for kind, ids in (("weapon", B.WEAPON_IDS), ("passive", B.PASSIVE_IDS)) for i in ids}
ITEMS[B.FOOD_ID] = {"name": B.NAMES[B.FOOD_ID], "kind": "food", "max": 1}
CHOICES = B.WEAPON_IDS + B.PASSIVE_IDS                                                 # 카드·상자에 나올 수 있는 것
OFFERS = 3                                                                          # 레벨업 때 보이는 카드 수


def can_take(owned, item):
    """지금 받을 수 있는지. 주먹밥은 늘 받음, 무기·보조는 최대가 아니고 새 것이면 그 종류 칸이 4개 미만일 때"""
    info = ITEMS.get(item)
    if info is None:
        return False
    if info["kind"] == "food":
        return True
    if owned.get(item, 0) >= info["max"]:
        return False
    if item in owned:
        return True
    return sum(1 for i in owned if ITEMS.get(i, {}).get("kind") == info["kind"]) < B.SLOT_MAX


def apply(owned, item):
    """item 을 받은 새 owned. 주먹밥(체력 회복)은 owned 를 바꾸지 않음"""
    got = dict(owned)
    if item in ITEMS and ITEMS[item]["kind"] != "food":
        got[item] = got.get(item, 0) + 1
    return got


def offer(deck, n, owned):
    """레벨 n 이 되었을 때 보일 카드 (최대 3개). 판의 열쇠와 레벨로 정한 순서에서 지금 받을 수 있는 앞의 것들.
    하나도 없으면 주먹밥만"""
    order = shuffled(CHOICES, "day_field|card", deck, n)
    got = [i for i in order if can_take(owned, i)][:OFFERS]
    return got or [B.FOOD_ID]


def chest(deck, k, owned, big):
    """k 번째 상자의 내용 (작은 상자 1개, 큰 상자 3개 또는 5개). 큰 상자가 5개일 확률은 BIG_CHEST_FIVE.
    판의 열쇠와 상자 번호로 정한 순서를 앞에서부터 돌며 받을 수 있는 것을 하나씩 받고(받을 때마다 owned 사본에 더함),
    한 바퀴를 돌고도 모자라면 다시 돌아 같은 것이 다음 단계로 오릅니다. 더는 받을 것이 없으면 남은 칸은 주먹밥"""
    size = 1
    if big:
        size = 5 if chance("day_field|five", deck, k) < B.BIG_CHEST_FIVE else 3
    order = shuffled(CHOICES, "day_field|chest", deck, k)
    cur, got = dict(owned), []
    while len(got) < size:
        before = len(got)
        for i in order:
            if len(got) < size and can_take(cur, i):
                got.append(i)
                cur = apply(cur, i)
        if len(got) == before:
            break
    return got + [B.FOOD_ID] * (size - len(got))
