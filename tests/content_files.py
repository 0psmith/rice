"""서버 콘텐츠 테스트용 파일 만들기: 진짜로 읽히는 단색 PNG (표준 라이브러리만), 글꼴 파일(내장 글꼴 복사),
서버 콘텐츠 표 되돌리기. 진짜 서버와 진짜 저장 폴더는 쓰지 않습니다."""
import os
import struct
import zlib

from ssalmeok.core import content
from ssalmeok.paths import resource_path

FONT_FILE = resource_path(os.path.join("fonts", "DoHyeon-Regular.ttf"))     # 'Do Hyeon' 글꼴


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def make_png(w, h, rgb=(255, 0, 0)):
    """w x h 단색 PNG (RGB 8비트, Qt 로 열림)"""
    row = b"\x00" + bytes(rgb) * w
    raw = zlib.compress(row * h, 9)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + _chunk(b"IDAT", raw) + _chunk(b"IEND", b""))


def font_bytes():
    with open(FONT_FILE, "rb") as f:
        return f.read()


def sheet_files(rgb=(255, 0, 0), frames=1):
    """스킨·효과 그림 두 칸 (기본 1008x400 x 프레임 수, 미니 216x216 x 프레임 수)"""
    return {"normal": make_png(1008 * frames, 400, rgb), "mini": make_png(216 * frames, 216, rgb)}


def crop_files(rgb=(0, 0, 255), size=32):
    return {s: make_png(size, size, rgb) for s in ("seed", "growing", "harvest")}


def skin_data(name="네온", price=500, base="green"):
    d = content.bundled_item("skin", base)["data"]
    return dict(d, name=name, price=price, colors=dict(d["colors"]))


def crop_data(name="블루베리", unlock=1, price=100, steps=(10, 20, 30), levels=((50, 0), (60, 100))):
    return {"name": name, "unlock": unlock, "price": price, "steps": list(steps), "levels": [list(x) for x in levels]}


def font_data(name="서버 도현", price=10, family="Do Hyeon"):
    return {"name": name, "price": price, "family": family, "pixel": None, "scale": 1.0, "bold": False}


def effect_data(name="서버 비", price=300, fps=5):
    return {"name": name, "price": price, "fps": fps, "group": "weather"}


def restore_content():
    """서버 콘텐츠를 뺀 내장 표로 되돌립니다 (테스트 끝에)"""
    content.apply_server([])
