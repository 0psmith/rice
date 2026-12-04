"""쌀먹 - 서버 펫 목록 받기, 그림 캐시, 내장 펫과 합치기 (화면과 무관).
- pets 표(익명도 읽기 가능)를 받아 rev 가 바뀐 펫의 GIF 만 공개 버킷 pets 에서 받아 <저장 폴더>/pets/<경로> 에 둡니다.
  받은 GIF 는 헤더(가로·세로, 프레임 수)를 확인하고, 펫 하나의 모션이 모두 받아졌을 때만 캐시 목록(pets/index.json)에 적습니다.
- 서버에 닿지 않으면 캐시 목록 그대로 씁니다 (오프라인).
- merge_animals: 내장 펫(core.animals 모양)과 서버 펫을 합칩니다. id 가 같으면 서버 펫이 이깁니다.
  hidden 펫은 "hidden": True 로 남깁니다 (이미 가진 사람에게는 보이고, 뽑기에서만 빠져야 함 - core 쪽 처리 필요).
  서버 펫 항목에는 그림 파일의 절대 경로 "files": {모션: 경로} 와 폴더 "dir" 가 붙습니다.
GIF 헤더 읽기는 devtools/pets.py 와 같은 방식이지만, devtools 는 exe 에서 빠지므로 여기에 따로 둡니다."""
import json
import os
import re
import struct
import time

from ssalmeok.net.client import NetError, OnlineError

BUCKET = "pets"
TABLE = "pets"
COLUMNS = "id,name,weight,status,fps,motions,rev,updated_at"
CACHE_DIR = "pets"
INDEX_NAME = "index.json"
INDEX_VERSION = 1
MOTIONS = ("walk", "idle", "rest")
ACTIVE, HIDDEN = "active", "hidden"
ID_RE = re.compile(r"^[a-z0-9_]+$")
FILE_RE = re.compile(r"^[A-Za-z0-9_.-]+\.gif$")
MAX_GIF_BYTES = 2 * 1024 * 1024         # 펫 GIF 하나의 최대 크기 (보통 수 KB)
MAX_GIF_SIDE = 512                      # 가로·세로 최대(px)


class PetCacheError(OnlineError):
    """받은 펫 그림이 올바르지 않음"""


# ---------- GIF 헤더 ----------
def gif_info_bytes(data):
    """GIF 내용의 {"width", "height", "frames"} (devtools/pets.py 의 같은 이름 함수와 같은 규칙). 아니면 PetCacheError"""
    if len(data) < 13 or data[:6] not in (b"GIF87a", b"GIF89a"):
        raise PetCacheError("GIF 파일이 아니에요")
    width, height = struct.unpack_from("<HH", data, 6)
    if width <= 0 or height <= 0:
        raise PetCacheError("GIF 크기가 0이에요")
    n = len(data)
    pos = 13
    flags = data[10]
    if flags & 0x80:
        pos += 3 * (2 << (flags & 7))

    def skip_blocks(p):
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
        if kind == 0x3B:
            break
        if kind == 0x21:
            pos = skip_blocks(pos + 1)
        elif kind == 0x2C:
            if pos + 9 > n:
                break
            local = data[pos + 8]
            pos += 9
            if local & 0x80:
                pos += 3 * (2 << (local & 7))
            pos = skip_blocks(pos + 1)
            if pos is not None:
                frames += 1
        else:
            break
        if pos is None:
            break
    if frames == 0:
        raise PetCacheError("GIF 안에 그림이 없거나 파일이 깨졌어요")
    return {"width": width, "height": height, "frames": frames}


def check_gif(data):
    """펫 GIF 로 쓸 수 있는지 확인하고 헤더 정보를 돌려줍니다"""
    if len(data) > MAX_GIF_BYTES:
        raise PetCacheError("GIF 파일이 너무 커요")
    info = gif_info_bytes(data)
    if info["width"] > MAX_GIF_SIDE or info["height"] > MAX_GIF_SIDE:
        raise PetCacheError("GIF 그림이 너무 커요")
    return info


# ---------- 서버 행 ----------
def _pos_int(v, default):
    try:
        n = int(v)
    except (TypeError, ValueError, OverflowError):
        return default
    return n if n > 0 else default


