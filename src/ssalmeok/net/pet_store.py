"""쌀먹 - 펫을 서버에 저장하는 곳 (Qt 없음). 배포 앱의 콘텐츠 관리 창 펫 탭(ui/windows/pets/)이 admin / owner 계정으로 씁니다.
core.petfiles.PetStore 모양이라 디버그 창의 LocalPetStore 와 같은 화면을 그대로 씁니다.
- 목록: pets 표 전체(숨긴 펫 포함)를 받고, 그림은 저장 폴더의 pets/ 캐시(net.pets.PetCache, 자동 확인과 같은 곳)에 받아 미리보기로 씀
- 저장: 모션 GIF 를 버킷 pets 의 <id>/<id>_<모션>_<가로>px.gif 로 올린 뒤(image/gif) pets 행을 씁니다.
  새 펫은 insert(같은 id 가 있으면 거절), 수정은 그 행만 PATCH. id 는 만든 뒤 바꿀 수 없습니다(서버도 막음).
  모션마다 {"path", "size", "frames", "sha"} 를 적습니다. sha(내용 지문)가 있어서 같은 이름으로 다시 올려도 rev 가 오르고
  다른 컴퓨터가 새 그림을 받습니다. 바꾸지 않은 모션(시트 포함)은 서버에 있던 그대로 둡니다.
- 지우기 대신 숨기기/다시 보이기(status hidden/active). 서버는 펫을 지우지 못하게 막아 두었습니다.
- 출력 크기(size, 64/96/128, 이슈 #287): 저장할 때 같이 적습니다. size 칸이 없는 예전 서버에는 64(기본)일 때 칸을 빼고 보내고,
  64 가 아니면 '서버가 아직 출력 크기를 몰라요' 오류를 냅니다 (서버 마이그레이션 20270101000090_pet_size.sql 이 먼저 있어야 함).
- 오류는 화면에 보일 한국어 PetError 로 바꿉니다 (권한 없음, 펫 정보가 올바르지 않음, id 바꿀 수 없음, 오프라인 등).
seed_row / sheet_entry / motion_entry 는 scripts/push_pets.py (처음 한 번 내장 펫 올리기)도 씁니다."""
import os

import ssalmeok.storage.save as store
from ssalmeok.core.animals import DEFAULT_PET_SIZE
from ssalmeok.core.petfiles import (MOTION_NAMES, MOTIONS, PetError, PetStore, check_id, clean_name, gif_info_bytes,
                                    missing_motions, parse_size, parse_weight, png_info_bytes, read_sources, sha_of,
                                    target_name)
from ssalmeok.net.client import ApiError, AuthError, NetError, OnlineError, eq, friendly
from ssalmeok.net.pets import (BUCKET, HIDDEN, KINDS, MAX_GIF_BYTES, MAX_GIF_SIDE, TABLE, PetCache, old_columns, parse_row,
                               select_rows)

ACTIVE = "active"
MAX_WEIGHT = 1000               # 서버 pets.weight 검사와 같음
MAX_NAME = 40                   # 서버 pets.name 길이 검사와 같음
MAX_ID = 32                     # 서버 pets.id 길이 검사와 같음
CACHE_SECONDS = 300             # 올린 그림의 공개 주소 캐시 시간 (기본 1시간보다 짧게: 고친 그림이 빨리 퍼지게)
NO_PERMISSION = "콘텐츠 관리 권한이 없어요. (관리자만)"
NO_SIZE_COLUMN = "서버가 아직 출력 크기를 몰라요. 서버를 먼저 올려 주세요. (64px 은 저장할 수 있어요)"
CONTENT_TYPES = {"gif": "image/gif", "png": "image/png"}


def pet_error(e, aid=""):
    """서버 오류를 화면에 보일 PetError 로"""
    if isinstance(e, PetError):
        return e
    if isinstance(e, NetError):
        return PetError(str(e))
    if isinstance(e, AuthError):
        return PetError("로그인이 풀렸어요. 다시 로그인해 주세요.")
    if isinstance(e, ApiError):
        text = f"{e.message} {e.code}".lower()
        body = e.body if isinstance(e.body, dict) else {}
        if e.matches("pet_invalid", "pet_id_immutable"):
            return PetError(friendly(e))
        if old_columns(e):                                  # size 칸이 없는 예전 서버
            return PetError(NO_SIZE_COLUMN)
        if e.code == "42501" or e.status == 403 or str(body.get("statusCode")) == "403" or "row-level security" in text:
            return PetError(NO_PERMISSION)
        if e.code == "23505" or e.status == 409 or str(body.get("statusCode")) == "409":
            return PetError(f"'{aid}' 는 이미 서버에 있는 코드값이에요" if aid else "이미 서버에 있는 펫이에요")
        if e.code in ("23514", "22P02", "23502"):          # 검사 조건 (이름 길이, 가중치 범위 등)
            return PetError("펫 정보가 올바르지 않아요.")
        if e.status == 413 or str(body.get("statusCode")) == "413" or "too large" in text:
            return PetError("그림 파일이 너무 커요 (2MB 까지)")
        return PetError(friendly(e))
    if isinstance(e, OnlineError):
        return PetError(str(e))
    return PetError(f"저장하지 못했어요 ({e.__class__.__name__})")


