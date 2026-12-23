"""낮의 들판 지키기 - 그날의 들판에 쓰는 그림 (Art).

그리는 중에는 그림을 만들지 않도록 모든 그림을 여기서 미리 굽습니다: 좌우 뒤집은 판, 맞았을 때의 흰 판, 정예의 1.5배 판과
금빛 테두리, 볍씨·낫·깃털의 16방향 회전, 피해 숫자 글자, 그림자, 빛. 바닥(타일·물·울타리·물웅덩이·장식·장애물)은 맵 한 장
(2048x2048)으로 구워 화면에는 보이는 부분만 옮깁니다.
읽기가 한꺼번에 몰려 앱이 멈추지 않게 일을 잘게 나눠 두고, 소개 화면이 load_step() 을 틈틈이 부릅니다.
그림 파일이 없거나 깨졌으면 색 도형으로 대신해 판은 그대로 돕니다."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient, QTransform)

from ssalmeok.core.arcade.day_field import maps as M
from ssalmeok.core.arcade.day_field.maps import CELL, MAPS
from ssalmeok.core.arcade.day_field.world import World
from ssalmeok.core.balance import day_field as B
from ssalmeok.paths import resource_path
from ssalmeok.ui.theme.style import FAMILY

ARGB = QImage.Format_ARGB32_Premultiplied
DIRS = 16                   # 회전 그림의 방향 수
ENEMY_FRAMES = BOSS_FRAMES = 5
ENEMY_PX, BOSS_PX = 32, 96
ELITE_PX = round(ENEMY_PX * B.ELITE_SIZE)
PET_PX = 32
GROUND_BANDS = 8            # 바닥을 몇 번에 나눠 굽나
INK = QColor(25, 28, 44)
SHADOWS = (12, 18, 24, 32, 44, 64, 96)
DIGITS = "0123456789+-"
DIGIT_STYLES = {"white": "#fff8e8", "gold": "#ffd23e", "green": "#7dff8a", "red": "#ff6a5a"}
GLOWS = {"gold": (255, 210, 80), "white": (255, 252, 235), "blue": (110, 190, 255), "green": (120, 255, 140),
         "red": (255, 80, 60), "orange": (255, 150, 50), "pink": (255, 120, 200), "cyan": (110, 240, 255), "violet": (190, 120, 255)}

# 적마다 (몸, 짙은 색, 밝은 색): 그림이 없을 때의 도형과 쓰러질 때 튀는 파편
ENEMY_COLORS = {"aphid": ("#9ad84a", "#4e8a2a", "#e4f79a"), "hopper": ("#d9c040", "#8a7a22", "#fff08a"),
                "caterpillar": ("#d88a3a", "#8a4a22", "#ffd08a"), "mouse": ("#c8a8c8", "#7a5a7a", "#ffe0f0"),
                "crow": ("#5a4a8a", "#2a2244", "#a89ae0"), "boar": ("#8a5233", "#4a2a1a", "#d8a878"),
                "crow_king": ("#5a3aa0", "#2a1a50", "#ffd23e"), "toad": ("#b8a03a", "#6a5a1a", "#f0e08a"),
                "beetle": ("#a0482a", "#4a1a12", "#ffb070")}
# 맵마다 (바닥, 바닥 어두운 점, 꽃 색 둘): 바닥 그림이 없을 때와 장식 꽃
MAP_COLORS = {"paddy": ("#c8b060", "#a8904a", ("#fff4c0", "#ffd860")), "orchard": ("#7ab850", "#5e9a3c", ("#ff8a8a", "#ffffff")),
              "greenhouse": ("#68a848", "#4e8a36", ("#ffd0f0", "#ffe070")), "creek": ("#78b858", "#5c9a40", ("#a8d8ff", "#ffffff")),
              "sunflower": ("#98cc60", "#78ac48", ("#ffd23e", "#ff9a3a"))}
WATER = ("#4a9ad0", "#2a6aa0", "#bfe8ff")
GEM_COLORS = ("#6ab8ff", "#5ee07a", "#c084ff")
ITEM_COLORS = {"food": "#fff8f0", "magnet": "#e04a4a", "chest": "#c08a3a"}
CARD_COLORS = {"weapon": "#e8a040", "passive": "#58b0e0", "food": "#f0f0f0"}


# ── 그림 다루기 ───────────────────────────────────────────
def blank(w, h):
    i = QImage(max(1, int(w)), max(1, int(h)), ARGB)
    i.fill(Qt.transparent)
    return i


def load(name, w=0, h=0):
    """resources/arcade/day_field/<name>.png. 없거나 깨졌거나 크기가 다르면 None (부른 쪽이 도형으로 대신함)"""
    i = QImage(resource_path(f"arcade/day_field/{name}.png"))
    if i.isNull() or (w and i.width() != w) or (h and i.height() != h):
        return None
    return i.convertToFormat(ARGB)


def cut(sheet, n):
    w = sheet.width() // n
    return [sheet.copy(k * w, 0, w, sheet.height()) for k in range(n)]


def scaled(img, w, h, smooth=False):
    if img.width() == w and img.height() == h:
        return img
    return img.scaled(int(w), int(h), Qt.IgnoreAspectRatio, Qt.SmoothTransformation if smooth else Qt.FastTransformation)


def flipped(img):
    return img.flipped(Qt.Orientation.Horizontal)


def tint(img, color):
    """그림이 있는 자리에만 color 를 덮음"""
    out = img.copy()
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return out


def halo(img, color, r=2):
    """그림 둘레의 빛나는 테두리 (정예)"""
    s = tint(img, QColor(color))
    out = blank(img.width() + 2 * r, img.height() + 2 * r)
    p = QPainter(out)
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r + 1:
                p.drawImage(r + dx, r + dy, s)
    p.end()
    return out


def rotations(img, base=0.0, n=DIRS):
    """img 를 n 방향으로 돌린 그림 (img 는 base 라디안 쪽을 보고 있음). [k] 는 각도 k * 2π/n 쪽"""
    out = []
    for k in range(n):
        t = QTransform().rotate(math.degrees(k * math.tau / n - base))
        out.append(QPixmap.fromImage(img.transformed(t, Qt.SmoothTransformation)))
    return out


def dir_of(angle, n=DIRS):
    """각도(라디안) -> rotations 목록의 번호"""
    return round(angle / math.tau * n) % n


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


def blob(size, body, dark, light, eye=True, bob=0):
    """그림이 없을 때의 동그란 몸 (외곽선, 밝은 점, 눈)"""
    i = blank(size, size)
    p = QPainter(i)
    p.setRenderHint(QPainter.Antialiasing)
    r = size * 0.36
    c = QPointF(size / 2, size / 2 + bob)
    p.setPen(QPen(QColor(dark), max(1.5, size / 16)))
    p.setBrush(QColor(body))
    p.drawEllipse(c, r, r * 0.86)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(light))
    p.drawEllipse(c + QPointF(-r * 0.35, -r * 0.35), r * 0.25, r * 0.2)
    if eye:
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(c + QPointF(r * 0.45, -r * 0.15), r * 0.22, r * 0.22)
        p.setBrush(INK)
        p.drawEllipse(c + QPointF(r * 0.52, -r * 0.15), r * 0.1, r * 0.12)
    p.end()
    return i


def icon_box(size, color, inner=None):
    """그림이 없을 때의 네모 아이콘"""
    i = blank(size, size)
    p = QPainter(i)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(INK, max(1.0, size / 16)))
    p.setBrush(QColor(color))
    m = size * 0.14
    p.drawRoundedRect(QRectF(m, m, size - 2 * m, size - 2 * m), size * 0.18, size * 0.18)
    if inner:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(inner))
        p.drawEllipse(QPointF(size / 2, size / 2), size * 0.16, size * 0.16)
    p.end()
    return i


def cell_hash(*xs):
    h = 2166136261
    for x in xs:
        h = ((h ^ (x & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
    return h


class Look:
    """생물 하나의 그림: frames[뒤집음 0/1][프레임], white[뒤집음][프레임] 맞았을 때, halo[뒤집음][프레임] 정예 금빛 테두리(없으면 None)"""

    def __init__(self, imgs, gold=False):
        self.px = imgs[0].width()
        self.frames = [[QPixmap.fromImage(i) for i in imgs], [QPixmap.fromImage(flipped(i)) for i in imgs]]
        whites = [tint(i, QColor(255, 255, 255, 235)) for i in imgs]
        self.white = [[QPixmap.fromImage(i) for i in whites], [QPixmap.fromImage(flipped(i)) for i in whites]]
        self.halo = None
        if gold:
            halos = [halo(i, "#ffd23e") for i in imgs]
            self.halo = [[QPixmap.fromImage(i) for i in halos], [QPixmap.fromImage(flipped(i)) for i in halos]]


class Art:
    def __init__(self, field, pet_id):
        self.field, self.pet_id = field, pet_id
        self.map = MAPS[field.map_id]
        self.ground = None
        self._img = None
        self.enemies, self.bosses, self.weapons, self.cards, self.cards_tiny = {}, {}, {}, {}, {}
        self.chests, self.gems, self.items, self.glows, self.shadows, self.digits = {}, [], {}, {}, {}, {}
        self.pet = {}
        self.gems_big, self.feather, self._tiles = [], [], []
        self.puddle_cells = frozenset()
        self.jobs = list(self._jobs())
        self.total = len(self.jobs)

    # ── 나눠 읽기 ─────────────────────────────────────────
    def load_step(self):
        """일 하나를 하고 남은 비율(0 이면 다 읽음)을 돌려줌"""
        if self.jobs:
            fn, *args = self.jobs.pop(0)
            fn(*args)
        return len(self.jobs) / self.total if self.total else 0.0

    def load_all(self):
        while self.jobs:
            self.load_step()
        return self

    @property
    def ready(self):
        return not self.jobs and self.ground is not None

    def forget(self):
        """구운 그림을 모두 놓음 (창을 닫을 때). 다시 쓰려면 Art 를 새로 만듦"""
        self.jobs = []
        self.ground = self._img = None
        for d in (self.enemies, self.bosses, self.weapons, self.cards, self.cards_tiny, self.chests, self.items,
                  self.glows, self.shadows, self.digits, self.pet):
            d.clear()
        self.gems, self.gems_big, self.feather, self._tiles = [], [], [], []

    def _jobs(self):
        yield (self._basics,)
        yield (self._digits,)
        yield (self._ground_start,)
        for band in range(GROUND_BANDS):
            yield self._ground_band, band
        yield (self._ground_water,)
        yield (self._ground_decor,)
        yield (self._ground_obstacles,)
        yield (self._ground_done,)
        for kind in B.ENEMIES:
            yield self._enemy, kind
        # 한계 보스는 세 종류가 돌아가며 나오므로 오늘 보스부터 모두 굽는다
        for kind in dict.fromkeys((self.field.mid_boss, self.field.boss) + tuple(B.BOSS_IDS)):
            yield self._boss, kind
        yield (self._weapons,)
        yield (self._cards,)
        yield (self._items,)
        yield (self._pet,)

    # ── 일 하나하나 ───────────────────────────────────────
    def _basics(self):
        for name, rgb in GLOWS.items():
            self.glows[name] = glow(64, rgb)
        for w in SHADOWS:
            i = blank(w, max(4, w * 0.42))
            p = QPainter(i)
            p.setRenderHint(QPainter.Antialiasing)
            g = QRadialGradient(i.width() / 2, i.height() / 2, w / 2)
            g.setColorAt(0, QColor(20, 30, 10, 110))
            g.setColorAt(0.7, QColor(20, 30, 10, 80))
            g.setColorAt(1, QColor(20, 30, 10, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QRectF(0, 0, i.width(), i.height()))
            p.end()
            self.shadows[w] = QPixmap.fromImage(i)
        self.feather = rotations(self._feather_img())

    @staticmethod
    def _feather_img():
        """까마귀 대장의 깃털 (오른쪽을 봄)"""
        i = blank(20, 20)
        p = QPainter(i)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath(QPointF(2, 10))
        path.quadTo(8, 3, 18, 10)
        path.quadTo(8, 17, 2, 10)
        p.setPen(QPen(INK, 1.4))
        p.setBrush(QColor("#5a3aa0"))
        p.drawPath(path)
        p.setPen(QPen(QColor("#c8b0ff"), 1))
        p.drawLine(QPointF(3, 10), QPointF(17, 10))
        p.end()
        return i

    def shadow(self, w):
        """너비 w 에 가장 가까운 그림자"""
        best = min(SHADOWS, key=lambda s: abs(s - w))
        return self.shadows.get(best)

    def _digits(self):
        """피해 숫자 글자 (글꼴로 한 번 그려 두고 그리는 중에는 붙이기만 함)"""
        for big in (False, True):
            f = QFont(FAMILY.get("galmuri") or "")
            f.setPixelSize(14 if big else 11)
            f.setBold(True)
            f.setStyleStrategy(QFont.StyleStrategy(QFont.NoAntialias | QFont.PreferMatch))
            fm = QFontMetrics(f)
            for style, color in DIGIT_STYLES.items():
                glyphs = {}
                for ch in DIGITS:
                    w, h = fm.horizontalAdvance(ch) + 3, fm.height() + 2
                    i = blank(w, h)
                    p = QPainter(i)
                    p.setFont(f)
                    p.setPen(INK)
                    for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2), (2, 2)):
                        p.drawText(dx, dy + fm.ascent(), ch)
                    p.setPen(QColor(color))
                    p.drawText(1, 1 + fm.ascent(), ch)
                    p.end()
                    glyphs[ch] = QPixmap.fromImage(i)
                self.digits[(style, big)] = glyphs

    # 바닥 ─────────────────────────────────────────────────
    def _ground_start(self):
        side = self.map.size * CELL
        self._img = QImage(side, side, QImage.Format_RGB32)
        self._img.fill(QColor(MAP_COLORS[self.map.id][0]))
        tiles = load("ground_" + self.map.id, CELL * 4, CELL)
        if tiles is None:
            base, dark, _ = MAP_COLORS[self.map.id]
            tiles = blank(CELL * 4, CELL)
            p = QPainter(tiles)
            for k in range(4):
                p.fillRect(k * CELL, 0, CELL, CELL, QColor(WATER[0] if (self.map.id == "creek" and k >= 2) else base))
                rnd = random.Random(k)
                for _ in range(10):
                    p.fillRect(k * CELL + rnd.randrange(CELL - 2), rnd.randrange(CELL - 2), 2, 2, QColor(dark))
            p.end()
        self._tiles = [tiles.copy(k * CELL, 0, CELL, CELL) for k in range(4)]

    def _ground_band(self, band):
        """바닥 타일 한 띠 (울타리 칸도 바닥 위에 울타리를 그림)"""
        n, creek = self.map.size, self.map.id == "creek"
        rows = range(band * n // GROUND_BANDS, (band + 1) * n // GROUND_BANDS)
        p = QPainter(self._img)
        for cy in rows:
            for cx in range(n):
                h = cell_hash(cx, cy, 7)
                water = self.map.grid[cy][cx] == 2
                k = (2 + h % 2 if water else h % 2) if creek else (h % 4 if h % 7 else h % 2)
                p.drawImage(cx * CELL, cy * CELL, self._tiles[k])
        for cy in rows:
            for cx in range(n):
                if self.map.grid[cy][cx] == 1 and (cx in (0, n - 1) or cy in (0, n - 1)):
                    self._fence(p, cx, cy, n)
        p.end()

    @staticmethod
    def _fence(p, cx, cy, n):
        x, y = cx * CELL, cy * CELL
        wood, dark, light = QColor("#a8703a"), QColor("#5a3418"), QColor("#d8a060")
        p.fillRect(x, y, CELL, CELL, QColor(0, 0, 0, 40))
        side = cx in (0, n - 1) and cy not in (0, n - 1)
        if side:
            for rx in (x + 9, x + 19):
                p.fillRect(rx - 1, y, 6, CELL, dark)
                p.fillRect(rx, y, 4, CELL, wood)
                p.fillRect(rx, y, 1, CELL, light)
        else:
            for ry in (y + 9, y + 19):
                p.fillRect(x, ry - 1, CELL, 6, dark)
                p.fillRect(x, ry, CELL, 4, wood)
                p.fillRect(x, ry, CELL, 1, light)
        p.fillRect(x + 11, y + 3, 10, 26, dark)
        p.fillRect(x + 12, y + 4, 8, 24, wood)
        p.fillRect(x + 12, y + 4, 2, 24, light)
        p.fillRect(x + 12, y + 4, 8, 2, light)

    def _ground_water(self):
        """개울가 물가 둑과 다리, 소나기 날의 물웅덩이 (규칙이 느려지게 하는 칸 그대로)"""
        p = QPainter(self._img)
        g, n = self.map.grid, self.map.size
        bank, foam = QColor("#6a5a3a"), QColor(WATER[2])
        for cy in range(n):
            for cx in range(n):
                if g[cy][cx] != 2:
                    continue
                x, y = cx * CELL, cy * CELL
                if cy > 0 and g[cy - 1][cx] != 2:
                    p.fillRect(x, y, CELL, 4, bank)
                    p.fillRect(x, y + 4, CELL, 2, foam)
                if cy < n - 1 and g[cy + 1][cx] != 2:
                    p.fillRect(x, y + CELL - 4, CELL, 4, bank)
                    p.fillRect(x, y + CELL - 6, CELL, 2, foam)
        if self.map.id == "creek":
            for b in M.BRIDGES:
                x, y, w, h = b * CELL, M.WATER_TOP * CELL - 6, 4 * CELL, M.WATER_ROWS * CELL + 12
                p.fillRect(x - 2, y, w + 4, h, QColor("#4a2c16"))
                p.fillRect(x, y, w, h, QColor("#b07a44"))
                for py in range(y, y + h, 8):
                    p.fillRect(x, py, w, 1, QColor("#7a4e26"))
                    p.fillRect(x, py + 1, w, 1, QColor("#d09a5a"))
                for rx in (x - 4, x + w - 2):
                    p.fillRect(rx, y - 4, 6, h + 8, QColor("#5a3418"))
                    p.fillRect(rx + 1, y - 4, 3, h + 8, QColor("#c88a4a"))
        if "puddle_slow" in self.field.rule:
            world = World(self.field, random.Random(0))
            self.puddle_cells = world.puddle_cells
            path = QPainterPath()
            for x, y, _r in world.puddles:          # 규칙이 느려지게 하는 칸 그대로: 가운데 칸과 상하좌우 칸 (+ 모양)
                cx, cy = int(x) // CELL, int(y) // CELL
                path.addRoundedRect(QRectF((cx - 1) * CELL + 2, cy * CELL + 2, 3 * CELL - 4, CELL - 4), 12, 12)
                path.addRoundedRect(QRectF(cx * CELL + 2, (cy - 1) * CELL + 2, CELL - 4, 3 * CELL - 4), 12, 12)
            path.setFillRule(Qt.WindingFill)
            path = path.simplified()
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(50, 90, 130, 200), 3))
            p.setBrush(QColor(90, 170, 230, 190))
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(225, 245, 255, 140))
            for x, y, _r in world.puddles:
                p.drawEllipse(QRectF(x - 20, y - 12, 14, 4))
                p.drawEllipse(QRectF(x + 6, y + 6, 10, 3))
        p.end()

    def _ground_decor(self):
        """걸리지 않는 바닥 장식: 종류 0 꽃, 1 풀·자갈, 2 맵의 작은 소품(decor_<맵>_2 을 반으로. 개울가는 자갈)"""
        prop = load(f"decor_{self.map.id}_2")
        prop = scaled(prop, CELL, CELL, smooth=True) if prop is not None and self.map.id != "creek" else None
        base, dark, flowers = MAP_COLORS[self.map.id]
        p = QPainter(self._img)
        for kind, cx, cy in self.map.decors:
            x, y, h = cx * CELL, cy * CELL, cell_hash(cx, cy, 11)
            if kind == 2 and prop is not None:
                p.drawImage(x, y, prop)
                continue
            if kind == 0:
                for k in range(3):
                    fx, fy = x + 6 + (h >> (k * 4)) % 18, y + 6 + (h >> (k * 4 + 2)) % 18
                    p.fillRect(fx + 1, fy + 3, 1, 4, QColor("#3a7a2a"))
                    c = QColor(flowers[(h >> k) % 2])
                    p.fillRect(fx, fy, 3, 3, c)
                    p.fillRect(fx + 1, fy + 1, 1, 1, QColor("#ffb030"))
            else:
                for k in range(4):
                    gx, gy = x + 4 + (h >> (k * 3)) % 22, y + 10 + (h >> (k * 3 + 1)) % 16
                    if self.map.id in ("creek", "paddy") and k % 2:
                        p.fillRect(gx, gy, 4, 3, QColor("#9a9488"))
                        p.fillRect(gx, gy, 3, 1, QColor("#d8d2c4"))
                    else:
                        p.fillRect(gx, gy, 1, 4, QColor(dark))
                        p.fillRect(gx + 2, gy - 1, 1, 5, QColor("#3e7a2e"))
        p.end()

    def _blocks(self):
        """맵 안쪽 장애물 덩어리 (x, y, w, h 칸)"""
        g, n, seen, out = self.map.grid, self.map.size, set(), []
        for cy in range(1, n - 1):
            for cx in range(1, n - 1):
                if g[cy][cx] != 1 or (cx, cy) in seen:
                    continue
                stack, cells = [(cx, cy)], []
                seen.add((cx, cy))
                while stack:
                    x, y = stack.pop()
                    cells.append((x, y))
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if 0 < nx < n - 1 and 0 < ny < n - 1 and g[ny][nx] == 1 and (nx, ny) not in seen:
                            seen.add((nx, ny))
                            stack.append((nx, ny))
                xs, ys = [c[0] for c in cells], [c[1] for c in cells]
                out.append((min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1))
        return out

    def _obstacle_img(self, w, h):
        """w x h px 장애물 그림 (decor_<맵>_1. 비닐하우스는 가운데를 늘려 긴 하우스로)"""
        src = load(f"decor_{self.map.id}_1")
        if src is None:
            return self._obstacle_fallback(w, h)
        if self.map.id != "greenhouse":
            return scaled(src, w, h)
        big = scaled(src, src.width() * h // src.height(), h)
        edge = big.width() * 3 // 10
        out = blank(w, h)
        p = QPainter(out)
        p.drawImage(0, 0, big, 0, 0, edge, h)
        mid = big.copy(edge, 0, big.width() - 2 * edge, h)
        x = edge
        while x < w - edge:
            p.drawImage(x, 0, mid, 0, 0, min(mid.width(), w - edge - x), h)
            x += mid.width()
        p.drawImage(w - edge, 0, big, big.width() - edge, 0, edge, h)
        p.end()
        return out

    def _obstacle_fallback(self, w, h):
        i = blank(w, h)
        p = QPainter(i)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(INK, 2))
        mid = self.map.id
        if mid == "orchard":
            p.setBrush(QColor("#7a4a26"))
            p.drawRect(QRectF(w * 0.42, h * 0.55, w * 0.16, h * 0.4))
            p.setBrush(QColor("#3e9a3a"))
            p.drawEllipse(QRectF(w * 0.08, h * 0.04, w * 0.84, h * 0.66))
        elif mid == "greenhouse":
            p.setBrush(QColor(200, 240, 255, 220))
            p.drawRoundedRect(QRectF(2, h * 0.15, w - 4, h * 0.8), 20, 20)
            p.setPen(QPen(QColor("#8ab8c8"), 2))
            for x in range(16, w - 8, 24):
                p.drawLine(QPointF(x, h * 0.2), QPointF(x, h * 0.92))
        elif mid == "sunflower":
            p.setBrush(QColor("#3e8a2e"))
            p.drawEllipse(QRectF(w * 0.1, h * 0.3, w * 0.8, h * 0.65))
            p.setBrush(QColor("#ffd23e"))
            for k in range(3):
                p.drawEllipse(QRectF(w * (0.12 + k * 0.26), h * (0.08 + (k % 2) * 0.14), w * 0.3, h * 0.3))
        else:
            p.setBrush(QColor("#e0c060" if mid == "paddy" else "#a8a29a"))
            p.drawRoundedRect(QRectF(w * 0.06, h * 0.14, w * 0.88, h * 0.8), 12, 12)
        p.end()
        return i

    def _ground_obstacles(self):
        p = QPainter(self._img)
        cache = {}
        for cx, cy, w, h in self._blocks():
            px, py, pw, ph = cx * CELL, cy * CELL, w * CELL, h * CELL
            sh = self.shadows.get(SHADOWS[-1])
            if sh is not None:
                p.drawPixmap(QRectF(px - 4, py + ph - ph * 0.28, pw + 8, ph * 0.42), sh, QRectF(sh.rect()))
            if (pw, ph) not in cache:
                cache[(pw, ph)] = self._obstacle_img(pw, ph)
            p.drawImage(px, py, cache[(pw, ph)])
        p.end()

    def _ground_done(self):
        self.ground = QPixmap.fromImage(self._img)
        self._img = None
        self._tiles = []

    # 생물 ─────────────────────────────────────────────────
    def _frames(self, name, n, px, kind):
        sheet = load(name, px * n, px)
        if sheet is not None:
            return cut(sheet, n)
        body, dark, light = ENEMY_COLORS.get(kind, ("#c0c0c0", "#404040", "#ffffff"))
        return [blob(px, body, dark, light, bob=(k % 2) * px / 16) for k in range(n)]

    def _enemy(self, kind):
        imgs = self._frames(f"enemy_{kind}", ENEMY_FRAMES, ENEMY_PX, kind)
        elite = [scaled(i, ELITE_PX, ELITE_PX) for i in imgs]
        self.enemies[kind] = (Look(imgs), Look(elite, gold=True))

    def _boss(self, kind):
        self.bosses[kind] = Look(self._frames(f"boss_{kind}", BOSS_FRAMES, BOSS_PX, kind))

    def _pet(self):
        """고른 동물의 걷기·멈춤 그림 (높이 PET_PX, 가까운 픽셀). 그림이 없으면 기본 동물, 그것도 없으면 도형"""
        from ssalmeok.ui.main.animals import AnimalAssets
        from ssalmeok.view.day_field import DEFAULT_PET
        assets = AnimalAssets()
        for aid in dict.fromkeys((self.pet_id, DEFAULT_PET)):
            got = {}
            for state in ("walk", "idle"):
                for flip in (0, 1):
                    frames = assets.frames(aid, state, bool(flip))
                    got[(state, flip)] = [pm.scaledToHeight(PET_PX, Qt.FastTransformation) for pm in frames if not pm.isNull()]
            if got[("walk", 0)] or got[("idle", 0)]:
                for flip in (0, 1):
                    got[("walk", flip)] = got[("walk", flip)] or got[("idle", flip)]
                    got[("idle", flip)] = got[("idle", flip)] or got[("walk", flip)][:1]
                self.pet = got
                return
        img = blob(PET_PX, "#ffd8a0", "#8a5a2a", "#fff4e0")
        self.pet = {(s, f): [QPixmap.fromImage(flipped(img) if f else img)] for s in ("walk", "idle") for f in (0, 1)}

    # 무기·물건 ─────────────────────────────────────────────
    def _weapon_img(self, wid, px, color):
        img = load(f"weapon_{wid}", 32, 32)
        return scaled(img, px, px, smooth=px < 32) if img is not None else icon_box(px, color, "#ffffff")

    def _weapons(self):
        self.weapons["seed"] = rotations(self._weapon_img("seed", 18, "#ffd23e"), base=-math.pi / 4)
        self.weapons["sickle"] = rotations(self._weapon_img("sickle", 28, "#d8dce8"))
        bee = self._weapon_img("bees", 20, "#ffc23a")
        self.weapons["bee"] = [QPixmap.fromImage(bee), QPixmap.fromImage(flipped(bee))]
        self.weapons["popcorn"] = QPixmap.fromImage(self._weapon_img("popcorn", 24, "#ffe07a"))
        self.weapons["scarecrow"] = QPixmap.fromImage(self._weapon_img("scarecrow", 32, "#e0b050"))
        self.weapons["drops"] = rotations(self._weapon_img("can", 24, "#6ad0ff"))
        sheet = load("weapon_ducks", 64, 32)
        ducks = cut(sheet, 2) if sheet is not None else [icon_box(28, "#fff8e8", "#ffa030")] * 2
        self.weapons["duck"] = [[QPixmap.fromImage(flipped(d) if flip else d) for d in ducks] for flip in (0, 1)]
        self.weapons["pumpkin"] = rotations(self._weapon_img("pumpkin", 32, "#f08a2a"))
        self.weapons["pepper"] = QPixmap.fromImage(self._pepper_img())

    @staticmethod
    def _pepper_img():
        """바닥에 뿌린 고춧가루: 가운데가 짙은 붉은 가루 (64px, 2px 도트, 늘 같은 모양)"""
        rng, img = random.Random(3), blank(64, 64)
        p = QPainter(img)
        for y in range(0, 64, 2):
            for x in range(0, 64, 2):
                d = math.hypot(x - 31, y - 31) / 32
                if rng.random() < 0.85 * (1 - d * d):
                    p.fillRect(x, y, 2, 2, QColor(rng.choice(("#d8321e", "#b02014", "#f05a2a", "#8a1a10", "#ff9a4a"))))
        p.end()
        return img

    def _cards(self):
        from ssalmeok.core.arcade.day_field.cards import ITEMS
        for cid, info in ITEMS.items():
            img = load(f"card_{cid}", 32, 32)
            if img is None:
                img = icon_box(32, CARD_COLORS[info["kind"]], "#ffffff")
            self.cards[cid] = QPixmap.fromImage(scaled(img, 64, 64))
            self.cards_tiny[cid] = QPixmap.fromImage(scaled(img, 20, 20, smooth=True))

    def _items(self):
        for big, px in ((False, 32), (True, 48)):
            sheet = load("chest_big" if big else "chest_small", px * 2, px)
            frames = cut(sheet, 2) if sheet is not None else [self._chest_fallback(px, False), self._chest_fallback(px, True)]
            for opened, img in enumerate(frames):
                self.chests[(big, opened, 1)] = QPixmap.fromImage(img)
                self.chests[(big, opened, 3)] = QPixmap.fromImage(scaled(img, px * 3, px * 3))
                self.chests[(big, opened, "white")] = QPixmap.fromImage(tint(scaled(img, px * 3, px * 3), QColor(255, 255, 240, 220)))
        sheet = load("gem", 36, 12)
        gems = cut(sheet, 3) if sheet is not None else [self._gem_fallback(c) for c in GEM_COLORS]
        self.gems = [QPixmap.fromImage(g) for g in gems]
        self.gems_big = [QPixmap.fromImage(scaled(g, 18, 18)) for g in gems]
        for name, key in (("riceball", "food"), ("magnet", "magnet")):
            img = load(name, 24, 24)
            self.items[key] = QPixmap.fromImage(img if img is not None else icon_box(24, ITEM_COLORS[key], INK.name()))

    @staticmethod
    def _gem_fallback(color):
        i = blank(12, 12)
        p = QPainter(i)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(INK, 1))
        p.setBrush(QColor(color))
        p.drawPolygon(QPolygonF([QPointF(6, 0.5), QPointF(11.5, 6), QPointF(6, 11.5), QPointF(0.5, 6)]))
        p.end()
        return i

    @staticmethod
    def _chest_fallback(px, opened):
        i = blank(px, px)
        p = QPainter(i)
        p.setPen(QPen(INK, 1))
        p.setBrush(QColor("#a8682a"))
        p.drawRect(QRectF(px * 0.1, px * 0.45, px * 0.8, px * 0.45))
        p.setBrush(QColor("#c8843a"))
        lid = QRectF(px * 0.1, px * (0.12 if opened else 0.25), px * 0.8, px * 0.22)
        p.drawRect(lid)
        p.fillRect(QRectF(px * 0.44, px * 0.4, px * 0.12, px * 0.2), QColor("#ffd23e"))
        if opened:
            p.fillRect(QRectF(px * 0.15, px * 0.38, px * 0.7, px * 0.08), QColor("#fff0a0"))
        p.end()
        return i
