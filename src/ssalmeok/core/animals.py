"""쌀먹 - 뽑기 동물 목록. resources/animals/animals.json 이 있으면 그 목록을, 없으면 기본 20마리를 씁니다 (내장 펫).
2.4부터는 서버 펫(net/pets.py 의 캐시)을 내장 펫과 합쳐 그 자리에서 바꿔 끼웁니다 (apply_server, ui/pet_sync.py 가 부름).
- ANIMALS / ANIMAL_BY_ID 는 여러 모듈이 import 해 들고 있으므로 새 객체로 바꾸지 않고 내용만 바꿉니다.
- 항목 모양: {"id", "name", "weight"} + 선택 "fps", "frames" (시트용), "size" (출력 크기 px, 아래) + 서버 펫이면 "hidden", "files"({모션/"sheet": 파일 경로}),
  "server", "rev", "dir". 모르는 키도 그대로 둡니다.
- hidden 펫: 뽑기(gacha_pool)와 도감의 전체 수·안 가진 칸에서 빠지고, 이미 가진 사람에게는 그대로 보이고 걷습니다.
- 목록에서 사라진 id 는 저장 기록(farm)에 그대로 남고 화면에만 안 보입니다 (다시 나타나면 돌아옴, core/farm.py).
- 출력 크기 "size": 기본 화면 동물 줄과 작업표시줄 위를 걷는 그림의 높이(px) PET_SIZES 중 하나. 없거나 이상하면 64(기본, 2.15까지와 같음).
  도감·마이페이지·뽑기 결과 같은 다른 곳의 그림 크기는 이 값과 상관없습니다. 정리는 clean_size, 읽기는 pet_size.
- generation(): 목록이 바뀔 때마다 1씩 오르는 수. 그림 캐시(ui/main/animals.AnimalAssets)가 이것을 보고 스스로 비웁니다."""
import json
import os

from ssalmeok.paths import resource_path

ANIMAL_DIR = "animals"          # animals/<id>/<id>_idle_32px.gif (_walk_, _rest_ 도 같은 폴더)
# 스프라이트 시트: animals/<id>/<id>_sheet.png (animals/<id>_sheet.png 도 가능). 있으면 GIF 대신 시트를 씁니다.
#   위에서부터 1행 걷기(walk), 2행 멈춤(idle), 3행 쉬기(rest). 가로로 프레임이 이어지고 프레임은 정사각형(높이/3).
#   행마다 비어 있는 뒤쪽 칸은 자동으로 빼므로 프레임 수는 안 적어도 됩니다 (필요하면 animals.json의 "frames"로 지정).
SHEET_ROWS = ("walk", "idle", "rest")
PET_SIZES = (64, 96, 128)       # 고를 수 있는 출력 크기 (px). 서버 pets.size 검사와 같음
DEFAULT_PET_SIZE = 64           # 기본 출력 크기 (view/sprites.py 의 ANIMAL_DISPLAY 와 같음)

DEFAULT_ANIMALS = [
    ("bear_moon", "반달곰"), ("bear_polar", "북극곰"), ("beaver", "비버"), ("cat", "고양이"),
    ("dog", "강아지"), ("eagle", "독수리"), ("fox", "여우"), ("giraffe", "기린"),
    ("hamster", "햄스터"), ("hedgehog", "고슴도치"), ("hippo", "하마"), ("lion", "사자"),
    ("meerkat", "미어캣"), ("peacock", "공작"), ("pigeon", "비둘기"), ("rabbit", "토끼"),
    ("raccoon", "너구리"), ("squirrel", "다람쥐"), ("tiger", "호랑이"), ("unicorn", "유니콘"),
]


