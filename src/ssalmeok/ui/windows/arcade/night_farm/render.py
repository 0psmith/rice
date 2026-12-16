"""밤의 농장 지키기 - 1인칭 화면 그리기 (Scene). 판(World)과 이펙트(Fx)를 읽기만 하고 바꾸지 않습니다.

그리는 순서: 하늘 -> 바닥(원근 변환한 그림 한 장) -> 벽(세로 한 줄씩 빛줄기 하나) -> 물건·적·탄·이펙트(먼 것부터, 벽에 가린 줄은 뺌)
-> 날씨 -> 총 -> 밝은 곳 번짐. 글자와 막대는 hud.py 가 그 위에 그립니다.

크기는 480x400 이고, 느린 컴퓨터에서는 절반(240x200)으로 그려 키웁니다(low)."""
import math
import random

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen, QPixmap, QTransform

from ssalmeok.core.arcade.night_farm.maps import SIZE
from ssalmeok.ui.windows.arcade.night_farm.fx import BOX
from ssalmeok.ui.windows.arcade.night_farm.sprites import CELL, LEVELS, SKY_H, SKY_W

W, H = 480, 400
PLANE = 0.66                    # 시야 (화면 반 너비 / 초점 거리)
EYE = 0.5
WALL_H = 1.25
FAR = 24.0
GUN_W, GUN_H = 320, 220
GLOWS = 3                       # 빛 번짐을 그리는 폭발 수 (잇달아 터질 때 화면만 한 빛을 여러 번 더하면 느림)
Plus, Over = QPainter.CompositionMode_Plus, QPainter.CompositionMode_SourceOver
LAST = LEVELS - 1
WALK_FPS = {"hopper": 10, "crow": 7, "wasp": 18, "bomber": 12, "boar": 8, "mole": 8, "pumpkin": 4, "queen": 12, "combine": 8}
DECOR_SIZE = {"paddy1": 0.62, "paddy2": 1.05, "orchard1": 0.6, "orchard2": 0.42, "green1": 1.1, "green2": 0.5, "barn1": 0.85, "barn2": 0.62,
              "snow1": 1.1, "snow2": 0.55}
AMBIENT_LOOK = {"leaf": ("#ff9a5a", "#e8c060"), "straw": ("#e6c565", "#b8944a"), "snow": ("#ffffff", "#dceaf9")}


def frame_of(e):
    """적 e 의 (그림 이름, 프레임 번호)"""
    if e.st == "under":
        return "mound", int(e.age * 6) % 2
    if e.boss:
        if e.st == "stun":
            return e.k, 4
        if e.st in ("strike", "charge"):
            return e.k, 3
        if e.st == "windup":
            return e.k, 2
        return e.k, int(e.age * WALK_FPS[e.k]) % 2
    if e.pain > 0 or e.st == "stun":
        return e.k, 6
    if e.st in ("strike", "charge"):
        return e.k, 5
    if e.st == "windup":
        return e.k, 4
    return e.k, int(e.age * WALK_FPS[e.k]) % 4


