"""쌀먹 - 펫(뽑기 동물) 관리 도구 (Qt 없음). 디버그 창의 펫 탭(ui/debug/)이 씁니다.
받은 GIF(또는 zip)를 resources/animals/<id>/<id>_<모션>_<크기>px.gif 로 옮기고 animals.json 을 고치는 일을 맡습니다.
- GIF 헤더 읽기, zip 풀기, 모션 짐작, 대기열(Board), id·가중치 검사는 콘텐츠 관리 창의 펫 탭도 쓰므로 core/petfiles.py 에 있고,
  여기서는 예전 이름 그대로 다시 내보냅니다 (devtools 는 exe 에서 빠짐)
- animals.json 읽고 쓰기(AnimalsJson): 항목 순서와 모양(들여쓰기 1칸, 한 줄로 쓴 항목은 한 줄로)을 그대로 둡니다
- 추가·수정·삭제: 동물 폴더(root, 보통 resources/animals)를 인자로 받아서 테스트는 임시 폴더로 시험합니다
- LocalPetStore: 펫 관리 화면(ui/windows/pets/)이 쓰는 저장할 곳 (core.petfiles.PetStore 모양)
- 출력 크기(이슈 #287): animals.json 항목의 선택 칸 "size" (96 / 128). 기본 64 는 적지 않습니다 (_set_size)
모든 함수는 화면에 그대로 보여 줄 수 있는 글로 PetError 를 냅니다."""
import json
import os
import re
import shutil

from ssalmeok.core.animals import DEFAULT_ANIMALS, DEFAULT_PET_SIZE, clean_size
from ssalmeok.core.petfiles import (ID_RE, MAX_GIF_BYTES, MOTION_NAMES, MOTION_WORDS, MOTIONS, Board,  # noqa: F401
                                    PetError, PetStore, check_id, clean_name, extract_zip, file_size_text, gif_info,
                                    gif_info_bytes, guess_motion, missing_motions, motion_files, parse_size,
                                    parse_weight, pet_files, read_sources, target_name)

JSON_NAME = "animals.json"
_read_sources = read_sources            # 예전 이름
_clean_name = clean_name


