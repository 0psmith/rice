"""쌀먹 - 서버 펫 목록 받기, 그림 캐시, 내장 펫과 합치기 (화면과 무관).
- pets 표(익명도 읽기 가능)를 받아 rev 가 바뀐 펫의 그림만 공개 버킷 pets 에서 받아 <저장 폴더>/pets/<경로> 에 둡니다.
  그림은 모션 GIF(walk/idle/rest)와 선택 시트 PNG(sheet)입니다. 시트가 있는 펫은 시트만 받습니다(wanted, 이슈 #198). 받은 그림은 헤더(가로·세로, 프레임 수)와
  지문(motions 의 "sha", 있으면)을 확인하고, 펫 하나의 그림이 모두 받아졌을 때만 캐시 목록(pets/index.json)에 적습니다.
  같은 이름으로 다시 올린 그림을 예전 캐시(CDN) 대신 받도록 주소 뒤에 ?v=<지문 또는 rev> 를 붙입니다.
- 서버에 닿지 않으면 캐시 목록 그대로 씁니다 (오프라인). 목록 대신 이상한 답이 오면 캐시를 건드리지 않고 PetCacheError.
- merge_animals / gacha_pool: core.animals 의 merge / gacha_pool 과 같습니다 (예전 이름).
  hidden 펫은 "hidden": True 로 남깁니다 (이미 가진 사람에게는 보이고, 뽑기와 도감 전체 수에서만 빠짐 - core.animals).
  서버 펫 항목에는 그림 파일의 절대 경로 "files": {모션/"sheet": 경로}, 폴더 "dir", "server": True, "rev" 가 붙습니다.
- GIF 헤더 읽기는 core/petfiles.py 의 것을 같이 씁니다 (devtools 는 exe 에서 빠지므로 core 에 둠).
- 캐시 폴더 하나를 여러 스레드(자동 확인, 콘텐츠 관리 창의 펫 탭)가 같이 써도 되게 sync 는 폴더마다 한 줄로 세웁니다.
- 바꿔치기 막기 (net/filecheck.py): 받아 둔 그림이 서버 지문(없으면 받을 때 적어 둔 sha256)과 다르면 그 펫은 그림이 없는
  것처럼 쓰지 않고(animals), verify / sync 가 그 파일을 지워 다시 받습니다. 확인한 파일의 크기·시각은 index.json 의
  "checked" 에 적어 두어, 그대로인 파일은 다시 읽지 않습니다.
- 출력 크기(pets.size, 64/96/128, 이슈 #287): 행의 size 를 캐시 목록에 적고 core.animals 항목의 "size" 로 넘깁니다(64 는 안 적음).
  size 칸이 없는 예전 서버(20270101000090_pet_size.sql 전)면 예전 열(OLD_COLUMNS)로 다시 읽고 모두 64 로 씁니다 (select_rows)."""
import json
import os
import re
import threading
import time

from ssalmeok.core import animals as core_animals
from ssalmeok.core.petfiles import PetError, gif_info_bytes as _gif_info_bytes, png_info_bytes, sha_of
from ssalmeok.net import filecheck
from ssalmeok.net.client import ApiError, NetError, OnlineError

BUCKET = "pets"
TABLE = "pets"
OLD_COLUMNS = "id,name,weight,status,fps,motions,rev,updated_at"     # 출력 크기 칸이 없는 예전 서버
COLUMNS = OLD_COLUMNS + ",size"
CACHE_DIR = "pets"
INDEX_NAME = "index.json"
INDEX_VERSION = 1
MOTIONS = ("walk", "idle", "rest")
SHEET = "sheet"
KINDS = MOTIONS + (SHEET,)              # 펫 하나의 그림 칸 (서버 motions 의 키)
ACTIVE, HIDDEN = "active", "hidden"
ID_RE = re.compile(r"^[a-z0-9_]+$")
FILE_RE = re.compile(r"^[A-Za-z0-9_.-]+\.gif$")
SHEET_RE = re.compile(r"^[a-z0-9_]+\.png$")
MAX_GIF_BYTES = 2 * 1024 * 1024         # 펫 그림 하나의 최대 크기 (서버 버킷 한도와 같음, 보통 수 KB)
MAX_GIF_SIDE = 512                      # GIF 가로·세로 최대(px)
MAX_SHEET_SIDE = 4096                   # 시트 PNG 가로·세로 최대(px)
_locks = {}                             # 캐시 폴더 -> 잠금
_locks_guard = threading.Lock()


