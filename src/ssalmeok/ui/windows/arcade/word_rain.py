"""쌀먹 Qt - 오락실 '단어 소나기' 게임 화면 (WordRainView). 규칙은 core/arcade/word_rain.py 의 WordRain 이고,
여기서는 시간을 보내고(QTimer, 초당 ARCADE_FPS 번), 그리고, 입력 칸의 글을 넘기기만 합니다.

- 맨 위: [‹ 나가기](quit_asked, 창이 묻고 판을 버림, pause.py) · 점수 · 단계 · 체력 줄. 가운데: 단어가 떨어지는 마당(WordRainField, paintEvent 로 그림, 맨 아래가 논). 아래: 입력 칸.
- Enter 나 Space 를 누르면 한글 조합 중인 글자를 먼저 확정하고(QInputMethod.commit, 그래도 남으면 with_preedit) 비교합니다.
  입력 칸의 글자는 비교한 뒤 바로 지우고, 어디에도 적지 않습니다(로그·저장 없음).
- 창이 포커스를 잃거나 최소화되면(창이 pause 를 부름) 멈춤 화면을 보이고, 마당을 누르거나 입력 칸에서 키를 치면 이어 합니다.
  멈춤 화면은 단어를 가려서 멈춘 동안 단어를 미리 볼 수 없습니다.
- 한 프레임의 시간은 MAX_DT(0.1초)를 넘지 않게 잘라, 잠깐 멈췄던 프레임에 단어가 한꺼번에 건너뛰지 않게 합니다.
- 판이 끝나면 ended(점수, 센 수 dict, 게임 시간 초)를 보냅니다 (보석·서버는 창이 ctl.arcade 로)."""
import time

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ssalmeok.core.arcade.word_rain import HP, WordRain
from ssalmeok.ui import sound
from ssalmeok.ui.theme.consts import ARCADE_FPS, ARCADE_W, MACRO_RED, MACRO_SWEAT
from ssalmeok.ui.theme.style import font_css, font_spec, qfont, skin_colors
from ssalmeok.ui.widgets.common import clear, label
from ssalmeok.ui.windows.arcade.pause import PauseButtons, quit_button

FIELD_H = 400           # 단어가 떨어지는 마당 높이 (너비는 ARCADE_W)
GROUND_H = 30           # 맨 아래 논 높이 (단어가 여기에 닿으면 체력이 줄어듦)
PILL_PAD_X, PILL_PAD_Y = 8, 3   # 단어 둘레 바탕 여백
WORD_PT = 13            # 떨어지는 단어 글자 크기 (글꼴 크기 규칙은 font_spec)
MAX_DT = 0.1            # 한 프레임에 보내는 가장 긴 시간(초)
POP_SECONDS = 0.8       # 맞힌 단어 자리에 '+점수'가 떠 있는 시간
HIT_SECONDS = 0.5       # 단어가 논에 닿았을 때 논이 빨갛게 번쩍이는 시간
ICE_COLOR = MACRO_SWEAT  # 얼음 단어·얼음 동안 마당 빛깔


def with_preedit(text, cursor, preedit):
    """입력 칸 글(text)의 cursor 자리에 아직 조합 중인 글자(preedit)를 넣은 글. 조합 중인 글자가 없으면 text 그대로.
    Enter·Space 를 누를 때 입력기가 조합을 확정하지 못했어도 화면에 보이던 그대로 비교하려고 씁니다."""
    if not preedit:
        return text
    cursor = max(0, min(len(text), int(cursor)))
    return text[:cursor] + preedit + text[cursor:]


