"""웹 홈 화면 아이콘 만들기 (iOS apple-touch-icon, Android maskable).

원본은 PC 앱 아이콘 resources/icon.ico 의 256px 그림입니다(32x32 도트를 8배로 키운 것).
도트를 32x32 로 되돌린 뒤 정수 배로만 키워(가장 가까운 점) 흐리지 않게 하고, 바탕색 #141a10 위 가운데에 둡니다.
  - apple-touch-icon.png 180x180: iOS 는 투명한 곳을 검게 칠하므로 바탕을 채움 (도트 5배 = 160px)
  - icon-maskable-192.png / icon-maskable-512.png: Android 가 원·둥근 사각형 등으로 잘라도 그림이 남게
    가운데 지름 80% 원(안전 영역) 안에 들어가는 크기 (192 -> 3배 96px, 512 -> 9배 288px)

다시 만들기 (저장소 맨 위에서):  uv run --with pillow python web/scripts/make_icons.py
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "resources" / "icon.ico"
OUT = ROOT / "web" / "public"
BG = (0x14, 0x1A, 0x10, 255)
GRID = 32


def dots() -> Image.Image:
    """icon.ico 256px 를 32x32 도트로 (칸 가운데 점을 읽음)"""
    ico = Image.open(SRC)
    ico.size = (256, 256)
    big = ico.convert("RGBA")
    cell = 256 // GRID
    small = Image.new("RGBA", (GRID, GRID))
    for x in range(GRID):
        for y in range(GRID):
            small.putpixel((x, y), big.getpixel((x * cell + cell // 2, y * cell + cell // 2)))
    if small.resize((256, 256), Image.NEAREST).tobytes() != big.tobytes():
        raise SystemExit("icon.ico 256px 가 32x32 도트를 8배로 키운 그림이 아니에요")
    return small


def make(size: int, scale: int, name: str) -> None:
    art = dots().resize((GRID * scale, GRID * scale), Image.NEAREST)
    canvas = Image.new("RGBA", (size, size), BG)
    pos = (size - art.width) // 2
    canvas.alpha_composite(art, (pos, pos))
    canvas.convert("RGB").save(OUT / name, optimize=True)
    print(f"{name}: {size}x{size}, 도트 {scale}배")


if __name__ == "__main__":
    make(180, 5, "apple-touch-icon.png")
    make(192, 3, "icon-maskable-192.png")
    make(512, 9, "icon-maskable-512.png")
