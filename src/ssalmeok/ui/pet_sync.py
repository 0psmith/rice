"""쌀먹 Qt - 서버 펫 맞추기. 켤 때 받아 둔 서버 펫을 바로 쓰고(오프라인이어도), 서버를 확인해 새로 생기거나 바뀐 펫을 받아
앱을 다시 켜지 않고 그 자리에서 반영합니다.
- start(): 저장 폴더의 pets/ 캐시를 내장 펫과 합쳐 바로 반영 → PET_SYNC_FIRST_MS 뒤 첫 서버 확인 → PET_SYNC_EVERY_MS(30분)마다.
- check_now(): 지금 확인 (로그인이 바뀌었을 때, 펫 관리 창에서 저장한 뒤). 확인 중이면 끝난 뒤 한 번 더.
- 네트워크(목록 받기, 그림 받기)는 스레드에서 하고, 반영(core.animals.apply_server, changed 알림)은 화면 스레드에서 합니다.
- 서버가 멈췄거나 인터넷이 끊겨도(막힌 망, 프록시 차단 페이지 포함) 알림 창을 띄우지 않습니다. 로그(qt_log.txt)에
  같은 사정은 한 줄만 적고(서버에 다시 닿을 때까지 되풀이해 적지 않음) 다음 주기(30분)에 다시 합니다.
- 반영하면 controller.changed({"animals"}) 를 보냅니다. 그림 캐시(AnimalAssets, 뽑기 창)는 core.animals.generation 을 보고
  스스로 비웁니다.
pets 표와 버킷은 공개 읽기라 로그인 없이(익명 Client) 읽습니다. 저장 형식은 net/pets.py, 합치기 규칙은 core/animals.py.

서버 배율·지금 시즌 (net/game.py)도 같은 확인에서 같이 받습니다 (타이머를 따로 두지 않음, 로그인 없이):
- start(): 저장 폴더의 rates.json(지난번에 받은 값, 없으면 모두 1)을 바로 Controller.set_rates 로 넣습니다.
- 서버 펫 목록을 받은 뒤(오프라인이 아닐 때만) 배율·시즌을 받아 rates.json 에 쓰고 Controller.set_rates /
  set_server_season 으로 넣습니다. 실패하면 아무것도 적지 않고(로그도 없이) 지난 값을 그대로 씁니다."""
import os
import sys
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal, Slot

import ssalmeok.storage.save as store
from ssalmeok.paths import resource_path
from ssalmeok.core import animals as core_animals
from ssalmeok.net import game as net_game
from ssalmeok.net.client import Client, NetError
from ssalmeok.net.pets import PetCache
from ssalmeok.ui.theme.consts import PET_SYNC_EVERY_MS, PET_SYNC_FIRST_MS

CHECKING = "확인 중"
UP_TO_DATE = "최신이에요"
OFFLINE = "서버에 연결하지 못했어요"
FAILED = "확인하지 못했어요"


