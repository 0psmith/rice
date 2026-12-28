"""딱 열 상자 그림: 상자·뚜껑·돌·시계·게임기·아이콘을 코드로 굽고, 규격을 검사한다.

    uv run --no-project --with pillow --with numpy python -I scripts/art/crate/props.py          # 굽기 + 검사
    uv run --no-project --with pillow --with numpy python -I scripts/art/crate/props.py --check  # 파일이 이 코드와 같은지만

게임 안 그림은 작물(resources/images, 16px)과 같은 도트 크기라 화면에서 두 배로 그린다. 작물 그림은 농장 것을 그대로 쓴다.
게임기는 단어 소나기 게임기의 몸통을 꿀색 나무로 칠하고, 간판·화면·앞판을 새로 그린다. 설명은 docs/crate-art/README.md
"""

from __future__ import annotations

import colorsys
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "resources" / "arcade" / "crate"
INK = "#2b1a10"
WOOD = {"base": "#bd8149", "dark": "#9a6236", "light": "#d9a066"}
GOLD = {"base": "#e8b84a", "dark": "#c98f2a", "light": "#fbe08a"}
SIZES = {"box": (18, 12), "lid": (20, 6), "box_gold": (18, 12), "lid_gold": (20, 6), "stone": (16, 16), "clock": (9, 9),
         "icon": (32, 32), "cabinet": (64, 80)}
DIGITS = {"1": ("010", "110", "010", "010", "111"), "0": ("111", "101", "101", "101", "111")}


def crop(name: str) -> Image.Image:
    return Image.open(ROOT / "resources" / "images" / f"{name}_4_harvest.png").convert("RGBA")


def box(c: dict) -> Image.Image:
    """앞에서 본 나무 상자: 판자 셋과 양옆 기둥, 못 네 개"""
    im = Image.new("RGBA", SIZES["box"], INK)
    d = ImageDraw.Draw(im)
    d.rectangle((1, 1, 16, 10), fill=c["base"])
    for y in (1, 4, 8):
        d.line((1, y, 16, y), fill=c["light"])
    for y in (3, 7):
        d.line((1, y, 16, y), fill=c["dark"])
    for x in (1, 14):
        d.rectangle((x, 1, x + 2, 10), fill=c["dark"])
        d.line((x, 1, x, 10), fill=c["base"])
        for y in (2, 9):
            d.point((x + 1, y), fill=INK)
    return im


def lid(c: dict) -> Image.Image:
    """뚜껑. 가운데에 잎 하나"""
    im = Image.new("RGBA", SIZES["lid"])
    d = ImageDraw.Draw(im)
    d.rectangle((0, 2, 19, 5), fill=INK)
    d.rectangle((1, 3, 18, 4), fill=c["base"])
    d.line((1, 3, 18, 3), fill=c["light"])
    for xy, color in (((9, 1), "#3f8a34"), ((9, 2), "#3f8a34"), ((10, 1), "#7cc957"), ((11, 0), "#7cc957"), ((10, 0), "#5fae46"),
                      ((12, 0), "#3f8a34")):
        d.point(xy, fill=color)
    return im


def stone() -> Image.Image:
    im = Image.new("RGBA", SIZES["stone"])
    d = ImageDraw.Draw(im)
    shape = ((3, 13), (1, 11), (1, 8), (4, 4), (7, 2), (10, 3), (13, 6), (14, 9), (14, 12), (12, 13))
    d.polygon(shape, fill="#8f8a86", outline=INK)
    d.polygon(((3, 9), (5, 5), (8, 4), (9, 5), (6, 8)), fill="#b9b3ab")
    d.line((5, 5, 7, 4), fill="#dcd6cb")
    d.line((4, 12, 12, 12), fill="#6f6a68")
    d.line((11, 8, 13, 11), fill="#6f6a68")
    d.line((9, 8, 10, 10), fill="#6f6a68")
    return im


def clock() -> Image.Image:
    rows = ("  iiiii  ", " iwwwwwi ", "iwwwrwwwi", "iwwwrwwwi", "iwwwrrrwi", "iwwwwwwwi", "iwwwwwwsi", " iwwwssi ", "  iiiii  ")
    color = {"i": INK, "w": "#fff6dc", "r": "#c0392b", "s": "#e0c99a"}
    im = Image.new("RGBA", SIZES["clock"])
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != " ":
                im.putpixel((x, y), tuple(int(color[ch][i:i + 2], 16) for i in (1, 3, 5)) + (255,))
    return im


def outlined(im: Image.Image, color: str = INK) -> Image.Image:
    """바깥으로 1px 테두리를 두른 그림 (네 변이 1px 씩 커짐)"""
    alpha = Image.new("L", (im.width + 2, im.height + 2))
    alpha.paste(im.getchannel("A").point(lambda a: 255 if a else 0), (1, 1))
    out = Image.new("RGBA", alpha.size)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        out.paste(color, mask=ImageChops.offset(alpha, dx, dy))
    out.alpha_composite(im, (1, 1))
    return out


