"""단어 소나기의 하늘·구름·논·물결·번개·단어 상자·이펙트·서리를 코드로 굽는다 (이미지 생성 없음).

이어 붙는 무늬(구름 좌우, 논물 두 장)와 장마다 맞아야 하는 이펙트는 생성 그림으로 맞추기 어려워 계산으로 그립니다.
모든 색은 palette.py 의 팔레트만 쓰고, 난수 씨앗을 고정해 다시 돌리면 같은 그림이 나옵니다.

    uv run --no-project --with pillow --with numpy python -I scripts/art/word_rain/scenery.py
    uv run --no-project --with pillow --with numpy python -I scripts/art/word_rain/scenery.py --check
"""

from __future__ import annotations

import argparse
import importlib.util
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def shared():
    """공통 팔레트와 도우미 (palette.py)."""
    spec = importlib.util.spec_from_file_location("word_rain_palette", Path(__file__).with_name("palette.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


P = shared()
C = P.hexrgb
W = 480

# ── 날씨 (0 이슬비, 1 비, 2 천둥) ───────────────────────────
SKY_BANDS = (
    ("7a8eac", "97aac4", "b6c6da", "d4e0ec"),
    ("3a4760", "4c5c78", "607392", "7a8eac"),
    ("2b2840", "3d3858", "524b70", "6a628a"),
)
# 구름: (그늘, 바탕, 밝은 면, 맨 위 빛)
CLOUD_TONES = (
    ("949db4", "b4bccf", "d3d9e6", "eef1f7"),
    ("464d63", "5c6479", "77809a", "949db4"),
    ("262b3d", "343a50", "3d3858", "524b70"),
)


def rgba(img_arr):
    return Image.fromarray(img_arr.astype(np.uint8), "RGBA")


def sky() -> Image.Image:
    """하늘 480×220 세 장(가로). 위가 어둡고 지평선 쪽이 밝은 띠, 띠 경계는 계단처럼 출렁임."""
    h = 220
    out = Image.new("RGBA", (W * 3, h))
    for k, bands in enumerate(SKY_BANDS):
        rng = random.Random(f"wr-sky-{k}")
        cols = [C(c) for c in bands]
        edges = [55, 110, 165]           # 띠 경계 (출렁임 전)
        phase = [rng.random() * math.tau for _ in edges]
        arr = np.zeros((h, W, 4), np.uint8)
        for x in range(W):
            cut = [e + round(4 * math.sin(x / 37 + ph) + 2 * math.sin(x / 11 + 2 * ph)) for e, ph in zip(edges, phase)]
            for y in range(h):
                band = sum(y >= c for c in cut)
                arr[y, x] = (*cols[band], 255)
        out.paste(rgba(arr), (k * W, 0))
    return out


def cloud_mask(w, h, seed, clumps):
    """좌우로 이어지는 구름 덩어리 마스크. 덩어리마다 둥근 봉우리 여러 개를 합침(가로 거리는 감아서 셈).
    clumps: [(가운데 x 비율, 너비, 높이)]. 값은 0~1 (클수록 덩어리 안쪽)."""
    rng = random.Random(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    field = np.zeros((h, w))
    for fx, cw, ch in clumps:
        cx0 = fx * w
        base = h - 18 - rng.uniform(0, 14)
        for i in range(max(3, int(cw / 18))):
            t = i / max(1, int(cw / 18) - 1)
            cx = cx0 - cw / 2 + t * cw + rng.uniform(-6, 6)
            bump = math.sin(math.pi * t)                   # 가운데가 높은 봉우리
            r = rng.uniform(0.5, 0.75) * ch * (0.55 + 0.6 * bump)
            cy = base - r * 0.5 - bump * ch * 0.25
            dx = np.abs(xx - cx)
            dx = np.minimum(dx, w - dx)
            dy = (yy - cy) * 1.25
            field = np.maximum(field, 1 - np.sqrt(dx ** 2 + dy ** 2) / r)
        dx = np.abs(xx - cx0)
        dx = np.minimum(dx, w - dx)
        flat = (dx < cw / 2) & (yy > base - 8) & (yy < base)  # 납작한 밑면
        field = np.where(flat, np.maximum(field, 0.2), field)
    return field


def clouds() -> Image.Image:
    """구름 960×120 세 줄(날씨마다, 세로로 쌓음 960×360). 좌우로 이어지고 바탕은 투명. 아래쪽이 그늘."""
    w, h = 960, 120
    out = Image.new("RGBA", (w, h * 3), (0, 0, 0, 0))
    base = cloud_mask(w, h, "wr-clouds", [(0.08, 150, 70), (0.27, 90, 46), (0.45, 210, 84), (0.66, 70, 34),
                                          (0.80, 160, 64), (0.95, 60, 30)])
    for k, tones in enumerate(CLOUD_TONES):
        shadow, body, light, top = (C(t) for t in tones)
        arr = np.zeros((h, w, 4), np.uint8)
        solid = base > 0
        # 위에서 내려온 빛: 같은 마스크를 아래로 밀어 겹치지 않는 윗부분이 밝음
        up = np.zeros_like(base)
        up[4:] = base[:-4]
        up2 = np.zeros_like(base)
        up2[9:] = base[:-9]
        down = np.zeros_like(base)
        down[:-6] = base[6:]
        arr[solid] = (*body, 255)
        arr[solid & (down <= 0)] = (*shadow, 255)          # 아래 끝 그늘
        arr[solid & (up <= 0.05)] = (*light, 255)
        arr[solid & (up2 <= 0.0) & (base > 0.35)] = (*top, 255)
        out.paste(rgba(arr), (0, k * h))
    return out


def paddy() -> Image.Image:
    """논 480×30 두 장(세로로 쌓음 480×60). 위 물가 반짝임, 논물, 아래 흙둑과 풀. 두 장은 물결 반짝임만 다름."""
    h = 30
    out = Image.new("RGBA", (W, h * 2))
    rng = random.Random("wr-paddy")
    tufts = [(rng.randrange(W), rng.choice((2, 3, 4))) for _ in range(46)]
    stones = [(rng.randrange(W), rng.randrange(24, 29)) for _ in range(18)]
    for k in range(2):
        img = Image.new("RGBA", (W, h), C("2a4f55") + (255,))
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, W, 1), fill=C("85bdb4"))         # 물가 윗선
        d.rectangle((0, 2, W, 3), fill=C("4a8282"))
        d.rectangle((0, 4, W, 9), fill=C("37676b"))
        wr = random.Random(f"wr-paddy-shine-{k}")
        for _ in range(34):                                  # 물결 반짝임 (장마다 다른 자리)
            x, y = wr.randrange(W), wr.randrange(4, 19)
            ln = wr.randrange(3, 9)
            d.line((x, y, x + ln, y), fill=C("63a09b" if y > 9 else "85bdb4"))
        d.rectangle((0, 20, W, 21), fill=C("43322a"))       # 흙둑
        d.rectangle((0, 22, W, h), fill=C("5b4434"))
        for x, y in stones:
            d.rectangle((x, y, x + 2, y + 1), fill=C("765a41"))
            d.point((x, y), fill=C("93734f"))
        for x, n in tufts:                                   # 둑 위 풀
            for i in range(n):
                d.line((x + i * 2, 22, x + i * 2 + (i % 2), 18 - (i % 3)), fill=C("4f8744" if i % 2 else "67a24f"))
        out.paste(img, (0, k * h))
    return out


def ripple() -> Image.Image:
    """빗방울 물결 16×8 다섯 장: 작은 점 → 퍼지는 둥근 고리 → 흐려짐."""
    out = Image.new("RGBA", (16 * 5, 8), (0, 0, 0, 0))
    sizes = ((1, 0), (3, 1), (5, 2), (7, 3), (7, 3))
    cols = ("d6f0e8", "aedbd0", "85bdb4", "63a09b", "4a8282")
    for i, ((rx, ry), col) in enumerate(zip(sizes, cols)):
        d = ImageDraw.Draw(out)
        cx, cy = i * 16 + 8, 4
        if rx <= 1:
            d.rectangle((cx - 1, cy, cx, cy), fill=C(col))
            d.point((cx, cy - 2), fill=C("eef1f7"))
            continue
        d.ellipse((cx - rx, cy - ry, cx + rx - 1, cy + ry), outline=C(col))
        if i == 4:                                           # 끝 장은 끊긴 고리
            d.rectangle((cx - 2, cy - ry, cx + 1, cy - ry), fill=(0, 0, 0, 0))
            d.rectangle((cx - 2, cy + ry, cx + 1, cy + ry), fill=(0, 0, 0, 0))
    return out


def bolt() -> Image.Image:
    """번개 64×200 세 장: 밝은 줄기·가지 → 가지 사라짐 → 흐린 잔상."""
    w, h = 64, 200
    out = Image.new("RGBA", (w * 3, h), (0, 0, 0, 0))
    rng = random.Random("wr-bolt")
    pts = [(32, 0)]
    while pts[-1][1] < h - 6:
        x, y = pts[-1]
        pts.append((max(8, min(w - 8, x + rng.randint(-9, 9))), y + rng.randint(10, 22)))
    branches = []
    for i in (2, 4, 6):
        if i < len(pts):
            bx, by = pts[i]
            sign = rng.choice((-1, 1))
            branches.append([(bx, by), (bx + sign * rng.randint(8, 14), by + 14), (bx + sign * rng.randint(14, 22), by + 30)])
    looks = (("a9d6f2", "ffffff", True), ("80b6e0", "d4eefc", False), (None, "80b6e0", False))
    for k, (glow, core, with_branches) in enumerate(looks):
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        lines = [pts] + (branches if with_branches else [])
        if glow:
            for line in lines:
                d.line(line, fill=C(glow), width=5)
        for line in lines:
            d.line(line, fill=C(core), width=2 if line is pts else 1)
        out.paste(img, (k * w, 0))
    return out


# ── 단어 상자 (9칸 조각) ───────────────────────────────────
BUBBLE_LOOKS = {      # 바탕, 아래 그늘, 안쪽 테, 빛
    "normal": ("d6f0e8", "aedbd0", "4a8282", "ffffff"),
    "gold": ("fbef9f", "f4dc6e", "a07a2c", "fff7c8"),
    "ice": ("d4eefc", "a9d6f2", "3c6fa0", "ffffff"),
}


def bubble_one(look) -> Image.Image:
    """24×24 물방울 상자 하나. 모서리 8px 은 그대로, 가운데 줄·칸은 늘려 씀(UI 가 9칸으로 자름)."""
    fill, shade, rim, shine = (C(c) for c in look)
    s = 24
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=8, fill=P.OUTLINE)
    d.rounded_rectangle((1, 1, s - 2, s - 2), radius=7, fill=rim)
    d.rounded_rectangle((2, 2, s - 3, s - 3), radius=6, fill=fill)
    d.rectangle((6, s - 5, s - 7, s - 4), fill=shade)              # 아래 그늘 (가운데 칸에 걸쳐 늘어남)
    d.point([(4, s - 6), (s - 5, s - 6)], fill=shade)
    d.line((5, 3, 9, 3), fill=shine)                               # 왼쪽 위 빛 (모서리 안)
    d.point([(4, 4), (3, 5), (3, 6)], fill=shine)
    return img


