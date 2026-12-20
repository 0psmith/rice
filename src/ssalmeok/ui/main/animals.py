"""쌀먹 Qt - 동물: 그림 불러오기(스프라이트 시트, 없으면 GIF)와 기본 화면 아래 동물 줄.
Tk 버전의 animal_sheet / cut_sheet / animal_frames / sync_animals / animal_tick / animal_step 자리입니다.
자르기·크기 맞춤 계획과 움직임 규칙(step_sprites)은 view/sprites.py 에 있고, 작업표시줄 동물도 같은 규칙을 씁니다.
그림 파일 찾기: 서버 펫이면 받아 둔 파일(ANIMAL_BY_ID[id]["files"], 저장 폴더의 pets/)을 먼저 쓰고, 없으면 exe 에 든
resources/animals 의 파일을 씁니다. 동물 목록이 바뀌면(core.animals.generation) 읽어 둔 그림을 스스로 비웁니다.
걷는 그림(동물 줄·작업표시줄)은 펫마다의 출력 크기(core.animals.pet_size, 64/96/128)로 맞춘 walk_frames 를 쓰고,
다른 곳(뽑기 결과·마이페이지·도감·친구 농장 카드)은 늘 64 로 맞춘 frames 를 씁니다 (이슈 #287).
동물 줄 높이는 켜 둔 펫 중 가장 큰 출력 크기에 맞춰 늘고 줄며(기본 STRIP_H), 발은 늘 줄 아래에서 2px 위입니다."""
import glob
import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QMovie, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from ssalmeok.core import animals as core_animals
from ssalmeok.core.animals import ANIMAL_BY_ID, ANIMAL_DIR, pet_size
from ssalmeok.paths import resource_path
from ssalmeok.ui.theme.consts import ANIMAL_TICK_MS
from ssalmeok.view.pet_preview import TAG as PET_TAG
from ssalmeok.view.sprites import (ANIMAL_DISPLAY, SHEET_FPS, cut_plan, new_sprite, step_sprites,
                                   walk_plan)

STRIP_PAD = 6                                 # 동물 줄 높이 = 가장 큰 걷는 그림 높이 + 이 여유
STRIP_H = ANIMAL_DISPLAY + STRIP_PAD          # 기본 동물 줄 높이 (동물이 없거나 모두 64px 일 때, 동물이 없어도 자리는 그대로)


def strip_height(sizes):
    """동물 줄 높이: 켜 둔 펫 출력 크기 중 가장 큰 것 + 여유. 64 보다 작게 하지 않음 (예전 높이 그대로)"""
    return max([ANIMAL_DISPLAY] + [int(s) for s in sizes]) + STRIP_PAD


# ---------- 그림 불러오기 ----------
def _zoom(pm, z):
    """정수 배로 키웁니다 (도트가 흐려지지 않게 FastTransformation)"""
    if z <= 1:
        return pm
    return pm.scaled(pm.width() * z, pm.height() * z, Qt.IgnoreAspectRatio, Qt.FastTransformation)


