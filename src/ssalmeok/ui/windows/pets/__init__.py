"""쌀먹 Qt - 펫 관리 화면 (목록, 끌어다 놓는 편집기, 미리보기). exe 에 들어갑니다.
- 배포 앱: open_pet_manager(main_window, ctl, ServerPetStore(...)) 로 펫 관리 창을 엶 (서버에 저장)
- 디버그 창(ui/debug/)의 펫 탭도 같은 PetTab 을 LocalPetStore(resources/animals)로 씀"""
from ssalmeok.ui.windows.pets.editor import PetTab  # noqa: F401
from ssalmeok.ui.windows.pets.window import PetManagerWindow, open_pet_manager, pets_css  # noqa: F401