def _lock_for(root):
    key = os.path.normcase(os.path.abspath(root))
    with _locks_guard:
        return _locks.setdefault(key, threading.RLock())


class PetCacheError(OnlineError):
    """받은 펫 그림이 올바르지 않음"""


# ---------- 그림 확인 ----------
def gif_info_bytes(data):
    """GIF 내용의 {"width", "height", "frames"} (core.petfiles.gif_info_bytes 와 같음). 아니면 PetCacheError"""
    try:
        return _gif_info_bytes(data)
    except PetError as e:
        raise PetCacheError(str(e)) from None


def check_gif(data):
    """펫 GIF 로 쓸 수 있는지 확인하고 헤더 정보를 돌려줍니다"""
    if len(data) > MAX_GIF_BYTES:
        raise PetCacheError("GIF 파일이 너무 커요")
    info = gif_info_bytes(data)
    if info["width"] > MAX_GIF_SIDE or info["height"] > MAX_GIF_SIDE:
        raise PetCacheError("GIF 그림이 너무 커요")
    return info


def check_sheet(data):
    """시트 PNG 로 쓸 수 있는지 확인하고 {"width", "height"} 를 돌려줍니다"""
    if len(data) > MAX_GIF_BYTES:
        raise PetCacheError("시트 그림 파일이 너무 커요")
    try:
        info = png_info_bytes(data)
    except PetError as e:
        raise PetCacheError(str(e)) from None
    if info["width"] > MAX_SHEET_SIDE or info["height"] > MAX_SHEET_SIDE:
        raise PetCacheError("시트 그림이 너무 커요")
    return info


def check_file(kind, data, sha=None):
    """받은 그림 하나를 확인합니다. 프레임 수 (시트는 0). sha 를 주면 내용 지문도 맞아야 함"""
    if sha and sha_of(data, len(sha)) != sha:
        raise PetCacheError("받은 그림이 서버 정보와 달라요")
    if kind == SHEET:
        check_sheet(data)
        return 0
    return check_gif(data)["frames"]


# ---------- 서버 행 ----------
def old_columns(e):
    """예전 서버라 pets.size 칸이 없다는 오류인지 (PostgREST 42703 / PGRST204 / PGRST100, 글에 size)"""
    if not isinstance(e, ApiError):
        return False
    text = f"{e.message} {e.details or ''}".lower()
    return e.code in ("42703", "PGRST204", "PGRST100") and "size" in text


def select_rows(client, filters=None, columns=COLUMNS, old=OLD_COLUMNS):
    """pets 행 읽기 (id 순서). (행 목록, size 칸이 있는 서버인지). 예전 서버면 예전 열로 다시 읽습니다"""
    try:
        return client.select(TABLE, columns, filters, order="id.asc"), True
    except ApiError as e:
        if not old_columns(e):
            raise
    return client.select(TABLE, old, filters, order="id.asc"), False



def _pos_int(v, default):
    try:
        n = int(v)
    except (TypeError, ValueError, OverflowError):
        return default
    return n if n > 0 else default


def safe_path(aid, path, kind="walk"):
    """서버가 준 파일 경로가 <id>/<파일>.gif (시트는 <id>/<id>_….png) 모양이면 그 경로, 아니면 None (캐시 폴더 밖에 쓰지 않게)"""
    if not isinstance(path, str):
        return None
    parts = path.split("/")
    if not isinstance(aid, str) or not ID_RE.match(aid) or len(parts) != 2 or parts[0] != aid or parts[1].startswith("."):
        return None
    if kind == SHEET:
        ok = SHEET_RE.match(parts[1]) and parts[1].startswith(aid + "_")
    else:
        ok = FILE_RE.match(parts[1])
    return path if ok else None


