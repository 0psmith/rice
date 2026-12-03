"""쌀먹 Qt - 창 (3~4단계). 기본 화면(상단 바 + 작물 카드 영역 + 아래 가는 막대)과 미니 화면을 한 창에서 바꿔 보여 줍니다.
게임 규칙은 core/game.py 의 Game, 저장은 storage/save.py 를 그대로 씁니다. (Tk 버전과 같은 data.json)
상점·뽑기·공지·레벨 표 같은 창, 동물은 뒤 단계에서 붙입니다. 아직 없는 기능은 눌러도 말풍선만 뜹니다."""
import time

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QVBoxLayout, QWidget

from ssalmeok.core.balance.cosmetics import EFFECTS, EFFECT_BY_ID, FONTS, FONT_BY_ID, SKINS, SKIN_BY_ID
from ssalmeok.paths import resource_path
from ssalmeok.core.game import Game
from ssalmeok.ui.main.animals import AnimalAssets, AnimalStrip
from ssalmeok.ui.main.cards import CardStrip
from ssalmeok.ui.theme.consts import BG_FPS, MINI_RADIUS, MINI_W, NORMAL_W
from ssalmeok.platform.keys import KeyPoller
from ssalmeok.ui.main.mini import MiniPage
from ssalmeok.ui.windows.settings import SettingsWindow
from ssalmeok.ui.theme.fx import EffectOverlay, active_effects, frame_index, pick_map, timer_ms
from ssalmeok.ui.theme.skinart import ART, effect_folder
from ssalmeok.ui.windows.gacha import GachaWindow
from ssalmeok.ui.windows.info import CropInfoWindow, LevelsWindow, NoticeWindow
from ssalmeok.ui.windows.shop import ShopWindow
from ssalmeok.ui.theme.style import build_stylesheet, skin_colors, tip_stylesheet
from ssalmeok.ui.widgets.tips import apply_look, hide_all
from ssalmeok.ui.main.topbar import TopBar, pad
from ssalmeok.ui.windows.update import UpdateManager
from ssalmeok.ui.main.walkers import WalkerManager
from ssalmeok.ui.widgets.common import HBar
import ssalmeok.storage.save as store
from ssalmeok.update import updater
from ssalmeok.storage.save import load, merge_settings, save, write_export

DRAG_START = 4          # 이만큼(픽셀) 넘게 움직여야 창 끌기로 봄 (그보다 적으면 클릭)


