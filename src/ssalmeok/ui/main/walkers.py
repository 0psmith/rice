"""쌀먹 Qt - 작업표시줄 위를 걷는 동물. Tk 버전의 list_monitors / current_monitor / work_area / sync_walkers /
make_walker_window / make_click_through / check_walker_window / check_walker_fullscreen 자리입니다.
투명하고 클릭이 통과하는 창 하나에 동물을 그립니다. 움직임 규칙(view/sprites.py)과 모니터 고르기(view/monitors.py)는 화면 없이 계산합니다.
모니터 정보는 Qt 화면 정보(QScreen)로 읽습니다 (이름이 윈도우 장치 이름과 같아서 Tk가 저장한 walk_monitor도 그대로 맞음).
macOS 에서는 Dock 위를 걷습니다: availableGeometry 가 메뉴 막대와 Dock 을 뺀 영역이라 같은 계산(walker_geo)이 Dock 바로 위가 됩니다.
클릭 통과·맨 위는 Qt 창 속성으로 하고, 아래의 Windows 직접 호출과 전체 화면 숨기기는 Windows 에서만 합니다.
걷는 그림은 펫마다의 출력 크기(64/96/128, AnimalAssets.walk_frames)이고, 창 높이는 걷는 펫 중 가장 큰 크기에 맞춥니다
(창 아래 끝 = 작업표시줄 윗변은 그대로라 발이 같은 바닥선, 이슈 #287)."""
import ctypes
import os
import sys
import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from ssalmeok.ui.main.animals import draw_sprites
from ssalmeok.ui.theme.consts import ANIMAL_TICK_MS, WALK_FULLSCREEN_EVERY, WALK_WINDOW_EVERY
from ssalmeok.view.monitors import is_fullscreen, pick_monitor, sort_monitors, walker_geo
from ssalmeok.view.sprites import ANIMAL_DISPLAY, new_sprite, step_sprites


def read_screens():
    """연결된 모니터 목록 [{dev, mon(전체 영역), work(작업표시줄 뺀 영역), primary, size(실제 픽셀)}]. 주 모니터가 맨 앞."""
    out = []
    try:
        primary = QGuiApplication.primaryScreen()
        for s in QGuiApplication.screens():
            g, a, dpr = s.geometry(), s.availableGeometry(), s.devicePixelRatio()
            out.append({"dev": s.name(),
                        "mon": (g.left(), g.top(), g.left() + g.width(), g.top() + g.height()),
                        "work": (a.left(), a.top(), a.left() + a.width(), a.top() + a.height()),
                        "primary": s == primary,
                        "size": (round(g.width() * dpr), round(g.height() * dpr))})
    except Exception:
        return []
    return sort_monitors(out)


# ---------- 윈도우 직접 호출 (실패해도 조용히 넘어감) ----------
def apply_click_through(hwnd):
    """동물 창이 마우스 클릭을 가로채지 않게(클릭이 뒤의 창·작업표시줄로 통과) 하고 포커스도 받지 않게 함."""
    if os.name != "nt":
        return
    try:
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_LAYERED = 0x20, 0x80, 0x08000000, 0x80000
        u = ctypes.windll.user32
        get = getattr(u, "GetWindowLongPtrW", None) or u.GetWindowLongW
        setl = getattr(u, "SetWindowLongPtrW", None) or u.SetWindowLongW
        get.restype = ctypes.c_ssize_t
        get.argtypes = [ctypes.c_void_p, ctypes.c_int]
        setl.restype = ctypes.c_ssize_t
        setl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        style = get(hwnd, GWL_EXSTYLE)
        setl(hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED)
    except Exception:
        pass


def assert_topmost(hwnd):
    """다른 창이 위로 올라왔어도 다시 맨 위로 (포커스는 안 가져감)"""
    if os.name != "nt":
        return
    try:
        u = ctypes.windll.user32
        u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
        u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)      # -1 = HWND_TOPMOST
    except Exception:
        pass


