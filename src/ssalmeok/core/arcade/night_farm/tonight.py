"""밤의 농장 지키기 - 한국 날짜로 정해지는 '오늘의 밤' (맵, 규칙, 보스 순서, 웨이브 종류). Qt 없음.

모든 사람이 같은 날 같은 밤을 하도록 날짜만 보고 정합니다. 섞기는 sha256 값으로 직접 합니다
(random 모듈의 섞는 방식은 파이썬 버전에 따라 달라질 수 있음)."""
import datetime
import hashlib
from dataclasses import dataclass

from ssalmeok.core.balance import night_farm as B


def roll(*key):
    """글자·숫자 열쇠로 정해지는 큰 정수 (같은 열쇠면 늘 같은 수)"""
    return int.from_bytes(hashlib.sha256("|".join(map(str, key)).encode("utf-8")).digest()[:8], "big")


def chance(*key):
    """열쇠로 정해지는 0 이상 1 미만의 수"""
    return roll(*key) / 2 ** 64


def shuffled(items, *key):
    """열쇠로 정해지는 순서로 섞은 새 목록"""
    return sorted(items, key=lambda x: roll(*key, x))


def rotation(items, ordinal, name):
    """날마다 하나씩, len(items) 일 동안 모두 한 번씩 나오는 순서에서 ordinal 날의 것. 묶음이 바뀌는 날에도 어제와 다름"""
    size = len(items)
    block, i = divmod(ordinal, size)

    def order(b):
        got = shuffled(items, name, b)
        # 어제(앞 묶음의 마지막)와 같으면 첫째와 둘째를 바꿈. 마지막 자리는 바뀌지 않으므로(size 3 이상) 앞 묶음은 섞은 그대로 봄
        if got[0] == shuffled(items, name, b - 1)[-1]:
            got[0], got[1] = got[1], got[0]
        return got
    return order(block)[i]


@dataclass(frozen=True)
class Night:
    """하룻밤. bosses 는 5·10·15·20웨이브 차례, waves 는 1~20웨이브의 종류(core/balance/night_farm.py 의 WAVES)"""
    day: str
    map_id: str
    rule_id: str
    bosses: tuple
    waves: tuple

    @property
    def rule(self):
        return B.RULES[self.rule_id]


def tonight(day):
    """한국 날짜 'YYYY-MM-DD'(core.arcade.kst_day) -> Night. 날짜 모양이 아니면 1970-01-01 의 밤"""
    try:
        date = datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        date = datetime.date(1970, 1, 1)
    day, n = date.isoformat(), date.toordinal()
    first = rotation(tuple(B.BOSSES), n, "boss")
    rest = shuffled([b for b in B.BOSSES if b != first], "boss-rest", day)
    kinds = [k for k in B.WAVES if k != "boss"]
    waves = []
    for block in range(B.LAST_WAVE // 5):
        got = shuffled(kinds, "waves", day, block)
        if block == 0:                                          # 첫 웨이브는 늘 보통
            got = ["normal"] + [k for k in got if k != "normal"]
        waves += got[:4] + ["boss"]
    return Night(day, rotation(B.MAP_IDS, n, "map"), rotation(tuple(B.RULES), n, "rule"), (first, *rest, first), tuple(waves))
