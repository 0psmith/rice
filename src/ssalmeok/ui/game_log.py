"""쌀먹 Qt - 플레이 기록 서비스 (GameLogService, ctl.game_log). 로그인해서 한 중요한 일을 서버에 한 줄씩 남깁니다 (이슈 #71):
뽑기·구매·판매·중복 교환·우편 받기·오락실 보석·서버 기록으로 바뀜·시즌 초기화·불러오기·초기화·되돌림·디버그 조작.
'뽑았던 펫이 없어졌다', '산 것이 사라졌다', '보석이 어디로 갔나' 같은 문의를 서버 기록으로 확인하려는 것입니다.
규칙과 통신은 net/game_log.py (줄 만들기, 모아 두는 파일, 보내기)에 있고, 여기서는 Controller 가 일을 마친 뒤 부르는 입구(record)와
보내는 때(바로, 5분마다, 끌 때)만 정합니다. 통신은 ctl.online.run 으로 스레드에서 하고, **게임을 막지 않습니다**:
- 로그인하지 않았거나 같이 치는 기기면 아무것도 모으지 않습니다 (서버에 아무것도 묻지 않는 원칙).
- 오프라인·서버 오류면 줄을 저장 폴더의 game_log.json 에 두었다가 다음 확인(5분마다)에 보냅니다.
- 이 기능이 없는 예전 서버면 이번 실행에서는 더 보내지 않습니다 (줄은 그대로).
- 켤 때 일어난 일(저장 파일 되돌림)은 아직 로그인 전이라 ctl.early_log 에 두었다가, 로그인한 뒤 첫 확인(flush)에서 남깁니다.
- 끌 때(shutdown)는 남은 줄을 한 번 보내 보되 최대 SHUTDOWN_WAIT 초만 기다립니다. 못 보낸 줄은 다음에 켤 때 보냅니다.
같은 줄을 두 번 보내도 서버가 한 번만 저장하므로(줄마다 cid) 겹쳐 보내거나 응답을 잃어도 늘지 않습니다.
기록에 적는 것은 값(개수·가격·바뀌기 전후 요약)뿐이고, 어떤 키를 눌렀는지는 적지 않습니다."""
import os
import threading
import traceback

from PySide6.QtCore import QObject, QTimer, Signal

import ssalmeok.storage.save as store
from ssalmeok.net import policy as net_policy
from ssalmeok.net.game_log import QUEUE_FILE, GameLog, GameLogQueue, gacha_data, make_event
from ssalmeok.update.version import VERSION

FIRST_MS = 60 * 1000            # 켠 지 이만큼 뒤 한 번 (지난 실행에서 못 보낸 줄, 켤 때 일어난 일)
EVERY_MS = 5 * 60 * 1000        # 그 뒤 이만큼마다 (보낼 줄이 있을 때만 서버를 부름)
SHUTDOWN_WAIT = 1.0             # 끌 때 한 번 더 보내 보는 최대 시간(초)