def native_monitor_rect(hwnd):
    """hwnd 창이 있는 모니터의 전체 영역(실제 픽셀). 못 구하면 None."""
    if os.name != "nt":
        return None
    try:
        from ctypes import wintypes

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        u = ctypes.windll.user32
        u.MonitorFromWindow.restype = ctypes.c_void_p
        u.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
        hmon = u.MonitorFromWindow(hwnd, 2)               # 2 = 가장 가까운 모니터
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if hmon and u.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            m = mi.rcMonitor
            return (m.left, m.top, m.right, m.bottom)
    except Exception:
        pass
    return None


def fullscreen_app_active(hwnd):
    """지금 맨 앞에 전체 화면 프로그램(게임·영상 등)이 있으면 True. 기준은 동물 창(hwnd)이 있는 모니터.
    macOS 는 늘 False (전체 화면 앱은 따로 데스크톱(Spaces)을 쓰고, 동물 창은 그곳에 나오지 않음)."""
    if os.name != "nt":
        return False
    try:
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        u.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
        fg = u.GetForegroundWindow()
        if not fg:
            return False
        buf = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(fg, buf, 64)
        rc = wintypes.RECT()
        u.GetWindowRect(fg, ctypes.byref(rc))
        mon = native_monitor_rect(hwnd)
        if mon is None:
            return False
        return is_fullscreen(buf.value, (rc.left, rc.top, rc.right, rc.bottom), mon)
    except Exception:
        return False


# ---------- 걷는 창 ----------
class WalkerWindow(QWidget):
    """작업표시줄 위의 투명한 창: 테두리 없음, 맨 위, 작업 전환기에 안 나옴, 클릭이 통과함, 포커스를 안 받음"""

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        if sys.platform == "darwin":                # Mac 의 도구 창은 다른 앱을 쓰는 동안 숨겨지는데, 동물은 늘 보이게
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self.sprites = {}

    def hwnd(self):
        return int(self.winId())

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            draw_sprites(p, self.sprites, self.height())
        finally:
            p.end()


