"""쌀먹 Qt - 서버 정책 맞추기: 서버 펫, 배율·뽑기 값, 지금 시즌, 서버 콘텐츠. 켤 때 받아 둔 것을 바로 쓰고(오프라인이어도),
서버를 확인해 바뀐 것을 받아 앱을 다시 켜지 않고 그 자리에서 반영합니다. 설계: docs/plans/2026-12-04-정책-예약-적용.md

확인 (로그인과 상관없이, 익명으로 읽음):
- start(): 받아 둔 배율(rates.json, 예약과 서버 시각 차이 포함)·콘텐츠·펫을 바로 반영 → PET_SYNC_FIRST_MS 뒤 첫 확인(전체) →
  POLICY_CHECK_MS(1분)마다 정책 번호만 묻기(policy_head). 번호가 마지막으로 적용한 번호와 다를 때만 전체를 다시 받습니다.
- 전체 받기: game_policy(지금 배율 + 다음 예약, 정책 번호, 서버 시각) → 펫 목록·그림 → 지금 시즌 → 콘텐츠 표·파일 → 공지.
  모두 잘 받았을 때만 그 번호를 '적용한 번호'로 적습니다 (반쯤 받았으면 다음 1분 확인에서 다시 받음).
- check_now(): 지금 전체를 받음 (켤 때, 로그인이 바뀌었을 때, 콘텐츠 관리 창에서 저장한 뒤). 확인 중이면 끝난 뒤 한 번 더.
- 예전 서버(policy_head·game_policy 가 없음, 404): 예전처럼 PET_SYNC_EVERY_MS(5분)마다 전체를 받고 배율은 game_rates 로 받습니다.
  그 5분 확인에서 game_policy 가 되면 다시 1분 확인으로 돌아갑니다.

예약 적용 (서버에 묻지 않음):
- 배율은 game_policy 의 next({"rates", "at"}), 콘텐츠는 행마다 effective_at·prev 로 예약됩니다. 어느 값을 쓸지는 늘
  서버 시각 추정값(net/policy.py 의 CLOCK: 이 컴퓨터 시계 + 서버와의 차이)으로 정합니다. 컴퓨터 시계가 틀려도 모든 앱이 같은
  서버 시각에 바뀝니다.
- 가장 이른 미래 예약 시각에 타이머(due)를 걸고, 그때 받아 둔 값으로 다시 합칩니다 (apply_schedule). 그 순간 모든 앱이 서버를
  부르지 않게 하려고 서버는 부르지 않습니다. 타이머는 길어도 DUE_MAX_MS 마다 다시 계산합니다.

받았다고 알리기 (로그인한 앱만, OnlineService.report_policy):
- 전체를 받아 적용한 뒤와 POLICY_SEEN_MS(5분)마다 policy_seen(적용한 번호, 앱 버전)을 부릅니다.
  돌려받은 번호가 내 번호보다 크면 바로 다시 받습니다. 로그인하지 않았으면 아무것도 보내지 않습니다.

받아 둔 파일 바꿔치기 막기 (net/filecheck.py, 펫 그림과 콘텐츠 그림·글꼴):
- 켤 때: 받아 둔 것을 반영할 때(PetCache.animals, ContentCache.items) 파일을 확인해 받은 것과 다른 파일은 쓰지 않고
  (펫은 그림이 없는 것처럼, 콘텐츠는 내장·기본 모양) 고칠 일(_repair)로 적어 둡니다. 잠시 뒤의 첫 전체 확인이 다시 받습니다.
- 확인할 때마다(1분 확인 포함): 스레드에서 먼저 verify 로 확인해 바꿔치기된 파일을 지웁니다. 하나라도 있거나 고칠 일이 남았으면
  정책 번호만 묻지 않고 전체를 받아 다시 받습니다 (모두 멀쩡하면 서버에 더 묻지 않음). 오프라인이면 지운 채로(쓰지 않고)
  서버에 닿을 때까지 1분마다 다시 해 봅니다. 예전 서버의 5분 사이 1분 확인은 화면 스레드에서 읽기만 해서 확인합니다.
- 펫과 콘텐츠의 고칠 일은 따로 적고 따로 지웁니다 (한쪽 실패가 다른 쪽을 붙잡지 않게). 고칠 일 때문에 전체를 받았는데도
  두 번 이어 고쳐지지 않으면(지울 수 없는 파일, 계속 실패하는 받기) 그 뒤로는 REPAIR_BACKOFF_S(10분)에 한 번만 전체를 받습니다.
- 비용: 확인한 파일의 크기·시각을 캐시 목록에 적어 두어, 그대로인 파일은 os.stat 만 합니다 (내용은 바뀐 파일만 다시 읽음).
  다만 켤 때마다 확인 스레드의 첫 확인은 기록을 믿지 않고 모든 파일을 한 번 읽습니다 (기록을 손으로 고친 경우).
- 바꿔치기를 찾았으면 다시 받은 뒤 목록이 그대로여도 그림 캐시를 비웁니다 (core.animals.touch, content_sync.refresh).

그 밖에:
- 네트워크(목록·그림 받기)는 스레드에서 하고, 반영(core.animals.apply_server, Controller.set_rates, content_sync)은 화면
  스레드에서 합니다.
- 서버가 멈췄거나 인터넷이 끊겨도(막힌 망, 프록시 차단 페이지 포함) 알림 창을 띄우지 않습니다. 로그(qt_log.txt)에 같은 사정은
  한 줄만 적고(서버에 다시 닿을 때까지 되풀이해 적지 않음) 다음 확인에서 다시 합니다.
- 펫이 바뀌면 controller.changed({"animals"}), 배율이 바뀌면 Controller.set_rates 가 changed({"money"}), 콘텐츠가 바뀌면
  ui/content_sync 가 changed({"all"}) 를 보냅니다. 받은 배율·시즌·예약은 저장 폴더의 rates.json 에 둡니다 (net/game.py).
- 공지(game_notice)는 저장 폴더의 notice.json 에 두고(net/notice.py), 글이 바뀌면 notice_changed 를 보냅니다 (공지 창이 다시 그림).
  공지 함수가 없는 예전 서버면 받아 둔 공지(없으면 앱에 들어 있는 공지)를 그대로 씁니다.
- 퀘스트 설정(quest_config)도 같이 받아 quests.json 에 두고(net/quest.py), 바뀌면 ctl.quest.reload_config() (ui/quest.py).
  퀘스트 함수가 없는 예전 서버면 받아 둔 설정(없으면 앱 기본값) 그대로입니다.
실시간 초인종 (ADR 0006, ctl.online.live 의 ui/live.py LiveLink, 없으면 예전 그대로):
- 'policy' 채널의 알림(정책 번호가 바뀜)을 받으면 0~POLICY_BELL_SPREAD_MS 뒤 정책 번호를 묻습니다(check(full=False), 그 뒤 흐름은 같음).
  알림의 번호가 이미 다 받은 번호와 같으면 묻지 않습니다. 채널에 (다시) 들어가면 끊긴 사이 놓친 것이 있을 수 있어 한 번 묻습니다.
- 알림이 살아 있는 동안 1분 타이머는 그대로 돌되, 서버에는 POLICY_LIVE_MS(10분)에 한 번만 묻고 그 사이에는 받아 둔 파일 확인만
  합니다(바꿔치기된 파일이 있으면 바로 전체). 끊기면 다시 1분마다 묻습니다.
pets 표와 버킷은 공개 읽기라 로그인 없이(익명 Client) 읽습니다. 저장 형식은 net/pets.py, 합치기 규칙은 core/animals.py."""
import os
import sys
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal, Slot

