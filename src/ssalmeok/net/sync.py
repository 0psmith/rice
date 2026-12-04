"""쌀먹 - 기록 동기화 (화면과 무관). 판단 규칙은 순수 함수이고, SyncEngine 이 client 로 서버와 주고받습니다.
규칙 (docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md "동기화 규칙"):
- 올리기: 로그인 상태에서 바뀐 것이 있으면 60초마다, 그리고 끌 때 saves 에 upsert 합니다. 화면이 타이머로 부릅니다.
- 한 기기만 쓰기: 다른 기기(device_id 가 다름)가 2분 안에 올렸으면 OTHER_DEVICE ("다른 기기에서 하고 있어요").
  이어 하면(take_over) 서버 기록을 받아 오고, 그 뒤부터 이 기기가 씁니다.
- 켤 때: 마지막 동기화 뒤 바뀐 쪽을 씁니다. 둘 다 바뀌었으면 CONFLICT 로 두 기록 요약을 보여 주고 고르게 합니다.
  고르지 않은 쪽은 저장 폴더에 data.json.sync-<시각>.bak 으로 남깁니다 (불러오기로 다시 쓸 수 있는 모양).
- 처음 로그인(이 기기에서 그 사용자와 동기화한 적 없음): 서버가 비었으면 올리고, 같으면 그대로, 다르면 CONFLICT.
  다만 이 기기 기록이 아직 아무것도 하지 않은 기록(총 입력 0)이면 묻지 않고 받습니다.
- 더 새 버전이 쓴 기록: 서버 행의 app_version 이 이 앱보다 새 버전이면(OUTDATED) 올리지도 받지도 않습니다.
  새 버전에서 생긴 작물·스킨·효과·동물을 이 앱은 몰라서 정리(clean_farm)하며 지워 버리고, 그것을 올리면 모든 기기에서
  산 것이 사라지기 때문입니다. 이 컴퓨터 기록은 그대로 두고, 앱을 업데이트하면(버전이 같거나 더 새 것) 다시 이어집니다.
  올리기 바로 전에는 늘 서버 행의 app_version 을 다시 봅니다 (60초마다 읽는 기기·시각 정보에 같이 읽음).
동기화 상태는 저장 폴더의 sync.json 에 둡니다: {version, device_id, user_id, last_synced_server_updated_at,
last_synced_local_hash}. 올리는 것은 농장 기록(farm)과 총 입력 횟수(total)뿐이고, 창 설정(settings)은 올리지 않습니다.
어떤 키를 눌렀는지는 원래 어디에도 없고, 횟수만 있습니다."""
import datetime
import hashlib
import json
import os
import platform
import time
import uuid
from dataclasses import dataclass

from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.farm import clean_farm_report
from ssalmeok.net.client import ApiError, AuthError, OnlineError, eq
from ssalmeok.storage.save import build_export
from ssalmeok.update.version import VERSION, is_newer

STATE_NAME = "sync.json"
STATE_VERSION = 1
BACKUP_PREFIX = "data.json.sync-"
UPLOAD_EVERY = 60               # 바뀐 것이 있으면 이 간격(초)으로 올림
LEASE_SECS = 120                # 다른 기기가 이 시간 안에 올렸으면 그 기기가 쓰는 중으로 봄
TABLE = "saves"
COLUMNS = "user_id,farm,level,total,app_version,device_id,device_name,updated_at"
META_COLUMNS = "device_id,device_name,updated_at,app_version"     # 올리기 전 확인용 (가벼운 읽기)

UPLOAD, DOWNLOAD, CONFLICT, NOTHING, OTHER_DEVICE = "upload", "download", "conflict", "nothing", "other_device"
OUTDATED = "outdated"                   # 서버 기록을 더 새 버전이 썼음: 올리지도 받지도 않음
LOCAL, SERVER = "local", "server"       # 충돌에서 고른 쪽
_FETCH = object()                       # upload(checked=...) 를 주지 않음: 올리기 전에 서버 행을 새로 읽음


class ServerNewerError(OnlineError):
    """서버 기록을 이 앱보다 새 버전이 썼어요. 올리거나 받으면 새 버전에서 산 것이 지워지므로 멈춥니다.
    version: 서버 기록을 쓴 버전"""

    def __init__(self, version):
        super().__init__(f"다른 기기에서 더 새 버전(v{version})으로 저장한 기록이 있어요. 쌀먹을 업데이트해 주세요.")
        self.version = version


