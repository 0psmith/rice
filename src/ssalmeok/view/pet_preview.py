"""쌀먹 - 펫 걷기 미리보기 글자와 규칙 (화면 없이 계산만, 이슈 #34).
콘텐츠 관리 창·디버그 창의 펫 탭에서 펫 하나를 기본 화면 동물 줄에 걷게 해 봅니다. 한 번에 1마리, 저장하지 않습니다.
가진 동물·칸 수와는 상관없이 더해지고, 이미 켜 둔 동물이면 그 동물이 그대로 걷습니다 (줄은 동물 id 하나에 1마리)."""
ON_TEXT = "기본 화면에서 걸어 보기"
OFF_TEXT = "걷기 미리보기 끄기"
TAG = "미리보기"                                  # 미리보기 동물 머리 위에 붙는 작은 표시
SAVED_TIP = "저장한 모습으로 기본 화면 동물 줄에서 걸어요 (고치는 중인 모습은 저장한 뒤에)"
MISSING_TIP = "이 컴퓨터가 아직 받지 못한 펫이에요 (저장 직후이거나 예약 중이에요). 잠시 뒤 새로 고침 해 주세요"
NONE_TIP = "목록에서 펫을 누르거나 [수정]으로 열면 고를 수 있어요"


def strip_ids(owned_on, show_strip, preview):
    """기본 화면 동물 줄에 세울 동물 id 목록: 켜 둔 동물(줄을 끄면 없음) + 미리보기 펫(줄을 꺼도 보임, 겹치면 한 번만)"""
    ids = list(owned_on) if show_strip else []
    if preview is not None and preview not in ids:
        ids.append(preview)
    return ids


def button_text(preview, current):
    """미리보기 단추 글자: 지금 고른 펫을 걷게 하는 중이면 끄기, 아니면 켜기"""
    return OFF_TEXT if preview is not None and preview == current else ON_TEXT


def button_state(current, known):
    """(눌러도 되는지, 말풍선): current = 고른 펫 id 또는 None, known = 이 컴퓨터 동물 목록에 있는 id 집합"""
    if current is None:
        return False, NONE_TIP
    if current not in known:
        return False, MISSING_TIP
    return True, SAVED_TIP
