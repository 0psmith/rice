"""쌀먹 Qt - 창 바탕: 바탕색·테두리, 스킨 배경 그림(애니메이션), 모든 위젯 위에 겹치는 효과(비, 눈).
MainWindow 가 paintEvent 에서 paint()를 부르고, 스킨·설정·창 상태가 바뀌면 sync()를 부릅니다.
어떤 효과를 보일지와 프레임 번호는 view/effects.py 가 계산하고, 켜 둔 효과·미리보기는 controller 가 압니다.
배경과 효과는 타이머 하나(둘 중 빠른 쪽 간격)로 움직이고, 어느 한쪽 프레임이 실제로 바뀐 때만 창을 다시 그립니다.
(효과 위젯은 투명해서 효과만 고쳐도 창 전체를 다시 그리게 됩니다. 따로 돌리면 둘의 초당 프레임을 더한 만큼 그림)"""
import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath

from ssalmeok.core.balance.cosmetics import EFFECT_BY_ID
from ssalmeok.ui.theme.consts import BG_FPS, MINI_RADIUS, NORMAL_RADIUS
from ssalmeok.ui.theme.fx import EffectOverlay
from ssalmeok.ui.theme.skinart import ART, effect_folder, frame_key
from ssalmeok.view.effects import frame_index, timer_ms


def inner_path(w, h):
    """기본 화면 테두리(1px) 안쪽의 둥근 모양 (창 좌표). 배경 그림·효과는 이 안에만 그림"""
    path = QPainterPath()
    path.addRoundedRect(QRectF(1, 1, max(0, w - 2), max(0, h - 2)), NORMAL_RADIUS - 1, NORMAL_RADIUS - 1)
    return path


