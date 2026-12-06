"""쌀먹 Qt - 닉네임 입력칸 자동완성. 권한 창·친구 찾기(NicknameEdit)와 관리 창 운영 우편 받는 사람 칸(attach_names)이 씁니다.
규칙(언제 찾는지, 여러 이름 칸에서 바꿀 이름의 자리, 목록 글)은 view/nickname.py 에 있고 여기는 그것대로 움직이기만 합니다.
- 치다가 멈추고 DELAY_MS(0.3초) 뒤에 서버 find_profiles(닉네임 앞부분, 최대 20명)로 찾습니다. 통신은 OnlineService.call 이
  스레드에서 하고, 그새 또 쳤으면(번호가 바뀜) 늦게 온 답은 버립니다. 로그인하지 않았거나 오프라인·오류면 조용히 목록이 없습니다.
- 목록은 칸 아래에 뜨는 작은 창입니다: 칸의 포커스를 가져가지 않아서 계속 칠 수 있고, ↑↓로 고르고 Enter(또는 클릭)로 넣고
  Esc로 닫습니다. 고른 줄이 없을 때의 Enter는 평소대로(찾기 / 줄바꿈) 갑니다. 줄에는 '닉네임 · 관리자'처럼 권한(또는 context 가
  돌려주는 글)이 붙지만 칸에는 닉네임만 들어갑니다.
- 한 줄 칸(NicknameEdit)은 고르면 칸 글을 그 닉네임으로 바꾸고 picked(닉네임)를 보냅니다 (권한 창·친구 찾기는 곧바로 찾음).
  여러 이름 칸(attach_names, 쉼표·줄바꿈으로 나눔)은 커서가 있는 이름만 자동완성하고 고르면 그 이름만 바꾸고 ', '를 붙입니다."""
from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QTextCursor
from PySide6.QtWidgets import QApplication, QLineEdit, QListWidget, QListWidgetItem
from shiboken6 import isValid

from ssalmeok.view import nickname as V

_PICK_KEYS = (Qt.Key_Return, Qt.Key_Enter)


def _to_py(text, qt_pos):
    """Qt 글 위치(UTF-16 단위)를 파이썬 글자 위치로 (이모지 같은 두 칸짜리 글자가 있어도 맞게)"""
    return len(text.encode("utf-16-le")[:qt_pos * 2].decode("utf-16-le", "ignore"))


def _to_qt(text, py_pos):
    return len(text[:py_pos].encode("utf-16-le")) // 2


