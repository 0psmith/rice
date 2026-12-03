"""쌀먹 Qt - 동물: 그림 불러오기(스프라이트 시트, 없으면 GIF)와 기본 화면 아래 동물 줄.
Tk 버전의 animal_sheet / cut_sheet / animal_frames / sync_animals / animal_tick / animal_step 자리입니다.
움직임 규칙(step_sprites)은 화면과 무관하게 따로 두어, 뒤에 작업표시줄 동물이 같은 규칙을 그대로 씁니다."""
import glob
import os
import random
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QMovie, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from ssalmeok.core.animals import ANIMAL_BY_ID, ANIMAL_DIR, SHEET_ROWS
from ssalmeok.paths import resource_path
from ssalmeok.ui.theme.consts import (ANIMAL_ACCEL, ANIMAL_BASE, ANIMAL_DECEL, ANIMAL_DISPLAY, ANIMAL_FACE_RIGHT, ANIMAL_REST_SEC,
                       ANIMAL_SPEED_MAX, ANIMAL_SPEED_MIN, ANIMAL_SPEED_PER_CPS, ANIMAL_TICK_MS, ANIMAL_ZOOM,
                       SHEET_FPS)

STRIP_H = ANIMAL_BASE * ANIMAL_ZOOM + 6       # 동물 줄 높이 (동물이 없어도 자리는 그대로)
DEFAULT_PERIOD = {"walk": 0.13, "idle": 0.32, "rest": 0.44}      # GIF 동물의 프레임 간격(초)


# ---------- 시트 자르기 계획 (화면과 무관한 계산) ----------
def cut_plan(sw, sh, want, is_empty):
    """시트(가로 sw, 세로 sh)를 상태별 프레임 칸 좌표로 나눕니다. 프레임 한 변 = 시트 높이 / 3.
    want: animals.json의 {"walk": 4, ...} (프레임 수, 안 적었으면 첫 빈 칸에서 끝) / is_empty(x0, y0, fs): 칸이 비었는지.
    돌려주는 값: (프레임 한 변, {"walk": [(x0, y0), ...], "idle": [...], "rest": [...]}) 또는 None"""
    fs = sh // len(SHEET_ROWS)
    if fs < 1 or sw < fs:
        return None
    cols = sw // fs
    plan = {}
    for r, state in enumerate(SHEET_ROWS):
        n = int(want.get(state, 0)) or cols
        n = min(n, cols)
        row = []
        for c in range(n):
            x0, y0 = c * fs, r * fs
            if not want.get(state) and is_empty(x0, y0, fs):
                break
            row.append((x0, y0))
        plan[state] = row
    if not plan.get("idle") and not plan.get("walk"):
        return None
    return fs, plan


# ---------- 그림 불러오기 ----------
def _zoom(pm, z):
    """정수 배로 키웁니다 (도트가 흐려지지 않게 FastTransformation)"""
    if z <= 1:
        return pm
    return pm.scaled(pm.width() * z, pm.height() * z, Qt.IgnoreAspectRatio, Qt.FastTransformation)