class WordRainField(QWidget):
    """단어가 떨어지는 마당. 그리기만 하고 규칙은 view.model (WordRain)에 있습니다."""
    clicked = Signal()

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("clear")
        self.setFixedSize(ARCADE_W, FIELD_H)
        self.setCursor(Qt.IBeamCursor)

    def floor_y(self):
        return FIELD_H - GROUND_H

    def word_font(self):
        return qfont(font_spec(self.view.font_id(), WORD_PT, "bold"))

    def pill_h(self):
        return QFontMetrics(self.word_font()).height() + 2 * PILL_PAD_Y

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
            e.accept()
            return
        super().mousePressEvent(e)

    def paintEvent(self, e):
        v = self.view
        c = skin_colors(v.skin_id())
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            w, h, floor = self.width(), self.height(), self.floor_y()
            p.fillRect(0, 0, w, h, QColor(c["BG"]))
            m = v.model
            if m is not None and m.ice_left > 0:            # 얼음 동안 마당이 푸르스름하게
                ice = QColor(ICE_COLOR)
                ice.setAlpha(28)
                p.fillRect(0, 0, w, floor, ice)
            self.paint_ground(p, c, w, floor)
            if v.paused:
                self.paint_pause(p, c, w, h)
                return
            if m is None:
                return
            self.paint_words(p, c, m)
            self.paint_pops(p, c)
            if m.ice_left > 0:
                f = qfont(font_spec(v.font_id(), 10, "bold"))
                p.setFont(f)
                p.setPen(QColor(ICE_COLOR))
                p.drawText(QRectF(0, 6, w - 10, QFontMetrics(f).height()), Qt.AlignRight | Qt.AlignVCenter,
                           f"얼음 {int(m.ice_left) + 1}초")
        finally:
            p.end()

    def paint_ground(self, p, c, w, floor):
        """맨 아래 논: 흙 띠 위에 모 줄. 단어가 닿으면 잠깐 빨갛게"""
        p.fillRect(0, floor, w, GROUND_H, QColor(c["PANEL"]))
        p.fillRect(0, floor, w, 2, QColor(c["LINE"]))
        pen = QPen(QColor(c["HOT"]), 2)
        p.setPen(pen)
        for i, x in enumerate(range(12, w, 20)):            # 모 포기 (줄마다 조금 엇갈리게)
            base = floor + (21 if i % 2 else 19)
            p.drawLine(x, base, x, base - 6)                    # 줄기 위로 잎 두 장 (Y 모양 새싹)
            p.drawLine(x, base - 6, x - 5, base - 12)
            p.drawLine(x, base - 6, x + 5, base - 12)
        if self.view.hit_left > 0:
            red = QColor(MACRO_RED)
            red.setAlpha(int(150 * self.view.hit_left / HIT_SECONDS))
            p.fillRect(0, floor, w, GROUND_H, red)

    def paint_words(self, p, c, m):
        f = self.word_font()
        fm = QFontMetrics(f)
        p.setFont(f)
        ph = fm.height() + 2 * PILL_PAD_Y
        typed = self.view.typed()
        for d in m.drops:
            r = self.view.word_rect(d, fm)
            color = QColor(c["GOLD"] if d.kind == "gold" else ICE_COLOR if d.kind == "ice" else c["TEXT"])
            p.setPen(QPen(color if d.kind != "normal" else QColor(c["LINE"]), 1.5))
            p.setBrush(QColor(c["PANEL"]))
            p.drawRoundedRect(r, ph / 2, ph / 2)
            x = r.x() + PILL_PAD_X
            y = r.y() + PILL_PAD_Y + fm.ascent()
            if typed and d.word.startswith(typed):          # 친 만큼 강조 (입력 칸의 글은 그리기에만 쓰고 남기지 않음)
                p.setPen(QColor(c["HOT"]))
                p.drawText(int(x), int(y), typed)
                x += fm.horizontalAdvance(typed)
                rest = d.word[len(typed):]
            else:
                rest = d.word
            p.setPen(color)
            p.drawText(int(x), int(y), rest)

    def paint_pops(self, p, c):
        f = qfont(font_spec(self.view.font_id(), 11, "bold"))
        p.setFont(f)
        for text, x, y, left in self.view.pops:
            col = QColor(c["GOLD"])
            col.setAlphaF(max(0.0, min(1.0, left / POP_SECONDS)))
            p.setPen(col)
            rise = (POP_SECONDS - left) * 30
            p.drawText(int(x), int(y - rise), text)

    def paint_pause(self, p, c, w, h):
        """멈춤 화면: 단어를 가리고 가운데 안내 (마당 전체를 바탕색으로 덮음)"""
        p.fillRect(0, 0, w, self.floor_y(), QColor(c["BG"]))
        big = qfont(font_spec(self.view.font_id(), 14, "bold"))
        small = qfont(font_spec(self.view.font_id(), 10))
        bh, sh = QFontMetrics(big).height(), QFontMetrics(small).height()
        top = (self.floor_y() - bh - sh - 8) / 2
        p.setFont(big)
        p.setPen(QColor(c["TEXT"]))
        p.drawText(QRectF(0, top, w, bh), Qt.AlignCenter, "멈췄어요")
        p.setFont(small)
        p.setPen(QColor(c["SUB"]))
        p.drawText(QRectF(0, top + bh + 8, w, sh), Qt.AlignCenter, "여기를 누르거나 키를 치면 계속해요")


