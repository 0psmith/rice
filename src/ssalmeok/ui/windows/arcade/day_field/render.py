"""낮의 들판 지키기 - 위에서 내려다본 들판 그리기 (Scene). 판(World)과 이펙트(Fx)를 읽기만 하고 바꾸지 않습니다.

그리는 순서: 바닥(타일·물·장식·장애물을 구운 한 장에서 보이는 부분) -> 날씨 밑그림(물결) -> 보석·물건 -> 적(아래쪽이 앞)
-> 캐릭터 -> 투사체 -> 파티클 -> 피해 숫자. 화면 밖(여유 MARGIN)은 건너뜁니다. 글자와 막대는 hud.py 가 그 위에 그립니다.
크기는 480x400 이고 cam 은 맵 위 화면 왼쪽 위 (spawn.camera). 그림은 모두 sprites.Art 가 미리 구워 둔 것만 씁니다."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient

from ssalmeok.core.arcade.day_field.weapons import BOLT_TIME, POP_FALL
from ssalmeok.core.balance import day_field as B
from ssalmeok.ui.windows.arcade.day_field import fx as F
from ssalmeok.ui.windows.arcade.day_field.sprites import BOSS_PX, ENEMY_PX, GLOWS, dir_of

W, H = B.VIEW_W, B.VIEW_H
MARGIN = 56                 # 화면 밖 이만큼까지는 그림 (큰 적이 가장자리에서 잘려 보이지 않게)
Plus, Over = QPainter.CompositionMode_Plus, QPainter.CompositionMode_SourceOver
WALK_FPS = {"aphid": 6, "hopper": 10, "caterpillar": 5, "mouse": 12, "crow": 9, "boar": 8}
TRAIL, TRAIL_GAP = 3, 0.11  # 낫 잔상 수와 간격(라디안)
RAIN = 46                   # 소나기 빗줄기 수
CREAM, INK = QColor("#fff3d6"), QColor(25, 28, 44)
WARN = QColor(255, 70, 50)


def frame_of(e, t):
    """적 e 의 프레임 번호 (일반 적: 걷기 0~3, 4 피격 / 보스: 걷기 0~1, 공격 2~3, 4 피격)"""
    if e.boss:
        if e.st == "stun":
            return 4
        if e.st in ("windup", "charge", "crouch", "jump"):
            return 2 + int(t * 6) % 2
        return int(t * 4 + e.x * 0.01) % 2
    if e.flash > 0:
        return 4
    if e.st == "pause":
        return 0
    fps = WALK_FPS.get(e.kind, 8) * (2 if e.st in ("charge", "hop") else 1)
    return int(t * fps + (id(e) >> 4)) % 4


class Scene:
    def __init__(self, art):
        self.art = art
        self.t = 0.0
        self.view = (0, 0, W, H)
        self._glow_for = {}

    def draw(self, p, w, fx, cam):
        """p 의 480x400 자리에 장면을 그림"""
        art = self.art
        self.t = fx.t
        sx, sy = fx.shake
        ox, oy = round(cam[0] - sx), round(cam[1] - sy)
        p.save()
        p.setCompositionMode(Over)
        p.setOpacity(1.0)
        if not art.ready:                            # 아직 읽는 중이거나 놓은 뒤
            p.fillRect(0, 0, W, H, QColor("#5a8a3a"))
            p.restore()
            return
        p.fillRect(0, 0, W, H, QColor("#3e5a2a"))
        p.drawPixmap(0, 0, art.ground, ox, oy, W, H)
        p.translate(-ox, -oy)
        view = (ox - MARGIN, oy - MARGIN, ox + W + MARGIN, oy + H + MARGIN)
        self.view = view
        self.rings(p, fx, under=True)
        self.loot(p, w, fx)
        self.markers(p, w)
        self.enemies(p, w, fx)
        self.player(p, w, fx)
        if not (w.state == "dusk" and fx.dusk_t > 0.6):     # 노을이 지면 무기도 거둠
            self.shots(p, w)
            self.feathers(p, w)
        self.rings(p, fx, under=False)
        self.beams(p, fx)
        self.particles(p, fx)
        self.numbers(p, fx)
        p.restore()
        if "puddle_slow" in w.rule and w.state != "dusk":
            self.rain(p, fx)

    def inside(self, x, y):
        v = self.view
        return v[0] < x < v[2] and v[1] < y < v[3]

    # ── 바닥 위 ───────────────────────────────────────────
    def rings(self, p, fx, under):
        """충격파·빛 고리. 굵은 것(땅 충격파)은 아래, 가는 것은 위"""
        for x, y, r0, r1, t, dur, c, width in fx.rings:
            if t < 0 or (width >= 5) != under or not self.inside(x, y):
                continue
            k = t / dur
            r = r0 + (r1 - r0) * (1 - (1 - k) ** 3)
            q = QColor(c)
            q.setAlphaF(max(0.0, 1 - k) * 0.9)
            p.setPen(QPen(q, max(1.0, width * (1 - k * 0.6))))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(x, y), r, r * 0.82)

    def loot(self, p, w, fx):
        art, t = self.art, self.t
        gems, big = art.gems, art.gems_big
        for g in w.gems:
            if not self.inside(g.x, g.y):
                continue
            k = 0 if g.value < 5 else 1 if g.value < 25 else 2
            pm = big[k] if g.value > 25 else gems[k]
            if g.pull > 0:                          # 빨려 드는 보석: 캐릭터 반대쪽으로 꼬리
                dx, dy = g.x - w.x, g.y - w.y
                d = math.hypot(dx, dy) or 1.0
                tail = min(18.0, 4 + g.pull * 40)
                p.setPen(QPen(QColor(200, 235, 255, 150), 3))
                p.drawLine(QPointF(g.x, g.y), QPointF(g.x + dx / d * tail, g.y + dy / d * tail))
                p.drawPixmap(int(g.x - pm.width() / 2), int(g.y - pm.height() / 2), pm)
                continue
            bob = math.sin(t * 4 + g.x * 0.07) * 1.5
            p.drawPixmap(int(g.x - pm.width() / 2), int(g.y - pm.height() / 2 + bob), pm)
            if (int(t * 3 + g.x * 0.13 + g.y * 0.07)) % 9 == 0:     # 가끔 반짝
                p.fillRect(int(g.x - 1), int(g.y - 7 + bob), 2, 5, CREAM)
                p.fillRect(int(g.x - 3), int(g.y - 5 + bob), 6, 1, CREAM)
        for it in w.items:
            if not self.inside(it.x, it.y):
                continue
            if it.kind == "chest":
                self.chest(p, it, fx)
                continue
            pm = art.items.get(it.kind)
            if pm is None:
                continue
            bob = math.sin(t * 3 + it.x) * 2
            sh = art.shadow(18)
            p.drawPixmap(int(it.x - sh.width() / 2), int(it.y + 8), sh)
            if it.kind == "magnet":
                g = art.glows["blue"]
                p.setCompositionMode(Plus)
                p.setOpacity(0.5 + 0.3 * math.sin(t * 6))
                p.drawPixmap(QRectF(it.x - 20, it.y - 20 + bob, 40, 40), g, QRectF(g.rect()))
                p.setOpacity(1)
                p.setCompositionMode(Over)
            p.drawPixmap(int(it.x - pm.width() / 2), int(it.y - pm.height() / 2 + bob - 4), pm)

    def chest(self, p, it, fx):
        """바닥의 보물상자: 금빛이 맥박치고, 막 떨어진 것은 튀어 오름"""
        art, t = self.art, self.t
        pm = art.chests.get((it.big, 0, 1))
        if pm is None:
            return
        hop = 0.0
        age = fx.pops.get((round(it.x), round(it.y)))
        if age is not None and age < 0.7:
            k = age / 0.7
            hop = abs(math.sin(k * math.pi * 2)) * 40 * (1 - k)
        g = art.glows["gold"]
        s = 70 if it.big else 50
        p.setCompositionMode(Plus)
        p.setOpacity(0.55 + 0.3 * math.sin(t * 5))
        p.drawPixmap(QRectF(it.x - s / 2, it.y - s / 2 - 4, s, s), g, QRectF(g.rect()))
        p.setOpacity(1)
        p.setCompositionMode(Over)
        sh = art.shadow(pm.width())
        p.drawPixmap(int(it.x - sh.width() / 2), int(it.y + pm.height() / 2 - sh.height() / 2), sh)
        p.drawPixmap(int(it.x - pm.width() / 2), int(it.y - pm.height() / 2 - hop), pm)
        if int(t * 2 + it.x) % 3 == 0:
            p.fillRect(int(it.x + pm.width() / 3), int(it.y - pm.height() / 2 - hop), 2, 2, CREAM)

    def markers(self, p, w):
        """보스 공격 예고: 왕두꺼비가 내려앉을 그림자, 장수풍뎅이 돌진 줄, 허수아비 끌어당기는 원"""
        t = self.t
        self.pepper(p, w)
        for e in w.en:
            if not e.boss or e.dead:
                continue
            if e.kind == "toad" and e.st in ("crouch", "jump"):
                k = min(1.0, e.t / (B.TOAD["crouch"] if e.st == "crouch" else B.TOAD["jump"]))
                r = B.TOAD["r"]
                a = 0.25 + 0.35 * (k if e.st == "jump" else 0.3) + 0.15 * math.sin(t * 20)
                p.setPen(QPen(QColor(255, 70, 50, int(255 * min(1, a + 0.2))), 2, Qt.DashLine))
                p.setBrush(QColor(255, 60, 40, int(90 * a)))
                p.drawEllipse(QPointF(e.tx, e.ty), r, r * 0.82)
                sh = self.art.shadow(96)
                s = 0.5 + 0.5 * k if e.st == "jump" else 0.5
                p.drawPixmap(QRectF(e.tx - 48 * s, e.ty - 20 * s, 96 * s, 40 * s), sh, QRectF(sh.rect()))
            elif e.kind == "beetle" and e.st == "windup":
                L = B.BEETLE["speed"] * B.BEETLE["time"]
                p.setPen(QPen(QColor(255, 70, 50, 120 + int(100 * abs(math.sin(t * 14)))), e.r * 0.9, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(e.x, e.y), QPointF(e.x + e.tx * L, e.y + e.ty * L))
        for s in w.shots:
            if s.kind == "scarecrow" and self.inside(s.x, s.y):
                a = 60 + int(40 * math.sin(t * 8))
                p.setPen(QPen(QColor(255, 210, 90, a), 2, Qt.DotLine))
                p.setBrush(QColor(255, 210, 90, 12))
                p.drawEllipse(QPointF(s.x, s.y), s.r, s.r * 0.82)
            elif s.kind == "popcorn" and self.inside(s.x, s.y):
                k = 1 - max(0.0, s.life) / POP_FALL
                p.setPen(QPen(QColor(255, 240, 180, 200), 1.5))
                p.setBrush(QColor(255, 220, 120, int(70 * k)))
                p.drawEllipse(QPointF(s.x, s.y), s.r * (0.4 + 0.6 * k), s.r * (0.4 + 0.6 * k) * 0.82)

    def pepper(self, p, w):
        """바닥에 남은 고춧가루 (적과 캐릭터보다 아래). 사라지기 전 0.6초 동안 흐려짐"""
        pm = self.art.weapons.get("pepper")
        if pm is None or w.state == "dusk":
            return
        for s in w.shots:
            if s.kind == "pepper" and self.inside(s.x, s.y):
                p.setOpacity(0.8 * min(1.0, max(0.0, s.life) / 0.6))
                p.drawPixmap(QRectF(s.x - s.r, s.y - s.r * 0.82 + 6, 2 * s.r, 1.64 * s.r), pm, QRectF(pm.rect()))
        p.setOpacity(1)

    # ── 적 ────────────────────────────────────────────────
    def enemies(self, p, w, fx):
        art, t = self.art, self.t
        v0, v1, v2, v3 = self.view
        seen = [e for e in w.en if not e.dead and v0 < e.x < v2 and v1 < e.y < v3]
        seen.sort(key=lambda e: e.y + (40 if e.fly else 0))
        fade = fx.dusk_t if w.state == "dusk" and fx.dusk_t >= 0 else -1.0
        if fade > 0.6:
            return
        for e in seen:
            flip = 1 if e.face < 0 else 0
            if e.boss:
                look = art.bosses.get(e.kind)
                px = BOSS_PX
            else:
                pair = art.enemies.get(e.kind)
                look = pair and pair[1 if e.elite else 0]
                px = look.px if look else ENEMY_PX
            if look is None:
                continue
            f = frame_of(e, t)
            lift = 0.0
            if e.fly:
                lift = 10 + math.sin(t * 6 + e.x * 0.05) * 3
            elif e.st == "hop":
                lift = abs(math.sin((e.t % B.HOP_SECONDS) / B.HOP_SECONDS * math.pi)) * 8
            elif e.kind == "toad" and e.st == "jump":
                k = min(1.0, e.t / B.TOAD["jump"])
                lift = math.sin(k * math.pi) * 110
            jx = 0.0
            if e.st == "windup":
                jx = math.sin(t * 60) * 1.5
            elif e.st == "crouch":
                jx = math.sin(t * 40) * 2
            x0, y0 = e.x - px / 2 + jx, e.y - px / 2 - lift - (px * 0.1 if e.boss else 2)
            sh = art.shadow(px * 0.75)
            if sh is not None and not (e.kind == "toad" and e.st == "jump"):
                p.drawPixmap(int(e.x - sh.width() / 2), int(e.y + px * (0.3 if e.boss else 0.28) - sh.height() / 2), sh)
            if fade >= 0:                          # 노을: 하얗게 빛나며 사라짐
                p.setOpacity(max(0.0, 1 - fade / 0.6))
                p.drawPixmap(int(x0), int(y0), look.white[flip][f])
                p.setOpacity(1)
                continue
            if look.halo is not None:
                hp = look.halo[flip][f]
                p.setOpacity(0.6 + 0.4 * math.sin(t * 7 + e.x))
                p.drawPixmap(int(x0 - (hp.width() - px) / 2), int(y0 - (hp.height() - px) / 2), hp)
                p.setOpacity(1)
            if e.boss and e.st == "windup" and e.kind == "crow_king":
                g = art.glows["red"]
                p.setCompositionMode(Plus)
                p.setOpacity(0.5 + 0.5 * abs(math.sin(t * 16)))
                p.drawPixmap(QRectF(e.x - 70, e.y - 70 - lift, 140, 140), g, QRectF(g.rect()))
                p.setOpacity(1)
                p.setCompositionMode(Over)
            pm = look.white[flip][f] if e.flash > 0.05 else look.frames[flip][f]
            p.drawPixmap(int(x0), int(y0), pm)
            if e.st == "stun":
                self.stars(p, e.x, y0 + 6, t)
            if e.boss and (e.hp < e.max_hp):
                self.mini_bar(p, e.x, y0 - 6, 56, e.hp / e.max_hp, QColor("#e0483c"))
            elif e.elite and e.hp < e.max_hp:
                self.mini_bar(p, e.x, y0 - 4, 26, e.hp / e.max_hp, QColor("#ffd23e"))

    @staticmethod
    def stars(p, x, y, t):
        for k in range(3):
            a = t * 5 + k * math.tau / 3
            sx, sy = x + math.cos(a) * 18, y + math.sin(a) * 6
            p.fillRect(int(sx - 1), int(sy - 3), 3, 7, QColor("#ffe04a"))
            p.fillRect(int(sx - 3), int(sy - 1), 7, 3, QColor("#ffe04a"))
            p.fillRect(int(sx), int(sy), 1, 1, QColor("#ffffff"))

    @staticmethod
    def mini_bar(p, x, y, w, part, c):
        x = int(x - w / 2)
        p.fillRect(x - 1, int(y) - 1, w + 2, 5, INK)
        p.fillRect(x, int(y), int(w * max(0.0, part)), 3, c)

    # ── 캐릭터 ────────────────────────────────────────────
    def player(self, p, w, fx):
        art, t = self.art, self.t
        flip = 1 if w.face < 0 else 0
        frames = art.pet.get(("walk" if w.moving else "idle", flip)) or []
        sh = art.shadow(24)
        if sh is not None:
            p.drawPixmap(int(w.x - sh.width() / 2), int(w.y + 9 - sh.height() / 2), sh)
        if frames:
            pm = frames[int(t * (10 if w.moving else 4)) % len(frames)]
            blink = w.iframe > 0 and int(t * 20) % 2 == 0 and w.state == "play"
            if not blink:
                bob = abs(math.sin(t * 12)) * 1.5 if w.moving else 0
                p.drawPixmap(int(w.x - pm.width() / 2), int(w.y + 12 - pm.height() - bob), pm)
        if w.hp < w.max_hp and w.state == "play":
            part = w.hp / w.max_hp
            self.mini_bar(p, w.x, w.y + 16, 28, part, QColor("#ff5a4a") if part < 0.3 else QColor("#5fd068"))

    # ── 투사체 ────────────────────────────────────────────
    def shots(self, p, w):
        art, t = self.art, self.t
        seeds, sickles, drops = art.weapons.get("seed"), art.weapons.get("sickle"), art.weapons.get("drops")
        if not seeds:
            return
        for s in w.shots:
            k = s.kind
            if not self.inside(s.x, s.y):
                continue
            if k == "seed":
                pm = seeds[dir_of(math.atan2(s.vy, s.vx))]
                p.drawPixmap(int(s.x - pm.width() / 2), int(s.y - pm.height() / 2), pm)
            elif k == "sickle":
                r = math.hypot(s.x - w.x, s.y - w.y)
                for g in range(TRAIL, 0, -1):         # 잔상 (돈 쪽 뒤로)
                    a = s.angle - g * TRAIL_GAP
                    pm = sickles[dir_of(a * 2.4)]
                    p.setOpacity(0.32 - 0.09 * g)
                    gx, gy = w.x + math.cos(a) * r, w.y + math.sin(a) * r
                    p.drawPixmap(int(gx - pm.width() / 2), int(gy - pm.height() / 2), pm)
                p.setOpacity(1)
                pm = sickles[dir_of(s.angle * 2.4)]
                p.drawPixmap(int(s.x - pm.width() / 2), int(s.y - pm.height() / 2), pm)
            elif k == "spray":
                self.spray(p, s, drops)
            elif k == "popcorn":
                pm = art.weapons["popcorn"]
                fall = max(0.0, s.life) / POP_FALL
                p.drawPixmap(int(s.x - pm.width() / 2), int(s.y - pm.height() / 2 - fall * 150), pm)
            elif k == "bee":
                pm = art.weapons["bee"][1 if s.vx < 0 else 0]
                p.drawPixmap(int(s.x - pm.width() / 2), int(s.y - pm.height() / 2 + math.sin(t * 30 + s.angle) * 2), pm)
            elif k == "scarecrow":
                pm = art.weapons["scarecrow"]
                hot = s.life < 0.6 and int(t * 16) % 2 == 0
                if hot:
                    g = art.glows["orange"]
                    p.setCompositionMode(Plus)
                    p.drawPixmap(QRectF(s.x - 30, s.y - 34, 60, 60), g, QRectF(g.rect()))
                    p.setCompositionMode(Over)
                sh = art.shadow(24)
                p.drawPixmap(int(s.x - sh.width() / 2), int(s.y + 10), sh)
                wob = math.sin(t * 9) * 1.5
                p.drawPixmap(int(s.x - pm.width() / 2 + wob), int(s.y - pm.height() + 14), pm)
            elif k == "duck":
                pm = art.weapons["duck"][1 if s.vx < 0 else 0][int(t * 9 + s.y * 0.1) % 2]
                sh = art.shadow(24)
                p.drawPixmap(int(s.x - sh.width() / 2), int(s.y + 8), sh)
                hop = abs(math.sin(t * 14 + s.y)) * 4
                p.drawPixmap(int(s.x - pm.width() / 2), int(s.y - pm.height() / 2 - 2 - hop), pm)
            elif k == "pumpkin":
                pm = art.weapons["pumpkin"][dir_of(s.angle)]
                sh = art.shadow(2 * s.r)
                p.drawPixmap(int(s.x - sh.width() / 2), int(s.y + s.r * 0.6), sh)
                z = 2 * s.r * pm.width() / 30          # 그림의 몸(약 30px)을 치는 크기에 맞춤
                p.setOpacity(min(1.0, max(0.0, s.life) / 0.25))
                p.drawPixmap(QRectF(s.x - z / 2, s.y - z / 2, z, z), pm, QRectF(pm.rect()))
                p.setOpacity(1)
            elif k == "bolt":
                self.bolt(p, s)

    def bolt(self, p, s):
        """마른번개: 점 사이를 삐죽빼죽 잇는 줄. 노란 빛 위에 흰 심"""
        k = max(0.0, s.life) / BOLT_TIME
        line = QPolygonF([QPointF(*s.pts[0])])
        for i, ((x0, y0), (x1, y1)) in enumerate(zip(s.pts, s.pts[1:])):
            nx, ny = y0 - y1, x1 - x0
            for j, f in enumerate((0.25, 0.5, 0.75)):
                off = 0.16 * math.sin(i * 7.3 + j * 4.1 + s.x)
                line.append(QPointF(x0 + (x1 - x0) * f + nx * off, y0 + (y1 - y0) * f + ny * off))
            line.append(QPointF(x1, y1))
        p.setBrush(Qt.NoBrush)
        for c, a, width in (("#ffd23e", 0.45, 7), ("#fff0a0", 0.8, 3.5), ("#ffffff", 1.0, 1.5)):
            q = QColor(c)
            q.setAlphaF(a * k)
            p.setPen(QPen(q, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline(line)

    def spray(self, p, s, drops):
        """물뿌리개 물줄기: 부채꼴 물빛과 끝의 물방울 그림"""
        k = max(0.0, s.life) / 0.45
        g = QRadialGradient(s.x, s.y, s.r)
        g.setColorAt(0, QColor(160, 230, 255, int(30 * k)))
        g.setColorAt(0.7, QColor(110, 210, 255, int(120 * k)))
        g.setColorAt(1, QColor(200, 245, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        a, half = math.degrees(s.angle), math.degrees(s.r2)
        p.drawPie(QRectF(s.x - s.r, s.y - s.r, 2 * s.r, 2 * s.r), int((-a - half) * 16), int(2 * half * 16))
        if drops:
            p.setOpacity(min(1.0, k * 1.5))
            for f in (-0.6, 0.0, 0.6):
                aa = s.angle + s.r2 * f
                pm = drops[dir_of(aa)]
                d = s.r * (0.55 + 0.35 * (1 - k))
                p.drawPixmap(int(s.x + math.cos(aa) * d - pm.width() / 2), int(s.y + math.sin(aa) * d - pm.height() / 2), pm)
            p.setOpacity(1)

    def feathers(self, p, w):
        pms = self.art.feather
        if not pms:
            return
        for b in w.bad:
            if self.inside(b.x, b.y):
                pm = pms[dir_of(b.angle)]
                p.drawPixmap(int(b.x - pm.width() / 2), int(b.y - pm.height() / 2), pm)

    # ── 빛·파티클·숫자 ────────────────────────────────────
    def beams(self, p, fx):
        """레벨업 빛기둥: 가운데가 밝고 가장자리·위로 갈수록 흐려지는 기둥"""
        for x, y, t, dur in fx.beams:
            k = t / dur
            a = (1 - k) * min(1.0, k * 8)
            w = 30 + 34 * k
            g = QLinearGradient(x - w / 2, 0, x + w / 2, 0)
            g.setColorAt(0, QColor(255, 230, 140, 0))
            g.setColorAt(0.3, QColor(255, 236, 160, int(120 * a)))
            g.setColorAt(0.5, QColor(255, 255, 235, int(235 * a)))
            g.setColorAt(0.7, QColor(255, 236, 160, int(120 * a)))
            g.setColorAt(1, QColor(255, 230, 140, 0))
            p.setCompositionMode(Plus)
            for i, h in enumerate((90, 70, 60, 50)):    # 위로 갈수록 흐리게 (네 토막)
                top = y + 10 - sum((90, 70, 60, 50)[:i + 1])
                p.setOpacity(1.0 - i * 0.24)
                p.fillRect(QRectF(x - w / 2, top, w, h), g)
            p.setOpacity(1)
            glow = self.art.glows.get("gold")
            if glow is not None:
                p.setOpacity(a)
                p.drawPixmap(QRectF(x - 40, y - 30, 80, 60), glow, QRectF(glow.rect()))
                p.setOpacity(1)
            p.setCompositionMode(Over)

    def glow_of(self, c):
        """색 c 에 가장 가까운 미리 구운 빛 (색마다 한 번만 찾음)"""
        key = c.rgb()
        got = self._glow_for.get(key)
        if got is None:
            name = min(GLOWS, key=lambda n: sum((a - b) ** 2 for a, b in zip(GLOWS[n], (c.red(), c.green(), c.blue()))))
            got = self._glow_for[key] = self.art.glows.get(name)
        return got

    def particles(self, p, fx):
        glows = self.art.glows
        v0, v1, v2, v3 = self.view
        white = glows.get("white")
        plus = False
        for q in fx.parts:
            x, y = q[0], q[1] - q[2]
            if not (v0 < x < v2 and v1 < y < v3):
                continue
            k = q[6] / q[7]
            kind, s, c = q[10], q[8], q[9]
            if kind == F.GLOW:
                if not plus:
                    p.setCompositionMode(Plus)
                    plus = True
                p.setOpacity(k)
                p.drawPixmap(QRectF(x - s, y - s, 2 * s, 2 * s), self.glow_of(c) or white, QRectF(0, 0, 64, 64))
                continue
            if plus:
                p.setCompositionMode(Over)
                plus = False
                p.setOpacity(1)
            if kind == F.SQUARE:
                n = max(1, int(s * (0.5 + 0.5 * k)))
                p.fillRect(int(x - n / 2), int(y - n / 2), n, n, c)
            elif kind == F.STAR:
                n = max(1, int(s * k + 0.5))
                p.fillRect(int(x - n), int(y), 2 * n + 1, 1, c)
                p.fillRect(int(x), int(y - n), 1, 2 * n + 1, c)
            elif kind == F.KERNEL:
                p.fillRect(int(x - 2), int(y - 2), 5, 4, c)
                p.fillRect(int(x - 1), int(y - 3), 3, 1, c)
                p.fillRect(int(x), int(y + 1), 2, 1, QColor("#e8b040"))
            elif kind == F.DROP:
                p.fillRect(int(x - 1), int(y - 2), 3, 4, c)
                p.fillRect(int(x), int(y - 2), 1, 1, CREAM)
            elif kind == F.STREAK:
                p.setOpacity(min(1.0, k * 2) * 0.6)
                d = math.hypot(q[3], q[4]) or 1.0
                p.setPen(QPen(c, 1))
                p.drawLine(QPointF(x, y), QPointF(x - q[3] / d * s, y - q[4] / d * s))
                p.setOpacity(1)
        p.setOpacity(1)
        p.setCompositionMode(Over)

    def numbers(self, p, fx):
        digits = self.art.digits
        if not digits:
            return
        for x, y, t, value, style, big, drift in fx.nums:
            k = t / F.NUM_LIFE
            glyphs = digits.get((style, big))
            if not glyphs:
                continue
            s = str(value)
            pop = 1 - (1 - min(1.0, t / 0.12)) ** 2
            yy = y - 6 - pop * 12 - k * 10
            xx = x + drift * k
            width = sum(glyphs[c].width() - 2 for c in s if c in glyphs)
            p.setOpacity(1.0 if k < 0.6 else max(0.0, (1 - k) / 0.4))
            cx = xx - width / 2
            for ch in s:
                g = glyphs.get(ch)
                if g is not None:
                    p.drawPixmap(int(cx), int(yy), g)
                    cx += g.width() - 2
        p.setOpacity(1)

    def rain(self, p, fx):
        """소나기: 화면에 비스듬한 빗줄기 (맵이 아니라 화면 자리)"""
        t = fx.t
        p.setPen(QPen(QColor(220, 240, 255, 110), 1))
        for i in range(RAIN):
            h = (i * 2654435761) & 0xFFFF
            x = (h % W + t * 60) % (W + 40) - 20
            y = ((h >> 4) % H + t * 520 + i * 37) % (H + 40) - 20
            p.drawLine(QPointF(x, y), QPointF(x - 3, y + 10))
