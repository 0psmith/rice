"""쌀먹 Qt - 자동 수확 그림. 자동 수확을 켜 두면 다 자란 순간 바로 수확돼 카드가 '수확' 그림을 한 번도 그리지 못하므로,
게임이 세는 자동 수확 횟수(Game.auto_count)가 늘면 그 작물의 수확 그림을 잠깐(AUTO_FLASH_MS) 보여 줍니다.
기본 화면 카드(cards.py)와 미니 칸(mini.py)이 같이 씁니다."""
from PySide6.QtCore import QObject, QTimer, Signal

AUTO_FLASH_MS = 700          # 자동 수확한 작물의 수확 그림을 보이는 시간 (너무 길면 다시 자라는 모습을 가림)


def auto_counts(widget):
    """widget 이 들어 있는 창(MainWindow)의 게임이 센 자동 수확 횟수 {작물 이름: 횟수}. 아직 창에 안 붙었으면 빈 것."""
    ctl = getattr(widget.window(), "ctl", None)
    game = getattr(ctl, "game", None)
    return getattr(game, "auto_count", None) or {}


class AutoFlash(QObject):
    """작물 하나의 자동 수확 횟수를 지켜보다가 늘면 AUTO_FLASH_MS 동안 켜집니다. 꺼질 때 ended 를 보냅니다."""
    ended = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._seen = None                 # 지금까지 본 횟수 (처음 본 값은 새로 켠 화면이므로 알리지 않음)
        self.active = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(AUTO_FLASH_MS)
        self._timer.timeout.connect(self._end)

    def feed(self, n):
        """지금 횟수 n 을 알립니다. 늘었으면 켜고 True."""
        if self._seen is None or n <= self._seen:
            self._seen = n
            return False
        self._seen = n
        self.active = True
        self._timer.start()               # 이미 켜져 있으면 처음부터 다시
        return True

    def _end(self):
        self.active = False
        self.ended.emit()
