"""밤의 농장 지키기 - 벽 10장, 바닥 5장, 하늘 5장, 폭발·총구 화염·불씨 시트를 굽습니다 (모두 코드로 그림).

높이 지도를 만들고 왼쪽 위 달빛을 비춘 뒤, 재질마다 정한 색 띠(어두움 -> 밝음)로 줄이고 디더링합니다.
그래서 다른 그림(적·무기)과 같은 도트 느낌이 나고 가로로 이어 붙여도 이음새가 없습니다.

사용법: uv run --no-project --with pillow --with numpy python -I scripts/art/night_farm/scenery.py [--preview .ai/scenery.png]"""
import argparse
import math
import pathlib

import numpy as np
from PIL import Image, ImageDraw

OUT = pathlib.Path(__file__).resolve().parents[3] / "resources" / "arcade" / "night_farm"
T = 128                                 # 벽 그림 한 변
FLOOR = 256                             # 바닥 그림 한 변 (맵 네 칸)
SKY_W, SKY_H = 2284, 260                # 한 바퀴 (480px 화면에서 시점이 도는 만큼 하늘도 도는 너비)
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 0.47


# ── 도구 ──────────────────────────────────────────────────
def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ramp(value, colors, dither=0.5):
    """0~1 값을 색 띠로. 이웃한 두 색 사이는 4x4 디더링"""
    pal = np.array([rgb(c) for c in colors], dtype=np.uint8)
    h, w = value.shape
    d = np.tile(BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w]
    i = np.clip(np.round(value * (len(pal) - 1) + d * dither), 0, len(pal) - 1).astype(int)
    return pal[i]


def noise(rng, h, w, cell, octaves=1):
    """사방으로 이어지는 값 노이즈 (0~1)"""
    out, amp, total = np.zeros((h, w)), 1.0, 0.0
    for _ in range(octaves):
        cell = max(2, cell)
        gh, gw = max(1, round(h / cell)), max(1, round(w / cell))
        g = rng.random((gh, gw))
        y, x = np.arange(h) / h * gh, np.arange(w) / w * gw
        y0, x0 = y.astype(int), x.astype(int)
        fy, fx = y - y0, x - x0
        fy, fx = (fy * fy * (3 - 2 * fy))[:, None], (fx * fx * (3 - 2 * fx))[None, :]
        a, b = g[y0 % gh][:, x0 % gw], g[y0 % gh][:, (x0 + 1) % gw]
        c, d = g[(y0 + 1) % gh][:, x0 % gw], g[(y0 + 1) % gh][:, (x0 + 1) % gw]
        out += amp * ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy)
        total += amp
        amp *= 0.5
        cell //= 2
    return out / total


def lit(height, strength=1.0):
    """높이 지도에 왼쪽 위 빛 (0~1, 평평하면 0.5)"""
    dx = np.roll(height, -1, 1) - np.roll(height, 1, 1)
    dy = np.roll(height, -1, 0) - np.roll(height, 1, 0)
    return np.clip(0.5 + strength * (dx * 0.8 + dy), 0, 1)


def blocks(rng, h, w, rows, widths, gap=2):
    """엇갈려 쌓은 돌·벽돌: (번호, 가장자리에서 안쪽으로의 거리)"""
    who, edge = np.zeros((h, w), int), np.zeros((h, w))
    n, y0 = 0, 0
    for r in range(rows):
        y1 = round(h * (r + 1) / rows)
        x = -rng.integers(0, widths[0]) if len(widths) > 1 else -(r % 2) * widths[0] // 2
        start, left = x, w
        while left > 0:
            bw = int(rng.choice(widths))
            if left - bw < min(widths):
                bw = left
            xs = (np.arange(start, start + bw)) % w
            n += 1
            inx = np.minimum(np.arange(bw), bw - 1 - np.arange(bw))
            iny = np.minimum(np.arange(y1 - y0), y1 - y0 - 1 - np.arange(y1 - y0))
            who[y0:y1, xs] = n
            edge[y0:y1, xs] = np.minimum(inx[None, :], iny[:, None])
            start += bw
            left -= bw
        y0 = y1
    return who, np.clip(edge - gap / 2, 0, 99)


def per(rng, who, lo, hi):
    """칸마다 다른 밝기"""
    return rng.uniform(lo, hi, who.max() + 1)[who]