class WalkerManager:
    """작업표시줄 동물을 현재 설정·선택에 맞춥니다 (켜져 있고 고른 동물이 있을 때만 창을 만듦)."""

    def __init__(self, game, assets, settings, is_mini):
        """settings: 창 설정 딕셔너리(walk_taskbar / walk_normal / walk_mini / walk_monitor) / is_mini(): 지금 미니 화면인지.
        설정을 바꾸는 일은 ui/controller.py 가 하고, 여기서는 읽어서 맞추기만 합니다 (모니터를 바꾸면 sync 가 옮김)."""
        self.game = game
        self.assets = assets
        self.settings = settings
        self.is_mini = is_mini
        self.win = None
        self.hidden = False             # 전체 화면 프로그램이 앞이라 숨겨 둔 상태
        self._geo = None
        self._dev = None
        self.size = ANIMAL_DISPLAY      # 지금 창이 맞춘 걷는 그림 높이 (걷는 펫 중 가장 큰 출력 크기)
        self._n = 0
        self._last = time.time()
        self.timer = QTimer()
        self.timer.setInterval(ANIMAL_TICK_MS)
        self.timer.timeout.connect(self.tick)
        try:                            # 모니터가 빠지거나 꽂히면 1초를 기다리지 않고 바로 맞춤
            app = QGuiApplication.instance()
            app.screenAdded.connect(lambda s: self.check_window())
            app.screenRemoved.connect(lambda s: self.check_window())
        except Exception:
            pass

    # ----- 설정 -----
    def enabled(self):
        """이 컴퓨터에서 켜 두었고(walk_taskbar, 설정 일반 탭) 지금 화면(기본/미니)에서도 켜 두었을 때만"""
        if not self.settings.get("walk_taskbar", True):
            return False
        return bool(self.settings.get("walk_mini" if self.is_mini() else "walk_normal", True))

    def monitors(self):
        return read_screens()

    def current_monitor(self):
        return pick_monitor(self.monitors(), self.settings.get("walk_monitor", ""))

    def work_area(self):
        """(왼쪽, 위, 오른쪽, 아래): 고른 모니터에서 작업표시줄을 뺀 영역. 못 구하면 None."""
        m = self.current_monitor()
        return m["work"] if m else None

    # ----- 맞추기 -----
    def sync(self):
        want = []
        if self.enabled():
            want = [aid for aid in self.game.farm["walk_on"] if self.assets.available(aid)]
        if not want:
            self.destroy()
            return
        size = max([ANIMAL_DISPLAY] + [self.assets.walk_size(aid) for aid in want])
        moved = size != self.size
        self.size = size
        if self.win is None and not self.make_window():
            return
        if moved or (self.current_monitor() or {}).get("dev") != self._dev:      # 고른 모니터·창 높이가 바뀌었으면 옮김
            self.check_window()
        sprites = self.win.sprites
        for aid in list(sprites):
            if aid not in want:
                del sprites[aid]
        for aid in want:
            if aid not in sprites:
                sprites[aid] = new_sprite()
        if not self.timer.isActive():
            self._last = time.time()
            self.timer.start()
        self.win.update()

    def make_window(self):
        work = self.work_area()
        if work is None:
            return False
        try:
            win = WalkerWindow()
            geo = walker_geo(work, self.size)
            win.setGeometry(*geo)
            win.show()
            hwnd = win.hwnd()
            apply_click_through(hwnd)
            assert_topmost(hwnd)
            if sys.platform == "darwin":            # 모든 데스크톱(Spaces)에 보이게 (Mac 화면일 때만, 실패해도 그대로 걸음)
                from ssalmeok.platform.mac.windows import float_on_all_spaces
                float_on_all_spaces(win)
        except Exception:
            return False
        self.win = win
        self._geo = geo
        self._dev = (self.current_monitor() or {}).get("dev")
        self.hidden = False
        return True

    def destroy(self):
        self.timer.stop()
        if self.win is not None:
            try:
                self.win.hide()
                self.win.deleteLater()
            except Exception:
                pass
        self.win = None
        self._geo = None
        self._dev = None
        self.hidden = False

    shutdown = destroy

    # ----- 타이머: 50ms마다 -----
    def tick(self):
        """동물 위치·동작 갱신, 1초마다 창 위치·모니터 확인, 0.3초마다 전체 화면 확인. 작업표시줄 동물은 최소화 중에도 계속 움직입니다."""
        win = self.win
        if win is None:
            self.timer.stop()
            return
        now = time.time()
        dt = min(0.2, max(0.0, now - self._last))
        self._last = now
        self._n += 1
        if self._n % WALK_WINDOW_EVERY == 0:
            self.check_window()
        if self._n % WALK_FULLSCREEN_EVERY == 0:
            self.check_fullscreen()
        if self.win is None or self.hidden:
            return
        g = self.game
        if step_sprites(self.win.sprites, self.win.width(), dt, g.idle_secs(), g.cur_cps,
                        self.assets.walk_frames, self.assets.period, size_of=self.assets.walk_size):
            self.win.update()

    def check_fullscreen(self):
        """전체 화면 프로그램이 앞이면 동물 창을 숨기고, 아니면 다시 보입니다."""
        if self.win is None:
            return
        full = fullscreen_app_active(self.win.hwnd())
        if full and not self.hidden:
            self.win.hide()
            self.hidden = True
        elif not full and self.hidden:
            self.win.show()
            assert_topmost(self.win.hwnd())
            self.hidden = False

    def check_window(self):
        """작업표시줄 위치·크기나 고른 모니터가 바뀌었거나 윈도우가 창을 옮겨 놨으면 동물 창을 다시 맞추고, 맨 위로 올립니다.
        고른 모니터가 없어지면 주 모니터로 걷고, 돌아오면 다시 원래 모니터로 옵니다."""
        win = self.win
        if win is None:
            return
        mon = self.current_monitor()
        if mon is None:
            return
        self.check_fullscreen()
        geo = walker_geo(mon["work"], self.size)
        actual = (win.x(), win.y(), win.width(), win.height())
        if any(abs(a - b) > 1 for a, b in zip(actual, geo)):
            win.setGeometry(*geo)                      # 절전에서 깨어나며 윈도우가 옮겨 놓은 경우도 여기서 되돌림
        self._geo = geo
        if mon["dev"] != self._dev:                    # 다른 모니터로 바뀌면 동물을 새 폭에서 다시 무작위 위치로
            self._dev = mon["dev"]
            for sp in win.sprites.values():
                sp["x"] = None
                sp["shown"] = None
        if not self.hidden:
            assert_topmost(win.hwnd())