import ssalmeok.storage.save as store
from ssalmeok.core import animals as core_animals
from ssalmeok.net import game as net_game
from ssalmeok.net import notice as net_notice
from ssalmeok.net import policy as net_policy
from ssalmeok.net import quest as net_quest
from ssalmeok.net.client import Client, NetError, OnlineError
from ssalmeok.net.content import ContentCache
from ssalmeok.net.pets import PetCache
from ssalmeok.paths import resource_path
from ssalmeok.ui import content_sync
from ssalmeok.ui.live import POLICY as LIVE_POLICY
from ssalmeok.ui.live import Bell
from ssalmeok.ui.theme.consts import (DUE_MAX_MS, PET_SYNC_EVERY_MS, PET_SYNC_FIRST_MS, POLICY_BELL_SPREAD_MS,
                                      POLICY_CHECK_MS, POLICY_LIVE_MS, POLICY_SEEN_MS)

CHECKING = "확인 중"
UP_TO_DATE = "최신이에요"
OFFLINE = "서버에 연결하지 못했어요"
FAILED = "확인하지 못했어요"
POLICY, LEGACY = "policy", "legacy"     # 서버 모양: 정책 번호를 앎 / 예전 서버 (5분마다 전체)
DUE_SLACK_MS = 30                       # 예약 시각 바로 뒤에 깨도록 조금 늦게
REPAIR_FREE_TRIES = 2                   # 고칠 일로 바로 전체를 받는 횟수 (이어 실패하면 그 뒤로는 띄엄띄엄)
REPAIR_BACKOFF_S = 600                  # 그 뒤 고칠 일로 전체를 받는 가장 짧은 간격 (초)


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
    notice_changed = Signal()       # 서버 공지가 바뀌어 notice.json 에 새로 적음
    _finished = Signal(object)      # 스레드 -> 화면 스레드 (결과 dict)

    def __init__(self, ctl, cache=None, game_dir=None, content_cache=None, clock=None):
        """ctl: Controller (changed 시그널). 부모를 ctl 로 두어 앱이 끝날 때까지 남습니다 (find(ctl) 로 찾음).
        cache: 테스트용 PetCache (생략하면 저장 폴더의 pets/ 와 익명 Client)
        game_dir: rates.json 을 둘 폴더 (생략하면 cache 의 저장 폴더)
        content_cache: 테스트용 net.content.ContentCache (생략하면 같은 저장 폴더의 content/ 와 cache 의 Client)
        clock: 테스트용 net.policy.ServerClock (생략하면 앱 전체가 같이 쓰는 net.policy.CLOCK)"""
        super().__init__(ctl if isinstance(ctl, QObject) else None)
        self.ctl = ctl
        self.cache = cache if cache is not None else PetCache(store.SAVE_DIR, Client(), bundled=resource_path("animals"))
        root = getattr(self.cache, "root", None)
        self.game_dir = game_dir or (os.path.dirname(root) if root else store.SAVE_DIR)
        self.content_cache = content_cache
        self.clock = clock or net_policy.CLOCK
        self.content_result = None      # 마지막 ContentCache.sync 결과 (확인용)
        self._content_logged = None     # 콘텐츠 확인 실패를 로그에 한 번만 적으려고
        self.game_result = None         # 마지막으로 받은 (지금 배율, 시즌) (확인용)
        self.policy = {"rates": None, "next": None, "version": None}   # 아는 배율과 다음 예약 (net.policy.clean_policy 모양)
        self.version = None             # 마지막으로 다 받아 적용한 정책 번호 (모르면 None)
        self.mode = POLICY              # POLICY / LEGACY (예전 서버)
        self.busy = False
        self._again = False
        self._again_full = False
        self._last_full = None          # 마지막으로 전체를 받은 때 (time.monotonic, 예전 서버의 5분 간격용)
        self._logged = None             # 마지막으로 로그에 적은 실패 ("offline" 또는 실패 글). 같은 것은 다시 적지 않음
        self.last = ""                  # 마지막 상태 글자
        self.last_result = None         # 마지막 PetCache.sync 결과 (확인용)
        self.checked_at = None          # 마지막으로 서버에 닿은 시각
        self.heads = 0                  # policy_head 를 물은 수 (확인용)
        self._repair_pets = False       # 바꿔치기된 펫 그림을 찾았고 아직 서버에서 다시 받지 못함 (다음 확인은 전체)
        self._repair_content = False    # 같은 일, 콘텐츠 파일
        self._repair_tries = 0          # 고칠 일로 전체를 받았는데 고쳐지지 않은 횟수 (이어서)
        self._repair_at = None          # 마지막으로 고칠 일로 전체를 받은 때 (time.monotonic)
        self.repairs = 0                # 확인에서 바꿔치기를 찾은 수 (확인용)
        self.due_at = None              # 다음 예약 시각 (서버 시각, 없으면 None)
        self.timer = QTimer(self)       # 1분 확인 (예전 서버면 그중 5분마다만 전체)
        self.timer.timeout.connect(self.tick)
        self.due = QTimer(self)         # 예약 시각에 받아 둔 값으로 다시 합치기 (서버를 부르지 않음)
        self.due.setSingleShot(True)
        self.due.timeout.connect(self.apply_schedule)
        self.seen_timer = QTimer(self)  # 받았다고 알리기 (로그인한 앱만)
        self.seen_timer.timeout.connect(self.report_seen)
        self._finished.connect(self._finish)
        self.live = None                # 실시간 초인종 (ctl.online.live, start 에서 붙임. 없으면 1분 확인 그대로)
        self.bell = Bell(self._rung, delay_ms=0, spread_ms=POLICY_BELL_SPREAD_MS, parent=self)
        self._last_ask = None           # 마지막으로 서버에 물은(확인을 시작한) 때 (time.monotonic)

    # ----- 시작 -----
    def start(self):
        """받아 둔 펫·배율·콘텐츠를 바로 반영하고, 잠시 뒤 서버 확인을 시작합니다 (그 뒤 1분마다). self 를 돌려줌."""
        self.apply_cached_game()
        self.apply_cached_content()
        self.apply_cached()
        self.timer.start(POLICY_CHECK_MS)
        self.seen_timer.start(POLICY_SEEN_MS)
        self.arm()
        self.attach_live()
        first = PET_SYNC_FIRST_MS
        if first <= 0:
            self.check_now()
        else:
            QTimer.singleShot(first, self, self.check_now)
        return self

    # ----- 실시간 초인종 -----
    def attach_live(self, live=None):
        """정책 알림을 받습니다 (live 를 주지 않으면 ctl.online.live). 없으면 아무 일도 없음"""
        if live is None:
            live = getattr(getattr(self.ctl, "online", None), "live", None)
        if live is None or live is self.live:
            return
        self.live = live
        live.rang.connect(self._on_rang)
        live.live_changed.connect(self._on_live)

    def live_ok(self):
        """정책 알림이 살아 있는지"""
        return bool(self.live is not None and self.live.policy_live)

    def _on_rang(self, kind, version):
        if kind != "policy":
            return
        if version is not None and self.version is not None and version == self.version:
            return                                  # 이미 다 받은 번호 (이 컴퓨터가 방금 받음 등)
        self.bell.ring()

    def _on_live(self, kind, on):
        if kind == LIVE_POLICY and on and self.version is not None:
            self.bell.ring()                        # (다시) 들어감: 끊긴 사이 바뀌었을 수 있어 한 번 물음

    def _rung(self):
        self.check(full=False)                      # 확인 중이면 끝난 뒤 한 번 더 (check 가 모아 둠)
        return True

    @property
    def _repair(self):
        """고칠 일이 남았는지 (펫 또는 콘텐츠)"""
        return self._repair_pets or self._repair_content

    @_repair.setter
    def _repair(self, value):
        self._repair_pets = self._repair_content = bool(value)

    def _force_ok(self):
        """고칠 일로 지금 전체를 받아도 되는지 (두 번 이어 실패한 뒤로는 REPAIR_BACKOFF_S 에 한 번)"""
        return (self._repair_tries < REPAIR_FREE_TRIES or self._repair_at is None
                or time.monotonic() - self._repair_at >= REPAIR_BACKOFF_S)

    def apply_cached(self):
        """네트워크 없이 캐시만 반영합니다. 반영한 펫 수"""
        try:
            server = self.cache.animals()
        except Exception as e:                      # 캐시가 깨졌어도 내장 펫으로 계속
            _log(f"캐시를 읽지 못했어요: {e!r}")
            return 0
        if getattr(self.cache, "bad", None):        # 바꿔치기된 그림은 빠졌음: 다음 확인에서 다시 받음
            self._repair_pets = True
        return self._apply(server)

    # ----- 서버 콘텐츠 -----
    def _content(self):
        """콘텐츠 캐시 (처음 쓸 때 만듦: 펫 캐시와 같은 저장 폴더·Client)"""
        if self.content_cache is None:
            client = getattr(self.cache, "client", None) or Client()
            self.content_cache = ContentCache(self.game_dir, client)
        return self.content_cache

    def apply_cached_content(self):
        """받아 둔 콘텐츠를 지금 서버 시각에 맞는 모습으로 반영합니다 (네트워크 없음). 바뀐 (kind, id) 수"""
        try:
            cache = self._content()
            n = len(content_sync.apply_cached(ctl=self.ctl, cache=cache, now=self.clock.now()))
        except Exception as e:
            _log(f"콘텐츠 캐시를 반영하지 못했어요: {e!r}")
            return 0
        if getattr(cache, "bad", None):             # 바꿔치기된 파일은 빠졌음: 다음 확인에서 다시 받음
            self._repair_content = True
        return n

    def _fetch_content(self):
        """콘텐츠 확인 (스레드). {"result", "error"} (error: None / ("offline" | "failed", 글))"""
        out = {"result": None, "error": None}
        try:
            out["result"] = self._content().sync(server_now=self.clock.now())
        except NetError as e:
            out["error"] = ("offline", str(e))
        except Exception as e:                      # 이상한 응답·디스크 오류: 받아 둔 것 그대로
            out["error"] = ("failed", f"{e.__class__.__name__}: {e}")
        return out

    def _finish_content(self, got, quiet=False):
        """콘텐츠 확인 결과를 화면 스레드에서 정리합니다 (반영은 apply_schedule). 잘 받았으면 True.
        quiet: 펫 확인이 이미 실패를 로그에 적었음 (같은 사정을 두 줄로 적지 않게)"""
        if got is None:
            return False
        self.content_result = got.get("result")
        err = got.get("error")
        failed = (got.get("result") or {}).get("failed") or {}
        if err is None and (got.get("result") or {}).get("offline"):
            err = ("offline", "")
        if err is not None:
            if quiet:
                pass
            elif self._content_logged != err[0] + err[1]:
                _log(f"콘텐츠 확인 실패: {err[1] or err[0]}")
                self._content_logged = err[0] + err[1]
            return False
        self._content_logged = None
        if failed:
            _log("받지 못한 콘텐츠: " + ", ".join(f"{k} ({v})" for k, v in sorted(failed.items())))
        return True

    # ----- 확인 -----
    def tick(self):
        """1분 타이머: 받아 둔 파일 확인 + 정책 번호만 묻기. 예전 서버면 5분마다 전체 (그 사이에는 파일 확인만,
        바꿔치기된 파일이 있으면 바로 전체)"""
        if self.mode == LEGACY:
            if self._last_full is not None and time.monotonic() - self._last_full < PET_SYNC_EVERY_MS / 1000 - 1:
                if (self._repair or self._local_bad()) and self._force_ok():
                    return self.check(full=True)
                return False
            return self.check(full=True)
        if (self.live_ok() and self._last_ask is not None
                and time.monotonic() - self._last_ask < POLICY_LIVE_MS / 1000 - 1):
            # 알림이 살아 있음: 서버에는 10분에 한 번만. 그 사이에는 받아 둔 파일만 확인 (예전 서버의 5분 사이와 같음)
            if (self._repair or self._local_bad()) and self._force_ok():
                return self.check(full=True)
            return False
        return self.check(full=False)

    def _local_bad(self):
        """받아 둔 파일 중 바꿔치기된 것이 있는지 (화면 스레드, 읽기만: 그대로인 파일은 os.stat 만)"""
        for cache in (self.cache, self._content()):
            check = getattr(cache, "bad_files", None)
            try:
                if check is not None and check():
                    return True
            except Exception as e:
                _log(f"받아 둔 파일을 확인하지 못했어요: {e!r}")
        return False

    def _verify(self, out):
        """받아 둔 파일 확인 (스레드). 바꿔치기된 파일을 지우고 out 에 적습니다. 펫이 빠졌으면 그 목록도 (오프라인이어도 반영)"""
        for name, get in (("bad_pets", lambda: self.cache), ("bad_content", self._content)):
            try:
                verify = getattr(get(), "verify", None)
                out[name] = sorted(verify()) if verify is not None else []
            except Exception as e:                  # 확인을 못 해도 평소 확인은 그대로
                out[name] = []
                _log(f"받아 둔 파일을 확인하지 못했어요: {e!r}")
        if out["bad_pets"]:
            try:
                out["server"] = self.cache.animals()
            except Exception:
                pass
        return bool(out["bad_pets"] or out["bad_content"])

    def check_now(self):
        """지금 서버에서 전체를 받습니다 (스레드). 이미 확인 중이면 끝난 뒤 한 번 더. 시작했으면 True."""
        return self.check(full=True)

    def check(self, full=True):
        """full: 정책 번호와 상관없이 전체를 받음. 아니면 번호만 묻고 바뀌었을 때만 전체"""
        if self.busy:
            self._again = True
            self._again_full = self._again_full or full
            return False
        self.busy = True
        self._last_ask = time.monotonic()
        if full:
            self._last_full = time.monotonic()
        self._set_status(CHECKING)
        threading.Thread(target=self._work, args=(full, self._repair, self._force_ok()), name="pet-sync",
                         daemon=True).start()
        return True

    def _work(self, full, repair=False, force_ok=True):
        out = {"error": None, "result": None, "server": None, "game": None, "content": None, "policy": None, "notice": None,
               "quests": None, "legacy": None, "same": False, "full": full, "bad_pets": [], "bad_content": [], "repairing": False}
        client = getattr(self.cache, "client", None)
        try:
            if self._verify(out) or repair:         # 바꿔치기된 파일: 번호만 묻지 않고 전체를 받아 다시 받음
                if full or force_ok:                # (이어 실패했으면 띄엄띄엄)
                    full = out["full"] = out["repairing"] = True
            self._work_in(client, full, out)
        except Exception as e:                      # 생각 못 한 실패도 화면 스레드로 (busy 가 남지 않게)
            out["error"] = out["error"] or ("failed", f"{e.__class__.__name__}: {e}")
        try:
            self._finished.emit(out)
        except RuntimeError:                        # 앱이 끝나며 이 객체가 먼저 사라짐
            pass

    def _work_in(self, client, full, out):
        if not full and self.mode == POLICY and client is not None:
            self.heads += 1
            try:
                head = net_policy.head(client, self.clock)
            except NetError as e:
                out["error"] = ("offline", str(e))
                return
            except Exception as e:
                if not net_policy.missing_function(e):
                    out["error"] = ("failed", f"{e.__class__.__name__}: {e}")
                    return
                out["legacy"] = True                # 예전 서버: 예전처럼 전체
            else:
                if self.version is not None and head["version"] == self.version:
                    out["same"] = True
                    return
        pol = None
        if client is not None:
            try:
                pol = net_policy.game_policy(client, self.clock)
                out["legacy"] = False
            except NetError as e:
                out["error"] = ("offline", str(e))
                return
            except Exception as e:                  # 예전 서버(함수 없음)·이상한 답: 펫·콘텐츠는 그대로 받음
                if net_policy.missing_function(e):
                    out["legacy"] = True
        out["policy"] = pol
        try:
            out["result"] = self.cache.sync()
            out["server"] = self.cache.animals()
        except NetError as e:
            out["error"] = ("offline", str(e))
        except Exception as e:                      # 서버 일시 정지(5xx), 이상한 응답, 디스크 오류 등: 조용히 다음에
            out["error"] = ("failed", f"{e.__class__.__name__}: {e}")
        if not (out["error"] and out["error"][0] == "offline") and not (out["result"] or {}).get("offline"):
            out["game"] = self._fetch_game(client, pol, out["legacy"])   # 서버에 닿을 때만
            out["content"] = self._fetch_content()
            out["notice"] = self._fetch_notice(client)
            out["quests"] = self._fetch_quests(client)

    def _fetch_quests(self, client):
        """퀘스트 설정 받기 (스레드). 받은 설정은 quests.json 에 씁니다 (공지와 같은 방식).
        "changed" / "same" / "missing"(퀘스트 함수가 없는 예전 서버: 앱 기본값) / None(못 받음, 다음 확인에서 다시)"""
        if client is None:
            return None
        try:
            got = net_quest.fetch_config(client)
        except Exception as e:
            return "missing" if net_policy.missing_function(e) else None
        if net_quest.load_cache(self.game_dir) == got:
            return "same"
        if not net_quest.save_cache(self.game_dir, got):
            return None
        return "changed"

    def _fetch_notice(self, client):
        """서버 공지 받기 (스레드). 받은 공지는 notice.json 에 씁니다.
        "changed"(글이 바뀜) / "same" / "missing"(공지 함수가 없는 예전 서버) / None(못 받음, 다음 확인에서 다시)"""
        if client is None:
            return None
        try:
            got = net_notice.fetch(client)
        except Exception as e:
            return "missing" if net_policy.missing_function(e) else None
        old = net_notice.load_cache(self.game_dir)
        if old is not None and old["text"] == got["text"]:
            return "same"
        if not net_notice.save_cache(self.game_dir, got):
            return None
        return "changed"

    def _fetch_game(self, client, pol, legacy):
        """시즌(정책을 아는 서버) 또는 배율·시즌(예전 서버) 받기 (스레드). (정책, 시즌), 실패하면 None (조용히).
        받은 값은 rates.json 에 씁니다."""
        if client is None:
            return None
        if pol is not None:
            try:
                season = net_game.current_season(client)
            except OnlineError:
                season = None
        elif legacy:
            try:
                rates, season = net_game.fetch(client)
            except Exception:                       # 오프라인·더 예전 서버(함수 없음)·이상한 답: 지난 값 그대로
                return None
            pol = {"rates": rates, "next": None, "version": None}
        else:
            return None
        net_game.save_cache(self.game_dir, pol["rates"], season, next=pol.get("next"), version=pol.get("version"),
                            offset=self.clock.offset if self.clock.known else None)
        return pol, season

    def apply_cached_game(self):
        """rates.json 의 배율·예약(없으면 기본값)과 서버 시각 차이를 바로 씁니다 (네트워크 없음). 시즌 번호는 알리지 않습니다
        (지난번 값이라 지금과 다를 수 있음. 시즌은 로그인한 동기화가 서버에서 직접 확인)."""
        state = net_game.load_state(self.game_dir)
        self.clock.restore(state["offset"])
        self.policy = {"rates": state["rates"], "next": state["next"], "version": state["version"]}
        self._apply_rates()

    def _apply_rates(self):
        """지금 서버 시각에 맞는 배율(예약 시각이 지났으면 예약 값)을 게임에 넣습니다"""
        rates = net_policy.rates_at(self.policy, self.clock.now())
        set_rates = getattr(self.ctl, "set_rates", None)
        if set_rates is not None:
            try:
                set_rates(rates)
            except Exception as e:
                _log(f"배율을 반영하지 못했어요: {e!r}")
        return rates

    def _apply_season(self, season):
        set_season = getattr(self.ctl, "set_server_season", None)
        if season is not None and set_season is not None:
            try:
                set_season(season)
            except Exception as e:
                _log(f"시즌을 반영하지 못했어요: {e!r}")

    # ----- 예약 -----
    def apply_schedule(self):
        """받아 둔 배율·콘텐츠를 지금 서버 시각에 맞게 다시 합치고 다음 예약에 타이머를 겁니다 (서버를 부르지 않음)"""
        self._apply_rates()
        self.apply_cached_content()
        self.arm()

    def arm(self):
        """가장 이른 미래 예약(배율·콘텐츠)에 due 타이머를 겁니다. 예약 시각(서버 시각) 또는 None"""
        now = self.clock.now()
        dues = [net_policy.next_due(self.policy, now)]
        try:
            dues.append(self._content().next_change(now))
        except Exception:
            pass
        dues = [d for d in dues if d is not None]
        if not dues:
            self.due.stop()
            self.due_at = None
            return None
        self.due_at = min(dues)
        ms = max(0, int((self.due_at - now) * 1000) + DUE_SLACK_MS)
        self.due.start(min(ms, DUE_MAX_MS))
        return self.due_at

    # ----- 받았다고 알리기 -----
    def report_seen(self):
        """로그인했으면 적용한 정책 번호를 서버에 알립니다 (OnlineService.report_policy). 보냈으면 True"""
        if self.version is None:
            return False
        report = getattr(getattr(self.ctl, "online", None), "report_policy", None)
        if report is None:
            return False
        try:
            return bool(report(self.version, self._seen_done))
        except Exception as e:
            _log(f"받았다고 알리지 못했어요: {e!r}")
            return False

    def _seen_done(self, got):
        """policy_seen 답: 서버 번호가 내 번호보다 크면 바로 다시 받음"""
        ver = (got or {}).get("version")
        if isinstance(ver, int) and self.version is not None and ver > self.version:
            self.check_now()

    @Slot(object)
    def _finish(self, out):
        self.busy = False
        bad_pets, bad_content = out.get("bad_pets"), out.get("bad_content")
        if bad_pets:
            self._repair_pets = True
        if bad_content:
            self._repair_content = True
        if bad_pets or bad_content:
            self.repairs += 1
            _log(f"받아 둔 파일 {len(bad_pets or []) + len(bad_content or [])}개가 받은 것과 달라 쓰지 않고 다시 받아요")
        if out.get("legacy") is True:
            self.mode = LEGACY
        elif out.get("legacy") is False:
            self.mode = POLICY
        err = out.get("error")
        if out.get("same"):
            self.checked_at = time.time()
            self._logged = None
            self._set_status(UP_TO_DATE)
            self._again_check()
            return
        if out.get("game") is not None:
            pol, season = out["game"]
            self.policy = pol
            self.game_result = (self._apply_rates(), season)
            self._apply_season(season)
        elif out.get("policy") is not None:         # 배율은 받았지만 시즌·저장이 안 됨: 배율만
            self.policy = out["policy"]
            self._apply_rates()
        res = out.get("result") or {}
        self.last_result = res
        if err is None and res.get("offline"):
            err = ("offline", "")
        n = 0
        if out.get("server") is not None:           # 오프라인이어도 캐시 목록(지난번 것)은 반영해 둠
            n = self._apply(out["server"])
        if bad_pets and not n:                      # 목록은 그대로(다시 받음): 바꿔치기된 그림을 읽어 둔 캐시만 비움
            self._touch_pets()
        content_ok = False
        try:
            content_ok = self._finish_content(out.get("content"), quiet=err is not None)
        except Exception as e:                      # 콘텐츠가 안 돼도 펫·게임은 그대로
            _log(f"콘텐츠를 반영하지 못했어요: {e!r}")
        if err is None and out.get("result") is not None:     # 펫을 서버와 맞췄음 (아직 다르면 남김)
            self._repair_pets = bool(getattr(self.cache, "bad", None))
        if content_ok:                              # 콘텐츠를 서버와 맞췄음 (아직 다르면 아래 반영에서 다시 적힘)
            self._repair_content = bool(getattr(self.content_cache, "bad", None))
        try:
            self.apply_schedule()                   # 콘텐츠·배율을 지금 서버 시각에 맞게 (그리고 다음 예약 타이머)
        except Exception as e:
            _log(f"예약을 반영하지 못했어요: {e!r}")
        if out.get("repairing"):                    # 고칠 일로 전체를 받음: 그래도 남았으면 실패로 셈 (띄엄띄엄 다시)
            self._repair_at = time.monotonic()
            self._repair_tries = self._repair_tries + 1 if self._repair else 0
        elif not self._repair:
            self._repair_tries = 0
        if bad_content:                             # 표가 그대로여도 그림 캐시를 비우고 글꼴을 다시 등록
            content_sync.refresh(self.ctl)
        if out.get("notice") == "changed":          # 공지 글이 바뀜 (notice.json 에 이미 적음)
            self.notice_changed.emit()
        if out.get("quests") == "changed":          # 퀘스트 설정이 바뀜 (quests.json 에 이미 적음): 다음 [수령]부터
            quest = getattr(self.ctl, "quest", None)
            if quest is not None:
                try:
                    quest.reload_config()
                except Exception as e:
                    _log(f"퀘스트 설정을 반영하지 못했어요: {e!r}")
        if err is None:
            self.checked_at = time.time()
            self._logged = None
            failed = res.get("failed") or {}
            if failed:
                _log("받지 못한 펫: " + ", ".join(f"{k} ({v})" for k, v in sorted(failed.items())))
            self._set_status(f"펫 {n}마리를 새로 받았어요" if n else UP_TO_DATE)
            pol = out.get("policy")
            if (pol is not None and content_ok and not failed and out.get("notice") is not None
                    and out.get("quests") is not None):
                self.version = pol["version"]       # 다 받았음: 이 번호까지 적용
                self.report_seen()
        elif err[0] == "offline":
            if self._logged != "offline":           # 끊긴 동안 1분마다 같은 줄을 쌓지 않게
                _log(f"오프라인: {err[1]}".rstrip(": "))
                self._logged = "offline"
            self._set_status(OFFLINE)
        else:
            if self._logged != err[1]:              # 같은 실패(이상한 응답 등)도 한 번만
                _log(f"확인 실패: {err[1]}")
                self._logged = err[1]
            self._set_status(FAILED)
        self._again_check()

    def _again_check(self):
        if self._again:
            full = self._again_full
            self._again = self._again_full = False
            QTimer.singleShot(0, self, lambda: self.check(full))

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

    def _touch_pets(self):
        """펫 목록은 그대로이고 그림 파일만 바뀜: 그림 캐시가 다시 읽게 하고 화면에 알림"""
        core_animals.touch()
        sig = getattr(self.ctl, "changed", None)
        if sig is not None:
            sig.emit(frozenset({"animals"}))

    def _set_status(self, text):
        self.last = text
        self.status.emit(text)

    def stop(self):
        self.timer.stop()
        self.due.stop()
        self.seen_timer.stop()
        self.bell.stop()
