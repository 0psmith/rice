"""미니 화면(워치 모양)의 배치와 부스트 표시 글자 (Qt 없음). ui/main/mini.py 가 씁니다.
배치 (이슈 #30): 위 줄 왼쪽 레벨·오른쪽 시계, 가운데 총 횟수, 그 아래 작물 칸,
아래 줄 왼쪽 레벨 부스터(보석, 마우스 그림)·오른쪽 작물 부스트(코인, 불타는 시계 그림).
부스트 그림은 늘 보이고, 꺼져 있으면 흐리게, 켜져 있으면 밝게 움직이며 옆에 'x2 4:12'(배수와 남은 시간)."""
import math
from collections import namedtuple

# 아래 줄: (부스트 종류, 자리). 종류는 Game.boost_info 의 kind
FOOT = (("level", "left"), ("crop", "right"))
BOOST_LABEL = {"crop": "작물 부스트", "level": "레벨 부스터"}
BOOST_MONEY = {"crop": "코인", "level": "보석"}      # 무엇으로 사는지 (상점 > 기능)

# on: 켜져 있는지 (그림을 밝게), text: 그림 옆 글자 (꺼져 있으면 빈 글자), tip: 말풍선
BoostView = namedtuple("BoostView", "on text tip")


def left_text(secs):
    """남은 초 -> 'm:ss' (분은 0을 채우지 않음: '4:12', '28:41'). 초는 올림이라 0.2초 남으면 '0:01'."""
    left = max(0, int(math.ceil(secs)))
    return f"{left // 60}:{left % 60:02d}"


def boost_view(kind, mult, secs):
    """미니 아래 줄의 부스트 하나. mult 가 None 이면 꺼짐 (secs 는 남은 초)."""
    name = BOOST_LABEL[kind]
    if mult is None:
        return BoostView(False, "", f"{name} 꺼짐\n상점 > 기능에서 {BOOST_MONEY[kind]}으로 켜요")
    left = left_text(secs)
    return BoostView(True, f"x{mult} {left}", f"{name} x{mult}\n{left} 남음")


def game_boost_view(game, kind):
    """게임 상태(읽기만)로 boost_view 를 만듭니다."""
    info = game.boost_info(kind)
    if info is None:
        return boost_view(kind, None, 0)
    return boost_view(kind, info[0], game.boost_left(kind))