# ---------- 서버에 적을 모양 (순수) ----------
def motion_entry(aid, motion, data, info=None):
    """모션 GIF 하나 -> (버킷 경로, motions 칸 값, content-type). info: gif 헤더 (없으면 읽음)"""
    if info is None:
        info = gif_info_bytes(data)
    path = f"{aid}/{target_name(aid, motion, info['width'])}"
    return path, {"path": path, "size": int(info["width"]), "frames": int(info["frames"]), "sha": sha_of(data)}, \
        CONTENT_TYPES["gif"]


def sheet_entry(aid, data, frames=None, fps=None):
    """시트 PNG -> (버킷 경로, motions["sheet"] 값, content-type). frames / fps: animals.json 의 시트 항목 ({"walk": 4})"""
    png_info_bytes(data)
    path = f"{aid}/{aid}_sheet.png"
    entry = {"path": path, "sha": sha_of(data)}
    if frames:
        entry["frames"] = dict(frames)
    if fps:
        entry["fps"] = dict(fps)
    return path, entry, CONTENT_TYPES["png"]


def check_upload(motion, data, info):
    """올릴 GIF 가 서버 한도 안인지"""
    if len(data) > MAX_GIF_BYTES:
        raise PetError(f"{MOTION_NAMES.get(motion, motion)}: 파일이 너무 커요 (2MB 까지)")
    if info["width"] > MAX_GIF_SIDE or info["height"] > MAX_GIF_SIDE:
        raise PetError(f"{MOTION_NAMES.get(motion, motion)}: 그림이 너무 커요 ({MAX_GIF_SIDE}px 까지)")


def check_fields(aid, name, weight):
    """서버 검사와 같은 규칙으로 미리 확인. (이름, 가중치)"""
    if len(aid) > MAX_ID:
        raise PetError(f"코드값은 {MAX_ID}자까지 쓸 수 있어요")
    name = clean_name(name)
    if len(name) > MAX_NAME:
        raise PetError(f"이름은 {MAX_NAME}자까지 쓸 수 있어요")
    weight = parse_weight(weight)
    if weight > MAX_WEIGHT:
        raise PetError(f"가중치는 {MAX_WEIGHT} 이하로 적어 주세요")
    return name, weight


def seed_row(aid, name, weight, motions, fps=None, size=None):
    """pets 행 (insert/upsert 에 그대로). status 는 적지 않습니다 (새 펫은 기본 active, 있던 펫은 그대로).
    size: 출력 크기 (None 이면 적지 않음: 서버 기본 64)"""
    row = {"id": aid, "name": name, "weight": weight, "motions": motions}
    if fps:
        row["fps"] = int(fps)
    if size is not None:
        row["size"] = int(size)
    return row


