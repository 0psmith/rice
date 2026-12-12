"""쌀먹 Qt - 콘텐츠 관리 창의 작은 미리보기 그림: 스킨·효과 시트의 썸네일 프레임(thumb_frame, 기본 첫 프레임), 작물 그림(작으면 정수 배로 또렷하게),
테두리 그림(비율 유지, 가까운 픽셀),
스킨 색 견본. 시트는 게임과 같은 규칙(ui/theme/skinart 의 frame_count, cover_rect)으로 첫 프레임만 읽습니다
(큰 시트도 그 프레임만 잘라 읽어서 가벼움). 그림은 (경로, 고친 시각, 크기)로 캐시합니다."""
import os

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImageReader, QPainter, QPen, QPixmap

from ssalmeok.core import content as C
from ssalmeok.ui.theme.skinart import cover_rect, frame_count
from ssalmeok.ui.windows.pets.frames import fit

_frames = {}                    # (경로, 고친 시각, 크기, 칸, 프레임 번호) -> 프레임 QImage (못 읽으면 None)


def _key(path, slot, frame=1):
    try:
        st = os.stat(path)
    except (OSError, TypeError, ValueError):
        return None
    return os.path.normcase(os.path.abspath(path)), st.st_mtime_ns, st.st_size, slot, frame


def first_frame(path, slot, frame=1):
    """시트 그림(스킨·효과 normal/mini)의 frame 번째(1부터, 시트보다 크면 마지막) 프레임 QImage, 못 읽으면 None"""
    key = _key(path, slot, frame)
    if key is None:
        return None
    if key in _frames:
        return _frames[key]
    img = None
    try:
        rd = QImageReader(path)
        size = rd.size()
        if size.isValid():
            aspect = C.NORMAL_W / C.NORMAL_H if slot == "normal" else C.MINI_W / C.MINI_H
            n = frame_count(size.width(), size.height(), aspect)
            fw = size.width() // n
            rd.setClipRect(QRect((C.clamp_frame(frame, n) - 1) * fw, 0, fw, size.height()))
            got = rd.read()
            img = None if got.isNull() else got
    except Exception:
        img = None
    _frames[key] = img
    return img


def sheet_thumb(path, slot, w, h, bg="#000000", frame=1):
    """시트의 썸네일 프레임(frame 번째)을 w x h 에 가득 채운 그림 (가운데 기준으로 자름). 그림이 없으면 bg 만 칠한 그림"""
    pm = QPixmap(w, h)
    pm.fill(QColor(bg))
    img = first_frame(path, slot, frame) if path else None
    if img is not None:
        x, y, cw, ch = cover_rect(img.width(), img.height(), w, h)
        p = QPainter(pm)
        try:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRect(0, 0, w, h), img.copy(x, y, cw, ch))
        finally:
            p.end()
    return pm


def image_fit(path, box):
    """작물 그림을 box x box 안에 (작으면 정수 배로 키워 도트가 흐려지지 않게). 못 읽으면 None"""
    if not path:
        return None
    pm = QPixmap(path)
    return None if pm.isNull() else fit(pm, box)


def frame_fit(path, w, h):
    """테두리 그림을 w x h 안에 (비율 유지, 가까운 픽셀로 줄여 도트가 흐려지지 않게). 못 읽으면 None"""
    if not path:
        return None
    pm = QPixmap(path)
    return None if pm.isNull() else pm.scaled(w, h, Qt.KeepAspectRatio, Qt.FastTransformation)


def skin_thumb(colors, path, w, h, frame=1):
    """스킨 미리보기: 기본 화면 그림이 있으면 썸네일 프레임, 없으면 색으로 그린 작은 화면 (바탕·카드·강조·글자)"""
    colors = colors or {}

    def col(k, d="#000000"):
        c = QColor(colors.get(k) or d)
        return c if c.isValid() else QColor(d)

    if path and first_frame(path, "normal", frame) is not None:
        return sheet_thumb(path, "normal", w, h, colors.get("BG") or "#000000", frame)
    pm = QPixmap(w, h)
    pm.fill(col("BG"))
    p = QPainter(pm)
    try:
        p.setRenderHint(QPainter.Antialiasing)
        cw, ch = w * 0.42, h * 0.62                         # 카드 하나
        rect = QRectF(w * 0.08, h * 0.19, cw, ch)
        p.setPen(QPen(col("LINE"), 1))
        p.setBrush(col("PANEL"))
        p.drawRoundedRect(rect, 3, 3)
        p.setPen(Qt.NoPen)
        p.setBrush(col("TEXT"))
        p.drawRect(QRectF(rect.x() + 4, rect.y() + 4, cw * 0.6, 3))
        p.setBrush(col("GOLD"))
        p.drawRect(QRectF(rect.x() + 4, rect.y() + 10, cw * 0.4, 3))
        p.setBrush(col("HOT"))
        p.drawRoundedRect(QRectF(rect.x() + 4, rect.bottom() - 9, cw - 8, 6), 2, 2)
        p.setBrush(col("HOT"))
        p.drawRoundedRect(QRectF(w * 0.58, h * 0.30, w * 0.34, h * 0.26), 3, 3)
        p.setBrush(col("ON_HOT"))
        p.drawRect(QRectF(w * 0.63, h * 0.41, w * 0.24, 2))
        p.setBrush(col("SUB"))
        p.drawRect(QRectF(w * 0.58, h * 0.68, w * 0.30, 2))
    finally:
        p.end()
    return pm
