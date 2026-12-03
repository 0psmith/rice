"""쌀먹 Qt - 말풍선. Qt 기본 말풍선(QToolTip)은 0.7초쯤 기다렸다 뜨고, 자리를 Qt가 마음대로 옮기고, 마우스 커서와 겹치면
들어갔다 나갔다 하며 깜빡입니다. 그래서 Tk 버전처럼 직접 만든 말풍선 창을 씁니다.
- 마우스가 위젯에 들어가는 순간 바로 뜸 (위젯 위쪽: 왼쪽 끝 맞춤, 아래 끝이 위젯 위 2px / 위에 자리가 없으면 아래쪽)
- 말풍선 창은 마우스를 받지 않아서(마우스가 지나가는 창) 커서와 겹쳐도 깜빡이지 않음
- 떠 있는 동안 글자가 바뀌면 같이 고침
말풍선 글자는 위젯의 setToolTip(set_tip)으로 정하고, 이 모듈은 보여 주는 때와 자리만 맡습니다."""
from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtWidgets import QLabel, QWidget

TIP_GAP = 2                # 말풍선과 위젯 사이 간격 (px)

_current = None            # 지금 말풍선을 보여 주는 위젯
_filter = None             # 이벤트 필터 (살아 있게 붙들어 둠)
_tip = None                # 말풍선 창
_css = ""                  # 말풍선 모양 (스킨·글꼴을 따라 apply_look이 바꿈)


class TipWindow(QLabel):
    """말풍선 창: 테두리 없는 맨 위 창, 포커스를 안 받고 마우스도 받지 않음"""

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus)
        self.setObjectName("tipwin")
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setTextFormat(Qt.PlainText)


def _window():
    global _tip
    if _tip is None:
        _tip = TipWindow()
        _tip.setStyleSheet(_css)
    return _tip


def apply_look(css):
    """말풍선 모양(스타일시트)을 바꿉니다. 스킨·글꼴이 바뀔 때 부릅니다."""
    global _css
    _css = css
    if _tip is not None:
        _tip.setStyleSheet(css)


def _place(w, tip):
    """말풍선을 위젯 위쪽에 맞춥니다. 위에 자리가 없으면 아래쪽, 오른쪽이 모자라면 왼쪽으로 밀어 화면 안에 둡니다."""
    g = w.mapToGlobal(QPoint(0, 0))
    try:
        scr = w.screen().availableGeometry()
    except Exception:
        scr = None
    x = g.x()
    y = g.y() - tip.height() - TIP_GAP
    if scr is not None:
        if y < scr.top():
            y = g.y() + w.height() + TIP_GAP
        if x + tip.width() > scr.right():
            x = scr.right() - tip.width()
        x = max(x, scr.left())
    tip.move(x, y)


def _show(w):
    global _current
    text = w.toolTip()
    if not text:
        hide_all()
        return
    _current = w
    tip = _window()
    if tip.text() != text:
        tip.setText(text)
    tip.adjustSize()                       # 글자에 맞는 크기를 먼저 정한 뒤에 자리를 잡음 (자리가 흔들리지 않게)
    _place(w, tip)
    if not tip.isVisible():
        tip.show()
    tip.raise_()


def hide_all():
    """말풍선을 숨깁니다. 위젯이 사라지거나 숨겨질 때(올려 둔 채로) 불러 줍니다."""
    global _current
    _current = None
    if _tip is not None:
        _tip.hide()


def text_changed(w):
    """set_tip이 말풍선 글자를 바꿨을 때: 마우스를 올려 둔 위젯이면 바로 새 글자로 다시 보여 줍니다."""
    if _current is w:
        _show(w)


class InstantTips(QObject):
    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Enter:
            if isinstance(obj, QWidget) and obj.toolTip():
                _show(obj)
        elif t == QEvent.Leave:
            if obj is _current:
                hide_all()
        elif t == QEvent.ToolTip:
            if isinstance(obj, QWidget) and obj.toolTip():
                return True                  # 기본 말풍선(느린 것)은 막음
        return False


def install(app):
    global _filter
    _filter = InstantTips(app)
    app.installEventFilter(_filter)