class WordRainView(QWidget):
    """단어 소나기 한 판의 화면. start() 로 시작, 끝나면 ended(점수, 센 수, 게임 시간 초)."""
    ended = Signal(int, dict, float)
    quit_asked = Signal()       # [‹ 나가기]·멈춤 화면의 [나가기] (창이 묻고 판을 버림)

    def __init__(self, ctl, words, rng, clock=time.monotonic):
        super().__init__()
        self.ctl = ctl
        self.words = list(words)
        self.rng = rng
        self.clock = clock
        self.model = None
        self.paused = False
        self.running = False
        self.pops = []              # 맞힌 단어 자리의 '+점수' [(글, x, y, 남은 초)]
        self.hit_left = 0.0         # 논이 빨갛게 번쩍일 남은 초
        self._preedit = ""          # 입력 칸에서 아직 조합 중인 글자 (화면 강조·확정에만 씀, 남기지 않음)
        self._last = None
        self.setObjectName("clear")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        top = clear(QWidget())
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 2, 14, 6)
        tl.setSpacing(10)
        self.score_lbl = label("", "lhot")
        self.stage_lbl = label("", "ltext", Qt.AlignCenter)
        self.hp_lbl = label("", "ltext", Qt.AlignRight | Qt.AlignVCenter)
        tl.addWidget(quit_button(self.quit_asked.emit))
        tl.addWidget(self.score_lbl, 1)
        tl.addWidget(self.stage_lbl, 1)
        tl.addWidget(self.hp_lbl, 1)
        lay.addWidget(top)
        self.field = WordRainField(self)
        self.pause_btns = PauseButtons(self.field, self.resume, self.quit_asked.emit, self.field.floor_y())
        self.field.clicked.connect(self.on_field_click)
        lay.addWidget(self.field)
        bottom = clear(QWidget())
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(12, 8, 12, 12)
        self.edit = QLineEdit()
        self.edit.setObjectName("wordedit")
        self.edit.setPlaceholderText("단어를 치고 Enter 또는 Space")
        self.edit.setContextMenuPolicy(Qt.NoContextMenu)
        self.edit.setMaxLength(20)
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(lambda _t: self.field.update())
        bl.addWidget(self.edit)
        lay.addWidget(bottom)
        self.timer = QTimer(self)
        self.timer.setInterval(max(1, 1000 // ARCADE_FPS))
        self.timer.timeout.connect(self.tick)
        self.apply_look()

    # ----- 모양 -----
    def skin_id(self):
        return self.ctl.look_ids()[0]

    def font_id(self):
        return self.ctl.look_ids()[1]

    def apply_look(self):
        """글꼴이 바뀌면 입력 칸 글자 크기를 맞춥니다 (나머지는 창 스타일시트)"""
        self.edit.setStyleSheet("QLineEdit#wordedit { " + font_css(font_spec(self.font_id(), 12)) + " padding: 6px 10px; }")
        self.field.update()

    def word_rect(self, d, fm):
        """단어 d 의 바탕 사각형 (진짜 글꼴 너비로, 마당 밖으로 나가지 않게)"""
        tw = fm.horizontalAdvance(d.word) + 2 * PILL_PAD_X
        ph = fm.height() + 2 * PILL_PAD_Y
        x = max(4.0, min(float(d.x), ARCADE_W - 4.0 - tw))
        y = min(float(d.y), float(self.field.floor_y() - ph))
        return QRectF(x, y, tw, ph)

    def typed(self):
        """지금 입력 칸에 보이는 글 (조합 중인 글자 포함)"""
        return with_preedit(self.edit.text(), self.edit.cursorPosition(), self._preedit).strip()

    # ----- 판 -----
    def start(self):
        """새 판. 단어가 논(바닥)에 닿는 높이 = 논 윗줄 - 단어 바탕 높이"""
        self.model = WordRain(self.words, self.rng, width=ARCADE_W, height=self.field.floor_y() - self.field.pill_h())
        self.pops = []
        self.hit_left = 0.0
        self.paused = False
        self.running = True
        self._preedit = ""
        self.edit.clear()
        self.apply_look()
        self.update_labels()
        self._last = self.clock()
        self.timer.start()
        self.edit.setFocus()
        self.field.update()

    def focus_input(self):
        """판을 시작할 때 키보드를 받을 곳 (입력 칸)"""
        self.edit.setFocus()

    def stop(self):
        """판을 그만둠 (끝 알림 없이)"""
        self.running = False
        self.paused = False
        self.pause_btns.hide()
        self.timer.stop()
        self.edit.clear()
        self._preedit = ""
        sound.hold(self, False)

    def tick(self):
        now = self.clock()
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self.advance(dt)

    def advance(self, dt):
        """dt초 보냄 (한 번에 MAX_DT 까지). 멈췄거나 판이 아니면 아무것도 안 함"""
        if not self.running or self.paused or self.model is None:
            return
        dt = max(0.0, min(MAX_DT, dt))
        stage = self.model.stage
        landed = self.model.step(dt)
        if self.model.stage > stage:
            sound.sfx(self, "wr_stage")
        if landed:
            sound.sfx(self, "wr_land")
            self.hit_left = HIT_SECONDS
        else:
            self.hit_left = max(0.0, self.hit_left - dt)
        self.pops = [(t, x, y, left - dt) for t, x, y, left in self.pops if left - dt > 0]
        self.update_labels()
        self.field.update()
        if self.model.over:
            self.finish()

    def finish(self):
        m = self.model
        self.stop()
        sound.sfx(self, "over")
        self.ended.emit(int(m.score), dict(m.counts()), float(m.elapsed))

    def update_labels(self):
        m = self.model
        if m is None:
            return
        self.score_lbl.setText(f"점수 {m.score:,}")
        self.stage_lbl.setText(f"단계 {m.stage}")
        self.hp_lbl.setText(f"체력 {m.hp} / {HP}")

    # ----- 멈춤 -----
    def pause(self):
        if not self.running or self.paused:
            return
        self.paused = True
        self.timer.stop()
        sound.sfx(self, "pause")
        sound.hold(self, True)
        self.pause_btns.show_at_center()
        self.field.update()

    def resume(self):
        if not self.running or not self.paused:
            return
        self.paused = False
        self.pause_btns.hide()
        sound.hold(self, False)
        self._last = self.clock()
        self.timer.start()
        self.edit.setFocus()
        self.field.update()

    def on_field_click(self):
        if self.paused:
            self.resume()
        self.edit.setFocus()

    # ----- 입력 -----
    def commit_preedit(self):
        """조합 중인 글자를 확정합니다. 입력기가 확정하지 못하면 보이던 그대로 넣고 조합을 버립니다. 확정한 글을 돌려줌"""
        if self._preedit:
            im = QGuiApplication.inputMethod()
            im.commit()
            if self._preedit:                       # 입력기가 확정하지 못함: 보이던 그대로 쓰고 남은 조합은 버림
                text = with_preedit(self.edit.text(), self.edit.cursorPosition(), self._preedit)
                self._preedit = ""
                im.reset()
                return text
        return self.edit.text()

    def submit(self):
        """입력 칸의 글로 단어를 칩니다. 비교한 뒤 입력 칸은 늘 비웁니다 (맞든 틀리든). 얻은 점수를 돌려줌"""
        text = self.commit_preedit()
        self.edit.clear()
        self._preedit = ""
        if not self.running or self.model is None:
            return 0
        if self.paused:
            self.resume()
            return 0
        before = {id(d): d for d in self.model.drops}
        points = self.model.submit(text)
        if text.strip():
            sound.sfx(self, "wr_ok" if points else "wr_miss")
        if points:
            gone = [d for k, d in before.items() if k not in {id(x) for x in self.model.drops}]
            if gone:
                fm = QFontMetrics(self.field.word_font())
                r = self.word_rect(gone[0], fm)
                self.pops.append((f"+{points:,}", r.x(), r.y() + fm.ascent(), POP_SECONDS))
            self.update_labels()
        self.field.update()
        return points

    def eventFilter(self, obj, e):
        if obj is self.edit:
            t = e.type()
            if t == QEvent.InputMethod:
                self._preedit = e.preeditString()       # 조합 중인 글자 (확정된 글자는 입력 칸에 들어감)
                if self.paused:
                    self.resume()
                QTimer.singleShot(0, self.field.update)
            elif t == QEvent.KeyPress:
                key = e.key()
                if self.paused and key != Qt.Key_Escape:
                    self.resume()
                    if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                        return True                     # 이어 하기만 (멈춘 동안 친 글은 비교하지 않음)
                if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                    self.submit()
                    return True
                if key == Qt.Key_Escape and self.running and not self.paused:
                    self.pause()                        # Esc: 창을 닫지 않고 멈춤 (멈춘 뒤 Esc 는 창을 닫음)
                    return True
        return super().eventFilter(obj, e)
