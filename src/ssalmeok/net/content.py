"""쌀먹 - 서버 콘텐츠(스킨·효과·글꼴·작물) 받기와 캐시, 서버에 저장하기 (화면과 무관). 설계: docs/plans/2026-12-04-서버-콘텐츠.md
규칙(정보 검사, 그림 크기, 지킬 것, 합치기)은 모두 core/content.py 에 있고, 여기는 서버와 파일만 다룹니다.

ContentCache (받기, 펫의 net/pets.PetCache 와 같은 방식):
- content 표(익명도 읽기 가능)를 받아, 바뀐(경로·지문이 다르거나 파일이 없어진) 항목의 파일만 공개 버킷 content 에서 받아
  <저장 폴더>/content/<kind>/<id>/<파일> 에 둡니다. 받은 파일은 지문(sha)과 머리(그림 크기·글꼴 모양, core.content.check_file)를
  확인하고, 항목 하나의 파일이 모두 받아졌을 때만 캐시 목록(content/index.json)에 적습니다 (반쯤 받은 항목은 예전 것 그대로).
  같은 이름으로 다시 올린 파일을 예전 캐시(CDN) 대신 받도록 주소 뒤에 ?v=<지문 또는 rev> 를 붙입니다.
- 정보가 core.content.validate 를 통과하지 못한 행은 받지 않고 예전 캐시 항목을 그대로 둡니다 (failed 에 이유).
- 서버에 닿지 않으면 캐시 그대로 씁니다 (오프라인). 목록 대신 이상한 답(프록시 페이지의 JSON 등)이 오면 캐시를 건드리지 않고
  ContentCacheError. 서버 목록에서 사라진 항목은 지우지 않고 숨김(gone)으로 둡니다 (가진 사람에게는 보이게).
- 같은 캐시 폴더를 여러 스레드가 같이 써도 되게 sync 는 폴더마다 한 줄로 세웁니다.

ServerContentStore (관리자·주인이 서버에 저장):
- list(kind): 서버 행 전부(숨긴 것 포함, 미리보기 파일은 캐시에 받아 둠). save(...): 검사 → 바뀐 파일만 올리기 → 행 쓰기.
  set_status(...): 숨기기 / 다시 보이기. 지우기는 없습니다 (서버도 막음).
- 오류는 화면에 그대로 보일 한국어의 ContentError (권한 없음은 ContentPermissionError "관리자만 고칠 수 있어요.",
  정보·파일 검사는 ContentInvalidError(.errors 에 문제 글 목록))."""
import hashlib
import json
import os
import threading
import time

import ssalmeok.storage.save as store
from ssalmeok.core import content as C
from ssalmeok.net.client import ApiError, AuthError, NetError, OnlineError, eq, friendly

TABLE = "content"
BUCKET = "content"
COLUMNS = "kind,id,data,files,status,sort,rev,updated_at"
CACHE_DIR = "content"
INDEX_NAME = "index.json"
INDEX_VERSION = 1
CACHE_SECONDS = 300             # 올린 파일의 공개 주소 캐시 시간 (고친 그림이 빨리 퍼지게, 펫과 같음)
NOT_ADMIN = "관리자만 고칠 수 있어요."
CONTENT_TYPES = {"png": "image/png", "gif": "image/gif", "ttf": "font/ttf", "otf": "font/otf"}
SERVER_MESSAGES = {             # 서버 트리거가 내는 이름 -> 화면 글 (supabase/migrations/20261212000000_content.sql)
    "content_invalid": "콘텐츠 정보나 파일 경로가 올바르지 않아요.",
    "content_protected": "기본 스킨·기본 글꼴은 숨기거나 가격을 바꿀 수 없어요.",
    "content_id_immutable": "코드값(id)은 바꿀 수 없어요.",
    "crop_name_immutable": "작물 이름은 바꿀 수 없어요 (저장 기록이 이 이름을 써요).",
    "crop_name_taken": "이미 다른 작물이 쓰는 이름이에요.",
}
_locks = {}
_locks_guard = threading.Lock()


def _lock_for(root):
    key = os.path.normcase(os.path.abspath(root))
    with _locks_guard:
        return _locks.setdefault(key, threading.RLock())


class ContentError(OnlineError):
    """서버 콘텐츠 일이 안 됨 (str 은 화면에 보일 한국어)"""


