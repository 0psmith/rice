"""쌀먹 Qt - 온라인 기능 관리 (OnlineService). Controller 가 가지고 있고(ctl.online), 화면은 이것만 부릅니다.
통신은 net/ 패키지(Qt 없음)가 하고, 여기서는 언제 부를지와 결과를 화면 상태로 바꾸는 일을 맡습니다.
- 네트워크 일은 모두 스레드에서 하고, 결과는 finished 시그널로 화면 스레드에 돌아옵니다 (화면이 멈추지 않게).
- 상태가 바뀌면 ctl.changed 로 종류 'online' 을 알립니다 (계정·친구 창, 상단 바의 동기화 표시, 우클릭 메뉴).
- 켤 때: 기억해 둔 로그인(SecretStore 의 refresh token)을 되살리고, 프로필을 받고, 동기화 시작 판단(check_start)을 합니다.
  서버에 닿지 않으면 상태만 'offline' 으로 두고 오류 상자는 띄우지 않습니다. 60초마다 다시 해 봅니다.
- 켜 있는 동안: 60초마다, 기록이 바뀌었으면 SyncEngine.tick 으로 올립니다. 끌 때는 짧게(약 3초까지) 한 번 더 올립니다.
- 서버 기록을 받아 쓸 때는 불러오기와 같은 길(Controller.apply_synced -> Game.replace, 저장, changed 'all')을 씁니다.
- 충돌·다른 기기 사용 중이면 asker(ui/windows/sync_choice.py 의 DialogAsker)로 묻습니다. 고르지 않은 기록은
  저장 폴더에 data.json.sync-<시각>.bak 으로 남습니다 (net/sync.py).
- 서버 기록을 더 새 버전이 썼으면(net.sync 의 OUTDATED / ServerNewerError) 상태만 'outdated' 로 두고 묻지 않습니다.
  올리지도, 받아 쓰지도 않고(이 컴퓨터 기록은 그대로), 이번 실행 동안 다시 확인하지 않습니다 ([지금 동기화]로만).
  업데이트로 앱을 다시 켜면 켤 때 판단부터 평소처럼 이어집니다.
로그인 정보(토큰, 코드)는 어디에도 적지 않습니다. 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md"""
import threading
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from ssalmeok.net import config
from ssalmeok.net import sync as S
from ssalmeok.net.account import Account, AccountError
from ssalmeok.net.auth import Auth, IdentityTakenError, LoginError
from ssalmeok.net.client import AuthError, Client, NetError, OnlineError, eq
from ssalmeok.net.social import Social
from ssalmeok.view.online import CONFLICT, OFF, OFFLINE, OTHER_DEVICE, OUTDATED, SYNCED, SYNCING, can_manage_pets

SYNC_EVERY_MS = 60 * 1000           # 켜 있는 동안 동기화 확인 간격 (바뀐 것이 있을 때만 서버에 감)
EXIT_TIMEOUT = 2.5                  # 끌 때 마지막으로 올리기를 기다리는 최대 시간(초). 창 닫기가 3초를 넘지 않게
LOGIN, LINK, MERGE = "login", "link", "merge"


def message(err):
    """오류를 화면에 보여 줄 한국어로 (net 의 오류는 이미 한국어)"""
    if isinstance(err, OnlineError):
        return str(err)
    return f"알 수 없는 문제가 생겼어요 ({err.__class__.__name__})"


def open_in_browser(url):
    """기본 브라우저로 주소를 엽니다 (주소는 이미 퍼센트 인코딩돼 있어 그대로)"""
    return QDesktopServices.openUrl(QUrl.fromEncoded(url.encode("ascii", "ignore")))


