"""쌀먹 Qt - 모든 동작의 입구 (Controller). 게임 상태(Game), 창 설정(settings), 저장, 상점 미리보기를 가지고 있습니다.
화면(MainWindow와 별도 창들)은 상태를 바꿀 때 여기 함수만 부르고, 무엇이 바뀌었는지는 changed(kinds) 시그널로 받아 다시 그립니다.
규칙은 core/game.py 의 Game 과 view/ 의 순수 함수가 맡고, 여기서는 순서대로 부르고 저장하고 알리기만 합니다.

바뀜 종류(kinds, frozenset):
- money     자주 바뀌는 숫자와 진행: 코인, 보석, 타자 수, 경험치(레벨), 작물 성장·수확, 바구니(담기·판매·칸 늘리기), 부스트. 키를 칠 때마다 옵니다(초당 약 30번까지)
- crops     작물 구성: 새 작물, 작물 레벨, 자동 수확
- animals   동물: 가진 동물, 켜 둔 동물, 칸 수
- cosmetics 모양: 스킨·글꼴·효과를 사거나 고름, 상점 미리보기
- pet_preview 펫 걷기 미리보기를 켜거나 끔 (펫 탭, 저장할 것 없음. 기본 화면 동물 줄만 다시 맞춤)
- settings  창 설정: 미니, 항상 위, 동물 표시, 배경 애니메이션, 모니터, 자동 업데이트 등
- online    온라인 상태: 로그인, 닉네임·권한, 동기화 상태, 계정 창 진행 (ui/online.py 의 OnlineService 가 알림, 저장할 것 없음)
- all       기록이 통째로 바뀜 (초기화, 불러오기, 서버 기록 받기). 모든 화면을 처음부터 다시 그림

같이 치기 (여러 기기, ui/online.py): 같은 계정의 다른 기기가 주 기기인 동안 이 컴퓨터는 '같이 치는 기기'입니다.
농장을 바꾸는 동작(사기, 수확, 바구니 판매, 뽑기, 동물 칸, 스킨·글꼴 고르기, 보석으로 닉네임 바꾸기, 우편 보상 받기, 초기화, 불러오기)은 guard() 가 막는 이유를 돌려주면
하지 않고 blocked(이유) 시그널만 보냅니다 (OnlineService 가 받아 안내 상자와 [여기를 주 기기로]를 보여 줌).
키 입력·클릭 횟수는 online.count 로 넘겨 주 기기로 보내고, 주 기기는 받은 횟수를 remote_input 으로 반영합니다.
키 입력은 매크로 막기(Game.press, 숫자는 core/balance/macro.py)로 자른 뒤 '센 횟수'만 보냅니다.

매크로 의심(game.suspect)이 켜지거나 풀리면 suspect_changed(bool) 시그널을 보냅니다 (changed 종류가 아님: 저장할 것이 없고,
경고 애니메이션은 바뀌는 순간에만 시작하므로). 키를 누를 때와 tick()(0.1초마다)에서 확인합니다.
기본 화면의 빨간 띠·작물 카드·상단 🔒, 미니 화면의 작은 띠는 ui/main/macro.py 와 각 화면이 그립니다."""
import copy
import math
import os
import time
from collections import deque
from contextlib import contextmanager

from PySide6.QtCore import QObject, QTimer, Qt, Signal

import ssalmeok.storage.save as store
from ssalmeok.core.animals import ANIMAL_BY_ID, ANIMALS
from ssalmeok.core.balance.account import NICK_GEMS
from ssalmeok.core.balance.arcade import MAIL_KEY_BASE
from ssalmeok.core.balance.boosts import CLICK_CAP, LEVEL_BOOSTS, RETIRED_LEVEL_BOOSTS
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.balance.cosmetics import EFFECTS, EFFECT_BY_ID, FONTS, FONT_BY_ID, RENT_DAYS, SKINS, SKIN_BY_ID
from ssalmeok.core.farm import fit_crops, give_animal, mark_dev, new_farm, season_of
from ssalmeok.core.game import Game
from ssalmeok.net.account import clean_nickname
from ssalmeok.platform import autostart
from ssalmeok.storage.save import load, merge_settings, save, write_export
from ssalmeok.ui.theme.consts import PREVIEW_MS
from ssalmeok.view.basket import FULL_NOTE
from ssalmeok.view.cosmetics import PREVIEW_KINDS, can_preview, rent_end_note
from ssalmeok.view.cards import CARD_CLEAR_KEY, LEGACY_KEY, card_clear, clean_card_clear
from ssalmeok.view.effects import active_effects, effect_is_on, store_pick
from ssalmeok.view.hide import crops_can_hide, crops_hidden, topbar_hidden
from ssalmeok.view.level_design import moved_note
from ssalmeok.view.monitors import monitor_setting
from ssalmeok.view import scale
from ssalmeok.view import sound as sound_view
from ssalmeok.view.online import NICK_CHANGED

KINDS = frozenset({"money", "crops", "animals", "cosmetics", "settings", "online", "pet_preview", "all"})
ONLINE = frozenset({"online"})
PET_PREVIEW = frozenset({"pet_preview"})
ALL = frozenset({"all"})
STARTER_ANIMAL = "snail"                    # 기본 동물 달팽이: 서버 펫이라 앱에 없을 수 있어도 id 로 기록에 넣음 (환영 우편과 같은 id)
BUY_KINDS = {"crop": {"money", "crops"}, "level": {"money", "crops"}, "auto": {"money", "crops"},
             "skin": {"money", "cosmetics"}, "font": {"money", "cosmetics"}, "effect": {"money", "cosmetics", "settings"},
             "boost": {"money"}, "basket": {"money"}}
# 켜고 끄는 창 설정 (설정 창 스위치) -> 기본값. 작물 칸 투명도(card_clear)는 스위치가 아니라 슬라이더 (view/cards.py)
SWITCHES = {"topmost": False, "mini": False, "show_strip": True, "walk_normal": True, "walk_mini": True,
            "walk_taskbar": True, "bg_anim": True, "mini_crops": True, "auto_update": True, "dock_popups": False, "magnet_popups": False,
            "hide_crops": False, "hide_topbar": False, "arcade_big": False, "arcade_sound": False}


