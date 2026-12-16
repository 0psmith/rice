"""밤의 농장 지키기 - 장면 위에 그리는 것: 체력·탄약·점수(Hud.draw), 오늘의 밤 소개, 강화 고르기, 멈춤 (Hud).

자리는 모두 480x400 기준이고, [크게]에서는 화면이 QPainter 를 두 배로 키워 부릅니다(글자도 또렷하게 커짐).
글꼴은 설정과 상관없이 도트 글꼴(갈무리)을 씁니다. 글은 view/night_farm.py 가 만듭니다."""
import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen, QRadialGradient

from ssalmeok.core.balance import night_farm as B
from ssalmeok.ui.theme.style import FAMILY
from ssalmeok.ui.windows.arcade.night_farm.render import H, W
from ssalmeok.view import night_farm as T

INK, CREAM, GOLD, GREY = QColor(13, 10, 22), QColor("#fff3d6"), QColor("#ffcf4a"), QColor("#b9b4cf")
RED, GREEN, VIOLET = QColor("#ff5a4a"), QColor("#8dff9a"), QColor("#c58aff")
PANEL = QColor(20, 18, 42, 232)
CARD_W, CARD_H, CARD_Y, CARD_GAP = 144, 190, 112, 10
ICON = 48
ICONS = tuple(B.UPGRADES)           # upgrades.png 의 칸 순서
Plus, Over = QPainter.CompositionMode_Plus, QPainter.CompositionMode_SourceOver
WARN_HP = 0.3


def pixel_font(size):
    """도트 글꼴: 11·22·33px 은 굵은 갈무리11, 14px 은 갈무리14"""
    family = FAMILY.get("galmuri") if size % 11 == 0 else FAMILY.get(("alt", "galmuri"))
    f = QFont(family or FAMILY.get("galmuri") or "")
    f.setPixelSize(size)
    f.setStyleStrategy(QFont.StyleStrategy(QFont.NoAntialias | QFont.PreferMatch))
    return f


def card_rect(i, n=3):
    """강화 카드 i 의 자리 (480x400)"""
    left = (W - n * CARD_W - (n - 1) * CARD_GAP) // 2
    return QRect(left + i * (CARD_W + CARD_GAP), CARD_Y, CARD_W, CARD_H)


def wrap(text, fm, width):
    """띄어쓰기에서 줄을 바꿈"""
    lines, line = [], ""
    for word in text.split(" "):
        more = f"{line} {word}".strip()
        if line and fm.horizontalAdvance(more) > width:
            lines.append(line)
            line = word
        else:
            line = more
    return lines + [line]