@dataclass
class Decision:
    """할 일. action: UPLOAD / DOWNLOAD / CONFLICT / NOTHING / OTHER_DEVICE / OUTDATED.
    local / server: 기록 요약 (CONFLICT 때 화면이 보여 줌), device_name: OTHER_DEVICE 일 때 그 기기 이름,
    server_version: OUTDATED 일 때 서버 기록을 쓴 (더 새) 버전"""
    action: str
    local: dict = None
    server: dict = None
    device_name: str = ""
    server_version: str = ""


# ---------- 순수 규칙 ----------
def normalize(total, farm):
    """비교·해시용으로 정리한 (total, farm). 서버(jsonb)를 거치며 바뀔 수 있는 모양(키 순서, 숫자 표기)을 맞춥니다."""
    try:
        total = max(0, int(total))
    except (TypeError, ValueError, OverflowError):
        total = 0
    farm, _ = clean_farm_report(farm if isinstance(farm, dict) else {})
    farm["exp"] = max(farm["exp"], total)
    return total, farm


def record_hash(total, farm):
    """기록(total, farm)의 sha256. 같은 내용이면 어느 기기·서버를 거쳐도 같은 값"""
    total, farm = normalize(total, farm)
    text = json.dumps({"total": total, "farm": farm}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def summary(total, farm, when=None):
    """고르기 화면에 보여 줄 요약: {level, coins, gems, animals(가진 종류 수), total, time}"""
    total, farm = normalize(total, farm)
    return {"level": level_of(farm["exp"]), "coins": farm["coins"], "gems": farm["gems"],
            "animals": len(farm["animals"]), "total": total, "time": when}


def parse_time(text):
    """서버 시각(ISO 8601, 예: 2026-12-04T01:02:03.123456+00:00) -> 벽시계 초. 읽지 못하면 None"""
    if not isinstance(text, str) or not text:
        return None
    try:
        t = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return t.timestamp()


def other_device_active(meta, device_id, now, lease=LEASE_SECS):
    """서버 기록을 다른 기기가 lease 초 안에 올렸으면 True"""
    if not isinstance(meta, dict) or not meta.get("device_id") or meta.get("device_id") == device_id:
        return False
    t = parse_time(meta.get("updated_at"))
    return t is not None and now - t < lease


def server_newer(row, app_version=VERSION):
    """서버 행(전체든 기기·시각만이든)의 app_version 이 app_version 보다 새 버전이면 그 버전 글자 (앞의 v 는 뺌), 아니면 ''.
    버전이 없거나 버전 모양이 아니면 새 버전으로 보지 않습니다."""
    v = row.get("app_version") if isinstance(row, dict) else None
    if not isinstance(v, str):                  # 서버 칸은 글자(text): 다른 모양이면 버전으로 보지 않음
        return ""
    v = v.strip()
    return v.lstrip("vV") if v and is_newer(v, app_version) else ""


def decide_start(state, local_total, local_farm, server, device_id, user_id, now, local_time=None,
                 app_version=VERSION):
    """켤 때(또는 로그인 직후) 할 일. state: sync.json 내용(dict), server: saves 행(없으면 None).
    app_version: 이 앱 버전 (서버 기록이 더 새 버전이면 OUTDATED: 올리지도 받지도 않음)."""
    local_hash = record_hash(local_total, local_farm)
    local_sum = summary(local_total, local_farm, local_time)
    if not server:
        return Decision(UPLOAD, local_sum)
    server_sum = summary(server.get("total"), server.get("farm"), server.get("updated_at"))
    newer = server_newer(server, app_version)
    if newer:                                   # 같은 내용처럼 보여도: 정리하며 모르는 것을 뺀 비교라 믿을 수 없음
        return Decision(OUTDATED, local_sum, server_sum, server_version=newer)
    if other_device_active(server, device_id, now):
        return Decision(OTHER_DEVICE, local_sum, server_sum, str(server.get("device_name") or ""))
    server_hash = record_hash(server.get("total"), server.get("farm"))
    if server_hash == local_hash:
        return Decision(NOTHING, local_sum, server_sum)
    known = state.get("user_id") == user_id and state.get("last_synced_local_hash")
    if not known:                               # 이 기기에서 이 사용자와 처음
        if local_sum["total"] == 0:
            return Decision(DOWNLOAD, local_sum, server_sum)
        return Decision(CONFLICT, local_sum, server_sum)
    base = state.get("last_synced_local_hash")
    local_changed = local_hash != base
    server_changed = (server.get("updated_at") != state.get("last_synced_server_updated_at")
                      and server_hash != base)
    if local_changed and server_changed:
        return Decision(CONFLICT, local_sum, server_sum)
    if server_changed:
        return Decision(DOWNLOAD, local_sum, server_sum)
    if local_changed:
        return Decision(UPLOAD, local_sum, server_sum)
    return Decision(NOTHING, local_sum, server_sum)


def decide_periodic(state, local_total, local_farm, meta, device_id, user_id, now, app_version=VERSION):
    """켜 있는 동안(60초마다, 끌 때) 할 일. meta: 서버 행의 {device_id, device_name, updated_at, app_version} (없으면 None).
    서버 기록을 더 새 버전이 썼으면 OUTDATED (올리지 않음).
    서버가 마지막 동기화 뒤 다른 기기 때문에 바뀌었으면 덮어쓰지 않고 OTHER_DEVICE(2분 안) / CONFLICT 를 돌려줍니다.
    CONFLICT 이면 화면은 decide_start 처럼 전체 기록을 받아 고르게 합니다 (check_start)."""
    newer = server_newer(meta, app_version)
    if newer:
        return Decision(OUTDATED, server_version=newer)
    if state.get("user_id") != user_id or not state.get("last_synced_local_hash"):
        return Decision(CONFLICT) if meta else Decision(UPLOAD)
    if meta and meta.get("updated_at") != state.get("last_synced_server_updated_at"):
        if meta.get("device_id") != device_id:
            if other_device_active(meta, device_id, now):
                return Decision(OTHER_DEVICE, device_name=str(meta.get("device_name") or ""))
            return Decision(CONFLICT)
    if record_hash(local_total, local_farm) != state.get("last_synced_local_hash"):
        return Decision(UPLOAD)
    if not meta:                                # 서버 기록이 지워졌음 (계정 초기화 등): 다시 올림
        return Decision(UPLOAD)
    return Decision(NOTHING)


def due(last_upload, now, every=UPLOAD_EVERY):
    """마지막으로 올린 뒤 every 초가 지났는지 (last_upload 가 None 이면 True)"""
    return last_upload is None or now - last_upload >= every


# ---------- 파일 ----------
def _atomic_write(path, text):
    tmp = path + ".tmp"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _free_name(base):
    name, i = base, 0
    while os.path.exists(name):
        i += 1
        name = f"{base}-{i}"
    return name


def load_state(save_dir):
    """sync.json (없거나 깨졌으면 빈 상태). device_id 가 없으면 새로 만들어 저장합니다 (기기마다 한 번)."""
    path = os.path.join(save_dir, STATE_NAME)
    try:
        with open(path, "r", encoding="utf-8") as f:
            st = json.load(f)
        if not isinstance(st, dict):
            st = {}
    except (OSError, ValueError):
        st = {}
    if not isinstance(st.get("device_id"), str) or not st["device_id"]:
        st = {"device_id": str(uuid.uuid4())}
        save_state(save_dir, st)
    st["version"] = STATE_VERSION
    return st


def save_state(save_dir, state):
    state = dict(state, version=STATE_VERSION)
    try:
        _atomic_write(os.path.join(save_dir, STATE_NAME), json.dumps(state, ensure_ascii=False, indent=1))
        return True
    except OSError:
        return False


def write_backup(save_dir, total, farm, settings=None, label="", now=None):
    """고르지 않은 기록을 저장 폴더에 data.json.sync-<시각>[-<label>].bak 으로 남깁니다 (설정의 '불러오기'로 다시 쓸 수 있는
    내보내기 모양, 창 위치 같은 컴퓨터별 설정은 뺌). 남긴 경로"""
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    name = f"{BACKUP_PREFIX}{stamp}" + (f"-{label}" if label else "") + ".bak"
    path = _free_name(os.path.join(save_dir, name))
    _atomic_write(path, json.dumps(build_export(total, settings or {}, farm), ensure_ascii=False, indent=1))
    return path


# ---------- 엔진 ----------
class SyncEngine:
    """로그인한 사용자 한 명의 기록 동기화. 네트워크를 쓰므로 화면은 스레드에서 부릅니다.
    auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth). save_dir: 저장 폴더 (sync.json, .bak 을 둠).
    device_name: 다른 기기에 보여 줄 이 기기 이름 (기본은 컴퓨터 이름). clock: 벽시계 (테스트용)."""

    def __init__(self, client, auth, save_dir, device_name=None, clock=time.time, app_version=VERSION):
        self.client = client
        self.auth = auth
        self.save_dir = save_dir
        self.device_name = device_name or platform.node() or "이 컴퓨터"
        self.clock = clock
        self.app_version = app_version
        self.state = load_state(save_dir)
        self.last_upload = None             # 마지막으로 올린 시각 (due 판단용)

    @property
    def device_id(self):
        return self.state["device_id"]

    def _user(self):
        uid = self.auth.user_id
        if not uid or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")
        return uid

    # ----- 서버 -----
    def fetch_server(self):
        """내 서버 기록 (없으면 None)"""
        rows = self.client.select(TABLE, COLUMNS, {"user_id": eq(self._user())}, limit=1)
        return rows[0] if rows else None

    def fetch_meta(self):
        """내 서버 기록의 기기·시각·버전만 (없으면 None)"""
        rows = self.client.select(TABLE, META_COLUMNS, {"user_id": eq(self._user())}, limit=1)
        return rows[0] if rows else None

    # ----- 판단 -----
    def check_start(self, total, farm, local_time=None):
        """켤 때·로그인 직후: (Decision, 서버 행). 서버 행은 DOWNLOAD/CONFLICT 처리에 그대로 넘깁니다."""
        uid = self._user()
        server = self.fetch_server()
        d = decide_start(self.state, total, farm, server, self.device_id, uid, self.clock(), local_time,
                         self.app_version)
        if d.action == NOTHING and server:
            self._mark(uid, server.get("updated_at"), record_hash(total, farm))
        return d, server

    def _periodic(self, total, farm):
        uid = self._user()
        meta = self.fetch_meta()
        d = decide_periodic(self.state, total, farm, meta, self.device_id, uid, self.clock(), self.app_version)
        return d, meta

    def check_periodic(self, total, farm):
        """60초마다·끌 때: Decision (서버에서는 기기·시각·버전만 읽음)"""
        return self._periodic(total, farm)[0]

    def tick(self, total, farm, force=False):
        """화면 타이머가 부르는 한 번: 때가 됐고(force 면 늘) 할 일이 UPLOAD 면 올립니다. 돌려주는 값: Decision
        (UPLOAD 면 올린 뒤의 것, OTHER_DEVICE / CONFLICT / OUTDATED 면 올리지 않았으니 화면이 묻기·알리기)"""
        if not force and not due(self.last_upload, self.clock()):
            return Decision(NOTHING)
        d, meta = self._periodic(total, farm)
        if d.action == UPLOAD:
            self.upload(total, farm, checked=meta)          # 방금 읽은 버전으로 확인 (다시 읽지 않음)
        return d

    def _refuse_newer(self, row):
        """서버 행을 이 앱보다 새 버전이 썼으면 ServerNewerError (올리기·받기 전에 부름)"""
        newer = server_newer(row, self.app_version)
        if newer:
            raise ServerNewerError(newer)

    # ----- 하기 -----
    def upload(self, total, farm, checked=_FETCH):
        """이 기기 기록을 서버에 올리고(upsert) 동기화 상태를 고칩니다. 서버가 돌려준 행.
        checked: 방금 읽은 서버 행(전체 또는 기기·시각·버전, 없으면 None). 주지 않으면 올리기 전에 새로 읽습니다.
        서버 기록을 더 새 버전이 썼으면 올리지 않고 ServerNewerError."""
        uid = self._user()
        if checked is _FETCH:
            checked = self.fetch_meta()
        self._refuse_newer(checked)
        total, farm = normalize(total, farm)
        row = {"user_id": uid, "farm": farm, "level": level_of(farm["exp"]), "total": total,
               "app_version": self.app_version, "device_id": self.device_id, "device_name": self.device_name}
        try:
            rows = self.client.upsert(TABLE, row, on_conflict="user_id")
        except ApiError as e:
            if e.matches("save_version_older"):     # 확인한 뒤 올리기 전 사이에 새 버전이 씀 (서버 트리거가 막음)
                raise ServerNewerError(str(e.details or "?")) from e
            raise
        back = rows[0] if isinstance(rows, list) and rows else {}
        self._mark(uid, back.get("updated_at"), record_hash(total, farm))
        self.last_upload = self.clock()
        return back

    def download(self, server=None):
        """서버 기록을 (total, farm) 으로 받아 동기화 상태를 고칩니다. 화면은 Game.replace 와 저장을 합니다.
        server 를 주면 다시 받지 않고 그 행을 씁니다. 서버 기록이 없으면 None."""
        uid = self._user()
        server = server or self.fetch_server()
        if not server:
            return None
        self._refuse_newer(server)                  # 모르는 것을 지운 채 이 컴퓨터에 쓰지 않음
        total, farm = normalize(server.get("total"), server.get("farm"))
        self._mark(uid, server.get("updated_at"), record_hash(total, farm))
        self.last_upload = self.clock()
        return total, farm

    def resolve(self, choice, total, farm, server, settings=None):
        """CONFLICT 에서 고른 쪽으로 맞춥니다. 고르지 않은 쪽은 .bak 으로 남깁니다.
        choice=LOCAL: 서버 기록을 남기고 이 기기 기록을 올림 -> (None, 남긴 경로)
        choice=SERVER: 이 기기 기록을 남기고 서버 기록을 받음 -> ((total, farm), 남긴 경로)
        고르는 사이 더 새 버전이 서버에 썼거나 server 가 더 새 버전의 것이면 아무것도 하지 않고 ServerNewerError."""
        if choice == LOCAL:
            meta = self.fetch_meta()                # 고르는 동안 시간이 지났을 수 있음: 올리기 전에 버전을 다시 봄
            self._refuse_newer(meta)
            path = None
            if server:
                s_total, s_farm = normalize(server.get("total"), server.get("farm"))
                path = write_backup(self.save_dir, s_total, s_farm, None, "server", self.clock())
            self.upload(total, farm, checked=meta)
            return None, path
        if choice == SERVER:
            self._refuse_newer(server)
            path = write_backup(self.save_dir, total, farm, settings, "local", self.clock())
            return self.download(server), path
        raise ValueError(f"choice 는 {LOCAL!r} / {SERVER!r} 중 하나예요")

    def take_over(self, total, farm, settings=None, claim=False):
        """다른 기기에서 하던 것을 이 기기에서 이어 합니다: 이 기기 기록을 .bak 으로 남기고 서버 기록을 받습니다.
        claim: 받은 기록(없으면 이 기기 기록)을 바로 이 기기 이름으로 올려 '여기서 하는 중'으로 표시 (같은 읽기로 버전 확인).
        받은 기록 (total, farm) (서버 기록이 없으면 None), 남긴 경로.
        서버 기록을 더 새 버전이 썼으면 아무것도 하지 않고 ServerNewerError."""
        self._user()                                # 로그인 확인 (백업을 만들기 전에)
        server = self.fetch_server()
        self._refuse_newer(server)
        path = write_backup(self.save_dir, total, farm, settings, "local", self.clock())
        got = self.download(server) if server else None
        if claim:
            self.upload(*(got or (total, farm)), checked=server)
        return got, path

    def _mark(self, uid, server_updated_at, local_hash):
        self.state.update({"user_id": uid, "last_synced_server_updated_at": server_updated_at,
                           "last_synced_local_hash": local_hash})
        save_state(self.save_dir, self.state)

    def forget(self):
        """로그아웃·계정 삭제 뒤: 사용자 기준점을 지웁니다 (device_id 는 그대로)"""
        self.state = {"device_id": self.device_id}
        save_state(self.save_dir, self.state)
        self.last_upload = None