class Controller(QObject):
    changed = Signal(object)                    # frozenset: 바뀐 종류 (위 docstring)
    blocked = Signal(str)                       # 같이 치기 중이라 농장을 바꾸는 동작을 막음 (막은 이유 글)
    suspect_changed = Signal(bool)              # 매크로 의심이 켜짐(True) / 풀림(False)
    acted = Signal()                            # 사용자가 한 동작을 바로 저장함 (emit 의 save_now: 사기·팔기·우편·설정 등). 온라인 쪽이 곧 올림
    note = Signal(str)                          # 잠깐 보일 짧은 안내 (예: 바구니가 꽉 차 수확하지 못함. 상자는 띄우지 않음)

    def __init__(self, game, settings, parent=None):
        super().__init__(parent)
        self.game = game
        self.settings = settings                # 같은 dict를 끝까지 씀 (작업표시줄 동물·업데이트 쪽도 이 dict를 봄)
        self.pv = dict.fromkeys(PREVIEW_KINDS)  # 상점에서 미리보기 중인 스킨·글꼴·효과 (저장 안 함)
        self.pv_timer = QTimer(self)            # 미리보기를 저절로 끝내는 타이머 (PREVIEW_MS, 이슈 #264)
        self.pv_timer.setSingleShot(True)
        self.pv_timer.setTimerType(Qt.PreciseTimer)
        self.pv_timer.timeout.connect(self.end_preview)
        self.pet_pv = None                      # 펫 탭에서 기본 화면에 걸어 보는 펫 id (최대 1마리, 저장 안 함)
        self.unsaved = False
        self.pos_source = None                  # () -> (설정 키, [x, y]): 저장할 때 같이 적을 창 위치 (MainWindow가 정함)
        self._last_pos = None
        self._pending = set()                   # 키 입력으로 바뀐 것: flush() 때 한 번에 알림
        self._hold = 0
        self._held = set()
        self.online = None                      # 온라인 기능 (ui/online.py 의 OnlineService, start_online 이 만듦)
        self.guard = None                       # () -> 농장을 바꾸지 못하게 막는 이유 글 또는 None (같이 치기 중)
        self._clicks = deque()                  # 최근 1초 안에 센 클릭 시각 (같이 치기로 보낼 클릭도 초당 CLICK_CAP 까지)
        self.suspect = bool(game.suspect)       # 마지막으로 알린 매크로 의심 상태
        self.server_season = None               # 정책 확인이 알려 준 지금 초기화 번호 {id, name, started_at} (모르면 None)
        self.arcade = None                      # 오락실 판 흐름 (ui/arcade.py 의 ArcadeService, start_arcade 가 만듦)
        self.game_log = None                    # 플레이 기록 (ui/game_log.py 의 GameLogService, start_game_log 가 만듦. 없으면 남기지 않음)
        self.quest = None                       # 일일 퀘스트·도전과제 받기 (ui/quest.py 의 QuestService, start_quest 가 만듦)
        self.early_log = []                     # 켤 때 일어나 로그인 전에는 남길 수 없는 일 [(시각, kind, data)] (GameLogService 가 가져감)
        # 이번에 켤 때 앱 밖에서 바뀐 저장 파일을 만남 (storage/save.py 의 last_load_edited, remember_load 가 정함).
        # 로그인해 있으면 켤 때 동기화가 서버 기록을 묻지 않고 받습니다 (ui/online.py). 다만 그 뒤 기록이 바뀌었으면
        # (계속 쳤음, load_hash 와 다름) 평소처럼 판단합니다 (prefers_server). 서버 기록을 쓰거나 맞추거나, 서버가 비어
        # 이 기록을 올리거나, 계정이 바뀌거나, 불러오기·초기화로 기록을 바꾸면 꺼집니다 (drop_prefer_server).
        self.prefer_server = False
        self.edited_in_use = False              # 정상 기록이 없어 바뀐 파일의 기록을 'edited' 표시와 함께 쓰는 중
        self.load_hash = None                   # 켤 때 읽은 기록의 해시 (net.sync.record_hash)
        self.fix_looks()

    @classmethod
    def from_disk(cls, clock=None, parent=None, mono=None):
        """저장 파일을 읽어 만듭니다. (controller, 켤 때 알려 줄 안내 글자)
        clock 은 벽시계(생략하면 time.time). 부스트와 초당 입력·클릭 제한은 단조 시계(mono, 기본 time.monotonic)로 잽니다.
        농장을 읽기 전에 받아 둔 서버 콘텐츠(저장 폴더의 content/)를 먼저 표에 반영합니다 (ui/content_sync.py).
        서버 작물·스킨이 표에 있어야 산 것이 바로 보이기 때문입니다 (표에 없어도 기록에서 지우지는 않음, core/farm.py)."""
        from ssalmeok.net import policy as net_policy
        from ssalmeok.ui import content_sync
        content_sync.apply_cached()             # 실패해도 내장 콘텐츠로 계속 (조용히)
        content_sync.server_now()               # 받아 둔 서버 시각 차이를 먼저 씀 (부스트 끝나는 시각을 읽기 전에)
        total, settings, farm = load()
        # 부스트가 끝나는 시각(농장 'boosts')은 서버 시각 추정값으로 적고 읽음: 기기 시계가 달라도 같은 때 끝나게 (이슈 #179)
        # 퀘스트 하루 경계도 서버 시각 추정값 (컴퓨터 시계가 틀려도 서버의 날짜와 같게. 시계를 넣은 테스트는 그 시계)
        game = Game(farm, clock=clock, mono=mono or time.monotonic, total=total,
                    wall=None if clock else net_policy.server_now, day_clock=None if clock else net_policy.server_now)
        ctl = cls(game, settings, parent)
        ctl.remember_load(store.last_load_edited, store.last_load_used_edited)
        if store.last_load_mark:                # 봉인이 맞지 않아 'dev' 표시를 남김: 다음 자동 저장에서 봉인과 함께 남김 (알림 없음)
            ctl.unsaved = True
        if store.last_load_kind == "reverted":  # 앱 밖에서 바뀐 본 파일을 옮겨 두고 되돌림: 바로 정상 기록으로 다시 저장
            ctl.save_now()                      # (자동 저장 전에 꺼져도 되돌린 기록이 data.json 에 남게)
            ctl.early_log.append((time.time(), "revert", {"why": "edited_reverted", "after": ctl._snap()}))
        elif store.last_load_used_edited:       # 정상 기록이 없어 바뀐 파일의 기록을 'edited' 표시와 함께 씀
            ctl.early_log.append((time.time(), "revert", {"why": "edited_used", "after": ctl._snap()}))
        note = store.last_load_note
        if game.table_moved is not None:        # 레벨디자인 v1 기록을 v2 로 옮김 (이슈 #153): 다음 자동 저장에서 남기고, 회수했으면 한 번 안내
            ctl.unsaved = True
            moved = moved_note(game.table_moved)
            note = "\n".join(t for t in (note, moved) if t)
            game.table_moved = None
        return ctl, note

    def remember_load(self, edited, used_edited=False):
        """켤 때 읽은 저장 파일이 앱 밖에서 바뀌었는지(edited), 그 기록을 그대로 쓰는지(used_edited) 적고 지금 기록의 해시를 기억합니다."""
        from ssalmeok.net.sync import record_hash
        self.prefer_server = bool(edited)
        self.edited_in_use = bool(edited and used_edited)
        self.load_hash = record_hash(self.game.total, self.game.farm) if edited else None

    def prefers_server(self, total, farm):
        """켤 때 동기화가 서버 기록을 묻지 않고 받을지. 바뀐 파일의 기록을 그대로 쓰는 중(edited_in_use)이면 늘
        (그 위에 쌓은 것도 고친 숫자에서 나온 것이므로). 정상 기록으로 되돌렸으면 그 뒤 기록(total, farm)이 그대로일 때만
        (계속 쳤으면 평소대로 판단해 정상 플레이를 말없이 잃지 않게)."""
        if not self.prefer_server:
            return False
        if self.edited_in_use:
            return True
        if self.load_hash is None:
            return False
        from ssalmeok.net.sync import record_hash
        return record_hash(total, farm) == self.load_hash

    def drop_prefer_server(self):
        """서버 기록을 쓰거나 맞췄거나, 기록·계정이 바뀜: 바뀐 저장 파일 때문에 서버 기록을 먼저 받는 일을 그만둡니다."""
        self.prefer_server = False
        self.edited_in_use = False
        self.load_hash = None

    def fix_looks(self):
        """고른 스킨·글꼴이 가진 것도 아니고 표에도 없으면 기본으로. 가진 것이면 표에 없어도(서버 콘텐츠를 아직 못 받음) 그대로 두고
        화면만 기본 모양으로 보입니다 (ui/theme/style.py 가 모르는 스킨·글꼴은 기본으로 그림)."""
        farm = self.game.farm
        if farm["skin"] not in SKIN_BY_ID and farm["skin"] not in farm.get("skins", []) \
                and farm["skin"] not in farm.get("rent", {}).get("skin", {}):     # 기간제 스킨도 기록에 있으면 그대로 (이슈 #159)
            farm["skin"] = SKINS[0]["id"]
        if farm["font"] not in FONT_BY_ID and farm["font"] not in farm.get("fonts", []):
            farm["font"] = FONTS[0]["id"]

    def content_applied(self):
        """서버 콘텐츠(스킨·효과·글꼴·작물 표)가 바뀐 뒤 부릅니다 (ui/content_sync.py, 그림 캐시는 거기서 비움).
        작물 레벨을 바뀐 레벨표 안으로 맞추고, 더는 팔지 않는 것(숨김)의 상점 미리보기를 끄고, 모든 화면을 다시 그리게
        changed({"all"}) 를 보냅니다. 기록이 바뀌었을 때만(작물 레벨) 저장할 것으로 표시합니다."""
        farm = self.game.farm
        if fit_crops(farm):
            self.unsaved = True
        for k in PREVIEW_KINDS:
            if self.pv[k] is not None and not can_preview(farm, k, self.pv[k], self.game.wall()):
                self.pv[k] = None
        self.fix_looks()
        self.changed.emit(ALL)

    # ----- 알리기 -----
    def emit(self, kinds, save_now=False):
        """바뀐 종류를 알립니다 (hold 중이면 모았다가 끝날 때 한 번). save_now면 알린 뒤 저장."""
        kinds = set(kinds)
        self.unsaved = True
        if self._hold:
            self._held |= kinds
        else:
            self.changed.emit(frozenset(kinds))
        if save_now:
            self.save_now()
            self.acted.emit()

    @contextmanager
    def hold(self):
        """이 안에서 일어난 바뀜을 모아 끝날 때 한 번만 알립니다 (예: 뽑은 결과를 창에 적어 둔 뒤 한 번만 다시 그리기)."""
        self._hold += 1
        try:
            yield
        finally:
            self._hold -= 1
            if self._hold == 0 and self._held:
                kinds, self._held = frozenset(self._held), set()
                self.changed.emit(kinds)

    def flush(self):
        """키 입력·클릭으로 모아 둔 바뀜을 알립니다 (MainWindow가 초당 약 30번 부름)."""
        if self._pending:
            kinds, self._pending = frozenset(self._pending), set()
            self.changed.emit(kinds)

    # ----- 읽기 (화면이 씀) -----
    def look_ids(self):
        """지금 화면에 입힐 (스킨, 글꼴): 미리보기 중이면 그것, 아니면 고른 것 (고른 기간제 스킨이 끝났으면 기본 스킨)"""
        farm = self.game.farm
        return self.pv["skin"] or self.game.skin_id(), self.pv["font"] or farm["font"]

    def _effects_args(self):
        """효과 고르기 규칙(view/effects.py)에 넘길 값: 가진 효과는 영구 + 기간 중인 기간제 (이슈 #159)"""
        return EFFECTS, self.game.owned_ids("effect"), self.settings.get("effect_pick"), self.settings.get("effect_on")

    def effect_on(self, eid):
        return effect_is_on(*self._effects_args(), eid)

    def fx_ids(self):
        """지금 화면에 보일 효과 id 목록 (켜 둔 산 효과 + 미리보기)"""
        return active_effects(*self._effects_args(), self.pv["effect"])

    def mini_crops_can_hide(self):
        """미니 작물 칸은 자동 수확이 있을 때만 끌 수 있음"""
        return bool(self.game.farm.get("auto"))

    def mini_crops_shown(self):
        return not (self.mini_crops_can_hide() and not self.settings.get("mini_crops", True))

    def crops_hidden(self):
        """기본 화면 작물 칸을 숨기는 중인지 (자동 수확이 있을 때만, view/hide.py)"""
        return crops_hidden(self.settings, self.game.farm)

    def topbar_hidden(self):
        """기본 화면 상단 바를 숨기는 중인지 (view/hide.py)"""
        return topbar_hidden(self.settings)

    def switch(self, key):
        return bool(self.settings.get(key, SWITCHES[key]))

    # ----- 같이 치기 (여러 기기) -----
    def _blocked(self):
        """농장을 바꾸는 동작 앞에서: 막혀 있으면 blocked 를 알리고 True"""
        reason = self.guard() if self.guard is not None else None
        if reason:
            self.blocked.emit(reason)
            return True
        return False

    def blocked_now(self):
        """농장을 바꾸는 동작을 창·서비스가 직접 할 때 먼저 부름: 막혀 있으면(같이 치는 기기) blocked 를 알리고 True
        (OnlineService 가 [여기를 주 기기로] 상자를 띄움). 예: 우편함 [받기] (ui/arcade.py 의 ArcadeService.claim)"""
        return self._blocked()

    def _helping(self):
        return self.online is not None and bool(getattr(self.online, "helping", False))

    def _count(self, presses=0, clicks=0):
        if self.online is not None:
            self.online.count(presses, clicks)

    def _click_counted(self):
        """이 클릭을 셀지 (Game.click 과 같은 규칙: 1초에 CLICK_CAP 번까지)"""
        now = self.game.mono()
        cc = self._clicks
        while cc and now - cc[0] > 1:
            cc.popleft()
        if len(cc) >= CLICK_CAP:
            return False
        cc.append(now)
        return True

    def remote_input(self, presses, clicks, gems=0):
        """주 기기: 같이 치는 기기에서 온 횟수·보석을 반영합니다 (Game.remote_input). 화면은 키 입력처럼 flush() 에서 모아서."""
        res = self.game.remote_input(presses, clicks, gems)
        if res["presses"] or res["clicks"] or res["gems"]:      # 클릭은 보석이 없어도 평생 클릭에 들어감
            self.unsaved = True
            self._pending.add("money")
            self.check_expired()
        return res

    def apply_mirror(self, total, farm, pending=0):
        """같이 치는 기기: 서버 기록(공유 농장)으로 화면을 맞춥니다. 저장하고, 바뀐 종류만 알립니다.
        pending: 이 컴퓨터에서 쳤지만 아직 서버 기록에 들어가지 않은 키 입력 수 (화면에만 더해 보여 줌, 올리지 않음).
        이 컴퓨터의 초당 횟수·최고 기록은 그대로 둡니다 (20초마다 0 으로 돌아가지 않게)."""
        self.drop_prefer_server()
        g = self.game
        old = g.farm
        best, cps, recent, last = g.best, g.cur_cps, list(g.recent), g.last_press
        g.replace(int(total), farm)
        g.table_moved = None                    # 같이 치는 기기는 레벨디자인 옮기기를 안내하지 않음 (주 기기가 옮겨 올림)
        g.best, g.cur_cps, g.last_press = best, cps, last
        g.recent.extend(recent)
        if pending > 0:
            g.remote_input(pending, 0)
        self.fix_looks()
        self.emit(_mirror_kinds(old, g.farm), save_now=True)

    # ----- 키 입력 / 클릭 / 시간 -----
    def press(self, n, times=None):
        """키를 새로 n번 눌렀을 때 (KeyPoller). times: 키마다 누른 시각 (Mac 처럼 모아서 넘길 때, Game.press 참고).
        화면 갱신은 flush()에서 모아서. 매크로 막기로 자른 '센 횟수'만 기록에 들어가고,
        로그인해 동기화 중이면 그 센 횟수를 온라인 쪽에도 셉니다 (같이 치기로 보내거나, 주 기기를 넘길 때 보낼 몫)."""
        counted = self.game.press(n, times=times)
        if counted:
            self.unsaved = True
            self._pending.add("money")
            self._count(counted, 0)
        self.sync_suspect()
        self.check_expired()

    def click(self):
        """마우스 클릭 1번. 같이 치는 중이면 보석은 주 기기가 정하므로 여기서는 세기만 합니다."""
        counted = self._click_counted()
        if counted:
            self._count(0, 1)
        if self._helping():
            return
        before = self.game.clicks
        self.game.click()                       # 클릭 보석
        if self.game.clicks != before:          # 센 클릭: 평생 클릭(과 보석)이 바뀜
            self.unsaved = True
            self._pending.add("money")

    def tick(self):
        """0.1초마다: 초당 입력 수 계산, 매크로 의심이 풀렸는지, 끝난 부스트 확인"""
        self.game.update_cps()
        self.game.check_suspect()
        self.sync_suspect()
        self.check_expired()

    def sync_suspect(self):
        """매크로 의심 상태가 마지막으로 알린 것과 다르면 suspect_changed 로 알립니다."""
        on = bool(self.game.suspect)
        if on != self.suspect:
            self.suspect = on
            self.suspect_changed.emit(on)

    def check_expired(self):
        """시간이 다 돼 끝난 부스트가 있으면 알립니다 (상점·뽑기 창의 '사용 중' 표시).
        끝난 부스트는 농장 'boosts' 칸에서도 빠지므로 저장할 것으로 표시합니다. 기간제 스킨·효과도 같이 봅니다 (check_rent)."""
        self.game.boost_active()                # 시간이 다 됐으면 여기서 끝나고 expired 에 적힘
        self.game.lboost_active()
        if self.game.pop_expired():
            self.unsaved = True
            self._pending.add("money")
            self.flush()
        self.check_rent()

    def check_rent(self):
        """이 앱이 켜 있는 동안 끝난 기간제 스킨·효과 (이슈 #159, Game.pop_ended_rent): 칸에서 빠지고 고른 스킨은 기본으로 돌아갔으니
        켜 둔 효과면 끄고, 말풍선(note) 한 번과 cosmetics 바뀜을 알리고 저장합니다. 끝난 것이 있었으면 True."""
        ended = self.game.pop_ended_rent()
        if not ended:
            return False
        names = []
        for kind, iid in ended:
            if kind == "effect":
                self._store_effect(iid, False)
                if self.pv["effect"] == iid:
                    self.pv["effect"] = None
            table = SKIN_BY_ID if kind == "skin" else EFFECT_BY_ID
            names.append(table[iid]["name"] if iid in table else iid)
        self.emit({"cosmetics", "settings"}, save_now=True)
        self.note.emit(rent_end_note(names))
        return True

    # ----- 플레이 기록 (ui/game_log.py: 로그인했을 때만 서버에 남김, 게임은 막지 않음) -----
    def _log(self, kind, data):
        """중요한 일을 플레이 기록에 남김 (net.game_log.KINDS). 서비스가 없거나 로그인하지 않았으면 아무 일도 없음"""
        if self.game_log is not None:
            self.game_log.record(kind, data)

    def _snap(self):
        """기록이 통째로 바뀔 때 앞뒤를 견줄 요약: 레벨, 총 입력, 보석, 코인, 가진 동물 종류·마릿수, 바구니에 담긴 수, 초기화 번호"""
        g = self.game
        pets = [v for v in g.farm["animals"].values() if isinstance(v, int) and v > 0]
        return {"lv": level_of(g.exp), "total": g.total, "gems": g.gems, "coins": g.farm["coins"], "animals": len(pets),
                "pets": sum(pets), "basket": g.basket_used(), "season": season_of(g.farm)}

    def _log_spend(self, item, id, coins0, gems0, **extra):
        """산 것(구매·부스트·동물 칸·닉네임 바꾸기)을 남김: 값은 줄어든 재화, 앞뒤 코인·보석도.
        extra: 더 적을 칸 (스킨·효과는 term 'rent'(기간제, days·until 같이) / 'perm'(영구), 이슈 #159)"""
        g = self.game
        dg, dc = gems0 - g.gems, coins0 - g.farm["coins"]
        self._log("buy", {"item": item, "id": id, "price": dg or dc, "cur": "gem" if dg else "coin",
                          "gems": [gems0, g.gems], "coins": [coins0, g.farm["coins"]], **extra})

    def harvest(self, name):
        """다 자란 작물을 바구니에 담습니다. 담았으면 True, 바구니가 꽉 찼으면 'full'(짧은 안내 note 를 보냄, 상자 없음),
        수확할 게 없거나 막혔으면 None."""
        if self._blocked():
            return None
        res = self.game.harvest(name)
        if res is None:
            return None
        if res == "full":
            self.note.emit(FULL_NOTE)
            return "full"
        self.emit({"money"})
        return True

    def sell(self, name):
        """바구니의 작물 name 을 한꺼번에 팝니다 (같이 치는 기기는 막힘). 받은 코인, 팔 게 없거나 막혔으면 None."""
        if self._blocked():
            return None
        coins = self._sell_one(name)
        if coins is None:
            return None
        self.emit({"money"}, save_now=True)
        return coins

    def sell_all(self):
        """바구니에 담긴 작물을 모두 팝니다 (바구니 창의 [판매], 이슈 #166. 같이 치는 기기는 막힘).
        작물마다 Game.sell 을 차례로 부르고 플레이 기록도 작물마다 한 줄, 저장·알림은 한 번. 받은 코인 합, 팔 게 없거나 막혔으면 None."""
        if self._blocked():
            return None
        names = list(self.game.farm["basket"]["crops"])
        if not names:
            return None
        total = sum(self._sell_one(name, quest=i == 0) or 0 for i, name in enumerate(names))   # 일일 퀘스트 '판매'는 한 번
        self.emit({"money"}, save_now=True)
        return total

    def toggle_field(self, name):
        """바구니 창의 체크 칸: 밭에 작물을 넣거나 뺍니다 (Game.toggle_field, 이슈 #217. 같이 치는 기기는 막힘).
        바뀌면 바로 저장하고 작물 칸·가격(1,000타당 코인이 밭으로 정해짐)을 다시 그립니다. Game 의 결과('on'/'off'/'full'/'last'/None),
        막혔으면 None."""
        if self._blocked():
            return None
        res = self.game.toggle_field(name)
        if res in ("on", "off"):
            self.emit({"money", "crops"}, save_now=True)
        return res

    def _sell_one(self, name, quest=True):
        """작물 하나를 팔고 플레이 기록(sell: 판 수, 받은 코인, 앞뒤 코인)을 남깁니다. 저장·알림은 부른 쪽이 합니다.
        quest: 일일 퀘스트 '판매'를 셀지 (Game.sell)."""
        e = self.game.farm["basket"]["crops"].get(name)
        count, coins0 = sum(e["n"].values()) if e else 0, self.game.farm["coins"]
        coins = self.game.sell(name, quest=quest)
        if coins is None:
            return None
        self._log("sell", {"crop": name, "count": count, "coins": coins, "bal": [coins0, self.game.farm["coins"]]})
        return coins

    # ----- 상점 (코인) -----
    def buy(self, act, arg=None):
        """상점에서 코인으로 사기. 스킨·글꼴은 사면 바로 적용, 효과는 바로 켜짐 (미리보기도 끝)."""
        if self._blocked():
            return False
        coins0, gems0 = self.game.farm["coins"], self.game.gems
        ok = self.game.buy(act, arg)
        self.check_expired()
        if not ok:
            return False
        g = self.game
        if act == "skin":
            g.select_skin(arg)
            self.pv["skin"] = None
        elif act == "font":
            g.select_font(arg)
            self.pv["font"] = None
        elif act == "effect":
            self._store_effect(arg, True)
            if self.pv["effect"] == arg:
                self.pv["effect"] = None
        self.emit(BUY_KINDS.get(act, {"money"}), save_now=True)
        self._log_spend(act, arg, coins0, gems0, **({"term": "perm"} if act in ("skin", "effect") else {}))
        return True

    def rent(self, kind, iid):
        """스킨·효과를 기간제로 사기 (이슈 #159, Game.rent): 기간 중이면 남은 기간에 더함. 스킨은 바로 입히고 효과는 바로 켬
        (미리보기도 끝). 같이 치는 기기는 buy 와 같이 막힘. 샀으면 True."""
        if kind not in ("skin", "effect") or self._blocked():
            return False
        coins0, gems0 = self.game.farm["coins"], self.game.gems
        ok = self.game.rent(kind, iid)
        self.check_expired()
        if not ok:
            return False
        if kind == "skin":
            self.game.select_skin(iid)
        else:
            self._store_effect(iid, True)
        if self.pv[kind] == iid or kind == "skin":
            self.pv[kind] = None
        self.emit(BUY_KINDS[kind], save_now=True)
        self._log_spend(kind, iid, coins0, gems0, term="rent", days=RENT_DAYS,
                        until=self.game.farm["rent"][kind].get(iid))
        return True

    def preview(self, act, arg):
        """안 산 스킨·글꼴·효과를 잠깐 입혀 봅니다. 저장하지 않고, 상점을 닫거나 PREVIEW_MS(15초)가 지나면 원래대로 돌아옵니다.
        다른 것을 미리보기하면 시간을 처음부터 다시 셉니다 (같이 보던 것도 그때 함께 끝남)."""
        if not can_preview(self.game.farm, act, arg, self.game.wall()) or self.pv[act] == arg:
            return
        self.pv[act] = arg
        self.pv_timer.start(PREVIEW_MS)
        self.changed.emit(frozenset({"cosmetics"}))

    def preview_left(self):
        """미리보기가 끝날 때까지 남은 초 (올림. 미리보기 중이 아니면 0)"""
        return math.ceil(max(0, self.pv_timer.remainingTime()) / 1000) if any(self.pv.values()) else 0

    def end_preview(self):
        self.pv_timer.stop()
        if not any(self.pv.values()):
            return
        self.pv = dict.fromkeys(PREVIEW_KINDS)
        self.changed.emit(frozenset({"cosmetics"}))

    def preview_pet(self, aid):
        """펫 하나를 기본 화면 동물 줄에 걸어 보게 합니다 (가진 동물과 별개, 한 번에 1마리, 저장하지 않고 농장도 안 건드림).
        aid 가 None 이거나 이 컴퓨터 동물 목록에 없으면 끕니다. 켜져 있으면 True. 이미 그 펫이면 다시 알리지 않습니다."""
        if aid is not None and aid not in ANIMAL_BY_ID:
            aid = None
        if aid != self.pet_pv:
            self.pet_pv = aid
            self.changed.emit(PET_PREVIEW)
        return aid is not None

    def end_pet_preview(self):
        """펫 걷기 미리보기를 끕니다 (창을 닫거나 로그아웃·권한이 빠졌을 때)"""
        self.preview_pet(None)

    def set_skin(self, skin_id):
        """산 스킨을 적용합니다 (미리보기 중이었으면 그것도 끝)."""
        if self._blocked():
            return
        self._select("skin", self.game.select_skin(skin_id))

    def set_font(self, font_id):
        """산 글꼴을 적용합니다 (미리보기 중이었으면 그것도 끝)."""
        if self._blocked():
            return
        self._select("font", self.game.select_font(font_id))

    def _select(self, kind, changed):
        if changed is None:
            return
        was_preview = self.pv[kind] is not None
        self.pv[kind] = None
        if changed or was_preview:
            self.emit({"cosmetics"}, save_now=True)

    def _store_effect(self, eid, on):
        self.settings["effect_pick"] = store_pick(*self._effects_args(), eid, on)
        self.settings.pop("effect_on", None)          # 예전 방식(효과별 켜짐)은 더 안 씀

    def set_effect_on(self, eid, on):
        """산 효과를 켜거나 끕니다 (켜면 같은 묶음의 다른 효과는 꺼짐)."""
        if eid not in {e["id"] for e in EFFECTS}:
            return
        self._store_effect(eid, bool(on))
        self.emit({"cosmetics", "settings"}, save_now=True)

    # ----- 상점 (보석) -----
    def buy_slot(self, walk=False):
        if self._blocked():
            return False
        coins0, gems0 = self.game.farm["coins"], self.game.gems
        ok = self.game.buy_walk_slot() if walk else self.game.buy_slot()
        if ok:
            self.emit({"money", "animals"}, save_now=True)
            self._log_spend("walk_slot" if walk else "slot", "", coins0, gems0)
        return ok

    def pull(self):
        """뽑기 1회. 결과(Game.do_pull) 또는 보석이 모자라면(같이 치기 중이면) None"""
        if self._blocked():
            return None
        res = self.game.do_pull()
        if res is not None:
            self.emit({"money", "animals"}, save_now=True)
            self._log_pulls([res])
        return res

    def pull_many(self, n):
        """뽑기 n회를 한 번에 (Game.do_pulls): 결과 목록, 보석이 모자라면(같이 치기 중이면) None.
        한 동작이므로 저장과 알림도 한 번입니다."""
        if self._blocked():
            return None
        res = self.game.do_pulls(n)
        if res is not None:
            self.emit({"money", "animals"}, save_now=True)
            self._log_pulls(res)
        return res

    def _log_pulls(self, results):
        """뽑은 결과를 플레이 기록(gacha)에 남김 (로그인해서 주 기기로 뽑았을 때만, 못 보내면 파일에 모아 둠. 게임은 막지 않음)"""
        if self.game_log is not None:
            self.game_log.record_gacha(results)

    def exchange_dups(self):
        """중복 동물을 보석으로 바꿉니다. 받은 보석 수(없으면 0)"""
        if self._blocked():
            return 0
        before = self.game.gems
        pets0 = sum(v for v in self.game.farm["animals"].values() if isinstance(v, int) and v > 0)
        dup = self.game.exchange_dups()
        if not dup:
            return 0
        self.emit({"money", "animals"}, save_now=True)
        pets1 = sum(v for v in self.game.farm["animals"].values() if isinstance(v, int) and v > 0)
        self._log("exchange", {"dups": dup, "gems": self.game.gems - before, "gems_bal": [before, self.game.gems],
                               "pets": [pets0, pets1]})
        return self.game.gems - before

    # ----- 계정 (보석) -----
    def change_nickname(self, nickname, done=None):
        """이미 정한 닉네임을 바꿉니다 (보석 NICK_GEMS 개, 처음 정하기는 OnlineService.create_profile 로 무료).
        순서: 같이 치기 중이면 막음(blocked) → 보석이 모자라면 보내지 않음 → 서버에서 바꿈 → 서버가 바꿨을 때만 보석을 빼고
        저장·알림(money). 실패하면 아무것도 빼지 않고 done(오류 글)을 부릅니다. 보석은 이 컴퓨터 기록에 있어 서버는 보석을
        보지 않습니다 (알고 있는 빈틈). 돌려주는 값: 'blocked' / 'offline'(로그인·프로필 없음) / 'gems' / 'same' / 'sent'.
        'sent' 일 때만 나중에 done(오류 글 또는 '')이 불립니다."""
        if self._blocked():
            return "blocked"
        svc = self.online
        if svc is None or not svc.logged_in or svc.profile is None:
            return "offline"
        if self.game.gems < NICK_GEMS:
            return "gems"
        if clean_nickname(nickname) == clean_nickname(svc.nickname):
            return "same"

        def after(err):
            if not err:
                coins0, gems0 = self.game.farm["coins"], self.game.gems
                self.game.pay_gems(NICK_GEMS)       # 그사이 보석을 썼으면 가진 만큼만 (0 아래로 내리지 않음)
                self.emit({"money"}, save_now=True)
                self._log_spend("nickname", "", coins0, gems0)
            if done is not None:
                done(err)
        svc.set_nickname(nickname, after, notice=NICK_CHANGED)
        return "sent"

    def toggle_animal(self, walk, aid):
        """도감 칸을 눌렀을 때. Game.toggle_animal 결과: 'on' / 'off' / 'full' / None(가지지 않은 동물) / 'blocked'(같이 치기 중)"""
        if self._blocked():
            return "blocked"
        res = self.game.toggle_animal(walk, aid)
        if res in ("on", "off"):
            self.emit({"animals"}, save_now=True)
        return res

    # ----- 창 설정 -----
    def set_switch(self, key, on):
        """켜고 끄는 창 설정 하나를 바꾸고 저장합니다 (미니, 항상 위, 동물 표시 등)."""
        if key == "mini_crops" and not self.mini_crops_can_hide():
            return
        if key == "hide_crops" and not crops_can_hide(self.game.farm):
            return
        self.settings[key] = bool(on)
        self.emit({"settings"}, save_now=True)

    def set_sound_volume(self, key, value):
        """오락실 효과음·배경음악 크기(%)를 바꾸고 저장합니다 (view/sound.py, 이슈 #299). 같은 값이면 아무것도 안 함."""
        if key not in sound_view.VOLUME_KEYS:
            return
        value = sound_view.clean_volume(value)
        if self.settings.get(key) == value:
            return
        self.settings[key] = value
        self.emit({"settings"}, save_now=True)

    def card_clear(self):
        """기본 화면 작물 칸 투명도 % (0 = 불투명)"""
        return card_clear(self.settings)

    def set_card_clear(self, value):
        """작물 칸 투명도를 바꾸고 저장합니다. 예전 스위치(card_translucent)는 지움. 같은 값이면 아무것도 안 함."""
        value = clean_card_clear(value)
        if value == self.card_clear() and CARD_CLEAR_KEY in self.settings:
            return
        self.settings[CARD_CLEAR_KEY] = value
        self.settings.pop(LEGACY_KEY, None)
        self.emit({"settings"}, save_now=True)

    def set_walk_monitor(self, dev, mons):
        """작업표시줄 동물이 걸을 모니터 (주 모니터는 빈 글자로 저장)"""
        self.settings["walk_monitor"] = monitor_setting(dev, mons)
        self.emit({"settings"}, save_now=True)

    def ui_scale(self):
        """저장한 화면 크기 % (view/scale.py). 다시 켜야 적용됨"""
        return scale.ui_scale(self.settings)

    def set_ui_scale(self, value):
        """화면 크기를 바꾸고 저장합니다 (다음에 켤 때 적용). 같은 값이면 아무것도 안 함."""
        value = scale.clean_scale(value)
        if value == self.ui_scale() and scale.UI_SCALE_KEY in self.settings:
            return
        self.settings[scale.UI_SCALE_KEY] = value
        self.emit({"settings"}, save_now=True)

    def scale_needs_restart(self):
        """저장한 화면 크기가 지금 실행과 달라 다시 켜야 하면 True"""
        return scale.needs_restart(self.settings, os.environ)

    def mark_scale_hint(self):
        """큰 모니터 안내를 보였다고 적고 저장합니다 (다시 보이지 않게)"""
        self.settings[scale.HINT_KEY] = True
        self.emit({"settings"}, save_now=True)

    # ----- 윈도우 시작 시 자동 실행 (저장한 설정이 아니라 레지스트리 값, platform/autostart.py) -----
    def autostart_state(self):
        """autostart.ON / OFF / OTHER(다른 위치의 쌀먹) / UNSUPPORTED(py 실행)"""
        return autostart.state()

    def set_autostart(self, on):
        """자동 실행을 켜고 끕니다. 저장 파일은 바꾸지 않고 설정 창만 다시 그리게 알립니다. 실패하면 이유 글, 성공하면 None."""
        err = autostart.set_enabled(on)
        self.changed.emit(frozenset({"settings"}))
        return err

    # ----- 기록: 초기화 / 불러오기 / 내보내기 -----
    def _replace(self, total, farm, why=None):
        """기록을 통째로 바꿉니다 (초기화·불러오기·서버 기록 받기·전체 초기화가 같이 씀). why 는 플레이 기록의 종류
        (reset / import / sync / season): 주면 바뀌기 전후 요약과 줄거나 사라진 동물·새로 생긴 동물을 남깁니다."""
        before = (self._snap(), dict(self.game.farm["animals"])) if why and self.game_log is not None else None
        self.game.replace(total, farm)
        moved, self.game.table_moved = moved_note(self.game.table_moved), None   # 레벨디자인 v1 기록을 받았으면 v2 로 옮김 (이슈 #153)
        self.fix_looks()
        self.pv = dict.fromkeys(PREVIEW_KINDS)
        self._pending.clear()
        self.emit(ALL, save_now=True)
        if moved:
            self.note.emit(moved)
        if before is not None:
            old = before[1]
            now = self.game.farm["animals"]
            lost = sorted(k for k, v in old.items() if isinstance(v, int) and v > 0 and now.get(k, 0) < v)
            new = sorted(k for k, v in now.items() if isinstance(v, int) and v > 0 and old.get(k, 0) < v)
            self._log(why, {"before": before[0], "after": self._snap(), "pets_lost": lost[:30], "pets_new": new[:30]})

    def reset(self):
        """기록 초기화. 타자 수, 코인, 작물, 스킨 등을 처음으로. 항상 위, 창 위치 같은 창 설정은 그대로."""
        if self._blocked():
            return False
        self.settings.pop("mini_crops", None)        # 자동 수확이 없어지므로 미니 작물 칸은 다시 보임 (기본값)
        self.settings.pop("hide_crops", None)        # 기본 화면 작물 칸도
        farm = new_farm()
        farm["season"] = season_of(self.game.farm)   # 초기화 번호는 그대로 (지난 번호로 돌아가 서버에서 다시 초기화되지 않게)
        give_animal(farm, STARTER_ANIMAL)            # 기본 동물 달팽이는 환영 우편으로만 받아 초기화하면 사라졌음 (이슈 #213)
        self.drop_prefer_server()                    # 바뀐 저장 파일의 기록은 더 쓰지 않음
        self._replace(0, farm, "reset")
        return True

    def import_data(self, total, imported, farm):
        """확인을 마친 기록으로 바꿉니다 (read_import 결과). 창 위치, 항상 위, 미니, 모니터 설정은 지금 값을 유지합니다.
        같이 치기 중이면 바꾸지 않고 False."""
        if self._blocked():
            return False
        new_settings = merge_settings(self.settings, imported)
        self.settings.clear()                        # 같은 dict를 그대로 써야 걷는 동물·업데이트 쪽도 새 값을 봅니다
        self.settings.update(new_settings)
        self.drop_prefer_server()                    # 봉인을 확인한 파일로 바꿈: 바뀐 저장 파일의 기록은 더 쓰지 않음
        self._replace(total, farm, "import")
        return True

    def export_data(self, path):
        """지금 기록을 파일로 내보냅니다. 성공하면 None, 실패하면 이유 글."""
        self.save_now()
        return write_export(path, self.game.total, self.settings, self.game.farm)

    # ----- 온라인 (계정, 기록 동기화) -----
    def start_online(self, save_dir=None, **kw):
        """온라인 기능을 만듭니다 (아직 켜지는 않음: online.start()). save_dir 을 주지 않으면 저장 폴더.
        kw 는 OnlineService 에 그대로 (테스트에서 가짜 서버·저장소를 넣음)."""
        from ssalmeok.ui.online import OnlineService
        if self.online is None:
            self.online = OnlineService(self, save_dir or store.SAVE_DIR, **kw)
        return self.online

    def online_changed(self):
        """온라인 상태가 바뀌었다고 알립니다 (저장할 것은 없음)."""
        if self._hold:
            self._held |= ONLINE
        else:
            self.changed.emit(ONLINE)

    def snapshot(self):
        """서버에 올리거나 비교할 지금 기록 (total, farm 복사본). 저장 파일에 쓰는 것과 같은 값이고, 창 설정은 넣지 않습니다."""
        return self.game.total, copy.deepcopy(self.game.farm)

    def apply_synced(self, total, farm):
        """서버에서 받은 기록으로 바꿉니다. 불러오기와 같은 길(Game.replace, 저장, changed 'all')이고, 창 설정은 그대로 둡니다."""
        self.drop_prefer_server()
        self._replace(int(total), farm, "sync")

    def apply_season(self, total, farm):
        """관리자 전체 초기화로 만든 새 농장(core.farm.season_reset)으로 바꿉니다. apply_synced 와 같은 길이고,
        자동 수확이 없어지므로 미니 작물 칸 설정은 기본(보임)으로 돌립니다 (초기화 reset 과 같음)."""
        if not farm.get("auto"):
            self.settings.pop("mini_crops", None)
            self.settings.pop("hide_crops", None)
        self._replace(int(total), farm, "season")

    def set_farm_season(self, season):
        """농장의 초기화 번호만 바꿉니다 (기록은 그대로: 새 계정 첫 올리기, 새로 시작한 기록). 다음 자동 저장에서 저장"""
        if self.game.farm.get("season") != season:
            self.game.farm["season"] = season
            self.unsaved = True

    # ----- 서버 배율·초기화 번호 (ui/pet_sync.py 가 켤 때 받아 둔 값과 정책이 바뀔 때 받은 값을 넣음) -----
    def set_rates(self, rates):
        """서버 배율을 게임에 넣습니다 (core/balance/rates.py). 바뀌었으면 화면을 고치게 알리고 True (저장할 것은 없음)."""
        if not self.game.set_rates(rates):
            return False
        if self._hold:
            self._held.add("money")
        else:
            self.changed.emit(frozenset({"money"}))
        return True

    def set_server_season(self, season):
        """지금 초기화 번호 {id, name, started_at} 를 알게 됨. 번호가 바뀌었으면 온라인 쪽에 알려 기록을 새 농장으로 맞추게 합니다."""
        old = (self.server_season or {}).get("id")
        self.server_season = season
        sid = (season or {}).get("id")
        if sid and sid != old and self.online is not None:
            self.online.season_seen(sid)

    # ----- 오락실 (ui/arcade.py 의 ArcadeService 가 부름) -----
    def start_arcade(self):
        """오락실 판 흐름(ctl.arcade)을 만들고, 켠 지 ARCADE_FIRST_MS(10초) 뒤와 그 뒤 MAIL_CHECK_MS(1분)마다
        우편함을 확인합니다(설정은 30분마다). 두 번 불러도 하나."""
        if self.arcade is None:
            from ssalmeok.ui import arcade
            self.arcade = arcade.ArcadeService(self)
            self.arcade.start_checks()
        return self.arcade

    def start_game_log(self, save_dir=None):
        """플레이 기록(ctl.game_log)을 만들고, 켠 지 1분 뒤와 5분마다 못 보낸 줄을 보냅니다. 두 번 불러도 하나.
        save_dir 을 주지 않으면 온라인과 같은 저장 폴더 (game_log.json)"""
        if self.game_log is None:
            from ssalmeok.ui import game_log
            self.game_log = game_log.GameLogService(self, save_dir)
            self.game_log.start_checks()
        return self.game_log

    def start_quest(self, save_dir=None):
        """일일 퀘스트·도전과제(ctl.quest)를 만듭니다. 받아 둔 설정(quests.json, 없으면 앱 기본값)으로 시작하고, 로그인이 바뀌면
        받은 기록을 서버에서 읽습니다. 두 번 불러도 하나. save_dir 을 주지 않으면 온라인과 같은 저장 폴더"""
        if self.quest is None:
            from ssalmeok.ui import quest
            self.quest = quest.QuestService(self, save_dir)
        return self.quest

    def quest_bonus(self, grant_id, gems, detail=None, items=()):
        """퀘스트 보상(grant: 서버가 정한 보석 수와 물건 items, 이슈 #224)을 한 번만 더함: 농장 arcade.claimed 에 QUEST_KEY_BASE + grant
        번호를 적고 (Game.mail_bonus, 우편과 같은 칸·같은 물건 규칙 Game.grant) 알리고 바로 저장. (더했는지, 저장했는지).
        이미 넣은 번호면 (False, 저장했는지 그대로)"""
        from ssalmeok.net.quest import key_of
        gems0 = self.game.gems
        res = self.game.mail_bonus(key_of(grant_id), gems, 0, items or ())
        if res is None:
            return False, not self.unsaved
        self.emit({"money"} | {self.GRANT_KINDS[r["kind"]] for r in res if r["got"] and r["kind"] in self.GRANT_KINDS},
                  save_now=True)
        data = {"grant": grant_id, "gems": gems, "gems_bal": [gems0, self.game.gems]}
        if res:                                     # 물건마다 실제로 넣은 수와 못 넣은 까닭 (운영 우편 기록과 같은 모양)
            data["items"] = [{"kind": r["kind"], "id": r["id"], "n": r["n"], "got": r["got"], "why": r["why"]} for r in res]
        detail = detail if isinstance(detail, dict) else {}
        if detail.get("daily"):
            data["daily"] = list(detail["daily"])
        if detail.get("ach"):
            data["ach"] = dict(detail["ach"])
        self._log("quest", data)
        return True, not self.unsaved

    def arcade_bonus(self, reward_id, gems, coins=0):
        """우편 보상(오락실 주간 1~3등 보석, 운영 우편의 보석·코인)을 한 번만 더합니다(Game.arcade_bonus).
        더했으면 알리고 바로 저장하고 True, 이미 받은 번호면 False."""
        return self.mail_bonus(reward_id, gems, coins) is not None

    # 우편 물건 종류 -> 바뀌는 화면 종류
    GRANT_KINDS = {"animal": "animals", "slot": "animals", "walk_slot": "animals", "skin": "cosmetics",
                   "effect": "cosmetics", "font": "cosmetics", "frame": "cosmetics", "crop": "crops", "level": "crops", "auto": "crops"}

    def mail_bonus(self, reward_id, gems, coins=0, items=()):
        """우편 보상(보석·코인·물건)을 한 번만 더함 (Game.mail_bonus). 더했으면 알리고 바로 저장하고 물건 결과 목록,
        이미 받은 번호면 None."""
        coins0, gems0 = self.game.farm["coins"], self.game.gems
        res = self.game.mail_bonus(reward_id, gems, coins, items)
        if res is not None:
            kinds = {"money"} | {self.GRANT_KINDS[r["kind"]] for r in res if r["got"] and r["kind"] in self.GRANT_KINDS}
            self.emit(kinds, save_now=True)
            data = {"gems": gems, "coins": coins, "gems_bal": [gems0, self.game.gems], "coins_bal": [coins0, self.game.farm["coins"]]}
            if reward_id >= MAIL_KEY_BASE:          # 운영 우편: 물건마다 실제로 넣은 수와 못 넣은 까닭 (이미 가짐·최대 등)
                data.update(id=reward_id - MAIL_KEY_BASE, items=[{"kind": r["kind"], "id": r["id"], "n": r["n"], "got": r["got"],
                                                                  "why": r["why"]} for r in res])
                self._log("mail", data)
            else:                                   # 오락실 주간 1~3등 보상 (번호는 우편 번호)
                data.update(id=reward_id)
                self._log("arcade", data)
        return res

    # ----- 업데이트로 다시 켤 때 부스트 넘기기 (C4) -----
    def write_carry(self):
        """다시 켜기 직전에 진행 중인 부스트의 남은 시간을 carry.json 에 씁니다 (없으면 안 씀). 썼으면 True.
        실패해도 업데이트는 계속합니다 (부스트만 못 이어짐)."""
        return store.write_carry(self.game.carry_state(), os.getpid())

    def restore_carry(self, prev_pid):
        """--after-update <이전 pid> 로 켜졌을 때: 이전 프로그램이 넘긴 부스트를 이어서 켜고 파일을 지웁니다.
        pid 가 다르거나 오래됐거나 깨진 파일은 버립니다. 이은 부스트 종류 목록."""
        got = store.take_carry(prev_pid)
        done = self.game.restore_carry(*got) if got else []
        if done:
            self.changed.emit(frozenset({"money"}))
        return done

    def discard_carry(self):
        """업데이트가 아닌 보통 시작: 남아 있던 carry.json 은 쓸 수 없으니 지웁니다."""
        store.discard_carry()

    # ----- 디버그 모드 전용 (ui/debug 의 디버그 창만 부름. 보통 실행에서는 아무도 부르지 않음) -----
    # 숫자를 바꾸는 기능(debug_add, debug_grow_all, debug_boost, debug_grant_animals)은 농장에 'debug' 표시를 남깁니다
    # (core/farm.py 의 mark_dev, 서버가 전체 순위에서 뺌). 매크로 경고 보기·동물 목록 다시 읽기는 기록을 바꾸지 않아 남기지 않습니다.
    def _mark_debug(self, act="", **info):
        """디버그 조작 표시를 남기고, 어떤 조작이었는지 플레이 기록(debug)에 남깁니다 (바뀌기 전 요약과 함께)"""
        mark_dev(self.game.farm, "debug")
        if act:
            self._log("debug", dict(info, act=act, before=self._snap()))

    def debug_add(self, coins=0, gems=0, presses=0):
        """코인·보석을 더하고, 키 입력 presses 번을 한 번에 넣습니다 (총 횟수·경험치·작물 성장. 초당 횟수에는 안 넣음)."""
        self._mark_debug("add", coins=int(coins), gems=int(gems), presses=int(presses))
        g = self.game
        coins, gems = int(coins), int(gems)
        if coins > 0:
            g.earn_coins(coins)                 # 더하는 것은 평생 얻은 코인(life)에도 들어감
        else:
            g.farm["coins"] = max(0, g.farm["coins"] + coins)
        if gems > 0:
            g.earn_gems(gems)
        else:
            g.gems = max(0, g.gems + gems)
        kinds = {"money"}
        if presses > 0:
            g.count_presses(int(presses))       # 매크로 막기 없이 그대로 (레벨 부스터 중이면 경험치는 배로)
            kinds.add("crops")                  # 레벨이 오르면 새 작물이 열림
        self.emit(kinds, save_now=True)

    def debug_grow_all(self):
        """가진 작물을 모두 다 자란 상태로 만듭니다."""
        self._mark_debug("grow_all")
        for st in self.game.crops():
            st["stage"] = 3
            st["progress"] = 0.0
        self.emit({"money"}, save_now=True)

    def debug_fill_basket(self):
        """바구니 남은 칸을 가진 첫 작물(지금 레벨 값)로 채웁니다. 채운 수."""
        self._mark_debug("fill_basket")
        g = self.game
        crops = g.crops()
        free = g.basket_free()
        if crops and free:
            g._store(crops[0], free)
        self.emit({"money"}, save_now=True)
        return free if crops else 0

    def debug_empty_basket(self):
        """바구니를 팔지 않고 비웁니다 (값을 버림)."""
        self.game.farm["basket"]["crops"].clear()
        self.emit({"money"}, save_now=True)

    def debug_boost(self, kind, arg):
        """부스트를 값을 치르지 않고 켭니다. kind 'crop': arg = 부스트 id / 'level': arg = 배수"""
        self._mark_debug("boost", kind=kind, arg=str(arg))
        if kind == "crop":
            self.game.start_boost(arg)
        else:
            lb = next((b for b in LEVEL_BOOSTS + RETIRED_LEVEL_BOOSTS if b["mult"] == arg), None)
            if lb is None:
                return
            if self.game.lboost_active() and self.game.lboost["mult"] != arg:
                self.game.lboost = None         # 다른 배수가 켜져 있으면 끄고 새로
            self.game.start_level_boost(lb)
        self.emit({"money"})

    def debug_grant_animals(self):
        """목록의 모든 동물을 한 마리씩 줍니다 (이미 있는 것은 그대로). 준 마릿수."""
        self._mark_debug("grant_animals")
        owned = self.game.farm["animals"]
        given = 0
        for a in ANIMALS:
            if owned.get(a["id"], 0) <= 0:
                self.game.gain_animal(a["id"])  # 평생 얻은 수(life.animals)에도 +1
                given += 1
        self.emit({"animals"}, save_now=True)
        return given

    def debug_toggle_suspect(self):
        """매크로 의심 경고를 켜거나 끕니다 (켜면 풀리지 않게 붙잡아 둠). 켜졌으면 True."""
        on = not self.game.suspect
        self.game.pin_suspect(on)
        self.sync_suspect()
        return on

    def debug_animals_reloaded(self):
        """동물 목록(animals.json)을 다시 읽은 뒤: 모든 화면을 처음부터 다시 그리게 알립니다 (저장할 것은 없음)."""
        self.changed.emit(ALL)

    # ----- 저장 -----
    def save_now(self):
        """지금 기록을 저장합니다. 실패하면 '안 저장됨'을 그대로 두어 자동 저장이 다시 시도합니다. 성공하면 True."""
        if self.pos_source is not None:
            key, pos = self.pos_source()
            self.settings[key] = list(pos)
            self._last_pos = (key, tuple(pos))
        ok = save(self.game.total, self.settings, self.game.farm)
        self.unsaved = not ok
        return ok

    def autosave(self):
        """바뀐 게 있거나 창을 옮겼을 때만 저장 (5초마다, 끝날 때)"""
        moved = False
        if self.pos_source is not None:
            key, pos = self.pos_source()
            moved = self._last_pos != (key, tuple(pos))
        if self.unsaved or moved:
            self.save_now()


def _mirror_kinds(old, new):
    """같이 치는 기기가 서버 기록으로 맞출 때 바뀐 종류 (늘 money. 작물·동물·모양이 달라졌을 때만 그 종류도)"""
    kinds = {"money"}
    if [(c.get("id"), c.get("level")) for c in old.get("crops", [])] != \
            [(c.get("id"), c.get("level")) for c in new.get("crops", [])] or old.get("auto") != new.get("auto"):
        kinds.add("crops")
    if any(old.get(k) != new.get(k) for k in ("animals", "animal_on", "walk_on", "animal_slots", "walk_slots")):
        kinds.add("animals")
    if any(old.get(k) != new.get(k) for k in ("skin", "font", "skins", "fonts", "effects", "rent")):
        kinds.add("cosmetics")
    return kinds
