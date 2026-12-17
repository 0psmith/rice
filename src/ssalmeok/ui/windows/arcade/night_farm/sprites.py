"""밤의 농장 지키기 - 그날의 밤에 쓰는 그림 (Art).

그림마다 멀어질수록 안개색에 잠기는 LEVELS 벌을 미리 만들어 둡니다(프레임마다 어둡게 칠하면 느림).
읽기가 한꺼번에 몰려 앱이 멈추지 않게 일을 잘게 나눠 두고, 소개 화면이 load_step() 을 틈틈이 부릅니다.
그림 파일이 없거나 깨졌으면 투명한 그림으로 대신해 판은 그대로 돕니다."""
import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRadialGradient

from ssalmeok.core.arcade.night_farm.maps import MAPS, SIZE
from ssalmeok.core.balance import night_farm as B
from ssalmeok.paths import resource_path

LEVELS = 11                 # 0 은 원래 색, 마지막은 안개
DEEPEST = 0.93              # 마지막 벌이 안개색에 잠기는 정도
CELL = 64                   # 바닥 그림에서 맵 한 칸의 px
SKY_W, SKY_H = 2284, 260
ARGB = QImage.Format_ARGB32_Premultiplied
Plus = QPainter.CompositionMode_Plus

# 맵마다 멀리 보이는 안개색과 등불색
FOG = {"paddy": "#10122c", "orchard": "#240f33", "green": "#0a202a", "barn": "#17111c", "snow": "#1c2f55"}
LAMP = {"paddy": (225, 122, 40), "orchard": (232, 118, 60), "green": (150, 205, 170), "barn": (235, 130, 45), "snow": (235, 150, 70)}
MIST = "#39465a"            # 규칙 '짙은 안개'의 안개색
ENEMY_FRAMES, BOSS_FRAMES = 8, 6
PROPS = ("barrel", "lantern", "riceball", "corn", "melon", "crate")


def blank(w, h):
    i = QImage(w, h, ARGB)
    i.fill(Qt.transparent)
    return i


def load(name, w=0, h=0):
    """resources/arcade/night_farm/<name>.png. 없거나 깨졌거나 크기가 다르면 투명한 w x h 그림"""
    i = QImage(resource_path(f"arcade/night_farm/{name}.png"))
    if i.isNull() or (w and i.width() != w) or (h and i.height() != h):
        return blank(w or 64, h or 64)
    return i.convertToFormat(ARGB)


def cut(sheet, n):
    w = sheet.width() // n
    return [sheet.copy(k * w, 0, w, sheet.height()) for k in range(n)]


def tint(img, color):
    """그림이 있는 자리에만 color 를 덮음"""
    out = img.copy()
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    p.fillRect(out.rect(), color)
    p.end()
    return out


def sink(img, fog, every=1):
    """안개에 잠기는 LEVELS 벌. every 가 2 면 두 단계가 한 벌을 같이 씀 (큰 그림의 메모리를 반으로)"""
    out = []
    for k in range(LEVELS):
        if k % every:
            out.append(out[-1])
            continue
        c = QColor(fog)
        c.setAlphaF(DEEPEST * k / (LEVELS - 1))
        out.append(QPixmap.fromImage(tint(img, c) if k else img))
    return out


def halo(img, color, r=2):
    """그림 둘레의 빛나는 테두리 (정예)"""
    s = tint(img, QColor(color))
    out = blank(img.width(), img.height())
    p = QPainter(out)
    for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r), (1, 1), (-1, 1), (1, -1), (-1, -1)):
        p.drawImage(dx, dy, s)
    p.end()
    return QPixmap.fromImage(out)


def glow(size, rgb, power=1.0):
    """가운데가 밝은 동그란 빛"""
    i = blank(size, size)
    p = QPainter(i)
    g = QRadialGradient(size / 2, size / 2, size / 2)
    for k in range(9):
        g.setColorAt(k / 8, QColor(*rgb, int(255 * power * (1 - k / 8) ** 2)))
    p.fillRect(0, 0, size, size, g)
    p.end()
    return QPixmap.fromImage(i)


class Sheet:
    """적 하나의 그림: frames[프레임][벌], white[프레임] 맞았을 때, gold[프레임] 정예 테두리, src[프레임] 원래 그림(조각낼 때)"""

    def __init__(self, n):
        self.frames, self.white, self.gold, self.src = [None] * n, [None] * n, [None] * n, [None] * n