def icon() -> Image.Image:
    """작물이 가득 든 상자"""
    im = Image.new("RGBA", SIZES["icon"])
    for name, at in (("eggplant", (8, 0)), ("tangerine", (0, 5)), ("strawberry", (14, 5)), ("lemon", (8, 7))):
        im.alpha_composite(outlined(crop(name)), at)
    d = ImageDraw.Draw(im)
    d.rectangle((2, 18, 29, 31), fill=INK)
    d.rectangle((3, 19, 28, 30), fill=WOOD["base"])
    for y in (19, 23, 27):
        d.line((3, y, 28, y), fill=WOOD["light"])
    for y in (22, 26, 30):
        d.line((3, y, 28, y), fill=WOOD["dark"])
    for x in (3, 25):
        d.rectangle((x, 19, x + 3, 30), fill=WOOD["dark"])
        d.line((x, 19, x, 30), fill=WOOD["base"])
        for y in (20, 29):
            d.point((x + 2, y), fill=INK)
    return im


def honey(rgba: tuple) -> tuple:
    """청록 몸통 -> 꿀색 나무 (밝기는 그대로, 짙은 외곽선과 크림색 테는 둠)"""
    r, g, b, a = rgba
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if not a or v < 0.24 or not 0.3 < h < 0.72:
        return rgba
    r, g, b = colorsys.hsv_to_rgb(0.085 + 0.035 * v, min(1.0, 0.45 + 0.35 * (1 - v)), min(1.0, v * 1.22))
    return round(r * 255), round(g * 255), round(b * 255), a


def cabinet() -> Image.Image:
    im = Image.open(ROOT / "resources" / "arcade" / "word_rain" / "cabinet.png").convert("RGBA")
    im.putdata([honey(px) for px in im.getdata()])
    d = ImageDraw.Draw(im)
    d.rectangle((15, 8, 45, 17), fill="#7a2f2a")                    # 간판: 작물 둘 사이의 10
    d.line((15, 8, 45, 8), fill="#9c4238")
    for i, ch in enumerate("10"):
        for y, row in enumerate(DIGITS[ch]):
            for x, on in enumerate(row):
                if on == "1":
                    d.rectangle((26 + i * 5 + x, 10 + y, 26 + i * 5 + x, 10 + y), fill="#ffe27a")
    small = {n: crop(n).resize((8, 8), Image.NEAREST) for n in ("strawberry", "lemon", "tangerine", "kiwi", "peach", "blueberry")}
    im.alpha_composite(small["strawberry"], (16, 9))
    im.alpha_composite(small["lemon"], (37, 9))
    d.rectangle((19, 23, 43, 41), fill="#e3cd98")                   # 화면: 작물 칸과 초록 네모
    names = ("tangerine", "strawberry", "kiwi", "peach", "lemon", "blueberry")
    for y in range(2):
        for x in range(3):
            if (x + y) % 2:
                d.rectangle((19 + x * 8, 24 + y * 9, 26 + x * 8, 32 + y * 9), fill="#f0dfb4")
            im.alpha_composite(small[names[y * 3 + x]], (19 + x * 8, 24 + y * 9))
    d.rectangle((26, 23, 43, 32), outline="#3f8a34")
    d.rectangle((13, 60, 41, 71), fill=WOOD["dark"])                # 앞판: 나무 상자
    for y in (60, 64, 68):
        d.line((13, y, 41, y), fill=WOOD["light"])
        d.rectangle((13, y + 1, 41, y + 2), fill=WOOD["base"])
    for x in (15, 38):
        d.rectangle((x, 60, x + 1, 71), fill="#7d5231")
        for y in (62, 69):
            d.point((x, y), fill="#fbe08a")
    return im


def main(argv: list[str]) -> int:
    art = {"box": box(WOOD), "lid": lid(WOOD), "box_gold": box(GOLD), "lid_gold": lid(GOLD), "stone": stone(), "clock": clock(),
           "icon": icon(), "cabinet": cabinet()}
    bad = 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name, im in art.items():
        path = OUT / f"{name}.png"
        if im.size != SIZES[name] or not set(im.getchannel("A").getdata()) <= {0, 255}:
            print(f"규격이 다름: {name} {im.size}")
            bad += 1
        if "--check" not in argv:
            im.save(path, optimize=True)
        elif not path.exists() or Image.open(path).convert("RGBA").tobytes() != im.tobytes():
            print(f"파일이 코드와 다름: {path}")
            bad += 1
    print("문제 없음" if not bad else f"{bad}개 문제")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
