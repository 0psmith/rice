"""쌀먹 - 마이페이지 창 글자와 고르기 규칙 (화면 없이 계산만, 이슈 #156). 창은 ui/windows/mypage.py.
- 내 농장 탭: 위 카드의 'Lv.17'·'<닉네임>님의 농장', 통계 줄(my_stats),
  대표 작물(최고 레벨 작물 중 1개)·대표 동물(가진 것 중 5마리까지)·테두리(가진 것 중 1개, 이슈 #222).
  (예전 회차·다음 시즌 보상 미리보기는 없앰, 이슈 #219)
- 대표 선택은 서버에만 저장합니다 (net/showcase.py). 여기서는 고를 수 있는 것과 켜고 끄는 규칙만 정합니다.
- 다른 사람 농장 보기(순위 창·마이페이지 친구 탭)의 대표 작물·동물 (other_farm, friend_farm 의 showcase 칸)과
  친구 농장 카드(friend_card: 친구의 내 농장 카드와 같은 모양, 이슈 #210).
- 친구 탭(이슈 #158)의 로그인 안내 글. 도감 탭(이슈 #157)의 칸·글자는 view/collection.py."""
from ssalmeok.core import animals as animal_list
from ssalmeok.core.balance.cosmetics import DEFAULT_SKIN, FRAMES
from ssalmeok.core.balance.crops import CROP_BY_NAME
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.farm import known_crops
from ssalmeok.core.fmt import fmt
from ssalmeok.core.content import ID_RE
from ssalmeok.net.showcase import ANIMALS_MAX, clean_showcase
from ssalmeok.net.social import clean_card

CROP_NONE = "만렙 작물이 생기면 고를 수 있어요"
ANIMAL_NONE = "동물이 생기면 고를 수 있어요"
FRAME_NONE = "테두리를 받으면 고를 수 있어요 (도전과제 보상·운영 우편으로 받아요)"
FRAME_HEAD = "테두리 1개를 고를 수 있어요"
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


def level_text(exp):
    """위 카드의 레벨 'Lv.17'"""
    return level_label(level_of(exp))


def level_label(level):
    """레벨 숫자 -> 'Lv.17' (1보다 작거나 이상한 값이면 1)"""
    return f"Lv.{level if isinstance(level, int) and not isinstance(level, bool) and level >= 1 else 1}"


def farm_title(nickname):
    """위 카드의 제목: 로그인해 닉네임이 있으면 '<닉네임>님의 농장', 아니면 '내 농장'"""
    nickname = (nickname or "").strip()
    return f"{nickname}님의 농장" if nickname else "내 농장"


def owned_animals(farm):
    """가진 동물 id (1마리 이상): 동물 목록(ANIMALS) 순서, 목록에 없는 id 는 뒤에 id 순"""
    have = farm.get("animals") if isinstance(farm.get("animals"), dict) else {}
    ids = {a for a, n in have.items()
           if isinstance(a, str) and isinstance(n, int) and not isinstance(n, bool) and n >= 1}
    known = [a["id"] for a in animal_list.ANIMALS if a["id"] in ids]
    return known + sorted(ids - set(known))


def owned_frames(farm):
    """가진 테두리 id: 테두리 표(FRAMES) 순서, 표에 없는 id(아직 못 받은 서버 테두리)는 뒤에 id 순"""
    have = {f for f in farm.get("frames") or [] if isinstance(f, str) and ID_RE.match(f)}
    known = [f["id"] for f in FRAMES if f["id"] in have]
    return known + sorted(have - set(known))


def frame_name(fid):
    """테두리 이름 (표에 없으면 id 그대로)"""
    e = next((f for f in FRAMES if f["id"] == fid), None)
    return (e or {}).get("name") or str(fid)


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


def card_rows(keys, clicks, crops, animals, skins, effects):
    """카드 통계 줄 (두 열로 세 줄): [(이름, 보이는 값, 말풍선)]. 말풍선은 줄인 숫자(1.2M 등)의 전체 값이나 설명.
    내 농장(stat_rows)과 친구 농장(friend_card)이 같이 씀. 총 코인·총 보석은 없앰 (이슈 #220)"""
    rows = []
    for name, n, tip in (("총 타자수", keys, "평생 센 키 입력"), ("총 마우스 입력", clicks, "평생 센 클릭")):
        n = max(0, int(n or 0))
        text, full = fmt(n) + "회", f"{n:,}회"
        rows.append((name, text, f"{full} · {tip}" if fmt(n) != f"{n:,}" else tip))
    rows += [("작물", f"{int(crops or 0)}종", "가진 작물 수"),
             ("동물", f"{int(animals or 0)}종", "가진 동물 종류 수"),
             ("보유 스킨", f"{int(skins or 0)}개", "가진 스킨 수 (기본 스킨 포함)"),
             ("보유 효과", f"{int(effects or 0)}개", "상점에서 산 효과 수")]
    return rows


