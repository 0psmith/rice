"""쌀먹 Qt - 창 바탕: 바탕색·테두리, 스킨 배경 그림(애니메이션), 모든 위젯 위에 겹치는 효과(비, 눈).
MainWindow 가 paintEvent 에서 paint()를 부르고, 스킨·설정·창 상태가 바뀌면 sync()를 부릅니다.
어떤 효과를 보일지와 프레임 번호는 view/effects.py 가 계산하고, 켜 둔 효과·미리보기는 controller 가 압니다."""
import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath

from ssalmeok.core.balance.cosmetics import EFFECT_BY_ID
from ssalmeok.ui.theme.consts import BG_FPS, MINI_RADIUS
from ssalmeok.ui.theme.fx import EffectOverlay
from ssalmeok.ui.theme.skinart import ART, effect_folder, frame_key
from ssalmeok.view.effects import frame_index, timer_ms


class Backdrop(QObject):
    """배경 그림은 그림이 여러 장이고 설정이 켜져 있고 창이 보일 때만, 효과는 움직이는 효과가 있고 창이 보일 때만 타이머를 돌립니다."""

    def __init__(self, win, ctl):
        """win: MainWindow (mini, bg, line, 크기) / ctl: controller (look_ids, fx_ids, 설정)"""
        super().__init__(win)
        self.win = win
        self.ctl = ctl
        self.bg_i = 0                                # 배경 애니메이션 지금 프레임
        self.bg_timer = QTimer(self)
        self.bg_timer.setInterval(max(1, 1000 // BG_FPS))
        self.bg_timer.timeout.connect(self.bg_step)
        self.fx_t0 = time.monotonic()               # 효과 애니메이션 기준 시각
        self.fx_timer = QTimer(self)
        self.fx_timer.timeout.connect(self.fx_tick)
        self.fx = EffectOverlay(win, self)          # 모든 위젯 위에 겹치는 효과 (비, 눈)
        self.place()

    @property
    def mini(self):
        return self.win.mini

    def kind(self):
        return "mini" if self.win.mini else "normal"

    def shown(self):
        return self.win.isVisible() and not self.win.isMinimized()

    def sync(self):
        """지금 스킨·설정·창 상태에 맞게 타이머를 켜고 끄고 다시 그립니다."""
        self.sync_bg()
        self.sync_fx()
        self.win.update()

    def bg_size(self):
        """배경 그림 크기: 기본 화면은 둘레 테두리 1px 안쪽, 미니는 창 전체"""
        w, h = self.win.width(), self.win.height()
        return (w, h) if self.win.mini else (w - 2, h - 2)

    def pin_art(self):
        """지금 그리는 배경·효과 그림을 캐시가 지우지 않게 알려 줍니다 (그리는 도중 다른 그림 때문에 지워지지 않게)."""
        kind = self.kind()
        keys = [frame_key(self.ctl.look_ids()[0], kind, *self.bg_size())]
        fw, fh = self.fx.width(), self.fx.height()
        for eid in self.ctl.fx_ids():
            keys.append(frame_key(eid, kind, fw, fh, effect_folder(EFFECT_BY_ID[eid])))
        ART.pin("backdrop", keys)

    # ----- 바탕 / 배경 그림 -----
    def bg_pixmap(self):
        """지금 그릴 배경 그림 한 장 (창 크기에 맞춤). 그림이 없는 스킨이면 None. 애니메이션을 끄면 첫 장으로 고정."""
        w, h = self.bg_size()
        frames = ART.frames(self.ctl.look_ids()[0], self.kind(), w, h)
        if not frames:
            return None
        if not self.ctl.switch("bg_anim"):
            return frames[0]
        return frames[self.bg_i % len(frames)]

    def paint(self):
        """창 바탕을 칠합니다. 기본 화면: 네모 + 1px 테두리 / 미니: 테두리 없는 둥근 모서리(바깥은 투명).
        스킨에 배경 그림이 있으면 바탕 색 위에 그림을 깝니다 (카드·버튼 같은 받침은 그 위에 단색으로)."""
        win = self.win
        self.pin_art()
        p = QPainter(win)
        try:
            w, h = win.width(), win.height()
            pix = self.bg_pixmap()
            if win.mini:
                path = QPainterPath()
                path.addRoundedRect(QRectF(0, 0, w, h), MINI_RADIUS, MINI_RADIUS)
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(win.bg))
                p.drawPath(path)
                if pix is not None:
                    p.setClipPath(path)
                    p.drawPixmap(0, 0, pix)
            else:
                p.fillRect(0, 0, w, h, QColor(win.line))
                p.fillRect(1, 1, w - 2, h - 2, QColor(win.bg))
                if pix is not None:
                    p.drawPixmap(1, 1, pix)
        finally:
            p.end()

    def sync_bg(self):
        run = (self.ctl.switch("bg_anim") and self.shown()
               and ART.count(self.ctl.look_ids()[0], self.kind()) > 1)
        if run and not self.bg_timer.isActive():
            self.bg_timer.start()
        elif not run and self.bg_timer.isActive():
            self.bg_timer.stop()

    def bg_step(self):
        self.sync_bg()
        if self.bg_timer.isActive():
            self.bg_i = (self.bg_i + 1) % 100000
            self.win.update()

    # ----- 효과 -----
    def place(self):
        """효과 위젯을 창 안쪽(기본: 테두리 1px 안, 미니: 창 전체)에 맞추고 맨 위로 올립니다."""
        w, h = self.win.width(), self.win.height()
        if self.win.mini:
            self.fx.setGeometry(0, 0, w, h)
        else:
            self.fx.setGeometry(1, 1, max(0, w - 2), max(0, h - 2))
        self.fx.raise_()

    def fx_pixmaps(self):
        """지금 그릴 효과 그림들 (보이는 효과마다 현재 프레임 한 장, 창 크기에 맞춤)"""
        self.pin_art()
        w, h = self.fx.width(), self.fx.height()
        t = time.monotonic() - self.fx_t0
        out = []
        for eid in self.ctl.fx_ids():
            e = EFFECT_BY_ID[eid]
            frames = ART.frames(eid, self.kind(), w, h, effect_folder(e))
            if frames:
                out.append(frames[frame_index(t, e["fps"], len(frames))])
        return out

    def sync_fx(self):
        fps = []
        if self.shown():
            for eid in self.ctl.fx_ids():
                e = EFFECT_BY_ID[eid]
                if ART.count(eid, self.kind(), effect_folder(e)) > 1:
                    fps.append(e["fps"])
        if fps:
            self.fx_timer.setInterval(timer_ms(fps))
            if not self.fx_timer.isActive():
                self.fx_timer.start()
        elif self.fx_timer.isActive():
            self.fx_timer.stop()
        self.fx.update()

    def fx_tick(self):
        if not self.shown():
            self.fx_timer.stop()
            return
        self.fx.update()
