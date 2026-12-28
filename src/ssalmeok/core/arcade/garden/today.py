"""또르르 텃밭 - 한국 날짜로 정해지는 '오늘의 텃밭' 규칙. Qt 없음.

모든 사람이 같은 날 같은 규칙으로 하도록 날짜만 보고 정합니다(떨어지는 작물의 순서는 판마다 무작위).
B.NEW_FROM 전날까지는 옛 일곱 밭이 순위 주간(월요일 0시 ~ 일요일)마다 한 번씩 나옵니다.
그날부터는 한 주에 보통 밭 한 번과 나머지 아홉 중 여섯이 나오고, 지난주에 빠진 것부터 넣어 두 주 이어 빠지지 않습니다.
어느 때든 어제와 같은 것이 이어 나오지 않습니다."""
import datetime
import itertools
from dataclasses import dataclass

from ssalmeok.core.arcade.seed import roll, rotation
from ssalmeok.core.balance import garden as B


@dataclass(frozen=True)
class Rule:
    """하루의 텃밭. day 는 'YYYY-MM-DD', id 는 B.RULES 의 열쇠"""
    day: str
    id: str

    @property
    def values(self):
        return B.RULES[self.id]


def _old(date):
    # 날짜 서수는 월요일이 7의 배수 + 1 이라, 1 을 빼야 묶음이 월요일에 시작함
    return rotation(B.RULE_IDS, date.toordinal() - 1, "garden")


def _new_weeks():
    """B.NEW_FROM 의 주부터 한 주씩, 월~일에 나올 밭 id 일곱"""
    plain, *others = B.RULE_IDS + B.NEW_IDS
    last = {r: 0 if r in B.NEW_IDS else 1 for r in others}      # 마지막으로 나온 주 (새 밭을 첫 주에 먼저)
    times = dict.fromkeys(others, 0)
    before = _old(NEW_DAY - datetime.timedelta(1))
    for week in itertools.count(2):
        got = sorted(others, key=lambda r: (last[r], times[r], roll("garden2", week, r)))[:6]
        for r in got:
            last[r] = week
            times[r] += 1
        order = sorted([plain, *got], key=lambda r: roll("garden2-day", week, r))
        if order[0] == before:
            order[:2] = order[1::-1]
        before = order[-1]
        yield order


NEW_DAY = datetime.date.fromisoformat(B.NEW_FROM)
_weeks, _made = _new_weeks(), []        # 앞 주의 결과로 다음 주를 정하므로, 물어본 주까지 차례로 만들어 둠


def _new(date):
    week, day = divmod((date - NEW_DAY).days, 7)
    while len(_made) <= week:
        _made.append(next(_weeks))
    return _made[week][day]


def today(day):
    """한국 날짜 'YYYY-MM-DD'(core.arcade.kst_day) -> Rule. 날짜 모양이 아니면 1970-01-01 의 텃밭"""
    try:
        date = datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        date = datetime.date(1970, 1, 1)
    return Rule(date.isoformat(), _old(date) if date < NEW_DAY else _new(date))
