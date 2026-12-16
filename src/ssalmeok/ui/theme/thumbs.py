"""쌀먹 Qt - 스킨·효과 시트의 작은 그림(썸네일). 상점 배경 탭·도감·마이페이지 카드가 씁니다 (이슈 #198).
시트 PNG 는 프레임을 가로로 이어 붙인 큰 그림(기본 화면 8064 x 400 등)이라, 첫 프레임 한 장을 쓰려 해도 PNG 전체를
디코드해야 합니다 (QImageReader.setClipRect 는 PNG 에서 시간을 줄이지 못함). 스킨 하나에 약 18ms 라 목록이 길면 화면이 멈춥니다.
- 디스크 캐시: 만든 썸네일을 저장 폴더 thumbs/ 에 PNG 로 둡니다. 이름은 원본 경로·크기·고친 시각·목표 크기로 정해서
  원본(내장 그림, 받아 둔 서버 그림)이나 쓸 프레임 번호(thumb_frame, 이슈 #209)가 바뀌면 새 이름이 됩니다. 다음부터는 작은 PNG 만 읽습니다 (약 0.3ms).
  파일이 THUMB_DISK_MAX 개를 넘으면 오래 안 쓴 것부터 지웁니다. 바꿔치기해도 내 목록의 작은 그림만 달라집니다.
- 백그라운드: Loader 가 워커 쓰레드에서 render 를 부르고, 결과(QImage)는 큐로 받아 화면 쓰레드의 타이머가 꺼내
  QPixmap 으로 바꾼 뒤 콜백을 부릅니다. 워커에는 QObject 를 넘기지 않습니다 (이슈 #120: 화면 쓰레드 밖에서 QObject 가
  지워지면 죽음). QImage 읽기·자르기·줄이기·저장은 어느 쓰레드에서나 됩니다.
render 는 Qt 화면 없이(QImage 만) 돌아서 테스트할 수 있습니다."""
import hashlib
import os
import queue
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QCoreApplication, Qt, QTimer
from PySide6.QtGui import QImage, QPixmap

THUMB_VERSION = 1           # 만드는 방법이 바뀌면 올림 (예전 캐시 파일을 쓰지 않게)
THUMB_DIR = "thumbs"        # 저장 폴더 안의 캐시 폴더
THUMB_DISK_MAX = 600        # 디스크 캐시 파일 수 상한 (넘으면 오래 안 쓴 것부터 지움)
WORKERS = 2                 # 썸네일을 만드는 워커 쓰레드 수
POLL_MS = 30                # 화면 쓰레드가 결과를 꺼내는 간격 (기다리는 것이 있을 때만 돔)

LOADING = object()          # 아직 만드는 중 (콜백으로 받음)


def disk_name(path, size, w, h, frame=1):
    """디스크 캐시 파일 이름. 원본이 없으면 OSError. size: 프레임 하나의 (너비, 높이), frame: 쓸 프레임 번호(1부터)"""
    st = os.stat(path)
    raw = f"{THUMB_VERSION}|{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}|{size[0]}x{size[1]}|{w}x{h}|f{frame}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:32] + ".png"


def _first_frame(path, size, w, h, frame=1):
    """시트의 frame 번째(1부터, 시트보다 크면 마지막) 프레임을 가운데 기준으로 잘라 w x h 로 맞춘 QImage. 못 읽으면 None"""
    from ssalmeok.core.content import clamp_frame, sheet_cell, sheet_grid
    from ssalmeok.ui.theme.skinart import cover_rect
    img = QImage(path)
    if img.isNull():
        return None
    grid = sheet_grid(img.width(), img.height(), size)
    fx, fy, fw, fh = sheet_cell(img.width(), img.height(), grid, clamp_frame(frame, grid[0] * grid[1]) - 1)
    x, y, cw, ch = cover_rect(fw, fh, w, h)
    out = img.copy(fx + x, fy + y, cw, ch)
    if out.width() != w or out.height() != h:
        out = out.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return out


def _cached(cache_dir, name, w, h):
    """디스크 캐시의 그림 (크기가 맞을 때만). 쓴 시각을 고쳐 오래 안 쓴 것부터 지우게 함"""
    p = os.path.join(cache_dir, name)
    if not os.path.isfile(p):
        return None
    img = QImage(p)
    if img.isNull() or img.width() != w or img.height() != h:
        return None
    try:
        os.utime(p)
    except OSError:
        pass
    return img


_pruned = set()             # 이번 실행에 정리한 캐시 폴더