# ---------- animals.json ----------
class AnimalsJson:
    """animals.json 을 항목 단위로 다룹니다. 건드리지 않은 항목은 원래 글자를 그대로 쓰고,
    고친 항목은 원래 모양(여러 줄 / 한 줄)으로, 새 항목은 들여쓰기 1칸 여러 줄로 씁니다.
    items: [{"data": dict, "raw": 원래 글자 또는 None(새로 쓸 것), "line": 한 줄 모양인지}]"""

    def __init__(self, path):
        self.path = path
        self.items = []
        self.bom = ""
        self.newline = "\n"
        self.head = ""
        self.tail = ""

    @classmethod
    def load(cls, path):
        """파일을 읽습니다. 없으면 기본 20마리로 시작합니다 (게임이 파일이 없을 때 쓰는 목록과 같게). 깨졌으면 PetError."""
        doc = cls(path)
        if not os.path.exists(path):
            doc.items = [{"data": {"id": a, "name": n}, "raw": None, "line": False} for a, n in DEFAULT_ANIMALS]
            return doc
        try:
            with open(path, "rb") as f:
                text = f.read().decode("utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise PetError(f"{JSON_NAME} 을 읽지 못했어요 ({e.__class__.__name__})") from e
        if text.startswith("﻿"):
            doc.bom, text = "﻿", text[1:]
        if "\r\n" in text:
            doc.newline = "\r\n"
        dec = json.JSONDecoder()
        try:
            start = text.index("[")
            if text[:start].strip():
                raise ValueError("목록이 아님")
            doc.head = text[:start]
            pos = start + 1
            ws = re.compile(r"\s*")
            pos = ws.match(text, pos).end()
            if text[pos] != "]":
                while True:
                    obj, end = dec.raw_decode(text, pos)
                    if not isinstance(obj, dict) or "id" not in obj:
                        raise ValueError("항목 모양이 다름")
                    raw = text[pos:end]
                    doc.items.append({"data": obj, "raw": raw, "line": "\n" not in raw})
                    pos = ws.match(text, end).end()
                    if text[pos] == ",":
                        pos = ws.match(text, pos + 1).end()
                        continue
                    if text[pos] == "]":
                        break
                    raise ValueError("쉼표가 없음")
            doc.tail = text[pos + 1:]
            if doc.tail.strip():
                raise ValueError("뒤에 다른 글자가 있음")
        except (ValueError, IndexError) as e:
            raise PetError(f"{JSON_NAME} 모양이 달라 고치지 않았어요 ({e})") from e
        return doc

    def ids(self):
        return [str(it["data"]["id"]) for it in self.items]

    def find(self, aid):
        for it in self.items:
            if str(it["data"]["id"]) == aid:
                return it
        return None

    def add(self, data):
        self.items.append({"data": data, "raw": None, "line": False})

    def touch(self, item):
        """항목을 고쳤다고 표시합니다 (쓸 때 원래 모양으로 다시 만듦)."""
        item["raw"] = None

    def remove(self, aid):
        it = self.find(aid)
        if it is not None:
            self.items.remove(it)

    def render(self, item):
        if item["raw"] is not None:
            return item["raw"]
        if item["line"]:
            return json.dumps(item["data"], ensure_ascii=False)
        return json.dumps(item["data"], ensure_ascii=False, indent=1).replace("\n", self.newline + " ")

    def dumps(self):
        nl = self.newline
        body = ("," + nl).join(" " + self.render(it) for it in self.items)
        return self.bom + self.head + "[" + nl + body + (nl if self.items else "") + "]" + self.tail

    def save(self):
        """임시 파일에 쓴 뒤 바꿔 끼웁니다 (쓰다 끊겨도 원래 파일이 남게)."""
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(tmp, "wb") as f:
                f.write(self.dumps().encode("utf-8"))
            os.replace(tmp, self.path)
        except OSError as e:
            raise PetError(f"{JSON_NAME} 을 쓰지 못했어요 ({e.strerror or e.__class__.__name__})") from e


def json_path(root):
    return os.path.join(root, JSON_NAME)


def load_json(root):
    return AnimalsJson.load(json_path(root))


def pet_rows(root):
    """목록 화면용: animals.json 순서대로 [{"id", "name", "weight", "size", "files": pet_files 결과}]"""
    rows = []
    for it in load_json(root).items:
        d = it["data"]
        aid = str(d["id"])
        rows.append({"id": aid, "name": str(d.get("name") or aid), "weight": d.get("weight", 1),
                     "size": clean_size(d.get("size")), "files": pet_files(root, aid)})
    return rows


# ---------- 추가 / 수정 / 삭제 ----------
def _write_motion(folder, aid, motion, data, info):
    """그 모션의 예전 파일(크기 표시가 달라도)을 지우고 새 파일을 씁니다. 쓴 경로."""
    for old in motion_files(folder, aid, motion):
        os.remove(old)
    path = os.path.join(folder, target_name(aid, motion, info["width"]))
    with open(path, "wb") as f:
        f.write(data)
    return path


def _set_weight(data, weight):
    if weight == 1:
        data.pop("weight", None)                # 기본값 1 은 적지 않음 (원래 항목들과 같게)
    else:
        data["weight"] = weight


def _set_size(data, size):
    """animals.json 항목의 출력 크기. None 이면 그대로, 기본 64 는 적지 않음 (원래 항목들과 같게)"""
    if size is None:
        return
    if size == DEFAULT_PET_SIZE:
        data.pop("size", None)
    else:
        data["size"] = size


def plan_add(root, aid, sources):
    """새 펫을 저장하면 생길 파일: [(모션, 원본 경로, 저장할 경로)]. 확인만 하고 쓰지 않습니다."""
    out = []
    for m in MOTIONS:
        src = sources.get(m)
        if src is not None:
            info = gif_info(src)
            out.append((m, src, os.path.join(root, aid, target_name(aid, m, info["width"]))))
    return out


def add_pet(root, aid, name, weight, sources, size=None):
    """새 펫을 추가합니다. sources: {모션: GIF 경로} (세 모션 모두 필요). size: 출력 크기 (None·64 면 적지 않음).
    성공하면 animals.json 에 넣은 항목(dict)."""
    doc = load_json(root)
    err = check_id(aid, set(doc.ids()))
    if err:
        raise PetError(err)
    name = _clean_name(name)
    weight = parse_weight(weight)
    size = parse_size(size)
    missing = missing_motions(sources)
    if missing:
        raise PetError(f"새 펫은 세 모션이 모두 있어야 해요 (빠짐: {', '.join(missing)})")
    got = _read_sources(sources)
    folder = os.path.join(root, aid)
    if os.path.exists(folder):
        raise PetError(f"resources/animals/{aid} 폴더가 이미 있어요. 지우거나 다른 코드값을 써 주세요")
    try:
        os.makedirs(folder)
        for m in MOTIONS:
            _write_motion(folder, aid, m, *got[m])
        data = {"id": aid, "name": name}
        _set_weight(data, weight)
        _set_size(data, size)
        doc.add(data)
        doc.save()
    except Exception as e:
        shutil.rmtree(folder, ignore_errors=True)       # 반쯤 만든 폴더를 남기지 않음
        if isinstance(e, PetError):
            raise
        raise PetError(f"저장하지 못했어요 ({getattr(e, 'strerror', None) or e.__class__.__name__})") from e
    return data


def _rename_files(folder, old, new):
    """폴더 안에서 <old>_ 로 시작하는 파일 이름을 <new>_ 로. [(새 이름, 예전 이름)]"""
    done = []
    for n in sorted(os.listdir(folder)):
        if n.startswith(old + "_") and os.path.isfile(os.path.join(folder, n)):
            renamed = new + n[len(old):]
            os.rename(os.path.join(folder, n), os.path.join(folder, renamed))
            done.append((renamed, n))
    return done


def update_pet(root, old_id, new_id, name, weight, sources=None, size=None):
    """펫을 고칩니다. 이름·가중치·출력 크기(size, None 이면 그대로)를 바꾸고, sources({모션: GIF 경로})에 있는 모션만 파일을 바꿉니다.
    new_id 가 다르면 폴더와 <id>_ 로 시작하는 파일 이름, animals.json 항목의 id 도 바꿉니다
    (fps / frames 같은 다른 키와 항목 순서는 그대로). 고친 항목(dict)을 돌려줍니다."""
    sources = sources or {}
    doc = load_json(root)
    item = doc.find(old_id)
    if item is None:
        raise PetError(f"'{old_id}' 펫이 {JSON_NAME} 에 없어요")
    new_id = new_id or old_id
    if new_id != old_id:
        err = check_id(new_id, set(doc.ids()) - {old_id})
        if err:
            raise PetError(err)
    name = _clean_name(name)
    weight = parse_weight(weight)
    size = parse_size(size)
    got = _read_sources(sources)
    old_folder = os.path.join(root, old_id)
    folder = os.path.join(root, new_id)
    if new_id != old_id:
        if os.path.exists(folder):
            raise PetError(f"resources/animals/{new_id} 폴더가 이미 있어요")
        if os.path.isdir(old_folder):
            renamed = _rename_files(old_folder, old_id, new_id)
            try:
                os.rename(old_folder, folder)
            except OSError as e:
                for now, was in renamed:                 # 폴더를 못 옮겼으면 파일 이름도 되돌림
                    try:
                        os.rename(os.path.join(old_folder, now), os.path.join(old_folder, was))
                    except OSError:
                        pass
                raise PetError(f"폴더 이름을 바꾸지 못했어요 ({e.strerror or e.__class__.__name__}). "
                               "그림을 쓰는 프로그램이 있으면 닫고 다시 해 주세요") from e
    try:
        if got:
            os.makedirs(folder, exist_ok=True)
        for m in MOTIONS:
            if m in got:
                _write_motion(folder, new_id, m, *got[m])
    except OSError as e:
        raise PetError(f"그림 파일을 바꾸지 못했어요 ({e.strerror or e.__class__.__name__})") from e
    data = item["data"]
    data["id"] = new_id                                  # 키 순서는 그대로 (id 자리에 새 값)
    data["name"] = name
    _set_weight(data, weight)
    _set_size(data, size)
    doc.touch(item)
    doc.save()
    return data


def delete_pet(root, aid, trash):
    """펫 폴더를 trash(경로) -> 성공 여부 로 보내고(디버그 창은 휴지통으로 보냄) animals.json 에서 항목을 지웁니다."""
    doc = load_json(root)
    if doc.find(aid) is None:
        raise PetError(f"'{aid}' 펫이 {JSON_NAME} 에 없어요")
    folder = os.path.join(root, aid)
    if os.path.isdir(folder) and not trash(folder):
        raise PetError("폴더를 휴지통으로 보내지 못했어요. 그림을 쓰는 프로그램이 있으면 닫고 다시 해 주세요")
    doc.remove(aid)
    doc.save()


# ---------- 저장할 곳: resources/animals ----------
class LocalPetStore(PetStore):
    """resources/animals 와 animals.json 을 직접 고치는 저장할 곳 (디버그 창의 펫 탭).
    root: 펫 폴더를 돌려주는 함수 (부를 때마다 물어서 테스트가 바꿔 끼울 수 있게)
    trash: 폴더를 휴지통으로 보내는 함수 (경로) -> 성공 여부"""
    title = "resources/animals"

    def __init__(self, root, trash):
        self._root = root
        self._trash = trash

    @property
    def root(self):
        return self._root() if callable(self._root) else self._root

    def where(self, aid):
        return f"resources/animals/{aid}/"

    def list(self):
        rows = pet_rows(self.root)
        for r in rows:
            r["hidden"] = False
            r["note"] = ""
        return rows

    def get(self, aid):
        root = self.root
        it = load_json(root).find(aid)
        if it is None:
            raise PetError(f"'{aid}' 펫이 {JSON_NAME} 에 없어요")
        d = it["data"]
        return {"id": aid, "name": str(d.get("name") or aid), "weight": d.get("weight", 1), "hidden": False,
                "size": clean_size(d.get("size")), "files": pet_files(root, aid), "note": ""}

    def add(self, aid, name, weight, sources, size=None):
        return add_pet(self.root, aid, name, weight, sources, size)

    def update(self, old_id, new_id, name, weight, sources, size=None):
        return update_pet(self.root, old_id, new_id, name, weight, sources, size)

    def delete(self, aid):
        delete_pet(self.root, aid, self._trash)
