"""서버 규칙과 앱 숫자가 맞는지 확인합니다 (supabase/migrations 의 SQL 을 글로 읽음, 서버에는 닿지 않음).
- 서버의 레벨 표 private.level_table() 은 앱의 LEVELS (core/balance/levels.py) 와 같아야 합니다. 서버는 이 표로
  '총 입력으로 갈 수 없는 레벨'을 찾아 순위에서 빼므로, LEVELS 만 바꾸고 서버를 그대로 두면 정상 기록이 빠질 수 있습니다.
  LEVELS 를 바꾸면 private.level_table() 을 다시 만드는 새 마이그레이션을 함께 넣습니다 (가장 나중 마이그레이션의 표를 봄).
- 레벨 부스터의 가장 큰 배수는 서버 app_config 의 exp_cap_mult (처음 5) 이하여야 합니다.
실행:  uv run python -m unittest discover tests"""
import pathlib
import re
import unittest

from ssalmeok.core.balance.boosts import LEVEL_BOOSTS
from ssalmeok.core.balance.levels import LEVELS

MIGRATIONS = pathlib.Path(__file__).resolve().parent.parent / "supabase" / "migrations"
LEVEL_FN = re.compile(r"create\s+(?:or\s+replace\s+)?function\s+private\.level_table\s*\(\s*\)", re.I)
EXP_CAP = re.compile(r"\(\s*'exp_cap_mult'\s*,\s*'(\d+(?:\.\d+)?)'\s*\)")


def migrations():
    """이름 순서(= 적용 순서)의 마이그레이션 (경로, 글)"""
    return [(p, p.read_text(encoding="utf-8")) for p in sorted(MIGRATIONS.glob("*.sql"))]


def server_levels():
    """가장 나중에 private.level_table() 을 만든 마이그레이션의 표 (파일 이름, 숫자 목록). 없으면 (None, None)"""
    found = None, None
    for path, text in migrations():
        for m in LEVEL_FN.finditer(text):
            body = re.search(r"array\s*\[(.*?)\]", text[m.end():], re.S)
            if body:
                nums = re.sub(r"--[^\n]*", "", body.group(1))
                found = path.name, [int(x) for x in re.findall(r"-?\d+", nums)]
    return found


def server_exp_cap():
    """마이그레이션이 처음 넣는 exp_cap_mult 값 (가장 나중 것). 없으면 None"""
    value = None
    for _, text in migrations():
        for m in EXP_CAP.finditer(text):
            value = float(m.group(1))
    return value


class ServerRulesTest(unittest.TestCase):
    def test_level_table_matches_app(self):
        name, table = server_levels()
        self.assertIsNotNone(table, "supabase/migrations 에서 private.level_table() 을 찾지 못했어요")
        self.assertEqual(table, list(LEVELS),
                         f"서버 레벨 표({name}의 private.level_table())가 앱의 LEVELS(core/balance/levels.py)와 달라요. "
                         "LEVELS 를 바꿨으면 private.level_table() 을 다시 만드는 새 마이그레이션을 넣어 주세요 "
                         "(그대로 두면 정상 기록이 '레벨 의심'으로 순위에서 빠질 수 있어요).")

    def test_level_boost_within_server_cap(self):
        cap = server_exp_cap()
        self.assertIsNotNone(cap, "supabase/migrations 에서 exp_cap_mult 기본값을 찾지 못했어요")
        top = max(b["mult"] for b in LEVEL_BOOSTS)
        self.assertLessEqual(top, cap,
                             f"레벨 부스터의 가장 큰 배수({top})가 서버의 exp_cap_mult({cap:g})보다 커요. "
                             "먼저 서버 app_config 의 exp_cap_mult 를 올리고(새 마이그레이션), 그 값을 여기 맞춰 주세요. "
                             "그러지 않으면 부스터를 쓴 정상 기록이 '레벨 의심'으로 순위에서 빠져요.")


if __name__ == "__main__":
    unittest.main()