def strands(rng, h, w, n, length, slope, width=1):
    """지푸라기·풀잎처럼 가는 줄을 겹쳐 놓은 높이 지도. slope = (가로, 세로) 방향 평균과 흔들림"""
    out = np.zeros((h, w))
    for i in range(n):
        x, y = rng.integers(0, w), rng.integers(0, h)
        a = slope[0] + rng.normal(0, slope[1])
        ln = int(rng.integers(length // 2, length + 1))
        v = 0.25 + 0.75 * rng.random() * (0.5 + 0.5 * i / n)
        t = np.arange(ln)
        px, py = np.round(x + math.cos(a) * t).astype(int) % w, np.round(y + math.sin(a) * t).astype(int) % h
        for k in range(width):
            out[(py + k) % h, px] = v * (1 - 0.35 * k / max(1, width))
    return out


def ground_shade(img, top=0.0, bottom=0.45, start=0.7):
    """벽 아래쪽을 어둡게 (땅에 닿은 느낌)"""
    h = img.shape[0]
    y = np.clip((np.arange(h) / h - start) / (1 - start), 0, 1)
    k = 1 - bottom * y - top * np.clip(1 - np.arange(h) / h * 6, 0, 1)
    return np.clip(img * k[:, None, None], 0, 255).astype(np.uint8)


def mix(a, b, mask):
    return np.where(mask[..., None], b, a)


# ── 벽 ────────────────────────────────────────────────────
HAY = ("#2c1a12", "#5a3517", "#8a5a1e", "#b88029", "#dba63c", "#f3cd68", "#ffe9a0")
STONE = ("#141a30", "#27304f", "#3c4870", "#54628f", "#7383ac", "#9aa9cb", "#c8d4ea")
WOOD = ("#1c1014", "#3a2019", "#5b3422", "#7d4b2d", "#a0683b", "#c38c52")
LEAF = ("#08160f", "#0f2a1a", "#1a4425", "#2a6230", "#418440", "#68a850", "#9fce6c")


def wall_hay(rng):
    h = strands(rng, T, T, 1500, 22, (0.0, 0.35), 2)
    v = 0.35 + 0.45 * h
    v += 0.25 * (lit(noise(rng, T, T, 24, 2), 3) - 0.5)
    for y in (0, 64):                                   # 묶음 사이의 골
        d = np.minimum(np.abs(np.arange(T) - y), T - np.abs(np.arange(T) - y))
        v -= np.clip(1 - d / 7, 0, 1)[:, None] * 0.75
    img = ramp(np.clip(v, 0, 1), HAY)
    rope = ("#3a1512", "#6d2a20", "#a5492f", "#d77f4c")
    for x in (34, 98):
        for k in range(5):
            s = 0.2 + 0.7 * ((np.arange(T) + k * 2) % 6 < 3) * (1 - k / 6)
            img[:, x + k] = ramp(s[:, None], rope)[:, 0]
        img[:, x + 5] = img[:, x + 5] // 2
    return ground_shade(img)


def wall_stone(rng, colors=STONE, moss=LEAF, snow=False):
    who, edge = blocks(rng, T, T, 5, (26, 34, 42), 3)
    bump = np.minimum(edge, 6) / 6
    h = np.sqrt(np.clip(bump, 0, 1)) + 0.16 * noise(rng, T, T, 10, 3)
    v = lit(h, 0.75) * 0.75 + per(rng, who, -0.08, 0.16) + 0.10 * (noise(rng, T, T, 5) - 0.5)
    v = np.where(edge <= 0, 0.02, np.clip(v, 0.1, 1))
    img = ramp(v, colors)
    m = noise(rng, T, T, 16, 3)
    if moss:
        y = 1 - np.arange(T)[:, None] / T
        on = (m + 0.28 * y ** 2 > 0.72) & (edge > 0)
        img = mix(img, ramp(np.clip(0.25 + lit(m, 5) * 0.6, 0, 1), moss), on)
    if snow:
        img = snow_caps(rng, img, who)
    return ground_shade(img)


SNOW = ("#31406e", "#5267a0", "#8199c9", "#b3c7e8", "#dceaf9", "#ffffff")


def snow_caps(rng, img, who):
    """돌·판자의 윗면에 쌓인 눈: 위 칸과 번호가 달라지는 곳 아래로 몇 줄"""
    img = img.copy()
    top = np.zeros((T, T), bool)
    top[1:] = who[1:] != who[:-1]
    top[0] = True
    depth = 2 + (noise(rng, 1, T, 9, 2)[0] * 9).astype(int)
    for y in range(T):
        xs = np.nonzero(top[y])[0]
        for x in xs:
            # 세로 이음새는 빼고 (옆 칸도 같이 바뀌는 곳만 윗면)
            if not (top[y, (x + 2) % T] or top[y, (x - 2) % T]):
                continue
            for k in range(depth[(x + y * 7) % T]):
                if y + k < T:
                    img[y + k, x] = ramp(np.array([[1 - k / 12]]), SNOW)[0, 0]
    return img


def planks(rng, n, colors, vertical=True, knots=10):
    """나무 판자 n 장"""
    u = np.arange(T)
    size = T / n
    who = (u / size).astype(int)
    inside = np.minimum(u % size, size - 1 - u % size)
    bend = noise(rng, T, T, 40, 2) * 10
    grain = np.sin((np.arange(T)[None, :] * 1.1 + bend * 2.2)) * 0.5 + noise(rng, T, T, 4) * 0.8
    grain = grain if vertical else grain.T
    base = per(rng, who, 0.35, 0.62)
    v = (base[None, :] if vertical else base[:, None]) + grain * 0.12
    e = inside[None, :] if vertical else inside[:, None]
    v = np.where(e < 1, 0.0, np.where(e < 2, v - 0.12, v))
    first = (u % size < 3)[None, :] if vertical else (u % size < 3)[:, None]
    v = np.where(first & (e >= 1), v + 0.2, v)
    v = np.broadcast_to(v, (T, T)).copy()
    ys, xs = np.mgrid[0:T, 0:T]
    for _ in range(knots):                              # 옹이
        x, y = rng.integers(6, T - 6, 2)
        d = np.hypot((xs - x) * (1.6 if vertical else 1), (ys - y) * (1 if vertical else 1.6))
        v = np.where(d < 4, 0.1 + d * 0.06, v)
    return ramp(np.clip(v, 0, 1), colors), np.broadcast_to(who[None, :] if vertical else who[:, None], (T, T))


def beam(img, y0, y1, colors, rng):
    """가로 들보"""
    h = y1 - y0
    v = np.linspace(0.85, 0.25, h)[:, None] + noise(rng, h, T, 12, 2) * 0.2 - 0.1
    v[0], v[-1] = 1, 0
    img[y0:y1] = ramp(np.clip(v, 0, 1), colors)
    if y1 < T - 3:
        img[y1:y1 + 3] = img[y1:y1 + 3] // 3
    return img


def wall_barn(rng):
    red = ("#22090f", "#4a121a", "#751f22", "#9c312b", "#c04c38", "#df7a56")
    img, _ = planks(rng, 8, red, knots=8)
    trim = ("#3b2a2a", "#7b6353", "#b99d7e", "#e6d2ad", "#fff3d6")
    d = Image.fromarray(img)
    p = ImageDraw.Draw(d)
    for a, b in (((4, 24), (124, 104)), ((124, 24), (4, 104))):       # X 자 덧댐
        p.line([a, b], fill=rgb("#2a0d12"), width=15)
        p.line([a, b], fill=rgb("#b99d7e"), width=10)
        p.line([(a[0], a[1] - 3), (b[0], b[1] - 3)], fill=rgb("#e6d2ad"), width=3)
    img = np.array(d)
    for y0, y1 in ((8, 22), (104, 118)):
        img = beam(img, y0, y1, trim, rng)
    for x, y in ((12, 14), (64, 14), (116, 14), (12, 110), (64, 110), (116, 110)):
        img[y:y + 3, x:x + 3] = rgb("#5a4638")
        img[y, x] = rgb("#fff3d6")
    return ground_shade(img)


def leaves(rng, n, r0, r1):
    """잎 뭉치: 작은 공을 뒤에서 앞으로 겹쳐 그린 밝기 지도 (0~1). 위가 밝고 아래가 어두움"""
    v = np.full((T, T), 0.06)
    ys, xs = np.mgrid[-r1 - 1:r1 + 2, -r1 - 1:r1 + 2]
    for i in range(n):
        x, y, r = rng.integers(0, T), rng.integers(0, T), rng.uniform(r0, r1)
        a = np.arctan2(ys, xs)
        on = np.hypot(xs, ys) < r * (0.82 + 0.18 * np.cos(a * 5 + rng.uniform(0, 6)))
        depth = 0.45 + 0.55 * i / n
        val = (0.50 - (xs * 0.45 + ys * 0.9) / r * 0.40) * depth
        yy, xx = (y + ys[on]) % T, (x + xs[on]) % T
        v[yy, xx] = val[on]
    return v


def wall_tree(rng):
    """사과나무: 위는 잎 덩어리, 아래는 줄기와 그늘"""
    big = noise(rng, T, T, 34, 2)
    v = leaves(rng, 620, 4, 9) + (big - 0.5) * 0.5
    img = ramp(np.clip(v, 0, 1), LEAF, 0.35)
    edge_y = 78 + (noise(rng, 1, T, 22, 2)[0] * 22 - 11)
    below = np.arange(T)[:, None] > edge_y[None, :]
    dark = ramp(np.clip(0.12 + noise(rng, T, T, 12, 2) * 0.28, 0, 1), LEAF)
    img = mix(img, dark, below)
    xs = np.arange(T)
    for cx, w0 in ((30, 13), (93, 15)):                 # 줄기
        for y in range(70, T):
            if y < edge_y[int(cx) % T] - 4:
                continue
            half = w0 * (0.5 + 0.5 * ((y - 70) / 58) ** 3) + 2
            xx = cx + math.sin(y / 14 + cx) * 2
            on = np.abs(xs - xx) < half
            bark = 0.62 - (xs - xx) / half * 0.36 + 0.28 * (np.sin(xs * 1.7 + math.sin(y / 5) * 1.5) * 0.5)
            img[y, on] = ramp(np.clip(bark, 0, 1)[None, :], WOOD)[0, on]
    d = Image.fromarray(img)
    p = ImageDraw.Draw(d)
    for _ in range(13):                                 # 사과
        x, y = int(rng.integers(8, T - 8)), int(rng.integers(8, 74))
        p.ellipse([x - 5, y - 4, x + 5, y + 6], fill=rgb("#1b0710"))
        p.ellipse([x - 4, y - 3, x + 4, y + 5], fill=rgb("#a51f2a"))
        p.ellipse([x - 4, y - 3, x + 2, y + 3], fill=rgb("#dd3b35"))
        p.point([(x - 2, y - 1), (x - 1, y - 1), (x - 2, y)], fill=rgb("#ffd0b0"))
        p.line([(x, y - 4), (x + 1, y - 7)], fill=rgb("#3a2019"))
    return ground_shade(np.array(d), start=0.6)


def wall_hedge(rng):
    v = leaves(rng, 1500, 2.5, 5) * 0.9 + (noise(rng, T, T, 32, 2) - 0.5) * 0.45
    img = ramp(np.clip(v, 0, 1), ("#07120f", "#0e2420", "#17402c", "#286038", "#478648", "#7aae5c"), 0.35)
    for _ in range(26):                                 # 작은 꽃
        x, y = rng.integers(2, T - 2, 2)
        c = rgb("#e9d6ff" if rng.random() < 0.6 else "#ffb3c8")
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            img[y + dy, x + dx] = c
        img[y, x] = rgb("#ffe27a")
    return ground_shade(img)


def wall_glass(rng):
    """비닐하우스 유리: 안쪽 빛과 물방울, 흰 틀"""
    glow = noise(rng, T, T, 44, 2)
    y = np.arange(T)[:, None] / T
    v = 0.24 + 0.42 * glow + 0.12 * (1 - y)
    diag = ((np.arange(T)[None, :] + np.arange(T)[:, None]) % 64)
    v = v + np.where((diag > 8) & (diag < 18), 0.14, 0) + np.where((diag > 22) & (diag < 25), 0.12, 0)
    plants = strands(rng, T, T, 260, 34, (-math.pi / 2, 0.5), 3)
    v = np.where((plants > 0) & (y > 0.45), v - 0.22 * (y - 0.3) * 2, v)
    img = ramp(np.clip(v, 0, 1), ("#0a2026", "#103a38", "#1a5a4b", "#2c8062", "#55ab80", "#98d8aa", "#dcffe0"))
    d = Image.fromarray(img)
    p = ImageDraw.Draw(d)
    frame = [rgb(c) for c in ("#1a2436", "#8fa3bd", "#dfeaf5", "#5b6f8c")]

    def bar(x0, y0, x1, y1, flat):
        p.rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], fill=frame[0])
        p.rectangle([x0, y0, x1, y1], fill=frame[1])
        p.rectangle([x0, y0, x1, y0 + 1] if flat else [x0, y0, x0 + 1, y1], fill=frame[2])
        p.rectangle([x0, y1 - 1, x1, y1] if flat else [x1 - 1, y0, x1, y1], fill=frame[3])
    for x in (0, 64):
        bar(x, 0, x + 6, T, False)
    for yy in (0, 60, 108):
        bar(0, yy, T, yy + 6, True)
    p.rectangle([0, 116, T, T], fill=rgb("#2b3450"))
    for x in range(0, T, 32):
        p.rectangle([x + 1, 117, x + 30, 121], fill=rgb("#4d5a80"))
        p.rectangle([x + 1, 123, x + 30, 127], fill=rgb("#3c4768"))
    return np.array(d)


