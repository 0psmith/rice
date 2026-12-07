"""쌀먹 Qt - 스킨 배경 그림. skins 폴더의 시트(프레임을 가로로 이어 붙인 그림)를 읽어 창 크기에 맞춰 줍니다.
  skins 폴더의 <스킨id>_normal_sheet.png : 기본 화면 (프레임 1008 x 400 비율) / <스킨id>_mini_sheet.png : 미니 화면 (216 x 216)
프레임 수는 시트의 가로/세로 비율로 자동 계산합니다. 맞춤: 비율 유지 + 넘치는 부분은 가운데 기준으로 자름.
파일이 없거나 못 읽으면 그 화면은 단색 배경입니다. 순수 계산(frame_count, cover_rect)은 화면 없이 테스트할 수 있습니다.
창 크기로 맞춘 프레임은 캐시해 둡니다. 기본 화면 그림 하나가 10MB가 넘어서, 오래 안 쓴 것부터 지우는 LRU로 크기를 묶고
지금 그리는 그림(pin으로 알려 준 것)은 지우지 않습니다.
시트 파일은 core.content.file_of 가 찾습니다 (내장 resources/ 또는 받아 둔 서버 콘텐츠). 서버 콘텐츠가 바뀌면 ART.clear()."""
import os
from collections import OrderedDict

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage, QImageReader, QPixmap

from ssalmeok.core import content
from ssalmeok.ui.theme.consts import ART_CACHE_BYTES, ART_MINI_ASPECT, ART_NORMAL_ASPECT, EFFECT_DIR, SKIN_DIR

KINDS = ("normal", "mini")
KIND_ASPECT = {"normal": ART_NORMAL_ASPECT, "mini": ART_MINI_ASPECT}


def frame_count(w, h, aspect):
    """시트(w x h)가 프레임 몇 장인지: 프레임 하나의 가로/세로 비율이 aspect 라고 보고 셉니다 (최소 1)."""
    if w <= 0 or h <= 0 or aspect <= 0:
        return 1
    return max(1, round(w / (h * aspect)))


