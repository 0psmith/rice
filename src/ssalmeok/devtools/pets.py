"""쌀먹 - 펫(뽑기 동물) 관리 도구 (Qt 없음). 디버그 창의 펫 탭(ui/debug/)이 씁니다.
받은 GIF(또는 zip)를 resources/animals/<id>/<id>_<모션>_<크기>px.gif 로 옮기고 animals.json 을 고치는 일을 맡습니다.
- GIF 헤더 읽기(가로·세로, 프레임 수), zip 풀기, 파일 이름으로 모션 짐작, id·가중치 검사
- 대기열과 모션 칸 배치(Board): 화면 없이 확인할 수 있게 여기에 둡니다
- animals.json 읽고 쓰기(AnimalsJson): 항목 순서와 모양(들여쓰기 1칸, 한 줄로 쓴 항목은 한 줄로)을 그대로 둡니다
- 추가·수정·삭제: 동물 폴더(root, 보통 resources/animals)를 인자로 받아서 테스트는 임시 폴더로 시험합니다
모든 함수는 화면에 그대로 보여 줄 수 있는 글로 PetError 를 냅니다."""
import json
import os
import re
import shutil
import struct
import zipfile

from ssalmeok.core.animals import DEFAULT_ANIMALS

MOTIONS = ("walk", "idle", "rest")                      # 저장 순서이자 모션 칸 순서
MOTION_NAMES = {"walk": "걷기", "idle": "멈춤", "rest": "쉬기"}
JSON_NAME = "animals.json"
ID_RE = re.compile(r"^[a-z0-9_]+$")
MAX_GIF_BYTES = 20 * 1024 * 1024                        # zip 안에서 이보다 큰 파일은 꺼내지 않음

# 파일 이름에 이 낱말이 있으면 그 모션 칸에 먼저 넣어 둡니다. 영어 낱말은 앞에 다른 영문자가 붙지 않았을 때만
# (forest 의 rest 같은 것은 안 침). 뒤에는 붙어도 됨 (walking, sitting).
MOTION_WORDS = {
    "walk": ("walk", "run", "move", "걷", "걸음", "이동", "달리", "뛰"),
    "idle": ("idle", "stand", "wait", "멈", "대기", "서있", "서 있"),
    "rest": ("rest", "sleep", "sit", "nap", "lie", "쉬", "잠", "앉", "눕", "누워"),
}


class PetError(Exception):
    """화면에 그대로 보여 줄 수 있는 실패 이유"""


# ---------- GIF 헤더 ----------
def gif_info_bytes(data):
    """GIF 내용에서 {"width", "height", "frames"} 를 읽습니다. 크기는 헤더(논리 화면)의 가로·세로이고,
    프레임 수는 이미지 묶음(0x2C) 수입니다. 확장 묶음(0x21)과 그림 데이터는 하위 블록 길이를 따라 건너뜁니다.
    끝이 잘린 파일은 온전히 읽은 프레임까지만 셉니다 (하나도 없으면 PetError)."""
    if len(data) < 13 or data[:6] not in (b"GIF87a", b"GIF89a"):
        raise PetError("GIF 파일이 아니에요")
    width, height = struct.unpack_from("<HH", data, 6)
    if width <= 0 or height <= 0:
        raise PetError("GIF 크기가 0이에요")
    n = len(data)
    pos = 13
    flags = data[10]
    if flags & 0x80:                                    # 전역 색 표
        pos += 3 * (2 << (flags & 7))

    def skip_blocks(p):
        """하위 블록들(길이 1바이트 + 내용)을 길이 0 블록까지 건너뜁니다. 잘렸으면 None."""
        while p < n:
            size = data[p]
            p += 1
            if size == 0:
                return p
            p += size
        return None

    frames = 0
    while pos < n:
        kind = data[pos]
        pos += 1
        if kind == 0x3B:                                # 끝
            break
        if kind == 0x21:                                # 확장 (그래픽 제어, 주석, NETSCAPE 반복 등)
            pos = skip_blocks(pos + 1)                  # 종류 1바이트 다음부터 하위 블록
        elif kind == 0x2C:                              # 이미지 묶음 = 프레임 하나
            if pos + 9 > n:
                break
            local = data[pos + 8]
            pos += 9
            if local & 0x80:                            # 지역 색 표
                pos += 3 * (2 << (local & 7))
            pos = skip_blocks(pos + 1)                  # LZW 최소 코드 크기 1바이트 다음부터 그림 데이터
            if pos is not None:
                frames += 1
        else:
            break                                       # 모르는 묶음: 여기까지만 읽음
        if pos is None:
            break
    if frames == 0:
        raise PetError("GIF 안에 그림이 없거나 파일이 깨졌어요")
    return {"width": width, "height": height, "frames": frames}