class OnlineService(QObject):
    finished = Signal(object, object, object)       # (화면 스레드에서 부를 함수, 결과, 오류)

    def __init__(self, ctl, save_dir, client=None, store=None, open_url=None, device_name=None, clock=time.time,
                 ports=None, parent=None):
        """ctl: Controller. save_dir: 저장 폴더 (sync.json, 백업, Windows 의 로그인 기억 파일).
        client / store / open_url / clock / ports 는 테스트에서 바꿔 끼웁니다 (store 를 주지 않으면 운영체제 보안 저장소)."""
        super().__init__(parent if parent is not None else ctl)
        self.ctl = ctl
        self.save_dir = save_dir
        self.enabled = config.enabled()
        self.client = client or Client()
        if store is None:
            from ssalmeok.platform.secret_store import SecretStore
            store = SecretStore(save_dir)
        self.auth = Auth(self.client, store=store)
        self.account = Account(self.client, self.auth)
        self.social = Social(self.client, self.auth)
        self.device_name = device_name
        self.clock = clock
        self.ports = ports
        self.open_url = open_url or open_in_browser
        self.asker = None               # 충돌·다른 기기를 묻는 곳 (MainWindow 가 DialogAsker 를 넣음). 없으면 묻지 않음
        self._sync = None               # SyncEngine (처음 로그인할 때 만듦: 로그인하지 않으면 sync.json 도 만들지 않음)

        # 화면 상태
        self.profile = None             # {user_id, nickname, role, public_rank} (없으면 None)
        self.need_profile = False       # 로그인했지만 프로필이 없음 (처음 로그인: 닉네임 정하기)
        self.status = OFF               # 동기화 상태 (view/online.py 의 STATUSES)
        self.other_name = ""            # 다른 기기 이름 (status 가 other_device 일 때)
        self.server_version = ""        # 서버 기록을 쓴 더 새 버전 (status 가 outdated 일 때)
        self.error = ""                 # 마지막 실패 글 (계정 창에 보임)
        self.notice = ""                # 마지막 안내 글 (백업 위치, 연결함 등)
        self.login_kind = None          # 브라우저 로그인 중: 'login' / 'link' / 'merge'
        self.login_provider = None
        self.login_url = ""
        self.identity_taken = None      # 연결하려던 방법이 다른 계정에 붙어 있음 (그 제공자)
        self.merge = None               # 계정 합치기 진행: {"step": "choose"/"done", ...}
        self.conflict = None            # 고르기를 기다리는 (Decision, 서버 행)

        # 안쪽 상태
        self.jobs = 0                   # 돌고 있는 스레드 일 수
        self.sync_busy = False          # 동기화 일은 한 번에 하나만
        self.started = False            # 이번 로그인에서 시작 판단을 마쳐 주기적으로 올려도 됨
        self.dismissed = False          # 충돌·다른 기기 질문에 '나중에'를 누름 (다시 묻지 않고 상태만 보여 줌)
        self.restoring = False
        self.restore_retry = False      # 켤 때 서버에 닿지 않아 로그인을 되살리지 못함: 다음에 다시
        self.asking = False
        self.closed = False
        self._pending = None            # 진행 중인 브라우저 로그인 (PendingLogin)
        self._merge_auth = None         # 계정 합치기: 합칠 계정의 로그인 (기억하지 않음, 주 로그인과 따로)
        self._login_seq = 0             # 브라우저 로그인 번호 (취소한 로그인의 결과를 버리려고)
        self._sync_idle = threading.Event()
        self._sync_idle.set()
        self.finished.connect(self._finished)
        self.timer = QTimer(self)
        self.timer.setInterval(SYNC_EVERY_MS)
        self.timer.timeout.connect(self.tick)

    # ---------- 읽기 ----------
    @property
    def sync(self):
        if self._sync is None:
            self._sync = S.SyncEngine(self.client, self.auth, self.save_dir, device_name=self.device_name,
                                      clock=self.clock)
        return self._sync

    @property
    def logged_in(self):
        return self.auth.logged_in

    @property
    def role(self):
        return (self.profile or {}).get("role") if self.logged_in else None

    @property
    def nickname(self):
        return (self.profile or {}).get("nickname") or ""

    def is_owner(self):
        return self.role == "owner"

    def can_manage_pets(self):
        return can_manage_pets(self.role)

    def identities(self):
        s = self.auth.session
        return list(s.identities) if s else []

    def view_state(self):
        """view/online.py 함수들이 읽는 상태"""
        return {"enabled": self.enabled, "logged_in": self.logged_in, "nickname": self.nickname, "role": self.role,
                "need_profile": self.need_profile, "status": self.status, "other_name": self.other_name,
                "server_version": self.server_version, "login_kind": self.login_kind}

    # ---------- 바탕: 스레드 일 ----------
    def run(self, work, done=None, name="online"):
        """work() 를 스레드에서 부르고, 끝나면 화면 스레드에서 done(결과, 오류)를 부릅니다."""
        self.jobs += 1

        def target():
            try:
                res, err = work(), None
            except Exception as e:          # 오류도 화면 스레드로 넘김 (스레드에서 그냥 죽지 않게)
                res, err = None, e
            try:
                self.finished.emit(done, res, err)
            except RuntimeError:            # 프로그램이 끝나며 이 객체가 먼저 사라짐
                pass

        threading.Thread(target=target, name=f"ssalmeok-{name}", daemon=True).start()

    def _finished(self, done, res, err):
        self.jobs -= 1
        lost = isinstance(err, AuthError) and not self.auth.logged_in and (self.profile or self.need_profile)
        if done is not None:
            done(res, err)
        if lost:                            # 로그인이 풀림 (다른 곳에서 로그아웃, 토큰 만료)
            self._signed_out(forget=False)
            self.error = "로그인이 풀렸어요. 다시 로그인해 주세요."
            self.changed()

    def call(self, work, done):
        """창들이 쓰는 일반 통신: work() 를 스레드에서, done(결과, 오류 글 또는 '')를 화면 스레드에서."""
        self.run(work, lambda res, err: done(res, message(err) if err is not None else ""))

    def changed(self):
        self.ctl.online_changed()

    def wait_idle(self, timeout=5.0):
        """테스트용: 스레드 일이 모두 끝나고 결과를 화면 스레드에서 처리할 때까지 기다립니다. 끝났으면 True."""
        from PySide6.QtCore import QCoreApplication
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            if self.jobs == 0:
                QCoreApplication.processEvents()
                if self.jobs == 0:
                    return True
            time.sleep(0.005)
        return False

    # ---------- 켤 때 ----------
    def start(self):
        """앱을 켤 때 한 번: 기억해 둔 로그인을 되살립니다 (없으면 아무 일도 없음)."""
        if not self.enabled or self.closed:
            return
        self.timer.start()
        self.restore()

    def restore(self):
        if self.restoring or self.logged_in:
            return
        self.restoring = True

        def work():
            if self.auth.restore() is None:
                return None
            return {"profile": self.account.my_profile()}

        self.run(work, self._restored, "restore")

    def _restored(self, res, err):
        self.restoring = False
        if err is None and res is None:             # 기억한 로그인 없음 (또는 더 맞지 않아 지움)
            self.restore_retry = False
            self.status = OFF
            self.changed()
            return
        if err is not None:
            if isinstance(err, NetError):           # 오프라인: 조용히 상태만 (60초마다 다시)
                self.restore_retry = not self.logged_in
                self.status = OFFLINE
            else:
                self.status = OFFLINE if self.logged_in else OFF
                self.error = message(err)
            self.changed()
            return
        self.restore_retry = False
        self._got_profile(res["profile"])

    def _got_profile(self, profile, ask=True):
        """프로필을 받은 뒤: 없으면 닉네임 정하기를 기다리고, 있으면 동기화를 시작합니다."""
        self.profile = profile
        self.need_profile = profile is None
        self.started = False
        self.dismissed = False
        if profile is None:
            self.status = OFF
            self.changed()
            return
        self.sync                                   # noqa: B018  동기화 엔진을 화면 스레드에서 만들어 둠
        self.changed()
        self.begin_sync(ask=ask)

    def _reload_profile(self):
        def work():
            return self.account.my_profile()

        def done(profile, err):
            if err is not None:
                self.status = OFFLINE
                self.changed()
                return
            self._got_profile(profile)

        self.run(work, done, "profile")

    # ---------- 동기화 ----------
    def _snapshot(self):
        """올리거나 비교할 지금 기록 (저장 파일에 쓰는 것과 같은 total, farm). 바뀐 것이 있으면 먼저 저장합니다."""
        self.ctl.autosave()
        return self.ctl.snapshot()

    def _sync_job(self, work, done, name="sync"):
        self.sync_busy = True
        self._sync_idle.clear()

        def wrapped():
            try:
                return work()
            finally:
                self._sync_idle.set()

        def after(res, err):
            self.sync_busy = False
            done(res, err)

        self.run(wrapped, after, name)

    def _sync_failed(self, err):
        if isinstance(err, S.ServerNewerError):     # 올리기·받기 바로 전에 더 새 버전의 기록을 봄: 아무것도 안 함
            self._outdated(err.version)
            return
        self.status = OFFLINE
        if not isinstance(err, NetError):
            self.error = message(err)
        self.changed()

    def begin_sync(self, ask=True):
        """켤 때·로그인 직후·충돌을 다시 볼 때: 서버 기록 전체를 받아 할 일을 정합니다 (net.sync.decide_start).
        ask: 충돌·다른 기기면 바로 묻기 (False 면 상태만 바꿈)."""
        if self.sync_busy or not self.logged_in or self.profile is None:
            return
        total, farm = self._snapshot()
        self.status = SYNCING
        self.changed()

        def work():
            d, server = self.sync.check_start(total, farm, local_time=self.clock())
            got = None
            if d.action == S.UPLOAD:
                self.sync.upload(total, farm)
            elif d.action == S.DOWNLOAD:
                got = self.sync.download(server)
            return d, server, got

        self._sync_job(work, lambda res, err: self._start_done(res, err, ask))

    def _start_done(self, res, err, ask):
        if err is not None:
            self._sync_failed(err)
            return
        d, server, got = res
        if d.action == S.OUTDATED:
            self._outdated(d.server_version)
            return
        if d.action in (S.UPLOAD, S.DOWNLOAD, S.NOTHING):
            if got is not None:
                self.ctl.apply_synced(*got)
            self._synced()
            return
        self.started = False
        if d.action == S.OTHER_DEVICE:
            self.status = OTHER_DEVICE
            self.other_name = d.device_name
            self.conflict = None
            self.changed()
            if ask and not self.dismissed:
                self.ask_other_device()
            return
        self.status = CONFLICT                       # S.CONFLICT
        self.conflict = (d, server)
        self.changed()
        if ask and not self.dismissed:
            self.ask_conflict()

    def _synced(self):
        self.started = True
        self.dismissed = False
        self.conflict = None
        self.other_name = ""
        self.server_version = ""
        self.status = SYNCED
        self.changed()

    def _outdated(self, version):
        """서버 기록을 더 새 버전이 썼음: 올리기를 멈추고 상태만 보여 줍니다 (묻는 상자 없음, 이 컴퓨터 기록은 그대로)."""
        self.started = False
        self.conflict = None
        self.other_name = ""
        self.server_version = version or ""
        self.status = OUTDATED
        self.changed()

    def dirty(self, total, farm):
        """마지막 동기화 뒤 이 컴퓨터 기록이 바뀌었는지"""
        return S.record_hash(total, farm) != self.sync.state.get("last_synced_local_hash")

    def tick(self):
        """60초마다: 상황에 맞게 로그인 되살리기 / 프로필 다시 받기 / 시작 판단 다시 / 바뀐 기록 올리기"""
        if not self.enabled or self.closed or self.sync_busy or self.asking:
            return
        if not self.logged_in:
            if self.restore_retry:
                self.restore()
            return
        if self.profile is None:
            if not self.need_profile:
                self._reload_profile()
            return
        if not self.started:
            if self.status == OUTDATED:              # 이 앱이 바뀌지 않는 한 그대로: 서버에 다시 묻지 않음
                return
            self.begin_sync(ask=not self.dismissed)
            return
        self.periodic()

    def periodic(self):
        total, farm = self._snapshot()
        if not self.dirty(total, farm):
            if self.status != SYNCED:
                self.status = SYNCED
                self.changed()
            return

        def work():
            return self.sync.tick(total, farm, force=True)

        self._sync_job(work, self._periodic_done)

    def _periodic_done(self, d, err):
        if err is not None:
            self._sync_failed(err)
            return
        if d.action in (S.UPLOAD, S.NOTHING):
            self._synced()
            return
        if d.action == S.OUTDATED:
            self._outdated(d.server_version)
            return
        self.started = False
        if d.action == S.OTHER_DEVICE:
            self.status = OTHER_DEVICE
            self.other_name = d.device_name
            self.changed()
            if not self.dismissed:
                self.ask_other_device()
            return
        self.begin_sync(ask=not self.dismissed)      # CONFLICT: 서버 기록 전체를 받아 두 기록을 보여 줌

    def sync_now(self):
        """계정 창의 [지금 동기화]: 막혀 있던 질문도 다시 합니다."""
        if not self.logged_in or self.profile is None or self.sync_busy:
            return
        self.dismissed = False
        self.error = ""
        if self.status == CONFLICT and self.conflict is not None:
            self.ask_conflict()
        elif self.started and self.status != OTHER_DEVICE:
            total, farm = self._snapshot()
            self.status = SYNCING
            self.changed()
            self._sync_job(lambda: self.sync.tick(total, farm, force=True), self._periodic_done)
        else:
            self.begin_sync(ask=True)

    # ----- 묻기 -----
    def ask_conflict(self):
        if self.asking or self.conflict is None or self.asker is None:
            return
        d, _ = self.conflict
        self.asking = True
        try:
            choice = self.asker.conflict(d.local, d.server, self.save_dir)
        finally:
            self.asking = False
        if choice in (S.LOCAL, S.SERVER):
            self.resolve(choice)
        else:
            self.dismissed = True
            self.changed()

    def resolve(self, choice):
        """충돌에서 고른 쪽(S.LOCAL / S.SERVER)으로 맞춥니다. 고르지 않은 쪽은 저장 폴더에 백업 파일로 남습니다."""
        if self.conflict is None or self.sync_busy:
            return
        _, server = self.conflict
        total, farm = self._snapshot()
        settings = dict(self.ctl.settings)
        self.status = SYNCING
        self.changed()

        def work():
            return self.sync.resolve(choice, total, farm, server, settings)

        def done(res, err):
            if err is not None:
                self._sync_failed(err)
                return
            got, path = res
            if got is not None:
                self.ctl.apply_synced(*got)
            self.notice = self.backup_text(path)
            self._synced()

        self._sync_job(work, done, "resolve")

    def ask_other_device(self):
        if self.asking or self.asker is None:
            return
        self.asking = True
        try:
            go = self.asker.other_device(self.other_name)
        finally:
            self.asking = False
        if go:
            self.take_over()
        else:
            self.dismissed = True
            self.changed()

    def take_over(self):
        """다른 기기에서 하던 것을 여기서 이어 합니다: 서버 기록을 받아 쓰고 바로 이 기기 이름으로 올립니다."""
        if self.sync_busy or not self.logged_in:
            return
        total, farm = self._snapshot()
        settings = dict(self.ctl.settings)
        self.status = SYNCING
        self.changed()

        def work():
            # 받은 기록을 바로 이 기기 이름으로 올려 이제 이 기기가 쓰는 중이라고 서버에 알림 (더 새 버전 기록이면 멈춤)
            return self.sync.take_over(total, farm, settings, claim=True)

        def done(res, err):
            if err is not None:
                self._sync_failed(err)
                return
            got, path = res
            if got is not None:
                self.ctl.apply_synced(*got)
            self.notice = self.backup_text(path)
            self._synced()

        self._sync_job(work, done, "take-over")

    @staticmethod
    def backup_text(path):
        if not path:
            return ""
        import os
        return (f"고르지 않은 기록은 저장 폴더에 {os.path.basename(path)} 로 남겨 두었어요. "
                "설정 > 기록 > 불러오기로 다시 쓸 수 있어요.")

    # ---------- 끌 때 ----------
    def shutdown(self, timeout=EXIT_TIMEOUT):
        """앱을 끌 때: 바뀐 기록이 있으면 짧게 한 번 더 올립니다 (timeout 초까지만 기다림). 진행 중인 로그인은 멈춥니다."""
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self._cancel_pending()
        if not (self.logged_in and self.profile and self.started and self.status in (SYNCED, OFFLINE, SYNCING)):
            return
        end = time.monotonic() + timeout
        total, farm = self.ctl.snapshot()
        try:
            if not self.dirty(total, farm):
                return
        except Exception:
            return
        self._sync_idle.wait(max(0.0, (end - time.monotonic()) / 2))       # 돌던 동기화가 있으면 조금 기다림
        self.client.timeout = max(0.5, min(self.client.timeout, end - time.monotonic()))
        self.client.retries = 0

        def work():
            try:
                self.sync.tick(total, farm, force=True)
            except Exception:
                pass                                    # 다음에 켤 때 다시 맞춤

        t = threading.Thread(target=work, name="ssalmeok-exit-sync", daemon=True)
        t.start()
        t.join(max(0.0, end - time.monotonic()))

    # ---------- 브라우저 로그인 (로그인 / 연결 / 합칠 계정) ----------
    def _browser(self, kind, provider, start, wait, done):
        """start() (스레드) -> PendingLogin, 브라우저 열기, wait(pending) (스레드) -> done(결과, 오류)"""
        if self.login_kind is not None:
            self._cancel_pending()
        self._login_seq += 1
        seq = self._login_seq
        self.login_kind, self.login_provider, self.login_url = kind, provider, ""
        self.error = self.notice = ""
        self.changed()

        def current():
            return self._login_seq == seq and self.login_kind == kind and not self.closed

        def started(pending, err):
            if not current():                           # 그새 취소했거나 다른 로그인을 시작함
                if pending is not None:
                    pending.close()
                return
            if err is not None:
                self.login_kind = None
                self._login_failed(err)
                return
            self._pending = pending
            self.login_url = pending.url
            self.changed()
            try:
                self.open_url(pending.url)
            except Exception:
                pass                                    # 계정 창의 [브라우저 다시 열기]로 열 수 있음

            def finish(res, err2):
                if self._pending is pending:
                    self._pending = None
                if not current():
                    return                              # 취소한 로그인의 끝 (cancelled)
                self.login_kind = None
                if err2 is not None:
                    self._login_failed(err2)
                    return
                done(res)

            self.run(lambda: wait(pending), finish, "login-wait")

        self.run(start, started, "login-start")

    def _login_failed(self, err):
        if isinstance(err, LoginError) and err.code == "cancelled":
            self.changed()
            return
        if isinstance(err, IdentityTakenError):
            self.identity_taken = self.login_provider
        self.error = message(err)
        self.changed()

    def reopen_browser(self):
        if self.login_url:
            self.open_url(self.login_url)

    def _cancel_pending(self):
        p, self._pending = self._pending, None
        if p is not None:
            p.cancel()

    def cancel_login(self):
        """로그인·연결·합칠 계정 로그인 기다리기를 멈춥니다."""
        kind = self.login_kind
        self.login_kind = None
        self._login_seq += 1
        self._cancel_pending()
        if kind == MERGE:
            self._merge_auth = None
            self.merge = None
        self.changed()

    def login(self, provider):
        if not self.enabled or self.logged_in:
            return

        def done(profile):
            self.identity_taken = None
            self._got_profile(profile)

        self._browser(LOGIN, provider, lambda: self.auth.start_login(provider, self.ports),
                      lambda p: (p.wait(), self.account.my_profile())[1], done)

    def link(self, provider):
        """로그인한 계정에 다른 로그인 방법을 붙입니다."""
        if not self.logged_in:
            return

        def done(_):
            if self.identity_taken == provider:
                self.identity_taken = None
            from ssalmeok.view.online import provider_name
            self.notice = f"{provider_name(provider)} 로그인을 연결했어요."
            if self.merge and self.merge.get("step") == "done":
                self.merge["freed"] = [p for p in self.merge.get("freed", []) if p != provider]
            self.changed()

        self._browser(LINK, provider, lambda: self.auth.start_link(provider, self.ports),
                      lambda p: p.wait(), done)

    # ---------- 계정 ----------
    def _account_job(self, work, done, name="account"):
        def after(res, err):
            if err is not None:
                if not isinstance(err, AuthError) or self.logged_in:
                    self.error = message(err)
                self.changed()
                return
            done(res)
        self.error = self.notice = ""
        self.run(work, after, name)

    def create_profile(self, nickname, done=None):
        """처음 로그인: 닉네임을 정해 프로필을 만듭니다. done(오류 글 또는 '') 은 닉네임 칸 아래 안내에 씁니다."""
        def after(profile, err):
            if err is not None:
                if done:
                    done(message(err))
                if not isinstance(err, AccountError):
                    self.error = message(err)
                self.changed()
                return
            if done:
                done("")
            self._got_profile(profile)
        self.error = ""
        self.run(lambda: self.account.create_profile(nickname), after, "create-profile")

    def set_nickname(self, nickname, done=None):
        def after(profile, err):
            if done:
                done(message(err) if err is not None else "")
            if err is None and profile:
                self.profile = profile
                self.notice = "닉네임을 바꿨어요."
            self.changed()
        self.run(lambda: self.account.update_profile(nickname=nickname), after, "nickname")

    def set_public_rank(self, on):
        def done(profile):
            if profile:
                self.profile = profile
            self.changed()
        if self.profile is not None:
            self.profile = dict(self.profile, public_rank=bool(on))     # 스위치는 바로 바뀌어 보이게
            self.changed()
        self._account_job(lambda: self.account.update_profile(public_rank=on), done, "public-rank")

    def unlink(self, identity_id):
        self._account_job(lambda: self.auth.unlink(identity_id), lambda _: self.changed(), "unlink")

    def refresh_user(self):
        """연결된 로그인 방법 목록과 프로필을 서버에서 다시 받습니다 (계정 창을 열 때)."""
        if not self.logged_in or self.login_kind is not None:
            return

        def work():
            self.auth.get_user()
            return self.account.my_profile()

        def done(profile, err):
            if err is None and profile is not None:
                self.profile = profile
            self.changed()
        self.run(work, done, "refresh-user")

    def logout(self):
        """로그아웃: 바뀐 기록을 먼저 올려 보고(실패해도 괜찮음), 로그인 정보를 지웁니다. 이 컴퓨터의 기록은 그대로."""
        if not self.logged_in:
            return
        total, farm = self._snapshot()
        upload = self.started and self.status in (SYNCED, OFFLINE)

        def work():
            if upload:
                try:
                    self.sync.tick(total, farm, force=True)
                except OnlineError:
                    pass
            self.auth.logout()

        def done(_, err):
            self._signed_out()
            self.notice = "로그아웃했어요. 이 컴퓨터의 기록은 그대로예요."
            self.changed()
        self._cancel_pending()
        self.login_kind = None
        self.run(work, done, "logout")

    def delete_account(self):
        """계정과 서버의 기록을 모두 지웁니다 (이 컴퓨터의 기록은 그대로)."""
        def done(_):
            self._signed_out()
            self.notice = "계정을 지웠어요. 서버의 기록은 지워졌고, 이 컴퓨터의 기록은 그대로예요."
            self.changed()
        self._account_job(self.account.delete_account, done, "delete")

    def cleanup_new(self):
        """처음 로그인에서 '다른 방법으로 이미 가입했어요': 방금 생긴 빈 계정을 지우고 로그아웃합니다."""
        provider = None
        ids = self.identities()
        if ids:
            provider = ids[0]["provider"]

        def done(_):
            from ssalmeok.view.online import provider_name
            self._signed_out()
            name = provider_name(provider) if provider else "이 방법"
            self.notice = (f"방금 만든 빈 계정을 지웠어요. 원래 쓰던 방법으로 로그인한 뒤, 계정 창에서 "
                           f"{name}을(를) '연결하기' 해 주세요.")
            self.changed()
        self._account_job(self.account.cleanup_new_account, done, "cleanup")

    def _signed_out(self, forget=True):
        if forget and self._sync is not None:
            self._sync.forget()
        self.profile = None
        self.need_profile = False
        self.started = False
        self.dismissed = False
        self.status = OFF
        self.other_name = ""
        self.server_version = ""
        self.conflict = None
        self.identity_taken = None
        self.merge = None
        self._merge_auth = None
        self.restore_retry = False

    # ---------- 계정 합치기 ----------
    def start_merge(self, provider):
        """합칠(없앨) 계정에 브라우저로 따로 로그인합니다. 지금 로그인(남길 계정)은 그대로 둡니다."""
        if not self.logged_in or self.profile is None:
            return
        self.merge = None
        self._merge_auth = Auth(Client(url=self.client.url, key=self.client.key), store=None, clock=self.clock)
        mauth = self._merge_auth

        def wait(pending):
            session = pending.wait()
            if session.user_id == self.auth.user_id:
                raise AccountError("same_user", "지금 로그인한 계정과 같은 계정이에요. 다른 계정으로 로그인해 주세요.")
            other = mauth.client.rpc("my_profile")
            rows = mauth.client.select("saves", S.COLUMNS, {"user_id": eq(session.user_id)}, limit=1)
            mine = self.sync.fetch_server()
            row = rows[0] if rows else None
            return {"step": "choose", "provider": provider,
                    "nickname": (other or {}).get("nickname") if isinstance(other, dict) else "",
                    "primary": S.summary(mine.get("total"), mine.get("farm"), mine.get("updated_at")) if mine else None,
                    "secondary": S.summary(row.get("total"), row.get("farm"), row.get("updated_at")) if row else None}

        def done(info):
            if self._merge_auth is not mauth:
                return
            self.merge = info
            self.changed()

        def start():
            return mauth.start_login(provider, self.ports)

        self._browser(MERGE, provider, start, wait, done)

    def finish_merge(self, keep):
        """합치기: keep 은 남길 기록 ('primary' 지금 계정 / 'secondary' 합칠 계정)."""
        mauth = self._merge_auth
        if mauth is None or mauth.session is None or not self.merge:
            return
        token = mauth.session.access_token
        self.merge = dict(self.merge, step="working")
        self.changed()

        def work():
            freed = self.account.merge_accounts(token, keep)
            try:
                self.auth.get_user()
            except OnlineError:
                pass
            return freed, self.account.my_profile()

        def done(res, err):
            self._merge_auth = None
            if err is not None:
                self.merge = None
                self.error = message(err)
                self.changed()
                return
            freed, profile = res
            linked = {i["provider"] for i in self.identities()}
            self.merge = {"step": "done", "freed": [p for p in freed if p not in linked], "keep": keep}
            self.notice = "계정을 합쳤어요."
            if profile:
                self.profile = profile
            self.started = False
            self.dismissed = False
            self.changed()
            if keep == "secondary":
                self.take_over()                    # 합친 계정의 기록을 이 컴퓨터로 (지금 기록은 백업으로 남김)
            else:
                self.begin_sync(ask=True)

        self.run(work, done, "merge")

    def cancel_merge(self):
        if self.login_kind == MERGE:
            self.cancel_login()
            return
        self._merge_auth = None
        self.merge = None
        self.changed()