def stat_rows(farm, keys, clicks):
    """내 농장 카드의 통계 줄 (card_rows)"""
    return card_rows(keys, clicks, len(known_crops(farm)), len(owned_animals(farm)),
                     len(set(farm.get("skins") or [])), len(set(farm.get("effects") or [])))


def my_stats(game):
    """지금 게임의 통계 줄 (stat_rows)"""
    return stat_rows(game.farm, game.keys, game.clicks)


def empty_pick():
    return {"crop": None, "animals": [], "frame": None}


def fit_pick(pick, farm):
    """대표 선택을 지금 농장에 맞춥니다: 작물은 최고 레벨 작물일 때만, 동물은 가진 것만 (순서 그대로, 5마리까지),
    테두리는 가진 것일 때만. pick 이 None 이면 빈 선택"""
    pick = pick or {}
    crops = {name for name, _ in max_crops(farm)}
    owned = set(owned_animals(farm))
    crop = pick.get("crop") if pick.get("crop") in crops else None
    animals = []
    for a in pick.get("animals") or []:
        if a in owned and a not in animals:
            animals.append(a)
    frame = pick.get("frame") if pick.get("frame") in set(owned_frames(farm)) else None
    return {"crop": crop, "animals": animals[:ANIMALS_MAX], "frame": frame}


def same_pick(a, b):
    a, b = a or empty_pick(), b or empty_pick()
    return ((a.get("crop") or None) == (b.get("crop") or None) and list(a.get("animals") or []) == list(b.get("animals") or [])
            and (a.get("frame") or None) == (b.get("frame") or None))


def _copy_pick(pick):
    return {"crop": pick.get("crop"), "animals": list(pick.get("animals") or []), "frame": pick.get("frame")}


def toggle_crop(pick, name):
    """대표 작물 칸을 누름: 같은 작물이면 끄고, 아니면 그 작물로 (하나만) -> 새 선택"""
    out = _copy_pick(pick)
    out["crop"] = None if out["crop"] == name else name
    return out


def toggle_frame(pick, fid):
    """테두리 칸을 누름: 같은 테두리면 끄고(테두리 없음), 아니면 그 테두리로 (하나만) -> 새 선택"""
    out = _copy_pick(pick)
    out["frame"] = None if out["frame"] == fid else fid
    return out


def toggle_animal(pick, aid, limit=ANIMALS_MAX):
    """대표 동물 칸을 누름: 골랐으면 빼고, 아니면 뒤에 더함 -> (새 선택, 안내 글). 이미 limit 마리면 그대로 두고 FULL_NOTE"""
    out = _copy_pick(pick)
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


def friend_card(data, nickname):
    """친구 농장 카드(그 친구의 '내 농장' 카드와 같은 모양, 이슈 #210)에 넣을 것 -> {"skin", "title", "level", "stats",
    "animals", "crop", "crop_tip", "frame"}. 서버에 카드 칸이 없으면(예전 서버, net.social.clean_card) None: 화면은 예전 카드.
    동물은 대표를 정했으면 대표, 아니면 가진 동물 앞 5마리 (other_farm). frame 은 그 친구가 고른 테두리 id (지금도 가진 것,
    서버 friend_farm 의 'frame' 칸, 이슈 #222). 칸이 없는 예전 서버·이상한 값이면 None (테두리 없음)"""
    card = clean_card(data)
    if card is None:
        return None
    show = other_farm(data)
    crop = show["crop"]
    skin = data.get("skin")
    frame = data.get("frame")
    return {"skin": skin if isinstance(skin, str) and skin else DEFAULT_SKIN,     # 모르는 스킨은 그림 없이 기본 색
            "title": farm_title(nickname or "?"),
            "level": level_label(data.get("level")),
            "stats": card_rows(card["keys_all"], card["clicks_all"], card["crop_count"], card["animal_count"],
                               card["skin_count"], card["effect_count"]),
            "animals": show["animals"],
            "crop": crop,
            "crop_tip": f"대표 작물: {crop_label(crop, show['crop_level'])}" if crop else "",
            "frame": frame if isinstance(frame, str) and ID_RE.match(frame) else None}


def other_animal_head(view):
    """다른 사람 농장의 동물 줄 제목: 대표를 정했으면 '대표 동물', 아니면 '동물'"""
    return "대표 동물" if view.get("picked") else "동물"
