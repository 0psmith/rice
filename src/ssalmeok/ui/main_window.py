"""쌀먹 Qt - 창. 기본 화면(상단 바 + 작물 카드 영역 + 아래 가는 막대)과 미니 화면을 한 창에서 바꿔 보여 줍니다.
게임 상태·창 설정·저장은 ui/controller.py 의 Controller 가 가지고 있고, 이 창은 controller.changed 를 받아 화면을 맞춥니다.
여기서 하는 일: 화면 배치, 기본·미니 전환, 배경 그림·효과 그리기, 별도 창(상점·뽑기·바구니·오락실·설정·공지·표) 열기,
대메뉴(상단 대메뉴 판과 우클릭 메뉴의 '메뉴 >', 목록은 view/menu.py), 우클릭 메뉴, 항상 위에 표시, 창 위치.
온라인(계정·동기화·친구·권한)은 controller 의 OnlineService(ctl.online, ui/online.py)가 맡고, 여기서는 창을 열고
상단 바의 동기화 표시, 대메뉴의 마이페이지(내 농장·내동물·도감·친구)·순위(순위 창), 우클릭 메뉴의 주인만 권한, 관리자·주인만 관리·콘텐츠 관리(펫 포함)를 맞춥니다.
창이 최소화되거나 숨겨지면 그리기(배경·효과·동물 줄 타이머, 부스트 GIF, 글자 갱신)만 쉬고, 키 세기·게임 시간·자동 저장은 계속 돕니다.
매크로 의심(controller 의 suspect_changed)이 오면 기본 화면 맨 위 빨간 띠(self.band), 작물 카드 경고, 상단 🔒,
미니 화면의 작은 띠·칸 덧칠을 켜고 끕니다 (sync_suspect, 그리는 것은 ui/main/macro.py).
닫기(X·Alt+F4)는 설정 close_to_tray 에 따라 트레이(macOS 메뉴바)로 숨기거나 끕니다 (ui/main/tray.py, 아직 고르지 않았으면 한 번 물음).
진짜 끄는 길(우클릭·트레이 메뉴의 종료, 업데이트·다시 켜기)은 quit_app 으로, 로그오프·Dock 종료는 quit_requested 로 늘 끕니다."""
import os
import time
import traceback

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QIcon, QKeySequence, QMovie, QShortcut
from PySide6.QtWidgets import QApplication, QMenu, QVBoxLayout, QWidget

from ssalmeok.core import content
from ssalmeok.core.balance.cosmetics import FONTS
from ssalmeok.paths import resource_path
from ssalmeok.platform import elevation, single_instance
from ssalmeok.platform.keys import make_poller
from ssalmeok.ui.controller import Controller
from ssalmeok.ui.main.animals import STRIP_H, AnimalAssets, AnimalStrip
from ssalmeok.ui.main.backdrop import Backdrop
from ssalmeok.ui.main.cards import CardStrip
from ssalmeok.ui.main.dock import Dock
from ssalmeok.ui.main.magnet import Magnet
from ssalmeok.ui.main.macro import MacroBand
from ssalmeok.ui.main.mail_fx import MailFx
from ssalmeok.ui.main.menu_panel import MenuPanel
from ssalmeok.ui.main.mini import MiniPage
from ssalmeok.ui.main.topbar import TopBar, pad
from ssalmeok.ui.main.tray import TrayKeeper
from ssalmeok.ui.main.walkers import WalkerManager
from ssalmeok.ui.theme.consts import (BASKET_FULL_RED, BOOST_ROWS, LOAD_NOTE_MS, MINI_W, NORMAL_W, QUEST_DOT_MS, SCALE_HINT_MS,
                                      STRIP_GAP_H)
from ssalmeok.ui.theme.images import get_movie, menu_icon
from ssalmeok.ui.theme.style import build_stylesheet, skin_colors, tip_stylesheet
from ssalmeok.ui.widgets.common import WindowDrag
from ssalmeok.ui.widgets.dialog import notice
from ssalmeok.ui.widgets.popup import PopupWindow, set_topmost
from ssalmeok.view.pet_preview import strip_ids
from ssalmeok.ui.widgets.tips import apply_look, hide_all, hide_if_within, show_note
from ssalmeok.ui.windows.basket import BasketWindow
from ssalmeok.ui.windows.gacha import GachaWindow
from ssalmeok.ui.windows.info import CropInfoWindow, LevelsWindow, NoticeWindow
from ssalmeok.ui.windows.settings import SettingsWindow
from ssalmeok.ui.windows.shop import ShopWindow
from ssalmeok.ui.windows.update import UpdateManager
from ssalmeok.update import updater
from ssalmeok.view import elevation as elevation_text
from ssalmeok.view import scale
from ssalmeok.view.arcade import mail_badge, mail_bubble
from ssalmeok.view.menu import menu_entries
from ssalmeok.view.online import can_admin, status_tip


def pick_height(hint, fixed):
    """창 높이. 화면(기본 / 미니)마다 모든 글꼴 중 가장 큰 높이(fixed)로 고정하고(글꼴을 바꿔도 안 변함),
    혹시 지금 내용이 더 크면 잘리지 않게 그만큼 키웁니다. fixed가 0이면(못 쟀으면) 내용에 맞춥니다."""
    return max(hint, fixed)


