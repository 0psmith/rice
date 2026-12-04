"""쌀먹 Qt - 그림 불러오기. Tk 버전의 get_image / crop_image / gif_frames 자리입니다.
작물 그림은 core.content.crop_file 이 찾은 파일(내장 resources/images 또는 받아 둔 서버 작물 그림)을 씁니다.
서버 콘텐츠가 바뀌면 clear() 로 캐시를 비웁니다 (ui/content_sync.py)."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QMovie, QPixmap

from ssalmeok.core import content
from ssalmeok.paths import resource_path
from ssalmeok.ui.theme.consts import FIRE_GIF, IMG_DIR, MOUSE_GIF

_pixmaps = {}
_crops = {}             # (파일 경로, 크기) -> QPixmap 또는 None
_movies = {}


def clear():
    """작물 그림 캐시를 비웁니다 (서버 콘텐츠가 바뀐 뒤)"""
    _crops.clear()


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