def prune(cache_dir, keep=THUMB_DISK_MAX):
    """캐시 파일이 keep 개를 넘으면 오래 안 쓴(고친 시각이 이른) 것부터 지웁니다. 지운 수"""
    try:
        names = [n for n in os.listdir(cache_dir) if n.endswith(".png")]
    except OSError:
        return 0
    if len(names) <= keep:
        return 0
    stamped = []
    for n in names:
        try:
            stamped.append((os.path.getmtime(os.path.join(cache_dir, n)), n))
        except OSError:
            pass
    stamped.sort()
    gone = 0
    for _, n in stamped[:len(stamped) - keep]:
        try:
            os.remove(os.path.join(cache_dir, n))
            gone += 1
        except OSError:
            pass
    return gone


def _save(img, cache_dir, name):
    """디스크 캐시에 씁니다 (실패하면 조용히 넘어감: 다음에 다시 만듦)"""
    try:
        os.makedirs(cache_dir, exist_ok=True)
        dest = os.path.join(cache_dir, name)
        tmp = f"{dest}.{os.getpid()}.{time.monotonic_ns()}.tmp"
        if img.save(tmp, "PNG"):
            os.replace(tmp, dest)
        elif os.path.exists(tmp):
            os.remove(tmp)
        if cache_dir not in _pruned:
            _pruned.add(cache_dir)
            prune(cache_dir)
    except OSError:
        pass


def render(sources, w, h, cache_dir=None, frame=1):
    """sources([(시트 경로, 프레임 크기)]) 중 처음 읽히는 시트의 frame 번째(1부터, 기본 첫) 프레임을 w x h 로. 디스크 캐시가 있으면 그것을 씁니다.
    어느 쓰레드에서나 부를 수 있습니다 (QImage 만 씀). 그림이 없으면 None"""
    if w <= 0 or h <= 0:
        return None
    for path, size in sources:
        try:
            name = disk_name(path, size, w, h, frame)
        except OSError:
            continue
        if cache_dir:
            img = _cached(cache_dir, name, w, h)
            if img is not None:
                return img
        img = _first_frame(path, size, w, h, frame)
        if img is None:
            continue
        if cache_dir:
            _save(img, cache_dir, name)
        return img
    return None


def _work(done, job, sources, w, h, cache_dir, frame=1):
    """워커 쓰레드: 만들어서 결과 큐에 넣습니다 (QObject 를 건드리지 않음)"""
    try:
        img = render(sources, w, h, cache_dir, frame)
    except Exception:
        img = None
    done.put((job, img))


class Loader:
    """썸네일을 워커 쓰레드에서 만들고, 화면 쓰레드에서 콜백으로 돌려줍니다. 같은 일(job)을 여러 곳이 기다리면 한 번만 만듭니다.
    on_result(job, QPixmap 또는 None) 은 콜백보다 먼저 불립니다 (캐시에 넣는 쪽)."""

    def __init__(self, on_result=None):
        self.on_result = on_result
        self.done = queue.Queue()
        self.waiting = {}           # job -> [콜백]
        self.pool = None
        self.timer = None

    def busy(self):
        return bool(self.waiting)

    def submit(self, job, sources, w, h, cache_dir, callback, frame=1):
        """job(열쇠)을 만들기 시작하거나, 이미 만드는 중이면 콜백만 더합니다."""
        cbs = self.waiting.get(job)
        if cbs is not None:
            if callback is not None:
                cbs.append(callback)
            return
        self.waiting[job] = [callback] if callback is not None else []
        if self.pool is None:
            self.pool = ThreadPoolExecutor(WORKERS, thread_name_prefix="thumbs")
        self.pool.submit(_work, self.done, job, list(sources), w, h, cache_dir, frame)
        self._start_timer()

    def _start_timer(self):
        app = QCoreApplication.instance()
        if app is None:
            return
        if self.timer is None:
            self.timer = QTimer(app)
            self.timer.setInterval(POLL_MS)
            self.timer.timeout.connect(self.deliver)
        if not self.timer.isActive():
            self.timer.start()

    def deliver(self):
        """화면 쓰레드: 끝난 결과를 꺼내 콜백을 부릅니다. 기다리는 것이 없으면 타이머를 멈춥니다."""
        while True:
            try:
                job, img = self.done.get_nowait()
            except queue.Empty:
                break
            cbs = self.waiting.pop(job, [])
            pm = QPixmap.fromImage(img) if img is not None and not img.isNull() else None
            if self.on_result is not None:
                try:
                    self.on_result(job, pm)
                except Exception:
                    pass
            for cb in cbs:
                try:
                    cb(pm)
                except Exception:             # 그새 지워진 위젯 등: 그 콜백만 건너뜀
                    pass
        if not self.waiting and self.timer is not None:
            self.timer.stop()

    def wait(self, timeout=10.0):
        """기다리는 것이 모두 끝나 콜백까지 불릴 때까지 기다립니다 (테스트·화면 그림 저장용). 다 끝났으면 True"""
        end = time.monotonic() + timeout
        while self.waiting and time.monotonic() < end:
            self.deliver()
            if self.waiting:
                time.sleep(0.005)
        self.deliver()
        return not self.waiting