def safe_path(aid, path):
    """서버가 준 파일 경로가 <id>/<파일>.gif 모양이면 그 경로, 아니면 None (캐시 폴더 밖에 쓰지 않게)"""
    if not isinstance(path, str):
        return None
    parts = path.split("/")
    if len(parts) != 2 or parts[0] != aid or not FILE_RE.match(parts[1]) or parts[1].startswith("."):
        return None
    return path


def parse_row(row):
    """pets 행 하나를 정리합니다. 쓸 수 없는 행(id 모양이 이상함, 쓸 모션이 없음)이면 None.
    {"id", "name", "weight", "status", "fps", "rev", "updated_at", "motions": {모션: {"path", "size", "frames"}}}"""
    if not isinstance(row, dict):
        return None
    aid = row.get("id")
    if not isinstance(aid, str) or not ID_RE.match(aid):
        return None
    motions = {}
    raw = row.get("motions") if isinstance(row.get("motions"), dict) else {}
    for m in MOTIONS:
        it = raw.get(m)
        if not isinstance(it, dict):
            continue
        path = safe_path(aid, it.get("path"))
        if path:
            motions[m] = {"path": path, "size": _pos_int(it.get("size"), 32), "frames": _pos_int(it.get("frames"), 0)}
    if not motions:
        return None
    try:
        weight = float(row.get("weight", 1))
    except (TypeError, ValueError):
        weight = 1.0
    return {"id": aid, "name": str(row.get("name") or aid), "weight": weight if weight > 0 else 1.0,
            "status": HIDDEN if row.get("status") == HIDDEN else ACTIVE,
            "fps": _pos_int(row.get("fps"), 0), "rev": _pos_int(row.get("rev"), 0),
            "updated_at": row.get("updated_at"), "motions": motions}


def plan_sync(pets, index, exists=os.path.exists, root=""):
    """받아야 할 펫 id 목록 (순수 판단). 캐시에 없거나, rev 가 다르거나, 모션 경로가 바뀌었거나, 파일이 없어진 펫.
    pets: parse_row 결과 목록, index: 캐시 목록의 "pets" dict"""
    need = []
    for p in pets:
        old = index.get(p["id"])
        if (not isinstance(old, dict) or old.get("rev") != p["rev"]
                or old.get("files") != {m: it["path"] for m, it in p["motions"].items()}
                or not all(exists(os.path.join(root, *path.split("/"))) for path in old["files"].values())):
            need.append(p["id"])
    return need


def to_animal(entry, root):
    """캐시 목록 항목 -> core.animals 모양 항목 (+ hidden, dir, files)"""
    files = {m: os.path.join(root, *path.split("/")) for m, path in entry.get("files", {}).items()}
    out = {"id": entry["id"], "name": entry.get("name") or entry["id"], "weight": float(entry.get("weight") or 1.0),
           "hidden": entry.get("status") == HIDDEN or bool(entry.get("gone")),
           "dir": os.path.join(root, entry["id"]), "files": files, "server": True}
    fps = entry.get("fps")
    if isinstance(fps, int) and fps > 0:
        out["fps"] = {m: fps for m in files}
    frames = {m: n for m, n in (entry.get("frames") or {}).items() if isinstance(n, int) and n > 0}
    if frames:
        out["frames"] = frames
    return out


def merge_animals(builtin, server):
    """내장 펫 목록과 서버 펫 목록을 합칩니다. 내장 순서를 그대로 두고 같은 id 는 그 자리에서 서버 것으로 바꾸며,
    새 서버 펫은 뒤에 붙입니다. 내장 펫에는 "hidden": False 를 붙여 모양을 맞춥니다."""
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


def gacha_pool(animals):
    """뽑기에 나올 펫만 (hidden 뺌)"""
    return [a for a in animals if not a.get("hidden")]