class Backdrop(QObject):
    """배경 그림은 그림이 여러 장이고 설정이 켜져 있고 창이 보일 때만, 효과는 움직이는 효과가 있고 창이 보일 때만 움직입니다.
    둘 중 하나라도 움직이면 타이머(timer)를 돌리고, 둘 다 멈추면 타이머도 멈춥니다."""

    def __init__(self, win, ctl):
        """win: MainWindow (mini, bg, line, 크기) / ctl: controller (look_ids, fx_ids, 설정)"""
        super().__init__(win)
        self.win = win
        self.ctl = ctl
        self.clock = time.monotonic                  # 시계 (테스트에서 바꿔 넣음)
        self.bg_i = 0                                # 배경 애니메이션 지금 프레임
        self.bg_on = False                           # 배경 그림이 움직이는 중인지
        self.bg_due = 0.0                            # 배경 다음 프레임으로 넘길 시각
        self.fx_t0 = self.clock()                    # 효과 애니메이션 기준 시각
        self.fx_moving = ()                          # 움직이는 효과들: (id, 초당 프레임, 프레임 수)
        self.fx_seen = ()                            # 지난번에 본 효과 프레임 번호들 (바뀐 때만 다시 그림)
        self.timer = QTimer(self)                    # 배경·효과 공용 타이머
        self.timer.timeout.connect(self.tick)
        self.fx = EffectOverlay(win, self)          # 모든 위젯 위에 겹치는 효과 (비, 눈)
        self.place()

    @property
    def mini(self):
        return self.win.mini

    def kind(self):
        return "mini" if self.win.mini else "normal"

    def shown(self):
        return self.win.isVisible() and not self.win.isMinimized()

    @property
    def fx_on(self):
        """효과가 움직이는 중인지"""
        return bool(self.fx_moving)

    def sync(self):
        """지금 스킨·설정·창 상태에 맞게 타이머를 켜고 끄고 다시 그립니다."""
        self.sync_timer()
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
        """창 바탕을 칠합니다. 기본 화면: 살짝 둥근 모서리 + 1px 테두리 / 미니: 테두리 없는 둥근 모서리. 모서리 바깥은 투명.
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
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(Qt.NoPen)
                outer = QPainterPath()
                outer.addRoundedRect(QRectF(0, 0, w, h), NORMAL_RADIUS, NORMAL_RADIUS)
                p.setBrush(QColor(win.line))
                p.drawPath(outer)
                inner = inner_path(w, h)
                p.setBrush(QColor(win.bg))
                p.drawPath(inner)
                if pix is not None:
                    p.setClipPath(inner)
                    p.drawPixmap(1, 1, pix)
        finally:
            p.end()

    # ----- 공용 타이머 -----
    def sync_timer(self):
        """배경·효과가 움직여야 하는지 다시 보고 타이머를 맞춥니다. 간격은 가장 빠른 쪽(배경 BG_FPS, 효과마다 fps)에 맞춥니다."""
        shown = self.shown()
        kind = self.kind()
        bg = bool(shown and self.ctl.switch("bg_anim") and ART.count(self.ctl.look_ids()[0], kind) > 1)
        moving = []
        if shown:
            for eid in self.ctl.fx_ids():
                e = EFFECT_BY_ID[eid]
                n = ART.count(eid, kind, effect_folder(e))
                if n > 1:
                    moving.append((eid, e["fps"], n))
        now = self.clock()
        if bg and not self.bg_on:
            self.bg_due = now + 1.0 / BG_FPS          # 멈췄던 자리(bg_i)에서 한 프레임 뒤부터 다시
        self.bg_on = bg
        self.fx_moving = tuple(moving)
        fps = [f for _, f, _ in moving] + ([BG_FPS] if bg else [])
        if not fps:
            if self.timer.isActive():
                self.timer.stop()
            return
        ms = timer_ms(fps)
        if not self.timer.isActive() or self.timer.interval() != ms:
            self.timer.setInterval(ms)
            self.timer.start()
            # 타이머가 프레임 한가운데에서 울리게 효과 기준 시각을 반 칸 당겨 둠 (울리는 때가 조금 흔들려도 프레임을 건너뛰지 않게)
            self.fx_t0 = now - ms / 2000.0
        self.fx_seen = self.fx_frames(now)

    def fx_frames(self, now):
        """움직이는 효과마다 지금 프레임 번호 (fx_pixmaps 와 같은 계산)"""
        t = now - self.fx_t0
        return tuple((eid, frame_index(t, fps, n)) for eid, fps, n in self.fx_moving)

    def tick(self):
        """공용 타이머: 배경은 1/BG_FPS 초마다 한 장씩 넘기고, 효과는 시각으로 프레임을 고릅니다.
        어느 쪽이든 그림이 바뀐 때만 다시 그립니다 (배경이 바뀌면 창 전체, 효과만 바뀌면 효과 위젯)."""
        seen = self.fx_seen
        self.sync_timer()                              # 창을 숨겼거나 설정이 바뀌었으면 멈춤
        if not self.timer.isActive():
            return
        now = self.clock()
        bg_moved = False
        if self.bg_on and now + self.timer.interval() / 2000.0 >= self.bg_due:    # 반 칸 일찍 울려도 넘김
            self.bg_i = (self.bg_i + 1) % 100000
            self.bg_due += 1.0 / BG_FPS
            if self.bg_due <= now:                     # 많이 늦었으면 (컴퓨터가 잠깐 멈춤 등) 지금부터 다시 셈
                self.bg_due = now + 1.0 / BG_FPS
            bg_moved = True
        if bg_moved:
            self.win.update()                          # 효과 위젯도 같이 다시 그려짐
        elif self.fx_seen != seen:
            self.fx.update()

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
        t = self.clock() - self.fx_t0
        out = []
        for eid in self.ctl.fx_ids():
            e = EFFECT_BY_ID[eid]
            frames = ART.frames(eid, self.kind(), w, h, effect_folder(e))
            if frames:
                out.append(frames[frame_index(t, e["fps"], len(frames))])
        return out

    def sync_fx(self):
        """효과만 바뀌었을 때: 타이머를 맞추고 효과를 다시 그립니다."""
        self.sync_timer()
        self.fx.update()