class ContentCacheError(ContentError):
    """받은 목록이나 파일이 올바르지 않음 (캐시는 그대로)"""


class ContentPermissionError(ContentError):
    """관리자·주인이 아님 (서버 RLS 가 막음)"""

    def __init__(self, message=NOT_ADMIN):
        super().__init__(message)


class ContentInvalidError(ContentError):
    """저장하려는 정보·파일이 규칙에 맞지 않음. errors: 문제 글 목록 (str 은 첫 줄 + 나머지 수)"""

    def __init__(self, errors):
        self.errors = list(errors) or ["정보가 올바르지 않아요"]
        more = f" (그 밖에 {len(self.errors) - 1}개)" if len(self.errors) > 1 else ""
        super().__init__(self.errors[0] + more)


def sha256(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def _sha_ok(v):
    return isinstance(v, str) and 8 <= len(v) <= 64 and all(c in "0123456789abcdef" for c in v)


def content_error(e, kind="", iid=""):
    """서버·통신 오류를 화면에 보일 ContentError 로"""
    if isinstance(e, ContentError):
        return e
    if isinstance(e, NetError):
        return ContentError(str(e))
    if isinstance(e, AuthError):
        return ContentError("로그인이 풀렸어요. 다시 로그인해 주세요.")
    if isinstance(e, ApiError):
        text = f"{e.message} {e.code}".lower()
        body = e.body if isinstance(e.body, dict) else {}
        for name, msg in SERVER_MESSAGES.items():
            if e.matches(name):
                return ContentError(msg)
        if e.matches("not_admin") or e.code == "42501" or e.status == 403 or str(body.get("statusCode")) == "403" \
                or "row-level security" in text:
            return ContentPermissionError()
        if e.code == "23505" or e.status == 409 or str(body.get("statusCode")) == "409":
            return ContentError(f"'{iid}' 는 이미 서버에 있는 코드값이에요" if iid else "이미 서버에 있는 항목이에요")
        if e.code in ("23514", "22P02", "23502"):
            return ContentError("콘텐츠 정보가 올바르지 않아요.")
        if e.status == 413 or str(body.get("statusCode")) == "413" or "too large" in text:
            return ContentError("파일이 너무 커요 (10MB 까지)")
        return ContentError(friendly(e))
    if isinstance(e, OnlineError):
        return ContentError(str(e))
    return ContentError(f"하지 못했어요 ({e.__class__.__name__})")


# ---------- 서버 행 ----------
def safe_path(kind, iid, path):
    """서버가 준 파일 경로가 <kind>/<id>/<파일> 모양이면 그 경로, 아니면 None (캐시 폴더 밖에 쓰지 않게)"""
    if not isinstance(path, str):
        return None
    parts = path.split("/")
    if len(parts) != 3 or parts[0] != kind or parts[1] != iid or parts[2].startswith(".") \
            or not C.FILE_RE.match(parts[2]):
        return None
    return path


def parse_row(row):
    """content 행 하나를 정리합니다. 쓸 수 없는 행(종류·id 모양이 이상함, 파일 경로가 이상함)이면 None.
    정보(data)는 그대로 두고(검사는 sync 가 core.content.validate 로), files 는 {칸: {"path", "sha", "w", "h", "bytes"}}.
    {"kind", "id", "data", "files", "status", "sort", "rev", "updated_at"}"""
    if not isinstance(row, dict):
        return None
    kind, iid = row.get("kind"), row.get("id")
    if kind not in C.KINDS or not isinstance(iid, str) or not C.ID_RE.match(iid):
        return None
    files = {}
    raw = row.get("files") if isinstance(row.get("files"), dict) else {}
    for slot, it in raw.items():
        if slot not in C.SLOTS[kind] or not isinstance(it, dict):
            return None
        path = safe_path(kind, iid, it.get("path"))
        if path is None:
            return None
        files[slot] = {"path": path, "sha": it.get("sha") if _sha_ok(it.get("sha")) else None,
                       "w": C._int(it.get("w")) or 0, "h": C._int(it.get("h")) or 0,
                       "bytes": C._int(it.get("bytes")) or 0}
    try:
        rev = max(0, int(row.get("rev") or 0))
        sort = int(row.get("sort") or 0)
    except (TypeError, ValueError, OverflowError):
        rev = sort = 0
    return {"kind": kind, "id": iid, "data": row.get("data") if isinstance(row.get("data"), dict) else {},
            "files": files, "status": C.HIDDEN if row.get("status") == C.HIDDEN else C.ACTIVE,
            "sort": sort, "rev": rev, "updated_at": row.get("updated_at")}


def item_key(kind, iid):
    return f"{kind}/{iid}"


def check_download(kind, slot, data, sha=None):
    """받은 파일 하나를 확인합니다 (지문, 크기, 모양). 머리 정보(sniff) 를 돌려주고, 맞지 않으면 ContentCacheError"""
    if sha and sha256(data)[:len(sha)] != sha:
        raise ContentCacheError("받은 파일이 서버 정보와 달라요")
    info = C.sniff(data)
    err = C.check_file(kind, slot, info)
    if err:
        raise ContentCacheError(err)
    return info


def plan_sync(rows, index, exists=os.path.exists, root=""):
    """받아야 할 항목 열쇠 목록 (순수 판단). 캐시에 없거나, 파일 경로·지문이 바뀌었거나, 파일이 없어진 항목.
    rows: parse_row 결과 목록, index: 캐시 목록의 "items" dict. 지문이 없는 파일은 rev 가 바뀌면 다시 받음"""
    need = []
    for r in rows:
        key = item_key(r["kind"], r["id"])
        old = index.get(key)
        paths = {s: f["path"] for s, f in r["files"].items()}
        shas = {s: f["sha"] for s, f in r["files"].items()}
        if (not isinstance(old, dict) or old.get("paths") != paths
                or not all(exists(os.path.join(root, *p.split("/"))) for p in paths.values())
                or old.get("shas") != shas
                or (old.get("rev") != r["rev"] and not all(shas.values()))):
            need.append(key)
    return need


# ---------- 캐시 ----------
class ContentCache:
    """<save_dir>/content 아래의 서버 콘텐츠 파일과 목록. client 는 익명으로도 됩니다 (표와 버킷은 공개 읽기).
    client 없이 만들면 받아 둔 것만 읽습니다 (items, 켤 때 농장을 읽기 전에 씀)."""

    def __init__(self, save_dir, client=None, bundled=True):
        """bundled: True 면 지문이 같은 내장 파일(resources/)이 있을 때 내려받지 않고 그 파일을 복사합니다
        (관리자가 내장 항목을 그림째 서버에 올린 경우)"""
        self.root = os.path.join(save_dir, CACHE_DIR)
        self.client = client
        self.bundled = bundled
        self.reused = 0                     # 내려받지 않고 내장 파일을 쓴 수 (확인용)

    @property
    def index_path(self):
        return os.path.join(self.root, INDEX_NAME)

    def load_index(self):
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("items"), dict):
                return d
        except (OSError, ValueError):
            pass
        return {"version": INDEX_VERSION, "items": {}}

    def _save_index(self, index):
        index = dict(index, version=INDEX_VERSION)
        os.makedirs(self.root, exist_ok=True)
        tmp = self.index_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.index_path)

    def file_path(self, path):
        """서버 경로(<kind>/<id>/<파일>)의 캐시 파일 경로"""
        return os.path.join(self.root, *path.split("/"))

    def fetch_rows(self):
        """서버의 content 행 (정리 전)"""
        return self.client.select(TABLE, COLUMNS, order="kind.asc,sort.asc,id.asc")

    def _bundled_bytes(self, kind, iid, slot, sha):
        """지문이 같은 내장 파일의 내용, 없으면 None"""
        if not (self.bundled and sha):
            return None
        b = C.bundled_item(kind, iid)
        path = (b or {}).get("files", {}).get(slot)
        if not path:
            return None
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return None
        return data if sha256(data)[:len(sha)] == sha else None

    def _download(self, r):
        """항목 하나의 파일을 모두 받아 확인한 뒤 제자리에 둡니다. 하나라도 실패하면 예외 (아무것도 안 바꿈)"""
        got = {}
        for slot, f in r["files"].items():
            data = self._bundled_bytes(r["kind"], r["id"], slot, f["sha"])
            if data is None:
                data = self.client.download(BUCKET, f["path"], public=True,
                                            params={"v": f["sha"] or str(r["rev"])})
            else:
                self.reused += 1
            check_download(r["kind"], slot, data, f["sha"])
            got[slot] = (f["path"], data)
        for path, data in got.values():
            dest = self.file_path(path)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            part = dest + ".part"
            with open(part, "wb") as fh:
                fh.write(data)
            os.replace(part, dest)

    def sync(self, rows=None, now=None):
        """서버 목록과 캐시를 맞춥니다. rows 를 주지 않으면 서버에서 받습니다.
        서버에 닿지 않으면 캐시는 그대로 두고 {"offline": True, ...}.
        돌려주는 값: {"offline", "updated": [열쇠], "failed": {열쇠: 이유}, "gone": [열쇠]} (열쇠 = "<kind>/<id>")"""
        if rows is None:
            try:
                rows = self.fetch_rows()
            except NetError:
                return {"offline": True, "updated": [], "failed": {}, "gone": []}
        if not isinstance(rows, list):          # 목록이 아닌 답: 모든 항목을 '사라짐'으로 적지 않게
            raise ContentCacheError("서버 콘텐츠 목록 모양이 이상해요")
        with _lock_for(self.root):
            return self._sync(rows, now)

    def _sync(self, rows, now):
        index = self.load_index()
        entries = index["items"]
        result = {"offline": False, "updated": [], "failed": {}, "gone": []}
        parsed, seen = [], set()
        for raw in rows:
            r = parse_row(raw)
            if r is None:
                continue
            key = item_key(r["kind"], r["id"])
            seen.add(key)
            data, errors = C.validate(r["kind"], r["data"])
            missing = C.missing_slots(r["kind"], r["id"], r["files"])
            if errors or missing:               # 이 앱의 규칙에 맞지 않음: 예전 캐시 항목 그대로
                result["failed"][key] = errors[0] if errors else f"{C.SLOT_NAMES[missing[0]]}이 없어요"
                continue
            r["data"] = data
            parsed.append(r)
        need = set(plan_sync(parsed, entries, root=self.root))
        for r in parsed:
            key = item_key(r["kind"], r["id"])
            if key in need and result["offline"]:     # 받다가 연결이 끊겼으면 나머지는 다음에
                result["failed"][key] = "offline"
                continue
            if key in need:
                try:
                    self._download(r)
                except NetError:
                    result["offline"] = True
                    result["failed"][key] = "offline"
                    continue
                except (OnlineError, OSError) as e:
                    result["failed"][key] = str(e) or e.__class__.__name__
                    continue
                result["updated"].append(key)
            entries[key] = {"kind": r["kind"], "id": r["id"], "data": r["data"], "status": r["status"],
                            "sort": r["sort"], "rev": r["rev"], "updated_at": r["updated_at"], "gone": False,
                            "paths": {s: f["path"] for s, f in r["files"].items()},
                            "shas": {s: f["sha"] for s, f in r["files"].items()}}
        for key, e in entries.items():          # 서버 목록에서 사라진 항목: 지우지 않고 숨김으로
            if key not in seen and isinstance(e, dict) and not e.get("gone"):
                e["gone"] = True
                result["gone"].append(key)
        index["synced_at"] = time.time() if now is None else now
        self._save_index(index)
        return result

    def items(self):
        """캐시에 있는 서버 콘텐츠를 core.content.apply_server 모양 목록으로 (파일이 다 있는 것만):
        [{"kind", "id", "data", "files": {칸: 절대 경로}, "status", "sort", "rev"}] (사라진 항목은 status hidden)"""
        out = []
        index = self.load_index()["items"]
        for key in sorted(index):
            e = index[key]
            if not isinstance(e, dict) or e.get("kind") not in C.KINDS or not isinstance(e.get("id"), str) \
                    or item_key(e["kind"], e["id"]) != key or not isinstance(e.get("paths"), dict):
                continue
            files = {}
            for slot, p in e["paths"].items():
                if slot in C.SLOTS[e["kind"]] and safe_path(e["kind"], e["id"], p):
                    files[slot] = self.file_path(p)
            if len(files) != len(e["paths"]) or not all(os.path.isfile(p) for p in files.values()):
                continue
            out.append({"kind": e["kind"], "id": e["id"], "data": e.get("data") or {}, "files": files,
                        "status": C.HIDDEN if e.get("status") == C.HIDDEN or e.get("gone") else C.ACTIVE,
                        "sort": e.get("sort", 0), "rev": e.get("rev", 0)})
        return out