class _Popup(QListWidget):
    """칸 아래에 뜨는 목록 창 (포커스·활성화를 받지 않음). 줄을 누르면 clicked_row(번호)"""
    clicked_row = Signal(int)

    def __init__(self, edit):
        super().__init__(edit)                      # 부모가 칸이라 칸이 사라지면 같이 사라지고, 스타일시트도 물려받음
        self.setObjectName("nickpop")
        self.setWindowFlags(Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)
        self.setEditTriggers(QListWidget.NoEditTriggers)
        self.setSelectionMode(QListWidget.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setUniformItemSizes(True)
        self.itemClicked.connect(lambda it: self.clicked_row.emit(self.row(it)))

    def fill(self, texts, names):
        self.clear()
        for t, n in zip(texts, names):
            it = QListWidgetItem(t)
            it.setData(Qt.UserRole, n)
            self.addItem(it)
        self.setCurrentRow(-1)

    def nickname(self, row):
        it = self.item(row)
        return it.data(Qt.UserRole) if it is not None else None

    def move_current(self, step):
        n = self.count()
        if not n:
            return
        row = self.currentRow()
        row = 0 if row < 0 and step > 0 else n - 1 if row < 0 else max(0, min(n - 1, row + step))
        self.setCurrentRow(row)

    def place(self, edit):
        """칸 아래(화면 아래가 모자라면 위)에 칸과 같은 폭으로 놓음"""
        self.ensurePolished()
        n = self.count()
        row_h = max(self.sizeHintForRow(0), 1) if n else 0
        h = min(n, V.SHOWN_ROWS) * row_h + 2 * self.frameWidth() + 6
        w = max(edit.width(), 160)
        self.setFixedSize(w, h)
        below = edit.mapToGlobal(QPoint(0, edit.height() + 2))
        screen = QGuiApplication.screenAt(below) or edit.screen()
        geo = screen.availableGeometry() if screen is not None else None
        if geo is not None and below.y() + h > geo.bottom():
            above = edit.mapToGlobal(QPoint(0, -h - 2))
            below = QPoint(below.x(), max(geo.top(), above.y()))
        if geo is not None and below.x() + w > geo.right():
            below.setX(max(geo.left(), geo.right() - w))
        self.move(below)


class _Outside(QObject):
    """목록이 떠 있는 동안만 앱 전체 이벤트를 봄: 목록·칸 밖을 누르거나 휠·창 이동이 있으면 목록을 닫음"""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.MouseButtonPress or t == QEvent.Wheel:
            o = self.owner
            if isinstance(obj, QObject) and not o.inside(obj):
                o.close()
        elif t in (QEvent.Move, QEvent.Resize, QEvent.WindowDeactivate):
            o = self.owner
            if obj is o.edit.window():
                o.close()
        return False


class NameCompleter(QObject):
    """칸(QLineEdit 또는 QPlainTextEdit)에 붙는 자동완성. 칸이 사라지면 같이 사라집니다.
    svc: OnlineService (call, logged_in, social). multi: 쉼표·줄바꿈으로 여러 이름을 적는 칸.
    context(줄) -> 닉네임 옆에 붙일 글 (없으면 권한). include_self: 내 닉네임도 목록에 (친구 찾기는 빼야 하므로 False)."""
    picked = Signal(str)                            # 고른 닉네임을 칸에 넣은 뒤

    def __init__(self, edit, svc, multi=False, context=None, include_self=True, delay_ms=V.DELAY_MS):
        super().__init__(edit)
        self.edit, self.svc, self.multi = edit, svc, multi
        self.context, self.include_self = context, include_self
        self.popup = None
        self._seq = 0                               # 바뀔 때마다 올림: 답이 올 때 번호가 다르면 늦은 답이라 버림
        self._muted = False                         # 우리가 칸 글을 바꾸는 중에는 친 것으로 보지 않음
        self._token_start = None                    # 목록을 보여 준 이름의 시작 위치 (여러 이름 칸)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(int(delay_ms))
        self.timer.timeout.connect(self._search)
        self.outside = _Outside(self)
        edit.installEventFilter(self)
        if multi:
            edit.textChanged.connect(self._typed)
            edit.cursorPositionChanged.connect(self._moved)
        else:
            edit.textEdited.connect(self._typed)

    # ----- 칸에서 읽기·쓰기 -----
    def _text_cursor(self):
        """(글, 파이썬 글자 위치의 커서)"""
        if self.multi:
            text = self.edit.toPlainText()
            return text, _to_py(text, self.edit.textCursor().position())
        text = self.edit.text()
        return text, _to_py(text, self.edit.cursorPosition())

    def _query(self):
        text, cur = self._text_cursor()
        if self.multi:
            return V.current_token(text, cur)[2]
        return V.query_of(text)

    def _taken(self):
        if not self.multi:
            return ()
        text, cur = self._text_cursor()
        return V.taken_names(text, cur)

    # ----- 치기 -> 기다리기 -> 찾기 -----
    def available(self):
        svc = self.svc
        return svc is not None and bool(getattr(svc, "enabled", True)) and bool(svc.logged_in)

    def _typed(self, *_):
        if self._muted or not isValid(self.edit):
            return
        if self.multi and not self.edit.hasFocus():
            return                                  # 친 것이 아니라 코드가 바꾼 글 (초안 되살리기 등)
        self._seq += 1
        if not V.should_search(self._query()):
            self.timer.stop()
            self.close()
            return
        self.timer.start()

    def _moved(self, *_):
        """커서가 다른 이름으로 옮겨 갔으면 그 이름 것이 아닌 목록은 닫음"""
        if self._muted or self.popup is None or not self.popup.isVisible() or self._token_start is None:
            return
        text, cur = self._text_cursor()
        if V.current_token(text, cur)[0] != self._token_start:
            self._seq += 1
            self.close()

    def _search(self):
        if not isValid(self.edit):
            return
        q = self._query()
        if not V.should_search(q) or not self.available():
            self.close()
            return
        seq, social, me = self._seq, self.svc.social, self.include_self
        self.svc.call(lambda: social.find_profiles(q, include_self=me),
                      lambda rows, err: self._got(seq, q, rows, err))

    def _got(self, seq, query, rows, err):
        if not isValid(self.edit) or seq != self._seq:
            return                                  # 칸이 사라졌거나, 그새 또 쳐서 늦은 답이 됨
        rows = [] if err else V.visible_rows(rows, query, self._taken())
        if not rows or not (self.edit.hasFocus() or self.edit.window().isActiveWindow()):
            self.close()
            return
        extra = self.context
        texts = [V.item_text(r, extra(r) if extra else "") for r in rows]
        if self.popup is None:
            self.popup = _Popup(self.edit)
            self.popup.clicked_row.connect(self.pick)
        self.popup.fill(texts, [r["nickname"] for r in rows])
        text, cur = self._text_cursor()
        self._token_start = V.current_token(text, cur)[0] if self.multi else None
        self.popup.place(self.edit)
        if not self.popup.isVisible():
            self.popup.show()
            QApplication.instance().installEventFilter(self.outside)

    def close(self):
        """목록을 닫음 (기다리던 찾기는 그대로 두고, 답이 와도 목록을 다시 열지 않으려면 _seq 를 올림)"""
        pop = self.popup
        if pop is not None and isValid(pop) and pop.isVisible():
            pop.hide()
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self.outside)
        self._token_start = None

    def is_open(self):
        return self.popup is not None and isValid(self.popup) and self.popup.isVisible()

    def inside(self, obj):
        """목록이나 칸(과 그 안의 위젯)인지: 거기를 누른 것은 밖을 누른 것이 아님"""
        while obj is not None:
            if obj is self.popup or obj is self.edit:
                return True
            obj = obj.parent()
        return False

    # ----- 고르기 -----
    def pick(self, row):
        name = self.popup.nickname(row) if self.popup is not None else None
        self._seq += 1
        self.timer.stop()
        self.close()
        if not name:
            return
        self._muted = True
        try:
            if self.multi:
                text, cur = self._text_cursor()
                new, pos = V.apply_pick(text, cur, name)
                c = self.edit.textCursor()
                c.beginEditBlock()                  # 되돌리기(Ctrl+Z)가 한 번에 되돌림
                c.select(QTextCursor.Document)
                c.insertText(new)
                c.setPosition(_to_qt(new, pos))
                c.endEditBlock()
                self.edit.setTextCursor(c)
            else:
                self.edit.setText(name)
                self.edit.setCursorPosition(len(name))
        finally:
            self._muted = False
        self.picked.emit(name)

    # ----- 키보드 -----
    def eventFilter(self, obj, e):
        if obj is not self.edit:
            return False
        t = e.type()
        if t == QEvent.FocusOut:
            self.timer.stop()
            self.close()
        elif t == QEvent.KeyPress:
            return self._key(e)
        return False

    def _key(self, e):
        key = e.key()
        if self.is_open():
            if key in (Qt.Key_Down, Qt.Key_Up):
                self.popup.move_current(1 if key == Qt.Key_Down else -1)
                return True
            if key == Qt.Key_Escape:
                self._seq += 1
                self.close()
                return True
            if key in _PICK_KEYS and self.popup.currentRow() >= 0:
                self.pick(self.popup.currentRow())
                return True
        if key in _PICK_KEYS:                       # 고른 것이 없는 Enter: 기다리던 목록은 취소하고 평소대로 (찾기 / 줄바꿈)
            self._seq += 1
            self.timer.stop()
            self.close()
        return False


class NicknameEdit(QLineEdit):
    """닉네임을 치는 한 줄 칸 + 자동완성. 고르면 칸을 채우고 picked(닉네임). 칸 글은 text() 로 읽음.
    context: 줄마다 닉네임 옆에 붙일 글 (줄 dict -> 글), include_self: 내 닉네임도 보일지"""
    picked = Signal(str)

    def __init__(self, svc, text="", placeholder="", context=None, include_self=True, parent=None):
        super().__init__(text, parent)
        if placeholder:
            self.setPlaceholderText(placeholder)
        self.names = NameCompleter(self, svc, multi=False, context=context, include_self=include_self)
        self.names.picked.connect(self.picked)


def attach_names(edit, svc, context=None, include_self=True):
    """여러 이름(쉼표·줄바꿈으로 나눔)을 적는 QPlainTextEdit 에 자동완성을 붙임. 돌려주는 NameCompleter 는 칸이 가짐"""
    return NameCompleter(edit, svc, multi=True, context=context, include_self=include_self)
