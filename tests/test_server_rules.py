"""서버 규칙과 앱 숫자가 맞는지 확인합니다 (supabase/migrations 의 SQL 을 글로 읽음, 서버에는 닿지 않음).
- 서버의 레벨 표 private.level_table() 은 앱의 LEVELS (core/balance/levels.py) 와 같아야 합니다. 서버는 이 표로
  '총 입력으로 갈 수 없는 레벨'을 찾아 순위에서 빼므로, LEVELS 만 바꾸고 서버를 그대로 두면 정상 기록이 빠질 수 있습니다.
  LEVELS 를 바꾸면 private.level_table() 을 다시 만드는 새 마이그레이션을 함께 넣습니다 (가장 나중 마이그레이션의 표를 봄).
- 레벨 부스터의 가장 큰 배수는 서버 app_config 의 exp_cap_mult (처음 5) 이하여야 합니다.
- 일일 퀘스트·도전과제의 기본 설정과 범위(core/balance/quests.py)는 서버 private.quest_default()·quest_daily_types()·quest_ach_types()
  (가장 나중 마이그레이션)와 같아야 합니다. 서버는 설정이 없거나 깨지면 이 기본값으로 받기를 확인합니다.
실행:  uv run python -m unittest discover tests"""
import json
import pathlib
import re
import unittest

from ssalmeok.core.balance.boosts import LEVEL_BOOSTS
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.balance.quests import (ACH_STEPS, DAILY_TARGETS, DEFAULT_QUESTS, GEMS_RANGE, ID_PATTERN, LINES_MAX, MAX_RANGE,
                                          NAME_MAX)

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


def server_fn_body(name):
    """가장 나중에 private.<name>() 을 만든 마이그레이션의 함수 본문 ($$ 사이). 없으면 None"""
    head = re.compile(r"create\s+(?:or\s+replace\s+)?function\s+private\." + name + r"\s*\(", re.I)
    found = None
    for _, text in migrations():
        for m in head.finditer(text):
            body = re.search(r"\$\$(.*?)\$\$", text[m.end():], re.S)
            if body:
                found = body.group(1)
    return found


def server_ranges(name):
    """private.quest_daily_types() / quest_ach_types() 의 {종류: (작은 값, 큰 값)}"""
    body = server_fn_body(name) or ""
    rows = re.findall(r"\(\s*'(\w+)'(?:::text)?\s*,\s*(\d+)(?:::bigint)?\s*,\s*(\d+)(?:::bigint)?\s*\)", body)
    return {k: (int(lo), int(hi)) for k, lo, hi in rows}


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

    def test_quest_defaults_match_server(self):
        body = server_fn_body("quest_default")
        self.assertIsNotNone(body, "supabase/migrations 에서 private.quest_default() 를 찾지 못했어요")
        text = re.search(r"\$q\$(.*?)\$q\$", body, re.S)
        self.assertIsNotNone(text, "private.quest_default() 의 $q$ ... $q$ JSON 을 찾지 못했어요")
        self.assertEqual(json.loads(text.group(1)), DEFAULT_QUESTS,
                         "서버 기본 퀘스트 설정(private.quest_default())이 앱의 DEFAULT_QUESTS(core/balance/quests.py)와 달라요. "
                         "둘을 같이 고치는 새 마이그레이션을 넣어 주세요.")

    def test_quest_ranges_match_server(self):
        self.assertEqual(server_ranges("quest_daily_types"), DAILY_TARGETS, "일일 목표 범위가 서버와 달라요")
        self.assertEqual(server_ranges("quest_ach_types"), ACH_STEPS, "도전과제 단계 범위가 서버와 달라요")
        line = server_fn_body("quest_line") or ""
        self.assertIn(f"'^{ID_PATTERN}$'", line, "퀘스트 id 모양이 서버와 달라요")
        self.assertIn(f"not between 1 and {NAME_MAX}", line, "이름 글자 수가 서버와 달라요")
        self.assertIn(f"private.quest_int(l -> 'gems', {GEMS_RANGE[0]}, {GEMS_RANGE[1]})", line, "보석 범위가 서버와 달라요")
        self.assertIn(f"private.quest_int(l -> 'max', {MAX_RANGE[0]}, {MAX_RANGE[1]})", line, "최대 단계 범위가 서버와 달라요")
        clean = server_fn_body("quest_clean") or ""
        self.assertIn(f"jsonb_array_length(kept) >= {LINES_MAX}", clean, "일일 줄 수 한도가 서버와 달라요")


if __name__ == "__main__":
    unittest.main()