def fit_plan(w, h, target=ANIMAL_DISPLAY):
    """원본 프레임(w x h)을 화면에 보일 크기(높이 target 안)로 맞추는 방법.
    target 이하: 넘지 않는 정수 배로 키움 ('zoom', 배율) — 32px면 2배, 16px면 4배, 48·64px면 1배. 도트가 흐려지지 않음.
    target보다 큼(96·128px 등): 높이 target에 맞게 줄임 ('shrink', 새 너비, target)."""
    if h <= 0 or w <= 0:
        return ("zoom", 1)
    if h <= target:
        return ("zoom", max(1, target // h))
    return ("shrink", max(1, round(w * target / h)), target)


def fit_pixmap(pm, target=ANIMAL_DISPLAY):
    """동물 프레임 그림을 fit_plan에 따라 화면 크기로 맞춥니다."""
    plan = fit_plan(pm.width(), pm.height(), target)
    if plan[0] == "zoom":
        return _zoom(pm, plan[1])
    return pm.scaled(plan[1], plan[2], Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def gif_path(aid, state):
    """동물 GIF 파일. <id>_<상태>_32px.gif 가 있으면 그것을, 없으면 크기 표시가 다른 같은 이름(<id>_<상태>_64px.gif 등)을 찾습니다. 없으면 None."""
    base = os.path.join(ANIMAL_DIR, aid)
    path = resource_path(os.path.join(base, f"{aid}_{state}_32px.gif"))
    if os.path.exists(path):
        return path
    found = sorted(glob.glob(os.path.join(resource_path(base), f"{aid}_{state}_*px.gif")))
    return found[0] if found else None


def _flip(pm):
    return QPixmap.fromImage(pm.toImage().mirrored(True, False))


class AnimalAssets:
    """동물 그림 저장소. 시트가 있으면 시트에서 자르고, 없으면 GIF를 씁니다. 한 번 읽은 것은 다시 읽지 않습니다."""

    def __init__(self):
        self.sheets = {}        # 동물 id -> {"frames": {상태: [QPixmap]}, "fps": {...}} 또는 None
        self.cache = {}         # (id, 상태, 좌우반전) -> 확대·반전한 프레임 목록

    def sheet(self, aid):
        """동물 스프라이트 시트를 상태별 프레임(원본 크기)으로 자릅니다. 시트가 없거나 읽기 실패면 None → GIF 사용."""
        if aid in self.sheets:
            return self.sheets[aid]
        res = None
        try:
            for path in (resource_path(os.path.join(ANIMAL_DIR, aid, f"{aid}_sheet.png")),
                         resource_path(os.path.join(ANIMAL_DIR, f"{aid}_sheet.png"))):
                if os.path.exists(path):
                    res = self.cut_sheet(aid, path)
                    break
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

    def period(self, aid, state):
        """시트 동물의 프레임 간격(초). GIF 동물이면 None (기본 간격 사용)."""
        sh = self.sheets.get(aid)
        return (1.0 / max(sh["fps"].get(state, 8), 0.5)) if sh else None

    def frames(self, aid, state, flip):
        """동물 동작(idle/walk/rest) 프레임 목록(확대·반전 적용). 시트가 있으면 시트, 없으면 GIF. 없으면 []."""
        key = (aid, state, flip)
        if key in self.cache:
            return self.cache[key]
        frames = []
        try:
            sh = self.sheet(aid)
            if sh:
                for pm in sh["frames"].get(state, []):
                    pm = fit_pixmap(pm)
                    frames.append(_flip(pm) if flip else pm)
            else:
                path = gif_path(aid, state)
                if path is not None:
                    mv = QMovie(path)
                    i = 0
                    while i < 60 and mv.jumpToFrame(i):
                        pm = fit_pixmap(mv.currentPixmap())
                        frames.append(_flip(pm) if flip else pm)
                        i += 1
        except Exception:
            frames = []
        self.cache[key] = frames
        return frames


# ---------- 움직임 규칙 (화면과 무관) ----------
def new_sprite(rng=random):
    return {
        "x": None,           # 칸 너비가 정해진 뒤 첫 갱신 때 무작위로 정함
        "shown": None,
        "dir": rng.choice((-1, 1)), "speed": 0.0,
        "mult": rng.uniform(0.8, 1.2), "state": "idle", "fi": 0, "ft": 0.0,
        "turn": rng.uniform(8, 20),
        "img": None,
    }


def step_sprites(sprites, W, dt, idle_for, cps, frames_of, period_of, rng=random):
    """동물들의 위치·동작을 dt초만큼 진행합니다. 보이는 그림이나 위치가 바뀌었으면 True.
    W: 칸 너비 / idle_for: 마지막 키 입력 뒤 지난 초 / cps: 초당 타자 수
    frames_of(id, 상태, 좌우반전) -> 그림 목록 / period_of(id, 상태) -> 프레임 간격(초) 또는 None(GIF)"""
    if W < 100:                      # 아직 화면에 배치되기 전
        return False
    size = ANIMAL_BASE * ANIMAL_ZOOM
    changed = False
    for sp in sprites.values():     # 시작 위치: 칸 전체에서 무작위 (서로 너무 붙지 않게)
        if sp["x"] is None:
            placed = [o["x"] for o in sprites.values() if o["x"] is not None]
            x = rng.uniform(0, max(1, W - size))
            for _ in range(20):
                if all(abs(x - p) >= size * 0.9 for p in placed):
                    break
                x = rng.uniform(0, max(1, W - size))
            sp["x"] = x
    base = 0.0
    if cps > 0:
        base = min(ANIMAL_SPEED_MAX, ANIMAL_SPEED_MIN + cps * ANIMAL_SPEED_PER_CPS)
    for aid, sp in sprites.items():
        target = base * sp["mult"]
        if target > sp["speed"]:
            sp["speed"] = min(target, sp["speed"] + ANIMAL_ACCEL * dt)
        else:
            sp["speed"] = max(target, sp["speed"] - ANIMAL_DECEL * dt)   # 서서히 줄어듦
        if sp["speed"] > 3:
            state = "walk"
        else:
            sp["speed"] = 0.0
            state = "rest" if idle_for >= ANIMAL_REST_SEC else "idle"
        if state != sp["state"]:
            sp["state"] = state
            sp["fi"] = 0
            sp["ft"] = 0.0
        if state == "walk":
            sp["x"] += sp["dir"] * sp["speed"] * dt
            sp["turn"] -= dt
            if sp["x"] <= 0:
                sp["x"], sp["dir"] = 0, 1
            elif sp["x"] >= W - size:
                sp["x"], sp["dir"] = max(0, W - size), -1
            elif sp["turn"] <= 0:
                sp["dir"] = -sp["dir"]
            if sp["turn"] <= 0:
                sp["turn"] = rng.uniform(8, 20)
        face_flip = (sp["dir"] > 0) != ANIMAL_FACE_RIGHT
        frames = frames_of(aid, state, face_flip) or frames_of(aid, "idle", face_flip)
        if not frames:
            continue
        period = period_of(aid, state) or DEFAULT_PERIOD[state]
        if state == "walk":
            period *= max(0.5, min(2.5, 60.0 / max(sp["speed"], 1.0)))   # 빠를수록 발도 빨리
        sp["ft"] += dt
        while sp["ft"] >= period:
            sp["ft"] -= period
            sp["fi"] += 1
        img = frames[sp["fi"] % len(frames)]
        shown = (id(img), int(sp["x"]))
        if shown != sp["shown"]:             # 그림이나 위치가 바뀐 때만 다시 그림
            sp["img"] = img
            sp["shown"] = shown
            changed = True
    return changed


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
        self.setFixedHeight(STRIP_H)
        self._last = time.time()
        self.timer = QTimer(self)
        self.timer.setInterval(ANIMAL_TICK_MS)
        self.timer.timeout.connect(self.tick)

    def available(self, aid):
        """걷는 그림이나 서 있는 그림이 하나라도 있는 동물인지"""
        return bool(self.assets.frames(aid, "walk", False) or self.assets.frames(aid, "idle", False))

    def sync(self, want_ids):
        """켜 둔 동물 목록에 맞춥니다 (그림이 없는 동물은 빼고). 끄면 동물만 사라지고 줄 높이는 그대로."""
        want = [aid for aid in want_ids if self.available(aid)]
        for aid in list(self.sprites):
            if aid not in want:
                del self.sprites[aid]
        for aid in want:
            if aid not in self.sprites:
                self.sprites[aid] = new_sprite()
        if self.sprites and not self.timer.isActive():
            self._last = time.time()
            self.timer.start()
        self.update()

    def tick(self):
        """50ms마다 동물 위치·동작을 갱신 (걷는 동물이 없어지면 멈춤). 미니 화면이나 최소화 중엔 쉽니다."""
        if not self.sprites:
            self.timer.stop()
            return
        now = time.time()
        dt = min(0.2, max(0.0, now - self._last))
        self._last = now
        if not self.isVisible() or self.window().isMinimized():
            return
        g = self.game
        if step_sprites(self.sprites, self.width(), dt, now - g.last_press, g.cur_cps,
                        self.assets.frames, self.assets.period):
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        try:
            draw_sprites(p, self.sprites, self.height())
        finally:
            p.end()