# ---------- 저장할 곳 ----------
class ServerPetStore(PetStore):
    """서버 pets 표와 버킷. client: 로그인한 사용자 토큰을 보내는 net.client.Client (ctl.online.client),
    auth: net.auth.Auth (로그인했는지 확인). save_dir: 미리보기 그림 캐시가 있는 저장 폴더 (생략하면 앱 저장 폴더)."""
    remote = True
    can_rename = False
    hide_only = True
    title = "서버"

    def __init__(self, client, auth, save_dir=None):
        self.client = client
        self.auth = auth
        self.cache = PetCache(save_dir or store.SAVE_DIR, client)
        self.rows = {}                  # 마지막 목록 {id: 줄}
        self.sized = None               # 서버에 출력 크기(size) 칸이 있는지 (목록을 받은 뒤 True/False, 모르면 None)

    def where(self, aid):
        return f"서버 pets/{aid}/"

    def _need_login(self):
        if self.auth is not None and not getattr(self.auth, "logged_in", True):
            raise PetError("로그인이 필요해요.")

    # ----- 읽기 -----
    def _row(self, p):
        files = {}
        for k in KINDS:
            it = p["motions"].get(k)
            path = self.cache.file_path(it["path"]) if it else None
            files[k] = path if path and os.path.isfile(path) else None
        hidden = p["status"] == HIDDEN
        note = f"rev {p['rev']}" + (" · 숨김 (뽑기에서 빠짐)" if hidden else "")
        return {"id": p["id"], "name": p["name"], "weight": _plain(p["weight"]), "hidden": hidden, "files": files,
                "note": note, "rev": p["rev"], "size": p["size"]}

    def list(self):
        """서버의 모든 펫 (숨긴 펫 포함). 미리보기 그림은 캐시에 받아 둡니다 (자동 확인과 같은 캐시)."""
        try:
            raw, self.sized = select_rows(self.client)
            self.cache.sync(raw)
        except OnlineError as e:
            raise pet_error(e) from e
        rows = [self._row(p) for p in (parse_row(r) for r in raw or []) if p]
        self.rows = {r["id"]: r for r in rows}
        return rows

    def get(self, aid):
        if aid not in self.rows:
            self.list()
        if aid not in self.rows:
            raise PetError(f"'{aid}' 펫이 서버에 없어요")
        return dict(self.rows[aid])

    def _server_row(self, aid):
        try:
            got = self.client.select(TABLE, "id,status,motions", {"id": eq(aid)})
        except OnlineError as e:
            raise pet_error(e, aid) from e
        return got[0] if got else None

    # ----- 쓰기 -----
    def _size_field(self, size):
        """행에 적을 출력 크기 (None 이면 적지 않음). size 칸이 없는 예전 서버면 64 는 빼고 보냄 (64 가 아니면 서버가 거절 -> 안내)"""
        size = parse_size(size)
        if size is None or (size == DEFAULT_PET_SIZE and self.sized is False):
            return None
        return size

    def _upload(self, aid, sources):
        """새 GIF 들을 올리고 {모션: motions 칸 값} 을 돌려줍니다"""
        got = read_sources(sources)
        out = {}
        for m in MOTIONS:
            if m not in got:
                continue
            data, info = got[m]
            check_upload(m, data, info)
            path, entry, ctype = motion_entry(aid, m, data, info)
            try:
                self.client.upload(BUCKET, path, data, content_type=ctype, upsert=True, cache_control=CACHE_SECONDS)
            except OnlineError as e:
                raise pet_error(e, aid) from e
            out[m] = entry
        return out

    def add(self, aid, name, weight, sources, size=None):
        """새 펫: 세 모션 GIF 를 올리고 행을 만듭니다. 만든 행. size: 출력 크기 (None 이면 서버 기본 64)"""
        aid = (aid or "").strip()
        err = check_id(aid, set(self.rows))
        if err:
            raise PetError(err)
        name, weight = check_fields(aid, name, weight)
        size = self._size_field(size)
        missing = missing_motions(sources)
        if missing:
            raise PetError(f"새 펫은 세 모션이 모두 있어야 해요 (빠짐: {', '.join(missing)})")
        read_sources(sources)                       # 올리기 전에 모두 GIF 인지 확인
        self._need_login()
        if self._server_row(aid) is not None:
            raise PetError(f"'{aid}' 는 이미 서버에 있는 코드값이에요")
        motions = self._upload(aid, sources)
        row = seed_row(aid, name, weight, motions, size=size)
        try:
            self.client.insert(TABLE, [row], returning=False)
        except OnlineError as e:
            raise pet_error(e, aid) from e
        return row

    def update(self, old_id, new_id, name, weight, sources, size=None):
        """펫 고치기: 이름·가중치·출력 크기와 새로 넣은 모션만. id 는 바꿀 수 없습니다. 고친 값.
        size: 출력 크기 (None 이면 서버 값 그대로)"""
        sources = sources or {}
        if new_id and new_id != old_id:
            raise PetError("펫 코드(id)는 바꿀 수 없어요.")
        name, weight = check_fields(old_id, name, weight)
        size = self._size_field(size)
        read_sources(sources)
        self._need_login()
        cur = self._server_row(old_id)
        if cur is None:
            raise PetError(f"'{old_id}' 펫이 서버에 없어요")
        motions = dict(cur.get("motions") or {}) if isinstance(cur.get("motions"), dict) else {}
        motions.update(self._upload(old_id, sources))
        values = {"name": name, "weight": weight, "motions": motions}
        if size is not None:
            values["size"] = size
        self._patch(old_id, values)
        return dict(values, id=old_id)

    def set_hidden(self, aid, hidden):
        """숨기기(hidden=True: 뽑기에서 빠지고 가진 사람에게만 보임) / 다시 보이기"""
        self._need_login()
        self._patch(aid, {"status": HIDDEN if hidden else ACTIVE})

    def _patch(self, aid, values):
        try:
            got = self.client.update(TABLE, values, {"id": eq(aid)}, returning=True)
        except OnlineError as e:
            raise pet_error(e, aid) from e
        if not got:                                 # RLS 로 막히면 PATCH 는 오류 없이 0줄
            raise PetError(NO_PERMISSION)


def _plain(w):
    """가중치 보이기: 1.0 -> 1"""
    try:
        return int(w) if float(w).is_integer() else w
    except (TypeError, ValueError):
        return w
