"""쌀먹 - 마이페이지 창 글자와 고르기 규칙 (화면 없이 계산만, 이슈 #156). 창은 ui/windows/mypage.py.
- 내 농장 탭: 위 카드의 'Lv.17'·'<닉네임>님의 농장'·회차 '3회차'(my_prestige), 통계 줄(my_stats),
  대표 작물(최고 레벨 작물 중 1개)·대표 동물(가진 것 중 5마리까지), 다음 시즌 보상 미리보기 한 줄(next_reward, 이슈 #192).
- 대표 선택은 서버에만 저장합니다 (net/showcase.py). 여기서는 고를 수 있는 것과 켜고 끄는 규칙만 정합니다.
- 다른 사람 농장 보기(순위 창·마이페이지 친구 탭)의 대표 작물·동물 (other_farm, friend_farm 의 showcase 칸).
- 친구 탭(이슈 #158)의 로그인 안내 글. 도감 탭(이슈 #157)의 칸·글자는 view/collection.py."""
from ssalmeok.core import animals as animal_list
from ssalmeok.core.balance.crops import CROP_BY_NAME
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.balance.prestige import PRESTIGE_STEP
from ssalmeok.core.farm import known_crops, prestige_n
from ssalmeok.core.fmt import fmt
from ssalmeok.core.prestige import prestige_reward
from ssalmeok.net.showcase import ANIMALS_MAX, clean_showcase
from ssalmeok.view.online import prestige_text

CROP_NONE = "만렙 작물이 생기면 고를 수 있어요"
ANIMAL_NONE = "동물이 생기면 고를 수 있어요"
LOGIN_NOTE = "로그인하면 대표 작물·동물을 골라 친구에게 보여 줄 수 있어요."
NEED_PROFILE_NOTE = "닉네임을 정하면 대표 작물·동물을 고를 수 있어요."
OFFLINE_NOTE = "온라인 기능을 쓸 수 없어서 대표 작물·동물은 고를 수 없어요."
OLD_SERVER_NOTE = "서버가 아직 대표 고르기를 받지 않아요. 서버가 업데이트되면 고를 수 있어요."
LOAD_FAIL_NOTE = "대표를 불러오지 못했어요."
FULL_NOTE = f"대표 동물은 {ANIMALS_MAX}마리까지 고를 수 있어요."
SAVED_NOTE = "저장했어요. 친구가 내 농장을 보면 이렇게 보여요."
ZONE_EMPTY = "대표 동물을 고르면 여기에 보여요"
FRIENDS_OFF = "온라인 기능을 쓸 수 없어요"
FRIENDS_LOGIN = ("로그인이 필요해요", "로그인하면 친구를 맺고 친구 농장을 볼 수 있어요.")
FRIENDS_NEED_PROFILE = ("닉네임을 먼저 정해 주세요", "계정 창에서 닉네임을 정하면 친구를 맺을 수 있어요.")
REWARD_LOW = f"{PRESTIGE_STEP}레벨부터 다음 시즌 보상을 받아요"
REWARD_TIP = "새 시즌이 시작되면 성장(코인·작물·경험치·바구니)이 처음으로 돌아가고, 그때 레벨에 맞는 보상을 받아요."


def level_text(exp):
    """위 카드의 레벨 'Lv.17'"""
    return f"Lv.{level_of(exp)}"


def farm_title(nickname):
    """위 카드의 제목: 로그인해 닉네임이 있으면 '<닉네임>님의 농장', 아니면 '내 농장'"""
    nickname = (nickname or "").strip()
    return f"{nickname}님의 농장" if nickname else "내 농장"


def my_prestige(farm):
    """위 카드 제목 옆의 회차 '3회차' (이슈 #192, 0 이면 '')"""
    return prestige_text(prestige_n(farm))


def next_reward(exp):
    """다음 시즌 보상 미리보기 한 줄 (이슈 #192): (글자, 말풍선). 지금 경험치로 센 프레스티지 보상(core/prestige.py)이고
    보석은 받을 때만 '· 보석 N'. 기준 레벨이 10 미만이면 REWARD_LOW"""
    lv, coins, gems = prestige_reward(exp)
    if lv < PRESTIGE_STEP:
        return REWARD_LOW, REWARD_TIP
    got = f"코인 {coins:,}" + (f" · 보석 {gems:,}" if gems else "")
    return f"다음 시즌이 시작되면 받는 보상: {got}", f"지금 레벨을 {PRESTIGE_STEP} 단위로 내린 Lv {lv} 기준이에요. {REWARD_TIP}"


def owned_animals(farm):
    """가진 동물 id (1마리 이상): 동물 목록(ANIMALS) 순서, 목록에 없는 id 는 뒤에 id 순"""
    have = farm.get("animals") if isinstance(farm.get("animals"), dict) else {}
    ids = {a for a, n in have.items()
           if isinstance(a, str) and isinstance(n, int) and not isinstance(n, bool) and n >= 1}
    known = [a["id"] for a in animal_list.ANIMALS if a["id"] in ids]
    return known + sorted(ids - set(known))


def crop_top(name):
    """작물의 최고 레벨 (표에 없으면 None)"""
    c = CROP_BY_NAME.get(name)
    return len(c["levels"]) if c and c.get("levels") else None