def _log(msg):
    """조용한 기록: exe 에서는 qt_log.txt 로 갑니다 (platform/log.py 가 stderr 를 돌려 둠)"""
    try:
        print(f"[서버 펫 {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr)
    except Exception:
        pass


def find(ctl):
    """ctl 에 붙은 PetSync (없으면 None)"""
    try:
        return ctl.findChild(PetSync)
    except (AttributeError, RuntimeError, TypeError):
        return None


def ensure(ctl):
    """ctl 에 붙은 PetSync. 없으면 만들어 시작합니다."""
    sync = find(ctl)
    if sync is None:
        sync = PetSync(ctl).start()
    return sync


class PetSync(QObject):
    updated = Signal(int)           # 반영한 펫 수 (새로 생김·바뀜·숨김·빠짐)
    status = Signal(str)            # 지금 상태 글자 (CHECKING / UP_TO_DATE / OFFLINE / FAILED / "펫 N마리를 새로 받았어요")
    _finished = Signal(object)      # 스레드 -> 화면 스레드 (결과 dict)

    def __init__(self, ctl, cache=None, game_dir=None):
        """ctl: Controller (changed 시그널). 부모를 ctl 로 두어 앱이 끝날 때까지 남습니다 (find(ctl) 로 찾음).
        cache: 테스트용 PetCache (생략하면 저장 폴더의 pets/ 와 익명 Client)
        game_dir: rates.json 을 둘 폴더 (생략하면 cache 의 저장 폴더)"""
        super().__init__(ctl if isinstance(ctl, QObject) else None)
        self.ctl = ctl
        self.cache = cache if cache is not None else PetCache(store.SAVE_DIR, Client(), bundled=resource_path("animals"))
        root = getattr(self.cache, "root", None)
        self.game_dir = game_dir or (os.path.dirname(root) if root else store.SAVE_DIR)
        self.game_result = None         # 마지막으로 받은 (배율, 시즌) (확인용)
        self.busy = False
        self._again = False
        self._logged = None             # 마지막으로 로그에 적은 실패 ("offline" 또는 실패 글). 같은 것은 다시 적지 않음
        self.last = ""                  # 마지막 상태 글자
        self.last_result = None         # 마지막 PetCache.sync 결과 (확인용)
        self.checked_at = None          # 마지막으로 서버에 닿은 시각
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_now)
        self._finished.connect(self._finish)

    # ----- 시작 -----
    def start(self):
        """받아 둔 펫·배율을 바로 반영하고, 잠시 뒤 서버 확인을 시작합니다 (그 뒤 주기적으로). self 를 돌려줌."""
        self.apply_cached_game()
        self.apply_cached()
        self.timer.start(PET_SYNC_EVERY_MS)
        first = PET_SYNC_FIRST_MS
        if first <= 0:
            self.check_now()
        else:
            QTimer.singleShot(first, self, self.check_now)
        return self

    def apply_cached(self):
        """네트워크 없이 캐시만 반영합니다. 반영한 펫 수"""
        try:
            server = self.cache.animals()
        except Exception as e:                      # 캐시가 깨졌어도 내장 펫으로 계속
            _log(f"캐시를 읽지 못했어요: {e!r}")
            return 0
        return self._apply(server)

    # ----- 확인 -----
    def check_now(self):
        """지금 서버를 확인합니다 (스레드). 이미 확인 중이면 끝난 뒤 한 번 더. 시작했으면 True."""
        if self.busy:
            self._again = True
            return False
        self.busy = True
        self._set_status(CHECKING)
        threading.Thread(target=self._work, name="pet-sync", daemon=True).start()
        return True

    def _work(self):
        out = {"error": None, "result": None, "server": None, "game": None}
        try:
            out["result"] = self.cache.sync()
            out["server"] = self.cache.animals()
        except NetError as e:
            out["error"] = ("offline", str(e))
        except Exception as e:                      # 서버 일시 정지(5xx), 이상한 응답, 디스크 오류 등: 조용히 다음에
            out["error"] = ("failed", f"{e.__class__.__name__}: {e}")
        if not (out["error"] and out["error"][0] == "offline") and not (out["result"] or {}).get("offline"):
            out["game"] = self._fetch_game()        # 서버에 닿을 때만 (오프라인이면 한 번 더 기다리지 않음)
        try:
            self._finished.emit(out)
        except RuntimeError:                        # 앱이 끝나며 이 객체가 먼저 사라짐
            pass

    def _fetch_game(self):
        """배율·시즌 받기 (스레드). 받아서 rates.json 에 썼으면 (배율, 시즌), 실패하면 None (조용히)"""
        client = getattr(self.cache, "client", None)
        if client is None:
            return None
        try:
            rates, season = net_game.fetch(client)
        except Exception:                           # 오프라인·예전 서버(함수 없음)·이상한 답: 지난 값 그대로
            return None
        net_game.save_cache(self.game_dir, rates, season)
        return rates, season

    def apply_cached_game(self):
        """rates.json 의 배율(없으면 1)을 바로 게임에 넣습니다 (네트워크 없음). 시즌 번호는 알리지 않습니다
        (지난번 값이라 지금과 다를 수 있음. 시즌은 로그인한 동기화가 서버에서 직접 확인)."""
        rates, _ = net_game.load_cache(self.game_dir)
        self._apply_game(rates, None)

    def _apply_game(self, rates, season):
        set_rates = getattr(self.ctl, "set_rates", None)
        if set_rates is not None:
            try:
                set_rates(rates)
            except Exception as e:
                _log(f"배율을 반영하지 못했어요: {e!r}")
        set_season = getattr(self.ctl, "set_server_season", None)
        if season is not None and set_season is not None:
            try:
                set_season(season)
            except Exception as e:
                _log(f"시즌을 반영하지 못했어요: {e!r}")

    @Slot(object)
    def _finish(self, out):
        self.busy = False
        if out.get("game") is not None:
            self.game_result = out["game"]
            self._apply_game(*out["game"])
        res = out.get("result") or {}
        self.last_result = res
        err = out.get("error")
        if err is None and res.get("offline"):
            err = ("offline", "")
        n = 0
        if out.get("server") is not None:           # 오프라인이어도 캐시 목록(지난번 것)은 반영해 둠
            n = self._apply(out["server"])
        if err is None:
            self.checked_at = time.time()
            self._logged = None
            failed = res.get("failed") or {}
            if failed:
                _log("받지 못한 펫: " + ", ".join(f"{k} ({v})" for k, v in sorted(failed.items())))
            self._set_status(f"펫 {n}마리를 새로 받았어요" if n else UP_TO_DATE)
        elif err[0] == "offline":
            if self._logged != "offline":           # 끊긴 동안 30분마다 같은 줄을 쌓지 않게
                _log(f"오프라인: {err[1]}".rstrip(": "))
                self._logged = "offline"
            self._set_status(OFFLINE)
        else:
            if self._logged != err[1]:              # 같은 실패(이상한 응답 등)도 한 번만
                _log(f"확인 실패: {err[1]}")
                self._logged = err[1]
            self._set_status(FAILED)
        if self._again:
            self._again = False
            QTimer.singleShot(0, self, self.check_now)

    # ----- 반영 -----
    def _apply(self, server):
        """서버 펫 목록을 내장 펫과 합쳐 그 자리에서 바꿔 끼웁니다. 바뀐 게 있으면 changed({"animals"}). 바뀐 펫 수"""
        try:
            changed = core_animals.apply_server(server)
        except Exception as e:
            _log(f"반영하지 못했어요: {e!r}")
            return 0
        if not changed:
            return 0
        sig = getattr(self.ctl, "changed", None)
        if sig is not None:
            sig.emit(frozenset({"animals"}))
        self.updated.emit(len(changed))
        return len(changed)

    def _set_status(self, text):
        self.last = text
        self.status.emit(text)

    def stop(self):
        self.timer.stop()
