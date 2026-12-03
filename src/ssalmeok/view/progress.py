"""쌀먹 - 기본 화면·미니 화면에 보일 진행 글자 (화면 없이 계산만): 작물 성장 퍼센트, 레벨 반영 타자 수, 레벨 진행.
상단 바(ui/main/topbar.py), 작물 카드(cards.py), 미니 화면(mini.py)이 같은 글자를 쓰도록 여기서 한 번만 만듭니다."""
from ssalmeok.core.balance.crops import CROP_BY_NAME, STAGE_NAMES
from ssalmeok.core.balance.levels import level_of, next_level_info
from ssalmeok.core.fmt import fmt


def crop_pct(st):
    """자라는 중인 작물의 이번 단계 진행 퍼센트(0~100, 정수). 다 자랐으면 100."""
    if st["stage"] >= 3:
        return 100
    return int(st["progress"] * 100 / CROP_BY_NAME[st["id"]]["steps"][st["stage"]])


def crop_stage_text(st):
    """'새싹 · 42%' / 다 자랐으면 '수확 가능' 같은 단계 이름만"""
    if st["stage"] >= 3:
        return STAGE_NAMES[3]
    return f"{STAGE_NAMES[st['stage']]} · {crop_pct(st)}%"


def exp_lines(game):
    """'레벨 반영 N' + 부스터로 더 받은 경험치가 있으면 '(+부스터 M)' (전체 숫자)"""
    exp, total = game.exp, game.total
    lines = [f"레벨 반영 {exp:,}"]
    if exp > total:
        lines.append(f"(+부스터 {exp - total:,})")
    return lines


def exp_tip_text(game):
    """상단 바의 레벨 반영 타자 수 말풍선 글자 (이미 전부 다 보이면 빈 글자)"""
    exp, total = game.exp, game.total
    if fmt(exp) == f"{exp:,}" and fmt(exp - total) == f"{exp - total:,}":
        return ""
    return "\n".join(exp_lines(game))


def level_progress(exp):
    """(레벨, 아래 글자, 진행 비율 0~1). 최고 레벨이면 ('최고 레벨', 1.0)."""
    info = next_level_info(exp)
    if info is None:
        return level_of(exp), "최고 레벨", 1.0
    floor, nxt = info
    return level_of(exp), f"다음 레벨까지 {nxt - exp:,}", max(0.0, min(1.0, (exp - floor) / (nxt - floor)))
