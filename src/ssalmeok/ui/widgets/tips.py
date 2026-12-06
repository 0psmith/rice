"""쌀먹 Qt - 말풍선. Qt 기본 말풍선(QToolTip)은 0.7초쯤 기다렸다 뜨고, 자리를 Qt가 마음대로 옮기고, 마우스 커서와 겹치면
들어갔다 나갔다 하며 깜빡입니다. 그래서 Tk 버전처럼 직접 만든 말풍선 창을 씁니다.
- 마우스가 위젯에 들어가는 순간 바로 뜸 (위젯 위쪽: 왼쪽 끝 맞춤, 아래 끝이 위젯 위 2px / 위에 자리가 없으면 아래쪽)
- 말풍선 창은 마우스를 받지 않아서(마우스가 지나가는 창) 커서와 겹쳐도 깜빡이지 않음
- 떠 있는 동안 글자가 바뀌면 같이 고침
말풍선 글자는 위젯의 setToolTip(set_tip)으로 정하고, 이 모듈은 보여 주는 때와 자리만 맡습니다.
이벤트 필터는 앱 전체가 아니라 set_tip 으로 말풍선을 단 위젯에만 붙입니다 (모든 위젯의 모든 이벤트를 파이썬이 보지 않게).
그래서 말풍선은 꼭 set_tip 으로 답니다 (setToolTip 만 부르면 Qt 기본 말풍선이 뜸)."""
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtWidgets import QLabel, QWidget

TIP_GAP = 2                # 말풍선과 위젯 사이 간격 (px)
NOTE_MS = 2200             # show_note 안내가 보이는 시간 (ms)
_note_timer = None         # show_note 를 숨기는 타이머
_note_text = [""]          # 마지막으로 보인 안내 글 (그 사이 다른 말풍선으로 바뀌었으면 숨기지 않음)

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


def tip_pos(wx, wy, ww, wh, tw, th, area=None):
    """말풍선(tw x th) 자리. 위젯(wx, wy, ww, wh) 위쪽에 왼쪽 끝을 맞추고, 위에 자리가 없으면 아래쪽에 둡니다.
    area(왼쪽, 위, 너비, 높이)를 주면 그 안에 들어오게 밉니다 (오른쪽 끝·아래 끝을 넘지 않게)."""
    x = wx
    y = wy - th - TIP_GAP
    if area is not None:
        left, top, aw, ah = area
        if y < top:
            y = wy + wh + TIP_GAP
        x = max(left, min(x, left + aw - tw))
        y = max(top, min(y, top + ah - th))
    return x, y


def _place(w, tip):
    """말풍선을 위젯 위쪽에 맞춥니다. 위젯이 있는 화면의 작업 영역 밖으로 나가지 않게 밉니다."""
    g = w.mapToGlobal(QPoint(0, 0))
    try:
        a = w.screen().availableGeometry()
        area = (a.x(), a.y(), a.width(), a.height())
    except Exception:
        area = None
    tip.move(*tip_pos(g.x(), g.y(), w.width(), w.height(), tip.width(), tip.height(), area))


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
    """말풍선을 숨깁니다. 화면 전체가 바뀔 때(메뉴를 열 때 등)만 씁니다. 일부만 바뀌면 hide_if_within 을 씁니다."""
    global _current
    _current = None
    if _tip is not None:
        _tip.hide()


def show_note(w, text, ms=NOTE_MS):
    """위젯 w 위쪽에 짧은 안내 글을 말풍선 창으로 잠깐(ms) 보입니다 (예: 바구니가 꽉 차 수확하지 못함). 상자를 띄우지 않습니다.
    마우스가 w 를 떠나거나 시간이 지나면 숨습니다."""
    global _current, _note_timer
    if not text:
        return
    _current = w
    tip = _window()
    tip.setText(text)
    tip.adjustSize()
    _place(w, tip)
    tip.show()
    tip.raise_()
    if _note_timer is None:
        _note_timer = QTimer(QCoreApplication.instance())
        _note_timer.setSingleShot(True)
        _note_timer.timeout.connect(_end_note)
    _note_text[0] = text
    _note_timer.start(ms)


def _end_note():
    """안내 시간이 끝남: 아직 그 안내가 보이면 숨깁니다 (그 사이 다른 말풍선으로 바뀌었으면 그대로)."""
    if _tip is not None and _tip.isVisible() and _tip.text() == _note_text[0]:
        hide_all()


def hide_if_within(container):
    """말풍선을 띄운 위젯이 container 이거나 그 안에 있을 때만 숨깁니다 (지우거나 숨길 부분만).
    다른 곳(예: 상점 머리의 코인 숫자)에 떠 있는 말풍선은 그대로 둡니다. 같은 창 안의 위젯만 '안'으로 봅니다."""
    w = _current
    if w is None:
        return
    try:
        inside = w is container or container.isAncestorOf(w)
    except RuntimeError:                 # 말풍선을 띄운 위젯이 이미 지워짐
        inside = True
    if inside:
        hide_all()


def text_changed(w):
    """set_tip이 말풍선 글자를 바꿨을 때: 마우스를 올려 둔 위젯이면 바로 새 글자로 다시 보여 줍니다."""
    if _current is w:
        _show(w)


class InstantTips(QObject):
    """말풍선을 단 위젯에 붙는 이벤트 필터: 마우스가 들어가면 보이고, 나가면 숨기고, Qt 기본 말풍선은 막음"""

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


def _get_filter():
    global _filter
    if _filter is None:
        _filter = InstantTips(QCoreApplication.instance())
    return _filter


def watch(w):
    """w 에 말풍선 필터를 붙입니다 (set_tip 이 부름). 위젯마다 한 번만 붙이고, 위젯이 지워지면 Qt가 같이 뗍니다."""
    if getattr(w, "_instant_tip", False):
        return
    w.installEventFilter(_get_filter())
    w._instant_tip = True


def install(app):
    """앱을 켤 때 부릅니다: 말풍선 필터를 앱에 딸린 것으로 미리 만들어 둡니다. 앱 전체에 붙이지는 않습니다 (watch 참고)."""
    global _filter
    if _filter is None:
        _filter = InstantTips(app)
    return _filter
