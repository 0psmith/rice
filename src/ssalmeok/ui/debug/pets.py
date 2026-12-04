"""쌀먹 디버그 - 펫 탭: resources/animals 를 직접 고치는 펫 목록과 편집기.
화면(목록, 끌어다 놓는 편집기)은 콘텐츠 관리 창의 펫 탭과 같은 ui/windows/pets/ 의 것을 쓰고,
저장할 곳만 devtools.pets.LocalPetStore(animals.json 과 resources/animals 폴더)로 줍니다.
고친 뒤에는 DebugWindow.animals_changed 가 동물 목록을 다시 읽고 그림 캐시를 비운 뒤 모든 화면을 다시 그리게 합니다."""
from PySide6.QtCore import QFile

from ssalmeok.core.animals import ANIMAL_DIR
from ssalmeok.devtools.pets import LocalPetStore
from ssalmeok.paths import resource_path
from ssalmeok.ui.windows.pets import editor as _editor
from ssalmeok.ui.windows.pets.editor import (ITEM_MIME, LIST_H, PREVIEW, QUEUE_COLS, QUEUE_H, SLOT_PREVIEW,  # noqa: F401
                                             TAB_W, TILE_PREVIEW, PetEditor, PetList, QueueArea, SlotBox, Tile)


def animals_root():
    """펫 폴더. 소스로 실행할 때는 프로젝트의 resources/animals (테스트는 이 함수를 바꿔 임시 폴더로)."""
    return resource_path(ANIMAL_DIR)


def trash(path):
    """폴더를 휴지통으로 (성공하면 True)"""
    return bool(QFile.moveToTrash(path))


def make_store():
    """디버그 창의 저장할 곳. 폴더와 휴지통 함수는 부를 때마다 이 모듈에서 찾습니다 (테스트가 바꿔 끼울 수 있게)."""
    return LocalPetStore(lambda: animals_root(), lambda p: trash(p))


class PetTab(_editor.PetTab):
    """디버그 창의 펫 탭. dw: DebugWindow (game, animals_changed)"""

    def __init__(self, dw):
        super().__init__(dw, make_store())
        self.dw = dw
