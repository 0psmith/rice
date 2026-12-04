"""쌀먹 - 설정 창 '기록' 탭에 보일 글자 (화면 없이 계산만): 평생 센 키 입력·클릭 (농장 'counts', core/farm.py).
설정 창(ui/windows/settings.py)이 이 글자를 그대로 씁니다."""

LIFETIME_TITLE = "평생 기록"
LIFETIME_DESC = "시즌이 바뀌어도 줄지 않아요 · 기록 초기화를 하면 0부터 다시 세요"


def lifetime_line(keys, clicks):
    """'평생 타이핑 1,234,567 · 클릭 89,012' (keys: 평생 센 키 입력, clicks: 평생 센 클릭)"""
    return f"평생 타이핑 {max(0, int(keys)):,} · 클릭 {max(0, int(clicks)):,}"


def lifetime_text(game):
    """지금 게임의 평생 기록 한 줄"""
    return lifetime_line(game.keys, game.clicks)
