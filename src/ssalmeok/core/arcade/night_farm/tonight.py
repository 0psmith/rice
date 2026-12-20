"""밤의 농장 지키기 - 한국 날짜로 정해지는 '오늘의 밤' (맵, 규칙, 보스 순서, 웨이브 종류). Qt 없음.

모든 사람이 같은 날 같은 밤을 하도록 날짜만 보고 정합니다. 섞기(roll, chance, shuffled, rotation)는
core/arcade/seed.py 에 있고, 다른 파일이 여기서 import 하던 이름은 그대로 다시 내보냅니다."""
import datetime
from dataclasses import dataclass

from ssalmeok.core.arcade.seed import chance, roll, rotation, shuffled  # noqa: F401  (다시 내보냄)
from ssalmeok.core.balance import night_farm as B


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
