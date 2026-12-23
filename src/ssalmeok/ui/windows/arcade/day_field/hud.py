"""낮의 들판 지키기 - 장면 위에 그리는 것: 지난 시간·한계 단계·다음 보스·체력·경험치·레벨·점수·이번 주 최고·보스 체력(Hud.draw),
레벨업 카드, 보물상자 연출, 오늘의 들판 소개, 해 질 녘(30분)과 쓰러짐.

자리는 모두 480x400 기준이고, [크게]에서는 화면이 QPainter 를 두 배로 키워 부릅니다. 글꼴은 도트 글꼴(갈무리)을 씁니다.
글은 view/day_field.py 가 만듭니다. 보물상자 연출은 흐른 시간 t 만으로 정해지므로(상태 없음) 화면은 t 만 넘기면 되고,
빨리 넘기기는 t 를 CHEST_DONE 너머로 보내면 됩니다."""
import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (QColor, QConicalGradient, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF,
                           QRadialGradient)

from ssalmeok.core.arcade.day_field import spawn
from ssalmeok.core.arcade.day_field.cards import CHOICES, ITEMS
from ssalmeok.core.balance import day_field as B
from ssalmeok.ui.theme.style import FAMILY
from ssalmeok.ui.windows.arcade.day_field.render import H, W
from ssalmeok.view import day_field as T

INK, CREAM, GOLD, GREY = QColor(25, 22, 40), QColor("#fff6dc"), QColor("#ffd23e"), QColor("#c9c2dc")
RED, GREEN, SKY = QColor("#ff5a4a"), QColor("#6fe07a"), QColor("#7ac8ff")
PANEL = QColor(40, 34, 70, 236)
CARD_W, CARD_H, CARD_Y, CARD_GAP = 136, 178, 118, 12
Plus, Over = QPainter.CompositionMode_Plus, QPainter.CompositionMode_SourceOver
WARN_HP = 0.3
RAINBOW = ("#ff6a6a", "#ffb03a", "#ffe04a", "#6ae07a", "#5ab0ff", "#b07aff")

# 보물상자 연출 시간표 (초)
CHEST_RUMBLE = 0.6          # 1. 들썩이며 빛이 새어 나옴
CHEST_SPIN = 0.9            # 3. 칸이 돌기 시작
CHEST_STOP, CHEST_GAP = 1.6, 0.3    # 칸 i 가 멈추는 때 = CHEST_STOP + i x CHEST_GAP
CHEST_TAIL = 0.9            # 마지막 칸이 멈춘 뒤 이름이 다 뜨고 [계속]까지
CHEST_MIN = 3.0
SLOT, SLOT_GAP, SLOT_Y = 72, 10, 66
COINS = 40


def chest_done(n):
    """칸이 n 개인 상자 연출이 끝나는 때"""
    return max(CHEST_MIN, CHEST_STOP + (n - 1) * CHEST_GAP + CHEST_TAIL)


def pixel_font(size):
    """도트 글꼴: 11·22·33px 은 굵은 갈무리11, 14px 은 갈무리14"""
    family = FAMILY.get("galmuri") if size % 11 == 0 else FAMILY.get(("alt", "galmuri"))
    f = QFont(family or FAMILY.get("galmuri") or "")
    f.setPixelSize(size)
    f.setStyleStrategy(QFont.StyleStrategy(QFont.NoAntialias | QFont.PreferMatch))
    return f


def card_rect(i, n=3):
    """카드 i 의 자리 (480x400, 다 올라온 뒤)"""
    left = (W - n * CARD_W - (n - 1) * CARD_GAP) // 2
    return QRect(left + i * (CARD_W + CARD_GAP), CARD_Y, CARD_W, CARD_H)


def pet_span(n, pick):
    """소개 화면에 보이는 동물 칸 번호들 (고른 칸 앞뒤로 3칸까지)"""
    return range(max(0, pick - 3), min(n, pick + 4))


def pet_rect(j, pick):
    """소개 화면의 동물 칸 j 자리 (480x400, 고른 칸 pick 이 가운데)"""
    x = W // 2 + (j - pick) * 60
    return QRect(x - 26, 208, 52, 56)


