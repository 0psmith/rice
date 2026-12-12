"""쌀먹 - 마이페이지 도감 탭의 칸과 글자 (화면 없이 계산만, 이슈 #157). 창은 ui/windows/mypage_dex.py.
작은 탭 작물 / 배경 / 동물 / 효과 / 테두리(COLLECTION_KINDS, 화면 이름은 ui/theme/consts.py 의 COLLECTION_TABS, 같은 순서)마다
칸 목록(collection_cells)을 만듭니다. 칸은 {"id", "name", "owned", "count"}이고, 가진 것은 그림, 없는 것은 '?'로 그립니다.
- 작물: 지금 표(CROPS: 내장 + 서버) 순서. 가졌다 = 농장에 있는 작물. count = 평생 수확 수(life.harvest).
- 배경: 배경 그림이 있는 스킨만 (설정 창 '배경' 탭과 같은 기준, has_art 는 그림을 아는 화면 쪽이 넘겨 줌). 색상 스킨은 넣지 않음.
- 동물: 동물 목록(ANIMALS: 내장 + 서버 펫). 가졌다 = 1마리 이상. count = 평생 얻은 수(life.animals).
- 효과: EFFECTS.
- 테두리(이슈 #222): FRAMES (서버 콘텐츠만). 가졌다 = 농장 frames 에 있음. 상점에서 팔지 않아 '도전과제 보상·운영 우편으로 받아요'.
숨긴(hidden) 항목은 가졌을 때만 칸이 있고, 안 가진 숨긴 항목은 아예 빼서 전체 수에도 세지 않습니다 (상점·설정의 listed 와 같음)."""
from ssalmeok.core import animals as animal_list
from ssalmeok.core.balance.cosmetics import DEFAULT_SKIN
from ssalmeok.core.content import listed
from ssalmeok.core.fmt import fmt

COLLECTION_KINDS = ("crop", "skin", "animal", "effect", "frame")      # 도감 작은 탭 순서 (COLLECTION_TABS 와 같은 순서)
COLLECTION_NAMES = {"crop": "작물", "skin": "배경", "animal": "동물", "effect": "효과", "frame": "테두리"}
UNKNOWN = "?"                                               # 없는 칸의 그림 자리
UNKNOWN_NAME = "???"                                        # 없는 칸의 이름 자리
EMPTY_NOTE = "아직 보일 칸이 없어요."


def _life(farm, key):
    life = farm.get("life") if isinstance(farm.get("life"), dict) else {}
    got = life.get(key) if isinstance(life.get(key), dict) else {}
    return got


def _num(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0


def crop_cells(farm):
    """작물 칸: 지금 표 순서, 숨긴 작물은 가졌을 때만. id·name 은 작물 이름(농장 저장 키)"""
    have = {st.get("id") for st in farm.get("crops") or [] if isinstance(st, dict)}
    harvest = _life(farm, "harvest")
    return [{"id": c["name"], "name": c["name"], "owned": c["name"] in have, "count": _num(harvest.get(c["name"]))}
            for c in listed("crop", have)]


def skin_cells(farm, has_art):
    """배경 칸: 배경 그림이 있는 스킨만 (has_art(스킨 id)). 기본 스킨은 늘 가진 것으로 봄"""
    have = set(farm.get("skins") or []) | {DEFAULT_SKIN}
    return [{"id": s["id"], "name": s["name"], "owned": s["id"] in have, "count": 0}
            for s in listed("skin", have) if has_art is not None and has_art(s["id"])]


def animal_cells(farm):
    """동물 칸: 동물 목록 순서, 숨긴 펫은 가졌을 때만. count = 평생 얻은 수"""
    owned = farm.get("animals") if isinstance(farm.get("animals"), dict) else {}
    got = _life(farm, "animals")
    return [{"id": a["id"], "name": a["name"], "owned": _num(owned.get(a["id"])) > 0, "count": _num(got.get(a["id"]))}
            for a in animal_list.visible_animals(owned)]


def effect_cells(farm):
    have = set(farm.get("effects") or [])
    return [{"id": e["id"], "name": e["name"], "owned": e["id"] in have, "count": 0} for e in listed("effect", have)]


def frame_cells(farm):
    """테두리 칸: 테두리 표 순서, 숨긴 테두리는 가졌을 때만"""
    have = set(farm.get("frames") or [])
    return [{"id": f["id"], "name": f["name"], "owned": f["id"] in have, "count": 0} for f in listed("frame", have)]


def collection_cells(kind, farm, has_art=None):
    """작은 탭(kind) 의 칸 목록. 모르는 kind 면 []"""
    if kind == "crop":
        return crop_cells(farm)
    if kind == "skin":
        return skin_cells(farm, has_art)
    if kind == "animal":
        return animal_cells(farm)
    if kind == "effect":
        return effect_cells(farm)
    if kind == "frame":
        return frame_cells(farm)
    return []


def owned_count(cells):
    return sum(1 for c in cells if c["owned"])


def count_text(kind, cells):
    """맨 위 한 줄 '동물 12 / 75' (모은 수 / 전체)"""
    return f"{COLLECTION_NAMES.get(kind, '')} {owned_count(cells)} / {len(cells)}"


def has_count(kind):
    """칸 구석에 평생 수를 보이는 종류 (작물: 수확 수, 동물: 얻은 수)"""
    return kind in ("crop", "animal")


def badge_text(kind, cell):
    """칸 구석의 작은 수 ('1.2K', 없으면 ''). 수가 0이면 보이지 않음"""
    n = cell.get("count") or 0
    return fmt(n) if has_count(kind) and n > 0 else ""


def cell_name(cell):
    """칸 아래 이름: 가진 것만 이름, 없으면 '???'"""
    return cell["name"] if cell["owned"] else UNKNOWN_NAME


def cell_tip(kind, cell):
    """칸 말풍선"""
    n = cell.get("count") or 0
    if kind == "crop":
        life = f"여태 수확 {n:,}개"
    elif kind == "animal":
        life = f"여태 얻은 수 {n:,}마리"
    else:
        life = ""
    if cell["owned"]:
        return f"{cell['name']} · {life}" if life else cell["name"]
    how = {"crop": "상점 > 새 작물에서 살 수 있어요", "skin": "상점 > 배경에서 살 수 있어요",
           "animal": "뽑기에서 나와요", "effect": "상점 > 효과에서 살 수 있어요",
           "frame": "도전과제 보상·운영 우편으로 받아요"}.get(kind, "")
    head = f"아직 없어요 · {how}" if how else "아직 없어요"
    return f"{head} ({life})" if n > 0 and life else head


def shape(kind, cells):
    """칸 모양 (id·가졌는지): 같으면 칸을 다시 만들지 않고 구석의 수만 고칩니다"""
    return (kind, tuple((c["id"], c["owned"]) for c in cells))