def clean_size(v):
    """출력 크기 값 정리: PET_SIZES 중 하나인 정수(또는 정수와 같은 소수)면 그 값, 아니면 기본 64"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return DEFAULT_PET_SIZE
    return int(v) if v in PET_SIZES else DEFAULT_PET_SIZE


def pet_size(aid, table=None):
    """그 펫의 출력 크기 (px). 목록에 없는 펫도 기본 64"""
    a = (ANIMAL_BY_ID if table is None else table).get(aid)
    return clean_size(a.get("size")) if isinstance(a, dict) else DEFAULT_PET_SIZE


def load_animals(path=None):
    """동물 목록. animals/animals.json 이 있으면 그 목록을, 없으면 기본 20마리를 씁니다.
    json 모양: [{"id": "cat", "name": "고양이"}, {"id": "turtle", "name": "거북이", "weight": 0.1},
               {"id": "bear_moon", "name": "반달곰", "fps": {"walk": 10}, "frames": {"walk": 4}}, ...]
    id = animals 안의 폴더 이름, weight = 뽑힐 상대 가중치 (없으면 1, 작을수록 희귀)
    fps / frames = 스프라이트 시트용 선택 항목 (상태별 프레임 속도 / 프레임 수)
    size = 선택 항목, 출력 크기 (64 / 96 / 128, 없으면 64)
    path: 읽을 json (생략하면 resources/animals/animals.json)"""
    try:
        path = path or resource_path(os.path.join(ANIMAL_DIR, "animals.json"))
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            out, seen = [], set()
            for it in data:
                aid = str(it["id"])
                if aid not in seen:
                    seen.add(aid)
                    try:
                        wt = float(it.get("weight", 1))
                    except (TypeError, ValueError):
                        wt = 1.0
                    ent = {"id": aid, "name": str(it.get("name") or aid),
                           "weight": wt if wt > 0 else 1.0}
                    for key in ("frames", "fps"):       # 시트용 선택 항목: {"walk": 4, "idle": 8, "rest": 8}
                        if isinstance(it.get(key), dict):
                            ent[key] = {k: v for k, v in it[key].items()
                                        if k in SHEET_ROWS and isinstance(v, (int, float)) and v > 0}
                    if "size" in it:
                        ent["size"] = clean_size(it["size"])
                    out.append(ent)
            if out:
                return out
    except Exception:
        pass
    return [{"id": a, "name": n, "weight": 1.0} for a, n in DEFAULT_ANIMALS]


BUILTIN = load_animals()                    # 내장 펫 (animals.json)
ANIMALS = [dict(a, hidden=False) for a in BUILTIN]      # 지금 쓰는 목록 (내장 + 서버, merge 와 같은 모양)
ANIMAL_BY_ID = {a["id"]: a for a in ANIMALS}
_server = []                                # 마지막으로 합친 서버 펫 목록
_generation = 0


def generation():
    """목록을 바꿔 끼운 횟수 (그림 캐시가 비울 때를 알려고 봄)"""
    return _generation


def touch():
    """목록은 그대로이고 그림 파일만 바뀌었을 때(바꿔치기된 서버 그림을 다시 받음) 그림 캐시가 다시 읽도록 generation 만 올립니다"""
    global _generation
    _generation += 1
    return _generation


def _clean_entry(a):
    """항목 하나를 정리합니다 (id 는 글자, 이름이 없으면 id, 가중치는 0보다 큰 수). 다른 키는 그대로. 쓸 수 없으면 None"""
    if not isinstance(a, dict) or not a.get("id"):
        return None
    out = dict(a)
    out["id"] = str(a["id"])
    out["name"] = str(a.get("name") or out["id"])
    try:
        w = float(a.get("weight", 1))
    except (TypeError, ValueError):
        w = 1.0
    out["weight"] = w if w > 0 and w != float("inf") else 1.0
    if "size" in out:
        out["size"] = clean_size(out["size"])
    return out


def set_animals(entries):
    """동물 목록을 entries 로 그 자리에서 바꿔 끼웁니다 (ANIMALS / ANIMAL_BY_ID 는 같은 객체 그대로).
    같은 id 는 처음 것만 씁니다. 그림 캐시가 다시 읽도록 generation 을 올립니다."""
    global _generation
    out, seen = [], set()
    for a in entries:
        a = _clean_entry(a)
        if a is not None and a["id"] not in seen:
            seen.add(a["id"])
            out.append(a)
    ANIMALS[:] = out
    ANIMAL_BY_ID.clear()
    ANIMAL_BY_ID.update({a["id"]: a for a in out})
    _generation += 1
    return ANIMALS


def merge(builtin, server):
    """내장 펫 목록과 서버 펫 목록을 합칩니다. 내장 순서를 그대로 두고 같은 id 는 그 자리에서 서버 것으로 바꾸며
    (서버가 이김), 새 서버 펫은 뒤에 붙입니다. 내장 펫에는 "hidden": False 를 붙여 모양을 맞춥니다. 원래 목록은 그대로."""
    by_id = {a["id"]: a for a in server}
    out, seen = [], set()
    for a in builtin:
        aid = a.get("id")
        if aid in seen:
            continue
        seen.add(aid)
        out.append(dict(by_id[aid]) if aid in by_id else dict(a, hidden=bool(a.get("hidden", False))))
    for a in server:
        if a["id"] not in seen:
            seen.add(a["id"])
            out.append(dict(a))
    return out


def _signature(entries):
    return json.dumps([_clean_entry(a) for a in entries], ensure_ascii=False, sort_keys=True, default=str)


def server_animals():
    """마지막으로 합친 서버 펫 목록 (복사본)"""
    return [dict(a) for a in _server]


def apply_server(server):
    """서버 펫 목록(net.pets.PetCache.animals 모양)을 내장 펫과 합쳐 바꿔 끼웁니다.
    전과 같으면 아무것도 하지 않습니다. 바뀐(새로 생기거나, 고쳐지거나, 빠진) 서버 펫 id 목록을 돌려줍니다."""
    global _server
    server = [dict(a) for a in server if isinstance(a, dict) and a.get("id")]
    old = {a["id"]: _signature([a]) for a in _server}
    new = {a["id"]: _signature([a]) for a in server}
    changed = sorted(aid for aid in set(old) | set(new) if old.get(aid) != new.get(aid))
    if not changed and _signature(ANIMALS) == _signature(merge(BUILTIN, server)):
        return []
    _server = server
    set_animals(merge(BUILTIN, server))
    return changed or [a["id"] for a in server]


def gacha_pool(animals=None):
    """뽑기에 나올 펫 (숨긴 펫은 뺌)"""
    return [a for a in (ANIMALS if animals is None else animals) if not a.get("hidden")]


def visible_animals(owned, animals=None):
    """도감에 보일 펫: 숨기지 않은 펫 + 숨겼어도 이미 가진 펫. owned: {id: 마릿수}"""
    return [a for a in (ANIMALS if animals is None else animals)
            if not a.get("hidden") or owned.get(a["id"], 0) > 0]


def reload(path=None):
    """animals.json 을 다시 읽어 ANIMALS / ANIMAL_BY_ID 를 그 자리에서 다시 채웁니다 (디버그 창의 펫 관리가 부름).
    서버 펫을 받아 둔 게 있으면 다시 합칩니다 (서버가 이김).
    다른 모듈이 같은 목록·사전을 import 해 들고 있으므로 새 객체로 바꾸지 않고 내용만 바꿉니다."""
    BUILTIN[:] = load_animals(path)
    return set_animals(merge(BUILTIN, _server))
