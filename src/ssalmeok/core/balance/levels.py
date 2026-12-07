"""쌀먹 - 플레이어 레벨표와 레벨 계산."""
from bisect import bisect_right

from ssalmeok.core.balance import level_design as _design

# 플레이어 레벨: LEVELS[n-1] = 레벨 n이 되는 데 필요한 '레벨 경험치' (평소엔 총 타자 수와 같고, 레벨 부스터 중엔 더 빨리 오름).
# 레벨디자인 v2 (이슈 #153, 1~1,000레벨): scripts/import_level_design.py 가 xlsx 에서 만든 level_design.py 를 읽습니다.
# 마지막 레벨에 도달하면 '최고 레벨'로 표시. 표를 바꾸면 서버 private.level_table() 도 새 마이그레이션으로 같이 바꿉니다
# (tests/test_server_rules.py 가 확인).
LEVELS = list(_design.LEVELS)


def level_of(total):
    """경험치 total 로 된 레벨 (1 ~ len(LEVELS)). 표는 늘어나기만 하므로 이진 탐색"""
    return max(1, bisect_right(LEVELS, total))


def next_level_info(total):
    """(현재 레벨 시작 타자 수, 다음 레벨 필요 타자 수). 최고 레벨이면 None."""
    lv = level_of(total)
    if lv >= len(LEVELS):
        return None
    return LEVELS[lv - 1], LEVELS[lv]
