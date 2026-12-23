"""또르르 텃밭 그림: 생성 원화(.ai/garden-art/raw)를 게임 크기로 다듬고, 돌은 코드로 굽고, 규격을 검사한다.

    uv run --no-project --with pillow --with numpy python -I scripts/art/garden/sprites.py          # 굽기 + 검사 + 모음 그림
    uv run --no-project --with pillow --with numpy python -I scripts/art/garden/sprites.py --check  # 검사만 (원화 없이)

작물은 판정 지름의 두 배 크기로 남긴다. 게임(ui/windows/arcade/garden.py 의 baked)이 각도마다 돌려 줄이고, 빛과 외곽선은 그때 얹는다.
그래서 여기서는 외곽선을 걷어 내고 무늬만 원에 꽉 채운다. 만든 방법은 docs/garden-art/README.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / ".ai/garden-art/raw"
WORK = ROOT / ".ai/garden-art"
OUT = ROOT / "resources/arcade/garden"
OUTLINE = (25, 28, 44)          # 다른 게임기·아이콘과 같은 남색

# 이름 -> 판정 반지름 (core/balance/garden.py 의 RADII 와 같아야 함, tests/test_garden_ui.py 가 확인)
CROPS = {"blueberry": 9, "chestnut": 13, "strawberry": 17, "tangerine": 21, "persimmon": 26, "apple": 32, "pear": 39,
         "oriental_melon": 47, "napa_cabbage": 56, "watermelon": 66, "pumpkin": 78}
COLORS = 48                     # 작물마다 색 수
RIM = 0.035                     # 원화의 외곽선으로 보고 걷어 내는 두께 (지름에 대한 비율)
CABINET, ICON, SCENE, STONE = (64, 80), (32, 32), (480, 400), 60


def solid_box(a: np.ndarray) -> tuple[int, int, int, int]:
    """불투명한 곳의 네모. 떨어진 티끌에 끌려가지 않게, 줄마다 4칸 넘게 찬 곳만 본다."""
    m = a[..., 3] >= 128
    xs, ys = np.where(m.sum(0) > 4)[0], np.where(m.sum(1) > 4)[0]
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def shrink(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """알파를 곱한 채 넓이 평균으로 줄인다 (투명한 곳의 색이 번지지 않게)."""
    a = np.array(img.convert("RGBA")).astype(np.float32) / 255
    a[..., :3] *= a[..., 3:]
    ch = [np.array(Image.fromarray(a[..., i]).resize(size, Image.Resampling.BOX)) for i in range(4)]
    al = np.maximum(ch[3], 1e-6)
    rgb = np.dstack([np.clip(c / al, 0, 1) for c in ch[:3]])
    return Image.fromarray((np.dstack([rgb, ch[3]]) * 255 + 0.5).astype(np.uint8), "RGBA")


def reduce_colors(img: Image.Image, n: int, cut: int = 128) -> Image.Image:
    """색 수를 줄이고(디더링 없음) 알파를 0/255 로."""
    a = np.array(img)
    m = a[..., 3] >= cut
    fill = a[m][:, :3].mean(0)
    rgb = np.where(m[..., None], a[..., :3], fill).astype(np.uint8)
    q = np.array(Image.fromarray(rgb).quantize(n, method=Image.Quantize.MEDIANCUT, kmeans=2, dither=Image.Dither.NONE).convert("RGB"))
    out = np.zeros_like(a)
    out[m] = np.dstack([q, np.full(m.shape, 255, np.uint8)])[m]
    return Image.fromarray(out, "RGBA")


def crop_sprite(name: str, r: int) -> Image.Image:
    """원화 -> 지름 2r 의 두 배 크기 원. 외곽선을 걷고, 원에 비는 곳은 가장 가까운 안쪽 색으로 채운다."""
    raw = Image.open(RAW / f"{name}.png").convert("RGBA")
    raw = raw.crop(solid_box(np.array(raw)))
    size = 4 * r
    big = shrink(raw, (size * 2, size * 2))         # 살짝 길쭉해도 원에 맞춤
    a = np.array(big)
    n = size * 2
    yy, xx = np.mgrid[0:n, 0:n] + 0.5
    dx, dy = xx - n / 2, yy - n / 2
    dist = np.hypot(dx, dy)
    # 반지름 방향으로 살짝 늘려 원화 외곽선(가장자리 RIM)을 원 밖으로 밀어냄
    k = 1 - 2 * RIM
    sx = np.clip((dx * k + n / 2).astype(int), 0, n - 1)
    sy = np.clip((dy * k + n / 2).astype(int), 0, n - 1)
    out = a[sy, sx]
    # 그래도 빈 칸(원화가 완전한 원이 아닌 곳)은 가운데 쪽으로 당겨 처음 만나는 색
    for step in np.linspace(0.98, 0.5, 40):
        hole = out[..., 3] < 200
        if not hole.any():
            break
        hx = np.clip((dx * k * step + n / 2).astype(int), 0, n - 1)
        hy = np.clip((dy * k * step + n / 2).astype(int), 0, n - 1)
        out[hole] = a[hy, hx][hole]
    out[..., 3] = np.where(dist <= n / 2, 255, 0)
    return reduce_colors(shrink(Image.fromarray(out, "RGBA"), (size, size)), COLORS)


def outlined(name: str, size: tuple[int, int], colors: int, bottom: int) -> Image.Image:
    """게임기·아이콘: 비율을 지켜 줄이고 1px 남색 외곽선을 둘러 아래(bottom 줄)에 맞춘다."""
    raw = Image.open(RAW / f"{name}.png").convert("RGBA")
    raw = raw.crop(solid_box(np.array(raw)))
    w, h = size
    k = min((w - 2) / raw.width, (bottom - 1) / raw.height)
    im = reduce_colors(shrink(raw, (max(1, round(raw.width * k)), max(1, round(raw.height * k)))), colors)
    canvas = Image.new("RGBA", size)
    canvas.alpha_composite(im, ((w - im.width) // 2, bottom - im.height))
    a = np.array(canvas)
    s = np.pad(a[..., 3] > 0, 1)
    near = (s[:-2, 1:-1] | s[2:, 1:-1] | s[1:-1, :-2] | s[1:-1, 2:]) & ~s[1:-1, 1:-1]
    a[near] = (*OUTLINE, 255)
    return Image.fromarray(a, "RGBA")


def scene() -> Image.Image:
    """배경: 가운데를 6:5 로 잘라 줄이고, 앞의 작물·글자보다 튀지 않게 조금 옅게."""
    raw = Image.open(RAW / "scene.png").convert("RGB")
    w, h = raw.size
    cw, ch = min(w, h * 6 / 5), min(h, w * 5 / 6)
    box = tuple(round(v) for v in ((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2))
    im = raw.crop(box).resize(SCENE, Image.Resampling.BOX)
    a = np.array(im).astype(np.float32)
    a = a * 0.86 + np.array([238, 232, 205], np.float32) * 0.14
    return Image.fromarray(a.astype(np.uint8)).quantize(96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGB")


def stone() -> Image.Image:
    """바닥에 묻힌 돌: 왼쪽 위가 밝은 네 단계 회색, 이끼 몇 점."""
    n = STONE
    rng = np.random.default_rng(309)
    yy, xx = np.mgrid[0:n, 0:n] + 0.5
    dx, dy = (xx - n / 2) / (n / 2), (yy - n / 2) / (n / 2)
    dist = np.hypot(dx, dy)
    z = np.sqrt(np.clip(1 - dist ** 2, 0, 1))
    lump = np.array(Image.fromarray(rng.random((9, 9)).astype(np.float32)).resize((n, n), Image.Resampling.BICUBIC))
    light = -0.5 * dx - 0.62 * dy + 0.6 * z + (lump - 0.5) * 0.5
    ramp = np.array([(84, 80, 86), (112, 107, 110), (143, 138, 137), (174, 169, 163), (201, 196, 187)], np.uint8)
    rgb = ramp[np.digitize(light, (-0.05, 0.3, 0.65, 0.98))]
    moss = np.array(Image.fromarray(rng.random((12, 12)).astype(np.float32)).resize((n, n), Image.Resampling.BICUBIC))
    rgb[(moss > 0.78) & (dy < 0.1)] = (122, 146, 88)
    rgb[dist > 1 - 2.6 / n] = (43, 26, 16)
    return Image.fromarray(np.dstack([rgb, np.where(dist <= 1, 255, 0).astype(np.uint8)]), "RGBA")


def build() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, r in CROPS.items():
        crop_sprite(name, r).save(OUT / f"{name}.png", optimize=True)
    outlined("cabinet", CABINET, 40, 79).save(OUT / "cabinet.png", optimize=True)
    outlined("icon", ICON, 24, 31).save(OUT / "icon.png", optimize=True)
    scene().save(OUT / "scene.png", optimize=True)
    stone().save(OUT / "stone.png", optimize=True)


def check() -> list[str]:
    sizes = {**{n: (4 * r, 4 * r) for n, r in CROPS.items()}, "cabinet": CABINET, "icon": ICON, "scene": SCENE, "stone": (STONE, STONE)}
    bad, total = [], 0
    for name, size in sizes.items():
        path = OUT / f"{name}.png"
        if not path.exists():
            bad.append(f"{name}: 파일 없음")
            continue
        a = np.array(Image.open(path).convert("RGBA"))
        total += path.stat().st_size
        if a.shape[1::-1] != size:
            bad.append(f"{name}: 크기 {a.shape[1::-1]} != {size}")
        if not set(np.unique(a[..., 3])) <= {0, 255}:
            bad.append(f"{name}: 알파가 0/255 가 아님")
        if name == "scene" and a[..., 3].min() < 255:
            bad.append("scene: 투명 칸")
        if name in CROPS:
            n = size[0]
            yy, xx = np.mgrid[0:n, 0:n] + 0.5
            inside = np.hypot(xx - n / 2, yy - n / 2) < n / 2 - 2
            if (a[..., 3][inside] < 255).any():
                bad.append(f"{name}: 원 안에 빈 칸")
        print(f"{name:15s} {a.shape[1]}x{a.shape[0]} 색 {len(np.unique(a[a[..., 3] > 0][:, :3], axis=0)):3d} {path.stat().st_size}바이트")
    print(f"합계 {total}바이트")
    return bad


def lineup() -> None:
    """원본을 게임 크기로 늘어놓은 모음 (빛·외곽선은 게임이 얹으므로 여기에는 없음)."""
    im = Image.new("RGB", (sum(2 * r + 8 for r in CROPS.values()) + 90, 180), "#ead6a6")
    x = 8
    for name, r in CROPS.items():
        s = shrink(Image.open(OUT / f"{name}.png"), (2 * r, 2 * r))
        im.paste(s, (x, 170 - 2 * r), s)
        x += 2 * r + 8
    for name, y in (("cabinet", 4), ("icon", 100)):
        s = Image.open(OUT / f"{name}.png")
        im.paste(s, (x, y), s)
    im.resize((im.width * 2, im.height * 2), Image.Resampling.NEAREST).save(WORK / "lineup.png")


if __name__ == "__main__":
    if "--check" not in sys.argv:
        build()
        lineup()
    problems = check()
    print("\n".join(problems) or "모두 통과")
    sys.exit(bool(problems))
