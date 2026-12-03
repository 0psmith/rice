"""쌀먹 Qt - 작업표시줄 위를 걷는 동물. Tk 버전의 list_monitors / current_monitor / work_area / sync_walkers /
make_walker_window / make_click_through / check_walker_window / check_walker_fullscreen 자리입니다.
투명하고 클릭이 통과하는 창 하나에 동물을 그립니다. 움직임 규칙은 5-1의 step_sprites를 그대로 씁니다.
모니터 정보는 Qt 화면 정보(QScreen)로 읽습니다 (이름이 윈도우 장치 이름과 같아서 Tk가 저장한 walk_monitor도 그대로 맞음)."""
import ctypes
import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from ssalmeok.ui.main.animals import draw_sprites, new_sprite, step_sprites
from ssalmeok.ui.theme.consts import (ANIMAL_BASE, ANIMAL_ZOOM, WALK_FULLSCREEN_EVERY, WALK_PAD, WALK_WINDOW_EVERY,
                       ANIMAL_TICK_MS)

SHELL_CLASSES = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")    # 바탕화면·작업표시줄은 전체 화면으로 안 봄


# ---------- 모니터 계산 (화면과 무관) ----------
def sort_monitors(mons):
    """주 모니터가 맨 앞, 나머지는 왼쪽→오른쪽, 위→아래"""
    return sorted(mons, key=lambda d: (not d["primary"], d["mon"][0], d["mon"][1]))


def pick_monitor(mons, want):
    """작업표시줄 동물을 보여 줄 모니터. 고른 모니터가 지금 없으면 주 모니터. 목록이 비면 None."""
    if not mons:
        return None
    for m in mons:
        if want and m["dev"] == want:
            return m
    return mons[0]


def walker_geo(work, zoom=ANIMAL_ZOOM):
    """동물 창의 (x, y, 너비, 높이): 작업 영역(작업표시줄 뺀 영역) 바로 아래 끝, 너비는 작업 영역 전체"""
    l, t, r, b = work
    h = ANIMAL_BASE * zoom + WALK_PAD
    return (l, b - h, max(100, r - l), h)


def monitor_label(i, m, count):
    """'모니터 1 (주)  2560×1440' (하나뿐이면 끝에 안내)"""
    w, h = m["size"]
    label = f"모니터 {i + 1}{' (주)' if m['primary'] else ''}  {w}×{h}"
    return label + "  (하나뿐이에요)" if count == 1 else label


def monitor_setting(dev, mons):
    """저장할 값: 주 모니터는 '기본'(빈 글자)으로 저장"""
    primary = next((m["dev"] for m in mons if m["primary"]), "")
    return "" if dev == primary else dev


def is_fullscreen(class_name, rect, mon):
    """맨 앞 창(class_name, rect=(왼쪽, 위, 오른쪽, 아래))이 모니터 영역 mon 전체를 덮으면 True. 바탕화면·작업표시줄은 제외."""
    if class_name in SHELL_CLASSES:
        return False
    return rect[0] <= mon[0] and rect[1] <= mon[1] and rect[2] >= mon[2] and rect[3] >= mon[3]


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
    """지금 맨 앞에 전체 화면 프로그램(게임·영상 등)이 있으면 True. 기준은 동물 창(hwnd)이 있는 모니터."""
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

    def __init__(self, game, assets, settings, is_mini, save_cb=None):
        """settings: 창 설정 딕셔너리(walk_normal / walk_mini / walk_monitor) / is_mini(): 지금 미니 화면인지"""
        self.game = game
        self.assets = assets
        self.settings = settings
        self.is_mini = is_mini
        self.save_cb = save_cb
        self.win = None
        self.hidden = False             # 전체 화면 프로그램이 앞이라 숨겨 둔 상태
        self._geo = None
        self._dev = None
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
            frames = self.assets.frames
            want = [aid for aid in self.game.farm["walk_on"] if frames(aid, "walk", False) or frames(aid, "idle", False)]
        if not want:
            self.destroy()
            return
        if self.win is None and not self.make_window():
            return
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
            geo = walker_geo(work)
            win.setGeometry(*geo)
            win.show()
            hwnd = win.hwnd()
            apply_click_through(hwnd)
            assert_topmost(hwnd)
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

    def change_monitor(self, dev):
        """고른 모니터로 작업표시줄 동물을 옮깁니다 (동물은 새 모니터 폭에서 다시 무작위 위치로)."""
        self.settings["walk_monitor"] = monitor_setting(dev, self.monitors())
        if self.win is not None:
            self.check_window()
        if self.save_cb is not None:
            self.save_cb()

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
        if step_sprites(self.win.sprites, self.win.width(), dt, now - g.last_press, g.cur_cps,
                        self.assets.frames, self.assets.period):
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
        geo = walker_geo(mon["work"])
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