class MainWindow(QWidget):
    def __init__(self, debug=False):
        """debug: 디버그 모드 (소스로 실행하면 켜짐, --no-debug 로 끔. app.py 가 정함). 켜져 있을 때만 우클릭 메뉴의 '디버그'와 F12 가 있습니다."""
        super().__init__()
        self.debug = bool(debug)
        self.setAttribute(Qt.WA_TranslucentBackground, True) # 미니의 둥근 모서리 바깥을 투명하게 (창을 보이기 전에 정해야 함)
        self.bg = "#141a10"             # 창 바탕색 / 테두리색 (apply_style가 스킨 색으로 바꿈). 바탕은 paintEvent가 직접 칠함
        self.line = "#2f3d27"
        self.ctl, self.load_note = Controller.from_disk(clock=lambda: time.time(), parent=self)   # 모든 동작의 입구
        self.game = self.ctl.game       # 읽기용 (상태를 바꾸는 일은 controller 를 통해서만)
        self.settings = self.ctl.settings
        self.ctl.pos_source = self.pos_entry
        self.scale_box = None           # 큰 모니터 화면 크기 안내 (컴퓨터마다 한 번)
        self.normal_h = 0               # 기본 / 미니 화면 고정 높이 (모든 글꼴로 재서 가장 큰 값, 시작할 때 한 번 정함)
        self.mini_h = 0
        self.topbar_off = False         # 기본 화면 상단 바를 숨기는 중 (설정 hide_topbar, sync_topbar)
        self._look = None               # 지금 입힌 ((스킨, 글꼴), 콘텐츠 판). 서버 콘텐츠가 바뀌면 같은 스킨이어도 다시 입힘
        self._crops_gen = None          # 작물 칸을 만든 때의 콘텐츠 판 (바뀌면 그림·이름을 다시 만듦)
        self._stale = False             # 최소화 중이라 미뤄 둔 화면 갱신이 있음 (돌아오면 한 번에 그림)
        self.drag = WindowDrag(self)    # 빈 곳을 끌면 창 이동, 거의 안 움직이면 클릭
        self.settings_win = self.shop_win = self.gacha_win = None
        self.levels_win = self.crop_win = self.notice_win = self.update_win = None
        self.debug_win = None
        self.account_win = self.social_win = self.roles_win = self.admin_win = None
        self.online = self.ctl.start_online()      # 온라인 기능 (아래에서 켬. 로그인하지 않았으면 아무 일도 없음)
        self._online_key = None                     # 마지막으로 본 (로그인 여부, 권한): 바뀌면 서버 펫 확인
        self.pet_sync = None
        self._nick_asked = False            # 닉네임 정하기 창을 이미 띄웠는지 (같은 로그인에서 한 번만)
        self.content_win = None             # 콘텐츠 관리 창 (관리자·주인, ui/windows/content)
        self.arcade_win = None              # 오락실 창 (ui/windows/arcade)
        self.mailbox_win = None             # 우편함 창 (ui/windows/mailbox.py)
        self.basket_win = None              # 바구니 창 (ui/windows/basket.py)
        self.mypage_win = None              # 마이페이지 창 (ui/windows/mypage.py, 이슈 #156)
        self.quest_win = None               # 퀘스트 창: 일일 퀘스트·도전과제 (ui/windows/quests.py, 이슈 #160·#161)
        self.dock = Dock(self)              # 별도 창 독킹 (ui/main/dock.py, 이슈 #143)
        self.magnet = Magnet(self)          # 별도 창 자석 모드 (ui/main/magnet.py, 이슈 #171)
        self.mini =self.ctl.switch("mini")     # 미니 화면 (저장됨)
        self.setObjectName("rootmini" if self.mini else "root")

        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.ctl.switch("topmost"))
        try:
            self.setWindowIcon(QIcon(resource_path("icon.ico")))
        except Exception:
            pass
        self.setWindowTitle("쌀먹")
        self.setFixedWidth(MINI_W if self.mini else NORMAL_W)
        self.assets = AnimalAssets()                 # 동물 그림 (시트 / GIF)
        self.walkers = WalkerManager(self.game, self.assets, self.settings, lambda: self.mini)   # 작업표시줄 동물
        self._quitting = False                       # True 면 닫기가 트레이로 가지 않고 진짜 끔 (quit_app)
        self.tray = TrayKeeper(self)                 # 닫기(X)를 누르면 트레이로 (ui/main/tray.py)
        self.tray.sync()                             # 트레이로 보내기를 골라 두었으면 처음부터 아이콘
        self.build_ui()
        self.sync_animals()
        self.sync_walkers()
        self.apply_style()
        self.restore_pos()
        self.refresh_all()
        self.normal_h, self.mini_h = self.measure_heights()
        self.sync_mini_crops()
        self.sync_crops()
        self.refit()
        self.sync_topbar()                           # 상단 바를 숨기는 설정이면 숨김 (높이를 잰 뒤에 숨겨야 자리가 그대로)
        self.ctl.changed.connect(self.on_changed)
        self.ctl.suspect_changed.connect(lambda _on: self.sync_suspect())
        self.ctl.note.connect(self.show_note)

        self.poller = make_poller(self.on_press, self.on_click, parent=self)    # Windows: KeyPoller, macOS: MacKeyPoller
        self.poller.start()
        # 아래 세 타이머는 최소화 중에도 돕니다 (게임은 계속 진행). 화면 글자 갱신만 보일 때 함
        self.tick_timer = self.every(100, self.tick)            # 초당 횟수 계산, 부스트 시간·끝남 확인
        self.flush_timer = self.every(33, self.ui_flush)        # 키를 눌러 바뀐 화면을 초당 약 30번 이하로 모아서 갱신
        self.save_timer = self.every(5000, self.ctl.autosave)   # 바뀐 게 있을 때만 저장
        self.updates = UpdateManager(self)         # 새 버전 확인 (켠 뒤 잠시 후 + 주기적으로, ui/windows/update.py)
        app = QApplication.instance()
        if app is not None:                        # 로그오프·시스템 종료 때 창이 닫히지 않고 끝나도 마지막 기록을 저장
            app.aboutToQuit.connect(self.save_on_quit)
            app.commitDataRequest.connect(self.save_on_quit, Qt.DirectConnection)
        if self.load_note:
            QTimer.singleShot(0, self.show_load_note)
        QTimer.singleShot(SCALE_HINT_MS, self.maybe_scale_hint)    # 큰 모니터를 100%로 쓰면 화면 크기 안내 (한 번)
        if self.debug:                             # F12: 어느 쌀먹 창에서 눌러도 디버그 창
            self.debug_key = QShortcut(QKeySequence(Qt.Key_F12), self, self.open_debug, context=Qt.ApplicationShortcut)
        from ssalmeok.ui.windows.sync_choice import DialogAsker
        self.online.asker = DialogAsker(self)      # 동기화 충돌·다른 기기 사용 중을 상자로 물음
        self.sync_online()
        self.online.start()                        # 기억해 둔 로그인 되살리기 (스레드, 오프라인이면 조용히)
        self.start_pet_sync()
        self.ctl.start_arcade()                    # 오락실: 켠 지 10초 뒤와 30분마다 설정과 주간 보상 우편함 확인 (ui/arcade.py)
        self.ctl.arcade.mail_arrived.connect(self.arcade_mail)
        self.ctl.arcade.mail_changed.connect(self.sync_mail)    # 상단 우편함 버튼의 빨간 점 (받기·새 우편·로그아웃)
        self.ctl.start_game_log()                  # 플레이 기록: 로그인해서 한 중요한 일을 서버에 남김, 못 보낸 것은 1분 뒤와 5분마다 (ui/game_log.py)
        self.quest_dot = QTimer(self)              # 도전과제 빨간 점: 농장이 자주 바뀌므로(키 입력) 모아서 1초에 한 번만 다시 셈
        self.quest_dot.setSingleShot(True)
        self.quest_dot.setInterval(QUEST_DOT_MS)
        self.quest_dot.timeout.connect(self.sync_quests)
        self.ctl.start_quest().changed.connect(self.sync_quests)     # 일일 퀘스트·도전과제 (ui/quest.py)
        self.sync_quests()

    def every(self, ms, fn):
        t = QTimer(self)
        t.setInterval(ms)
        t.timeout.connect(fn)
        t.start()
        return t

    # ----- 화면 -----
    def build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(*self.margins())
        lay.setSpacing(0)
        actions = {
            "menu": self.toggle_menu, "settings": self.open_settings,
            "minimize": self.showMinimized, "close": self.close,
            "levels": self.open_levels, "account": self.open_account, "basket": self.open_basket,
            "mail": self.open_mailbox,
        }
        self.normal_page = QWidget()               # 기본 화면
        nl = QVBoxLayout(self.normal_page)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(0)
        self.topbar = TopBar(actions)
        sp = self.topbar.sizePolicy()
        sp.setRetainSizeWhenHidden(True)            # 상단 바를 숨겨도 그 자리는 그대로 남김 (창 높이가 안 변함, view/hide.py)
        self.topbar.setSizePolicy(sp)
        nl.addWidget(self.topbar)
        self.mail_fx = MailFx(self.normal_page, self.topbar.buttons["mail"], self.open_mailbox)    # 새 우편: 버튼 튀기 + 말풍선
        self.menu_panel = MenuPanel(self, self.run_menu)     # 대메뉴 펼침 판 (대메뉴 버튼을 누르면 버튼 아래에 뜸)
        self.strip = CardStrip()                    # 작물 카드 영역 (밭 작물 6칸까지, 넘기지 않음: 이슈 #217)
        self.crop_parts = [pad(self.strip, 12, 10, 12, 0)]
        self.strip_gap = QWidget()                  # 예전 가로 막대 자리 (창 높이가 그대로이게 빈 자리만 남김)
        self.strip_gap.setFixedHeight(STRIP_GAP_H)
        self.crop_parts.append(pad(self.strip_gap, 12, 2, 34, 10))
        for part in self.crop_parts:                # 작물 칸을 숨겨도 그 자리는 그대로 남김 (창 크기가 안 변함, view/hide.py)
            sp = part.sizePolicy()
            sp.setRetainSizeWhenHidden(True)
            part.setSizePolicy(sp)
            nl.addWidget(part)
        self.animals = AnimalStrip(self.game, self.assets)    # 화면 안 동물 줄 (동물이 없어도 자리는 그대로)
        nl.addWidget(pad(self.animals, 12, 0, 12, 6))
        lay.addWidget(self.normal_page)
        self.mini_page = MiniPage(actions["levels"], self.ctl.harvest)    # 미니 화면
        lay.addWidget(self.mini_page)
        self.normal_page.setVisible(not self.mini)
        self.mini_page.setVisible(self.mini)
        self.clear_backgrounds()
        self.band = MacroBand(self.normal_page)     # 매크로 의심 띠 (기본 화면 맨 위에 겹침, 평소에는 숨김)
        self.backdrop = Backdrop(self, self.ctl)    # 바탕·배경 그림·효과 (비, 눈)

    def clear_backgrounds(self):
        """기본 화면의 바탕을 투명하게 해서, 창이 직접 그린 배경 그림이 비치게 합니다 (카드·버튼 같은 받침은 그대로)."""
        for w in [self.normal_page] + self.normal_page.findChildren(QWidget):
            if type(w) is QWidget and not w.objectName():
                w.setObjectName("clear")
        if not self.topbar.objectName():
            self.topbar.setObjectName("clear")        # 상단 바(QWidget을 상속한 것)도 바탕을 비움

    def margins(self):
        """기본 화면은 둘레 테두리 1px, 미니는 테두리 없이 둥근 모서리"""
        return (0, 0, 0, 0) if self.mini else (1, 1, 1, 1)

    def apply_style(self):
        self._look = (self.ctl.look_ids(), content.generation())
        skin, font = self._look[0]
        self.setStyleSheet(build_stylesheet(skin, font))
        apply_look(tip_stylesheet(skin, font))      # 말풍선 창은 따로 입힘
        c = skin_colors(skin)
        self.bg, self.line = c["BG"], c["LINE"]
        self.backdrop.bg_i = 0
        self.backdrop.sync()
        self.topbar.sync_dot.set_colors(c)
        self.menu_panel.set_colors(c["BG"], c["LINE"])
        self.mini_page.set_look(c, font)
        self.band.set_font_id(font)
        self.mail_fx.set_font_id(font)
        self.strip.set_look(c["PANEL"], font)
        self.strip.set_basket_look(c, font)
        for w in self.popups():
            w.update()                              # 별도 창들의 바탕·테두리 색
        QTimer.singleShot(0, self.refit)           # 글꼴이 바뀌면 높이가 달라질 수 있어 다시 맞춤

    # ----- controller 가 알린 바뀜에 맞추기 -----
    def on_changed(self, kinds):
        full = "all" in kinds
        if full or "cosmetics" in kinds:
            if (self.ctl.look_ids(), content.generation()) != self._look:
                self.apply_style()                  # 스킨·글꼴이 바뀜 (효과도 같이)
            else:
                self.backdrop.sync_fx()             # 효과만 바뀜
        if full or "settings" in kinds:
            self.sync_mode()
            self.sync_topmost()
            self.backdrop.sync()
            self.tray.sync()                        # 트레이로 보내기를 켜면 아이콘이 보임
        if full or kinds & {"settings", "animals", "pet_preview"}:
            self.sync_animals()
        if full or kinds & {"settings", "animals"}:
            self.sync_walkers()
        if full or kinds & {"settings", "crops"}:
            self.sync_mini_crops()
            self.sync_crops()
        if full or "settings" in kinds:
            self.sync_topbar()
        if full or "online" in kinds:
            self.sync_online()
        if (full or kinds & {"money", "crops", "animals", "cosmetics", "online"}) and getattr(self, "quest_dot", None) is not None:
            if not self.quest_dot.isActive():
                self.quest_dot.start()              # 도전과제 빨간 점 (진행도가 바뀌었을 수 있음)
        if full or kinds & {"money", "crops"}:
            if self.rendering():
                self.refresh_all()
            else:
                self._stale = True                  # 최소화 중: 돌아올 때 한 번에 그림 (sync_render)

    def refresh_all(self):
        """보이는 화면(기본/미니)만 전부 새로 그립니다. 작물이 늘거나 초기화됐을 때만 칸을 새로 만듭니다."""
        g = self.game
        crops = g.field_crops()                     # 밭 작물만, 밭 순서 (이슈 #217. 표에 없는 작물은 기록에만 남음)
        ids = [st["id"] for st in crops]
        gen = content.generation()
        if gen != self._crops_gen:                  # 서버 콘텐츠가 바뀜: 작물 그림·이름을 처음부터
            self._crops_gen = gen
            self.strip.rebuild(crops, self.ctl.harvest, self.open_crop_info)
            self.mini_page.rebuild(crops)
        if self.mini:
            mp = self.mini_page
            mp.update_clock()
            mp.update_boosts(g)
            mp.update_total(g)
            if mp.cell_ids() != ids:
                mp.rebuild(crops)
            mp.update_top(g)
            mp.refresh(crops, g.harvest_coins, g.basket_free() <= 0)
            self.strip.note_stored(g.basket_count)  # 미니에서 담긴 것은 기본 화면으로 돌아와도 띄우지 않음
        else:
            tb = self.topbar
            tb.update_total(g)
            tb.update_cps(g)
            tb.update_boosts(g)
            if self.strip.card_ids() != ids:
                self.strip.rebuild(crops, self.ctl.harvest, self.open_crop_info)
            tb.update_top(g)
            self.strip.refresh(crops, g.harvest_coins, g.basket_free() <= 0, g.basket_count)

    def update_boosts(self):
        (self.mini_page if self.mini else self.topbar).update_boosts(self.game)
        self.sync_movies()

    # ----- 보일 때만 그리기 (U11) -----
    def rendering(self):
        """화면을 그리는 중인지: 창이 보이고 최소화되지 않음"""
        return self.isVisible() and not self.isMinimized()

    def sync_render(self):
        """창 상태(보임·최소화)와 화면(기본/미니)에 맞춰 그리기용 타이머와 GIF를 켜고 끕니다.
        키 세기(KeyPoller), 게임 시간(tick), 자동 저장은 건드리지 않습니다. 돌아오면 미뤄 둔 화면 갱신을 한 번에 합니다."""
        shown = self.rendering()
        if shown and self._stale:
            self._stale = False
            self.refresh_all()
        self.backdrop.sync()
        self.animals.set_active(shown and not self.mini)
        self.strip.fx.set_active(shown and not self.mini)    # 경고 중 카드 흔들림·땀방울
        self.sync_movies(shown)

    def sync_suspect(self):
        """매크로 의심 경고를 controller 의 상태에 맞춥니다. 보이는 화면만 움직이며 나타나고, 안 보이는 화면은 끝 모양으로 바로."""
        on = self.ctl.suspect
        shown = self.rendering()
        self.band.set_on(on, shown and not self.mini)
        self.strip.set_suspect(on, shown and not self.mini)
        self.topbar.set_suspect(on)
        self.mini_page.set_suspect(on, shown and self.mini)

    def sync_movies(self, shown=None):
        """부스트 GIF는 창이 보이고 그 부스트가 켜져 있을 때만 재생합니다 (기본·미니가 같은 그림을 같이 씀)."""
        if shown is None:
            shown = self.rendering()
        for kind in BOOST_ROWS:
            mv = get_movie(kind)
            if mv is None:
                continue
            on = shown and self.game.boost_info(kind) is not None
            state = mv.state()
            if on:
                if state == QMovie.NotRunning:
                    mv.start()
                elif state == QMovie.Paused:
                    mv.setPaused(False)
            elif state == QMovie.Running:
                mv.setPaused(True)

    def sync_mini_crops(self):
        """미니 작물 칸 보이기: 자동 수확이 있을 때만 끌 수 있음 (창 크기는 그대로)"""
        self.mini_page.set_crops_shown(self.ctl.mini_crops_shown())

    def sync_crops(self):
        """기본 화면 작물 칸 숨기기 (설정 hide_crops, 자동 수확이 있을 때만): 칸·아래 막대만 감추고 자리와 창 크기는 그대로"""
        hide = self.ctl.crops_hidden()
        for part in self.crop_parts:
            part.setVisible(not hide)

    def sync_topbar(self):
        """기본 화면 상단 바 숨기기 (설정 hide_topbar): 바의 내용만 감추고 자리와 창 높이는 그대로 (작물 칸 숨기기와 같음).
        메뉴는 우클릭 메뉴(build_menu)로 엶."""
        off = self.ctl.topbar_hidden()
        if off == self.topbar_off:
            return
        self.topbar_off = off
        self.menu_panel.close()
        self.mail_fx.dismiss()                   # 새 우편 말풍선은 우편함 버튼 아래에 붙으므로
        hide_all()
        self.relayout_topbar()                   # 숨기기 전에 지금 글꼴로 크기를 다시 재 둠 (숨긴 위젯의 크기는 마지막으로 잰 값을 계속 씀)
        self.topbar.setVisible(not off)

    def relayout_topbar(self):
        """상단 바를 지금 스타일(글꼴)로 다시 잼. 높이를 글꼴마다 재고 난 뒤(measure_heights)에는 숨긴 바에 지난 글꼴의 크기가 남아
        숨겨도 남겨 두는 자리가 보일 때보다 작아질 수 있어서, 숨기기 전과 스타일을 바꾼 뒤(refit)에 부릅니다."""
        for w in reversed([self.topbar] + self.topbar.findChildren(QWidget)):
            w.ensurePolished()
            if w.layout() is not None:
                w.layout().invalidate()
                w.layout().activate()
        self.normal_page.layout().invalidate()

    def note_anchor(self):
        """짧은 안내 말풍선을 붙일 곳: 작물 칸 (숨겼으면 기본 화면 전체, 미니는 미니 화면)"""
        if self.mini:
            return self.mini_page
        return self.normal_page if self.ctl.crops_hidden() else self.strip

    def sync_animals(self):
        """켜 둔 동물(animal_on)을 기본 화면 동물 줄에 맞춥니다. 줄을 끄면 동물만 사라지고 창 크기는 그대로.
        펫 탭에서 걸어 보는 펫(ctl.pet_pv, 저장 안 함)이 있으면 1마리를 더합니다 (줄을 꺼도 보임).
        출력 크기가 64 보다 큰 펫(이슈 #287)이 줄에 있으면 줄이 그만큼 높아지고 창 높이도 따라 늘었다가, 빠지면 돌아옵니다."""
        preview = self.ctl.pet_pv
        ids = strip_ids(self.game.farm["animal_on"], self.ctl.switch("show_strip"), preview)
        if self.animals.sync(ids, preview) and self.normal_h:      # 처음(높이를 재기 전)에는 __init__ 의 refit 이 맞춤
            w = self.animals                    # 줄을 감싼 레이아웃부터 바깥으로 다시 재야 창 높이에 바로 들어감
            while w is not None and w is not self:
                w = w.parentWidget()
                if w is not None and w.layout() is not None:
                    w.layout().invalidate()
                    w.layout().activate()
            self.refit()

    def sync_walkers(self):
        """작업표시줄 동물(walk_on)을 현재 화면(기본/미니)의 켜기 설정과 고른 모니터에 맞춥니다."""
        self.walkers.sync()

    def sync_online(self):
        """온라인 상태에 맞춰 상단 바의 동기화 표시를 고치고, 로그인·권한이 바뀌었으면 서버 펫을 다시 확인합니다."""
        svc = self.online
        st = svc.view_state()
        self.topbar.sync_dot.set_state(st["status"], bool(svc.enabled and st["logged_in"]), status_tip(st))
        need_nick = bool(st["logged_in"] and svc.need_profile)
        if need_nick and not self._nick_asked:       # 처음 로그인: 닉네임부터 정하도록 계정 창을 바로 엶
            self._nick_asked = True
            QTimer.singleShot(0, self.open_account)
        elif not need_nick:
            self._nick_asked = False
        self.sync_mail()
        key = (st["logged_in"], st["role"])
        if key != self._online_key:
            self._online_key = key
            check = getattr(self.pet_sync, "check_now", None)
            if check is not None:
                try:
                    check()
                except Exception:
                    traceback.print_exc()

    def sync_mail(self):
        """상단 우편함 버튼: 로그인했을 때만 보이고, 받을 우편이 있으면 빨간 점 (우클릭 메뉴 '우편함 (N)'과 같은 기준)"""
        svc, arc = self.online, self.ctl.arcade
        logged_in = bool(svc is not None and svc.enabled and svc.logged_in and arc is not None)
        n = len(arc.unclaimed()) if logged_in else 0
        self.topbar.set_mail(logged_in, n)
        if n == 0:
            self.mail_fx.dismiss()                  # 다 받았거나 로그아웃: 말풍선도 치움

    def sync_quests(self):
        """대메뉴 버튼과 펼침 판의 도전과제 칸에 빨간 점: 받을 일일 퀘스트·도전과제가 있음 (로그인하고 받은 기록을 받았을 때만)"""
        quest = self.ctl.quest
        dot = bool(quest is not None and quest.badge())
        color = BASKET_FULL_RED if dot else None
        btn = self.topbar.buttons.get("menu")
        if btn is not None and hasattr(btn, "set_badge"):
            btn.set_badge(color)
        self.menu_panel.set_badges({"achievements": color} if dot else {})

    def start_pet_sync(self):
        """서버 펫 받기 (ui/pet_sync.py, 따로 만드는 모듈). 아직 없으면 건너뜁니다."""
        try:
            from ssalmeok.ui.pet_sync import PetSync
        except ImportError:
            return
        try:
            self.pet_sync = PetSync(self.ctl)
            self.pet_sync.start()
        except Exception:
            traceback.print_exc()                  # 서버 펫이 안 돼도 게임은 그대로
            self.pet_sync = None

    def sync_topmost(self):
        """항상 위에 표시(설정 창 스위치·우클릭 메뉴, 컴퓨터마다 다른 창 설정)를 창에 맞춥니다. 기본·미니가 같은 창이라 둘 다 따릅니다.
        Qt 가 플래그를 바꿀 때 창 자리를 되돌려 두므로 위치는 그대로이고, 작업표시줄 동물 창은 따로 된 창이라 상관없습니다."""
        on = self.ctl.switch("topmost")
        if bool(self.windowFlags() & Qt.WindowStaysOnTopHint) != on:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
            self.show()                            # 플래그를 바꾸면 창이 숨겨져서 다시 보여 줌
        for w in self.findChildren(PopupWindow):   # 열려 있는(숨긴 것 포함) 별도 창도 같은 설정을 따름
            set_topmost(w, on)

    # ----- 기본 화면 <-> 미니 화면 -----
    def set_mode(self, mini):
        """미니 화면 켜기/끄기 (우클릭 메뉴). 설정을 바꾸면 sync_mode 가 화면을 바꿉니다."""
        if mini != self.mini:
            self.ctl.set_switch("mini", mini)

    def sync_mode(self):
        """설정의 미니 값에 화면을 맞춥니다. 화면마다 창 위치를 따로 기억합니다."""
        mini = self.ctl.switch("mini")
        if mini == self.mini:
            return
        self.menu_panel.close()                  # 대메뉴 판은 기본 화면 버튼에 붙어 있음
        self.mail_fx.dismiss()                   # 새 우편 말풍선도 (미니에서는 띄우지 않고 빨간 점만)
        key, pos = self.pos_entry()
        self.settings[key] = list(pos)           # 지금 화면의 창 위치를 먼저 적어 둠
        self.mini = mini
        hide_if_within(self)                     # 이 창의 말풍선만 닫음 (설정 창 스위치 위 말풍선은 그대로)
        self.setObjectName("rootmini" if mini else "root")
        self.style().unpolish(self)              # 이름이 바뀌면 이름으로 고르는 스타일을 다시 입힘
        self.style().polish(self)
        self.layout().setContentsMargins(*self.margins())
        self.normal_page.setVisible(not mini)
        self.mini_page.setVisible(mini)
        self.setMinimumSize(0, 0)                # 이전 화면의 크기 제한을 풀고 새 화면 크기로
        self.setMaximumSize(16777215, 16777215)
        self.setFixedWidth(MINI_W if mini else NORMAL_W)
        self.sync_walkers()                      # 작업표시줄 동물은 화면(기본/미니)마다 켜기 설정이 따로
        self.apply_style()                       # 화면마다 모양(테두리, 둥근 모서리)이 달라 스타일을 다시 입힘
        self.restore_pos()
        self.dock.set_mini(mini)                 # 붙은 별도 창은 미니에서 풀고 기본 화면에서 다시
        self.magnet.set_mini(mini)               # 자석으로 붙은 창도 기본 화면에서 다시 제자리로
        self.refresh_all()
        self.sync_render()                       # 동물 줄은 기본 화면에서만 움직임

    def paintEvent(self, e):
        self.backdrop.paint()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.backdrop.place()
        self.dock.place()                        # 붙은 별도 창이 따라감

    def moveEvent(self, e):
        super().moveEvent(e)
        self.dock.place()
        self.magnet.follow()                     # 자석으로 붙은 별도 창이 따라감

    def changeEvent(self, e):
        if e.type() == QEvent.WindowStateChange:
            self.sync_render()                   # 최소화하면 그리기를 쉬고, 돌아오면 다시
        super().changeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self.tray.shown()
        self.sync_render()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.sync_render()

    # ----- 창 높이 -----
    def measure_heights(self):
        """설치된 글꼴을 하나씩 입혀 보며 기본 화면과 미니 화면의 높이를 재서 각각 가장 큰 값을 돌려줍니다 (못 재면 0).
        끝나면 원래 모양으로 되돌립니다."""
        skin, font = self.ctl.look_ids()
        colors = skin_colors(skin)
        best_normal = best_mini = 0
        crops_were = self.mini_page.crops_on
        self.mini_page.set_crops_shown(True)               # 미니 높이는 작물 칸이 있는 때를 기준으로 고정 (칸을 숨겨도 같은 크기)
        strip_was = self.animals.minimumHeight()
        self.animals.setFixedHeight(STRIP_H)               # 기본 높이는 동물 줄 기본 높이로 잼 (큰 펫이 있으면 refit 이 그만큼 키움)
        for f in FONTS:
            if not f["ok"]:
                continue
            self.setStyleSheet(build_stylesheet(skin, f["id"]))
            self.mini_page.set_look(colors, f["id"])          # 미니는 시계·총합계 자리 높이를 글꼴로 정함
            for page in (self.normal_page, self.mini_page):
                page.ensurePolished()
                # 안쪽 레이아웃부터 모두 다시 잼 (바깥만 다시 재면 안쪽(상단 바 등)에 지난 글꼴의 크기가 남아
                # 창을 띄우기 전에 높이를 작게 재고, 그 뒤 글꼴마다 창 높이가 달라짐)
                for w in reversed([page] + page.findChildren(QWidget)):
                    if w.layout() is not None:
                        w.layout().invalidate()
                        w.layout().activate()
            try:
                best_normal = max(best_normal, int(self.normal_page.sizeHint().height()))
                best_mini = max(best_mini, int(self.mini_page.sizeHint().height()))
            except Exception:
                continue
        self.setStyleSheet(build_stylesheet(skin, font))
        self.mini_page.set_look(colors, font)
        self.mini_page.set_crops_shown(crops_were)
        self.animals.setFixedHeight(strip_was)
        # 기본 화면은 둘레 테두리 1px씩(+2), 미니는 테두리 없음
        return (best_normal + 2 if best_normal else 0), best_mini

    def refit(self):
        """창 높이를 정합니다. 글꼴이 바뀌어도 화면(기본 / 미니)마다 같은 고정 높이. 너비는 고정."""
        if self.topbar_off:
            self.relayout_topbar()                  # 숨긴 상단 바가 남겨 두는 자리도 새 글꼴로
        lay = self.layout()
        lay.activate()
        h = pick_height(lay.sizeHint().height(), self.mini_h if self.mini else self.normal_h)
        if h > 100 and h != self.height():
            self.setFixedHeight(h)

    # ----- 키 입력 (KeyPoller가 부름) / 시간 -----
    def on_press(self, n, times=None):
        self.ctl.press(n, times)          # 총 횟수, 경험치(레벨 부스터 중이면 배로), 작물 성장 (매크로 막기로 자른 뒤). times: Mac 의 키마다 누른 시각

    def on_click(self):
        self.ctl.click()                       # 클릭 보석

    def tick(self):
        self.ctl.tick()                      # 최소화 중에도 부스트 끝남 등 게임 시간은 진행
        if not self.rendering():
            return
        if self.mini:
            self.mini_page.update_clock()
        else:
            self.topbar.update_cps(self.game)
        self.update_boosts()

    def ui_flush(self):
        """키를 눌러 바뀐 화면을 초당 약 30번 이하로 모아서 갱신합니다."""
        self.ctl.flush()

    # ----- 별도 창 -----
    def popups(self):
        """만들어 둔 별도 창들 (열려 있든 닫혀 있든)"""
        return [w for w in (self.shop_win, self.gacha_win, self.levels_win, self.crop_win, self.notice_win,
                            self.settings_win, self.update_win, self.debug_win, self.account_win, self.social_win,
                            self.roles_win, self.admin_win, self.content_win, self.arcade_win, self.mailbox_win,
                            self.basket_win, self.mypage_win, self.quest_win)
                if w is not None]

    def show_popup(self, w, dx):
        """별도 창을 보여 줍니다. 이미 열려 있으면 앞으로, 아니면 기본 화면 옆에서 시작 (화면 밖으로 나가지 않게 밀어 넣음).
        독킹 모드면 붙어 있던 창 대신 이 창을 기본 창 옆에 붙입니다 (ui/main/dock.py)."""
        if self.dock.on():
            self.dock.show(w)
        elif not w.isVisible():
            w.show_near(self, dx)
        w.raise_()
        w.activateWindow()

    def open_shop(self):
        if self.shop_win is None:
            self.shop_win = ShopWindow(self)
        self.shop_win.refresh()
        self.show_popup(self.shop_win, 60)

    def open_basket(self):
        """바구니 창 (대메뉴 > 바구니). 수확한 작물을 작물마다 한꺼번에 팝니다."""
        if self.basket_win is None:
            self.basket_win = BasketWindow(self)
        self.basket_win.refresh(force=True)
        self.show_popup(self.basket_win, 60)

    def show_note(self, text):
        """짧은 안내(controller.note)를 말풍선 창으로 잠깐 보입니다: 마우스 아래 위젯(누른 수확 버튼 등) 위, 없으면 작물 칸 위."""
        w = QApplication.widgetAt(QCursor.pos())
        if w is None or not (w is self or self.isAncestorOf(w)):
            w = self.note_anchor()
        show_note(w, text)

    def open_gacha(self, tab=None):
        """뽑기 창. tab을 주면 그 탭으로"""
        if self.gacha_win is None:
            self.gacha_win = GachaWindow(self)
        w = self.gacha_win
        if tab is not None and tab != w.tab:
            w.select_tab(tab)
        else:
            w.refresh(True)
        self.show_popup(w, 80)

    def open_settings(self, tab=None):
        """설정 창. tab 을 주면 그 탭으로 (화면 크기 안내의 [설정 열기]는 일반 탭)"""
        if self.settings_win is None:
            self.settings_win = SettingsWindow(self)
        w = self.settings_win
        if tab is not None and tab != w.tab:
            w.select_tab(tab)
        else:
            w.refresh()
        self.show_popup(w, 60)

    def maybe_scale_hint(self):
        """큰 모니터를 100%로 쓰는 것 같으면 화면 크기 설정을 한 번 알려 줍니다 (컴퓨터마다 한 번, view/scale.py).
        기다리지 않는 안내 상자이고 [설정 열기]를 누르면 설정 창 일반 탭을 엽니다."""
        try:
            scr = QGuiApplication.primaryScreen()
            width, dpr = scr.geometry().width(), scr.devicePixelRatio()
        except Exception:
            return
        if not scale.should_hint(self.ctl.settings, width, dpr, os.environ):
            return
        self.ctl.mark_scale_hint()
        self.scale_box = notice(self, scale.HINT_TITLE, scale.HINT_TEXT,
                                [("닫기", False, "ghost"), ("설정 열기", True, "buy")],
                                lambda go: go and self.open_settings(0))

    def restart_app(self, admin=False):
        """설정의 [지금 다시 켜기] (화면 크기): 부스트 남은 시간을 넘기고 저장한 뒤, 같은 프로그램을 새로 띄우고 이 프로그램은 끝냄.
        새 프로그램은 --restart <pid> 로 이 프로세스가 끝나기(한 번만 실행 잠금을 놓기)를 기다렸다가 켜집니다 (app.py).
        띄우지 못하면 넘길 파일을 지우고 그대로 남아 안내만 합니다.
        admin=True 는 [관리자 권한으로 다시 켜기](이슈 #108): 같은 명령줄을 UAC(runas)로 띄웁니다. UAC 에서 [아니요]를 누르면
        넘길 파일만 지우고 이 프로그램은 그대로 계속 실행합니다 (짧은 안내만)."""
        try:
            self.ctl.write_carry()
        except Exception:
            pass
        self.ctl.save_now()
        if admin:
            self.relaunch_admin()
            return
        try:
            updater.relaunch()
        except Exception:
            traceback.print_exc()
            try:
                self.ctl.discard_carry()
            except Exception:
                pass
            self.show_note("다시 켜지 못했어요. 직접 껐다가 켜 주세요.")
            return
        self.quit_app()

    def relaunch_admin(self):
        """restart_app(admin=True) 의 뒷부분: 관리자 권한으로 띄우고 성공하면 끝냄. 취소·실패면 그대로 계속."""
        cmd = updater.relaunch_command()
        result = elevation.relaunch_as_admin(cmd, updater.relaunch_cwd(cmd), updater.clean_env())
        if result == elevation.OK:
            self.quit_app()                        # close() 만 하면 '닫으면 트레이로'일 때 숨기만 해 새 프로그램이 못 켜짐
            return
        try:
            self.ctl.discard_carry()
        except Exception:
            pass
        self.show_note(elevation_text.CANCELLED_NOTE if result == elevation.CANCELLED else elevation_text.FAILED_NOTE)

    def open_levels(self):
        if self.levels_win is None:
            self.levels_win = LevelsWindow(self)
        w = self.levels_win
        w.refresh(first=not w.isVisible())          # 처음 열 때 현재 레벨 줄이 보이는 자리로
        self.show_popup(w, 80)

    def open_crop_info(self, name):
        if self.crop_win is None:
            self.crop_win = CropInfoWindow(self)
        self.crop_win.show_crop(name)               # 다른 작물을 누르면 내용만 바뀜
        self.show_popup(self.crop_win, 100)

    def open_notice(self):
        if self.notice_win is None:
            self.notice_win = NoticeWindow(self)
        self.notice_win.refresh()                   # 열 때마다 파일을 다시 읽음
        self.show_popup(self.notice_win, 70)

    def open_account(self):
        """계정 창 (로그인, 닉네임, 동기화, 로그인 방법 연결, 계정 합치기·삭제)"""
        if self.account_win is None:
            from ssalmeok.ui.windows.account import AccountWindow
            self.account_win = AccountWindow(self)
        self.online.refresh_user()                  # 연결된 로그인 방법·권한을 서버에서 다시 (로그인했을 때만)
        self.account_win.refresh()
        self.show_popup(self.account_win, 60)

    def open_mypage(self, tab=None):
        """마이페이지 창 (대메뉴 > 마이페이지): 내 농장·내동물·도감·친구 탭. 온라인 기능이 없거나 로그인 전이어도 열리고 통계는 보임.
        tab(MYPAGE_TABS 번호)을 주면 그 탭으로 (뽑기 창의 [내 동물], 설정 > 동물의 '마이페이지 열기'는 내동물 탭)"""
        if self.mypage_win is None:
            from ssalmeok.ui.windows.mypage import MyPageWindow
            self.mypage_win = MyPageWindow(self)
        self.mypage_win.reload(tab)
        self.show_popup(self.mypage_win, 60)

    def open_social(self):
        """순위 창 (친구 관리는 마이페이지 친구 탭, 이슈 #158)"""
        if self.social_win is None:
            from ssalmeok.ui.windows.social import SocialWindow
            self.social_win = SocialWindow(self)
        self.social_win.reload()
        self.show_popup(self.social_win, 70)

    def open_roles(self):
        """권한 창 (주인만)"""
        if not self.online.is_owner():
            return
        if self.roles_win is None:
            from ssalmeok.ui.windows.roles import RolesWindow
            self.roles_win = RolesWindow(self)
        self.roles_win.refresh()
        self.show_popup(self.roles_win, 80)

    def open_admin(self):
        """관리 창 (관리자·주인만): 배율, 전체 초기화, 매크로 의심 풀기 등"""
        if not can_admin(self.online.role):
            return
        if self.admin_win is None:
            from ssalmeok.ui.windows.admin import AdminWindow
            self.admin_win = AdminWindow(self)
        self.admin_win.reload()
        self.show_popup(self.admin_win, 80)

    def open_content_admin(self):
        """콘텐츠 관리 창 (관리자·주인만): 스킨·효과·글꼴·작물·펫을 서버에 저장·숨기기
        (ui/windows/content, net/content.py, 펫 탭은 ui/windows/pets 와 net/pet_store.py)"""
        if not can_admin(self.online.role):
            return
        if self.content_win is None:
            from ssalmeok.ui.windows.content import ContentAdminWindow
            self.content_win = ContentAdminWindow(self)
        self.content_win.reload()
        self.show_popup(self.content_win, 80)

    def open_arcade(self):
        """오락실 창 (열 때마다 설정·우편함·이번 주 순위를 다시 확인)"""
        if self.arcade_win is None:
            from ssalmeok.ui.windows.arcade.window import ArcadeWindow
            self.arcade_win = ArcadeWindow(self)
        self.arcade_win.reload()
        self.show_popup(self.arcade_win, 60)

    def open_mailbox(self):
        """우편함 창 (열 때마다 우편함을 다시 읽음)"""
        if self.mailbox_win is None:
            from ssalmeok.ui.windows.mailbox import MailboxWindow
            self.mailbox_win = MailboxWindow(self)
        self.mailbox_win.reload()
        self.show_popup(self.mailbox_win, 60)

    def open_quests(self):
        """퀘스트 창: 일일 퀘스트·도전과제 (열 때마다 받은 기록을 다시 읽음)"""
        if self.quest_win is None:
            from ssalmeok.ui.windows.quests import QuestWindow
            self.quest_win = QuestWindow(self)
        self.quest_win.reload()
        self.show_popup(self.quest_win, 60)

    def arcade_mail(self, text):
        """새 우편(오락실 주간 보상, 운영 우편) 안내 (이슈 #101). 우편함 창이 보이면 그 창이 바로 보여 주고, 오락실 창이 보이면 그 창이
        목록 맨 위에 보여 줍니다. 둘 다 아니면 기본 화면의 우편함 버튼이 통통 튀고 아래로 말풍선 (ui/main/mail_fx.py, 누르면 우편함).
        미니 화면이거나 버튼이 없으면(로그인 전) 말풍선 없이 빨간 점만 (sync_mail)."""
        for w in (self.mailbox_win, self.arcade_win):
            if w is not None and w.isVisible():
                return
        if self.mini or self.topbar.isHidden() or self.topbar.buttons["mail"].isHidden():
            return
        self.mail_fx.announce(*mail_bubble(text))

    def open_debug(self):
        """디버그 창 (디버그 모드에서만). ui/debug 는 여기서 처음 import 합니다 (exe 빌드에서는 빠져 있음)."""
        if not self.debug:
            return
        if self.debug_win is None:
            from ssalmeok.ui.debug.window import DebugWindow
            self.debug_win = DebugWindow(self)
        self.debug_win.refresh()
        self.show_popup(self.debug_win, 40)

    # ----- 마우스: 빈 곳을 끌면 창 이동, 거의 안 움직이면 클릭 / 휠: 작물 카드 좌우 / 우클릭: 메뉴 -----
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag.press(e)
            e.accept()
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self.drag.move(e)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.drag.release() and e.button() == Qt.LeftButton:
            w = self.childAt(e.position().toPoint())
            while w is not None and w is not self:      # 클릭할 수 있게 표시된 위젯(이름, 레벨 표시)이면 동작 실행
                action = getattr(w, "click_action", None)
                if action is not None:
                    action()
                    break
                w = w.parentWidget()
        super().mouseReleaseEvent(e)

    # ----- 대메뉴 (기본 화면 상단 대메뉴 판과 우클릭 메뉴의 '메뉴 >'가 같은 목록: view/menu.py) -----
    def menu_actions(self):
        """대메뉴 항목 id -> 여는 동작. 여기 없는 항목(도움말)은 '준비 중'으로 보입니다."""
        return {"shop": self.open_shop, "gacha": self.open_gacha, "basket": self.open_basket, "arcade": self.open_arcade,
                "account": self.open_mypage, "ranking": self.open_social, "notice": self.open_notice,
                "achievements": self.open_quests}

    def menu_entries(self):
        """지금 그릴 대메뉴 항목 (순위는 온라인 기능을 쓸 수 있을 때만 누를 수 있음. 로그인 전이면 그 창이 로그인을 안내.
        마이페이지는 온라인 기능이 없어도 열려 내 통계를 보임)"""
        svc = self.online
        return menu_entries(online=bool(svc is not None and svc.enabled), actions=self.menu_actions())

    def run_menu(self, item_id):
        """대메뉴 항목 실행 (막힌 항목이면 아무것도 안 함)"""
        if not any(e["id"] == item_id and e["enabled"] for e in self.menu_entries()):
            return
        self.menu_actions()[item_id]()

    def toggle_menu(self):
        """대메뉴 버튼: 판을 열고 닫습니다."""
        panel = self.menu_panel
        btn = self.topbar.buttons["menu"]
        if panel.isVisible():
            panel.close()
            return
        hide_all()
        panel.set_entries(self.menu_entries())
        panel.open_under(btn)
        if not panel.isVisible() and hasattr(btn, "set_held"):
            btn.set_held(False)                  # 판이 안 열렸으면 뗄 때 잡아 둔 누른 모양을 풂

    def build_menu(self):
        """우클릭 메뉴 (기본·미니 화면 같음). 미니 화면에는 상단 버튼이 없어서 대메뉴 항목과 최소화도 여기서 엽니다
        (Tk 버전 우클릭 메뉴의 바로가기 자리). 모양은 창의 스타일시트(QMenu 규칙)를 물려받아 스킨 색과 글꼴을 따릅니다.
        항목마다 왼쪽에 도트 그림(images/icon_<이름>.png, 이슈 #272). 순서: 메뉴 > / 항상 위에 표시 / 설정 (/ 상단 바를 숨겼을 때만 레벨 표) | 우편함(로그인) · 권한·관리·콘텐츠 관리(권한 있을 때) |
        미니 화면으로 / 최소화 (/ 상단 바를 숨겼을 때만 닫기) | 디버그(디버그 모드) | 종료"""
        menu = QMenu(self)
        menu.setObjectName("iconmenu")              # 그림이 있는 메뉴의 여백 (style.py)

        def add(to, icon, text, run=None):
            act = to.addAction(menu_icon(icon), text)
            act.setIconVisibleInMenu(True)           # macOS 는 기본이 숨김일 수 있음
            if run is not None:
                act.triggered.connect(lambda _=False: run())
            return act

        sub = menu.addMenu(menu_icon("menu"), "메뉴")
        sub.setObjectName("iconmenu")
        sub.menuAction().setIconVisibleInMenu(True)
        for item in self.menu_entries():
            act = add(sub, item["icon"], item["label"])
            act.setEnabled(item["enabled"])
            if item["enabled"]:
                act.triggered.connect(lambda _=False, i=item["id"]: self.run_menu(i))
        on_top = self.ctl.switch("topmost")          # 그림이 있으면 Qt 가 체크 표시를 안 그려 그림으로 켜짐을 보임
        top = add(menu, "pin_on" if on_top else "pin", "항상 위에 표시")
        top.setCheckable(True)
        top.setChecked(on_top)
        top.triggered.connect(lambda on: self.ctl.set_switch("topmost", on))
        add(menu, "settings", "설정", lambda: self.open_settings())
        if self.topbar_off and not self.mini:       # 상단 바를 숨기면 그 바에서만 열던 것도 여기서 엶 (이슈 #223)
            add(menu, "levels", "레벨 표", lambda: self.open_levels())
        # 레벨 표·작물 레벨 표는 뺌 (주인 결정): 레벨 표는 상단 바·미니의 레벨을, 작물 레벨 표는 기본 화면 카드 이름을 눌러 엶
        svc = self.online
        mail = bool(svc is not None and svc.enabled and svc.logged_in and self.ctl.arcade is not None)
        if svc is not None and svc.enabled and (mail or svc.is_owner() or can_admin(svc.role)):
            menu.addSeparator()
            if mail:                                 # 우편함: 오락실 주간 보상·운영 우편 (로그인했을 때만)
                add(menu, "mail", mail_badge(len(self.ctl.arcade.unclaimed())), lambda: self.open_mailbox())
            if svc.is_owner():
                add(menu, "key", "권한", lambda: self.open_roles())
            if can_admin(svc.role):
                add(menu, "shield", "관리", lambda: self.open_admin())
                add(menu, "picture", "콘텐츠 관리", lambda: self.open_content_admin())
        menu.addSeparator()
        to_mini = not self.mini
        add(menu, "mini" if to_mini else "maximize", "미니 화면으로" if to_mini else "기본 화면으로",
            lambda: self.set_mode(to_mini))
        add(menu, "minimize", "최소화", lambda: self.showMinimized())
        if self.topbar_off and not self.mini:       # 상단 바의 [닫기] 자리: 트레이로 보내거나 끔 (설정 close_to_tray 대로)
            add(menu, "close", "닫기", lambda: self.close())
        if self.debug:
            menu.addSeparator()
            add(menu, "debug", "디버그", lambda: self.open_debug())
        menu.addSeparator()
        add(menu, "quit", "종료", lambda: self.quit_app())
        return menu

    def contextMenuEvent(self, e):
        hide_all()                                  # 메뉴가 말풍선을 덮지 않게
        menu = self.build_menu()
        menu.exec(e.globalPos())
        menu.deleteLater()

    # ----- 위치 / 저장 -----
    def pos_key(self):
        return "qt_mini_pos" if self.mini else "qt_pos"

    def pos_entry(self):
        """저장할 창 위치: (설정 키, (x, y)). controller 가 저장할 때 부름."""
        p = self.pos()
        return self.pos_key(), (p.x(), p.y())

    def restore_pos(self):
        """저장한 창 위치로. 미니는 자기 위치가 없으면 기본 화면의 위치에서 시작합니다."""
        keys = ("qt_mini_pos", "qt_pos") if self.mini else ("qt_pos",)
        for key in keys:
            pos = self.settings.get(key)
            try:
                x, y = int(pos[0]), int(pos[1])
                for s in QGuiApplication.screens():     # 저장한 위치가 지금 모니터 안에 있을 때만 씀
                    if s.availableGeometry().contains(x + 20, y + 20):
                        self.move(x, y)
                        return
            except Exception:
                pass
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.x() + 80, scr.y() + 80)

    def save_on_quit(self, *_):
        """프로그램이 끝날 때(로그오프·종료 포함) 저장하지 않은 것이 있으면 저장합니다. 창을 닫으며 이미 저장했으면 하지 않음."""
        try:
            self.ctl.autosave()
        except Exception:
            pass

    def show_load_note(self):
        """저장 파일을 백업에서 되살렸거나 깨진 파일을 남겨 두고 새로 시작했을 때, 켠 뒤 한 번 알려 줍니다
        (상자 없이 작물 칸 위 말풍선, 평소 안내보다 길게)."""
        if not self.load_note:
            return
        note, self.load_note = self.load_note, ""
        show_note(self.note_anchor(), note, LOAD_NOTE_MS)

    def restart_for_update(self, exe):
        """업데이트로 exe를 바꾼 뒤: 저장하고, 새 exe를 띄우고, 이 프로그램은 끝냄 (새 exe는 이 프로세스가 끝나기를 기다렸다가 켜짐)"""
        self.ctl.save_now()
        try:
            updater.restart(exe)
        except Exception:
            pass                                   # 파일은 이미 바뀌었으므로 다음에 직접 켜면 새 버전
        self.quit_app()

    def quit_app(self):
        """진짜 끄기 (트레이로 보내기를 켜 두었어도). 우클릭·트레이 메뉴의 종료, 업데이트·다시 켜기가 부름."""
        self._quitting = True
        self.close()

    def bring_to_front(self):
        """두 번째로 켜거나 트레이 아이콘을 누르면: 숨긴·최소화한 창을 보이고 앞으로 가져옴"""
        self.tray.show_window()

    if os.name == "nt":
        def nativeEvent(self, event_type, message):
            """두 번째로 켠 쌀먹이 보낸 '창 보이기' 메시지 (platform/single_instance.py). 숨긴 창은 다른 프로세스가 직접 못 띄움"""
            if single_instance.is_activate(event_type, message):
                QTimer.singleShot(0, self.bring_to_front)
                return True, 0
            return super().nativeEvent(event_type, message)

    def quit_requested(self):
        """프로그램 끝내기 요청 중인지 (로그오프·시스템 종료, macOS Dock·Cmd+Q 의 종료: app.py 의 App.quit_asked).
        그때 닫히면 트레이로 가지 않고 끔 (닫기를 무시하면 Qt 가 끝내기를 취소함)"""
        app = QApplication.instance()
        try:
            return bool(app is not None and (getattr(app, "quit_asked", False) or app.isSavingSession()))
        except Exception:
            return False

    def closeEvent(self, e):
        if not self.tray.on_close(self._quitting or self.quit_requested()):
            e.ignore()                           # 트레이로 숨겼거나, 묻는 상자에서 취소함
            return
        self.tray.shutdown()
        self.ctl.save_now()
        try:
            if self.ctl.game_log is not None:
                self.ctl.game_log.shutdown()     # 못 보낸 플레이 기록을 한 번 더 (최대 1초)
        except Exception:
            traceback.print_exc()
        try:
            self.online.shutdown()               # 로그인했으면 바뀐 기록을 서버에 한 번 더 (최대 몇 초)
        except Exception:
            traceback.print_exc()
        self.walkers.shutdown()                  # 동물 창이 남아 있으면 프로그램이 안 끝남
        for w in self.popups():
            w.close()
        super().closeEvent(e)
        QApplication.quit()