START_RECT = QRect(W // 2 - 130, 348, 260, 40)     # 소개 화면의 출발 글자 자리 (누르면 출발)


def vignette(radius, inner, rgb):
    """화면 가장자리 색 (480x400, 가장자리 알파 255). 그릴 때 불투명도로 세기를 정함 (한 번만 만듦)"""
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    g = QRadialGradient(W / 2, H / 2, radius)
    g.setColorAt(inner, QColor(*rgb, 0))
    g.setColorAt(1, QColor(*rgb, 255))
    p = QPainter(img)
    p.fillRect(0, 0, W, H, g)
    p.end()
    return QPixmap.fromImage(img)


def slot_rect(i, n):
    left = (W - n * SLOT - (n - 1) * SLOT_GAP) // 2
    return QRect(left + i * (SLOT + SLOT_GAP), SLOT_Y, SLOT, SLOT)


def back_out(k):
    """끝에서 살짝 넘쳤다 돌아오는 0~1"""
    k = min(max(k, 0.0), 1.0)
    s = 1.70158
    k -= 1
    return k * k * ((s + 1) * k + s) + 1


def wrap(text, fm, width):
    lines, line = [], ""
    for word in text.split(" "):
        more = f"{line} {word}".strip()
        if line and fm.horizontalAdvance(more) > width:
            lines.append(line)
            line = word
        else:
            line = more
    return lines + [line]


def noise(i, k=0):
    """정해진 0~1 값 (연출에서 무작위처럼 보이되 같은 t 면 같은 그림)"""
    h = (i * 2654435761 + k * 40503 + 12345) & 0xFFFFFFFF
    h ^= h >> 15
    h = (h * 2246822519) & 0xFFFFFFFF
    return ((h ^ (h >> 13)) & 0xFFFF) / 0xFFFF


class Hud:
    def __init__(self, art):
        self.art = art
        self.fonts = {s: pixel_font(s) for s in (11, 14, 22, 33)}
        self.fm = {s: QFontMetrics(f) for s, f in self.fonts.items()}
        self._stills = {}
        self.vignettes = {"red": vignette(300, 0.55, (220, 20, 20)), "heat": vignette(320, 0.6, (255, 140, 30))}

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
    def bar(p, x, y, w, h, part, color, back=None):
        p.fillRect(x - 2, y - 2, w + 4, h + 4, INK)
        p.fillRect(x, y, w, h, back or QColor(60, 54, 86))
        if part > 0:
            p.fillRect(QRectF(x, y, w * min(1.0, part), h), color)
            p.fillRect(QRectF(x, y, w * min(1.0, part), max(1, h // 3)), QColor(255, 255, 255, 80))

    @staticmethod
    def panel(p, r, edge, fill=PANEL):
        p.fillRect(r.adjusted(-3, -3, 3, 3), INK)
        p.fillRect(r.adjusted(-1, -1, 1, 1), edge)
        p.fillRect(r.adjusted(1, 1, -1, -1), fill)

    def glow(self, p, name, x, y, size, alpha=1.0):
        g = self.art.glows.get(name)
        if g is None or alpha <= 0:
            return
        p.setCompositionMode(Plus)
        p.setOpacity(min(1.0, alpha))
        p.drawPixmap(QRectF(x - size / 2, y - size / 2, size, size), g, QRectF(g.rect()))
        p.setOpacity(1)
        p.setCompositionMode(Over)

    def icon(self, p, item, rect, opacity=1.0):
        pm = self.art.cards.get(item)
        if pm is not None:
            p.setOpacity(opacity)
            p.drawPixmap(rect, pm)
            p.setOpacity(1)

    # ── 판 ────────────────────────────────────────────────
    def draw(self, p, w, fx, best=None):
        """best: 이번 주 내 최고 점수 (없으면 None)"""
        if not self.art.ready:                       # 그림을 읽는 중이거나 놓은 뒤 (장면도 비어 있음)
            return
        p.setOpacity(1)
        p.setCompositionMode(Over)
        self.tints(p, w, fx)
        self.top(p, w, fx, best)
        self.boss_bar(p, w)
        self.owned(p, w)
        self.banner(p, fx)
        self.gold_banner(p, fx)

    def tints(self, p, w, fx):
        """맞음(가장자리 붉게), 체력이 적을 때, 무더위, 레벨업(밝게), 보스 처치(하얗게)"""
        low = max(0.0, 1 - w.hp / (w.max_hp * WARN_HP)) if w.state == "play" else 0.0
        edge = max(fx.hurt * 0.85, low * (0.3 + 0.15 * math.sin(fx.t * 6)))
        if edge > 0.02:
            p.setOpacity(220 / 255 * min(1.0, edge))
            p.drawPixmap(0, 0, self.vignettes["red"])
        if w.rule.get("speed", 1.0) > 1:
            p.setOpacity((60 + 15 * math.sin(fx.t * 2)) / 255)
            p.drawPixmap(0, 0, self.vignettes["heat"])
        p.setOpacity(1)
        if fx.bright > 0.01:
            p.fillRect(0, 0, W, H, QColor(255, 250, 220, int(90 * fx.bright)))
        if fx.flash > 0.01:
            p.fillRect(0, 0, W, H, QColor(255, 255, 255, int(170 * fx.flash)))

    def top(self, p, w, fx, best=None):
        """위: 경험치 줄(맨 위), 레벨, 지난 시간(가운데, 크게)과 한계 단계, 다음 보스까지, 점수와 이번 주 최고, 체력"""
        part = w.xp / w.xp_next if w.xp_next else 0
        p.fillRect(0, 0, W, 9, INK)
        p.fillRect(1, 1, W - 2, 7, QColor(40, 50, 90))
        p.fillRect(QRectF(1, 1, (W - 2) * min(1.0, part), 7), SKY)
        p.fillRect(QRectF(1, 1, (W - 2) * min(1.0, part), 2), QColor(220, 245, 255))
        if fx.bright > 0.01:
            p.fillRect(1, 1, W - 2, 7, QColor(255, 255, 255, int(220 * fx.bright)))
        self.text(p, 10, 14, T.level_text(w.level), 14, GOLD)
        clock = T.clock(w.time)
        self.text(p, W // 2, 12, clock, 22, CREAM, 0)
        if w.stage > 0:
            self.text(p, W // 2 + self.fm[22].horizontalAdvance(clock) // 2 + 8, 18, T.stage_text(w.stage), 11, RED)
        due = spawn.boss_due(w.boss_next)
        if w.state == "play" and due < B.LIMIT_SECONDS:
            left = due - w.time
            blink = left <= 10 and int(fx.t * 4) % 2 == 0
            color = (CREAM if blink else GOLD) if left <= 30 else GREY
            self.text(p, W // 2, 38, T.next_boss_text(left), 11, color, 0)
        self.text(p, W - 10, 14, f"{w.score:,}", 14, GOLD, 1)
        self.text(p, W - 10, 32, f"처치 {w.kills:,}", 11, GREY, 1)
        line = T.best_text(w.score, best)
        if line:
            self.text(p, W - 10, 46, line, 11, GOLD if line == T.BEST_KEEP else GREY, 1)
        hp = w.hp / w.max_hp if w.max_hp else 0
        shake = int(math.sin(fx.t * 70) * 3 * fx.hurt)
        self.bar(p, 10 + shake, 36, 110, 8, hp, RED if hp <= WARN_HP else GREEN)
        self.text(p, 126 + shake, 32, f"{max(0, math.ceil(w.hp))}", 11, RED if hp <= WARN_HP else CREAM)

    def boss_bar(self, p, w):
        """살아 있는 보스 중 가장 나중에 나온 것의 이름과 체력"""
        boss = next((e for e in reversed(w.en) if e.boss and not e.dead), None)
        if boss is None or w.state != "play":
            return
        self.text(p, W // 2, 54, T.boss_name(boss.kind), 11, CREAM, 0)
        stun = boss.st == "stun"
        self.bar(p, W // 2 - 110, 70, 220, 7, boss.hp / boss.max_hp, SKY if stun else QColor("#e0483c"))

    def owned(self, p, w):
        """아래 왼쪽: 가진 무기·보조 그림과 단계"""
        x, y = 8, H - 28
        for kind in ("weapon", "passive"):
            for item, lv in w.owned.items():
                if lv <= 0 or ITEMS.get(item, {}).get("kind") != kind:
                    continue
                pm = self.art.cards_tiny.get(item)
                p.fillRect(x - 1, y - 1, 22, 22, INK)
                p.fillRect(x, y, 20, 20, QColor(60, 54, 90, 200))
                if pm is not None:
                    p.drawPixmap(x, y, pm)
                for k in range(B.ITEM_MAX):
                    p.fillRect(x + k * 4, y + 22, 3, 2, GOLD if k < lv else QColor(70, 64, 100))
                x += 24
            x += 6

    def banner(self, p, fx):
        """보스 경고 띠: 빨강·검정 줄무늬가 지나가고 가운데 글"""
        if not fx.banner:
            return
        text, left, total = fx.banner
        k = min(1.0, (total - left) / 0.2, left / 0.35)
        if k <= 0:
            return
        y, h = 150, int(60 * k)
        top = y - h // 2
        p.fillRect(0, top, W, h, QColor(20, 8, 12, 210))
        stripe = int(fx.t * 80) % 24
        for x in range(-24 + stripe, W + 24, 24):
            poly = QPolygonF([QPointF(x, top), QPointF(x + 12, top), QPointF(x + 6, top + 6), QPointF(x - 6, top + 6)])
            p.setPen(Qt.NoPen)
            p.setBrush(RED)
            p.drawPolygon(poly)
            p.drawPolygon(poly.translated(0, h - 6))
        if k >= 1:
            on = int(fx.t * 6) % 2 == 0
            self.text(p, W // 2, y - 12, text, 22, GOLD if on else CREAM, 0)

    def gold_banner(self, p, fx):
        """최고 기록 띠: 금색 띠가 펼쳐졌다 접힘 (보스 띠보다 아래)"""
        if not fx.gold:
            return
        text, left, total = fx.gold
        k = min(1.0, (total - left) / 0.15, left / 0.3)
        if k <= 0:
            return
        y, h = 214, int(40 * k)
        top = y - h // 2
        p.fillRect(0, top - 2, W, h + 4, INK)
        p.fillRect(0, top, W, h, QColor(255, 210, 62, 230))
        p.fillRect(0, top, W, max(1, h // 5), QColor(255, 246, 200, 230))
        if k >= 1:
            self.text(p, W // 2, y - 11, text, 22, CREAM, 0)

    # ── 레벨업 카드 ───────────────────────────────────────
    def draw_cards(self, p, w, t, hover=-1):
        """카드 3장이 아래에서 튀어 올라 펼쳐짐. t: 카드가 뜬 뒤 흐른 초, hover: 고르려는 카드 (-1 없음)"""
        if not self.art.ready:
            return
        p.fillRect(0, 0, W, H, QColor(20, 16, 40, int(170 * min(1.0, t / 0.2))))
        if t < 0.5:
            self.glow(p, "gold", W / 2, 70, 260 * (0.5 + t), 1 - t * 2)
        level = w.pending[0] if w.pending else w.level
        k = back_out(t / 0.25)
        self.text(p, W // 2, 30 - int((1 - k) * 30), T.LEVEL_UP, 33, GOLD, 0)
        self.text(p, W // 2, 72, T.level_text(level), 14, CREAM, 0)
        offers = w.offers
        for i, item in enumerate(offers):
            k = back_out((t - 0.08 - i * 0.07) / 0.32)
            r = card_rect(i, len(offers)).translated(0, int((1 - k) * 300))
            on = i == hover
            if on:
                r.translate(0, -6)
                self.glow(p, "gold", r.center().x(), r.center().y(), 220, 0.5 + 0.2 * math.sin(t * 8))
            have = w.owned.get(item, 0)
            kind = ITEMS.get(item, {}).get("kind", "food")
            edge = GOLD if on else QColor("#e8a040") if kind == "weapon" else QColor("#58b0e0") if kind == "passive" else QColor("#d8d0c0")
            self.panel(p, r, edge, QColor(56, 48, 96, 245) if on else PANEL)
            cx = r.center().x()
            self.text(p, r.x() + 8, r.y() + 6, str(i + 1), 11, GOLD if on else GREY)
            if have == 0 and kind != "food":
                self.text(p, r.right() - 8, r.y() + 6, T.NEW_TAG, 11, GOLD, 1)
            if 0 < t - 0.08 - i * 0.07 < 0.5:       # 막 올라온 카드의 반짝임
                self.glow(p, "white", cx, r.y() + 50, 120, 1 - (t - 0.08 - i * 0.07) * 2)
            self.icon(p, item, QRect(cx - 32, r.y() + 18, 64, 64))
            title, desc = T.card_text(item, have)
            self.text(p, cx, r.y() + 88, title, 14 if self.fm[14].horizontalAdvance(title) < CARD_W - 8 else 11, CREAM, 0)
            for j, line in enumerate(wrap(desc, self.fm[11], CARD_W - 14)[:3]):
                self.text(p, cx, r.y() + 110 + j * 15, line, 11, GREY, 0)
            if kind != "food":
                for j in range(B.ITEM_MAX):
                    q = QRect(cx - B.ITEM_MAX * 7 + j * 14 + 1, r.bottom() - 14, 10, 6)
                    p.fillRect(q.adjusted(-1, -1, 1, 1), INK)
                    new = j == have and int(t * 3) % 2 == 0
                    p.fillRect(q, GOLD if j < have or new else QColor(70, 64, 104))
        if t > B.CARD_LOCK:
            self.text(p, W // 2, CARD_Y + CARD_H + 18, T.PICK_HINT, 11, GREY, 0)

    # ── 보물상자 ─────────────────────────────────────────
    def draw_chest(self, p, w, t):
        """보물상자 연출. t: 상자를 주운 뒤 흐른 초. 연출이 끝났으면 True ([계속]을 기다림)"""
        if not self.art.ready:
            return False
        items, big = list(w.chest_items) or [B.FOOD_ID], w.chest_big
        n = len(items)
        done = chest_done(n)
        p.setOpacity(1)
        p.setCompositionMode(Over)
        p.fillRect(0, 0, W, H, QColor(18, 12, 36, int(205 * min(1.0, t / 0.25))))
        cx, cy = W // 2, 300
        size = 144 if big else 96
        self.text(p, W // 2, 22, T.BIG_CHEST_TITLE if big else T.CHEST_TITLE, 22, GOLD, 0)
        self.rays(p, cx, cy - size * 0.3, t, size)
        self.coins(p, cx, cy - size * 0.25, t, big)
        self.chest_box(p, cx, cy, t, big, size)
        stops = [CHEST_STOP + i * CHEST_GAP for i in range(n)]
        if n == 5 and t >= stops[-1]:
            self.rainbow(p, t - stops[-1], n)
        if t >= CHEST_SPIN:
            self.slots(p, items, stops, t, w)
        if t >= done:
            if int(t * 2.5) % 2 == 0 or t < done + 0.3:
                self.text(p, W // 2, H - 24, T.CONTINUE, 14, CREAM, 0)
        return t >= done

    def rays(self, p, x, y, t, size):
        """1단계: 뚜껑 틈으로 새는 가는 빛줄기, 열린 뒤: 뒤에서 도는 큰 빛살"""
        p.save()
        p.setCompositionMode(Plus)
        p.setPen(Qt.NoPen)
        if t < CHEST_RUMBLE:
            k = t / CHEST_RUMBLE
            for i in range(7):
                a = -math.pi / 2 + (i - 3) * 0.28 + math.sin(t * 9 + i) * 0.05
                L = size * (0.4 + 0.9 * k) * (0.6 + 0.4 * noise(i, int(t * 12)))
                wdt = 0.035
                poly = QPolygonF([QPointF(x, y), QPointF(x + math.cos(a - wdt) * L, y + math.sin(a - wdt) * L),
                                  QPointF(x + math.cos(a + wdt) * L, y + math.sin(a + wdt) * L)])
                p.setBrush(QColor(255, 236, 130, int(235 * k)))
                p.drawPolygon(poly)
        else:
            k = min(1.0, (t - CHEST_RUMBLE) / 0.3)
            spin = t * 0.6
            L = 360
            for i in range(14):
                a = spin + i * math.tau / 14
                poly = QPolygonF([QPointF(x, y), QPointF(x + math.cos(a - 0.09) * L, y + math.sin(a - 0.09) * L),
                                  QPointF(x + math.cos(a + 0.09) * L, y + math.sin(a + 0.09) * L)])
                p.setBrush(QColor(255, 220, 120, int(55 * k)))
                p.drawPolygon(poly)
            g = self.art.glows.get("gold")
            if g is not None:
                s = size * (2.2 + 0.2 * math.sin(t * 5))
                p.drawPixmap(QRectF(x - s / 2, y - s / 2, s, s), g, QRectF(g.rect()))
        p.restore()

    def chest_box(self, p, x, y, t, big, size):
        """상자: 들썩임 -> 뚜껑이 열리며 하얗게 번쩍"""
        art = self.art
        opened = t >= CHEST_RUMBLE
        pm = art.chests.get((big, int(opened), 3))
        if pm is None:
            return
        dx = dy = 0.0
        if not opened:
            k = t / CHEST_RUMBLE
            dx = math.sin(t * 55) * 3 * k
            dy = -abs(math.sin(t * 18)) * 6 * k
        elif t < CHEST_RUMBLE + 0.25:
            dy = -math.sin((t - CHEST_RUMBLE) / 0.25 * math.pi) * 10
        sh = art.shadow(SHADOWS_MAX)
        if sh is not None:
            p.drawPixmap(QRectF(x - size * 0.5, y + size * 0.36, size, size * 0.3), sh, QRectF(sh.rect()))
        p.drawPixmap(int(x - pm.width() / 2 + dx), int(y - pm.height() / 2 + dy), pm)
        if opened and t < CHEST_RUMBLE + 0.35:
            white = art.chests.get((big, 1, "white"))
            if white is not None:
                p.setOpacity(1 - (t - CHEST_RUMBLE) / 0.35)
                p.drawPixmap(int(x - white.width() / 2 + dx), int(y - white.height() / 2 + dy), white)
                p.setOpacity(1)
            self.glow(p, "white", x, y - size * 0.3, size * 3, 1 - (t - CHEST_RUMBLE) / 0.35)

    def coins(self, p, x, y, t, big):
        """2단계: 열린 상자에서 코인·빛 조각이 분수처럼"""
        if t < CHEST_RUMBLE:
            return
        n = COINS if big else COINS // 2
        for i in range(n):
            birth = CHEST_RUMBLE + 0.02 + i * (0.9 / n)
            age = t - birth
            if not 0 < age < 1.5:
                continue
            vx = (noise(i, 1) - 0.5) * 420
            vy = -(330 + noise(i, 2) * 260)
            px, py = x + vx * age, y + vy * age + 0.5 * 760 * age * age
            if py > H + 10:
                continue
            fade = min(1.0, (1.5 - age) / 0.4)
            if i % 3 == 2:                          # 빛 조각
                c = QColor(RAINBOW[i % len(RAINBOW)]) if big else QColor("#fff4c0")
                c.setAlphaF(fade)
                s = 2 + int(2 * abs(math.sin(age * 14 + i)))
                p.fillRect(int(px - s), int(py), 2 * s + 1, 1, c)
                p.fillRect(int(px), int(py - s), 1, 2 * s + 1, c)
                continue
            wdt = max(1, int(7 * abs(math.cos(age * 11 + i))))      # 도는 코인
            p.setOpacity(fade)
            p.fillRect(int(px - wdt / 2) - 1, int(py) - 1, wdt + 2, 9, INK)
            p.fillRect(int(px - wdt / 2), int(py), wdt, 7, GOLD)
            p.fillRect(int(px - wdt / 2), int(py), max(1, wdt // 3), 7, QColor("#fff0a0"))
            p.setOpacity(1)

    def slots(self, p, items, stops, t, w):
        """3·4단계: 칸이 슬롯머신처럼 돌다가 왼쪽부터 멈춤. 멈추면 튀며 빛나고 이름이 뜸"""
        n = len(items)
        reel = CHOICES + (B.FOOD_ID,)
        owned = dict(w.owned)
        come = back_out((t - CHEST_SPIN) / 0.3)
        for i, item in enumerate(items):
            r = slot_rect(i, n).translated(0, int((1 - come) * -140))
            stop = stops[i]
            since = t - stop
            pop = 0.0
            if 0 <= since < 0.3:
                pop = math.sin(since / 0.3 * math.pi) * 8
            r = r.adjusted(-int(pop / 2), -int(pop), int(pop / 2), 0)
            stopped = since >= 0
            self.panel(p, r, GOLD if stopped else QColor(120, 110, 170), QColor(30, 26, 56, 250))
            inner = r.adjusted(4, 4, -4, -4)
            p.save()
            p.setClipRect(inner)
            if not stopped:
                speed = 9.0 if since < -0.35 else 9.0 * max(0.25, -since / 0.35)
                pos = (t - CHEST_SPIN) * speed * 3 + i * 1.7
                k, frac = int(pos), pos - int(pos)
                for j in (0, 1):
                    item_j = reel[(k + j + i * 3) % len(reel)]
                    y = inner.y() + int((j - frac) * inner.height())
                    self.icon(p, item_j, QRect(inner.x(), y, inner.width(), inner.height()), 0.75)
                p.fillRect(inner, QColor(255, 255, 255, 30))
                for s in range(3):                  # 흐린 줄 (돌고 있음)
                    yy = inner.y() + int((noise(s, int(t * 30)) * inner.height()))
                    p.fillRect(inner.x(), yy, inner.width(), 1, QColor(255, 255, 255, 70))
            else:
                bounce = int(math.sin(min(since, 0.25) / 0.25 * math.pi) * -6) if since < 0.25 else 0
                self.icon(p, item, inner.translated(0, bounce))
            p.restore()
            if stopped:
                if since < 0.35:
                    p.fillRect(inner, QColor(255, 255, 255, int(220 * (1 - since / 0.35))))
                    self.glow(p, "gold", r.center().x(), r.center().y(), 150 + 120 * since, 1 - since / 0.35)
                    for s in range(10):             # 멈출 때 튀는 별
                        a = s * math.tau / 10 + i
                        d = 20 + since * 160
                        sx, sy = r.center().x() + math.cos(a) * d, r.center().y() + math.sin(a) * d
                        c = QColor(RAINBOW[s % 6] if n == 5 else "#fff0a0")
                        c.setAlphaF(max(0.0, 1 - since / 0.35))
                        p.fillRect(int(sx - 2), int(sy), 5, 1, c)
                        p.fillRect(int(sx), int(sy - 2), 1, 5, c)
                if since >= 0.1:                    # 4단계: 받은 이름
                    k = min(1.0, (since - 0.1) / 0.15)
                    lv = owned.get(item, 0) + 1 if item != B.FOOD_ID else 0
                    if item != B.FOOD_ID:
                        owned[item] = lv
                    name = ITEMS.get(item, {}).get("name", item)
                    tag = (f"+{B.FOOD_HEAL}" if item == B.FOOD_ID else T.NEW_TAG if lv <= 1 else T.level_text(min(lv, B.ITEM_MAX)))
                    p.setOpacity(k)
                    size = 11
                    self.text(p, r.center().x(), r.bottom() + 8, name, size, CREAM, 0)
                    self.text(p, r.center().x(), r.bottom() + 22, tag, size, GOLD if lv <= 1 else SKY, 0)
                    p.setOpacity(1)
            elif item != B.FOOD_ID:
                owned[item] = owned.get(item, 0) + 1

    def rainbow(self, p, since, n):
        """5칸 상자: 마지막에 무지개 빛"""
        k = min(1.0, since / 0.3)
        first, last = slot_rect(0, n), slot_rect(n - 1, n)
        r = QRectF(first.left() - 10, first.top() - 10, last.right() - first.left() + 20, first.height() + 20)
        g = QConicalGradient(r.center(), since * 240)
        for j, c in enumerate(RAINBOW + RAINBOW[:1]):
            q = QColor(c)
            q.setAlphaF(0.9 * k)
            g.setColorAt(j / len(RAINBOW), q)
        p.setPen(QPen(g, 4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 8, 8)
        p.setCompositionMode(Plus)
        band = QLinearGradient(0, r.top() - 30, 0, r.bottom() + 30)
        for j, c in enumerate(RAINBOW):
            q = QColor(c)
            q.setAlpha(int(40 * k * (0.6 + 0.4 * math.sin(since * 6 + j))))
            band.setColorAt(j / (len(RAINBOW) - 1), q)
        p.fillRect(QRectF(0, r.top() - 30, W, r.height() + 60), band)
        p.setCompositionMode(Over)
        for i in range(30):                         # 무지개 색종이
            age = since - i * 0.03
            if age <= 0:
                continue
            x = (noise(i, 5) * W + math.sin(age * 3 + i) * 12)
            y = -10 + age * (80 + noise(i, 6) * 90)
            if y > H:
                continue
            p.fillRect(int(x), int(y), 3, 5 if int(age * 8 + i) % 2 else 2, QColor(RAINBOW[i % 6]))

    # ── 소개 ──────────────────────────────────────────────
    def pet_still(self, aid):
        """소개 화면의 동물 그림 (첫 장, 높이 48). 소개 화면에서만 읽고 기억함"""
        if aid not in self._stills:
            pm = None
            try:
                from ssalmeok.ui.main.animals import AnimalAssets
                assets = getattr(self, "_assets", None) or AnimalAssets()
                self._assets = assets
                frames = assets.frames(aid, "idle", False) or assets.frames(aid, "walk", False)
                if frames:
                    pm = frames[0].scaledToHeight(48, Qt.FastTransformation)
            except Exception:
                pm = None
            self._stills[aid] = pm
        return self._stills[aid]

    def draw_intro(self, p, field, pets, pick, left=0.0, t=0.0):
        """오늘의 들판 소개와 캐릭터 고르기. pets: 고를 수 있는 동물 id, pick: 고른 번호, left: 아직 읽지 않은 그림 비율"""
        from ssalmeok.core.animals import ANIMAL_BY_ID
        info = T.intro(field)
        p.setOpacity(1)
        p.setCompositionMode(Over)
        g = QLinearGradient(0, 0, 0, H)
        g.setColorAt(0, QColor("#8fd0ff"))
        g.setColorAt(0.55, QColor("#d8f0c0"))
        g.setColorAt(1, QColor("#7ab850"))
        p.fillRect(0, 0, W, H, g)
        self.glow(p, "gold", W - 70, 50, 150, 0.8)
        p.setBrush(QColor("#fff0a0"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(W - 70, 50), 20, 20)
        self.text(p, W // 2, 14, info["title"], 22, GOLD, 0)
        self.text(p, W // 2, 44, info["map"], 14, CREAM, 0)
        box = QRect(40, 66, W - 80, 120)
        self.panel(p, box, GOLD)
        self.text(p, box.x() + 12, box.y() + 10, info["rule"], 22, CREAM)
        self.text(p, box.right() - 12, box.y() + 14, info["mult"], 14, GOLD, 1)
        self.text(p, box.x() + 12, box.y() + 40, info["desc"], 11, GREY)
        col = box.x() + 12 + max(self.fm[11].horizontalAdvance(info[k]) for k in ("mid_when", "boss_when")) + 10
        self.text(p, box.x() + 12, box.y() + 62, info["mid_when"], 11, GREY)
        self.text(p, col, box.y() + 62, f"{T.MID_LABEL}  {info['mid_boss']}", 11, CREAM)
        self.text(p, box.x() + 12, box.y() + 82, info["boss_when"], 11, GREY)
        self.text(p, col, box.y() + 80, f"{T.BOSS_LABEL}  {info['boss']}", 14, RED)
        self.text(p, box.x() + 12, box.y() + 100, T.ENDLESS_LINE, 11, GOLD)
        x = box.right() - 52                                    # 시작 무기: 오른쪽 아래 빈자리에 그림과 이름
        pm = self.art.cards.get(field.start)
        self.text(p, x, box.y() + 54, T.START_LABEL, 11, GREY, 0)
        if pm is not None:
            p.drawPixmap(QRectF(x - 16, box.y() + 67, 32, 32), pm, QRectF(pm.rect()))
        self.text(p, x, box.y() + 101, info["start"], 11, CREAM, 0)
        self.text(p, W // 2, 190, T.PET_TITLE, 11, CREAM, 0)
        n = len(pets)
        pick = min(max(pick, 0), n - 1) if n else 0
        for j in pet_span(n, pick):
            r = pet_rect(j, pick)
            on = j == pick
            self.panel(p, r, GOLD if on else QColor(110, 100, 150), QColor(50, 44, 84, 230) if on else QColor(40, 34, 70, 170))
            pm = self.pet_still(pets[j])
            if pm is not None:
                bob = int(abs(math.sin(t * 6)) * 3) if on else 0
                p.drawPixmap(r.center().x() - pm.width() // 2, r.bottom() - 4 - pm.height() - bob, pm)
            else:
                p.setBrush(QColor("#ffd8a0"))
                p.drawEllipse(QPointF(r.center().x(), r.center().y()), 14, 12)
        if n:
            name = ANIMAL_BY_ID.get(pets[pick], {}).get("name", pets[pick])
            self.text(p, W // 2, 271, name, 11, GOLD, 0)
            if n > 1:
                self.text(p, W // 2, 287, T.PET_HINT, 11, GREY, 0)
        y = 306
        for i, (key, what) in enumerate(T.CONTROLS):
            col, row = i % 2, i // 2
            x = 40 + col * 210
            kw = self.fm[11].horizontalAdvance(key) + 10
            p.fillRect(x, y + row * 22, kw, 18, INK)
            p.fillRect(x + 1, y + row * 22 + 1, kw - 2, 15, QColor(76, 70, 110))
            self.text(p, x + 5, y + row * 22 + 2, key, 11, CREAM, outline=False)
            self.text(p, x + kw + 6, y + row * 22 + 2, what, 11, CREAM)
        if left > 0:
            self.text(p, W // 2, 352, T.LOADING, 11, CREAM, 0)
            self.bar(p, W // 2 - 90, 372, 180, 6, 1 - left, GOLD)
        elif t % 1.2 < 0.85:
            self.text(p, W // 2, 356, T.START_HINT, 22, CREAM, 0)

    # ── 끝 ────────────────────────────────────────────────
    def draw_dusk(self, p, t):
        """해 질 녘: 하늘이 노을빛으로 물들고 '해가 졌어요'. t: 30분이 된 뒤 흐른 초"""
        k = min(1.0, t / 1.6)
        g = QLinearGradient(0, 0, 0, H)
        g.setColorAt(0, QColor(255, 120, 60, int(170 * k)))
        g.setColorAt(0.45, QColor(255, 170, 90, int(110 * k)))
        g.setColorAt(1, QColor(110, 50, 120, int(140 * k)))
        p.fillRect(0, 0, W, H, g)
        sun_x, sun_y = W - 90, 18 + 46 * k                  # 화면 위쪽에서 지는 해
        self.glow(p, "orange", sun_x, sun_y, 260, 0.9 * k)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 196, 110, int(230 * k)))
        p.drawEllipse(QPointF(sun_x, sun_y), 26, 26)
        if t > 0.8:
            s = back_out((t - 0.8) / 0.4)
            self.text(p, W // 2, int(110 - (1 - s) * 30), T.DUSK_TEXT, 33, GOLD, 0)
        if t > 1.4:
            self.text(p, W // 2, 158, T.DUSK_SUB, 14, CREAM, 0)

    def draw_over(self, p, t, w=None, new_best=False):
        """쓰러짐: 붉게 물들고 '쓰러졌어요', 버틴 시간·한계 단계, 이번 주 최고를 넘었으면 '최고 기록!'"""
        p.fillRect(0, 0, W, H, QColor(70, 0, 10, int(170 * min(1.0, t / 1.0))))
        if t > 0.4:
            self.text(p, W // 2, H // 2 - 40, T.OVER_TEXT, 33, CREAM, 0)
        if t > 0.8 and w is not None:
            self.text(p, W // 2, H // 2 + 4, T.over_line(w.alive, w.stage), 14, CREAM, 0)
        if t > 1.1 and new_best:
            s = back_out(min(1.0, (t - 1.1) / 0.3))
            self.text(p, W // 2, int(H // 2 + 30 + (1 - s) * 10), T.NEW_BEST, 22, GOLD, 0)


SHADOWS_MAX = 96
