"""쌀먹 - 레벨디자인 v2 로 기록을 옮긴 뒤 한 번 보일 안내 글 (이슈 #153, 규칙은 core/farm.py 의 fit_table). 화면 없이 계산만."""

NAMES_SHOWN = 3         # 안내에 이름을 적는 작물 수 (나머지는 '외 N종')


def moved_note(moved):
    """fit_table 결과({"crops": [이름], "coins": 환불}) -> 말풍선 글. 회수한 작물이 없거나 결과가 없으면 None"""
    if not isinstance(moved, dict) or not moved.get("crops"):
        return None
    names = list(moved["crops"])
    shown = ", ".join(names[:NAMES_SHOWN]) + (f" 외 {len(names) - NAMES_SHOWN}종" if len(names) > NAMES_SHOWN else "")
    head = f"레벨 표가 새로 바뀌었어요. 아직 해금 레벨이 안 된 작물 {len(names)}종({shown})은 거둬 "
    coins = int(moved.get("coins") or 0)
    if not coins:       # 예전에 처음부터 준 작물(쌀 1레벨)뿐이면 돌려줄 코인이 없음
        return head + "갔어요."
    return head + f"가고, 산 값과 레벨업 비용 {coins:,}코인을 돌려드렸어요."
