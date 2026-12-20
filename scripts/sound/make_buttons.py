"""오락실 맵의 소리 버튼 그림 만들기: resources/images/btn_sound_{on,off}(_pressed).png (16px 도트, 이슈 #299)

다른 도트 버튼(btn_mail 등)과 같은 판(짙은 갈색 테두리, 크림 바탕, 위 흰 빛, 아래 그림자)에 스피커를 그립니다.
켜짐은 초록 소리 물결, 꺼짐은 빨간 X. 누른 모양은 판이 두 줄 내려가고 바탕이 조금 어둡습니다.

    uv run python scripts/sound/make_buttons.py"""
import os

from PySide6.QtGui import QColor, QImage

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "resources", "images")
COLORS = {"A": 0x3C2622, "B": 0xFFFFFF, "C": 0xF6ECCD, "H": 0xAA9164, "P": 0xE2D4B0,
          "D": 0x403D35, "G": 0x4FA83D, "R": 0xAC3232}

NORMAL = ["..AAAAAAAAAAAA..", ".ABBBBBBBBBBBBA."] + ["AB" + "C" * 13 + "A"] * 10 + \
         [".ACCCCCCCCCCCCA.", "AHHHHHHHHHHHHHHA", ".AHHHHHHHHHHHHA.", "..AAAAAAAAAAAA.."]
PRESSED = ["." * 16] * 2 + ["..AAAAAAAAAAAA..", ".APPPPPPPPPPPPA."] + ["A" + "P" * 14 + "A"] * 10 + \
          [".APPPPPPPPPPPPA.", "..AAAAAAAAAAAA.."]

GLYPHS = {
    "on": ["...D....G.",
           "..DD..G..G",
           "DDDD...G.G",
           "DDDD...G.G",
           "DDDD...G.G",
           "DDDD...G.G",
           "..DD..G..G",
           "...D....G."],
    "off": ["...D......",
            "..DD......",
            "DDDD..R..R",
            "DDDD...RR.",
            "DDDD...RR.",
            "DDDD..R..R",
            "..DD......",
            "...D......"],
}
X0, Y0 = 3, 4               # 스피커 왼쪽 위 (누른 모양은 두 줄 아래)


def image(plate, glyph, y0):
    rows = [list(r) for r in plate]
    for y, line in enumerate(glyph):
        for x, ch in enumerate(line):
            if ch != ".":
                rows[y0 + y][X0 + x] = ch
    img = QImage(16, 16, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    for y, line in enumerate(rows):
        for x, ch in enumerate(line):
            if ch != ".":
                img.setPixelColor(x, y, QColor(COLORS[ch]))
    return img


def main():
    for state, glyph in GLYPHS.items():
        for suffix, plate, y0 in (("", NORMAL, Y0), ("_pressed", PRESSED, Y0 + 2)):
            path = os.path.normpath(os.path.join(OUT, f"btn_sound_{state}{suffix}.png"))
            assert image(plate, glyph, y0).save(path), path
            print(path)


if __name__ == "__main__":
    main()