def cover_rect(fw, fh, tw, th):
    """프레임(fw x fh)에서 목표(tw x th) 비율이 되도록 가운데 기준으로 잘라 낸 영역 (x, y, 너비, 높이)."""
    if fw <= 0 or fh <= 0 or tw <= 0 or th <= 0:
        return (0, 0, max(fw, 0), max(fh, 0))
    if fw * th >= fh * tw:                  # 프레임이 목표보다 넓음 → 좌우를 자름
        w = max(1, min(fw, round(fh * tw / th)))
        return ((fw - w) // 2, 0, w, fh)
    h = max(1, min(fh, round(fw * th / tw)))     # 더 길쭉함 → 위아래를 자름
    return (0, (fh - h) // 2, fw, h)


def effect_folder(effect):
    """효과(core.balance.cosmetics.EFFECTS 항목)의 캐시 구역 이름: effects\\<folder> (folder가 없으면 묶음 이름).
    skins 가 아니면 효과로 봅니다 (sheet_path). 파일 자리는 core.content 가 정함"""
    return os.path.join(EFFECT_DIR, effect.get("folder") or effect.get("group", ""))


def sheet_path(skin_id, kind, folder=SKIN_DIR):
    """시트 파일 경로 (core.content.file_of: 내장 그림 또는 받아 둔 서버 그림). 없으면 None.
    folder 가 skins 면 스킨, 그 밖(effects\\<묶음>)이면 효과의 그림."""
    return content.file_of("skin" if folder == SKIN_DIR else "effect", skin_id, kind)


def frame_key(skin_id, kind, tw, th, folder=SKIN_DIR):
    """캐시 열쇠 (frames 와 pin 이 같이 씀)"""
    return (folder, skin_id, kind, tw, th)


def pixmaps_bytes(pixmaps):
    """그림 목록이 차지하는 메모리 (대략, 바이트)"""
    return sum(pm.width() * pm.height() * max(1, pm.depth()) // 8 for pm in pixmaps)


class SkinArt:
    """스킨 배경과 효과의 시트를 읽어 창 크기에 맞춘 프레임으로 돌려줍니다 (folder로 skins / effects\\<묶음> 구분)."""

    def __init__(self, max_bytes=ART_CACHE_BYTES):
        self.scaled = OrderedDict()     # (폴더, id, 종류, 너비, 높이) -> [QPixmap]. 오래 안 쓴 것이 앞
        self.sizes = {}                 # 같은 열쇠 -> 바이트
        self.bytes = 0                  # scaled 전체 바이트
        self.max_bytes = max_bytes      # 이보다 커지면 오래 안 쓴 것부터 지움 (pin 한 것과 방금 만든 것은 빼고)
        self.pinned = {}                # 이름 -> 지금 그리는 그림의 열쇠들 (예: 'backdrop' -> 배경 + 효과)
        self.counts = {}     # (폴더, id, 종류) -> 프레임 수 (0이면 그림 없음)
        self.thumbs = {}     # (스킨, 너비, 높이) 또는 (폴더, id, 너비, 높이, 종류들) -> 첫 프레임 QPixmap 또는 None

    def clear(self):
        """모든 캐시를 비웁니다 (서버 콘텐츠로 그림이 바뀌었을 때, ui/content_sync.py). pin 은 그대로"""
        self.scaled.clear()
        self.sizes.clear()
        self.bytes = 0
        self.counts.clear()
        self.thumbs.clear()

    def count(self, skin_id, kind, folder=SKIN_DIR):
        """프레임 수. 그림이 없거나 못 읽으면 0. (그림 크기만 읽음)"""
        key = (folder, skin_id, kind)
        if key not in self.counts:
            n = 0
            try:
                path = sheet_path(skin_id, kind, folder)
                if path:
                    size = QImageReader(path).size()
                    if size.isValid() and size.width() > 0 and size.height() > 0:
                        n = frame_count(size.width(), size.height(), KIND_ASPECT[kind])
            except Exception:
                n = 0
            self.counts[key] = n
        return self.counts[key]

    def has_art(self, skin_id):
        return any(self.count(skin_id, k) > 0 for k in KINDS)

    def pin(self, name, keys):
        """name(그리는 쪽)이 지금 쓰는 그림 열쇠들을 알려 줍니다. 이 그림들은 캐시를 줄일 때 지우지 않습니다."""
        self.pinned[name] = frozenset(keys)

    def frames(self, skin_id, kind, tw, th, folder=SKIN_DIR):
        """창 크기(tw x th)에 맞춘 프레임 그림 목록. 그림이 없으면 []. (시트는 만들 때만 읽고 보관하지 않음)"""
        key = frame_key(skin_id, kind, tw, th, folder)
        if key in self.scaled:
            self.scaled.move_to_end(key)
            return self.scaled[key]
        out = self.build(skin_id, kind, tw, th, folder)
        self.scaled[key] = out
        self.sizes[key] = pixmaps_bytes(out)
        self.bytes += self.sizes[key]
        self.trim(keep=key)
        return out

    def trim(self, keep=None):
        """캐시가 max_bytes 를 넘으면 오래 안 쓴 것부터 지웁니다. keep 과 pin 한 그림은 남깁니다."""
        if self.bytes <= self.max_bytes:
            return
        held = set().union(*self.pinned.values()) if self.pinned else set()
        for k in list(self.scaled):
            if self.bytes <= self.max_bytes:
                break
            if k == keep or k in held:
                continue
            del self.scaled[k]
            self.bytes -= self.sizes.pop(k, 0)

    def build(self, skin_id, kind, tw, th, folder=SKIN_DIR):
        """시트를 읽어 창 크기(tw x th)에 맞춘 프레임 목록을 만듭니다 (캐시 없이). 그림이 없으면 []."""
        out = []
        try:
            path = sheet_path(skin_id, kind, folder) if (tw > 0 and th > 0 and self.count(skin_id, kind, folder) > 0) else None
            img = QImage(path) if path else None
            if img is not None and not img.isNull():
                n = frame_count(img.width(), img.height(), KIND_ASPECT[kind])
                fw, fh = img.width() // n, img.height()
                x, y, w, h = cover_rect(fw, fh, tw, th)
                for i in range(n):
                    part = img.copy(i * fw + x, y, w, h)
                    if part.width() != tw or part.height() != th:
                        part = part.scaled(tw, th, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                    out.append(QPixmap.fromImage(part))
        except Exception:
            out = []
        return out

    def thumb(self, skin_id, w, h):
        """상점 목록용 썸네일 (기본 화면 그림의 첫 프레임, 없으면 미니). 그림이 없으면 None."""
        return self.first_frame(skin_id, w, h)

    def mini_thumb(self, item_id, size, folder=SKIN_DIR):
        """도감 칸용 그림 (미니 화면 그림의 첫 프레임, 없으면 기본 화면 그림, size x size). 효과면 folder 에 effect_folder. 없으면 None"""
        return self.first_frame(item_id, size, size, folder, ("mini", "normal"))

    def first_frame(self, skin_id, w, h, folder=SKIN_DIR, kinds=KINDS):
        """시트의 첫 프레임만 읽어 w x h 로 맞춘 그림 (kinds 순서로 있는 시트). 그림이 없으면 None. 캐시는 clear() 가 비움"""
        key = (skin_id, w, h) if folder == SKIN_DIR and kinds == KINDS else (folder, skin_id, w, h, tuple(kinds))
        if key in self.thumbs:
            return self.thumbs[key]
        pm = None
        try:
            for kind in kinds:
                path = sheet_path(skin_id, kind, folder)
                if not path:
                    continue
                rd = QImageReader(path)
                size = rd.size()
                if not size.isValid():
                    continue
                n = frame_count(size.width(), size.height(), KIND_ASPECT[kind])
                rd.setClipRect(QRect(0, 0, size.width() // n, size.height()))
                img = rd.read()
                if img.isNull():
                    continue
                x, y, cw, ch = cover_rect(img.width(), img.height(), w, h)
                pm = QPixmap.fromImage(img.copy(x, y, cw, ch).scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
                break
        except Exception:
            pm = None
        self.thumbs[key] = pm
        return pm


ART = SkinArt()