def wall_brick(rng):
    who, edge = blocks(rng, T, T, 10, (32,), 2)
    h = np.minimum(edge, 3) / 3 + 0.25 * noise(rng, T, T, 5, 2)
    v = lit(h, 0.55) * 0.7 + per(rng, who, -0.06, 0.2)
    v = np.where(edge <= 0, 0.06, np.clip(v, 0.15, 1))
    img = ramp(v, ("#161626", "#33263a", "#553244", "#7a4449", "#a1614f", "#c98a66"))
    m = noise(rng, T, T, 20, 3)
    ivy = m > 0.66
    return ground_shade(mix(img, ramp(np.clip(0.2 + lit(m, 5) * 0.7, 0, 1), LEAF), ivy))


def wall_yard(rng):
    """헛간 마당의 둘레: 거친 널빤지 울타리와 쌓은 짚"""
    img, who = planks(rng, 6, WOOD, knots=14)
    hay = wall_hay(rng)
    top = 58 + (noise(rng, 1, T, 30, 2)[0] * 30 - 15)
    img = mix(img, hay, np.arange(T)[:, None] > top[None, :])
    line = np.abs(np.arange(T)[:, None] - top[None, :]) < 1.5
    img = mix(img, np.full_like(img, 24), line)
    return ground_shade(beam(img, 14, 28, WOOD, rng))