class GameLogService(QObject):
    flushed = Signal(int)       # 보내기를 마침 (이번에 서버에 보내 지운 줄 수, 0 일 수도 있음)

    def __init__(self, ctl, save_dir=None, parent=None):
        """ctl: Controller (ctl.online 이 있고 로그인해 있을 때만 모음). save_dir: game_log.json 을 둘 폴더 (없으면 온라인과 같은 폴더)"""
        super().__init__(parent if parent is not None else ctl)
        self.ctl = ctl
        on = getattr(ctl, "online", None)
        folder = save_dir or getattr(on, "save_dir", None) or store.SAVE_DIR
        self.queue = GameLogQueue(os.path.join(folder, QUEUE_FILE))
        self.api = None                 # 서버 통신 (net.game_log.GameLog, 처음 보낼 때 만듦)
        self.busy = False               # 보내는 중 (한 번에 하나)
        self.closed = False
        self._timer = None
        self.early = list(getattr(ctl, "early_log", None) or [])    # 켤 때 일어난 일 [(시각, kind, data)], 로그인한 뒤 남김
        if hasattr(ctl, "early_log"):
            ctl.early_log = []

    # ---------- 켜기 ----------
    def start_checks(self):
        """켠 지 FIRST_MS 뒤 한 번, 그 뒤 EVERY_MS 마다 남은 줄을 보냅니다 (Controller.start_game_log 가 부름)"""
        QTimer.singleShot(FIRST_MS, self, self.flush)
        self._timer = QTimer(self)
        self._timer.setInterval(EVERY_MS)
        self._timer.timeout.connect(self.flush)
        self._timer.start()

    # ---------- 읽기 ----------
    def _online(self):
        on = getattr(self.ctl, "online", None)
        if on is None or not getattr(on, "enabled", False) or getattr(on, "closed", False):
            return None
        return on

    def _uid(self):
        """기록을 서버에 남길 수 있는 사용자 id (로그인하지 않았으면 None)"""
        on = self._online()
        if on is None or not on.logged_in:
            return None
        return on.auth.user_id or None

    def pending(self):
        """지금 로그인한 사용자의 아직 보내지 못한 줄 수"""
        uid = self._uid()
        return self.queue.count_for(uid) if uid else 0

    # ---------- 모으기 ----------
    def record(self, kind, data, at=None, send=True):
        """일을 한 줄 모음 (Controller 가 일을 마친 뒤 부름). kind: net.game_log.KINDS 중 하나, data: 값 dict, at: 일어난 시각 (없으면 지금,
        서버 시각 추정값). 모았으면 True. 로그인하지 않았거나 같이 치는 기기면 아무것도 하지 않음. 오류는 게임으로 올리지 않습니다."""
        try:
            uid = self._uid()
            on = self._online()
            if self.closed or not uid or on.helping:
                return False
            try:
                device_id = on.sync.device_id
            except Exception:
                device_id = None
            row = make_event(kind, data, device_id, VERSION, net_policy.server_now() if at is None else at, uid)
            if row is None or not self.queue.add([row]):
                return False
            if send:
                self.flush()
            return True
        except Exception:
            traceback.print_exc()
            return False

    def record_gacha(self, results):
        """뽑기를 마친 뒤: Game.do_pulls 결과 목록을 gacha 줄로 (10개씩 batch 10, 남는 것은 1회씩). 모은 줄 수"""
        n = 0
        try:
            for d in gacha_data(results, self.ctl.game.gacha_cost()):
                n += bool(self.record("gacha", d, send=False))
            if n:
                self.flush()
        except Exception:
            traceback.print_exc()
        return n

    def _drain_early(self):
        """켤 때 일어난 일을 로그인했으면 남김 (로그인하지 않았으면 그대로 둠)"""
        if not self.early or self._uid() is None:
            return
        early, self.early = self.early, []
        for at, kind, data in early:
            self.record(kind, data, at=at, send=False)

    # ---------- 보내기 ----------
    def _api(self, on):
        if self.api is None:
            self.api = GameLog(on.client, on.auth, self.queue)
        return self.api

    def flush(self):
        """모은 줄을 스레드에서 보냅니다. 보낼 줄이 없거나 로그인하지 않았거나 이미 보내는 중이면 서버를 부르지 않고 False.
        보낸 줄이 있고 아직 남았으면 이어서 보냅니다 (못 보내면 멈춤: 5분마다 확인이 다시 부름)"""
        self._drain_early()
        on = self._online()
        if self.closed or self.busy or on is None or not self.pending():
            return False
        api = self._api(on)
        if api.unsupported:
            return False
        self.busy = True

        def after(res, err):
            self.busy = False
            self.flushed.emit(int(res or 0))
            if res and self.pending():
                self.flush()
        on.run(api.flush, after, "game-log")
        return True

    def shutdown(self, timeout=SHUTDOWN_WAIT):
        """앱을 끌 때: 남은 줄을 한 번 보내 보고 최대 timeout 초만 기다립니다 (못 보낸 줄은 파일에 남음)"""
        if self.closed:
            return
        self._drain_early()
        self.closed = True
        if self._timer is not None:
            self._timer.stop()
        on = self._online()
        if on is None or not self.pending() or self.busy:
            return
        api = self._api(on)
        if api.unsupported:
            return

        def work():
            try:
                api.flush()
            except Exception:
                pass
        t = threading.Thread(target=work, name="ssalmeok-exit-game-log", daemon=True)
        t.start()
        t.join(max(0.0, timeout))