def _counts(d):
    """{모션: 양의 정수} 만 남김 (시트의 frames / fps)"""
    if not isinstance(d, dict):
        return {}
    return {k: int(v) for k, v in d.items() if k in MOTIONS and isinstance(v, (int, float))
            and not isinstance(v, bool) and 0 < v <= 1000}


def _sha(v):
    return v if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{8,64}", v) else None


def parse_row(row):
    """pets 행 하나를 정리합니다. 쓸 수 없는 행(id 모양이 이상함, 쓸 그림이 없음)이면 None.
    {"id", "name", "weight", "status", "fps", "rev", "updated_at", "size"(출력 크기, 없거나 이상하면 64),
     "motions": {모션: {"path", "size", "frames", "sha", "fps"}, "sheet": {"path", "sha", "frames": {...}, "fps": {...}}}}"""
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
            motions[m] = {"path": path, "size": _pos_int(it.get("size"), 32), "frames": _pos_int(it.get("frames"), 0),
                          "sha": _sha(it.get("sha")), "fps": _pos_int(it.get("fps"), 0)}
    it = raw.get(SHEET)
    if isinstance(it, dict):
        path = safe_path(aid, it.get("path"), SHEET)
        if path:
            motions[SHEET] = {"path": path, "sha": _sha(it.get("sha")), "frames": _counts(it.get("frames")),
                              "fps": _counts(it.get("fps"))}
    if not motions:
        return None
    try:
        weight = float(row.get("weight", 1))
    except (TypeError, ValueError):
        weight = 1.0
    return {"id": aid, "name": str(row.get("name") or aid), "weight": weight if weight > 0 else 1.0,
            "status": HIDDEN if row.get("status") == HIDDEN else ACTIVE,
            "fps": _pos_int(row.get("fps"), 0), "rev": _pos_int(row.get("rev"), 0),
            "updated_at": row.get("updated_at"), "size": core_animals.clean_size(row.get("size")), "motions": motions}


def wanted(p):
    """받아 둘 그림 칸 {칸: motions 값}: 시트가 있으면 시트만, 없으면 모션 GIF (parse_row 결과 p).
    시트가 있는 펫은 화면(ui/main/animals.py)도 펫 편집기도 시트만 쓰므로 GIF 는 받지 않습니다 (이슈 #198)."""
    m = p["motions"]
    return {SHEET: m[SHEET]} if SHEET in m else dict(m)


def _paths(p):
    return {m: it["path"] for m, it in wanted(p).items()}


def _only(d, keys):
    """d(dict 가 아니면 빈 것)에서 keys 칸만"""
    d = d if isinstance(d, dict) else {}
    return {k: d.get(k) for k in keys}


def plan_sync(pets, index, exists=os.path.exists, root=""):
    """받아야 할 펫 id 목록 (순수 판단). 캐시에 없거나, rev 가 다르거나, 그림 경로가 바뀌었거나, 파일이 없어졌거나,
    캐시 목록에 적힌 지문이 서버와 다른 펫 (목록을 손으로 고친 경우도 다시 받음). 받아 둘 칸(wanted)만 봅니다:
    예전에 GIF 까지 받아 둔 시트 펫은 다시 받지 않습니다 (남은 GIF 는 sync 가 치움).
    pets: parse_row 결과 목록, index: 캐시 목록의 "pets" dict"""
    need = []
    for p in pets:
        old = index.get(p["id"])
        paths = _paths(p)
        if (not isinstance(old, dict)
                or _only(old.get("files"), paths) != paths
                or not all(exists(os.path.join(root, *path.split("/"))) for path in paths.values())
                or (any(_shas(p).values()) and _only(old.get("shas"), paths) != _shas(p))
                or (old.get("rev") != p["rev"] and not _same_content(old, p))):
            need.append(p["id"])
    return need


def _shas(p):
    return {m: it.get("sha") for m, it in wanted(p).items()}


def _same_content(old, p):
    """rev 만 오르고(이름·숨김 등을 고침) 그림 지문은 모두 같으면 True (다시 받지 않음). 지문이 없으면 False"""
    shas = _shas(p)
    return all(shas.values()) and _only(old.get("shas"), shas) == shas


