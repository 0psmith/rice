"""쌀먹 Qt - 그림 불러오기. Tk 버전의 get_image / crop_image / gif_frames 자리입니다.
작물 그림은 core.content.crop_file 이 찾은 파일(내장 resources/images 또는 받아 둔 서버 작물 그림)을 씁니다.
테두리 그림(이슈 #222)은 core.content.file_of("frame", id, "frame") 의 받아 둔 서버 파일을 씁니다 (frame_pixmap).
도감 칸은 등록한 도감 그림(칸 "thumb", 이슈 #266)이 있으면 그것을, 없으면 테두리 그림을 줄여 씁니다 (frame_thumb).
서버 콘텐츠가 바뀌면 clear() 로 캐시를 비웁니다 (ui/content_sync.py)."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QMovie, QPixmap

from ssalmeok.core import content
from ssalmeok.paths import resource_path
from ssalmeok.ui.theme.consts import FIRE_GIF, IMG_DIR, MOUSE_GIF

_pixmaps = {}
_crops = {}             # (파일 경로, 크기) -> QPixmap 또는 None
_movies = {}
_icons = {}
ICON_SIZES = (16, 20, 24, 28, 32, 40, 48, 64)      # 우클릭 메뉴 그림: 화면 배율 100~400% 의 실제 점 수
_frames = {}            # (파일 경로, 고친 시각, 가로, 세로, 비율 유지) -> QPixmap 또는 None


def clear():
    """작물·테두리 그림 캐시를 비웁니다 (서버 콘텐츠가 바뀐 뒤)"""
    _crops.clear()
    _frames.clear()


def frame_thumb(frame_id, size):
    """도감에 보일 테두리 그림: 등록한 도감 그림(원래 도트 크기 FRAME_THUMB), 없거나 못 읽으면 테두리 그림을 size 안에 줄인 것"""
    n = content.FRAME_THUMB
    return frame_pixmap(frame_id, n, n, keep=True, slot="thumb") or frame_pixmap(frame_id, size, size, keep=True)


def frame_pixmap(frame_id, w, h, keep=False, slot="frame"):
    """테두리 그림을 w x h 로 (가까운 픽셀로 늘이거나 줄여 도트가 흐려지지 않게). keep 이면 비율을 지켜 그 안에 맞춤 (썸네일).
    모르는 테두리이거나 파일이 없으면(아직 못 받음) None"""
    path = content.file_of("frame", frame_id, slot) if isinstance(frame_id, str) and frame_id else None
    if path is None or w <= 0 or h <= 0:
        return None
    try:
        key = (path, os.stat(path).st_mtime_ns, int(w), int(h), bool(keep))
    except OSError:
        return None
    if key not in _frames:
        pm = None
        try:
            src = QPixmap(path)
            if not src.isNull():
                pm = src.scaled(int(w), int(h), Qt.KeepAspectRatio if keep else Qt.IgnoreAspectRatio,
                                Qt.FastTransformation)
        except Exception:
            pm = None
        _frames[key] = pm
    return _frames[key]


def _load(path, size):
    """파일을 size 크기로 (비율 유지, 도트가 흐려지지 않게). 없거나 못 읽으면 None"""
    try:
        if path and os.path.exists(path):
            pm = QPixmap(path)
            if pm.isNull():
                return None
            if pm.width() != size:
                pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)
            return pm
    except Exception:
        pass
    return None


def get_pixmap(fname, size):
    """images 폴더의 PNG를 size 크기로 불러옵니다. 없거나 읽을 수 없으면 None.
    크기가 다르면 비율을 지키며 도트가 흐려지지 않게(FastTransformation) 맞춥니다."""
    key = (fname, size)
    if key in _pixmaps:
        return _pixmaps[key]
    pm = _load(resource_path(os.path.join(IMG_DIR, fname + ".png")), size)
    _pixmaps[key] = pm
    return pm


def menu_icon(name):
    """메뉴 글자 왼쪽 그림 (images/icon_<이름>.png). QIcon 은 작은 그림을 키우지 않고 큰 그림은 흐리게 줄이므로
    배율마다 쓸 크기를 도트 그대로 미리 넣습니다. 그림이 없으면 빈 아이콘"""
    if name not in _icons:
        icon = QIcon()
        for size in ICON_SIZES:
            pm = get_pixmap("icon_" + name, size)
            if pm is not None:
                icon.addPixmap(pm)
        _icons[name] = icon
    return _icons[name]


def crop_pixmap(crop_name, stage, size):
    """작물(이름)의 단계(0~3) 그림. 모르는 작물이거나 그림이 없으면 None"""
    path = content.crop_file(crop_name, stage)
    if path is None:
        return None
    key = (path, size)
    if key not in _crops:
        _crops[key] = _load(path, size)
    return _crops[key]


def get_movie(kind):
    """부스트 GIF (kind: 'crop' / 'level'). 파일이 없으면 None. 종류마다 한 번만 만듭니다."""
    if kind in _movies:
        return _movies[kind]
    mv = None
    try:
        path = resource_path(os.path.join(IMG_DIR, FIRE_GIF if kind == "crop" else MOUSE_GIF))
        if os.path.exists(path):
            mv = QMovie(path)
            if not mv.isValid():
                mv = None
            else:
                mv.setCacheMode(QMovie.CacheAll)
    except Exception:
        mv = None
    _movies[kind] = mv
    return mv