def walk_pixmap(pm, size=ANIMAL_DISPLAY):
    """동물 그림 한 장을 출력 크기 size 로 맞춥니다 (view/sprites.walk_plan, 64 면 예전 fit_plan 그대로).
    키울 때는 가까운 픽셀로 (도트가 흐려지지 않게)"""
    plan = walk_plan(pm.width(), pm.height(), size)
    if plan[0] == "zoom":
        return _zoom(pm, plan[1])
    if plan[0] == "pixel":
        return pm.scaled(plan[1], plan[2], Qt.IgnoreAspectRatio, Qt.FastTransformation)
    return pm.scaled(plan[1], plan[2], Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def server_file(aid, kind):
    """서버 펫으로 받아 둔 그림 파일 (kind: walk/idle/rest/sheet). 없으면 None"""
    files = ANIMAL_BY_ID.get(aid, {}).get("files")
    path = files.get(kind) if isinstance(files, dict) else None
    return path if path and os.path.isfile(path) else None


def is_server_pet(aid):
    """서버 펫인지 (받아 둔 그림 목록이 있음). 서버 펫은 내장 시트보다 서버 그림을 먼저 씁니다."""
    return isinstance(ANIMAL_BY_ID.get(aid, {}).get("files"), dict)


def sheet_path(aid):
    """동물 스프라이트 시트 파일. 서버 펫이면 받아 둔 시트(없으면 None: 서버 GIF를 씀), 아니면 resources 의 시트."""
    if is_server_pet(aid):
        return server_file(aid, "sheet")
    for path in (resource_path(os.path.join(ANIMAL_DIR, aid, f"{aid}_sheet.png")),
                 resource_path(os.path.join(ANIMAL_DIR, f"{aid}_sheet.png"))):
        if os.path.exists(path):
            return path
    return None


def gif_path(aid, state):
    """동물 GIF 파일. 서버 펫으로 받아 둔 파일이 있으면 그것을 씁니다.
    없으면 resources 의 <id>_<상태>_32px.gif, 그것도 없으면 크기 표시가 다른 같은 이름(<id>_<상태>_64px.gif 등). 없으면 None."""
    path = server_file(aid, state)
    if path is not None:
        return path
    base = os.path.join(ANIMAL_DIR, aid)
    path = resource_path(os.path.join(base, f"{aid}_{state}_32px.gif"))
    if os.path.exists(path):
        return path
    folder = glob.escape(resource_path(base))     # 설치 경로에 [ ] 가 있어도 글자 그대로 찾게 (glob 문자 묶음으로 안 읽게)
    found = sorted(glob.glob(os.path.join(folder, f"{aid}_{state}_*px.gif")))
    return found[0] if found else None


def _flip(pm):
    return QPixmap.fromImage(pm.toImage().flipped(Qt.Orientation.Horizontal))


class AnimalAssets:
    """동물 그림 저장소. 시트가 있으면 시트에서 자르고, 없으면 GIF를 씁니다. 한 번 읽은 것은 다시 읽지 않습니다."""

    def __init__(self):
        self.sheets = {}        # 동물 id -> {"frames": {상태: [QPixmap]}, "fps": {...}} 또는 None
        self.cache = {}         # (id, 상태, 좌우반전[, 출력 크기]) -> 확대·반전한 프레임 목록 (64 는 크기를 키에 안 넣음)
        self.gen = core_animals.generation()

    def _fresh(self):
        """동물 목록이 바뀌었으면(서버 펫을 받음, 디버그 창에서 고침) 읽어 둔 그림을 비웁니다."""
        gen = core_animals.generation()
        if gen != self.gen:
            self.clear()

    def sheet(self, aid):
        """동물 스프라이트 시트를 상태별 프레임(원본 크기)으로 자릅니다. 시트가 없거나 읽기 실패면 None → GIF 사용."""
        self._fresh()
        if aid in self.sheets:
            return self.sheets[aid]
        res = None
        try:
            path = sheet_path(aid)
            if path is not None:
                res = self.cut_sheet(aid, path)
        except Exception:
            res = None
        self.sheets[aid] = res
        return res

    @staticmethod
    def cut_sheet(aid, path):
        sheet = QPixmap(path)
        if sheet.isNull():
            return None
        img = sheet.toImage()

        def is_empty(x0, y0, fs):               # 칸의 모든 점이 투명하면 True
            for y in range(y0, y0 + fs):
                for x in range(x0, x0 + fs):
                    if (img.pixel(x, y) >> 24) & 0xFF:
                        return False
            return True

        info = ANIMAL_BY_ID.get(aid, {})
        got = cut_plan(sheet.width(), sheet.height(), info.get("frames", {}), is_empty)
        if got is None:
            return None
        fs, plan = got
        frames = {state: [sheet.copy(x0, y0, fs, fs) for (x0, y0) in cells] for state, cells in plan.items()}
        fps = dict(SHEET_FPS)
        fps.update({k: float(v) for k, v in info.get("fps", {}).items()})
        return {"frames": frames, "fps": fps}

    def clear(self):
        """읽어 둔 그림을 모두 잊습니다 (디버그 창에서 동물 그림·목록을 바꾼 뒤 다시 읽게)."""
        self.sheets.clear()
        self.cache.clear()
        self.gen = core_animals.generation()

    def available(self, aid):
        """걷는 그림이나 서 있는 그림이 하나라도 있는 동물인지 (화면 안 줄과 작업표시줄이 같이 씀)"""
        return bool(self.frames(aid, "walk", False) or self.frames(aid, "idle", False))

    def period(self, aid, state):
        """시트 동물의 프레임 간격(초). GIF 동물이면 None (기본 간격 사용)."""
        self._fresh()
        sh = self.sheets.get(aid)
        return (1.0 / max(sh["fps"].get(state, 8), 0.5)) if sh else None

    def frames(self, aid, state, flip):
        """동물 동작(idle/walk/rest) 프레임 목록(64px 에 맞춤·반전 적용). 시트가 있으면 시트, 없으면 GIF. 없으면 [].
        출력 크기와 상관없는 곳(뽑기 결과·마이페이지·도감 등)이 씁니다. 걷는 그림은 walk_frames."""
        return self._frames(aid, state, flip, ANIMAL_DISPLAY)

    def walk_size(self, aid):
        """그 펫이 동물 줄·작업표시줄에서 걷는 출력 크기 (px, core.animals.pet_size)"""
        return pet_size(aid)

    def walk_frames(self, aid, state, flip):
        """동물 줄·작업표시줄에서 걷는 그림: 그 펫의 출력 크기(64/96/128)로 맞춘 프레임 목록. 64 면 frames 와 같은 목록"""
        return self._frames(aid, state, flip, self.walk_size(aid))

    def _frames(self, aid, state, flip, size):
        self._fresh()
        key = (aid, state, flip) if size == ANIMAL_DISPLAY else (aid, state, flip, size)
        if key in self.cache:
            return self.cache[key]
        frames = []
        try:
            sh = self.sheet(aid)
            if sh:
                for pm in sh["frames"].get(state, []):
                    pm = walk_pixmap(pm, size)
                    frames.append(_flip(pm) if flip else pm)
            else:
                path = gif_path(aid, state)
                if path is not None:
                    mv = QMovie(path)
                    i = 0
                    while i < 60 and mv.jumpToFrame(i):
                        pm = walk_pixmap(mv.currentPixmap(), size)
                        frames.append(_flip(pm) if flip else pm)
                        i += 1
        except Exception:
            frames = []
        self.cache[key] = frames
        return frames


class AnimalStills:
    """동물 멈춤 그림(서 있는 첫 장, 없으면 걷기 첫 장) 캐시. 뽑기 창 결과·마이페이지 내동물·도감 칸이 씁니다.
    zoom: 2배가 기본 크기 (AnimalAssets 프레임 그대로), 4면 그 2배. 동물 목록이 바뀌면(서버 펫을 받음) 스스로 비웁니다."""

    def __init__(self, assets):
        self.assets = assets
        self.cache = {}
        self.gen = core_animals.generation()

    def clear(self):
        self.cache.clear()

    def get(self, aid, zoom=2):
        """그림 또는 None"""
        gen = core_animals.generation()
        if self.gen != gen:
            self.gen = gen
            self.cache.clear()
        key = (aid, zoom)
        if key not in self.cache:
            try:
                frames = self.assets.frames(aid, "idle", False) or self.assets.frames(aid, "walk", False)
            except Exception:
                frames = None
            pm = frames[0] if frames else None
            if pm is not None and zoom > 2:
                pm = _zoom(pm, zoom // 2)
            self.cache[key] = pm
        return self.cache[key]


def draw_sprites(painter, sprites, h):
    """동물들을 높이 h인 칸 아래에서 2px 위에 발을 맞춰 그립니다 (화면 안 줄과 작업표시줄 창이 같이 씀)."""
    for sp in sprites.values():
        img = sp["img"]
        if img is not None and sp["x"] is not None:
            painter.drawPixmap(int(sp["x"]), h - 2 - img.height(), img)


# ---------- 기본 화면 아래 동물 줄 ----------
class AnimalStrip(QWidget):
    """기본 화면 아래의 동물 줄. 켜 둔 동물만 걷고, 줄(높이)은 동물이 없어도 그대로 둡니다. 미니엔 없음."""

    def __init__(self, game, assets, parent=None):
        super().__init__(parent)
        self.game = game
        self.assets = assets
        self.sprites = {}
        self.preview = None         # 펫 탭에서 걸어 보는 펫 id (sprites 에 들어 있을 때만 '미리보기' 표시를 붙임)
        self.setFixedHeight(STRIP_H)
        self._last = time.time()
        self.timer = QTimer(self)
        self.timer.setInterval(ANIMAL_TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.active = False         # 화면에 보이는지 (MainWindow.sync_render 가 정함). 안 보이면 타이머를 멈춤

    def set_active(self, on):
        """창이 보이고 기본 화면일 때만 움직입니다. 최소화하거나 미니 화면이면 타이머를 멈추고, 돌아오면 다시 켭니다."""
        self.active = bool(on)
        self.sync_timer()

    def sync_timer(self):
        run = self.active and bool(self.sprites)
        if run and not self.timer.isActive():
            self._last = time.time()
            self.timer.start()
        elif not run and self.timer.isActive():
            self.timer.stop()

    def sync(self, want_ids, preview=None):
        """켜 둔 동물 목록에 맞춥니다 (그림이 없는 동물은 빼고). 끄면 동물만 사라지고 줄 높이는 기본 높이 그대로.
        출력 크기가 64 보다 큰 펫이 있으면 줄 높이를 그만큼 키웁니다 (strip_height). 줄 높이가 바뀌었으면 True
        (MainWindow 가 창 높이를 다시 맞춤).
        preview: 펫 탭에서 걸어 보는 펫 id (want_ids 에 들어 있어야 걷고, 작은 '미리보기' 표시가 붙음)"""
        self.preview = preview
        want = [aid for aid in want_ids if self.assets.available(aid)]
        for aid in list(self.sprites):
            if aid not in want:
                del self.sprites[aid]
        for aid in want:
            if aid not in self.sprites:
                self.sprites[aid] = new_sprite()
        h = strip_height(self.assets.walk_size(aid) for aid in want)
        grew = self.minimumHeight() != h           # 고정 높이 (setFixedHeight 는 최소 = 최대)
        if grew:
            self.setFixedHeight(h)
        self.sync_timer()
        self.update()
        return grew

    def tick(self):
        """50ms마다 동물 위치·동작을 갱신 (걷는 동물이 없어지면 멈춤). 미니 화면이나 최소화 중엔 타이머가 꺼져 있습니다."""
        if not self.sprites or not self.active:
            self.timer.stop()
            return
        now = time.time()
        dt = min(0.2, max(0.0, now - self._last))
        self._last = now
        if not self.isVisible() or self.window().isMinimized():
            return
        g = self.game
        if step_sprites(self.sprites, self.width(), dt, g.idle_secs(), g.cur_cps,
                        self.assets.walk_frames, self.assets.period, size_of=self.assets.walk_size):
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            draw_sprites(p, self.sprites, self.height())
            sp = self.sprites.get(self.preview) if self.preview is not None else None
            if sp is not None and sp["img"] is not None and sp["x"] is not None:
                self._draw_tag(p, sp)
        finally:
            p.end()

    def _draw_tag(self, p, sp):
        """미리보기 동물 머리 위에 작은 '미리보기' 표시를 겹쳐 그립니다 (동물 가운데, 줄 밖으로 나가지 않게).
        세로는 그 동물 그림 윗변에서 4px 위 (줄을 꽉 채운 동물이면 줄 맨 위: 예전과 같음)"""
        font = p.font()
        font.setPixelSize(10)
        font.setBold(True)
        p.setFont(font)
        fm = p.fontMetrics()
        w, h = fm.horizontalAdvance(PET_TAG) + 8, fm.height() + 2
        x = int(sp["x"]) + (sp["img"].width() - w) // 2
        x = max(0, min(self.width() - w, x))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        y = max(0, self.height() - 2 - sp["img"].height() - (STRIP_PAD - 2))
        p.drawRoundedRect(x, y, w, h, 4, 4)
        p.setPen(QColor(255, 255, 255))
        p.drawText(x, y, w, h, Qt.AlignCenter, PET_TAG)