def gif_info(path):
    """GIF 파일의 {"width", "height", "frames"}. 읽지 못하면 PetError."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise PetError(f"파일을 읽지 못했어요 ({e.strerror or e.__class__.__name__})") from e
    return gif_info_bytes(data)


# ---------- zip ----------
def _member_name(info):
    """zip 안의 이름. UTF-8 표시가 없는 이름은 윈도우 압축(cp949)일 수 있어 한글을 되살려 봅니다."""
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        return name.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def _unique_path(folder, name):
    stem, ext = os.path.splitext(name)
    path = os.path.join(folder, name)
    i = 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem}_{i}{ext}")
        i += 1
    return path


def extract_zip(zip_path, dest):
    """zip 안의 GIF를 모두 dest 폴더에 꺼냅니다 (하위 폴더 안의 것도). __MACOSX, ._ 로 시작하는 파일, GIF가 아닌 파일은
    건너뜁니다. 꺼낸 파일은 dest 바로 아래에 이름이 겹치지 않게 둡니다 (zip 안의 경로로 밖에 쓰지 않음).
    [{"path": 꺼낸 파일, "name": zip 안의 경로}] (zip 안 순서). zip이 아니면 PetError."""
    out = []
    try:
        with zipfile.ZipFile(zip_path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                parts = [p for p in re.split(r"[\\/]+", _member_name(info)) if p not in ("", ".", "..")]
                if not parts or "__MACOSX" in parts or parts[-1].startswith("._"):
                    continue
                if not parts[-1].lower().endswith(".gif") or info.file_size > MAX_GIF_BYTES:
                    continue
                os.makedirs(dest, exist_ok=True)
                path = _unique_path(dest, parts[-1])
                with zf.open(info) as src, open(path, "wb") as f:
                    shutil.copyfileobj(src, f)
                out.append({"path": path, "name": "/".join(parts)})
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError) as e:
        raise PetError(f"zip 을 풀지 못했어요 ({e.__class__.__name__})") from e
    except OSError as e:
        raise PetError(f"zip 을 풀지 못했어요 ({e.strerror or e.__class__.__name__})") from e
    return out


# ---------- 모션 짐작 ----------
def _hits(text):
    low = text.lower()
    found = []
    for motion, words in MOTION_WORDS.items():
        for w in words:
            pat = (r"(?<![a-z])" + re.escape(w)) if w.isascii() else re.escape(w)
            if re.search(pat, low):
                found.append(motion)
                break
    return found


def guess_motion(name):
    """파일 이름(또는 zip 안 경로)으로 모션을 짐작합니다. 'walk' / 'idle' / 'rest', 모르겠거나 여럿이면 None.
    파일 이름에서 먼저 찾고, 없으면 폴더 이름까지 봅니다."""
    base = os.path.splitext(re.split(r"[\\/]", name)[-1])[0]
    for text in (base, os.path.splitext(name)[0]):
        found = _hits(text)
        if len(found) == 1:
            return found[0]
        if found:
            return None
    return None


class Board:
    """편집기의 대기열과 모션 칸 세 개. 항목은 키(아무 값)로만 다룹니다.
    queue: 대기열 키 목록 / slots: {모션: 키 또는 None}"""

    def __init__(self):
        self.queue = []
        self.slots = dict.fromkeys(MOTIONS)

    def add(self, key, name):
        """새 항목. 이름으로 짐작한 모션 칸이 비어 있으면 그 칸에, 아니면 대기열에 넣습니다. 들어간 곳을 돌려줌."""
        motion = guess_motion(name)
        if motion is not None and self.slots[motion] is None:
            self.slots[motion] = key
            return motion
        self.queue.append(key)
        return "queue"

    def where(self, key):
        """'queue', 모션 이름, 또는 None(없음)"""
        if key in self.queue:
            return "queue"
        for m, k in self.slots.items():
            if k == key:
                return m
        return None

    def _take(self, key):
        src = self.where(key)
        if src == "queue":
            self.queue.remove(key)
        elif src is not None:
            self.slots[src] = None
        return src

    def move(self, key, dest):
        """항목을 'queue' 나 모션 칸으로 옮깁니다. 칸에 이미 있던 것은 옮긴 항목이 있던 칸으로 바꾸고
        (대기열에서 왔으면 대기열 끝으로). 옮겼으면 True."""
        src = self.where(key)
        if src is None or src == dest or (dest != "queue" and dest not in self.slots):
            return False
        self._take(key)
        if dest == "queue":
            self.queue.append(key)
            return True
        occupant = self.slots[dest]
        self.slots[dest] = key
        if occupant is not None:
            if src == "queue":
                self.queue.append(occupant)
            else:
                self.slots[src] = occupant
        return True

    def remove(self, key):
        self._take(key)

    def placed(self):
        """{모션: 키} (칸에 들어 있는 것만)"""
        return {m: k for m, k in self.slots.items() if k is not None}


# ---------- id / 가중치 / 파일 이름 ----------
def check_id(aid, taken):
    """id 검사. 괜찮으면 빈 글자, 아니면 이유. taken: 이미 쓰는 id 들 (수정 중인 펫 자신은 빼고 넘김)"""
    if not aid:
        return "코드값(id)을 적어 주세요"
    if not ID_RE.match(aid):
        return "코드값은 영문 소문자, 숫자, _ 만 쓸 수 있어요"
    if aid in taken:
        return f"'{aid}' 는 이미 있는 코드값이에요"
    return ""


def parse_weight(text):
    """가중치 글자를 숫자로. 비어 있으면 1. 0보다 큰 유한한 수가 아니면 PetError. 정수면 int (json 에 1.0 대신 1)"""
    text = str(text).strip()
    if not text:
        return 1
    try:
        x = float(text)
    except ValueError:
        raise PetError("가중치는 숫자로 적어 주세요 (예: 1, 0.5)") from None
    if not (x > 0 and x != float("inf")):
        raise PetError("가중치는 0보다 큰 수여야 해요")
    return int(x) if x.is_integer() else x


def target_name(aid, motion, width):
    """저장할 파일 이름: <id>_<모션>_<가로>px.gif"""
    return f"{aid}_{motion}_{int(width)}px.gif"


def motion_files(folder, aid, motion):
    """폴더 안의 그 모션 GIF들 (<id>_<모션>_<숫자>px.gif). 32px 이 먼저, 나머지는 이름 순."""
    if not os.path.isdir(folder):
        return []
    pat = re.compile(rf"^{re.escape(aid)}_{motion}_(\d+)px\.gif$", re.IGNORECASE)
    names = sorted(n for n in os.listdir(folder) if pat.match(n))
    names.sort(key=lambda n: pat.match(n).group(1) != "32")      # 게임(ui/main/animals.gif_path)과 같은 순서
    return [os.path.join(folder, n) for n in names]


def pet_files(root, aid):
    """펫 폴더의 그림 파일. {"walk": 경로 또는 None, "idle": ..., "rest": ..., "sheet": 경로 또는 None}
    시트(<id>_sheet.png)가 있으면 게임은 GIF보다 시트를 먼저 씁니다."""
    folder = os.path.join(root, aid)
    out = {m: (motion_files(folder, aid, m) or [None])[0] for m in MOTIONS}
    sheet = None
    for path in (os.path.join(folder, f"{aid}_sheet.png"), os.path.join(root, f"{aid}_sheet.png")):
        if os.path.isfile(path):
            sheet = path
            break
    out["sheet"] = sheet
    return out


def file_size_text(path):
    """'2.1KB' 처럼 (읽지 못하면 빈 글자)"""
    try:
        n = os.path.getsize(path)
    except OSError:
        return ""
    return f"{n}B" if n < 1024 else f"{n / 1024:.1f}KB" if n < 1024 * 1024 else f"{n / 1048576:.1f}MB"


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
    """목록 화면용: animals.json 순서대로 [{"id", "name", "weight", "files": pet_files 결과}]"""
    rows = []
    for it in load_json(root).items:
        d = it["data"]
        aid = str(d["id"])
        rows.append({"id": aid, "name": str(d.get("name") or aid), "weight": d.get("weight", 1),
                     "files": pet_files(root, aid)})
    return rows


# ---------- 추가 / 수정 / 삭제 ----------
def _read_sources(sources):
    """{모션: 원본 경로} -> {모션: (내용, gif 정보)}. 쓰기 전에 모두 읽어 둡니다
    (원본이 바꿀 파일 자신이어도 지우기 전에 읽어 두어 안전하게)."""
    out = {}
    for m, path in sources.items():
        if path is None:
            continue
        if m not in MOTIONS:
            raise PetError(f"모르는 모션이에요: {m}")
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            raise PetError(f"{MOTION_NAMES[m]} 파일을 읽지 못했어요 ({e.strerror or e.__class__.__name__})") from e
        try:
            info = gif_info_bytes(data)
        except PetError as e:
            raise PetError(f"{MOTION_NAMES[m]}: {e}") from None
        out[m] = (data, info)
    return out


def _write_motion(folder, aid, motion, data, info):
    """그 모션의 예전 파일(크기 표시가 달라도)을 지우고 새 파일을 씁니다. 쓴 경로."""
    for old in motion_files(folder, aid, motion):
        os.remove(old)
    path = os.path.join(folder, target_name(aid, motion, info["width"]))
    with open(path, "wb") as f:
        f.write(data)
    return path


def _clean_name(name):
    name = str(name or "").strip()
    if not name:
        raise PetError("이름을 적어 주세요")
    return name


def _set_weight(data, weight):
    if weight == 1:
        data.pop("weight", None)                # 기본값 1 은 적지 않음 (원래 항목들과 같게)
    else:
        data["weight"] = weight


def plan_add(root, aid, sources):
    """새 펫을 저장하면 생길 파일: [(모션, 원본 경로, 저장할 경로)]. 확인만 하고 쓰지 않습니다."""
    out = []
    for m in MOTIONS:
        src = sources.get(m)
        if src is not None:
            info = gif_info(src)
            out.append((m, src, os.path.join(root, aid, target_name(aid, m, info["width"]))))
    return out


def add_pet(root, aid, name, weight, sources):
    """새 펫을 추가합니다. sources: {모션: GIF 경로} (세 모션 모두 필요). 성공하면 animals.json 에 넣은 항목(dict)."""
    doc = load_json(root)
    err = check_id(aid, set(doc.ids()))
    if err:
        raise PetError(err)
    name = _clean_name(name)
    weight = parse_weight(weight)
    missing = [MOTION_NAMES[m] for m in MOTIONS if sources.get(m) is None]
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


def update_pet(root, old_id, new_id, name, weight, sources=None):
    """펫을 고칩니다. 이름·가중치를 바꾸고, sources({모션: GIF 경로})에 있는 모션만 파일을 바꿉니다.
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
