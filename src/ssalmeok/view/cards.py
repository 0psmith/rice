"""쌀먹 - 기본 화면 작물 칸 투명도 설정 (화면 없이 계산만). 설정 창 일반 탭의 슬라이더와 카드 줄(ui/main/cards.py)이 같이 씁니다.

창 설정 card_clear 는 투명도 %(0 = 불투명, 100 = 바탕 없음, 기본 0)입니다. 배경 그림이 있는 스킨에서만 카드 바탕이 비칩니다.
예전 스위치 card_translucent(켜면 불투명도 190/255)를 켜 둔 설정은 card_clear 가 없을 때 LEGACY_CLEAR 로 읽습니다."""
CARD_CLEAR_KEY = "card_clear"
LEGACY_KEY = "card_translucent"     # 예전 '작물 칸 반투명' 스위치 (새 값을 저장할 때 지움)
CLEAR_MAX = 100
CLEAR_STEP = 5                      # 슬라이더 방향키 한 칸
LEGACY_CLEAR = 25                   # 예전 스위치를 켰을 때와 같은 진하기 (190/255 ≈ 75% 불투명)


def clean_card_clear(value):
    """아무 값 -> 0~CLEAR_MAX 정수. 숫자가 아니면 0 (불투명)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return 0
    return max(0, min(CLEAR_MAX, int(round(value))))


def card_clear(settings):
    """창 설정에서 작물 칸 투명도 %. 새 값이 없으면 예전 스위치를 보고 정함."""
    if CARD_CLEAR_KEY in settings:
        return clean_card_clear(settings[CARD_CLEAR_KEY])
    return LEGACY_CLEAR if settings.get(LEGACY_KEY) is True else 0


def card_alpha(clear):
    """투명도 % -> 카드 바탕의 불투명도 (0~255)"""
    return round(255 * (CLEAR_MAX - clean_card_clear(clear)) / CLEAR_MAX)


def clear_text(clear):
    """슬라이더 옆 글자"""
    return f"{clean_card_clear(clear)}%"