class Art:
    def __init__(self, night):
        self.night = night
        self.map = MAPS[night.map_id]
        self.fog = QColor(MIST if "fog" in night.rule else FOG[night.map_id])
        self.sheets, self.props, self.walls = {}, {}, {}
        self.fx, self.glows, self.guns, self.gun_light = {}, {}, {}, {}
        self.icons = []
        self.floor = self.sky = self.red_sky = None
        self.light = None
        self.jobs = list(self._jobs())
        self.total = len(self.jobs)

    # ── 나눠 읽기 ─────────────────────────────────────────
    def load_step(self):
        """일 하나를 하고 남은 비율(0 이면 다 읽음)을 돌려줌"""
        if self.jobs:
            fn, *args = self.jobs.pop(0)
            fn(*args)
        return len(self.jobs) / self.total

    def load_all(self):
        while self.jobs:
            self.load_step()
        return self

    @property
    def ready(self):
        return not self.jobs

    def _jobs(self):
        yield (self._glows,)
        yield (self._sky,)
        for i in (1, 2):
            yield self._wall, i
        yield (self._floor,)
        yield (self._lamps,)
        yield (self._icons,)
        for name in PROPS:
            yield self._prop, name
        for i in (1, 2):
            yield self._prop, f"{self.night.map_id}{i}"
        yield self._fx, "boom", 12
        yield self._fx, "melon", 12
        yield self._fx, "poof", 8
        yield self._fx, "dust", 8
        yield self._fx, "muzzle", 4
        yield self._fx, "flame", 6
        for g in B.GUNS:
            yield self._gun, g["id"]
        for kind in B.ENEMIES:
            self.sheets[kind] = Sheet(ENEMY_FRAMES)
            for f in range(ENEMY_FRAMES):
                yield self._frame, f"enemies/{kind}", kind, f, ENEMY_FRAMES, 128
        self.sheets["mound"] = Sheet(2)
        for f in range(2):
            yield self._frame, "enemies/mound", "mound", f, 2, 128
        for kind in dict.fromkeys(self.night.bosses):
            self.sheets[kind] = Sheet(BOSS_FRAMES)
            for f in range(BOSS_FRAMES):
                yield self._frame, f"bosses/{kind}", kind, f, BOSS_FRAMES, 256

    # ── 일 하나하나 ───────────────────────────────────────
    def _frame(self, name, kind, f, n, size):
        img = cut(load(name, size * n, size), n)[f]
        s = self.sheets[kind]
        s.src[f] = img
        s.frames[f] = sink(img, self.fog, 1 if n == ENEMY_FRAMES else 2)
        s.white[f] = QPixmap.fromImage(tint(img, QColor(255, 250, 235, 165)))
        if n == ENEMY_FRAMES:
            s.gold[f] = halo(img, "#ffd24a")

    def _prop(self, name):
        img = load("props/" + name)
        self.props[name] = sink(img, self.fog)

    def _wall(self, i):
        self.walls[i] = sink(load(f"walls/{self.night.map_id}{i}", 128, 128), self.fog)

    def _sky(self):
        img = load("skies/" + self.night.map_id, SKY_W, SKY_H)
        mist = QColor(self.fog)
        mist.setAlpha(150 if "fog" in self.night.rule else 60 if "slip" in self.night.rule else 0)
        self.sky = QPixmap.fromImage(tint(img, mist))
        self.red_sky = QPixmap.fromImage(tint(img, QColor(150, 20, 30, 120)))

    def _floor(self):
        """바닥 한 장: 그림을 깔고 벽 아래 그늘. 자국은 판마다 이것을 베껴 그 위에 그림"""
        tile = load("floors/" + self.night.map_id, CELL * 4, CELL * 4)
        side = SIZE * CELL
        img = QImage(side, side, QImage.Format_RGB32)
        img.fill(self.fog)
        p = QPainter(img)
        for y in range(0, side, tile.height()):
            for x in range(0, side, tile.width()):
                p.drawImage(x, y, tile)
        for x, y in self.map.walls:
            cx, cy = (x + 0.5) * CELL, (y + 0.5) * CELL
            g = QRadialGradient(cx, cy, CELL * 1.1)
            g.setColorAt(0.45, QColor(6, 5, 18, 170))
            g.setColorAt(1, QColor(6, 5, 18, 0))
            p.fillRect(QRectF(cx - CELL * 1.2, cy - CELL * 1.2, CELL * 2.4, CELL * 2.4), g)
        p.end()
        self.floor = img

    def _lamps(self):
        """등불이 바닥에 비친 자리와, 칸마다 얼마나 밝은지"""
        p = QPainter(self.floor)
        p.fillRect(self.floor.rect(), QColor(20, 24, 70, 70))       # 밤빛
        p.setCompositionMode(Plus)
        for x, y in self.map.lamps:
            g = QRadialGradient(x * CELL, y * CELL, CELL * 3.4)
            for k in range(7):
                g.setColorAt(k / 6, QColor(*LAMP[self.night.map_id], int(150 * (1 - k / 6) ** 1.6)))
            p.fillRect(QRectF((x - 4) * CELL, (y - 4) * CELL, CELL * 8, CELL * 8), g)
        p.end()
        self.light = [[min(1.0, sum(max(0.0, 1 - math.hypot(x + 0.5 - a, y + 0.5 - b) / 4) for a, b in self.map.lamps))
                       for x in range(SIZE)] for y in range(SIZE)]

    def _icons(self):
        """강화 카드 아이콘 (balance 의 UPGRADES 순서)"""
        n = len(B.UPGRADES)
        self.icons = [QPixmap.fromImage(i) for i in cut(load("upgrades", 48 * n, 48), n)]

    def _fx(self, name, n):
        self.fx[name] = [QPixmap.fromImage(i) for i in cut(load("fx/" + name), n)]

    def _gun(self, name):
        frames = cut(load("guns/" + name, 1280, 220), 4)
        self.guns[name] = [QPixmap.fromImage(i) for i in frames]
        # 쏠 때 총이 불빛을 받은 모습
        self.gun_light[name] = [QPixmap.fromImage(tint(i, QColor(255, 190, 90, 120))) for i in frames]

    def _glows(self):
        for name, rgb in (("orange", (255, 150, 50)), ("red", (255, 60, 40)), ("green", (110, 255, 120)), ("yellow", (255, 220, 110)),
                          ("violet", (190, 90, 255)), ("white", (255, 250, 230)), ("blue", (90, 170, 255)), ("lamp", LAMP[self.night.map_id])):
            self.glows[name] = glow(96, rgb)
