"""낮의 들판 지키기 - 한국 날짜로 정해지는 '오늘의 들판' (맵, 규칙, 중간 보스, 오늘의 보스, 많이 나오는 적, 시작 무기). Qt 없음.

모든 사람이 같은 날 같은 들판을 하도록 날짜만 보고 정합니다. 섞기는 core/arcade/seed.py 입니다.
맵 5개는 5일, 규칙 6개는 6일, 보스 3종은 3일, 시작 무기는 B.START_WEAPONS 의 수만큼의 날마다 한 번씩 돌고 어제와 같은 것이 이어 나오지 않습니다."""
import datetime
from dataclasses import dataclass

from ssalmeok.core.arcade.seed import roll, rotation, shuffled
from ssalmeok.core.balance import day_field as B


@dataclass(frozen=True)
class Field:
    """하루의 들판. ordinal 은 날짜 서수, mid_boss 는 2:30, boss 는 5:00 의 보스, hot 은 오늘 많이 나오는 적 2종,
    start 는 들고 시작하는 무기"""
    day: str
    ordinal: int
    map_id: str
    rule_id: str
    mid_boss: str
    boss: str
    hot: tuple
    start: str

    @property
    def rule(self):
        return B.RULES[self.rule_id]

    @property
    def mult(self):
        """오늘의 점수 배율"""
        return self.rule["mult"]


def today(day):
    """한국 날짜 'YYYY-MM-DD'(core.arcade.kst_day) -> Field. 날짜 모양이 아니면 1970-01-01 의 들판"""
    try:
        date = datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        date = datetime.date(1970, 1, 1)
    day, n = date.isoformat(), date.toordinal()
    boss = rotation(B.BOSS_IDS, n, "day_field|boss")
    others = [b for b in B.BOSS_IDS if b != boss]
    mid = others[roll("day_field|mid", day) % 2]
    hot = tuple(shuffled(tuple(B.ENEMIES), "day_field|hot", day)[:2])
    return Field(day, n, rotation(B.MAP_IDS, n, "day_field|map"), rotation(tuple(B.RULES), n, "day_field|rule"), mid, boss, hot,
                 rotation(tuple(B.START_WEAPONS), n, "day_field|start"))
