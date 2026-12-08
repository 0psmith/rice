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
- 여러 기기에서 같이 치기 (2.5): 같은 계정의 다른 기기가 주 기기로 켜 있으면 묻지 않고 '같이 치는 기기'(helping)가 됩니다.
  - 같이 치는 기기: 키 입력·클릭 횟수를 10초마다 우편함에 보내고(push_now), 20초마다 서버 기록(공유 농장)을 받아
    화면을 맞춥니다(mirror). 아직 반영되지 않은 이 컴퓨터 입력은 화면에만 더해 보여 줍니다. 기록은 올리지 않고,
    농장을 바꾸는 동작은 Controller.guard 로 막고 안내 상자([여기를 주 기기로])를 띄웁니다.
  - 주 기기: 우편함을 읽어(absorb) 받은 횟수를 Controller.remote_input 으로 반영하고 바로 올립니다. 아무것도 치지 않아도
    30초마다 '켜 있음'을 새로 합니다(touch). 다른 기기가 이어 받았으면(touch 실패, 올리기 경쟁에서 짐) 같이 치는 기기로 바뀝니다.
  - 주 기기가 꺼져 2분이 지나면 같이 치던 기기가 저절로 이어 받고 한 줄 안내를 남깁니다.
  - 더 새 버전이 주 기기면: 같이 치기로 바뀌어 횟수만 보냅니다 (서버 기록을 받거나 올리지 않음). 혼자이던 기기는 위처럼 멈춤.
- 매크로 의심 표시(flagged): 서버가 사람이 치기 어려운 속도의 기록에 남긴 표시를 읽기만 합니다(refresh_flag).
  프로필을 받은 뒤와 계정 창·친구·순위 창을 열 때만 읽고, 못 읽으면 표시 없음으로 둡니다. 게임은 막지 않습니다.
  까닭(flag_reason)도 같이 읽어, 디버그 기능·저장 파일 변경('debug' / 'edited')이면 화면이 다른 안내를 보여 줍니다.
- 시즌 (docs/plans/2026-12-04-관리자-기능.md): 켤 때 판단이 지금 시즌을 같이 읽어(net.sync.season_plan) 이 컴퓨터 기록이
  지난 시즌이면 data.json.season-<번호>.bak 을 남기고 성장만 초기화한 기록으로 바꿔(Controller.apply_season) 올립니다.
  서버가 지난 시즌 기록 올리기를 거절하면(SeasonChangedError) 켤 때 판단을 한 번 다시 합니다. 서버 펫 확인(5분)에서 새 시즌을
  알게 되면(season_seen) 바로 다시 판단합니다. 화면 기록이 새 시즌으로 바뀌면 안내를 한 번 보여 줍니다 (notice + 상자 없는 알림).
  같이 치는 기기는 주 기기가 바꾼 기록을 받아 맞추기만 합니다. 로그인하지 않았으면 아무 일도 없습니다.
- 앱 밖에서 바뀐 저장 파일 (주인 결정 2026-12-05, Controller.prefer_server): 켤 때 판단이 서버 기록이 있으면 묻지 않고
  받습니다 (net.sync.decide_start 의 prefer_server, 언제인지는 Controller.prefers_server). 바뀐 파일의 기록을 그대로 쓰는 중이면 늘,
  정상 기록으로 되돌렸으면 켤 때 기록 그대로일 때만 (그 뒤 계속 쳤으면 평소대로 판단, 충돌이면 묻기). 바뀐 파일의 기록을 그대로 쓰는 중이면(Controller.edited_in_use) 그 기록은 다시 가져올 수
  있는 백업으로도 남기지 않습니다. 판단을 한 번 마치면(서버 기록을 받거나 맞추거나 올림, 같이 치기, 더 새 버전) 또는 로그아웃하면
  prefer_server 를 끕니다 (Controller.drop_prefer_server).
- 실시간 초인종 (ADR 0006, ui/live.py 의 LiveLink 를 self.live 로 가짐): 켤 때 연결해 정책 채널에 들어가고, 프로필을 받으면
  'user:<내 id>' 채널에 들어갑니다. 같이 치는 기기는 saves 바뀜 → 곧 mirror, 주 기기는 press_inbox 바뀜 → 곧 absorb
  (같은 알림이 몰리면 모아서 한 번, 동기화 중이면 끝난 뒤). 알림이 살아 있는 동안에는 주기 조회만 늘립니다
  (mirror·absorb 2분: net.sync 의 MIRROR_LIVE_EVERY·ABSORB_LIVE_EVERY). 끊기면 원래 간격 그대로입니다.
  Presence 로 주 기기가 빠진 것을 알면 바로 한 번 읽고 그 뒤는 원래 간격으로(이어 받기 기준은 updated_at 120초 그대로),
  다른 기기가 주 기기로 나타나면 바로 touch 로 확인합니다. 쓰기(올리기·보내기·touch)는 모두 REST 그대로입니다.
  client 를 바꿔 끼우면(테스트) 실시간은 realtime(만드는 함수)을 줄 때만 씁니다.
