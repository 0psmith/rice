"""쌀먹 - 뽑기 동물 목록. resources/animals/animals.json 이 있으면 그 목록을, 없으면 기본 20마리를 씁니다."""
import json
import os

from ssalmeok.paths import resource_path

ANIMAL_DIR = "animals"          # animals/<id>/<id>_idle_32px.gif (_walk_, _rest_ 도 같은 폴더)
# 스프라이트 시트: animals/<id>/<id>_sheet.png (animals/<id>_sheet.png 도 가능). 있으면 GIF 대신 시트를 씁니다.
#   위에서부터 1행 걷기(walk), 2행 멈춤(idle), 3행 쉬기(rest). 가로로 프레임이 이어지고 프레임은 정사각형(높이/3).
#   행마다 비어 있는 뒤쪽 칸은 자동으로 빼므로 프레임 수는 안 적어도 됩니다 (필요하면 animals.json의 "frames"로 지정).
SHEET_ROWS = ("walk", "idle", "rest")

DEFAULT_ANIMALS = [
    ("bear_moon", "반달곰"), ("bear_polar", "북극곰"), ("beaver", "비버"), ("cat", "고양이"),
    ("dog", "강아지"), ("eagle", "독수리"), ("fox", "여우"), ("giraffe", "기린"),
    ("hamster", "햄스터"), ("hedgehog", "고슴도치"), ("hippo", "하마"), ("lion", "사자"),
    ("meerkat", "미어캣"), ("peacock", "공작"), ("pigeon", "비둘기"), ("rabbit", "토끼"),
    ("raccoon", "너구리"), ("squirrel", "다람쥐"), ("tiger", "호랑이"), ("unicorn", "유니콘"),
]


def load_animals(path=None):
    """동물 목록. animals/animals.json 이 있으면 그 목록을, 없으면 기본 20마리를 씁니다.
    json 모양: [{"id": "cat", "name": "고양이"}, {"id": "turtle", "name": "거북이", "weight": 0.1},
               {"id": "bear_moon", "name": "반달곰", "fps": {"walk": 10}, "frames": {"walk": 4}}, ...]
    id = animals 안의 폴더 이름, weight = 뽑힐 상대 가중치 (없으면 1, 작을수록 희귀)
    fps / frames = 스프라이트 시트용 선택 항목 (상태별 프레임 속도 / 프레임 수)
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
                    out.append(ent)
            if out:
                return out
    except Exception:
        pass
    return [{"id": a, "name": n, "weight": 1.0} for a, n in DEFAULT_ANIMALS]


ANIMALS = load_animals()
ANIMAL_BY_ID = {a["id"]: a for a in ANIMALS}


def reload(path=None):
    """animals.json 을 다시 읽어 ANIMALS / ANIMAL_BY_ID 를 그 자리에서 다시 채웁니다 (디버그 창의 펫 관리가 부름).
    다른 모듈이 같은 목록·사전을 import 해 들고 있으므로 새 객체로 바꾸지 않고 내용만 바꿉니다."""
    fresh = load_animals(path)
    ANIMALS[:] = fresh
    ANIMAL_BY_ID.clear()
    ANIMAL_BY_ID.update({a["id"]: a for a in fresh})
    return ANIMALS