# ---------- 캐시 ----------
class PetCache:
    """<save_dir>/pets 아래의 서버 펫 그림과 목록. client 는 익명으로도 됩니다 (pets 표와 버킷은 공개 읽기)."""

    def __init__(self, save_dir, client):
        self.root = os.path.join(save_dir, CACHE_DIR)
        self.client = client

    @property
    def index_path(self):
        return os.path.join(self.root, INDEX_NAME)

    def load_index(self):
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("pets"), dict):
                return d
        except (OSError, ValueError):
            pass
        return {"version": INDEX_VERSION, "pets": {}}

    def _save_index(self, index):
        index = dict(index, version=INDEX_VERSION)
        os.makedirs(self.root, exist_ok=True)
        tmp = self.index_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.index_path)

    def fetch_rows(self):
        """서버의 pets 행 (정리 전)"""
        return self.client.select(TABLE, COLUMNS, order="id.asc")

    def _download_pet(self, p):
        """펫 하나의 모션 GIF 를 모두 받아 확인한 뒤 제자리에 둡니다. {모션: 프레임 수}. 하나라도 실패하면 예외(아무것도 안 바꿈)"""
        got = {}
        for m, it in p["motions"].items():
            data = self.client.download(BUCKET, it["path"], public=True)
            info = check_gif(data)
            got[m] = (it["path"], data, info["frames"])
        for m, (path, data, _) in got.items():
            dest = os.path.join(self.root, *path.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            part = dest + ".part"
            with open(part, "wb") as f:
                f.write(data)
            os.replace(part, dest)
        return {m: frames for m, (_, _, frames) in got.items()}

    def sync(self, rows=None, now=None):
        """서버 목록과 캐시를 맞춥니다. rows 를 주지 않으면 서버에서 받습니다.
        서버에 닿지 않으면 캐시는 그대로 두고 {"offline": True, ...}.
        돌려주는 값: {"offline", "updated": [id], "failed": {id: 이유}, "gone": [id]}"""
        index = self.load_index()
        result = {"offline": False, "updated": [], "failed": {}, "gone": []}
        if rows is None:
            try:
                rows = self.fetch_rows()
            except NetError:
                result["offline"] = True
                return result
        pets = [p for p in (parse_row(r) for r in rows or []) if p]
        entries = index["pets"]
        need = set(plan_sync(pets, entries, root=self.root))
        server_ids = set()
        for p in pets:
            server_ids.add(p["id"])
            if p["id"] in need and result["offline"]:     # 받다가 연결이 끊겼으면 나머지는 다음에
                result["failed"][p["id"]] = "offline"
            elif p["id"] in need:
                try:
                    frames = self._download_pet(p)
                except NetError:
                    result["offline"] = True
                    result["failed"][p["id"]] = "offline"
                    continue
                except (OnlineError, OSError) as e:
                    result["failed"][p["id"]] = str(e) or e.__class__.__name__
                    continue
                entries[p["id"]] = {"id": p["id"], "rev": p["rev"],
                                    "files": {m: it["path"] for m, it in p["motions"].items()},
                                    "frames": frames, "sizes": {m: it["size"] for m, it in p["motions"].items()}}
                result["updated"].append(p["id"])
            if p["id"] in entries:              # 이름·가중치·상태는 그림을 다시 받지 않아도 늘 최신으로
                entries[p["id"]].update({"name": p["name"], "weight": p["weight"], "status": p["status"],
                                         "fps": p["fps"], "updated_at": p["updated_at"], "gone": False})
        for aid, e in entries.items():          # 서버 목록에서 사라진 펫: 지우지 않고 숨김으로 (가진 사람에게는 보이게)
            if aid not in server_ids and not e.get("gone"):
                e["gone"] = True
                result["gone"].append(aid)
        index["synced_at"] = time.time() if now is None else now
        self._save_index(index)
        return result

    def animals(self):
        """캐시에 있는 서버 펫을 core.animals 모양 목록으로 (그림이 다 있는 것만)"""
        out = []
        index = self.load_index()["pets"]
        for aid in sorted(index):
            e = index[aid]
            if not isinstance(e, dict) or not isinstance(e.get("files"), dict) or not e["files"]:
                continue
            a = to_animal(dict(e, id=aid), self.root)
            if all(os.path.isfile(p) for p in a["files"].values()):
                out.append(a)
        return out

    def merged(self, builtin):
        """내장 펫 + 캐시의 서버 펫 (merge_animals)"""
        return merge_animals(builtin, self.animals())
