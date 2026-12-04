"""쌀먹 Qt - 펫 화면 (목록, 끌어다 놓는 편집기, 미리보기). exe 에 들어갑니다.
- 배포 앱: 콘텐츠 관리 창(ui/windows/content/)의 펫 탭이 PetTab 을 ServerPetStore(서버에 저장)로 씀 (관리자·주인만)
- 디버그 창(ui/debug/)의 펫 탭도 같은 PetTab 을 LocalPetStore(resources/animals)로 씀"""
from ssalmeok.ui.windows.pets.editor import PetTab  # noqa: F401
from ssalmeok.ui.windows.pets.window import pets_css  # noqa: F401
