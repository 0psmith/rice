"""또르르 텃밭 - 한국 날짜로 정해지는 '오늘의 텃밭' 규칙. Qt 없음.

모든 사람이 같은 날 같은 규칙으로 하도록 날짜만 보고 정합니다(떨어지는 작물의 순서는 판마다 무작위).
일곱 규칙이 순위 주간(월요일 0시 ~ 일요일)마다 한 번씩 나오고, 어제와 같은 것이 이어 나오지 않습니다."""
import datetime
from dataclasses import dataclass

from ssalmeok.core.arcade.seed import rotation
from ssalmeok.core.balance import garden as B


@dataclass(frozen=True)
class Rule:
    """하루의 텃밭. day 는 'YYYY-MM-DD', id 는 B.RULE_IDS 중 하나"""
    day: str
    id: str

    @property
    def values(self):
        return B.RULES[self.id]


def today(day):
    """한국 날짜 'YYYY-MM-DD'(core.arcade.kst_day) -> Rule. 날짜 모양이 아니면 1970-01-01 의 텃밭"""
    try:
        date = datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        date = datetime.date(1970, 1, 1)
    # 날짜 서수는 월요일이 7의 배수 + 1 이라, 1 을 빼야 묶음이 월요일에 시작함
    return Rule(date.isoformat(), rotation(B.RULE_IDS, date.toordinal() - 1, "garden"))
