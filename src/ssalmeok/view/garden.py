"""오락실 '또르르 텃밭' 화면에 보일 글자 계산 (Qt 없음, 순수 함수). 규칙은 core/arcade/garden/ 입니다."""

NEXT_TITLE = "다음"
ORDER_TITLE = "합치는 순서"
CONTROLS = "클릭 또는 ← → 와 스페이스"
OVER_TEXT = "텃밭이 넘쳤어요"
LIMIT_TEXT = "텃밭 문 닫을 시간이에요"      # 게임 시간 60분 (안전 상한)
NEW_BEST = "최고 기록!"


def rule_line(rule):
    """오늘의 규칙 한 줄 ('오늘: 기운 밭')"""
    return f"오늘: {rule.values['name']}"


def best_line(score, best):
    """이번 주 내 최고 줄. 넘으면 '최고 기록!', 아직 기록이 없거나 모르면(로그인 전) 빈 글"""
    if not best:
        return ""
    return NEW_BEST if score > best else f"최고 {best:,}"


def mole_text(left):
    """두더지가 칠 자리 위의 글자. left: 칠 때까지 더 놓을 수"""
    return f"{left}번 뒤" if left else "쿵!"


def wind_text(left):
    """바람 화살표 옆의 글자: 바뀔 때까지 더 놓을 수"""
    return f"{left}번 뒤" if left else "곧 바뀜"


def chain_text(n):
    """이어서 합쳐진 수 글자. 두 번째부터 ('연쇄 2!')"""
    return f"연쇄 {n}!" if n >= 2 else ""
