"""쌀먹 Qt - 펫 관리 화면의 움직이는 미리보기 (디버그 창과 콘텐츠 관리 창의 펫 탭이 같이 씀).
GIF는 프레임을 그림으로 모두 꺼낸 뒤 QMovie 를 바로 버립니다.
QMovie 가 파일을 열어 둔 채로 있으면 윈도우에서 그 폴더의 이름을 바꾸거나 지울 수 없기 때문입니다.
시트 그림(png)은 게임과 같은 규칙(ui/main/animals.AnimalAssets.cut_sheet)으로 잘라 보여 줍니다."""
import os

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QMovie
from PySide6.QtWidgets import QLabel

from ssalmeok.ui.main.animals import AnimalAssets
from ssalmeok.view.sprites import DEFAULT_PERIOD

MAX_FRAMES = 120                 # 미리보기로 꺼낼 최대 프레임 수
DEFAULT_DELAY = 100              # 프레임 간격을 모를 때 (ms)
_cache = {}                      # (경로, 수정 시각, 크기) -> (프레임 목록, 간격 목록)


def gif_frames(path):
    """GIF의 프레임 그림과 프레임 간격(ms). 읽지 못하면 ([], [])."""
    try:
        st = os.stat(path)
    except OSError:
        return [], []
    key = (os.path.normcase(os.path.abspath(path)), st.st_mtime_ns, st.st_size)
    if key in _cache:
        return _cache[key]
    frames, delays = [], []
    mv = QMovie(path)
    try:
        i = 0
        while i < MAX_FRAMES and mv.jumpToFrame(i):
            frames.append(mv.currentPixmap())
            d = mv.nextFrameDelay()
            delays.append(d if d > 0 else DEFAULT_DELAY)
            i += 1
    finally:
        mv.setFileName("")           # 파일을 놓음 (함수가 끝나면 QMovie 도 바로 사라짐: 부모가 없음)
    _cache[key] = (frames, delays)
    return frames, delays


def sheet_frames(aid, path):
    """시트 그림을 모션별 (프레임 목록, 간격 ms 목록) 으로 자릅니다. 못 자르면 {}"""
    try:
        sh = AnimalAssets.cut_sheet(aid, path)
    except Exception:
        sh = None
    if not sh:
        return {}
    out = {}
    for m, frames in sh["frames"].items():
        fps = sh["fps"].get(m)
        delay = int(1000 / max(float(fps), 0.5)) if fps else int(DEFAULT_PERIOD.get(m, 0.2) * 1000)
        out[m] = (frames, [delay] * len(frames))
    return out


def fit(pm, box):
    """그림을 box x box 안에 맞춥니다. 작으면 정수 배로 키우고(도트가 흐려지지 않게), 크면 비율을 지켜 줄임."""
    w, h = pm.width(), pm.height()
    if w <= 0 or h <= 0:
        return pm
    if w <= box and h <= box:
        z = max(1, min(box // w, box // h))
        return pm if z == 1 else pm.scaled(w * z, h * z, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    return pm.scaled(box, box, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class Anim(QLabel):
    """프레임 그림을 돌려 보여 주는 칸 (box x box). 보일 때만 타이머가 돕니다."""

    def __init__(self, box, parent=None):
        super().__init__(parent)
        self.box = box
        self.setObjectName("clear")
        self.setFixedSize(box, box)
        self.setAlignment(Qt.AlignCenter)
        self.frames, self.delays, self.i = [], [], 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.step)

    def set_frames(self, frames, delays=None):
        """frames: QPixmap 목록, delays: 프레임마다 ms (생략하면 DEFAULT_DELAY)"""
        self.frames = [fit(pm, self.box) for pm in frames]
        self.delays = list(delays or [DEFAULT_DELAY] * len(frames))
        self.i = 0
        self.timer.stop()
        if self.frames:
            self.setPixmap(self.frames[0])
            self.setText("")
            if self.isVisible():
                self.timer.start(self.delays[0])
        else:
            self.clear()

    def set_gif(self, path):
        if path:
            self.set_frames(*gif_frames(path))
        else:
            self.set_frames([])

    def set_empty(self, text):
        self.set_frames([])
        self.setText(text)

    def step(self):
        if len(self.frames) < 2 or not self.isVisible():
            return
        self.i = (self.i + 1) % len(self.frames)
        self.setPixmap(self.frames[self.i])
        self.timer.start(max(20, self.delays[self.i % len(self.delays)]))

    def showEvent(self, e):
        super().showEvent(e)
        if len(self.frames) > 1 and not self.timer.isActive():
            self.timer.start(self.delays[self.i % len(self.delays)])

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()
