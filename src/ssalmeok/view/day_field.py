"""오락실 '낮의 들판 지키기' 화면에 보일 글자 계산 (Qt 없음, 순수 함수). 규칙은 core/arcade/day_field/ 입니다."""
import datetime
import math

from ssalmeok.core.arcade.day_field.cards import ITEMS
from ssalmeok.core.arcade.day_field.maps import MAPS
from ssalmeok.core.balance import day_field as B

DEFAULT_PET = "g_hamster"           # 가진 동물이 없거나 그림을 못 받았을 때 함께 가는 동물
CLEAR_TEXT = "노을이 졌어요"
CLEAR_SUB = "들판을 끝까지 지켜냈어요!"
OVER_TEXT = "쓰러졌어요"
LOADING = "들판을 준비하는 중…"
START_HINT = "Enter · Space 로 출발"     # 이 글자를 눌러도 출발
PET_TITLE = "함께 갈 동물"
PET_HINT = "← → 또는 눌러서 바꿔요"
LEVEL_UP = "레벨 업!"
PICK_HINT = "1 · 2 · 3 또는 ← → 와 Enter"
CHEST_TITLE, BIG_CHEST_TITLE = "보물상자!", "큰 보물상자!"
CONTINUE = "계속 (Enter)"
NEW_TAG = "새로!"
MID_LABEL, BOSS_LABEL = "중간 보스", "오늘의 보스"
CONTROLS = (("방향키 · W A S D", "이동"), ("1 2 3 · Enter", "카드 고르기"), ("Enter · Space", "상자 빨리 넘기기"), ("Esc", "멈춤"))

# 처음 받을 때의 설명 (무기는 무엇을 하는지, 보조는 한 단계에 오르는 만큼)
DESC = {
    "seed": "가장 가까운 적에게 볍씨를 튕겨요",
    "sickle": "낫이 몸 둘레를 빙글빙글 돌아요",
    "can": "바라보는 쪽에 물을 뿌려 적을 밀어내요",
    "popcorn": "화면 어딘가에서 팝콘이 펑 터져요",
    "bees": "꿀벌이 가까운 적을 쫓아가 쏘아요",
    "scarecrow": "허수아비가 적을 모았다가 펑!",
    "rice": "최대 체력 +20",
    "feet": "이동 속도 +8%",
    "magnet": "줍는 범위 +25%",
    "compost": "모든 피해 +10%",
    "busy": "공격 간격 -8%",
    "wide": "공격 범위 +10%",
    B.FOOD_ID: f"체력을 {B.FOOD_HEAL} 채워요",
}
# 무기 단계가 오를 때 늘어나는 칸의 이름 (무기마다 '개수'의 말이 다름)
COUNT_WORD = {"seed": "알", "sickle": "낫", "popcorn": "팝콘", "bees": "벌"}
STAT_WORD = {"damage": "피해", "pierce": "관통", "speed": "속도", "range": "거리", "spin": "회전", "radius": "범위",
             "arc": "각도", "push": "밀기", "life": "시간", "pull": "끌기"}


def josa(word, with_final, without_final):
    """받침이 있으면 with_final, 없으면 without_final ('까마귀 대장' + 이/가)"""
    last = word[-1:] if word else ""
    has = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0
    return word + (with_final if has else without_final)


def field_title(day):
    """'2026-12-20' -> '12월 20일의 들판'"""
    d = datetime.date.fromisoformat(day)
    return f"{d.month}월 {d.day}일의 들판"


def mult_text(mult):
    """점수 배율: 1.0 -> '점수 ×1', 1.05 -> '점수 ×1.05'"""
    return f"점수 ×{mult:g}"


def boss_name(boss_id):
    return B.BOSSES[boss_id]["name"]


def boss_banner(boss_id):
    """보스가 나올 때 띠 글자: '까마귀 대장이 나타났어요!'"""
    return josa(boss_name(boss_id), "이", "가") + " 나타났어요!"