def wall_fence(rng):
    """눈 쌓인 통나무 울타리"""
    who = np.zeros((T, T), int)
    v = np.zeros((T, T))
    rows = 6
    for r in range(rows):
        y0, y1 = r * T // rows, (r + 1) * T // rows
        k = (np.arange(y0, y1) - y0 + 0.5) / (y1 - y0)
        v[y0:y1] = (np.sin(k * math.pi) * 0.75 + 0.2 * (0.5 - k))[:, None]
        who[y0:y1] = r + 1
    v += (noise(rng, T, T, 4) - 0.5) * 0.12 + (strands(rng, T, T, 300, 30, (0, 0.05)) > 0) * -0.1
    img = ramp(np.clip(v, 0, 1), ("#140f1c", "#33232e", "#573b3a", "#7f5947", "#a98261", "#cfae86"))
    img = snow_caps(rng, img, who)
    d = Image.fromarray(img)
    p = ImageDraw.Draw(d)
    for x in (8, 72):
        p.rectangle([x - 1, 0, x + 13, T], fill=rgb("#140f1c"))
        for k in range(12):
            p.line([(x + k, 0), (x + k, T)], fill=rgb(("#a98261", "#cfae86", "#a98261", "#7f5947", "#573b3a", "#33232e")[k // 2]))
        p.rectangle([x - 2, 0, x + 14, 9], fill=rgb("#dceaf9"))
        p.rectangle([x - 1, 0, x + 12, 5], fill=rgb("#ffffff"))
        p.line([(x - 2, 10), (x + 14, 10)], fill=rgb("#5267a0"))
    return ground_shade(np.array(d), bottom=0.3)


def wall_snowstone(rng):
    return wall_stone(rng, ("#1b2444", "#2d3a64", "#465788", "#6478a9", "#8b9fc8", "#b6c7e4"), None, True)


WALLS = {"paddy": (wall_hay, wall_stone), "orchard": (wall_tree, wall_hedge), "green": (wall_glass, wall_brick),
         "barn": (wall_barn, wall_yard), "snow": (wall_fence, wall_snowstone)}


# ── 바닥 ──────────────────────────────────────────────────
def scatter(rng, img, n, colors, size=(2, 5), tall=False):
    """풀잎·지푸라기·자갈을 뿌림 (사방으로 이어짐)"""
    s = img.shape[0]
    pal = [rgb(c) for c in colors]
    for _ in range(n):
        x, y, c = rng.integers(0, s), rng.integers(0, s), pal[rng.integers(0, len(pal))]
        for k in range(rng.integers(*size)):
            yy, xx = (y - k, x + (k // 2) * (1 if x % 2 else -1)) if tall else (y + k // 3, x + k)
            img[yy % s, xx % s] = c
    return img


def floor_paddy(rng):
    s = FLOOR
    y = np.arange(s)[:, None]
    furrow = np.sin(y / 32 * math.tau + (noise(rng, s, s, 40, 2) - 0.5) * 2.2) * 0.5 + 0.5
    v = 0.18 + furrow * 0.42 + noise(rng, s, s, 10, 3) * 0.4 - 0.1
    img = ramp(np.clip(v, 0, 1), ("#17141f", "#251f28", "#382d30", "#4e3f39", "#675444", "#827050"))
    wet = (furrow < 0.16)
    img = mix(img, ramp(np.clip(0.3 + noise(rng, s, s, 18, 2) * 0.6, 0, 1), ("#141a36", "#202c58", "#33488a", "#5f7fc0")), wet)
    img = scatter(rng, img, 1500, ("#2c4a2c", "#3f6a35", "#5c8a3e", "#86ad4b"), (3, 8), True)
    return scatter(rng, img, 420, ("#c79a3c", "#e6c565", "#8a6a2c"), (3, 8))


def floor_orchard(rng):
    s = FLOOR
    n = noise(rng, s, s, 28, 4)
    img = ramp(np.clip(0.1 + n * 0.8, 0, 1), ("#101a1c", "#182a26", "#22402e", "#305838", "#457343", "#648e50"))
    img = scatter(rng, img, 4200, ("#1d3826", "#2c5532", "#47783f", "#74a04e"), (2, 7), True)
    return scatter(rng, img, 620, ("#a8502e", "#d88a3a", "#7c3340", "#e9b650"), (2, 4))


def floor_green(rng):
    s = FLOOR
    who = (np.arange(s)[:, None] // 32 + 8 * (np.arange(s)[None, :] // 128)).astype(int) * np.ones((s, s), int)
    iny = np.minimum(np.arange(s) % 32, 31 - np.arange(s) % 32)[:, None]
    inx = np.minimum(np.arange(s) % 128, 127 - np.arange(s) % 128)[None, :]
    e = np.minimum(iny, inx)
    v = per(rng, who, 0.35, 0.6) + noise(rng, s, s, 8, 3) * 0.35 - 0.17
    v = np.where(e < 2, 0.03, np.where(e < 3, v + 0.16, v))
    img = ramp(np.clip(v, 0, 1), ("#151b24", "#232e38", "#34444d", "#4b5f63", "#66807d", "#8aa59a"))
    m = noise(rng, s, s, 30, 3)
    img = mix(img, ramp(np.clip(m, 0, 1), ("#10231c", "#1c4030", "#316046", "#4f8558")), m + (e < 3) * 0.14 > 0.66)
    return scatter(rng, img, 500, ("#3f6a35", "#5c8a3e", "#6a4d35"), (2, 6), True)


def floor_barn(rng):
    s = FLOOR
    v = 0.2 + noise(rng, s, s, 40, 4) * 0.65
    img = ramp(np.clip(v, 0, 1), ("#1b1418", "#2f2226", "#473430", "#62493b", "#7f6249", "#a0815e"))
    for _ in range(90):                                 # 자갈
        x, y, r = rng.integers(4, s - 6), rng.integers(4, s - 6), int(rng.integers(1, 4))
        img[y:y + r + 1, x:x + r + 2] = rgb("#2a1e22")
        img[y:y + r, x:x + r + 1] = rgb("#8d7f7c")
        img[y, x:x + r] = rgb("#c0b4ab")
    return scatter(rng, img, 1500, ("#c79a3c", "#e6c565", "#8a6a2c", "#f7e29a"), (4, 11))


def floor_snow(rng):
    s = FLOOR
    h = noise(rng, s, s, 56, 4)
    v = 0.22 + lit(h, 5) * 0.5 + noise(rng, s, s, 4) * 0.16
    img = ramp(np.clip(v, 0, 1), ("#3a4a7c", "#566aa2", "#7489bf", "#93a9d6", "#b2c6e8", "#d4e4f7"))
    img = scatter(rng, img, 260, ("#ffffff", "#f2f8ff"), (1, 2))
    return scatter(rng, img, 110, ("#5d5560", "#7f6f62"), (3, 8), True)


FLOORS = {"paddy": floor_paddy, "orchard": floor_orchard, "green": floor_green, "barn": floor_barn, "snow": floor_snow}


# ── 하늘 ──────────────────────────────────────────────────
def ridge(rng, base, amp, waves):
    x = np.arange(SKY_W) / SKY_W * math.tau
    y = sum(a * np.abs(np.sin(x * f / 2 + rng.uniform(0, 6))) if sharp else a * np.sin(x * f + rng.uniform(0, 6)) for f, a, sharp in waves)
    return SKY_H * base - amp * y


def sky(rng, colors, moon, clouds=None, stars=900, hills=(), trees="#0d0e24", lights=0, aurora=None, moon_r=40):
    y = np.arange(SKY_H)[:, None] / SKY_H
    band = np.repeat(y ** 1.35, SKY_W, 1) + (noise(rng, SKY_H, SKY_W, 130, 2) - 0.5) * 0.10
    img = ramp(np.clip(band, 0, 1), colors, 0.9).astype(float)
    ys, xs = np.mgrid[0:SKY_H, 0:SKY_W]
    for _ in range(stars):
        sx, sy = int(rng.integers(0, SKY_W)), int(rng.random() ** 1.5 * SKY_H * 0.75)
        b = rng.uniform(0.25, 1)
        img[sy, sx] = img[sy, sx] * (1 - b) + np.array((255, 250, 232)) * b
        if rng.random() < 0.06:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (-2, 0)):
                img[max(0, sy + dy), (sx + dx) % SKY_W] += 70
            img[sy, sx] = 255
    if aurora:
        for k, col in enumerate(aurora):
            base = SKY_H * (0.34 + 0.1 * k) + 26 * np.sin(np.arange(SKY_W) / SKY_W * math.tau * (3 + k) + k * 2) \
                + 12 * np.sin(np.arange(SKY_W) / SKY_W * math.tau * (7 + 2 * k))
            power = 0.35 + 0.65 * noise(rng, 1, SKY_W, 90, 3)[0]
            rays = 0.75 + 0.25 * noise(rng, 1, SKY_W, 7, 1)[0]
            up = base[None, :] - ys
            a = np.where(up > 0, np.exp(-up / 42), np.exp(up / 6)) * power * rays
            a = np.round(a * 9 + np.tile(BAYER, (SKY_H // 4 + 1, SKY_W // 4))[:SKY_H, :SKY_W] * 0.9) / 9
            img += np.clip(a, 0, 1)[..., None] * np.array(rgb(col)) * 0.62
    mx, my = SKY_W * 0.30, SKY_H * 0.34
    d = np.hypot(xs - mx, ys - my)
    for k in range(6):                                  # 달무리
        img += (d < moon_r + 14 + k * 15)[..., None] * np.array(rgb(moon[0])) * 0.028
    disc = d < moon_r
    crater = noise(rng, SKY_H, SKY_W, 18, 3)
    v = 0.72 - ((xs - mx) * 0.6 + (ys - my) * 0.8) / moon_r * 0.30 - (crater > 0.60) * 0.16
    img = np.where(disc[..., None], ramp(np.clip(v, 0, 1), moon[1:]), img)
    if clouds:
        cols, amount, lo, hi = clouds
        c = noise(rng, SKY_H, SKY_W, 110, 5)
        c = np.roll(c, 5, 1) * 0.5 + noise(rng, SKY_H, SKY_W, 46, 4) * 0.5
        fade = np.clip((ys / SKY_H - lo) / 0.12, 0, 1) * np.clip((hi - ys / SKY_H) / 0.12, 0, 1)
        den = c - (1 - amount) - (1 - fade) * 0.5
        # 윗가장자리(아래보다 옅은 곳)는 달빛을 받아 밝고 속은 어두움
        up = np.clip((den - np.roll(den, 9, 0)) * 5, -0.4, 0.6)
        shade = np.clip(0.30 + up + (1 - np.clip(den * 5, 0, 1)) * 0.35, 0, 1)
        img = np.where((den > 0)[..., None], ramp(shade, cols, 0.9), img)
    img = np.clip(img, 0, 255).astype(np.uint8)
    for base, amp, col, waves in hills:
        line = ridge(rng, base, amp, waves)
        img[ys > line[None, :]] = rgb(col)
        rim = (ys > line[None, :]) & (ys < line[None, :] + 2)
        img[rim] = np.minimum(255, np.array(rgb(col)) * 1.5 + 8).astype(np.uint8)
    d = Image.fromarray(img)
    p = ImageDraw.Draw(d)
    for _ in range(300):                                # 나무 그림자
        x, h = int(rng.integers(0, SKY_W)), int(rng.integers(12, 40))
        for off in (-SKY_W, 0, SKY_W):
            for k in range(3):
                w = h * (0.2 + 0.12 * k)
                p.polygon([(x + off - w, SKY_H - h * (0.62 - 0.3 * k)), (x + off, SKY_H - h * (1.1 - 0.28 * k)), (x + off + w, SKY_H - h * (0.62 - 0.3 * k))], fill=rgb(trees))
            p.rectangle([x + off - 1, SKY_H - h // 2, x + off + 1, SKY_H], fill=rgb(trees))
    for _ in range(lights):                             # 먼 집의 불빛
        x, yy = int(rng.integers(0, SKY_W)), SKY_H - int(rng.integers(8, 22))
        p.rectangle([x, yy, x + 3, yy + 3], fill=rgb("#ffc95a"))
        p.point([(x + 1, yy), (x + 1, yy + 2)], fill=rgb("#fff3c0"))
    return np.array(d)


HILL = ((3, 0.5, False), (7, 0.3, False), (17, 0.4, True))
HILL2 = ((5, 0.5, False), (11, 0.3, False), (23, 0.35, True))
MOON = ("#fff0c0", "#7d7396", "#c9b48a", "#efdda8", "#fff7d8", "#ffffff")
SKIES = {
    "paddy": lambda r: sky(r, ("#070922", "#0d1138", "#171c50", "#27296a", "#3c3a84", "#574c97"), MOON,
                           (("#1b1d4c", "#2a2c66", "#474585", "#7a6ba6"), 0.40, 0.35, 0.8), 1300,
                           ((0.74, 34, "#262459", HILL), (0.86, 24, "#181842", HILL2)), lights=26),
    "orchard": lambda r: sky(r, ("#150a2e", "#2a1148", "#4c1d62", "#7c2f6e", "#b5506c", "#eb8a63", "#ffc27a"),
                             ("#ffd0b0", "#8c4a6a", "#e08a70", "#ffc08a", "#ffe3b8", "#fff8e6"),
                             (("#3a1650", "#6b2766", "#b04c6e", "#ee8f70"), 0.46, 0.3, 0.9), 420,
                             ((0.76, 30, "#3b1848", HILL), (0.88, 22, "#230f33", HILL2)), "#150921", lights=14, moon_r=46),
    "green": lambda r: sky(r, ("#040b18", "#071729", "#0c273a", "#133c4b", "#1f5659", "#36756a"),
                           ("#d8ffe8", "#4d7a78", "#93bfa6", "#c9ecc4", "#f0ffe8", "#ffffff"),
                           (("#0b2130", "#143644", "#25555a", "#4c8678"), 0.36, 0.4, 0.9), 800,
                           ((0.78, 26, "#0f2c38", HILL), (0.89, 18, "#091c28", HILL2)), "#06131d", lights=60, moon_r=32),
    "barn": lambda r: sky(r, ("#0b0a14", "#161320", "#241c2c", "#382838", "#533642", "#774a48"),
                          ("#ffd9a0", "#5c4650", "#a37c60", "#d9b27c", "#ffe2aa", "#fff6dc"),
                          (("#0f0d18", "#1f1a28", "#382c3a", "#5f4850", "#8d6c66"), 0.56, 0.05, 1.0), 120,
                          ((0.80, 24, "#1d1522", HILL), (0.90, 18, "#130d18", HILL2)), "#0c0810", lights=20, moon_r=36),
    "snow": lambda r: sky(r, ("#040818", "#08122c", "#0f2044", "#1a345f", "#2c5080", "#4a789f"),
                          ("#e0f0ff", "#6b7fa8", "#a9bbd8", "#d6e4f4", "#f4faff", "#ffffff"), None, 1500,
                          ((0.72, 44, "#24406c", HILL), (0.86, 26, "#152a4e", HILL2)), "#0c1a34", lights=16,
                          aurora=("#2ee6a0", "#4aa8ff", "#a45cf0"), moon_r=30),
}


# ── 이펙트 ────────────────────────────────────────────────
def burst(rng, frames, size, palette, puffs=34, rise=0.18):
    """폭발: 뜨거운 색일수록 먼저 사라지는 덩어리들"""
    sheet = np.zeros((size, size * frames, 4), np.uint8)
    ys, xs = np.mgrid[0:size, 0:size]
    parts = [(rng.uniform(0, math.tau), rng.random() ** 0.6, rng.uniform(0.7, 1.3)) for _ in range(puffs)]
    rough = noise(rng, size, size, 12, 2)
    half = size / 2
    for f in range(frames):
        t = f / (frames - 1)
        grow = 1 - (1 - t) ** 3
        cell = sheet[:, f * size:(f + 1) * size]
        for k, col in enumerate(palette):
            life = 1 - k / len(palette) * 0.72 - t * 1.02
            if life <= 0:
                continue
            on = np.zeros((size, size), bool)
            for a, d, s in parts:
                r = half * 0.34 * s * min(1, life * 2.4) * (1 - k * 0.115) * (0.55 + grow * 0.6)
                q = half * 0.64 * d * grow
                cx, cy = half + math.cos(a) * q, half + math.sin(a) * q - t * half * rise * (1 - k / 8)
                on |= np.hypot(xs - cx, ys - cy) < r * (0.78 + 0.44 * rough)
            cell[on] = (*rgb(col), 255)
    return sheet


def muzzle(rng, frames, size, palette):
    """총구 화염: 뾰족한 별"""
    sheet = Image.new("RGBA", (size * frames, size))
    p = ImageDraw.Draw(sheet)
    for f in range(frames):
        n = int(rng.integers(8, 12))
        spikes = [(i * math.tau / n + rng.uniform(-0.25, 0.25), rng.uniform(0.5, 1)) for i in range(n)]
        for k, col in enumerate(palette):
            m, pts = 1 - k * 0.22, []
            for a, ln in spikes:
                for aa, rr in ((a, size * 0.47 * ln * m), (a + math.tau / n / 2, size * 0.16 * m)):
                    pts.append((f * size + size / 2 + math.cos(aa) * rr, size / 2 + math.sin(aa) * rr))
            p.polygon(pts, fill=(*rgb(col), 255))
    return np.array(sheet)


def flame(rng, frames, w, h, palette):
    """불씨: 위로 흔들리는 불꽃 (한 바퀴 돌면 처음으로)"""
    sheet = np.zeros((h, w * frames, 4), np.uint8)
    ys, xs = np.mgrid[0:h, 0:w]
    for f in range(frames):
        t = f / frames * math.tau
        up = np.clip((h * 0.86 - ys) / (h * 0.8), 0, 1)
        sway = np.sin(up * 5 - t) * up * w * 0.13
        for k, col in enumerate(palette):
            m = 1 - k * 0.22
            width = w * 0.42 * m * np.sqrt(np.clip(1 - up / m, 0, 1)) * (0.55 + 0.45 * np.clip(up * 5, 0, 1)) \
                * (1 + 0.14 * np.sin(up * 11 - t * 2 + k))
            on = (np.abs(xs - w / 2 + 0.5 - sway) < width) & (ys < h * 0.9 - k * 2)
            sheet[:, f * w:(f + 1) * w][on] = (*rgb(col), 255)
    return sheet


FIRE = ("#2a2233", "#5a2320", "#b5301a", "#f0701a", "#ffc23a", "#fff7cf")
FX = {
    "boom": lambda r: burst(r, 12, 128, FIRE),
    "melon": lambda r: burst(r, 12, 128, ("#1d2a22", "#5c1a24", "#d22a40", "#ff6a5a", "#ffc23a", "#fff7cf")),
    "poof": lambda r: burst(r, 8, 64, ("#1d2b22", "#2f6b22", "#6fae48", "#b7ec5a", "#f0ffc0"), 22),
    "dust": lambda r: burst(r, 8, 64, ("#2b2026", "#4c3a38", "#7c6250", "#b49a78"), 18, 0.5),
    "muzzle": lambda r: muzzle(r, 4, 128, ("#e2481a", "#ff9a24", "#ffe06a", "#ffffff")),
    "flame": lambda r: flame(r, 6, 40, 52, ("#c22a16", "#f07019", "#ffc83a", "#fff6c8")),
}


def save(path, img, colors=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray(img)
    if colors:
        im = im.quantize(colors, dither=Image.Dither.NONE)
    im.save(path, optimize=True)
    return path.stat().st_size


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview")
    a = ap.parse_args()
    total, seed = 0, 274
    shots = []
    for i, (name, (one, two)) in enumerate(WALLS.items()):
        for n, fn in ((1, one), (2, two)):
            img = fn(np.random.default_rng(seed + i * 10 + n))
            total += save(OUT / "walls" / f"{name}{n}.png", img)
            shots.append(img)
        floor = FLOORS[name](np.random.default_rng(seed + i * 10 + 3))
        total += save(OUT / "floors" / f"{name}.png", floor)
        top = SKIES[name](np.random.default_rng(seed + i * 10 + 4))
        total += save(OUT / "skies" / f"{name}.png", top, 64)
        shots += [floor, top]
    fx = {k: fn(np.random.default_rng(seed + 90 + i)) for i, (k, fn) in enumerate(FX.items())}
    for k, img in fx.items():
        total += save(OUT / "fx" / f"{k}.png", img)
    print(f"벽 10 · 바닥 5 · 하늘 5 · 이펙트 {len(fx)}: {total / 1024:.0f}KB")
    if a.preview:
        sheet = Image.new("RGB", (1840, 5 * 270 + 4 * 135), rgb("#2a2a50"))
        for i in range(5):
            w1, w2, fl, sk = shots[i * 4:i * 4 + 4]
            y = i * 270
            for k, w in enumerate((w1, w2)):
                sheet.paste(Image.fromarray(np.tile(w, (1, 2, 1))).resize((256, 128), Image.NEAREST), (k * 262, y))
                sheet.paste(Image.fromarray(w).resize((128, 128), Image.NEAREST), (k * 262 + 64, y + 134))
            sheet.paste(Image.fromarray(fl), (526, y))
            sheet.paste(Image.fromarray(sk).crop((300, 0, 1340, SKY_H)), (790, y))
        for k, img in enumerate(fx.values()):
            im = Image.fromarray(img)
            sheet.paste(im, (k % 2 * 900 if im.width < 900 else 0, 1350 + k // 2 * 135), im)
        sheet.save(a.preview)


if __name__ == "__main__":
    main()