def pick_height(hint, fixed):
    """창 높이. 화면(기본 / 미니)마다 모든 글꼴 중 가장 큰 높이(fixed)로 고정하고(글꼴을 바꿔도 안 변함),
    혹시 지금 내용이 더 크면 잘리지 않게 그만큼 키웁니다. fixed가 0이면(못 쟀으면) 내용에 맞춥니다."""
    return max(hint, fixed)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground, True) # 미니의 둥근 모서리 바깥을 투명하게 (창을 보이기 전에 정해야 함)
        self.bg = "#141a10"             # 창 바탕색 / 테두리색 (apply_style가 스킨 색으로 바꿈). 바탕은 paintEvent가 직접 칠함
        self.line = "#2f3d27"
        self.game = Game({}, clock=lambda: time.time())      # 게임 상태와 규칙 (화면과 분리)
        total, self.settings, farm = load()
        self.load_note = store.last_load_note      # 저장 파일을 되살렸거나 새로 시작했으면 켠 뒤 한 번 알려 줌
        self.load_box = None
        self.game.farm = farm
        self.game.total = total
        if farm["skin"] not in SKIN_BY_ID:
            farm["skin"] = SKINS[0]["id"]
        if farm["font"] not in FONT_BY_ID:
            farm["font"] = FONTS[0]["id"]
        self._dirty = True
        self._unsaved = False
        self.normal_h = 0               # 기본 / 미니 화면 고정 높이 (모든 글꼴로 재서 가장 큰 값, 시작할 때 한 번 정함)
        self.mini_h = 0
        self._last_pos = None
        self._press = None              # 마우스를 누른 자리 (창 끌기 / 클릭 구분용)
        self._dragging = False
        self.settings_win = None
        self.shop_win = None
        self.gacha_win = None
        self.levels_win = None
        self.crop_win = None
        self.notice_win = None
        self.update_win = None
        self.pv_skin = None             # 상점에서 미리보기 중인 스킨 / 글꼴 (저장 안 함)
        self.pv_font = None
        self.pv_effect = None            # 상점에서 미리보기 중인 효과 (저장 안 함)
        self.mini = bool(self.settings.get("mini", False))     # 미니 화면 (저장됨)
        self.setObjectName("rootmini" if self.mini else "root")

        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(self.settings.get("topmost", False)))
        try:
            self.setWindowIcon(QIcon(resource_path("icon.ico")))
        except Exception:
            pass
        self.setWindowTitle("쌀먹")
        self.setFixedWidth(MINI_W if self.mini else NORMAL_W)
        self.bg_i = 0                                # 배경 애니메이션 지금 프레임
        self.bg_timer = QTimer(self)
        self.bg_timer.setInterval(max(1, 1000 // BG_FPS))
        self.bg_timer.timeout.connect(self.bg_step)
        self.fx_t0 = time.monotonic()               # 효과 애니메이션 기준 시각
        self.fx_timer = QTimer(self)
        self.fx_timer.timeout.connect(self.fx_tick)
        self.assets = AnimalAssets()                 # 동물 그림 (시트 / GIF)
        self.walkers = WalkerManager(self.game, self.assets, self.settings, lambda: self.mini, self.save_now)   # 작업표시줄 동물
        self.build_ui()
        self.sync_animals()
        self.sync_walkers()
        self.apply_style()
        self.restore_pos()
        self.refresh_all()
        self.normal_h, self.mini_h = self.measure_heights()
        self.sync_mini_crops()
        self.refit()

        self.poller = KeyPoller(self.on_press, self.on_click, parent=self)
        self.poller.start()
        self.every(100, self.tick)                 # 초당 횟수 계산, 부스트 시간·끝남 확인
        self.every(33, self.ui_flush)              # 바뀐 화면을 초당 약 30번 이하로 모아서 갱신
        self.every(5000, self.autosave)            # 바뀐 게 있을 때만 저장
        self.updates = UpdateManager(self)         # 새 버전 확인 (켠 뒤 잠시 후 + 주기적으로, ui/windows/update.py)
        app = QApplication.instance()
        if app is not None:                        # 로그오프·시스템 종료 때 창이 닫히지 않고 끝나도 마지막 기록을 저장
            app.aboutToQuit.connect(self.save_on_quit)
            app.commitDataRequest.connect(self.save_on_quit, Qt.DirectConnection)
        if self.load_note:
            QTimer.singleShot(0, self.show_load_note)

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
            "shop": self.open_shop, "gacha": self.open_gacha,
            "notice": self.open_notice, "settings": self.open_settings,
            "minimize": self.showMinimized, "close": self.close,
            "levels": self.open_levels,
        }
        self.normal_page = QWidget()               # 기본 화면
        nl = QVBoxLayout(self.normal_page)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(0)
        self.topbar = TopBar(actions)
        nl.addWidget(self.topbar)
        self.strip = CardStrip()                    # 작물 카드 영역 (휠 / 아래 막대로 좌우로 넘김)
        nl.addWidget(pad(self.strip, 12, 10, 12, 0))
        self.hbar = HBar(self.strip.horizontalScrollBar())
        nl.addWidget(pad(self.hbar, 12, 2, 34, 10))
        self.animals = AnimalStrip(self.game, self.assets)    # 화면 안 동물 줄 (동물이 없어도 자리는 그대로)
        nl.addWidget(pad(self.animals, 12, 0, 12, 6))
        lay.addWidget(self.normal_page)
        self.mini_page = MiniPage(actions["levels"], self.harvest)    # 미니 화면
        lay.addWidget(self.mini_page)
        self.normal_page.setVisible(not self.mini)
        self.mini_page.setVisible(self.mini)
        self.clear_backgrounds()
        self.fx = EffectOverlay(self)               # 모든 위젯 위에 겹치는 효과 (비, 눈)
        self.place_fx()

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

    def look_ids(self):
        """지금 화면에 입힐 (스킨, 글꼴): 미리보기 중이면 그것, 아니면 고른 것"""
        farm = self.game.farm
        return self.pv_skin or farm["skin"], self.pv_font or farm["font"]

    def apply_style(self):
        skin, font = self.look_ids()
        self.setStyleSheet(build_stylesheet(skin, font))
        apply_look(tip_stylesheet(skin, font))      # 말풍선 창은 따로 입힘
        c = skin_colors(skin)
        self.bg, self.line = c["BG"], c["LINE"]
        self.bg_i = 0
        self.sync_bg()
        self.sync_fx()
        self.update()
        self.hbar.set_colors(c["LINE"], c["HOT"])
        self.mini_page.set_look(c, font)
        for w in self.popups():
            w.update()                              # 별도 창들의 바탕·테두리 색
        QTimer.singleShot(0, self.refit)           # 글꼴이 바뀌면 높이가 달라질 수 있어 다시 맞춤

    def bg_kind(self):
        return "mini" if self.mini else "normal"

    def bg_pixmap(self):
        """지금 그릴 배경 그림 한 장 (창 크기에 맞춤). 그림이 없는 스킨이면 None. 애니메이션을 끄면 첫 장으로 고정."""
        w, h = self.width(), self.height()
        if not self.mini:
            w, h = w - 2, h - 2                      # 둘레 테두리 1px 안쪽
        frames = ART.frames(self.look_ids()[0], self.bg_kind(), w, h)
        if not frames:
            return None
        if not self.settings.get("bg_anim", True):
            return frames[0]
        return frames[self.bg_i % len(frames)]

    def paintEvent(self, e):
        """창 바탕을 직접 칠합니다. 기본 화면: 네모 + 1px 테두리 / 미니: 테두리 없는 둥근 모서리(바깥은 투명).
        스킨에 배경 그림이 있으면 바탕 색 위에 그림을 깝니다 (카드·버튼 같은 받침은 그 위에 단색으로)."""
        p = QPainter(self)
        try:
            w, h = self.width(), self.height()
            pix = self.bg_pixmap()
            if self.mini:
                path = QPainterPath()
                path.addRoundedRect(QRectF(0, 0, w, h), MINI_RADIUS, MINI_RADIUS)
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(self.bg))
                p.drawPath(path)
                if pix is not None:
                    p.setClipPath(path)
                    p.drawPixmap(0, 0, pix)
            else:
                p.fillRect(0, 0, w, h, QColor(self.line))
                p.fillRect(1, 1, w - 2, h - 2, QColor(self.bg))
                if pix is not None:
                    p.drawPixmap(1, 1, pix)
        finally:
            p.end()

    # ----- 배경 애니메이션: 그림이 여러 장이고, 설정이 켜져 있고, 최소화가 아닐 때만 돕니다 -----
    def bg_should_run(self):
        if not self.settings.get("bg_anim", True) or self.isMinimized() or not self.isVisible():
            return False
        return ART.count(self.look_ids()[0], self.bg_kind()) > 1

    def sync_bg(self):
        run = self.bg_should_run()
        if run and not self.bg_timer.isActive():
            self.bg_timer.start()
        elif not run and self.bg_timer.isActive():
            self.bg_timer.stop()

    def bg_step(self):
        if not self.bg_should_run():
            self.bg_timer.stop()
            return
        self.bg_i = (self.bg_i + 1) % 100000
        self.update()

    def set_bg_anim(self, on):
        self.settings["bg_anim"] = bool(on)
        self.bg_i = 0
        self.sync_bg()
        self.update()
        self.save_now()
        self.refresh_settings()

    # ----- 효과 (비, 눈): 창의 모든 위젯 위에 겹쳐 그림. 산 효과 중 켜 둔 것 + 상점 미리보기 -----
    def place_fx(self):
        """효과 위젯을 창 안쪽(기본: 테두리 1px 안, 미니: 창 전체)에 맞추고 맨 위로 올립니다."""
        w, h = self.width(), self.height()
        if self.mini:
            self.fx.setGeometry(0, 0, w, h)
        else:
            self.fx.setGeometry(1, 1, max(0, w - 2), max(0, h - 2))
        self.fx.raise_()

    def fx_picks(self):
        """묶음마다 켜진 효과 하나 {group: id 또는 None} (저장된 선택 + 산 효과만)"""
        return pick_map(EFFECTS, self.game.farm.get("effects", []), self.settings.get("effect_pick"),
                        self.settings.get("effect_on"))

    def effect_on(self, eid):
        e = EFFECT_BY_ID.get(eid)
        return bool(e) and self.fx_picks().get(e["group"]) == eid

    def fx_ids(self):
        return active_effects(EFFECTS, self.game.farm.get("effects", []), self.settings.get("effect_pick"),
                              self.settings.get("effect_on"), self.pv_effect)

    def store_fx_pick(self, eid, on):
        """eid를 켜거나 끕니다. 켜면 같은 묶음의 다른 효과는 꺼집니다 (둘 중 하나만)."""
        picks = self.fx_picks()
        group = EFFECT_BY_ID[eid]["group"]
        if on:
            picks[group] = eid
        elif picks.get(group) == eid:
            picks[group] = None
        self.settings["effect_pick"] = picks
        self.settings.pop("effect_on", None)           # 예전 방식(효과별 켜짐)은 더 안 씀

    def fx_pixmaps(self):
        """지금 그릴 효과 그림들 (보이는 효과마다 현재 프레임 한 장, 창 크기에 맞춤)"""
        w, h = self.fx.width(), self.fx.height()
        t = time.monotonic() - self.fx_t0
        out = []
        for eid in self.fx_ids():
            e = EFFECT_BY_ID[eid]
            frames = ART.frames(eid, self.bg_kind(), w, h, effect_folder(e))
            if frames:
                out.append(frames[frame_index(t, e["fps"], len(frames))])
        return out

    def sync_fx(self):
        """움직이는 효과가 있고, 창이 보이고(최소화가 아님) 있을 때만 타이머를 돌립니다."""
        fps = []
        if self.isVisible() and not self.isMinimized():
            kind = self.bg_kind()
            for eid in self.fx_ids():
                e = EFFECT_BY_ID[eid]
                if ART.count(eid, kind, effect_folder(e)) > 1:
                    fps.append(e["fps"])
        if fps:
            self.fx_timer.setInterval(timer_ms(fps))
            if not self.fx_timer.isActive():
                self.fx_timer.start()
        elif self.fx_timer.isActive():
            self.fx_timer.stop()
        self.fx.update()

    def fx_tick(self):
        if self.isMinimized() or not self.isVisible():
            self.fx_timer.stop()
            return
        self.fx.update()

    # ----- 미니 작물 칸 보이기: 자동 수확이 있을 때만 끌 수 있음 (창 크기는 그대로) -----
    def mini_crops_can_hide(self):
        return bool(self.game.farm.get("auto"))

    def mini_crops_shown(self):
        return not (self.mini_crops_can_hide() and not self.settings.get("mini_crops", True))

    def sync_mini_crops(self):
        self.mini_page.set_crops_shown(self.mini_crops_shown())

    def set_mini_crops(self, on):
        if not self.mini_crops_can_hide():
            return
        self.settings["mini_crops"] = bool(on)
        self.sync_mini_crops()
        self.save_now()
        self.refresh_settings()

    def set_effect_on(self, eid, on):
        if eid not in EFFECT_BY_ID:
            return
        self.store_fx_pick(eid, bool(on))
        self.sync_fx()
        self.save_now()
        self.refresh_settings()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.place_fx()

    def changeEvent(self, e):
        if e.type() == QEvent.WindowStateChange:
            self.sync_bg()
            self.sync_fx()
        super().changeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self.sync_bg()
        self.sync_fx()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.sync_bg()
        self.sync_fx()

    def measure_heights(self):
        """설치된 글꼴을 하나씩 입혀 보며 기본 화면과 미니 화면의 높이를 재서 각각 가장 큰 값을 돌려줍니다 (못 재면 0).
        끝나면 원래 모양으로 되돌립니다."""
        skin = self.look_ids()[0]
        colors = skin_colors(skin)
        best_normal = best_mini = 0
        crops_were = self.mini_page.crops_on
        self.mini_page.set_crops_shown(True)               # 미니 높이는 작물 칸이 있는 때를 기준으로 고정 (칸을 숨겨도 같은 크기)
        for f in FONTS:
            if not f["ok"]:
                continue
            self.setStyleSheet(build_stylesheet(skin, f["id"]))
            self.mini_page.set_look(colors, f["id"])          # 미니는 시계·총합계 자리 높이를 글꼴로 정함
            for page in (self.normal_page, self.mini_page):
                page.ensurePolished()
                page.layout().invalidate()
                page.layout().activate()
            try:
                best_normal = max(best_normal, int(self.normal_page.sizeHint().height()))
                best_mini = max(best_mini, int(self.mini_page.sizeHint().height()))
            except Exception:
                continue
        font = self.look_ids()[1]
        self.setStyleSheet(build_stylesheet(skin, font))
        self.mini_page.set_look(colors, font)
        self.mini_page.set_crops_shown(crops_were)
        # 기본 화면은 둘레 테두리 1px씩(+2), 미니는 테두리 없음
        return (best_normal + 2 if best_normal else 0), best_mini

    def refit(self):
        """창 높이를 정합니다. 글꼴이 바뀌어도 화면(기본 / 미니)마다 같은 고정 높이. 너비는 고정."""
        lay = self.layout()
        lay.activate()
        h = pick_height(lay.sizeHint().height(), self.mini_h if self.mini else self.normal_h)
        if h > 100 and h != self.height():
            self.setFixedHeight(h)

    def refresh_all(self):
        """보이는 화면(기본/미니)만 전부 새로 그립니다."""
        if self.mini:
            self.mini_page.update_clock()
            self.mini_page.update_boosts(self.game)
            self.mini_page.update_total(self.game)
        else:
            self.topbar.update_total(self.game)
            self.topbar.update_cps(self.game)
            self.topbar.update_boosts(self.game)
        self.refresh_farm()

    def refresh_farm(self):
        crops = self.game.farm["crops"]
        if self.mini:
            if self.mini_page.cell_ids() != [st["id"] for st in crops]:      # 작물이 늘거나 초기화됐을 때만 칸을 새로 만듦
                self.mini_page.rebuild(crops)
            self.mini_page.update_top(self.game)
            self.mini_page.refresh(crops, self.game.harvest_coins)
            self.refresh_popups()
            return
        if self.strip.card_ids() != [st["id"] for st in crops]:      # 작물이 늘거나 초기화됐을 때만 카드를 새로 만듦
            self.strip.rebuild(crops, self.harvest, self.name_click)
        self.topbar.update_top(self.game)
        self.strip.refresh(crops, self.game.harvest_coins)
        self.refresh_popups()

    def name_click(self, crop_id):
        self.open_crop_info(crop_id)

    # ----- 게임 동작 -----
    def harvest(self, name):
        if self.game.harvest(name) is None:
            return
        self._unsaved = True
        self.refresh_farm()

    def handle_expired(self):
        """시간이 다 돼 끝난 부스트가 있으면 화면을 고칩니다 (상점의 '사용 중' 표시도)."""
        done = self.game.pop_expired()
        if done:
            self.update_boosts()
            self.refresh_shop()
            if "lboost" in done:
                self.refresh_gacha(True)            # 레벨 부스터가 끝나면 뽑기 창의 '사용 중' 표시도

    # ----- 상점 -----
    def open_shop(self):
        if self.shop_win is None:
            self.shop_win = ShopWindow(self)
        w = self.shop_win
        if w.isVisible():
            w.raise_()
            w.activateWindow()
            w.refresh()
            return
        w.move(self.x() + 60, self.y() + 60)
        w.refresh()
        w.show()
        w.raise_()
        w.activateWindow()

    def popups(self):
        """만들어 둔 별도 창들 (열려 있든 닫혀 있든)"""
        return [w for w in (self.shop_win, self.gacha_win, self.levels_win, self.crop_win, self.notice_win,
                            self.settings_win, self.update_win) if w is not None]

    def refresh_popups(self):
        """열려 있는 별도 창을 지금 상태에 맞춥니다 (코인·보석 숫자, 살 수 있는지, 레벨 표, 작물 표)."""
        self.refresh_shop()
        self.refresh_gacha()
        if self.levels_win is not None and self.levels_win.isVisible():
            self.levels_win.refresh()
        if self.crop_win is not None and self.crop_win.isVisible():
            self.crop_win.refresh()

    # ----- 레벨 표 / 작물 정보 / 공지 -----
    def show_popup(self, w, dx):
        """별도 창을 보여 줍니다. 이미 열려 있으면 앞으로, 아니면 기본 화면 옆에서 시작."""
        if w.isVisible():
            w.raise_()
            w.activateWindow()
            return
        w.move(self.x() + dx, self.y() + dx)
        w.show()
        w.raise_()
        w.activateWindow()

    def open_levels(self):
        if self.levels_win is None:
            self.levels_win = LevelsWindow(self)
        w = self.levels_win
        w.refresh(first=not w.isVisible())          # 처음 열 때 현재 레벨 줄이 보이는 자리로
        self.show_popup(w, 80)

    def open_crop_info(self, name):
        if self.crop_win is None:
            self.crop_win = CropInfoWindow(self)
        w = self.crop_win
        w.show_crop(name)                           # 다른 작물을 누르면 내용만 바뀜
        self.show_popup(w, 100)

    def open_notice(self):
        if self.notice_win is None:
            self.notice_win = NoticeWindow(self)
        w = self.notice_win
        w.refresh()                                 # 열 때마다 파일을 다시 읽음
        self.show_popup(w, 70)

    # ----- 뽑기 -----
    def open_gacha(self):
        if self.gacha_win is None:
            self.gacha_win = GachaWindow(self)
        w = self.gacha_win
        if w.isVisible():
            w.raise_()
            w.activateWindow()
            w.refresh(True)
            return
        w.move(self.x() + 80, self.y() + 80)
        w.refresh(True)
        w.show()
        w.raise_()
        w.activateWindow()

    def refresh_gacha(self, force=False):
        if self.gacha_win is not None and self.gacha_win.isVisible():
            self.gacha_win.refresh(force)

    def refresh_shop(self):
        """열려 있는 상점 창을 지금 상태에 맞춥니다 (코인 숫자, 살 수 있는지, 사용 중 표시)."""
        if self.shop_win is not None and self.shop_win.isVisible():
            self.shop_win.refresh()

    def shop_closed(self):
        """상점 창이 닫히면 미리보기도 끝납니다."""
        self.end_preview()

    def buy(self, act, arg=None):
        """상점에서 코인으로 사기. 규칙은 Game.buy, 여기서는 화면 반영과 저장."""
        ok = self.game.buy(act, arg)
        self.handle_expired()
        if not ok:
            self.refresh_shop()
            return
        if self.shop_win is not None:
            self.shop_win.bought(act, arg)
        if act == "skin":
            self.set_skin(arg)                   # 사면 바로 적용 (미리보기도 끝남)
        elif act == "font":
            self.set_font(arg)
        elif act == "effect":
            self.set_effect_on_quiet(arg)        # 사면 바로 켜짐 (미리보기도 끝남)
        elif act == "auto":
            self.sync_mini_crops()               # 자동 수확을 사면 미니 작물 칸 켜고 끄기가 풀림
            self.refresh_settings()
        elif act == "boost":
            self.update_boosts()
        self._unsaved = True
        self._dirty = True
        self.refresh_farm()                      # 작물 카드, 코인, 상점 줄도 같이 고침
        self.refresh_settings()
        self.save_now()

    def set_effect_on_quiet(self, eid):
        """산 효과를 바로 켭니다 (같은 묶음에서 켜져 있던 효과는 꺼짐). 미리보기도 끝."""
        self.store_fx_pick(eid, True)
        if self.pv_effect == eid:
            self.pv_effect = None
        self.sync_fx()

    def preview(self, act, arg):
        """안 산 스킨·글꼴을 잠깐 입혀 봅니다. 저장하지 않고, 상점을 닫으면 원래대로 돌아옵니다."""
        farm = self.game.farm
        if act == "skin" and arg in SKIN_BY_ID and arg not in farm["skins"]:
            self.pv_skin = arg
        elif act == "font" and arg in FONT_BY_ID and FONT_BY_ID[arg]["ok"] and arg not in farm["fonts"]:
            self.pv_font = arg
        elif act == "effect" and arg in EFFECT_BY_ID and arg not in farm.get("effects", []):
            self.pv_effect = arg
            self.sync_fx()
            self.refresh_shop()
            return
        else:
            return
        self.apply_style()
        self.refresh_shop()

    def end_preview(self):
        if self.pv_skin is None and self.pv_font is None and self.pv_effect is None:
            return
        self.pv_skin = None
        self.pv_font = None
        self.pv_effect = None
        self.apply_style()                       # (효과도 apply_style 안에서 같이 맞춤)
        self.refresh_shop()

    def refresh_settings(self):
        if self.settings_win is not None and self.settings_win.isVisible():
            self.settings_win.refresh()

    def update_boosts(self):
        if self.mini:
            self.mini_page.update_boosts(self.game)
        else:
            self.topbar.update_boosts(self.game)

    # ----- 키 입력 (KeyPoller가 부름) -----
    def on_press(self, n, now):
        self.game.press(n, now)                # 총 횟수, 경험치(레벨 부스터 중이면 배로), 작물 성장
        self.handle_expired()
        self._dirty = True
        self._unsaved = True

    def on_click(self):
        if self.game.click(time.time()):       # 클릭 보석
            self._dirty = True
            self._unsaved = True

    def tick(self):
        self.game.update_cps(time.time())
        if self.mini:
            self.mini_page.update_clock()
        else:
            self.topbar.update_cps(self.game)
        self.handle_expired()
        self.update_boosts()

    def ui_flush(self):
        """키를 눌러 바뀐 화면을 초당 약 30번 이하로 모아서 갱신합니다."""
        if self._dirty:
            self._dirty = False
            if self.mini:
                self.mini_page.update_total(self.game)
            else:
                self.topbar.update_total(self.game)
            self.refresh_farm()

    # ----- 화면 안 동물 -----
    def sync_animals(self):
        """켜 둔 동물(data.json의 animal_on)을 기본 화면 동물 줄에 맞춥니다. 줄을 끄면 동물만 사라지고 창 크기는 그대로."""
        want = list(self.game.farm["animal_on"]) if self.settings.get("show_strip", True) else []
        self.animals.sync(want)

    def set_strip(self, on):
        self.settings["show_strip"] = bool(on)
        self.sync_animals()
        self.save_now()
        self.refresh_settings()

    # ----- 작업표시줄 동물 -----
    def sync_walkers(self):
        """작업표시줄 동물(data.json의 walk_on)을 현재 화면(기본/미니)의 켜기 설정과 고른 모니터에 맞춥니다."""
        self.walkers.sync()

    def set_walk(self, key, on):
        """key: 'walk_normal'(기본 화면) / 'walk_mini'(미니 버전)"""
        self.settings[key] = bool(on)
        self.sync_walkers()
        self.save_now()
        self.refresh_settings()

    # ----- 기본 화면 <-> 미니 화면 -----
    def set_mode(self, mini):
        """미니 화면 켜기/끄기. 화면마다 창 위치를 따로 기억합니다."""
        if mini == self.mini:
            return
        self.save_now()                          # 지금 화면의 창 위치를 먼저 저장
        self.mini = mini
        self.settings["mini"] = mini
        hide_all()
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
        self.refresh_all()
        self.save_now()
        self.refresh_settings()

    # ----- 설정 (임시 창) / 스킨 / 글꼴 / 항상 위 -----
    def open_settings(self):
        if self.settings_win is None:
            self.settings_win = SettingsWindow(self)
        w = self.settings_win
        w.refresh()
        self.show_popup(w, 60)

    def do_reset(self):
        """기록 초기화 (확인은 설정 창에서 받음). 타자 수, 코인, 작물, 스킨 등을 처음으로. 항상 위, 창 위치 같은 창 설정은 그대로."""
        self.game.reset()                       # 총 횟수, 최고 기록, 농장, 부스트를 처음으로
        self.pv_skin = None
        self.pv_font = None
        self.pv_effect = None
        self.settings.pop("mini_crops", None)    # 자동 수확이 없어지므로 미니 작물 칸은 다시 보임 (기본값)
        if self.gacha_win is not None:
            self.gacha_win.result = None
            self.gacha_win.dex_msg = ""
        self.apply_style()                      # 스킨·글꼴이 기본으로 돌아옴
        self.sync_mini_crops()
        self.sync_animals()                     # 동물은 다 없어짐
        self.sync_walkers()
        self.update_boosts()
        self._dirty = True
        self.refresh_all()                      # 작물 카드, 숫자, 열려 있는 상점·뽑기·표 창도 같이 (없어진 작물 창은 닫힘)
        self.refresh_settings()
        self.save_now()

    # ----- 저장 데이터 내보내기 / 불러오기 -----
    def export_data(self, path):
        """지금 기록을 파일로 내보냅니다. 성공하면 None, 실패하면 이유 글."""
        self.save_now()
        return write_export(path, self.game.total, self.settings, self.game.farm)

    def import_data(self, total, imported, farm):
        """확인을 마친 기록으로 바꿉니다 (parse_import 결과). 창 위치, 항상 위, 미니, 모니터 설정은 지금 값을 유지합니다."""
        new_settings = merge_settings(self.settings, imported)
        self.settings.clear()                       # 같은 dict를 그대로 써야 걷는 동물 쪽도 새 값을 봅니다
        self.settings.update(new_settings)
        g = self.game
        g.total = total
        g.best = 0
        g.recent.clear()
        g.farm = farm
        g.boost = None
        g.lboost = None
        self.pv_skin = None
        self.pv_font = None
        self.pv_effect = None
        if self.gacha_win is not None:
            self.gacha_win.result = None
            self.gacha_win.dex_msg = ""
        self.apply_style()
        self.sync_mini_crops()
        self.sync_animals()
        self.sync_walkers()
        self.update_boosts()
        self._dirty = True
        self.refresh_all()
        self.refresh_settings()
        self.save_now()

    def set_skin(self, skin_id):
        """산 스킨을 적용합니다 (미리보기 중이었으면 그것도 끝)."""
        changed = self.game.select_skin(skin_id)
        if changed is None:
            return
        was_preview = self.pv_skin is not None
        self.pv_skin = None
        if not changed and not was_preview:
            return
        self.apply_style()
        self.refresh_shop()
        self.refresh_settings()
        self.save_now()

    def set_font(self, font_id):
        """산 글꼴을 적용합니다 (미리보기 중이었으면 그것도 끝)."""
        changed = self.game.select_font(font_id)
        if changed is None:
            return
        was_preview = self.pv_font is not None
        self.pv_font = None
        if not changed and not was_preview:
            return
        self.apply_style()
        self.refresh_shop()
        self.refresh_settings()
        self.save_now()

    def set_topmost(self, on):
        self.settings["topmost"] = bool(on)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(on))
        self.show()                            # 플래그를 바꾸면 창이 숨겨져서 다시 보여 줌
        self._unsaved = True
        self.refresh_settings()

    # ----- 마우스: 빈 곳을 끌면 창 이동, 거의 안 움직이면 클릭 / 휠: 작물 카드 좌우 / 우클릭: 메뉴 -----
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint()
            self._dragging = False
            e.accept()
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._press is not None and not self._dragging and e.buttons() & Qt.LeftButton:
            if (e.globalPosition().toPoint() - self._press).manhattanLength() > DRAG_START:
                self._dragging = True
                h = self.windowHandle()
                if h is not None:
                    h.startSystemMove()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._press is not None and not self._dragging:
            w = self.childAt(e.position().toPoint())
            while w is not None and w is not self:      # 클릭할 수 있게 표시된 위젯(이름, 레벨 표시)이면 동작 실행
                action = getattr(w, "click_action", None)
                if action is not None:
                    action()
                    break
                w = w.parentWidget()
        self._press = None
        self._dragging = False
        super().mouseReleaseEvent(e)

    def wheelEvent(self, e):
        direction = -1 if e.angleDelta().y() > 0 else 1
        if self.mini:                       # 미니: 작물 칸을 한 줄씩 위아래로
            self.mini_page.scroll(direction)
        else:
            self.strip.scroll_units(direction)
        e.accept()

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        menu.addAction("설정", self.open_settings)
        if self.mini:
            menu.addAction("기본 화면으로", lambda: self.set_mode(False))
        else:
            menu.addAction("미니 모드로", lambda: self.set_mode(True))
        menu.addAction("종료", self.close)
        menu.exec(e.globalPos())

    # ----- 위치 / 저장 -----
    def pos_key(self):
        return "qt_mini_pos" if self.mini else "qt_pos"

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

    def save_now(self):
        """지금 기록을 저장합니다. 실패하면 '안 저장됨' 표시를 그대로 두어 자동 저장이 다시 시도합니다. 성공하면 True."""
        p = self.pos()
        self._last_pos = (p.x(), p.y())
        self.settings[self.pos_key()] = [p.x(), p.y()]
        ok = save(self.game.total, self.settings, self.game.farm)
        self._unsaved = not ok
        return ok

    def autosave(self):
        p = self.pos()
        if self._unsaved or self._last_pos != (p.x(), p.y()):
            self.save_now()

    def save_on_quit(self, *_):
        """프로그램이 끝날 때(로그오프·종료 포함) 저장하지 않은 것이 있으면 저장합니다. 창을 닫으며 이미 저장했으면 하지 않음."""
        try:
            self.autosave()
        except Exception:
            pass

    def show_load_note(self):
        """저장 파일을 백업에서 되살렸거나 깨진 파일을 남겨 두고 새로 시작했을 때, 켠 뒤 한 번 알려 줍니다 (기다리지 않는 안내 상자)."""
        if not self.load_note:
            return
        box = QMessageBox(QMessageBox.Information, "저장 파일 안내", self.load_note, QMessageBox.Ok, self)
        box.setAttribute(Qt.WA_DeleteOnClose, True)
        self.load_box = box
        self.load_note = ""
        box.open()

    def restart_for_update(self, exe):
        """업데이트로 exe를 바꾼 뒤: 저장하고, 새 exe를 띄우고, 이 프로그램은 끝냄 (새 exe는 이 프로세스가 끝나기를 기다렸다가 켜짐)"""
        self.save_now()
        try:
            updater.restart(exe)
        except Exception:
            pass                                   # 파일은 이미 바뀌었으므로 다음에 직접 켜면 새 버전
        self.close()

    def closeEvent(self, e):
        self.save_now()
        self.walkers.shutdown()                  # 동물 창이 남아 있으면 프로그램이 안 끝남
        for w in self.popups():
            w.close()
        super().closeEvent(e)
        QApplication.quit()