def _entry_files(aid, e):
    """캐시 목록 항목의 {칸: 서버 경로} 중 모양이 맞는 것 (캐시 폴더 밖이나 다른 펫 폴더를 가리키지 않게)"""
    files = e.get("files") if isinstance(e, dict) else None
    if not isinstance(aid, str) or not ID_RE.match(aid) or not isinstance(files, dict):
        return {}
    return {m: path for m, path in files.items() if m in KINDS and safe_path(aid, path, m)}


def to_animal(entry, root):
    """캐시 목록 항목 -> core.animals 모양 항목 (+ hidden, dir, files, server, rev, 64 가 아니면 size)"""
    files = {m: os.path.join(root, *path.split("/")) for m, path in entry.get("files", {}).items() if m in KINDS}
    out = {"id": entry["id"], "name": entry.get("name") or entry["id"], "weight": float(entry.get("weight") or 1.0),
           "hidden": entry.get("status") == HIDDEN or bool(entry.get("gone")),
           "dir": os.path.join(root, entry["id"]), "files": files, "server": True, "rev": entry.get("rev", 0)}
    fps = {}
    row_fps = entry.get("fps")
    if isinstance(row_fps, int) and row_fps > 0:
        fps = {m: row_fps for m in files if m in MOTIONS}
    fps.update({m: n for m, n in (entry.get("motion_fps") or {}).items() if isinstance(n, int) and n > 0})
    if SHEET in files:                      # 시트: 칸 수·속도는 시트 정보 (GIF 프레임 수는 시트 자르기에 쓰지 않음)
        fps.update(_counts(entry.get("sheet_fps")))
        frames = _counts(entry.get("sheet_frames"))
    else:
        frames = {m: n for m, n in (entry.get("frames") or {}).items() if isinstance(n, int) and n > 0}
    if fps:
        out["fps"] = fps
    if frames:
        out["frames"] = frames
    size = core_animals.clean_size(entry.get("size"))
    if size != core_animals.DEFAULT_PET_SIZE:
        out["size"] = size
    return out


def merge_animals(builtin, server):
    """내장 펫 목록과 서버 펫 목록을 합칩니다 (core.animals.merge 와 같음: 같은 id 는 서버가 이김)."""
    return core_animals.merge(builtin, server)


def gacha_pool(animals):
    """뽑기에 나올 펫만 (hidden 뺌)"""
    return core_animals.gacha_pool(animals)


