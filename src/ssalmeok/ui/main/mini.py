"""쌀먹 Qt - 미니 화면 (워치 모양, 이슈 #30): 위 줄 왼쪽 레벨·오른쪽 시계, 가운데 총 횟수, 작물 칸(6열 x 2줄, 넘으면 휠로 한 줄씩),
아래 줄 왼쪽 레벨 부스터(마우스 그림)·오른쪽 작물 부스트(불타는 시계 그림). 부스트 그림은 늘 보이고 꺼져 있으면 흐리게 (글자·규칙은 view/mini.py).
Tk 버전의 build_mini_ui / build_mini_cells / refresh_mini / update_mini_arrows / fit_total_font 자리입니다.
다 자란 칸을 누르면 수확합니다 (클릭 처리는 MainWindow가 함). 게임 상태는 읽기만 합니다.
배경 그림 위에 바로 놓이는 글자(시계, 총 횟수, 레벨, ▲▼, 부스트 남은 시간)는 테두리 글자(OutlineLabel)입니다 (배경 그림 스킨에서만 테두리).
매크로 의심 중에는 맨 위에 작은 빨간 띠(ui/main/macro.py 의 MacroBand)를 띄우고 작물 칸을 빨갛게 덧칠합니다 (set_suspect).
아래 줄 가운데에 숫자 없는 작은 바구니 그림(ui/main/basket_fx.py 의 MiniBasket, 이슈 #56): 담긴 정도에 따라 그림이 바뀌고
꽉 차면 강조색 동그라미 위에 꽉 찬 그림. 누르면 바구니 창."""
import os
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ssalmeok.core.balance.crops import STAGE_NAMES
from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.fmt import fmt
from ssalmeok.paths import resource_path
from ssalmeok.ui.theme.consts import (DIM_OPACITY, FIRE_GIF, IMG_DIR, MINI_ARROW_H, MINI_CELL, MINI_CLOCK_OVERLAP,
                       MINI_CLOCK_TOP, MINI_COLS, MINI_GAP, MINI_PAD, MINI_ROW_H, MINI_ROWS, MINI_TOTAL_PAD, MINI_W,
                       MOUSE_GIF, TABLE_IMG)
from ssalmeok.ui.main.basket_fx import MiniBasket
from ssalmeok.ui.main.flash import AutoFlash, auto_counts
from ssalmeok.ui.main.macro import MINI_TINT_ALPHA, MacroBand, red
from ssalmeok.ui.theme.images import crop_pixmap, get_movie
from ssalmeok.ui.theme.style import font_css, font_spec, qfont
from ssalmeok.ui.widgets.tips import hide_if_within
from ssalmeok.ui.widgets.common import full_text, make_clickable, set_tip
from ssalmeok.ui.widgets.outline import OutlineLabel
from ssalmeok.view.basket import harvest_tip
from ssalmeok.view.mini import FOOT, game_boost_view
from ssalmeok.view.progress import crop_pct, exp_lines

MINI_ICON = 24                  # 아래 줄 부스트 그림 크기 (GIF 원래 크기 그대로, 늘리거나 줄이지 않음)
MINI_FOOT_SIDE = 10             # 아래 줄 좌우 여백
MINI_FOOT_TOP, MINI_FOOT_BOTTOM = 0, 4     # 아래 줄 위·아래 여백 (모서리 둥글기 안쪽에 그림이 들어가고, 창 높이는 예전 그대로)
MINI_TOP_SIDE = 12              # 위 줄(레벨·시계) 좌우 여백
ICON_FILE = {"crop": FIRE_GIF, "level": MOUSE_GIF}