def boss_when(at):
    """판이 시작한 뒤 at 초에 나오는 보스를 화면의 남은 시간으로: 300 -> '남은 시간 5:00' (HUD 시계는 거꾸로 셈)"""
    return f"남은 시간 {time_left(B.FIELD_SECONDS - at)}"


def intro(field):
    """소개 화면 글자 dict: 제목, 맵, 규칙 이름·설명·배율, 중간 보스와 나오는 때, 오늘의 보스와 나오는 때"""
    r = field.rule
    return {"title": field_title(field.day), "map": MAPS[field.map_id].name, "rule": r["name"], "desc": r["desc"],
            "mult": mult_text(r["mult"]), "mid_boss": boss_name(field.mid_boss), "boss": boss_name(field.boss),
            "mid_when": boss_when(B.MID_BOSS_AT), "boss_when": boss_when(B.BOSS_AT)}


def intro_lines(field):
    """소개 화면 줄 (읽는 순서대로)"""
    i = intro(field)
    return [i["title"], f"맵: {i['map']}", f"오늘의 규칙: {i['rule']} ({i['mult']})", i["desc"],
            f"{MID_LABEL}: {i['mid_boss']} ({i['mid_when']}에 나와요)",
            f"{BOSS_LABEL}: {i['boss']} ({i['boss_when']}에 나와요)"]


def time_left(seconds):
    """남은 시간 '7:42'. 초 아래는 올림 (0.2초 남으면 0:01)"""
    s = max(0, math.ceil(seconds - 1e-9))
    return f"{s // 60}:{s % 60:02d}"


def level_text(level):
    return f"Lv {level}"


def _upgrade(item, level):
    """무기 item 이 level 에서 level+1 로 오를 때 달라지는 것 (많아야 셋): '피해 +1 · 알 +1'"""
    rows = B.WEAPONS[item]
    a, b = rows[level - 1], rows[min(level, B.ITEM_MAX - 1)]
    out = []
    for key in ("count", "damage", "pierce", "radius", "range", "arc", "pull", "spin", "speed", "push", "life"):
        if key not in a or b[key] == a[key]:
            continue
        diff = b[key] - a[key]
        word = COUNT_WORD.get(item, "개수") if key == "count" else STAT_WORD[key]
        out.append(f"{word} +{diff:g}" if diff > 0 else f"{word} {diff:g}")
    if b["cooldown"] < a["cooldown"]:
        out.append("더 자주")
    return " · ".join(out[:3]) or "더 강해져요"


def card_text(item, level):
    """카드 글자 (제목, 설명). level 은 지금 가진 단계 (0 이면 새로 받음)"""
    info = ITEMS.get(item)
    if info is None:
        return item, ""
    name = info["name"]
    if info["kind"] == "food" or level <= 0:
        return name, DESC.get(item, "")
    title = f"{name} Lv {min(level + 1, B.ITEM_MAX)}"
    if info["kind"] == "weapon":
        return title, _upgrade(item, level)
    return title, DESC.get(item, "")


def item_name(item, level):
    """상자에서 받은 것 한 줄: '회전 낫 Lv 3' / '거름 (새로!)' / '주먹밥 (체력 +30)'. level 은 받은 뒤의 단계"""
    info = ITEMS.get(item)
    if info is None:
        return item
    if info["kind"] == "food":
        return f"{info['name']} (체력 +{B.FOOD_HEAL})"
    return f"{info['name']} ({NEW_TAG})" if level <= 1 else f"{info['name']} Lv {level}"


def pet_choices(owned_ids, known_ids):
    """고를 수 있는 동물: 가진 것 중 이 컴퓨터에 그림이 있는 것(known)만, 가진 순서대로. 하나도 없으면 [DEFAULT_PET]"""
    got = [a for a in dict.fromkeys(owned_ids) if a in known_ids]
    return got or [DEFAULT_PET]
