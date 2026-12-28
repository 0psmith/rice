"""오락실 '딱 열 상자'의 오늘의 규칙 (Qt 없음). 한국 날짜만 보고 정하므로 그날은 모두 같은 규칙입니다. 작물이 놓이는 자리는 판마다 무작위입니다.
일곱 규칙이 순위 주간(월요일 0시 ~ 일요일)마다 한 번씩 나오고, 어제와 같은 것이 이어 나오지 않습니다."""
import datetime
from dataclasses import dataclass

from ssalmeok.core.arcade.seed import rotation
from ssalmeok.core.balance import crate as B


@dataclass(frozen=True)
class Rule:
    """하루의 규칙. day 는 'YYYY-MM-DD', id 는 B.RULES 의 열쇠"""
    day: str
    id: str

    @property
    def values(self):
        return B.RULES[self.id]


def today(day):
    """day('YYYY-MM-DD')의 규칙. 날짜 모양이 아니면 1970-01-01 로 봅니다"""
    try:
        date = datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        date = datetime.date(1970, 1, 1)
    # 날짜 서수는 월요일이 7의 배수 + 1 이라, 1 을 빼야 묶음이 월요일에 시작함
    return Rule(date.isoformat(), rotation(B.RULE_IDS, date.toordinal() - 1, "crate"))