# ---------- 서버에 저장 ----------
def file_name(slot, fmt):
    """버킷 파일 이름: <칸>.<확장자> (예: normal.png, font.ttf)"""
    return f"{slot}.{fmt}"


def read_local(kind, slot, path):
    """올릴 파일 하나를 읽고 검사합니다. (내용, 머리 정보 sniff). 맞지 않으면 ContentInvalidError"""
    try:
        with open(path, "rb") as f:
            data = f.read(C.MAX_FILE_BYTES + 1)
    except OSError:
        raise ContentInvalidError([f"{C.SLOT_NAMES.get(slot, slot)}: 파일을 읽지 못했어요"]) from None
    info = C.sniff(data)
    err = C.check_file(kind, slot, info)
    if err:
        raise ContentInvalidError([err])
    return data, info


class ServerContentStore:
    """서버 content 표와 버킷. client: 로그인한 사용자 토큰을 보내는 net.client.Client (ctl.online.client),
    auth: net.auth.Auth (로그인했는지 확인, None 이면 확인 안 함). save_dir: 미리보기 파일 캐시가 있는 저장 폴더
    (생략하면 앱 저장 폴더, 자동 확인과 같은 content/ 캐시)."""

    def __init__(self, client, auth=None, save_dir=None):
        self.client = client
        self.auth = auth
        self.cache = ContentCache(save_dir or store.SAVE_DIR, client)
        self.rows = {}                  # 마지막 목록 {(kind, id): parse_row 결과 + "local"}

    def _need_login(self):
        if self.auth is not None and not getattr(self.auth, "logged_in", True):
            raise ContentError("로그인이 필요해요.")

    def _select(self, filters=None):
        try:
            return self.client.select(TABLE, COLUMNS, filters, order="kind.asc,sort.asc,id.asc")
        except OnlineError as e:
            raise content_error(e) from e

    # ----- 읽기 -----
    def list(self, kind=None, fetch_files=True):
        """서버의 콘텐츠 행 (숨긴 것 포함, kind 를 주면 그 종류만). fetch_files 면 파일을 캐시에 받아 둡니다 (자동 확인과 같은 캐시).
        줄 모양: parse_row 결과 + "hidden"(bool) + "local"({칸: 받아 둔 파일 절대 경로 또는 None})"""
        # 캐시 맞추기(sync)는 늘 전체 목록으로: 한 종류만 넘기면 다른 종류가 모두 '사라짐(숨김)'으로 적힘
        raw = self._select(None if fetch_files or not kind else {"kind": eq(kind)})
        if fetch_files:
            try:
                self.cache.sync(raw)
            except OnlineError as e:
                raise content_error(e) from e
        out = []
        for r in (parse_row(x) for x in raw or []):
            if r is None or (kind and r["kind"] != kind):
                continue
            local = {}
            for slot, f in r["files"].items():
                p = self.cache.file_path(f["path"])
                local[slot] = p if os.path.isfile(p) else None
            r = dict(r, hidden=r["status"] == C.HIDDEN, local=local)
            self.rows[(r["kind"], r["id"])] = r
            out.append(r)
        return out

    def server_row(self, kind, iid):
        """지금 서버의 그 행 (parse_row 모양) 또는 None"""
        got = self._select({"kind": eq(kind), "id": eq(iid)})
        rows = [r for r in (parse_row(x) for x in got or []) if r]
        return rows[0] if rows else None

    # ----- 쓰기 -----
    def save(self, kind, iid, data, files=None, sort=None):
        """항목 하나를 서버에 저장합니다 (없으면 만들고 있으면 고침). 저장한 행 (parse_row 모양)을 돌려줍니다.
        data: 종류별 정보 (core.content.validate 로 검사·정리). files: {칸: 올릴 파일 경로 또는 None(그 칸 비우기)}
        - 주지 않은 칸은 서버에 있던 그대로 둡니다. 지문이 서버와 같은 파일은 다시 올리지 않습니다.
        - 꼭 있어야 하는 칸(core.content.REQUIRED)이 빠지면 거절합니다. 상태(숨김)는 바꾸지 않습니다 (새 항목은 보임).
        sort: 목록 순서 (생략하면 새 항목은 0, 있던 항목은 그대로)."""
        files = dict(files or {})
        errors = []
        bad_id = C.check_id(iid)
        if kind not in C.KINDS:
            errors.append("모르는 종류예요")
        elif bad_id:
            errors.append(bad_id)
        if errors:
            raise ContentInvalidError(errors)
        clean, errors = C.validate(kind, data, id=iid)
        for slot in files:
            if slot not in C.SLOTS[kind]:
                errors.append(f"모르는 그림 칸이에요: {slot}")
        if errors:
            raise ContentInvalidError(errors)
        local = {}
        for slot, path in files.items():                # 올리기 전에 모든 파일을 검사
            if path is not None:
                local[slot] = read_local(kind, slot, path)
        if sort is not None and (C._int(sort) is None or not -100000 <= C._int(sort) <= 100000):
            raise ContentInvalidError(["순서(sort)는 -100000~100000 사이의 정수로 적어 주세요"])
        self._need_login()
        cur = self.server_row(kind, iid)
        entries = {s: dict(f) for s, f in (cur["files"] if cur else {}).items()}
        for slot, path in files.items():
            if path is None:
                entries.pop(slot, None)
        missing = C.missing_slots(kind, iid, set(entries) | set(local))
        if missing:
            raise ContentInvalidError([f"{C.SLOT_NAMES[s]}을 넣어 주세요" for s in missing])
        for slot, (data_bytes, info) in local.items():
            sha = sha256(data_bytes)
            old = entries.get(slot)
            if old and old.get("sha") and sha[:len(old["sha"])] == old["sha"]:
                continue                                # 서버와 같은 파일: 다시 올리지 않음
            path = f"{kind}/{iid}/{file_name(slot, info['format'])}"
            try:
                self.client.upload(BUCKET, path, data_bytes, content_type=CONTENT_TYPES[info["format"]], upsert=True,
                                   cache_control=CACHE_SECONDS)
            except OnlineError as e:
                raise content_error(e, kind, iid) from e
            entries[slot] = {"path": path, "sha": sha, "w": info["w"], "h": info["h"], "bytes": info["bytes"]}
        values = {"data": clean, "files": entries}
        if sort is not None:
            values["sort"] = C._int(sort)
        if cur is None:
            row = dict(values, kind=kind, id=iid)
            row.setdefault("sort", 0)
            try:
                self.client.insert(TABLE, [row], returning=False)
            except OnlineError as e:
                raise content_error(e, kind, iid) from e
        else:
            self._patch(kind, iid, values)
        got = self.server_row(kind, iid)
        if got is None:
            raise ContentPermissionError()
        return got

    def set_status(self, kind, iid, status):
        """숨기기(status 'hidden': 상점에서 빠지고 가진 사람은 계속 씀) / 다시 보이기('active').
        서버에 아직 없는 내장 항목을 숨기면 내장 정보와 그림으로 서버 행을 먼저 만듭니다. 바꾼 행 (parse_row 모양)"""
        if status not in (C.ACTIVE, C.HIDDEN):
            raise ContentInvalidError(["상태는 active 또는 hidden 이어야 해요"])
        if status == C.HIDDEN:
            err = C.hide_error(kind, iid, (self.rows.get((kind, iid)) or {}).get("data"))
            if err:
                raise ContentInvalidError([err])
        self._need_login()
        cur = self.server_row(kind, iid)
        if cur is None:
            b = C.bundled_item(kind, iid)
            if b is None:
                raise ContentError("서버에 없는 항목이에요")
            if status == C.ACTIVE:
                return None                             # 내장 항목은 원래 보임
            self.save(kind, iid, b["data"], {s: p for s, p in b["files"].items() if p})
        elif status == C.HIDDEN:
            err = C.hide_error(kind, iid, cur["data"])
            if err:
                raise ContentInvalidError([err])
        self._patch(kind, iid, {"status": status})
        return self.server_row(kind, iid)

    def _patch(self, kind, iid, values):
        try:
            got = self.client.update(TABLE, values, {"kind": eq(kind), "id": eq(iid)}, returning=True)
        except OnlineError as e:
            raise content_error(e, kind, iid) from e
        if not got:                                     # RLS 로 막히면 PATCH 는 오류 없이 0줄
            raise ContentPermissionError()