class Scene:
    def __init__(self, art, low=False):
        self.art = art
        self.rng = random.Random(1)
        self.zb = []
        self.set_low(low)

    def set_low(self, low):
        self.low = low
        self.s = 0.5 if low else 1.0
        self.rw, self.rh = int(W * self.s), int(H * self.s)
        self.buf = QPixmap(self.rw, self.rh)
        self.buf.fill(Qt.black)

    # ── 한 장 ─────────────────────────────────────────────
    def draw(self, w, fx):
        """한 프레임을 그려 QPixmap 으로 돌려줌. 글자를 놓을 자리(camera)도 남겨 둠"""
        s, rw, rng = self.s, self.rw, self.rng
        self.w, self.fxs = w, fx
        sh = fx.shake
        ang = w.ang + rng.uniform(-1, 1) * sh * 0.0016
        self.dx, self.dy = math.cos(ang), math.sin(ang)
        self.half = rw / 2
        self.foc = self.half / PLANE * (1 - fx.fov * 0.05)
        moving = min(1.0, math.hypot(w.vx, w.vy) / 4)
        self.moving = moving
        self.eye = EYE if w.state != "over" else max(0.14, EYE - fx.ended * 0.5)
        self.hor = s * (H / 2 - 14 + fx.kick * 0.5 + math.sin(fx.bob * 2) * 3 * moving + rng.uniform(-1, 1) * sh)
        self.hy = int(self.hor)
        self.ang = ang
        # 벽·적이 어두워지는 빠르기: 안개가 짙으면 일곱 칸에서 다 잠김
        fog = w.night.rule.get("fog")
        self.dim = LAST / fog if fog else 0.78
        self.seen = fog + 0.6 if fog else FAR
        self.lit = min(1.0, fx.light + fx.flash * 0.6) * 4
        p = QPainter(self.buf)
        p.setPen(Qt.NoPen)
        self._sky(p)
        self._floor(p)
        self._walls(p)
        self._things(p)
        self._weather(p)
        p.setOpacity(1)
        p.setCompositionMode(Over)
        if w.state != "over":
            p.save()
            p.scale(s, s)
            self._gun(p)
            p.restore()
        if fx.flash > 0.02:
            p.setCompositionMode(Plus)
            p.fillRect(0, 0, rw, self.rh, QColor(190, 200, 255, int(130 * min(1.0, fx.flash))))
        p.end()
        self._bloom()
        return self.buf

    def project(self, x, y):
        """맵 자리 -> (깊이, 화면 가로 자리)"""
        rx, ry = x - self.w.x, y - self.w.y
        z = rx * self.dx + ry * self.dy
        if z < 0.12:
            return z, 0.0
        return z, self.half + (-rx * self.dy + ry * self.dx) / z * self.foc

    def screen(self, x, y, z0):
        """맵 자리와 높이 -> 480x400 화면의 (깊이, x, y)"""
        z, sx = self.project(x, y)
        if z < 0.12:
            return z, 0.0, 0.0
        return z, sx / self.s, (self.hor - (z0 - self.eye) * self.foc / z) / self.s

    # ── 하늘과 바닥 ───────────────────────────────────────
    def _sky(self, p):
        a, s = self.art, self.s
        off = int(self.ang % math.tau / math.tau * SKY_W) - W // 2
        top = self.hor / s - SKY_H + 2
        p.save()
        p.scale(s, s)
        if top > 0:
            p.fillRect(0, 0, W, int(top) + 1, QColor(a.fog))
        for pm, op in ((a.sky, 1.0), (a.red_sky, self.fxs.red)):
            if op < 0.02:
                continue
            p.setOpacity(op)
            for k in (-1, 0, 1):
                x = k * SKY_W - off
                if x < W and x + SKY_W > 0:
                    p.drawPixmap(QPointF(x, top), pm)
        if self.w.state == "dawn":                          # 새벽: 아래에서부터 밝아짐
            t = min(1.0, self.fxs.ended / 2.5)
            g = QLinearGradient(0, 0, 0, H / 2)
            g.setColorAt(0, QColor(120, 160, 235, int(150 * t)))
            g.setColorAt(1, QColor(255, 190, 120, int(235 * t)))
            p.setOpacity(1)
            p.fillRect(0, 0, W, int(self.hor / s) + 2, g)
        p.restore()

    def _floor(self, p):
        """바닥은 원근 변환한 그림 한 장 (자국이 그대로 남음) + 먼 곳 안개 + 바닥에 비치는 빛"""
        w, fx, a, s = self.w, self.fxs, self.art, self.s
        half, foc, dx, dy, hor, hy, eye = self.half, self.foc, self.dx, self.dy, self.hor, self.hy, self.eye
        pz, pl = w.x * dx + w.y * dy, -w.x * dy + w.y * dx
        br = QBrush(fx.floor)
        br.setTransform(QTransform((half * dx - foc * dy) / CELL, hor * dx / CELL, dx / CELL,
                                   (half * dy + foc * dx) / CELL, hor * dy / CELL, dy / CELL,
                                   -(half * pz + foc * pl), -hor * pz + eye * foc, -pz))
        top = hy + max(2, int(3 * s))
        p.fillRect(QRect(0, hy, self.rw, 6), a.fog)
        p.fillRect(QRect(0, top, self.rw, self.rh - top), br)
        # 안개: 바닥의 깊이는 eye*foc/(y-hor) 이므로, 벽과 같은 어둡기가 되는 자리에 색을 놓음
        deep = QColor(a.fog)
        depth = max(1, self.rh - hy)
        g = QLinearGradient(0, hy, 0, self.rh)
        for d in (30, 12, 8, 6, 4.5, 3.2, 2.2, 1.5):
            q = QColor(deep)
            q.setAlphaF(min(1.0 if self.dim > 1 else 0.93, max(0.0, d * self.dim / LAST)))
            g.setColorAt(min(1.0, eye * foc / d / depth), q)
        p.fillRect(QRect(0, hy, self.rw, depth), g)
        p.setCompositionMode(Plus)
        glows = a.glows
        for b in w.bad:
            self._pool(p, b[0], b[1], 0.8, glows["orange" if b[6] == "ember" else "violet"], 0.6)
        for b in w.shots:
            self._pool(p, b[0], b[1], 1.0, glows["green"], 0.6)
        for q in w.portals:
            self._pool(p, q[0], q[1], 1.2, glows["violet"], 1)
        for b in fx.booms[-GLOWS:]:
            self._pool(p, b[0], b[1], b[6] * 1.4, glows["orange"], 0.55 * (1 - b[3] / b[4]))
        if fx.light > 0.05:
            p.setOpacity(min(0.6, fx.light * 0.6))
            p.drawPixmap(QRectF(-60 * s, hy + 16 * s, self.rw + 120 * s, self.rh), glows["orange"], QRectF(0, 0, 96, 96))
        p.setOpacity(1)
        p.setCompositionMode(Over)

    def _pool(self, p, x, y, r, pm, op):
        """바닥에 비친 동그란 빛"""
        z, sx = self.project(x, y)
        if z > 0.3 and op > 0.02:
            q = self.foc / z
            h = max(2.0, r * q * min(0.6, self.eye / z * 1.1))
            p.setOpacity(op)
            p.drawPixmap(QRectF(sx - r * q, self.hor + self.eye * q - h, 2 * r * q, 2 * h), pm, QRectF(0, 0, 96, 96))

    # ── 벽 ────────────────────────────────────────────────
    def _walls(self, p):
        """화면 세로 한 줄마다 빛줄기 하나 (FarmMap.cast 와 같은 계산을 빠르게 풀어 씀). 줄마다의 깊이를 zb 에 남김"""
        w, rw = self.w, self.rw
        px, py, dx, dy, foc, hor, eye = w.x, w.y, self.dx, self.dy, self.foc, self.hor, self.eye
        grid, light, walls = w.map.grid, self.art.light, self.art.walls
        dim, lit = self.dim, self.lit
        glow = 4.0 if dim < 1 else 2.0
        plane = self.half / foc
        step, k = 2 * plane / rw, -plane + plane / rw
        cx0, cy0 = int(px), int(py)
        zb = [0.0] * rw
        draw, rect = p.drawPixmap, QRectF
        for c in range(rw):
            rx, ry = dx - dy * k or 1e-9, dy + dx * k or 1e-9
            k += step
            mx, my = cx0, cy0
            if rx < 0:
                ax, sx, nx = -1 / rx, -1, (px - mx) / -rx
            else:
                ax, sx, nx = 1 / rx, 1, (mx + 1 - px) / rx
            if ry < 0:
                ay, sy, ny = -1 / ry, -1, (py - my) / -ry
            else:
                ay, sy, ny = 1 / ry, 1, (my + 1 - py) / ry
            while True:
                if nx < ny:
                    d, side = nx, 0
                    nx += ax
                    mx += sx
                else:
                    d, side = ny, 1
                    ny += ay
                    my += sy
                kind = grid[my][mx]
                if kind:
                    break
            if d < 0.06:
                d = 0.06
            zb[c] = d
            if side:
                u, lv = (px + d * rx) % 1, light[my - sy][mx]
            else:
                u, lv = (py + d * ry) % 1, light[my][mx - sx]
            lv = d * dim + side * 1.3 - lv * glow - lit / (1 + d * 0.3)
            lv = 0 if lv < 0 else LAST if lv > LAST else int(lv)
            q = foc / d
            draw(rect(c, hor - (WALL_H - eye) * q, 1, WALL_H * q + 1), walls[kind][lv], rect(int(u * 128), 0, 1, 128))
        self.zb = zb

    # ── 물건 ──────────────────────────────────────────────
    def _things(self, p):
        w, fx, a = self.w, self.fxs, self.art
        self.todo = []
        add, shine, glows, props, t = self._add, self._shine, a.glows, a.props, fx.t
        for i, x, y in w.map.decors:
            name = f"{w.night.map_id}{i + 1}"
            add(x, y, 0, DECOR_SIZE[name], props[name])
        for i, (x, y) in enumerate(w.map.lamps):
            add(x, y, 0, 1.15, props["lantern"])
            shine(x, y, 0.35, 1.3 + math.sin(t * 9 + i * 2) * 0.06, glows["lamp"], 0.7, -0.05)
        for b in w.barrels:
            add(b.x, b.y, 0, b.size, props["barrel"], white=b.hit < 0.06 and a.glows["white"])
        for c in fx.corpses:
            sheet = a.sheets[c[0]]
            add(c[1], c[2], c[3], c[7], sheet.frames[-1], op=min(1.0, (3.0 - c[6]) * 1.5), bias=0.05)
        for e in w.en:
            self._enemy(e, t)
        for i in w.items:
            z0 = 0.12 + math.sin(i[3] * 4) * 0.05
            kind = "riceball" if i[2] == "hp" else i[2]
            size = 0.55 if kind == "crate" else 0.36
            shine(i[0], i[1], z0 - 0.1, size * 1.7, glows["green" if kind != "corn" else "yellow"], 0.75)
            add(i[0], i[1], 0 if kind == "crate" else z0, size, props[kind][0], levels=False, bias=-0.02,
                op=1.0 if i[3] < 21 or kind == "crate" or int(i[3] * 8) % 2 else 0.3)
        for b in w.bad:
            if b[6] == "ember":
                add(b[0], b[1], 0.28, 0.5, a.fx["flame"][int(t * 16 + b[0] * 3) % 6], levels=False)
                shine(b[0], b[1], 0.1, 0.9, glows["orange"], 0.9)
            else:
                c = "violet" if b[6] == "sting" else "yellow"
                shine(b[0], b[1], 0.38, 0.26, glows["white"])
                shine(b[0], b[1], 0.2, 0.62, glows[c])
        for b in w.shots:
            add(b[0], b[1], b[2] - 0.15, 0.34, props["melon"][0], levels=False, rot=t * 500)
            shine(b[0], b[1], b[2] - 0.4, 0.8, glows["green"], 0.5)
        for q in w.portals:
            k = q[2] / 0.75
            hh = 2.1 * math.sin(min(1.0, k * 1.3) * 1.57) * (1.8 if q[3] in ("pumpkin", "queen", "combine") else 1) + 0.05
            shine(q[0], q[1], 0, hh, glows["violet"], 1, 0, 0.8)
            shine(q[0], q[1], 0, hh * 0.9, glows["white"], 0.8, 0, 0.25)
        first = len(fx.booms) - GLOWS
        for i, b in enumerate(fx.booms):
            k, size = b[3] / b[4], b[6]
            near = self.project(b[0], b[1])[0]
            frames = b[5]
            add(b[0], b[1], b[2] - size / 2, size, frames[min(len(frames) - 1, int(k * len(frames)))], levels=False,
                op=max(0.15, min(1.0, (near - 0.3) / max(size, 0.5))) * min(1.0, (1 - k) * 2.2), bias=-0.35)
            if i >= first:
                shine(b[0], b[1], b[2] - size * 0.8, size * 1.6, glows["orange"], max(0.0, 1 - k * 1.5) * min(0.4, near * 0.1), -0.34)
        for c in fx.chunks:
            add(c[0], c[1], c[2] - c[10] / 2, c[10], c[9], levels=False, rot=c[6], op=min(1.0, c[8] * 2))
        self._ambient(shine, add)
        self._sparks()
        self.todo.sort(key=lambda v: -v[0])
        for v in self.todo:
            self._put(p, v)
        self._lines(p)
        p.setOpacity(1)
        p.setCompositionMode(Over)

    def _enemy(self, e, t):
        a, add, shine, glows = self.art, self._add, self._shine, self.art.glows
        key, n = frame_of(e)
        sheet = a.sheets[key]
        if e.elite and key != "mound":
            shine(e.x, e.y, e.z - e.size * 0.2, e.size * 1.4, glows["yellow"], 0.45 + 0.15 * math.sin(t * 5), 0.03)
            add(e.x, e.y, e.z, e.size, sheet.gold[n], levels=False, bias=0.02)
        size = 0.9 if key == "mound" else e.size
        if e.hit < 0.06 and key != "mound":
            add(e.x, e.y, e.z, size, sheet.white[n], levels=False)
        else:
            add(e.x, e.y, e.z if key != "mound" else 0, size, sheet.frames[n])
        if e.st == "windup":                                # 공격 예고
            shine(e.x, e.y, e.z + e.size * 0.1, e.size * 0.9, glows["red"], 0.35 + 0.35 * math.sin(e.t * 30), -0.04)
        if e.k == "pumpkin":
            shine(e.x, e.y, 1.2, 2.0, glows["orange"], 0.4, -0.05)
        elif e.k == "bomber":
            shine(e.x, e.y, 0.0, 0.8, glows["orange"], 0.3 + 0.2 * math.sin(t * 12 + e.seed), -0.05)
        elif e.k == "combine":
            shine(e.x, e.y, 0.4, 1.4, glows["blue" if e.st == "stun" else "orange"], 0.45, -0.05)
        if e.burn > 0:
            add(e.x, e.y, e.z + e.size * 0.2, e.size * 0.7, a.fx["flame"][int(t * 14) % 6], levels=False, op=0.85, bias=-0.06)

    def _add(self, x, y, z0, h, pm, levels=True, op=1.0, rot=None, wide=None, bias=0.0, plus=False, white=None):
        """그릴 것 하나를 모아 둠. z0 은 그림 아래 끝의 높이, h 는 높이. levels 면 pm 은 어두워지는 벌 목록"""
        rx, ry = x - self.w.x, y - self.w.y
        z = rx * self.dx + ry * self.dy
        if z < 0.25 or z > self.seen or op < 0.02:
            return
        q = self.foc / z
        sx = self.half + (-rx * self.dy + ry * self.dx) * q
        if levels:
            lv = z * self.dim - self.art.light[int(y) if 0 <= y < SIZE else 0][int(x) if 0 <= x < SIZE else 0] * 4 - self.lit
            pm = pm[0 if lv < 0 else LAST if lv > LAST else int(lv)]
        if self.dim > 1 and not levels:                     # 짙은 안개에서는 빛과 이펙트도 멀면 흐려짐
            op *= max(0.0, 1 - (z / self.seen) ** 3)
        hh = h * q
        ww = hh * pm.width() / pm.height() if wide is None else wide * q
        x0 = sx - ww / 2
        if x0 < self.rw and x0 + ww > 0:
            top = self.hor - (z0 + h - self.eye) * q
            self.todo.append((z + bias, 0, x0, top, ww, hh, pm, plus, op, rot, z))
            if white:
                self.todo.append((z + bias - 0.01, 0, x0, top, ww, hh, white, True, 0.8, None, z))

    def _shine(self, x, y, z0, h, pm, op=1.0, bias=0.0, wide=None):
        self._add(x, y, z0, h, pm, False, op, None, wide, bias, True)

    def _ambient(self, shine, add):
        """공중에 떠다니는 반딧불·눈·잎·지푸라기: 플레이어 둘레 네모 안을 맴돌게 자리를 접음"""
        w, fx = self.w, self.fxs
        look = AMBIENT_LOOK.get(fx.ambient_kind)
        for i, (ax, ay, z, seed) in enumerate(fx.ambient):
            x = w.x + (ax - w.x) % BOX - BOX / 2
            y = w.y + (ay - w.y) % BOX - BOX / 2
            if look is None:
                shine(x, y, z * 0.7, 0.1, self.art.glows["green"], max(0.0, math.sin(fx.t * 2 + seed * 3)))
                continue
            d, sx = self.project(x, y)
            if 0.4 < d < self.seen and 0 <= sx < self.rw and self.zb[int(sx)] > d:
                self.todo.append((d, 1, sx, self.hor - (z - self.eye) * self.foc / d, max(1.0, self.s * 11 / d), 0,
                                  QColor(look[i % 2]), False, 0.85))

    def _sparks(self):
        for q in self.fxs.parts:
            z, sx = self.project(q[0], q[1])
            if 0.2 < z < 18 and 0 <= sx < self.rw and self.zb[int(sx)] > z:
                k = q[6] / q[7]
                self.todo.append((z, 1, sx, self.hor - (q[2] - self.eye) * self.foc / z, max(1.0, self.foc * q[8] / z * math.sqrt(k)), 0,
                                  q[9], q[10], min(1.0, k * 2)))

    def _put(self, p, v):
        zb, rw = self.zb, self.rw
        if v[1]:                                            # 조각
            _, _, x, y, size, _, color, shiny, op = v
            size = min(size, 18 * self.s)
            if shiny:
                p.setCompositionMode(Plus)
                p.setOpacity(op * 0.5)
                p.drawPixmap(QRectF(x - size * 1.7, y - size * 1.7, size * 3.4, size * 3.4), self.art.glows["orange"], QRectF(0, 0, 96, 96))
            p.setCompositionMode(Over)
            p.setOpacity(op)
            k = max(1, int(size))
            p.fillRect(int(x - size / 2), int(y - size / 2), k, k, color)
            return
        _, _, x, y, w, h, pm, plus, op, rot, z = v
        p.setOpacity(op)
        p.setCompositionMode(Plus if plus else Over)
        if rot is not None:
            if zb[max(0, min(rw - 1, int(x + w / 2)))] > z:
                p.save()
                p.translate(x + w / 2, y + h / 2)
                p.rotate(rot)
                p.drawPixmap(QRectF(-w / 2, -h / 2, w, h), pm, QRectF(pm.rect()))
                p.restore()
            return
        if plus:                                            # 빛은 벽 모서리에서 자르지 않고, 가운데가 보이는 만큼 통째로
            seen = sum(zb[max(0, min(rw - 1, int(x + w * k)))] > z for k in (0.35, 0.5, 0.65))
            if seen:
                p.setOpacity(op * seen / 3)
                p.drawPixmap(QRectF(x, y, w, h), pm, QRectF(pm.rect()))
            return
        c, end = max(0, int(x)), min(rw, int(x + w) + 1)
        k, ph = pm.width() / w, pm.height()
        while c < end:                                      # 벽에 가린 세로줄은 빼고 이어진 조각만
            while c < end and zb[c] <= z:
                c += 1
            b = c
            while c < end and zb[c] > z:
                c += 1
            x1, x2 = max(b, x), min(c, x + w)
            if x2 > x1:
                p.drawPixmap(QRectF(x1, y, x2 - x1, h), pm, QRectF((x1 - x) * k, 0, (x2 - x1) * k, ph))

    def _lines(self, p):
        """충격파, 총알 자국, 번개"""
        fx, s, foc, hor, eye = self.fxs, self.s, self.foc, self.hor, self.eye
        p.setOpacity(1)
        p.setCompositionMode(Plus)
        p.setBrush(Qt.NoBrush)
        for x, y, t, r in fx.rings:
            z, sx = self.project(x, y)
            if z > 0.4:
                q = foc / z
                rr = r * (1 - (1 - t) ** 2) * q
                p.setPen(QPen(QColor(255, 190, 110, int(230 * (1 - t))), max(1.0, 24 * s * (1 - t) / z)))
                p.drawEllipse(QRectF(sx - rr, hor + eye * q - rr * 0.24, rr * 2, rr * 0.48))
        for x, y, z0, left in fx.tracers:
            z, sx = self.project(x, y)
            if z > 0.2:
                p.setPen(QPen(QColor(255, 225, 130, int(150 * left / 0.06)), s))
                p.drawLine(QPointF(self.half + fx.sway * s, self.rh - 190 * s), QPointF(sx, hor - (z0 - eye) * foc / z))
        for x0, y0, x1, y1, t, seed in fx.zaps:
            rng = random.Random(seed + int(t * 30))
            pts = []
            for k in range(9):
                m = k / 8
                z, sx = self.project(x0 + (x1 - x0) * m, y0 + (y1 - y0) * m)
                if z < 0.3:
                    pts = []
                    break
                pts.append(QPointF(sx + rng.uniform(-1, 1) * 20 * s / z, hor - (0.45 - eye + rng.uniform(-0.08, 0.08)) * foc / z))
            if pts:
                for color, width in ((QColor(90, 150, 255, 170), 6), (QColor(235, 245, 255), 2)):
                    p.setPen(QPen(color, width * s))
                    p.drawPolyline(pts)
        p.setPen(Qt.NoPen)

    # ── 화면 앞 ───────────────────────────────────────────
    def _weather(self, p):
        if "slip" in self.w.night.rule:
            s, rng = self.s, self.rng
            p.setOpacity(1)
            p.setCompositionMode(Over)
            p.setPen(QPen(QColor(170, 200, 255, 95), s))
            lean = self.fxs.sway * 0.4 - 9
            for _ in range(70):
                x, y, ln = rng.uniform(-20, W + 20), rng.uniform(-40, H), rng.uniform(18, 46)
                p.drawLine(QPointF(x * s, y * s), QPointF((x + lean * ln / 40) * s, (y + ln) * s))
            p.setPen(Qt.NoPen)

    def _gun(self, p):
        w, fx, a = self.w, self.fxs, self.art
        name = ("shotgun", "corn", "melon")[w.gun]
        shot = fx.since_shot
        swap = 1 - abs(1 - 2 * w.swap / 0.34) if w.swap < 0.34 else 0.0          # 바꾸는 동안 내렸다 올림
        x = W / 2 + math.sin(fx.bob) * 11 * self.moving + fx.sway
        y = H + 22 + abs(math.cos(fx.bob)) * 9 * self.moving + fx.kick * 1.7 + swap * 190 + math.sin(fx.t * 2) * 2
        if w.gun == 0:
            frame = 1 if shot < 0.12 else 2 if 0.26 < shot < 0.40 else 3 if 0.40 <= shot < 0.54 else 0
            life, size, up = 0.07, 210, 196
        elif w.gun == 1:
            frame = fx.spin % 2 if shot < 0.15 else 0
            life, size, up = 0.045, 160, 188
        else:
            frame = 1 if shot < 0.24 or not w.ammo[2] else 2 if shot < 0.48 else 3 if shot < 0.66 else 0
            life, size, up = 0.09, 230, 170
        if shot < life:                                     # 총구 화염
            p.save()
            p.translate(x, y - up)
            p.setCompositionMode(Plus)
            p.setOpacity(0.9)
            p.drawPixmap(QRect(-190, -190, 380, 380), a.glows["orange"])
            p.setCompositionMode(Over)
            p.setOpacity(1)
            p.rotate(fx.muzzle_rot)
            p.drawPixmap(QRect(-size // 2, -size // 2, size, size), a.fx["muzzle"][fx.muzzle])
            p.restore()
        p.save()
        p.translate(x, y)
        p.rotate(fx.sway * 0.14 + (self.rng.uniform(-1, 1) if shot < 0.05 else 0))
        at = QPointF(-GUN_W / 2, -GUN_H)
        p.drawPixmap(at, a.guns[name][frame])
        if fx.light > 0.1:
            p.setOpacity(min(1.0, fx.light))
            p.drawPixmap(at, a.gun_light[name][frame])
        if w.gun == 1 and fx.heat > 0.2:
            p.setCompositionMode(Plus)
            p.setOpacity(fx.heat * 0.8)
            p.drawPixmap(QRect(-46, -224, 92, 70), a.glows["red"])
        p.restore()
        if 0.07 < shot < 0.6 and w.gun != 1:                # 총구 연기
            p.setPen(Qt.NoPen)
            p.setOpacity(max(0.0, 0.30 - shot * 0.5))
            p.setBrush(QColor("#c9c4dd"))
            for k in range(5):
                r = 8 + shot * 48 + k * 2
                p.drawEllipse(QRectF(x - r + math.sin(k * 2 + shot * 4) * 22, y - up - shot * 124 - k * 10 - r, r * 2, r * 1.6))
            p.setBrush(Qt.NoBrush)
        p.setOpacity(1)
        for q in fx.shells:
            p.save()
            p.translate(q[0], q[1])
            p.rotate(q[4])
            k = q[7]
            p.fillRect(QRectF(-k, -k / 2, k * 2, k), QColor(q[6]))
            p.fillRect(QRectF(k * 0.4, -k / 2, k * 0.6, k), QColor("#ffe9a0"))
            p.restore()

    def _bloom(self):
        """작게 줄여 세제곱한 뒤 부드럽게 키워 더함: 밝은 곳만 번짐"""
        small = self.buf.scaled(W // 12, H // 12, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        hot = small.copy()
        p = QPainter(hot)
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        p.drawPixmap(0, 0, small)
        p.drawPixmap(0, 0, small)
        p.end()
        p = QPainter(self.buf)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setCompositionMode(Plus)
        p.setOpacity(0.5)
        p.drawPixmap(self.buf.rect(), hot)
        p.end()