class Hud:
    def __init__(self):
        self.fonts = {s: pixel_font(s) for s in (11, 14, 22, 33)}
        self.fm = {s: QFontMetrics(f) for s, f in self.fonts.items()}

    # ── 도우미 ────────────────────────────────────────────
    def text(self, p, x, y, s, size=11, color=CREAM, align=-1, outline=True):
        """글 한 줄. y 는 글자 윗변, align 은 -1 왼쪽 / 0 가운데 / 1 오른쪽이 x"""
        if not s:
            return
        fm = self.fm[size]
        if align >= 0:
            w = fm.horizontalAdvance(s)
            x -= w if align else w // 2
        p.setFont(self.fonts[size])
        y += fm.ascent()
        x, y = int(x), int(y)
        if outline:
            p.setPen(INK)
            d = 2 if size > 14 else 1
            for dx, dy in ((-d, 0), (d, 0), (0, -d), (0, d), (d, d)):
                p.drawText(x + dx, y + dy, s)
        p.setPen(color)
        p.drawText(x, y, s)

    @staticmethod
    def bar(p, x, y, w, h, part, color, back=None, ghost=0.0):
        p.fillRect(x - 2, y - 2, w + 4, h + 4, INK)
        p.fillRect(x, y, w, h, back or QColor(52, 46, 78))
        if ghost > part:                                    # 방금 깎인 만큼
            p.fillRect(QRectF(x, y, w * min(1.0, ghost), h), QColor(255, 240, 220, 200))
        if part > 0:
            p.fillRect(QRectF(x, y, w * min(1.0, part), h), color)
            p.fillRect(QRectF(x, y, w * min(1.0, part), max(1, h // 4)), QColor(255, 255, 255, 70))

    # ── 판 ────────────────────────────────────────────────
    def draw(self, p, w, fx, scene):
        p.setOpacity(1)
        p.setCompositionMode(Over)
        self.tints(p, w, fx)
        self.floats(p, fx, scene)
        if w.state in ("play", "pick"):
            self.crosshair(p, w, fx)
            self.status(p, w, fx)
        self.top(p, w, fx)
        self.say(p, fx)
        if w.state == "over":
            self.fallen(p, fx)

    def tints(self, p, w, fx):
        """다침(맞은 쪽이 붉게), 체력이 적을 때 가장자리, 회복"""
        low = max(0.0, 1 - w.hp / (w.max_hp * WARN_HP)) if w.state != "dawn" else 0.0
        edge = max(fx.hurt * 0.75, low * (0.35 + 0.15 * math.sin(fx.t * 6)))
        if edge > 0.02:
            g = QRadialGradient(W / 2, H / 2, 300)
            g.setColorAt(0.5, QColor(200, 20, 20, 0))
            g.setColorAt(1, QColor(200, 20, 20, int(210 * edge)))
            p.fillRect(0, 0, W, H, g)
        if fx.hurt > 0.05 and w.state == "play":
            p.save()
            p.translate(W / 2, H / 2 - 14)
            p.rotate(math.degrees(fx.hurt_ang))
            p.setPen(QPen(QColor(255, 70, 50, int(255 * fx.hurt)), 7))
            p.drawArc(QRectF(-92, -92, 184, 184), int((90 - 24) * 16), 48 * 16)
            p.restore()
        if fx.heal > 0.02:
            p.fillRect(0, 0, W, H, QColor(90, 255, 140, int(50 * fx.heal)))

    def floats(self, p, fx, scene):
        for x, y, z, t, life, s, color, big in fx.texts:
            d, sx, sy = scene.screen(x, y, z)
            if d < 0.2 or not -40 < sx < W + 40:
                continue
            k = t / life
            p.setOpacity(min(1.0, (1 - k) * 2.5))
            self.text(p, sx, sy - 12, s, 22 if big and t > 0.04 else 14 if big or d < 5 else 11, QColor(color), 0)
        p.setOpacity(1)

    def crosshair(self, p, w, fx):
        x, y = W // 2, H // 2 - 14
        gap = int(6 + fx.kick * 0.5 + (3 if w.gun == 0 else 0))
        for c, r in ((INK, 1), (CREAM, 0)):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = gap, gap + 6
                q = QRect(x + (a if dx > 0 else -b if dx < 0 else -1), y + (a if dy > 0 else -b if dy < 0 else -1),
                          6 if dx else 2, 6 if dy else 2)
                p.fillRect(q.adjusted(-r, -r, r, r), c)
        mark = max(fx.hit_mark, fx.kill_mark)
        if mark > 0:
            p.setPen(QPen(RED if fx.kill_mark > 0 else CREAM, 2))
            a = 8 if fx.kill_mark <= 0 else 10
            for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                p.drawLine(x + sx * a, y + sy * a, x + sx * (a + 6), y + sy * (a + 6))

    def status(self, p, w, fx):
        """아래: 체력·대시 | 무기·탄약"""
        part = w.hp / w.max_hp
        shake = int(math.sin(fx.t * 70) * 3 * fx.hurt)
        x, y = 14 + shake, H - 26
        self.text(p, x, y - 17, "체력", 11, GREY)
        self.text(p, x + 130, y - 28, f"{max(0, math.ceil(w.hp))}", 22, RED if part <= WARN_HP else CREAM, 1)
        self.bar(p, x, y, 130, 12, part, RED if part <= WARN_HP else QColor("#5fd068"), ghost=fx.shown_hp / w.max_hp)
        ready = 1 - w.dash_cd / B.DASH_COOLDOWN
        self.bar(p, x, y + 17, 130, 3, ready, QColor("#6fc8ff") if ready >= 1 else QColor("#47668a"))
        gun = B.GUNS[w.gun]
        x = W - 14
        ammo = w.ammo[w.gun]
        empty = ammo == 0
        self.text(p, x, y - 6, T.ammo_text(ammo), 22, RED if empty else CREAM, 1)
        self.text(p, x, y - 22, gun["name"], 11, GREY, 1)
        for i in range(len(B.GUNS)):                        # 가진 무기 번호
            q = QRect(x - 110 + i * 17, y, 14, 14)
            if not w.have[i]:
                continue
            on = i == w.gun
            p.fillRect(q.adjusted(-1, -1, 1, 1), INK)
            p.fillRect(q, GOLD if on else QColor(60, 54, 90))
            self.text(p, q.center().x() + 1, q.y() + 1, str(i + 1), 11, INK if on else RED if w.ammo[i] == 0 else CREAM, 0, False)

    def top(self, p, w, fx):
        self.text(p, 14, 8, f"{round(fx.shown_score):,}", 22, GOLD)
        self.text(p, 14, 34, T.wave_text(w.wave), 11, CREAM)
        if w.state == "play":
            self.text(p, 14, 48, T.left_text(len(w.en) + len(w.portals) + len(w.queue)), 11, GREY)
        combo = T.combo_text(w.combo, w.combo_mult)
        if combo and w.state == "play":
            self.text(p, W - 14, 8, combo, 22 if w.combo_mult > 1 else 11, GOLD if w.combo_mult > 1 else CREAM, 1)
            self.bar(p, W - 104, 38, 90, 4, w.combo_left / w.combo_seconds, GOLD)
        if w.boss:
            b = w.boss
            name = B.BOSSES[b.k]["name"]
            self.text(p, W // 2, 54, name, 11, CREAM, 0)
            self.bar(p, W // 2 - 110, 72, 220, 9, b.hp / b.max_hp, QColor("#6fc8ff") if b.st == "stun" else QColor("#e0483c"))

    def say(self, p, fx):
        if not fx.banner:
            return
        title, sub, left, total = fx.banner
        k = min(1.0, (total - left) / 0.18, left / 0.35)
        p.setOpacity(max(0.0, k))
        y = 104 - int((1 - k) * 12)
        g = QLinearGradient(0, 0, W, 0)
        for at, a in ((0, 0), (0.25, 170), (0.75, 170), (1, 0)):
            g.setColorAt(at, QColor(13, 10, 22, a))
        p.fillRect(0, y - 8, W, 66, g)
        self.text(p, W // 2, y - 2, title, 33, GOLD, 0)
        self.text(p, W // 2, y + 38, sub, 11, CREAM, 0)
        p.setOpacity(1)

    def fallen(self, p, fx):
        p.fillRect(0, 0, W, H, QColor(60, 0, 8, int(170 * min(1.0, fx.ended / 1.2))))
        if fx.ended > 0.4:
            self.text(p, W // 2, H // 2 - 40, "쓰러졌어요", 33, CREAM, 0)

    # ── 오늘의 밤 소개 ────────────────────────────────────
    def intro(self, p, night, left, t):
        """left: 아직 읽지 않은 그림의 비율 (0 이면 시작할 수 있음)"""
        info = T.intro(night)
        p.fillRect(0, 0, W, H, QColor(13, 10, 30, 150))
        self.text(p, W // 2, 30, info["title"], 33, GOLD, 0)
        self.text(p, W // 2, 72, info["map"], 14, CREAM, 0)
        box = QRect(60, 100, W - 120, 100)
        self.panel(p, box, VIOLET)
        self.text(p, box.x() + 16, box.y() + 14, info["rule"], 22, CREAM)
        self.text(p, box.right() - 14, box.y() + 18, info["mult"], 14, GOLD, 1)
        self.text(p, box.x() + 16, box.y() + 46, info["desc"], 11, GREY)
        self.text(p, box.x() + 16, box.y() + 72, "오늘의 보스", 11, GREY)
        self.text(p, box.x() + 86, box.y() + 70, info["boss"], 14, RED)
        y = 220
        for i, (key, what) in enumerate(T.CONTROLS):
            col, row = i % 2, i // 2
            x = 60 + col * 186
            kw = self.fm[11].horizontalAdvance(key) + 12
            p.fillRect(x, y + row * 26, kw, 19, INK)
            p.fillRect(x + 1, y + row * 26 + 1, kw - 2, 16, QColor(66, 60, 100))
            self.text(p, x + 6, y + row * 26 + 3, key, 11, CREAM, outline=False)
            self.text(p, x + kw + 8, y + row * 26 + 3, what, 11, GREY)
        if left > 0:
            self.text(p, W // 2, 326, T.LOADING, 14, GREY, 0)
            self.bar(p, W // 2 - 90, 352, 180, 6, 1 - left, GOLD)
        elif t % 1.2 < 0.85:
            self.text(p, W // 2, 330, T.START_HINT, 22, CREAM, 0)

    @staticmethod
    def panel(p, r, color, fill=PANEL):
        p.fillRect(r.adjusted(-3, -3, 3, 3), INK)
        p.fillRect(r.adjusted(-1, -1, 1, 1), color)
        p.fillRect(r.adjusted(1, 1, -1, -1), fill)

    # ── 강화 고르기 ───────────────────────────────────────
    def pick(self, p, w, hover, t, icons):
        """t: 이 화면이 뜬 뒤 흐른 초 (카드가 아래에서 올라옴)"""
        p.fillRect(0, 0, W, H, QColor(13, 10, 30, int(170 * min(1.0, t / 0.2))))
        self.text(p, W // 2, 52, T.pick_title(w.wave), 22, GOLD, 0)
        for i, (uid, name, desc, have, most) in enumerate(T.offer_cards(w.offers, w.owned)):
            k = max(0.0, min(1.0, (t - i * 0.06) / 0.22))
            r = card_rect(i, len(w.offers)).translated(0, int((1 - k) ** 2 * 260))
            on = i == hover
            if on:
                r.translate(0, -4)
            self.panel(p, r, GOLD if on else QColor(96, 86, 150), QColor(44, 38, 84, 242) if on else PANEL)
            cx = r.center().x()
            self.text(p, r.x() + 9, r.y() + 8, str(i + 1), 11, GOLD if on else GREY)
            p.drawPixmap(QRect(cx - 40, r.y() + 16, 80, 80), icons[ICONS.index(uid)])
            self.text(p, cx, r.y() + 102, name, 14, CREAM, 0)
            for j, line in enumerate(wrap(desc, self.fm[11], CARD_W - 18)):
                self.text(p, cx, r.y() + 124 + j * 15, line, 11, GREY, 0)
            for j in range(most):                           # 단계: 가진 만큼 금색, 이번에 얻을 것은 깜빡임
                q = QRect(cx - most * 7 + j * 14 + 1, r.bottom() - 16, 10, 6)
                p.fillRect(q.adjusted(-1, -1, 1, 1), INK)
                new = j == have and on and t % 0.6 < 0.35
                p.fillRect(q, GOLD if j < have or new else QColor(70, 64, 104))
        if t > 0.35:
            self.text(p, W // 2, CARD_Y + CARD_H + 22, T.PICK_HINT, 11, GREY, 0)

    def paused(self, p, owned):
        p.fillRect(0, 0, W, H, QColor(13, 10, 30, 190))
        self.text(p, W // 2, H // 2 - 44, T.PAUSED, 33, CREAM, 0)
        for j, line in enumerate(wrap(T.owned_line(owned), self.fm[11], W - 80)):
            self.text(p, W // 2, H // 2 + 92 + j * 16, line, 11, GREY, 0)