# ---------- 캐시 ----------
class PetCache:
    """<save_dir>/pets 아래의 서버 펫 그림과 목록. client 는 익명으로도 됩니다 (pets 표와 버킷은 공개 읽기)."""

    def __init__(self, save_dir, client, bundled=None):
        """bundled: 앱에 들어 있는 펫 폴더 (보통 resources/animals). 서버 그림과 지문이 같은 파일이 거기 있으면
        내려받지 않고 그 파일을 복사합니다 (2.4 첫 실행에 내장 펫을 다시 받지 않게)."""
        self.root = os.path.join(save_dir, CACHE_DIR)
        self.client = client
        self.bundled = bundled
        self.reused = 0                     # 내려받지 않고 내장 파일을 쓴 수 (확인용)
        self.bad = set()                    # 마지막 확인에서 받은 것과 다른(바꿔치기된) 파일의 서버 경로

    def _bundled_bytes(self, path, sha):
        """지문이 같은 내장 파일의 내용, 없으면 None"""
        if not (self.bundled and sha):
            return None
        try:
            with open(os.path.join(self.bundled, *path.split("/")), "rb") as f:
                data = f.read()
        except OSError:
            return None
        return data if sha_of(data, len(sha)) == sha else None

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
        """서버의 pets 행 (정리 전). size 칸이 없는 예전 서버면 예전 열로"""
        return select_rows(self.client)[0]

    def _download_pet(self, p, checked=None):
        """펫 하나의 그림을 모두 받아 확인한 뒤 제자리에 둡니다. {모션: 프레임 수} (시트 제외).
        checked: 캐시 목록의 "checked" (준 경우 쓴 파일의 크기·시각·지문을 적음).
        하나라도 실패하면 예외 (아무것도 안 바꿈)"""
        got = {}
        for m, it in wanted(p).items():
            version = it.get("sha") or str(p["rev"])
            data = self._bundled_bytes(it["path"], it.get("sha"))
            if data is None:
                data = self.client.download(BUCKET, it["path"], public=True, params={"v": version})
            else:
                self.reused += 1
            frames = check_file(m, data, it.get("sha"))
            got[m] = (it["path"], data, frames)
        for m, (path, data, _) in got.items():
            dest = os.path.join(self.root, *path.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            part = dest + ".part"
            with open(part, "wb") as f:
                f.write(data)
            filecheck.replace(part, dest)
            rec = filecheck.record(dest, data)
            if checked is not None and rec is not None:
                checked[path] = rec
        return {m: frames for m, (_, _, frames) in got.items() if m in MOTIONS}

    def sync(self, rows=None, now=None):
        """서버 목록과 캐시를 맞춥니다. rows 를 주지 않으면 서버에서 받습니다.
        서버에 닿지 않으면 캐시는 그대로 두고 {"offline": True, ...}.
        돌려주는 값: {"offline", "updated": [id], "failed": {id: 이유}, "gone": [id]}"""
        if rows is None:
            try:
                rows = self.fetch_rows()
            except NetError:
                return {"offline": True, "updated": [], "failed": {}, "gone": []}
        if not isinstance(rows, list):          # 목록이 아닌 답(프록시·로그인 페이지의 JSON 등): 모든 펫을 '사라짐'으로 적지 않게
            raise PetCacheError("서버 펫 목록 모양이 이상해요")
        with _lock_for(self.root):
            return self._sync(rows, now)

    def _sync(self, rows, now):
        index = self.load_index()
        result = {"offline": False, "updated": [], "failed": {}, "gone": []}
        pets = [p for p in (parse_row(r) for r in rows or []) if p]
        entries = index["pets"]
        bad, _ = self._check(index, fix=True)   # 바꿔치기된 파일은 지움 -> 아래에서 다시 받음
        need = set(plan_sync(pets, entries, root=self.root))
        need |= {aid for aid, e in entries.items() if isinstance(e, dict) and bad & set(_entry_files(aid, e).values())}
        server_ids = set()
        for p in pets:
            server_ids.add(p["id"])
            if p["id"] in need and result["offline"]:     # 받다가 연결이 끊겼으면 나머지는 다음에
                result["failed"][p["id"]] = "offline"
            elif p["id"] in need:
                try:
                    frames = self._download_pet(p, index["checked"])
                except NetError:
                    result["offline"] = True
                    result["failed"][p["id"]] = "offline"
                    continue
                except (OnlineError, OSError) as e:
                    result["failed"][p["id"]] = str(e) or e.__class__.__name__
                    continue
                entries[p["id"]] = {"id": p["id"], "rev": p["rev"], "shas": _shas(p),
                                    "files": _paths(p),
                                    "frames": frames,
                                    "sizes": {m: it["size"] for m, it in wanted(p).items() if m in MOTIONS}}
                result["updated"].append(p["id"])
            elif p["id"] in entries:
                self._trim(p, entries[p["id"]])
            if p["id"] in entries:              # 이름·가중치·상태는 그림을 다시 받지 않아도 늘 최신으로
                sheet = p["motions"].get(SHEET, {})
                if p["id"] not in need:         # 그림은 그대로이고 rev 만 오름 (받다가 실패한 펫은 rev 를 두어 다음에 다시)
                    entries[p["id"]]["rev"] = p["rev"]
                entries[p["id"]].update({"name": p["name"], "weight": p["weight"], "status": p["status"],
                                         "fps": p["fps"], "updated_at": p["updated_at"], "gone": False,
                                         "size": p["size"],
                                         "motion_fps": {m: it["fps"] for m, it in p["motions"].items()
                                                        if m in MOTIONS and it.get("fps")},
                                         "sheet_frames": sheet.get("frames") or {}, "sheet_fps": sheet.get("fps") or {}})
        for aid, e in entries.items():          # 서버 목록에서 사라진 펫: 지우지 않고 숨김으로 (가진 사람에게는 보이게)
            if aid not in server_ids and not e.get("gone"):
                e["gone"] = True
                result["gone"].append(aid)
        self._check(index, fix=True)            # 새로 받은 것을 적고 안 쓰는 기록을 뺌 (bad 도 받은 뒤 모습으로)
        index["synced_at"] = time.time() if now is None else now
        self._save_index(index)
        return result

    def _trim(self, p, entry):
        """받아 둘 칸(wanted)이 아닌 칸을 캐시 목록에서 빼고 그 파일을 지웁니다 (예전에 시트 펫의 GIF 까지 받아 둔 캐시).
        받아 둘 칸이 모두 맞을 때만 (아니면 다음 sync 가 다시 받음)"""
        files = _entry_files(p["id"], entry)
        paths = _paths(p)
        extra = {m: path for m, path in files.items() if m not in paths}
        if not extra or _only(files, paths) != paths:
            return
        for path in extra.values():
            try:
                os.remove(self.file_path(path))
            except OSError:
                pass
        entry["files"] = {m: path for m, path in entry["files"].items() if m in paths}
        if isinstance(entry.get("shas"), dict):
            entry["shas"] = {m: v for m, v in entry["shas"].items() if m in paths}

    # ----- 바꿔치기 확인 (net/filecheck.py) -----
    @staticmethod
    def _wants(index):
        """{서버 경로: 서버 지문 또는 None} (캐시 목록의 모든 펫 그림)"""
        wants = {}
        for aid, e in index.get("pets", {}).items():
            if isinstance(e, dict):
                shas = e.get("shas") if isinstance(e.get("shas"), dict) else {}
                for m, path in _entry_files(aid, e).items():
                    wants[path] = _sha(shas.get(m))
        return wants

    def _check(self, index, fix=False, deep=False):
        """캐시 목록의 그림을 확인합니다. (바꿔치기된 서버 경로 집합, 기록을 고쳤는지). fix 는 잠금 안에서만.
        deep: 기록을 믿지 않고 모두 읽어 셈"""
        if not isinstance(index.get("checked"), dict):
            index["checked"] = {}
        bad, changed = filecheck.check_files(self.root, self._wants(index), index["checked"], fix=fix, deep=deep)
        self.bad = bad
        return bad, changed

    def bad_files(self):
        """받은 것과 다른 그림 파일의 서버 경로 집합 (읽기만: 화면 스레드에서 불러도 됨, 바뀌지 않은 파일은 다시 읽지 않음)"""
        return self._check(self.load_index())[0]

    def verify(self):
        """그림을 확인해 바꿔치기된 파일을 지우고(다음 sync 가 다시 받음) 확인 기록을 적습니다 (서버 확인 스레드에서).
        이번 실행의 첫 확인은 적어 둔 기록을 믿지 않고 모든 파일을 읽습니다. 바꿔치기된 서버 경로 집합"""
        with _lock_for(self.root):
            deep = filecheck.deep_pending(self.root)
            index = self.load_index()
            bad, changed = self._check(index, fix=True, deep=deep)
            if changed:
                self._save_index(index)
            if deep:
                filecheck.deep_done(self.root)
            return bad

    def animals(self):
        """캐시에 있는 서버 펫을 core.animals 모양 목록으로 (그림이 다 있고 받은 그대로인 것만)"""
        out = []
        whole = self.load_index()
        bad, _ = self._check(whole)
        index = whole["pets"]
        for aid in sorted(index):
            e = index[aid]
            if not isinstance(e, dict) or not isinstance(e.get("files"), dict) or not e["files"]:
                continue
            files = _entry_files(aid, e)
            if len(files) != len(e["files"]) or bad & set(files.values()):
                continue                        # 이상한 경로·바꿔치기된 그림: 그림이 없는 펫처럼
            a = to_animal(dict(e, id=aid), self.root)
            if all(os.path.isfile(p) for p in a["files"].values()):
                out.append(a)
        return out

    def merged(self, builtin):
        """내장 펫 + 캐시의 서버 펫 (merge_animals)"""
        return merge_animals(builtin, self.animals())

    def file_path(self, path):
        """서버 경로(<id>/<파일>)의 캐시 파일 경로"""
        return os.path.join(self.root, *path.split("/"))
