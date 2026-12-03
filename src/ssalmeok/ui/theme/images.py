"""쌀먹 Qt - 그림 불러오기. Tk 버전의 get_image / crop_image / gif_frames 자리입니다."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QMovie, QPixmap

from ssalmeok.paths import resource_path
from ssalmeok.ui.theme.consts import CROP_IMG, FIRE_GIF, IMG_DIR, MOUSE_GIF, STAGE_IMG

_pixmaps = {}
_movies = {}


def get_pixmap(fname, size):
    """images 폴더의 PNG를 size 크기로 불러옵니다. 없거나 읽을 수 없으면 None.
    크기가 다르면 비율을 지키며 도트가 흐려지지 않게(FastTransformation) 맞춥니다."""
    key = (fname, size)
    if key in _pixmaps:
        return _pixmaps[key]
    pm = None
    try:
        path = resource_path(os.path.join(IMG_DIR, fname + ".png"))
        if os.path.exists(path):
            pm = QPixmap(path)
            if pm.isNull():
                pm = None
            elif pm.width() != size:
                pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)
    except Exception:
        pm = None
    _pixmaps[key] = pm
    return pm


def crop_pixmap(crop_name, stage, size):
    base = CROP_IMG.get(crop_name)
    if base is None:
        return None
    return get_pixmap(STAGE_IMG[stage].format(c=base), size)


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