class BoostIcon(QWidget):
    """미니 아래 줄의 부스트 그림 하나 (24x24). 켜져 있으면 움직이는 GIF(상단 바와 같은 QMovie) 그대로,
    꺼져 있으면 첫 프레임을 흐리게(DIM_OPACITY) 그립니다. GIF 재생은 MainWindow.sync_movies 가 정합니다."""

    def __init__(self, kind, movie, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.movie = movie
        self.on = False
        self.still = QPixmap(resource_path(os.path.join(IMG_DIR, ICON_FILE[kind])))     # GIF 의 첫 프레임
        self.setFixedSize(MINI_ICON, MINI_ICON)
        if movie is not None:
            movie.frameChanged.connect(self._frame)

    def _frame(self, _n):
        if self.on and self.isVisible():
            self.update()

    def set_on(self, on):
        if bool(on) != self.on:
            self.on = bool(on)
            self.update()

    def pixmap(self):
        """지금 그릴 그림 (켜져 있고 GIF 가 한 번이라도 돌았으면 그 프레임, 아니면 첫 프레임)"""
        if self.on and self.movie is not None:
            pm = self.movie.currentPixmap()
            if not pm.isNull():
                return pm
        return self.still

    def paintEvent(self, e):
        pm = self.pixmap()
        if pm.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)       # 도트 그림이 흐려지지 않게
        if not self.on:
            p.setOpacity(DIM_OPACITY)
        p.drawPixmap((self.width() - pm.width()) // 2, (self.height() - pm.height()) // 2, pm)
        p.end()


class MiniCell(QFrame):
    """미니 작물 칸 하나 (28x28). 바탕, 테두리(다 자랐으면 굵은 강조색), 16px 그림 또는 이름 첫 글자를 직접 그립니다."""

    def __init__(self, crop_id, parent=None):
        super().__init__(parent)
        self.crop_id = crop_id
        self.setFixedSize(MINI_CELL, MINI_CELL)
        self.pm = None
        self.letter = ""
        self.ripe = False
        self.colors = ("#1d2618", "#2f3d27", "#9ccc5a", "#92a384")      # PANEL, LINE, HOT, SUB
        self.font = None
        self.sig = None                # (작물, 단계): 바뀔 때만 그림을 새로 고르려는 표시
        self.suspect = False           # 매크로 의심 중: 빨간 덧칠과 테두리
        self.flash = AutoFlash(self)   # 자동 수확하면 수확 그림을 잠깐 보임

    def set_suspect(self, on):
        if bool(on) != self.suspect:
            self.suspect = bool(on)
            self.update()

    def set_colors(self, panel, line, hot, sub, font):
        self.colors = (panel, line, hot, sub)
        self.font = font
        self.update()

    def set_state(self, pm, letter, ripe):
        self.pm, self.letter, self.ripe = pm, letter, ripe
        self.update()

    def paintEvent(self, e):
        panel, line, hot, sub = (QColor(c) for c in self.colors)
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.fillRect(0, 0, w, h, panel)
        b = 2 if self.ripe or self.suspect else 1
        edge = red(1.0) if self.suspect else hot if self.ripe else line
        p.fillRect(0, 0, w, b, edge)
        p.fillRect(0, h - b, w, b, edge)
        p.fillRect(0, 0, b, h, edge)
        p.fillRect(w - b, 0, b, h, edge)
        if self.pm is not None:
            p.drawPixmap((w - self.pm.width()) // 2, (h - self.pm.height()) // 2, self.pm)
        elif self.letter:
            p.setPen(sub)
            if self.font is not None:
                p.setFont(self.font)
            p.drawText(self.rect(), Qt.AlignCenter, self.letter)
        if self.suspect:
            p.fillRect(b, b, w - 2 * b, h - 2 * b, red(MINI_TINT_ALPHA))
        p.end()


class VBar(QWidget):
    """작물 칸 오른쪽의 가는(2px) 세로 막대. 줄이 다 보이면 아무것도 안 그립니다."""

    def __init__(self, scrollbar, parent=None):
        super().__init__(parent)
        self.sb = scrollbar
        self.line = QColor("#2f3d27")
        self.hot = QColor("#9ccc5a")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        scrollbar.valueChanged.connect(self.update)
        scrollbar.rangeChanged.connect(self.update)

    def set_colors(self, line, hot):
        self.line, self.hot = QColor(line), QColor(hot)
        self.update()

    def paintEvent(self, e):
        total = max(1, self.sb.maximum() + self.sb.pageStep())
        lo, hi = self.sb.value() / total, (self.sb.value() + self.sb.pageStep()) / total
        if hi - lo >= 0.999:
            return
        h = self.height()
        p = QPainter(self)
        p.fillRect(0, 0, 2, h, self.line)
        p.fillRect(0, int(lo * h), 2, max(1, int((hi - lo) * h)), self.hot)
        p.end()


class MiniPage(QWidget):
    def __init__(self, levels_action, harvest_action, basket_action=None, parent=None):
        """levels_action(): 레벨 표 열기 / harvest_action(작물 이름): 수확 / basket_action(): 바구니 창"""
        super().__init__(parent)
        self.setObjectName("minipage")
        self.harvest_action = harvest_action
        self._crops = []
        self._harvest_coins = None     # 마지막 refresh 의 코인 계산 함수 (자동 수확 그림이 끝나면 다시 그림)
        self._full = False             # 바구니가 꽉 찼는지 (다 자란 칸 말풍선이 안내로 바뀜)
        self._last = {}
        self._cells = []
        self._arrow_sig = None
        self._total_len = -1
        self.font_id = "default"
        self.colors = {}
        self.clock_h = 24

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.gap = QWidget()                     # 위 줄(레벨·시계) 자리 (둘은 따로 띄워 놓고, 총합계를 그 아래로 바짝 붙임)
        lay.addWidget(self.gap)
        self.total_lbl = OutlineLabel("0")
        self.total_lbl.setObjectName("mtotal")
        self.total_lbl.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)    # 글자가 작아져도 아래 칸 위치는 그대로, 글자는 아래쪽에 맞춤
        self.total_lbl.setContentsMargins(MINI_TOTAL_PAD, 0, MINI_TOTAL_PAD, 0)
        lay.addWidget(self.total_lbl)
        self.up = self._arrow_slot(lay, -1)                  # 위로 가릴 줄이 있으면 ▲
        grid_wrap = QWidget()
        gl = QHBoxLayout(grid_wrap)
        gl.setContentsMargins(MINI_PAD, 0, MINI_PAD, 0)
        gl.setSpacing(0)
        cw, ch = MINI_W - 2 * MINI_PAD, MINI_ROWS * MINI_ROW_H
        self.view_box = QWidget()
        self.view_box.setFixedSize(cw, ch)
        gl.addWidget(self.view_box)
        self.area = QScrollArea(self.view_box)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setFocusPolicy(Qt.NoFocus)                 # 방향키로 넘기지 않음 (휠·▲▼로만)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setFixedSize(cw, ch)
        self.inner = QWidget()
        self.grid = QGridLayout(self.inner)
        pad = MINI_GAP // 2 + 1                              # 칸 둘레 여백 (칸 사이 간격은 이것의 2배)
        self.grid.setContentsMargins(pad, pad, pad, pad)
        self.grid.setSpacing(2 * pad)
        self.grid.setAlignment(Qt.AlignHCenter | Qt.AlignTop)     # 칸이 적을 때 줄 전체로 퍼지지 않게 가운데로 모음
        self.area.setWidget(self.inner)
        self.vbar = VBar(self.area.verticalScrollBar(), self.view_box)
        self.vbar.setGeometry(cw - 2, 0, 2, ch)
        lay.addWidget(grid_wrap)
        self.down = self._arrow_slot(lay, 1)                 # 아래로 가릴 줄이 있으면 ▼
        lay.addStretch(1)                                    # 창이 더 높으면 남는 자리는 작물 칸 아래로 (작물 칸을 숨겨도 위·아래 줄은 그대로)
        self.crop_parts = [self.up.parentWidget(), grid_wrap, self.down.parentWidget()]    # 작물 칸 전체 (▲, 칸, ▼)
        self.crops_on = True

        # 아래 줄: 왼쪽 레벨 부스터, 오른쪽 작물 부스트 (그림은 늘 보이고 꺼져 있으면 흐리게, 켜지면 안쪽에 'x2 4:12')
        self.foot = QWidget()
        fl = QHBoxLayout(self.foot)
        fl.setContentsMargins(MINI_FOOT_SIDE, MINI_FOOT_TOP, MINI_FOOT_SIDE, MINI_FOOT_BOTTOM)
        fl.setSpacing(2)
        self.boost = {}
        for i, (kind, side) in enumerate(FOOT):
            mv = get_movie(kind)
            icon = BoostIcon(kind, mv)
            text = OutlineLabel("")
            text.setObjectName("mboost")
            text.setVisible(False)
            if i:
                fl.addStretch(1)
            for w in ((icon, text) if side == "left" else (text, icon)):    # 글자는 그림의 안쪽(가운데 쪽)
                fl.addWidget(w, 0, Qt.AlignVCenter)
            self.boost[kind] = {"lbl": icon, "text": text, "movie": mv, "on": False}
            if i == 0:                                       # 가운데: 바구니 (숫자 없이 그림만)
                fl.addStretch(1)
                self.basket = MiniBasket(MINI_ICON)
                if basket_action is not None:
                    make_clickable(self.basket, basket_action)
                fl.addWidget(self.basket, 0, Qt.AlignVCenter)
        lay.addWidget(self.foot)

        # 위 줄의 레벨(왼쪽)과 시계(오른쪽)는 레이아웃 밖에 띄워 놓습니다
        self.lvl_lbl = OutlineLabel("Lv. 1", self)
        self.lvl_lbl.setObjectName("mlvl")
        make_clickable(self.lvl_lbl, levels_action)          # 눌러서 레벨 표
        self.clock_lbl = OutlineLabel("", self)
        self.clock_lbl.setObjectName("mclock")
        self.band = MacroBand(self, mini=True)              # 매크로 의심 띠 (평소에는 숨김, 시계 위에 겹침)
        self.suspect = False

    def set_suspect(self, on, animate=True):
        """매크로 의심이 켜지면 작은 띠와 작물 칸 덧칠, 풀리면 치움. animate 가 거짓이면 띠가 움직임 없이 바로."""
        self.suspect = bool(on)
        self.band.set_on(self.suspect, animate)
        for c in self._cells:
            c.set_suspect(self.suspect)

    def set_crops_shown(self, on):
        """미니의 작물 칸(▲, 칸, ▼)을 보이거나 숨깁니다. 창 높이는 그대로 (숨기면 아래가 빈 자리로 남음)."""
        self.crops_on = bool(on)
        for w in self.crop_parts:
            w.setVisible(self.crops_on)

    def _arrow_slot(self, lay, direction):
        slot = QWidget()
        slot.setFixedHeight(MINI_ARROW_H)
        sl = QHBoxLayout(slot)
        sl.setContentsMargins(0, 0, 0, 0)
        lb = OutlineLabel("")
        lb.setObjectName("marrow")
        make_clickable(lb, lambda d=direction: self.scroll(d))
        sl.addWidget(lb, 0, Qt.AlignCenter)
        lay.addWidget(slot)
        return lb

    # ----- 스킨 / 글꼴 -----
    def set_look(self, colors, font_id):
        """스킨 색과 글꼴이 바뀌면 불러 줍니다. 위 줄(레벨·시계)·총합계 자리 높이를 새 글꼴에 맞춥니다."""
        self.colors = colors
        self.font_id = font_id
        self.clock_h = max(QFontMetrics(qfont(font_spec(font_id, 14))).lineSpacing(),
                           QFontMetrics(qfont(font_spec(font_id, 14, "bold"))).lineSpacing())
        total_h = QFontMetrics(qfont(font_spec(font_id, 30, "bold"))).lineSpacing()
        self.gap.setFixedHeight(MINI_CLOCK_TOP + self.clock_h - MINI_CLOCK_OVERLAP)
        self.total_lbl.setFixedHeight(total_h)               # 글자가 작아져도 창 높이가 안 변함
        self.total_lbl.setStyleSheet("")
        self._total_len = -1
        self.vbar.set_colors(colors["LINE"], colors["HOT"])
        self.basket.set_colors(colors)
        self.band.set_font_id(font_id)
        cell_font = qfont(font_spec(font_id, 9))
        for c in self._cells:
            c.set_colors(colors["PANEL"], colors["LINE"], colors["HOT"], colors["SUB"], cell_font)
        self._arrow_sig = None
        self.place_top()

    # ----- 위 줄 (레벨 왼쪽, 시계 오른쪽) -----
    def place_top(self):
        for lb in (self.lvl_lbl, self.clock_lbl):
            lb.adjustSize()
            lb.raise_()
        self.lvl_lbl.move(MINI_TOP_SIDE, MINI_CLOCK_TOP)
        self.clock_lbl.move(MINI_W - MINI_TOP_SIDE - self.clock_lbl.width(), MINI_CLOCK_TOP)
        if not self.band.isHidden():
            self.band.raise_()                               # 경고 띠는 레벨·시계보다 위

    def update_clock(self):
        """윈도우 시각(24시간제 HH:MM). 같은 글자면 건드리지 않음."""
        text = time.strftime("%H:%M")
        if self._last.get("clock") != text:
            self._last["clock"] = text
            self.clock_lbl.setText(text)
            self.place_top()

    def update_boosts(self, game):
        """아래 줄 부스트 그림을 밝게/흐리게, 켜져 있으면 안쪽에 배수와 남은 시간 ('x2 4:12'). 말풍선은 이름과 남은 시간.
        GIF 재생은 창이 보일 때만 하도록 MainWindow.sync_movies 가 정합니다."""
        for kind, _side in FOOT:
            w = self.boost[kind]
            v = game_boost_view(game, kind)
            if v.on:
                self._text("boost_" + kind, w["text"], v.text)
            for lb in (w["lbl"], w["text"]):
                set_tip(lb, v.tip)
            if v.on != w["on"]:
                w["on"] = v.on
                w["lbl"].set_on(v.on)
                if not v.on:
                    hide_if_within(w["text"])
                w["text"].setVisible(v.on)

    def _text(self, key, widget, text):
        if self._last.get(key) != text:
            self._last[key] = text
            widget.setText(text)

    # ----- 총 횟수 / 레벨 -----
    def update_total(self, game):
        txt = fmt(game.total)
        self._text("total", self.total_lbl, txt)
        self.fit_total_font(txt)
        full = full_text(game.total, "회")
        lines = ([full] if full else []) + exp_lines(game)
        set_tip(self.total_lbl, "\n".join(lines))

    def fit_total_font(self, txt):
        """총 횟수가 너비를 넘으면 글자 크기를 한 단계(2)씩 줄입니다."""
        if len(txt) == self._total_len:
            return
        self._total_len = len(txt)
        avail = MINI_W - 2 * MINI_TOTAL_PAD - 4 - self.total_lbl.outlineWidth     # 테두리가 있으면 그만큼 덜
        size = 30
        spec = font_spec(self.font_id, size, "bold")
        while size > 10:
            spec = font_spec(self.font_id, size, "bold")
            if QFontMetrics(qfont(spec)).horizontalAdvance(txt) <= avail:
                break
            size -= 2
        spec = font_spec(self.font_id, size, "bold")
        self.total_lbl.setStyleSheet(font_css(spec) if size < 30 else "")

    def update_top(self, game):
        self.basket.set_state(game.basket_used(), game.basket_cap())
        text = f"Lv. {level_of(game.exp)}"
        if self._last.get("lvl") != text:
            self._text("lvl", self.lvl_lbl, text)
            self.place_top()                                 # 글자 길이가 바뀌면 크기를 다시 맞춤

    # ----- 작물 칸 -----
    def rows(self, count):
        return (count + MINI_COLS - 1) // MINI_COLS

    def cell_ids(self):
        return [c.crop_id for c in self._cells]

    def rebuild(self, crops):
        """작물 칸을 처음부터 다시 만듭니다. 작물이 추가되거나 초기화될 때만 호출됩니다."""
        self._crops = crops
        hide_if_within(self.inner)
        for c in self._cells:
            self.grid.removeWidget(c)
            c.setParent(None)
            c.deleteLater()
        self._cells = []
        self._arrow_sig = None
        cell_font = qfont(font_spec(self.font_id, 9))
        for i, st in enumerate(crops):
            cell = MiniCell(st["id"])
            if self.colors:
                c = self.colors
                cell.set_colors(c["PANEL"], c["LINE"], c["HOT"], c["SUB"], cell_font)
            make_clickable(cell, lambda n=st["id"]: self.harvest_action(n))
            cell.set_suspect(self.suspect)
            cell.flash.ended.connect(self._flash_ended)
            self.grid.addWidget(cell, i // MINI_COLS, i % MINI_COLS)
            cell.show()                  # 화면에 이미 떠 있는 곳에 새로 넣은 위젯은 직접 보여 줘야 함
            self._cells.append(cell)
        self.inner.setFixedSize(MINI_W - 2 * MINI_PAD, max(self.rows(len(crops)), MINI_ROWS) * MINI_ROW_H)
        self.area.verticalScrollBar().setValue(0)

    def top_row(self):
        return max(0, int(round(self.area.verticalScrollBar().value() / MINI_ROW_H)))

    def scroll(self, delta):
        """작물 칸을 한 줄씩 위(-1)/아래(1)로. 줄이 다 보이면 아무것도 안 함."""
        n = len(self._cells)
        rows = self.rows(n)
        if rows <= MINI_ROWS:
            return
        top = max(0, min(rows - MINI_ROWS, self.top_row() + delta))
        self.area.verticalScrollBar().setValue(top * MINI_ROW_H)
        self.update_arrows(self._crops)

    def update_arrows(self, crops):
        """가려진 줄이 있는 쪽에 ▲/▼를 보입니다. 거기에 다 자란 작물이 있으면 강조색."""
        rows, top = self.rows(len(crops)), self.top_row()
        above, below = top > 0, top + MINI_ROWS < rows
        ripe_up = ripe_down = False
        for i, st in enumerate(crops):
            if st["stage"] >= 3:
                r = i // MINI_COLS
                if r < top:
                    ripe_up = True
                elif r >= top + MINI_ROWS:
                    ripe_down = True
        sig = (above, below, ripe_up, ripe_down)
        if sig == self._arrow_sig:
            return
        self._arrow_sig = sig
        hot, sub = self.colors.get("HOT", "#9ccc5a"), self.colors.get("SUB", "#92a384")
        for lb, show, text, ripe in ((self.up, above, "▲", ripe_up), (self.down, below, "▼", ripe_down)):
            lb.setText(text if show else "")
            lb.setStyleSheet(f"color: {hot if ripe else sub};")

    @staticmethod
    def tip_text(st, coins, full=False):
        """칸 말풍선. 다 자랐으면 눌러서 바구니에 담는 값, 바구니가 꽉 찼으면 안내 (full)"""
        if st["stage"] >= 3:
            return f"{st['id']}\nLv. {st['level']} · 수확 가능\n" + harvest_tip(coins, full)
        return f"{st['id']}\nLv. {st['level']} · {STAGE_NAMES[st['stage']]} {crop_pct(st)}%"

    def _flash_ended(self):
        """자동 수확 그림이 끝났으니 지금 상태 그림으로"""
        if self._harvest_coins is not None:
            self.refresh(self._crops, self._harvest_coins, self._full)

    def refresh(self, crops, harvest_coins, full=False):
        """full: 바구니가 꽉 참"""
        self._crops = crops
        self._harvest_coins = harvest_coins
        self._full = full
        autos = auto_counts(self)
        for cell, st in zip(self._cells, crops):
            stage = st["stage"]
            cell.flash.feed(autos.get(st["id"], 0))
            shown = 3 if cell.flash.active else stage     # 자동 수확은 바로 다시 자라므로 수확 그림을 잠깐 붙들어 둠
            sig = (st["id"], shown)
            if cell.sig != sig:
                cell.sig = sig
                pm = crop_pixmap(st["id"], shown, TABLE_IMG)
                cell.set_state(pm, "" if pm else st["id"][:1], shown >= 3)
            set_tip(cell, self.tip_text(st, harvest_coins(st) if stage >= 3 else 0, full))
        self.update_arrows(crops)