def bubbles() -> Image.Image:
    out = Image.new("RGBA", (72, 24), (0, 0, 0, 0))
    for i, k in enumerate(("normal", "gold", "ice")):
        out.paste(bubble_one(BUBBLE_LOOKS[k]), (i * 24, 0))
    return out


def tips() -> Image.Image:
    """상자 위 가운데 꼭지 12×8 세 장: 물방울 끝 / 황금 반짝 / 얼음 결정. 아래 끝이 상자 윗변에 닿음."""
    out = Image.new("RGBA", (36, 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    # 보통: 물방울 꼭지
    d.polygon([(5, 1), (7, 1), (9, 7), (3, 7)], fill=P.OUTLINE)
    d.polygon([(6, 2), (6, 2), (8, 7), (4, 7)], fill=C("4a8282"))
    d.line((6, 3, 6, 7), fill=C("d6f0e8"))
    d.line((5, 6, 7, 6), fill=C("d6f0e8"))
    # 황금: 네 갈래 별
    ox = 12
    for dx, dy in ((0, -3), (0, 3), (-3, 0), (3, 0)):
        d.line((ox + 6, 4, ox + 6 + dx, 4 + dy), fill=C("e2c050"))
    d.point((ox + 6, 4), fill=C("fff7c8"))
    d.point([(ox + 6, 0), (ox + 6, 7), (ox + 2, 4), (ox + 10, 4)], fill=C("a07a2c"))
    # 얼음: 여섯 갈래 결정
    ox = 24
    for a in range(6):
        ang = a * math.pi / 3
        d.line((ox + 6, 4, ox + 6 + round(3.4 * math.cos(ang)), 4 + round(3.4 * math.sin(ang))), fill=C("80b6e0"))
    d.point((ox + 6, 4), fill=C("ffffff"))
    return out


# ── 이펙트 ───────────────────────────────────────────────
def burst() -> Image.Image:
    """맞힘 48×48 여섯 장 × 세 줄(보통 물방울 / 황금 반짝 / 얼음 조각). 가운데에서 바깥으로 퍼지며 작아짐."""
    s, n = 48, 6
    out = Image.new("RGBA", (s * n, s * 3), (0, 0, 0, 0))
    for row, kind in enumerate(("normal", "gold", "ice")):
        rng = random.Random(f"wr-burst-{kind}")
        parts = [(i * math.tau / 10 + rng.uniform(-0.25, 0.25), rng.uniform(0.7, 1.0)) for i in range(10)]
        for f in range(n):
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            t = (f + 1) / n
            c = s / 2
            if f == 0:                                       # 처음 장: 터지는 고리
                ring = {"normal": "aedbd0", "gold": "fbef9f", "ice": "d4eefc"}[kind]
                d.ellipse((c - 9, c - 7, c + 8, c + 6), outline=C(ring), width=2)
            for ang, sp in parts:
                r = (9 if kind == "gold" else 4) + 18 * t * sp
                x, y = c + r * math.cos(ang), c + r * math.sin(ang) + 6 * t * t     # 조금씩 떨어짐
                size = max(0, round(3 * (1 - t) + 1))
                if kind == "normal":
                    col = ("ffffff", "d6f0e8", "aedbd0", "85bdb4", "63a09b", "4a8282")[f]
                    d.ellipse((x - size, y - size, x + size, y + size), fill=C(col))
                    if size >= 2:
                        d.point((x - size + 1, y - size + 1), fill=C("ffffff"))
                elif kind == "gold":
                    col = ("fff7c8", "fbef9f", "f4dc6e", "e2c050", "c49d3a", "a07a2c")[f]
                    if (parts.index((ang, sp)) % 2) and f > 1:
                        continue                              # 반은 일찍 사라짐
                    k = max(1, 4 - f // 2)
                    d.line((x - k, y, x + k, y), fill=C(col))
                    d.line((x, y - k, x, y + k), fill=C(col))
                    d.point((x, y), fill=C("ffffff") if f < 3 else C(col))
                else:
                    col = ("ffffff", "d4eefc", "a9d6f2", "80b6e0", "5a92c4", "3c6fa0")[f]
                    k = size + 1
                    pts = [(x + k * math.cos(ang), y + k * math.sin(ang)),
                           (x + k * 0.6 * math.cos(ang + 2.2), y + k * 0.6 * math.sin(ang + 2.2)),
                           (x + k * 0.6 * math.cos(ang - 2.2), y + k * 0.6 * math.sin(ang - 2.2))]
                    d.polygon(pts, fill=C(col))
            out.paste(img, (f * s, row * s))
    return out


def splash():
    """논에 닿음 48×48 여섯 장: 흙탕물 왕관이 솟았다 퍼지며 가라앉음. 아래 가운데가 닿은 자리."""
    s, n = 48, 6
    out = Image.new("RGBA", (s * n, s), (0, 0, 0, 0))
    rng = random.Random("wr-splash")
    drops = [((i - 3.5) / 3.5 + rng.uniform(-0.1, 0.1), rng.uniform(0.7, 1.0)) for i in range(8)]
    crown = ((10, 6), (14, 14), (18, 18), (21, 13), (23, 6), (24, 2))   # (반너비, 높이)
    for f in range(n):
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c, base = s // 2, s - 4
        hw, hh = crown[f]
        if hh > 3:                                           # 왕관: 바깥 흙탕, 안쪽 물빛
            pts = [(c - hw, base)]
            spikes = 5
            for i in range(spikes + 1):
                x = c - hw + 2 * hw * i / spikes
                pts.append((x, base - hh * (0.75 + 0.25 * (i % 2))))
                if i < spikes:
                    pts.append((x + hw / spikes, base - hh * 0.45))
            pts.append((c + hw, base))
            d.polygon(pts, fill=C("93734f"))
            inner = [(c + (x - c) * 0.62, base - (base - y) * 0.7) for x, y in pts]
            d.polygon(inner, fill=C("63a09b"))
            for x, y in pts[1:-1:2]:                         # 봉우리 끝 물방울 빛
                d.point((x, y), fill=C("d6f0e8"))
        for dx, sp in drops:                                 # 튀는 방울
            t = (f + 1) / n
            x = c + dx * (8 + 18 * t)
            y = base - sp * 34 * t + 44 * t * t
            if f > 0 and y < base - 1:
                r = 2 if f < 3 else 1
                d.ellipse((x - r, y - r, x + r, y + r), fill=C("b08f62" if (dx > 0) == (f % 2 == 0) else "85bdb4"))
        rw = hw + 3 + f
        d.ellipse((c - rw, base - 2, c + rw, base + 2), outline=C("85bdb4" if f < 4 else "4a8282"))
        out.paste(img, (f * s, 0))
    return out


def frost() -> Image.Image:
    """얼음 서리 480×370: 가장자리에서 안쪽으로 자란 결정, 가운데는 투명. 모서리일수록 두꺼움."""
    w, h = W, 370
    rng = np.random.default_rng(302)
    yy, xx = np.mgrid[0:h, 0:w]
    edge = np.minimum.reduce([xx, w - 1 - xx, yy, h - 1 - yy]).astype(float)
    corner = np.minimum(np.hypot(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)) / 120, 1)
    noise = np.zeros((h, w))
    for scale, amp in ((48, 1.0), (20, 0.5), (8, 0.3)):     # 잡음 (격자를 부드럽게 늘림)
        gh, gw = h // scale + 2, w // scale + 2
        g = Image.fromarray((rng.random((gh, gw)) * 255).astype(np.uint8))
        noise += amp * np.array(g.resize((gw * scale, gh * scale), Image.BICUBIC), float)[:h, :w] / 255
    noise /= 1.8
    depth = edge / (7 + 18 * (1 - corner)) - noise * 0.8
    arr = np.zeros((h, w, 4), np.uint8)
    layers = ((0.12, "ffffff"), (0.4, "d4eefc"), (0.75, "a9d6f2"), (0.9, "80b6e0"))
    painted = np.zeros((h, w), bool)
    for cut, col in layers:
        m = (depth < cut) & ~painted
        arr[m] = (*C(col), 255)
        painted |= m
    # 결정 가지: 가장자리에서 안쪽으로 짧은 선
    img = Image.fromarray(arr, "RGBA")
    d = ImageDraw.Draw(img)
    r = random.Random("wr-frost")
    for _ in range(70):
        side = r.randrange(4)
        t = r.random()
        x, y = [(t * w, 0), (t * w, h - 1), (0, t * h), (w - 1, t * h)][side]
        ang = [math.pi / 2, -math.pi / 2, 0, math.pi][side] + r.uniform(-0.7, 0.7)
        ln = r.uniform(10, 26)
        x2, y2 = x + ln * math.cos(ang), y + ln * math.sin(ang)
        d.line((x, y, x2, y2), fill=C("d4eefc"))
        for s in (0.45, 0.7):
            bx, by = x + ln * s * math.cos(ang), y + ln * s * math.sin(ang)
            for da in (0.8, -0.8):
                d.line((bx, by, bx + 6 * math.cos(ang + da), by + 6 * math.sin(ang + da)), fill=C("ffffff"))
    return img


# ── 굽기·검사 ────────────────────────────────────────────
ASSETS = {     # 이름: (만드는 함수, 크기, 불투명이어야 하는지)
    "sky": (sky, (1440, 220), True),
    "clouds": (clouds, (960, 360), False),
    "paddy": (paddy, (480, 60), True),
    "ripple": (ripple, (80, 8), False),
    "bolt": (bolt, (192, 200), False),
    "bubble": (bubbles, (72, 24), False),
    "bubble_tip": (tips, (36, 8), False),
    "burst": (burst, (288, 144), False),
    "splash": (splash, (288, 48), False),
    "frost": (frost, (480, 370), False),
}


def check(name, img) -> list[str]:
    _, size, opaque = ASSETS[name]
    out = P.problems(img, opaque=opaque)
    if img.size != size:
        out.append(f"크기 {img.size} != {size}")
    return out


def preview(images, path):
    """2배 최근접으로 늘린 모음 (확인용, .ai/)."""
    pad = 8
    rows = [im.resize((im.width * 2, im.height * 2), Image.NEAREST) for im in images.values()]
    wmax = max(r.width for r in rows)
    sheet = Image.new("RGBA", (min(wmax, 1600) + 2 * pad, sum(min(r.height, 800) + pad for r in rows) + pad), (60, 60, 60, 255))
    y = pad
    for r in rows:
        sheet.alpha_composite(r.crop((0, 0, min(r.width, 1600), min(r.height, 800))), (pad, y))
        y += min(r.height, 800) + pad
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="굽지 않고 지금 파일만 검사")
    args = ap.parse_args()
    images, bad = {}, 0
    for name, (make, _, _) in ASSETS.items():
        path = P.OUTPUT / f"{name}.png"
        if args.check:
            img = Image.open(path).convert("RGBA")
        else:
            img = P.quantize(make())
            P.OUTPUT.mkdir(parents=True, exist_ok=True)
            img.save(path, optimize=True)
        images[name] = img
        probs = check(name, img)
        bad += bool(probs)
        print(f"{'FAIL' if probs else 'PASS'} {name}.png {img.size[0]}x{img.size[1]} {path.stat().st_size:,}B {'; '.join(probs)}")
    preview(images, P.WORK / "scenery-preview.png")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