로그인 정보(토큰, 코드)는 어디에도 적지 않습니다. 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md"""
import threading
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from ssalmeok.core.farm import season_of
from ssalmeok.net import config
from ssalmeok.net import policy as net_policy
from ssalmeok.net import sync as S
from ssalmeok.net.account import Account, AccountError
from ssalmeok.net.auth import Auth, IdentityTakenError, LoginError
from ssalmeok.net.client import AuthError, Client, NetError, OnlineError, eq
from ssalmeok.net.social import Social
from ssalmeok.ui import live
from ssalmeok.update.version import VERSION
from ssalmeok.view.online import (CONFLICT, HELPER, OFF, OFFLINE, OTHER_DEVICE, OUTDATED, SYNCED, SYNCING,
                                  helper_block_text, prestige_line)

SYNC_EVERY_MS = 60 * 1000           # 켜 있는 동안 동기화 확인 간격 (바뀐 것이 있을 때만 서버에 감)
REPORT_EVERY = 60 * 60              # 기기 버전 알리기 간격(초): 로그인한 뒤 한 번, 그 뒤 1시간에 한 번까지 (tick 이 봄)
FAST_MS = 5 * 1000                  # 같이 치기 일(보내기·받아 맞추기·우편함 읽기·켜 있음)을 볼 간격. 각 일의 간격은 net.sync
UPLOAD_WAIT_MS = 500                # upload_now: 다른 동기화가 돌고 있으면 이만큼 뒤 다시 봄
UPLOAD_WAIT_TRIES = 20              # 그리고 이만큼까지 (약 10초)
SOON_MS = 3 * 1000                 # 주 기기: 사기·팔기·뽑기·우편 받기·꾸미기처럼 사용자가 농장을 바꾸면 1분을 기다리지 않고 이만큼 뒤에 올림
#                                     (연달아 하면 모아서 한 번). Controller.acted 로 앎: 바뀐 종류로 고르면 코인만 바뀌는 동작(판매·우편 코인·
#                                     부스트)이 빠져, 그 1분 사이 주 기기를 넘기면 사라짐 (이슈 #173). 키 입력으로 바뀌는 것은 1분마다
EXIT_TIMEOUT = 2.5                  # 끌 때 마지막으로 올리기를 기다리는 최대 시간(초). 창 닫기가 3초를 넘지 않게
LOGIN, LINK, MERGE = "login", "link", "merge"
EDITED_NOTICE = "저장 파일이 앱 밖에서 바뀌어서 서버에 있는 기록으로 맞췄어요."
SEASON_NOTICE = "새 시즌이 시작됐어요! 레벨·코인·작물은 처음부터 시작하고, 동물·스킨·보석은 그대로예요."
SEASON_TRIES = 1                    # 시즌 때문에 올리기를 거절당했을 때 켤 때 판단을 다시 하는 횟수 (성공하면 다시 0)
NORMAL, HELP, RESUME = "normal", "help", "resume"   # 켤 때 판단의 갈래: 평소 / 같이 치기로 / 같이 치던 기기가 이어 받기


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
                 ports=None, parent=None, realtime=None):
        """ctl: Controller. save_dir: 저장 폴더 (sync.json, 백업, Windows 의 로그인 기억 파일).
        client / store / open_url / clock / ports 는 테스트에서 바꿔 끼웁니다 (store 를 주지 않으면 운영체제 보안 저장소).
        realtime: 실시간 연결을 만드는 함수 factory(token) (ui/live.py). None 이면 client 를 주지 않았을 때만 진짜 연결,
        False 면 쓰지 않음."""
        super().__init__(parent if parent is not None else ctl)
        self.ctl = ctl
        self.save_dir = save_dir
        self.enabled = config.enabled()
        injected = client is not None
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
        self.helping = False            # 같이 치는 기기로 도는 중 (주 기기는 other_name)
        self.helpers = []               # 주 기기: 지금 같이 치는 다른 기기 이름
        self.flagged = False            # 서버가 내 기록에 '매크로 의심' 표시를 함 (전체 순위에서 빠짐). 못 읽으면 False
        self.flag_reason = None         # 표시한 까닭 (stats.flag_reason: 'debug' / 'edited' 면 안내 글이 다름). 모르면 None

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
        self._mirror_hash = None        # 같이 치는 기기: 마지막으로 맞춘 서버 기록의 해시 (같으면 다시 맞추지 않음)
        self._was_main = False          # 이번 로그인에서 주 기기로 동기화한 적이 있음 (같이 치기로 바뀔 때 안내 글이 다름)
        self._last_push = self._last_mirror = self._last_absorb = None
        self._flag_busy = False         # 매크로 의심 표시를 읽는 중
        self._reported = None           # 마지막으로 기기 버전을 알린 시각 (time.monotonic, 로그인이 바뀌면 None)
        self._season_tries = 0          # 시즌 거절 뒤 다시 판단한 횟수 (SEASON_TRIES 까지)
        self._edited_backup = None      # 앱 밖에서 바뀐 저장 파일 때문에 서버 기록을 받기 전에 남긴 이 컴퓨터 기록 (경로)
        self._forced = False            # 이번 켤 때 판단이 바뀐 저장 파일 때문에 서버 기록을 묻지 않고 받음
        self.finished.connect(self._finished)
        if realtime is None:
            realtime = None if injected else live.default_factory(self.client)
        self.live = live.LiveLink(self, realtime or None)     # 실시간 초인종 (start 에서 연결)
        self.live.rang.connect(self._on_rang)
        self.live.live_changed.connect(self._on_live)
        self._bell_mirror = live.Bell(self._ring_mirror, parent=self)
        self._bell_absorb = live.Bell(self._ring_absorb, parent=self)
        self._bell_touch = live.Bell(self._ring_touch, parent=self)
        self.timer = QTimer(self)
        self.timer.setInterval(SYNC_EVERY_MS)
        self.timer.timeout.connect(self.tick)
        self.fast = QTimer(self)
        self.fast.setInterval(FAST_MS)
        self.fast.timeout.connect(self.fast_tick)
        self.soon = QTimer(self)                # 농장을 바꾼 뒤 곧 올리기 (SOON_MS, 다시 바뀌면 처음부터)
        self.soon.setSingleShot(True)
        self.soon.setInterval(SOON_MS)
        self.soon.timeout.connect(self._upload_soon)
        self._acted_waiting = False             # 판단하는 동안 동작이 있었음 (_synced 에서 곧 올리기)
        ctl.acted.connect(self._on_ctl_acted)
        ctl.guard = self.block_reason
        ctl.blocked.connect(self._on_blocked)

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

    def identities(self):
        s = self.auth.session
        return list(s.identities) if s else []

    def view_state(self):
        """view/online.py 함수들이 읽는 상태"""
        return {"enabled": self.enabled, "logged_in": self.logged_in, "nickname": self.nickname, "role": self.role,
                "need_profile": self.need_profile, "status": self.status, "other_name": self.other_name,
                "server_version": self.server_version, "login_kind": self.login_kind,
                "helping": self.helping, "helpers": list(self.helpers), "flagged": self.flagged,
                "flag_reason": self.flag_reason, "live": self.live.user_live}

    # ---------- 같이 치기: 화면 쪽 입구 ----------
    def block_reason(self):
        """Controller.guard: 같이 치기 중이면 농장을 바꾸는 동작을 막는 이유 글"""
        return helper_block_text(self.other_name) if self.helping else None

    def counting(self):
        """키 입력·클릭 횟수를 셀 때인지: 같이 치는 중이거나, 주 기기로 동기화 중일 때
        (혼자 쓰는 더 예전 버전·충돌 고르기 전에는 세지 않음: 그 기록은 그 컴퓨터에만 있으므로)"""
        if self._sync is None or not self.logged_in or self.profile is None:
            return False
        return self.helping or self.status in (SYNCED, SYNCING, OFFLINE)

    def count(self, presses=0, clicks=0):
        """Controller.press / click 이 부름: 친 횟수를 밀린 횟수에 더합니다 (파일에는 몇 초마다 씀)"""
        if self.counting():
            self.sync.count(presses, clicks)

    def _on_blocked(self, reason):
        if self.asker is None or self.asking or self.closed:
            return
        QTimer.singleShot(0, lambda: self._ask_blocked(reason))    # 누른 버튼의 일이 다 끝난 뒤 상자를 띄움

    def _ask_blocked(self, reason):
        if self.asking or not self.helping:
            return
        self.asking = True
        try:
            go = self.asker.helper_blocked(reason)
        finally:
            self.asking = False
        if go:
            self.take_over()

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
        self.live.update()                  # 로그인·역할에 맞춰 사용자 채널을 열고 닫음

    # ---------- 실시간 초인종 (ui/live.py) ----------
    def _on_rang(self, kind, data):
        if self.closed:
            return
        if kind == "saves":
            self._bell_mirror.ring()
        elif kind == "inbox":
            self._bell_absorb.ring()
        elif kind == "presence":
            if data == "main_gone":
                self._bell_mirror.ring()            # 주 기기가 빠짐: 바로 한 번 읽고, 그 뒤는 원래 간격으로 (fast_tick)
            elif data == "other_main":
                self._bell_touch.ring()             # 다른 기기가 주 기기라고 함: 이어 받겼는지 바로 확인

    def _on_live(self, kind, on):
        if self.closed:
            return
        if kind == live.USER:
            if on:                                  # 들어감: 끊긴 사이 놓친 것을 한 번 읽어 메움
                if self.helping:
                    self._bell_mirror.ring()
                else:
                    self._bell_absorb.ring()
            self.ctl.online_changed()               # 상단 바 말풍선 (실시간 연결됨)

    def _main_ready(self):
        """주 기기로 우편함 읽기·touch 를 할 때인지"""
        return (not self.closed and not self.helping and self.started and self.logged_in and self.profile is not None
                and self.status in (SYNCED, OFFLINE) and not self.asking)

    def _ring_mirror(self):
        """saves 알림·주 기기 빠짐: 같이 치는 기기면 곧 mirror. 동기화 중이면 False (조금 뒤 다시)"""
        if (self.closed or not self.helping or not self.started or not self.logged_in or self.asking
                or self.status == OUTDATED):
            return True
        if self.sync_busy:
            return False
        self.mirror()
        return True

    def _ring_absorb(self):
        """press_inbox 알림: 주 기기면 곧 absorb"""
        if not self._main_ready():
            return True
        if self.sync_busy:
            return False
        self.absorb()
        return True

    def _ring_touch(self):
        if not self._main_ready():
            return True
        if self.sync_busy:
            return False
        self.touch()
        return True

    def _mirror_every(self):
        """같이 치는 기기가 서버 기록을 읽는 간격: saves 알림이 살아 있으면 길게 (주 기기가 Presence 에서 빠졌으면 원래대로)"""
        return S.MIRROR_LIVE_EVERY if self.live.saves_live and not self.live.main_gone else S.MIRROR_EVERY

    def _absorb_every(self):
        if self.live.inbox_live:
            return S.ABSORB_LIVE_EVERY
        return S.ABSORB_EVERY if self.helpers else S.ABSORB_IDLE_EVERY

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
        self.fast.start()
        self.live.start()                   # 실시간 연결 (닿지 않으면 조용히 주기 조회 그대로)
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
        self.helping = False
        self.helpers = []
        if profile is None:
            self.status = OFF
            self.changed()
            return
        self.sync                                   # noqa: B018  동기화 엔진을 화면 스레드에서 만들어 둠
        self.changed()
        self.refresh_flag()
        self.report_device()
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
        if isinstance(err, S.SeasonChangedError):   # 새 시즌: 켤 때 판단으로 기록을 새 시즌으로 바꿔 다시 올림
            self._season_refused(err)
            return
        if isinstance(err, S.LeaseLostError):       # 올리는 사이 다른 기기가 씀 (주 기기가 바뀌었을 수 있음): 다시 판단
            self.started = False
            self.begin_sync(ask=not self.dismissed)
            return
        self.status = OFFLINE
        if not isinstance(err, NetError):
            self.error = message(err)
        self.changed()

    def begin_sync(self, ask=True):
        """켤 때·로그인 직후·충돌을 다시 볼 때·주 기기가 바뀐 것 같을 때: 서버 기록 전체를 받아 할 일을 정합니다
        (net.sync.decide_start + 같이 치기 갈래 _plan). ask: 충돌이면 바로 묻기 (False 면 상태만 바꿈)."""
        if self.sync_busy or not self.logged_in or self.profile is None:
            return
        total, farm = self._snapshot()
        counted = self.sync.unsent()
        settings = dict(self.ctl.settings)
        was = (self._was_main, self.helping)
        prefer = self.ctl.prefers_server(total, farm)   # 바뀐 저장 파일을 만났고 그 뒤 그대로: 서버 기록이 있으면 그것을 씀
        tainted = prefer and self.ctl.edited_in_use     # 바뀐 파일의 기록을 그대로 쓰는 중: 백업으로도 남기지 않음
        self._edited_backup = None
        self._forced = False
        self.status = SYNCING
        self.changed()

        def work():
            d, server = self.sync.check_start(total, farm, local_time=self.clock(), prefer_server=prefer)
            plan = self._plan(d, server)
            if plan == HELP:                        # 다른 기기가 주 기기: 같이 치기로 (주 기기였으면 올리지 못한 것은 백업)
                if d.action == S.OUTDATED:          # 더 새 버전이 주 기기: 횟수만 보내고 이 컴퓨터 기록은 건드리지 않음
                    return plan, d, server, None    # (역할도 적지 않음: 업데이트 뒤 켤 때 평소처럼 같이 치기로 바뀌며 백업)
                if tainted:
                    self.sync.set_role(S.HELPER)
                    return plan, d, server, None
                return plan, d, server, self.sync.become_helper(total, farm, settings)
            if plan == RESUME:                      # 같이 치던 기기인데 주 기기가 없음: 이어 받기
                return plan, d, server, self._claim(server, force=False)
            got = None
            if d.local_reset and not (tainted and d.action == S.DOWNLOAD):   # 지난 시즌 기록: 초기화하기 전에 남김
                d.backup = self.sync.season_backup(d.old_season, total, farm, settings)
            rec = d.record or (total, farm)
            self._forced = prefer and d.action == S.DOWNLOAD
            if d.action == S.DOWNLOAD and prefer and not tainted and not d.local_reset:
                # 되돌린 정상 기록 + 그 뒤 이 컴퓨터에서 한 것: 서버 기록으로 바꾸기 전에 남김 (불러오기로 다시 쓸 수 있음)
                self._edited_backup = S.write_backup(self.save_dir, total, farm, settings, "local", self.clock())
            if d.action == S.UPLOAD:
                if self.sync.role == S.HELPER or d.local_reset:
                    # 같이 치던 기기인데 서버 기록이 없음: 이 기록(화면에 더한 몫 포함)을 올림 /
                    # 새 시즌으로 초기화한 기록: 지난 시즌에 친 밀린 횟수는 더 쓸 데가 없음
                    self.sync.drop_unsent()
                    self.sync.upload(*rec)
                else:
                    self.sync.upload(*rec, counted=counted)
            elif d.action == S.DOWNLOAD:
                got = self.sync.download(server)
            return plan, d, server, got

        self._sync_job(work, lambda res, err: self._start_done(res, err, ask, was))

    def _plan(self, d, server):
        """켤 때 판단(Decision)을 같이 치기 갈래로 (스레드에서 부름): NORMAL / HELP / RESUME"""
        role = self.sync.role
        other = S.other_device_active(server, self.sync.device_id, self.clock())
        if d.action == S.OUTDATED:              # 더 새 버전: 그 기기가 켜 있거나 이미 같이 치던 중이면 횟수만 보냄
            return HELP if (role == S.HELPER or other) else NORMAL
        if d.action == S.OTHER_DEVICE:
            return HELP
        if role == S.HELPER and server:
            return RESUME
        return NORMAL

    def _claim(self, server, force):
        """같이 치던 이 기기가 주 기기가 됨 (스레드): 밀린 횟수를 먼저 우편함에 보내고(주 기기로서 거기서 반영),
        서버 기록을 이 기기 이름으로 적습니다. 그 사이 다른 기기가 쓰면 다시 읽어 세 번까지.
        force=False(저절로 이어 받기)이면 그 사이 다른 기기가 주 기기가 됐을 때 멈춥니다(LeaseLostError). 받은 (total, farm)"""
        self.sync.push()
        for i in range(3):
            try:
                return self.sync.claim(server)
            except S.LeaseLostError:
                server = self.sync.fetch_server()
                if i == 2 or not server or (not force and S.other_device_active(server, self.sync.device_id,
                                                                                   self.clock())):
                    raise
        raise S.LeaseLostError()

    def _start_done(self, res, err, ask, was=(False, False)):
        if err is not None:
            self._sync_failed(err)
            return
        plan, d, server, got = res
        if plan == HELP:
            self._became_helper(server, d, got, in_session=was[0] and not was[1], quiet=was[1])
            return
        if plan == RESUME:
            self._became_main(got)
            self._season_notice(d, got is not None and d.stale)
            return
        self.helping = False
        if d.action == S.OUTDATED:
            self._outdated(d.server_version)
            return
        if d.action in (S.UPLOAD, S.DOWNLOAD, S.NOTHING):
            if got is not None:
                self.ctl.apply_synced(*got)
            elif d.moved:                               # 새 시즌으로 바꾼 이 컴퓨터 기록 (방금 올린 것과 같음)
                self._apply_record(d)
            if self._edited_backup is not None or (got is not None and self._forced):
                self.notice = EDITED_NOTICE + self.edited_backup_text(self._edited_backup)
            self._synced()
            self._season_notice(d, d.local_reset or (got is not None and d.stale))
            return
        if d.moved:                                     # 고르기 전에 이 컴퓨터 기록부터 새 시즌으로 (고르는 두 기록이 같은 시즌)
            self._apply_record(d)
            self._season_notice(d, d.local_reset)
        self.started = False
        self.status = CONFLICT                       # S.CONFLICT
        self.conflict = (d, server)
        self.changed()
        if ask and not self.dismissed:
            self.ask_conflict()

    # ----- 시즌 -----
    def _apply_record(self, d):
        """켤 때 판단이 지금 시즌으로 바꾼 이 컴퓨터 기록(d.record)을 화면에 씁니다. 성장을 초기화했으면 불러오기와 같은 길
        (Controller.apply_season, 지난 시즌에 친 밀린 횟수도 버림), 번호만 바뀌었으면 그 번호만 고칩니다 (부스트 등은 그대로)."""
        if d.local_reset or d.record[0] != self.ctl.game.total:
            self.ctl.apply_season(*d.record)
            self.sync.drop_unsent()
        else:
            self.ctl.set_farm_season(season_of(d.record[1]))

    def _season_refused(self, err):
        """서버가 지난 시즌 기록 올리기를 거절함: 켤 때 판단을 다시 해 새 시즌 기록으로 바꿔 올립니다 (SEASON_TRIES 번까지)."""
        if self._season_tries >= SEASON_TRIES:
            self.status = OFFLINE
            self.error = message(err)
            self.changed()
            return
        self._season_tries += 1
        self.started = False
        self.begin_sync(ask=not self.dismissed)

    def season_seen(self, season):
        """서버 펫 확인(익명, 5분마다)에서 지금 시즌 번호를 알게 됨 (Controller.set_server_season 이 부름).
        주 기기로 동기화 중이고 이 기록이 지난 시즌이면 바로 켤 때 판단을 다시 합니다 (기다리면 올릴 때 거절당해 같은 길로 옴)."""
        if not isinstance(season, int) or season < 1:
            return
        if (not self.enabled or self.closed or not self.logged_in or self.profile is None or not self.started
                or self.helping or self.sync_busy or self.asking or self.status in (OUTDATED, CONFLICT)):
            return
        if season_of(self.ctl.game.farm) >= season:
            return
        self.started = False
        self.begin_sync(ask=not self.dismissed)

    def _season_notice(self, d, reset):
        """화면 기록의 성장이 새 시즌으로 초기화됐으면(reset) 안내를 한 번 보여 줍니다 (시즌마다 한 번, sync.json 에 적음).
        번호만 바뀐 것(새 계정 첫 올리기 등)은 알리지 않습니다. 계정 창의 '안내'(notice)에 남기고,
        asker 가 season_started 를 가지면 상자 없는 알림도 띄웁니다.
        화면 기록에 이번 초기화의 프레스티지 보상이 적혀 있으면 '지난 시즌 Lv … → 코인 … · N회차' 줄을 붙입니다 (이슈 #191)."""
        if not reset or not d.season or not self.sync.note_season(d.season):
            return
        line = prestige_line(self.ctl.game.farm, d.season)
        text = SEASON_NOTICE + ("\n" + line if line else "")
        back = ""
        if d.backup:
            import os
            back = (f" 지난 시즌 기록은 저장 폴더에 {os.path.basename(d.backup)} 로 남겨 두었어요. "
                    "설정 > 기록 > 불러오기로 볼 수 있어요.")
        self.notice = text + back
        self.changed()
        show = getattr(self.asker, "season_started", None)
        if show is not None and not self.closed:
            try:
                show(text)
            except Exception:
                pass

    # ----- 같이 치기 -----
    def _became_helper(self, server, d, path, in_session=False, quiet=False):
        """같이 치는 기기가 됨: 서버 기록으로 화면을 맞추고(더 새 버전이면 그대로) 상태와 안내를 바꿉니다."""
        self.ctl.drop_prefer_server()
        self._acted_waiting = False             # 이 컴퓨터 기록은 서버 기록으로 바뀜: 올릴 것이 없음
        self._was_main = False
        self.helping = True
        self.started = True
        self.conflict = None
        self.dismissed = False
        self.helpers = []
        self.other_name = str((server or {}).get("device_name") or "")
        self._last_push = None                       # 밀린 것이 있으면 곧 보냄
        self._last_mirror = self.clock()
        if d.action == S.OUTDATED:
            self.server_version = d.server_version
            self.status = OUTDATED
        else:
            self.server_version = ""
            self._apply_mirror(server, force=True)
            self.status = HELPER
        name = self.other_name or "이름 모름"
        if not quiet:
            note = (f"다른 기기({name})가 주 기기가 돼서 이 컴퓨터는 같이 치기로 바꿨어요. " if in_session else
                    f"다른 기기({name})에서 하고 있어서 같이 치기로 켰어요. ")
            note += "여기서 친 횟수도 같은 농장에 더해져요."
            back = self.backup_text(path)
            self.notice = note + (" " + back if back else "")
        self.changed()

    def _apply_mirror(self, row, force=False):
        """같이 치는 기기: 서버 기록(row)으로 화면을 맞춥니다. 아직 반영되지 않은 이 컴퓨터 입력은 화면에만 더합니다.
        서버 기록이 지난번과 같으면(force 가 아니면) 그대로 둡니다. 맞췄으면 True"""
        h = S.record_hash(row.get("total"), row.get("farm"))
        if not force and h == self._mirror_hash:
            return False
        total, farm = S.normalize(row.get("total"), row.get("farm"))
        self.ctl.apply_mirror(total, farm, self.sync.pending(row))
        self._mirror_hash = h
        return True

    def _became_main(self, got, gone=None):
        """같이 치던 이 기기가 주 기기가 됨: 받은 기록을 쓰고, 그 사이 친 것(밀린 횟수)을 더하고, 바로 우편함을 읽습니다.
        gone: 꺼진 주 기기 이름 (저절로 이어 받았을 때 안내)"""
        self.ctl.drop_prefer_server()
        self.helping = False
        self._mirror_hash = None
        if got is not None:
            self.ctl.apply_synced(*got)
            p, c = self.sync.unsent()               # 이어 받는 동안 친 것: 주 기기의 '올리지 않은 몫'이 되도록 기록에 더함
            if p or c:
                self.ctl.remote_input(p, c)
                self.ctl.flush()
        if gone is not None:
            self.notice = f"주 기기({gone or '이름 모름'})가 꺼져서 이 컴퓨터가 이어 받았어요."
        self._synced()
        self.absorb()

    def fast_tick(self):
        """5초마다: 밀린 횟수를 파일에 쓰고, 역할에 맞는 같이 치기 일을 하나 합니다 (각 일의 간격은 net.sync 의 *_EVERY)."""
        if not self.enabled or self.closed:
            return
        self.live.refresh_token()       # REST 가 토큰을 새로 받았으면 실시간 채널에도 (서버가 만료로 끊지 않게)
        if self._sync is not None:
            self.sync.persist()
        if self.sync_busy or self.asking or not self.logged_in or self.profile is None or not self.started:
            return
        now = self.clock()
        if self.helping:
            p, c = self.sync.unsent()
            if S.due(self._last_push, now, S.PUSH_EVERY if (p or c) else S.PRESENCE_EVERY):
                self.push_now()
            elif self.status != OUTDATED and S.due(self._last_mirror, now, self._mirror_every()):
                self.mirror()
            return
        if self.status not in (SYNCED, OFFLINE):
            return
        if S.due(self._last_absorb, now, self._absorb_every()):
            self.absorb()
            return
        seen = [t for t in (self.sync.last_upload, self.sync.last_touch) if t is not None]
        if S.due(max(seen) if seen else None, now, S.TOUCH_EVERY):
            self.touch()

    def _online_failed(self, err):
        """같이 치기 일이 실패: 오프라인이면 상태만, 그 밖에는 오류 글 (같은 글은 한 번만 고침)"""
        if isinstance(err, S.ServerNewerError):
            self._outdated(err.version)
            return
        if isinstance(err, S.SeasonChangedError):   # 이어 받기·우편함 반영 뒤 올리기가 새 시즌에 막힘
            self._season_refused(err)
            return
        if isinstance(err, NetError):
            if self.status != OFFLINE:
                self.status = OFFLINE
                self.changed()
            return
        if isinstance(err, AuthError):
            return                                  # _finished 가 로그인 풀림을 처리
        text = message(err)
        if self.error != text:
            self.error = text
            self.changed()

    def push_now(self, after=None):
        """같이 치는 기기: 밀린 횟수를 우편함에 보냅니다 (없으면 '같이 치는 중' 알림으로 0). after: 끝난 뒤 부를 함수"""
        if self.sync_busy:
            return
        self._last_push = self.clock()
        p, c = self.sync.unsent()

        def done(_, err):
            if err is not None:
                self._online_failed(err)
                return
            if self.helping and self.status in (OFFLINE, SYNCING):
                self.status = HELPER
                self.changed()
            if after is not None:
                after()

        self._sync_job(lambda: self.sync.push(presence=not (p or c)), done, "push")

    def mirror(self):
        """같이 치는 기기: 서버 기록을 받아 화면을 맞춥니다. 주 기기가 꺼졌으면(2분 넘게 소식 없음) 이어 받습니다."""
        if self.sync_busy:
            return
        self._last_mirror = self.clock()

        def done(row, err):
            if err is not None:
                self._online_failed(err)
                return
            self._mirror_done(row)

        self._sync_job(self.sync.fetch_server, done, "mirror")

    def _mirror_done(self, row):
        if not self.helping:
            return
        if row is None:                             # 서버 기록이 사라짐 (계정 초기화 등): 켤 때 판단으로
            self.begin_sync(ask=False)
            return
        newer = S.server_newer(row, self.sync.app_version)
        if newer:
            self.server_version = newer
            self.status = OUTDATED
            self.changed()
            return
        dev = self.sync.device_id
        if S.other_device_active(row, dev, self.clock()):
            self.other_name = str(row.get("device_name") or "")
            self._apply_mirror(row)
            self.status = HELPER
            self.server_version = ""
            self.changed()
            return
        gone = str(row.get("device_name") or "") if row.get("device_id") != dev else None
        self.take_over(gone=gone)                   # 주 기기가 꺼짐 (또는 이미 이 기기로 적혀 있음): 이어 받기

    def absorb(self):
        """주 기기: 우편함을 읽어 같이 치는 기기의 횟수를 반영하고, 반영했으면 바로 올립니다."""
        if self.sync_busy or self.helping:
            return
        self._last_absorb = self.clock()

        def done(rows, err):
            if err is not None:
                self._online_failed(err)
                return
            self._absorb_done(rows)

        self._sync_job(self.sync.fetch_inbox, done, "absorb")

    def _absorb_done(self, rows):
        if self.helping or not self.started:
            return
        if self.status == OFFLINE:
            self.status = SYNCED
            self.changed()
        helpers = S.active_devices(rows, self.sync.device_id, self.clock())
        old = self.sync.absorbed()
        dp, dc, new = S.inbox_delta(rows, old)
        old_g = self.sync.absorbed_gems()
        dg, new_g = S.inbox_gem_delta(rows, old_g)     # 흔들기 보석 (예전 서버면 gems 칸이 없어 늘 0)
        if dp or dc or dg:
            self.ctl.remote_input(dp, dc, dg)
            self.ctl.flush()
            self.ctl.save_now()                     # 반영한 농장을 먼저 저장하고, 그다음 반영 위치를 적음
        if new != old or new_g != old_g:            # 두 반영 위치를 sync.json 에 한 번에 씀
            self.sync.set_positions(new if new != old else None, new_g if new_g != old_g else None)
        if helpers != self.helpers:
            self.helpers = helpers
            self.changed()
        if dp or dc or dg:
            self.periodic()

    def touch(self):
        """주 기기: '켜 있음'만 새로 합니다. 다른 기기가 이어 받았으면(서버가 None) 다시 판단해 같이 치기로 바뀝니다."""
        if self.sync_busy:
            return

        def done(t, err):
            if err is not None:
                self._online_failed(err)
                return
            if t is None and not self.helping:
                self.started = False
                self.begin_sync(ask=not self.dismissed)

        self._sync_job(self.sync.touch, done, "touch")

    def _synced(self):
        self.ctl.drop_prefer_server()           # 켤 때 판단을 마침: 바뀐 저장 파일 때문에 서버 기록을 먼저 받는 일은 끝
        if self._acted_waiting:                 # 판단하는 동안 한 동작(사기·팔기·우편 받기)이 있음: 1분을 기다리지 않고 곧 올림 (이슈 #178)
            self._acted_waiting = False
            self.soon.start()
        self._season_tries = 0
        self._was_main = True
        self.started = True
        self.dismissed = False
        self.conflict = None
        self.helping = False
        self.other_name = ""
        self.server_version = ""
        self.status = SYNCED
        self.changed()

    def _outdated(self, version):
        """서버 기록을 더 새 버전이 썼음: 올리기를 멈추고 상태만 보여 줍니다 (묻는 상자 없음, 이 컴퓨터 기록은 그대로).
        같이 치는 중이면 그대로 같이 치기로 남아 횟수만 보냅니다 (서버 기록을 받아 맞추지는 않음)."""
        self.ctl.drop_prefer_server()
        self.conflict = None
        self.server_version = version or ""
        self.status = OUTDATED
        if not self.helping:
            self.started = False
            self.other_name = ""
        self.changed()

    def dirty(self, total, farm):
        """마지막 동기화 뒤 이 컴퓨터 기록이 바뀌었는지"""
        return S.record_hash(total, farm) != self.sync.state.get("last_synced_local_hash")

    def tick(self):
        """60초마다: 상황에 맞게 로그인 되살리기 / 프로필 다시 받기 / 시작 판단 다시 / 바뀐 기록 올리기.
        같이 치는 중이면 할 일은 fast_tick 이 합니다."""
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
        if self._reported is None or time.monotonic() - self._reported >= REPORT_EVERY:
            self.report_device()
        if not self.started:
            if self.status == OUTDATED:              # 이 앱이 바뀌지 않는 한 그대로: 서버에 다시 묻지 않음
                return
            self.begin_sync(ask=not self.dismissed)
            return
        if self.helping:
            return
        self.periodic()

    def _on_ctl_acted(self):
        """주 기기에서 사용자가 농장을 바꿨으면(사기·팔기·우편 받기 등) 곧 올리도록 예약합니다. 같이 치는 기기가 더 빨리 보고,
        주 기기를 넘기는 순간 아직 안 올린 것이 빠지는 일이 줄어듭니다. 창 설정만 바뀐 것이면 올릴 것이 없어 서버에 가지 않습니다(periodic 의 dirty)."""
        if not self.enabled or self.closed or not self.logged_in or self.helping:
            return
        if not self.started:                    # 켤 때 판단·다시 판단하는 중: 끝나면(_synced) 곧 올리도록 기억 (이슈 #178)
            self._acted_waiting = True
            return
        self.soon.start()

    def _upload_soon(self):
        if self.closed or self.asking or self.helping or not self.started or self.status in (OUTDATED, OTHER_DEVICE):
            return
        if self.sync_busy:                      # 다른 동기화가 끝나면 다시
            self.soon.start()
            return
        self.periodic()

    def periodic(self):
        """주 기기: 바뀐 기록이 있으면 올립니다 (그 사이 다른 기기가 주 기기가 됐으면 다시 판단)."""
        if self.helping or self.sync_busy:
            return
        total, farm = self._snapshot()
        counted = self.sync.unsent()
        if not self.dirty(total, farm):
            if self.status != SYNCED:
                self.status = SYNCED
                self.changed()
            return

        def work():
            return self.sync.tick(total, farm, force=True, counted=counted)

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
        # OTHER_DEVICE: 다른 기기가 이어 받음 -> 켤 때 판단이 같이 치기로 바꿈 / CONFLICT: 두 기록을 보여 주고 고르게 함
        self.begin_sync(ask=not self.dismissed)

    def upload_now(self, done, tries=UPLOAD_WAIT_TRIES):
        """주 기기: 바뀐 기록을 지금 한 번 올리고, 끝나면 화면 스레드에서 done(올렸거나 올릴 것이 없으면 True) (퀘스트 받기, ui/quest.py).
        로그인·동기화 시작 전·같이 치는 기기·충돌·더 새 버전이면 올리지 않고 done(False). 다른 동기화가 돌고 있으면
        UPLOAD_WAIT_MS 뒤 다시 보고 tries 번 넘게 기다렸으면 done(False). 올리기 결과 처리는 periodic 과 같음(_periodic_done)."""
        if (self.closed or not self.logged_in or self.profile is None or self.helping or not self.started or self.asking
                or self.status not in (SYNCED, OFFLINE)):
            done(False)
            return
        if self.sync_busy:
            if tries <= 0:
                done(False)
                return
            QTimer.singleShot(UPLOAD_WAIT_MS, lambda: self.upload_now(done, tries - 1))
            return
        total, farm = self._snapshot()
        counted = self.sync.unsent()
        if not self.dirty(total, farm):
            done(True)
            return

        def after(d, err):
            self._periodic_done(d, err)
            done(err is None and d is not None and d.action in (S.UPLOAD, S.NOTHING))

        self._sync_job(lambda: self.sync.tick(total, farm, force=True, counted=counted), after)

    def sync_now(self):
        """계정 창의 [지금 동기화]: 막혀 있던 질문도 다시 합니다. 같이 치는 중이면 밀린 횟수를 보내고 서버 기록으로 맞춥니다."""
        if not self.logged_in or self.profile is None or self.sync_busy:
            return
        self.dismissed = False
        self.error = ""
        if self.helping and self.status != OUTDATED:
            self.push_now(after=self.mirror)
            return
        if self.status == CONFLICT:
            # 서버 기록을 새로 읽고 다시 판단해 물음: 저장해 둔 충돌은 그 사이 다른 기기가 올렸으면 낡았을 수 있음 (이슈 #178)
            self.begin_sync(ask=True)
        elif self.started and self.status not in (OTHER_DEVICE, OUTDATED):
            total, farm = self._snapshot()
            counted = self.sync.unsent()
            self.status = SYNCING
            self.changed()
            self._sync_job(lambda: self.sync.tick(total, farm, force=True, counted=counted), self._periodic_done)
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
        counted = self.sync.unsent()
        settings = dict(self.ctl.settings)
        self.status = SYNCING
        self.changed()

        def work():
            return self.sync.resolve(choice, total, farm, server, settings, counted=counted)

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

    def take_over(self, gone=None):
        """여기를 주 기기로 합니다.
        - 같이 치는 중: 밀린 횟수를 먼저 보내고, 서버 기록을 이 기기 이름으로 적어 이어 받습니다 (이 컴퓨터 화면은 서버 기록의
          복사본이라 백업하지 않음). 원래 주 기기는 다음 확인 때 같이 치는 기기로 바뀌어 그 뒤 친 횟수를 보내옵니다.
          gone: 주 기기가 꺼져 저절로 이어 받을 때 그 기기 이름 (그 사이 다른 기기가 먼저 이어 받았으면 그대로 같이 치기).
        - 그 밖(계정 합치기 뒤 등): 이 컴퓨터 기록을 백업하고 서버 기록을 받아 바로 이 기기 이름으로 올립니다."""
        if self.sync_busy or not self.logged_in:
            return
        if self.helping:
            auto = gone is not None
            self.status = SYNCING
            self.changed()

            def work():
                server = self.sync.fetch_server()
                if not server:
                    return None
                newer = S.server_newer(server, self.sync.app_version)
                if newer:
                    raise S.ServerNewerError(newer)
                return self._claim(server, force=not auto)

            def done(got, err):
                if err is not None:
                    if isinstance(err, S.LeaseLostError):  # 그 사이 다른 기기가 주 기기가 됨: 그대로 같이 치기
                        self.status = HELPER
                        self._last_mirror = None
                        self.changed()
                        return
                    self._online_failed(err)
                    return
                if got is None:                         # 서버 기록이 없음: 켤 때 판단으로
                    self.begin_sync(ask=True)
                    return
                self._became_main(got, gone)

            self._sync_job(work, done, "take-over")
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
    def edited_backup_text(path):
        if not path:
            return ""
        import os
        return (f" 이 컴퓨터 기록은 저장 폴더에 {os.path.basename(path)} 로 남겨 두었어요. "
                "설정 > 기록 > 불러오기로 다시 쓸 수 있어요.")

    @staticmethod
    def backup_text(path):
        if not path:
            return ""
        import os
        return (f"고르지 않은 기록은 저장 폴더에 {os.path.basename(path)} 로 남겨 두었어요. "
                "설정 > 기록 > 불러오기로 다시 쓸 수 있어요.")

    # ---------- 끌 때 ----------
    def shutdown(self, timeout=EXIT_TIMEOUT):
        """앱을 끌 때: 바뀐 기록이 있으면 짧게 한 번 더 올립니다 (timeout 초까지만 기다림). 진행 중인 로그인은 멈춥니다.
        같이 치는 중이면 올리지 않고 밀린 횟수를 보냅니다 (보내지 못한 것은 sync.json 에 남아 다음에 보냄)."""
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.soon.stop()
        self.fast.stop()
        for bell in (self._bell_mirror, self._bell_absorb, self._bell_touch):
            bell.stop()
        self.live.close()                       # 실시간 연결 닫기 (길어도 live.CLOSE_WAIT_S)
        self._cancel_pending()
        if self._sync is not None:
            try:
                self.sync.persist()
            except Exception:
                pass
        if not (self.logged_in and self.profile and self.started):
            return
        end = time.monotonic() + timeout
        if self.helping:
            if self.sync.unsent() == (0, 0):
                return
            work_fn = self.sync.push
        else:
            if self.status not in (SYNCED, OFFLINE, SYNCING):
                return
            total, farm = self.ctl.snapshot()
            counted = self.sync.unsent()
            try:
                if not self.dirty(total, farm):
                    return
            except Exception:
                return

            def work_fn():
                return self.sync.tick(total, farm, force=True, counted=counted)
        self._sync_idle.wait(max(0.0, (end - time.monotonic()) / 2))       # 돌던 동기화가 있으면 조금 기다림
        self.client.timeout = max(0.5, min(self.client.timeout, end - time.monotonic()))
        self.client.retries = 0

        def work():
            try:
                work_fn()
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

    # ---------- 매크로 의심 표시 ----------
    def refresh_flag(self):
        """서버가 내 기록에 '매크로 의심' 표시를 했는지 다시 읽습니다. 따로 주기적으로 묻지 않고, 프로필을 받은 뒤
        (켤 때·로그인·닉네임 정하기), 계정 합치기 뒤, 계정 창·친구·순위 창을 열 때만 읽습니다.
        못 읽으면(오프라인, 서버 오류) 조용히 '표시 없음'으로 둡니다 (오류 글을 띄우지 않음).
        표시는 막는 것이 아니라 전체 순위에서만 빠진다는 뜻입니다 (supabase/migrations/20261207000000_macro_guard.sql)."""
        if not self.enabled or self.closed or not self.logged_in or self.profile is None or self._flag_busy:
            return
        self._flag_busy = True
        user = self.auth.user_id

        def work():
            try:
                return self.account.my_flag()
            except OnlineError:
                return False, None

        def done(res, err):
            self._flag_busy = False
            if user != self.auth.user_id or not self.logged_in:
                return                              # 그새 로그아웃하거나 다른 계정으로 바뀜
            flag, reason = res if err is None and isinstance(res, tuple) else (False, None)
            self.set_flagged(flag is True, reason)
        self.run(work, done, "flag")

    # ---------- 기기 버전 알리기 ----------
    def report_device(self):
        """로그인한 이 기기의 앱 버전·운영체제·판을 서버에 알립니다 (주인이 SQL 로 보는 기록, 화면 없음).
        프로필을 받은 뒤 한 번, 그 뒤 tick 이 1시간에 한 번까지 부릅니다. 로그인하지 않았으면 아무것도 보내지 않습니다.
        실패는 조용히 넘깁니다 (상자·상태 변화 없음). 알린 시각은 보내기 전에 적어 실패해도 1시간 뒤에 다시 합니다."""
        if not self.enabled or self.closed or not self.logged_in or self.profile is None:
            return
        self._reported = time.monotonic()
        device_id, device_name = self.sync.device_id, self.sync.device_name

        def work():
            try:
                self.account.report_device(device_id, device_name)
            except OnlineError:
                pass
        self.run(work, None, "report-device")

    # ---------- 정책을 받았다고 알리기 ----------
    def report_policy(self, version, done=None):
        """적용한 정책 번호와 앱 버전을 서버에 알립니다 (policy_seen, 관리 창의 '적용 현황'에 보임).
        ui/pet_sync.py 가 새 번호를 적용한 뒤와 5분마다 부릅니다. 로그인하지 않았으면 아무것도 보내지 않고 False.
        done(서버 답 {"version", "now"}) 은 잘 됐을 때만 화면 스레드에서 부릅니다. 실패는 조용히 넘깁니다."""
        if not self.enabled or self.closed or not self.logged_in or version is None:
            return False
        client = self.client

        def work():
            try:
                return net_policy.policy_seen(client, version, VERSION)
            except OnlineError:
                return None

        def after(res, err):
            if err is None and res is not None and done is not None:
                done(res)
        self.run(work, after, "policy-seen")
        return True

    def set_flagged(self, on, reason=None):
        reason = reason if on else None
        if bool(on) != self.flagged or reason != self.flag_reason:
            self.flagged = bool(on)
            self.flag_reason = reason
            self.changed()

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

    def set_nickname(self, nickname, done=None, notice="닉네임을 바꿨어요."):
        """이미 정한 닉네임을 서버에서 바꿉니다. done(오류 글 또는 '')은 프로필을 바꾼 뒤에 부르므로, '' 이면 서버에서 바뀐 것입니다
        (보석은 부른 쪽이 그때 뺌: Controller.change_nickname). 서버가 바꾼 줄을 돌려주지 않으면 실패로 봅니다."""
        def after(profile, err):
            if err is None and profile:
                self.profile = profile
                self.notice = notice
            elif err is None:
                err = AccountError("no_profile", "닉네임을 바꾸지 못했어요. 계정 창을 다시 열어 주세요.")
            if done:
                done(message(err) if err is not None else "")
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
        self.refresh_flag()

    def logout(self):
        """로그아웃: 바뀐 기록을 먼저 올려 보고(실패해도 괜찮음), 로그인 정보를 지웁니다. 이 컴퓨터의 기록은 그대로."""
        if not self.logged_in:
            return
        total, farm = self._snapshot()
        helping = self.helping
        upload = self.started and self.status in (SYNCED, OFFLINE) and not helping
        counted = self.sync.unsent() if self._sync is not None else None

        def work():
            try:
                if helping:                         # 같이 치는 중: 밀린 횟수만 보내 둠
                    self.sync.push()
                elif upload:
                    self.sync.tick(total, farm, force=True, counted=counted)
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
        self.ctl.drop_prefer_server()           # 계정이 바뀜: 다음 로그인은 평소대로 판단
        self._acted_waiting = False
        self.profile = None
        self.need_profile = False
        self.started = False
        self.dismissed = False
        self.status = OFF
        self.other_name = ""
        self.server_version = ""
        self.conflict = None
        self.helping = False
        self.helpers = []
        self.flagged = False
        self.flag_reason = None
        self._reported = None
        self._mirror_hash = None
        self._was_main = False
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
            rows = mauth.client.select("saves", S.OLD_COLUMNS, {"user_id": eq(session.user_id)}, limit=1)  # 요약만 (예전 서버도)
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
            self.refresh_flag()                     # 합친 계정의 표시가 넘어왔을 수 있음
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
