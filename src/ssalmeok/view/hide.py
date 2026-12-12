"""쌀먹 - 기본 화면 숨기기 설정 (화면 없이 계산만, 이슈 #223). 설정 창 일반 탭과 MainWindow 가 같이 씁니다.

창 설정(컴퓨터마다 다름):
- hide_crops: 기본 화면에서 작물 칸(카드 영역과 아래 막대)을 숨김. 자동 수확을 산 뒤에만 켤 수 있고(미니의 mini_crops 와 같은 규칙),
  숨겨도 창 크기는 그대로라 그 자리가 비어 보입니다. 자동 수확이 없으면 켜 둔 값이 있어도 숨기지 않습니다.
- hide_topbar: 기본 화면 상단 바(레벨·코인·보석·횟수·메뉴 버튼)를 숨김. 메뉴는 우클릭 메뉴로 엽니다. 작물 숨기기와 같이 그 자리를 비워 둘 뿐 창 높이는 그대로입니다."""
CROPS_KEY = "hide_crops"
TOPBAR_KEY = "hide_topbar"

CROPS_NAME = "기본 화면에서 작물 숨기기"
CROPS_DESC = "켜면 기본 화면의 작물 칸이 사라져요 (수확은 자동으로 계속 · 창 크기는 그대로)"
CROPS_LOCKED = "자동 수확을 사면 쓸 수 있어요"
TOPBAR_NAME = "상단 메뉴 숨기기"
TOPBAR_DESC = "켜면 기본 화면 맨 위의 레벨·코인·메뉴 버튼 줄이 사라져요 (창 크기는 그대로 · 메뉴는 우클릭 메뉴에서 열어요)"


def crops_can_hide(farm):
    """기본 화면 작물 칸은 자동 수확이 있을 때만 숨길 수 있음 (미니와 같은 규칙)"""
    return bool(farm.get("auto"))


def crops_hidden(settings, farm):
    """기본 화면 작물 칸을 지금 숨기는지"""
    return crops_can_hide(farm) and settings.get(CROPS_KEY, False) is True


def topbar_hidden(settings):
    """기본 화면 상단 바를 지금 숨기는지"""
    return settings.get(TOPBAR_KEY, False) is True


def crops_desc(farm):
    """설정 창 작물 숨기기 줄의 설명: 켤 수 있으면 안내, 아니면 까닭"""
    return CROPS_DESC if crops_can_hide(farm) else CROPS_LOCKED