def max_crops(farm):
    """대표로 고를 수 있는 작물: 지금 표에 있고 레벨이 그 작물의 최고 레벨인 것 (농장 순서) -> [(이름, 레벨)]"""
    out = []
    for st in known_crops(farm):
        top = crop_top(st["id"])
        if top is not None and st.get("level", 0) >= top:
            out.append((st["id"], st["level"]))
    return out


def stat_rows(farm, keys, clicks):
    """통계 줄: [(이름, 보이는 값, 말풍선)]. 말풍선은 줄인 숫자(1.2M 등)의 전체 값이나 설명"""
    life = farm.get("life") if isinstance(farm.get("life"), dict) else {}

    def num(n, unit=""):
        n = max(0, int(n or 0))
        return fmt(n) + unit, (f"{n:,}{unit}" if fmt(n) != f"{n:,}" else "")

    rows = []
    for name, n, unit, tip in (("총 타자수", keys, "회", "평생 센 키 입력 (시즌이 바뀌어도 줄지 않아요)"),
                               ("총 마우스 입력", clicks, "회", "평생 센 클릭"),
                               ("총 코인", life.get("coins"), "", "여태까지 얻은 코인 (쓴 것도 셈해요)"),
                               ("총 보석", life.get("gems"), "", "여태까지 얻은 보석 (쓴 것도 셈해요)")):
        text, full = num(n, unit)
        rows.append((name, text, f"{full} · {tip}" if full else tip))
    crops = len(known_crops(farm))
    skins = len(set(farm.get("skins") or []))
    effects = len(set(farm.get("effects") or []))
    rows[2:2] = [("작물", f"{crops}종", "가진 작물 수"),
                 ("동물", f"{len(owned_animals(farm))}종", "가진 동물 종류 수"),
                 ("보유 스킨", f"{skins}개", "가진 스킨 수 (기본 스킨 포함)"),
                 ("보유 효과", f"{effects}개", "상점에서 산 효과 수")]
    return rows


def my_stats(game):
    """지금 게임의 통계 줄 (stat_rows)"""
    return stat_rows(game.farm, game.keys, game.clicks)


def empty_pick():
    return {"crop": None, "animals": []}


def fit_pick(pick, farm):
    """대표 선택을 지금 농장에 맞춥니다: 작물은 최고 레벨 작물일 때만, 동물은 가진 것만 (순서 그대로, 5마리까지).
    pick 이 None 이면 빈 선택"""
    pick = pick or {}
    crops = {name for name, _ in max_crops(farm)}
    owned = set(owned_animals(farm))
    crop = pick.get("crop") if pick.get("crop") in crops else None
    animals = []
    for a in pick.get("animals") or []:
        if a in owned and a not in animals:
            animals.append(a)
    return {"crop": crop, "animals": animals[:ANIMALS_MAX]}


def same_pick(a, b):
    a, b = a or empty_pick(), b or empty_pick()
    return (a.get("crop") or None) == (b.get("crop") or None) and list(a.get("animals") or []) == list(b.get("animals") or [])


def toggle_crop(pick, name):
    """대표 작물 칸을 누름: 같은 작물이면 끄고, 아니면 그 작물로 (하나만) -> 새 선택"""
    out = {"crop": pick.get("crop"), "animals": list(pick.get("animals") or [])}
    out["crop"] = None if out["crop"] == name else name
    return out


def toggle_animal(pick, aid, limit=ANIMALS_MAX):
    """대표 동물 칸을 누름: 골랐으면 빼고, 아니면 뒤에 더함 -> (새 선택, 안내 글). 이미 limit 마리면 그대로 두고 FULL_NOTE"""
    out = {"crop": pick.get("crop"), "animals": list(pick.get("animals") or [])}
    if aid in out["animals"]:
        out["animals"].remove(aid)
        return out, ""
    if len(out["animals"]) >= limit:
        return out, FULL_NOTE
    out["animals"].append(aid)
    return out, ""


def animal_head(pick):
    """'대표 동물 3/5'"""
    return f"대표 동물 {len((pick or {}).get('animals') or [])}/{ANIMALS_MAX}"


def crop_label(name, level=None):
    """'쌀 Lv.20' (레벨을 모르면 이름만)"""
    return f"{name} Lv.{level}" if level else str(name)


def crop_tip(name):
    """대표 작물 칸 말풍선"""
    top = crop_top(name)
    return f"{name} (최고 레벨 {top})" if top else str(name)


# ----- 다른 사람 농장 보기 (순위 창·마이페이지 친구 탭) -----
def other_farm(data):
    """friend_farm 결과에서 대표 부분 -> {"crop", "crop_level", "animals"(5마리까지), "picked"(대표 동물을 정했음)}.
    대표 칸(showcase)이 없는 예전 서버면 동물 목록 앞 5마리"""
    data = data if isinstance(data, dict) else {}
    sc = clean_showcase(data.get("showcase"))
    animals = []
    for a in data.get("animals") or []:
        if isinstance(a, str) and a not in animals:
            animals.append(a)
    picked = bool(sc and sc["animals"])
    if picked:
        animals = sc["animals"]
    return {"crop": sc["crop"] if sc else None, "crop_level": sc["crop_level"] if sc else None,
            "animals": animals[:ANIMALS_MAX], "picked": picked}


def other_animal_head(view):
    """다른 사람 농장의 동물 줄 제목: 대표를 정했으면 '대표 동물', 아니면 '동물'"""
    return "대표 동물" if view.get("picked") else "동물"
