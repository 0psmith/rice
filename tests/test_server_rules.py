"""서버 규칙과 앱 숫자가 맞는지 확인합니다 (supabase/migrations 의 SQL 을 글로 읽음, 서버에는 닿지 않음).
- 서버의 레벨 표 private.level_table() 은 앱의 LEVELS (core/balance/levels.py) 와 같아야 합니다. 서버는 이 표로
  '총 입력으로 갈 수 없는 레벨'을 찾아 순위에서 빼므로, LEVELS 만 바꾸고 서버를 그대로 두면 정상 기록이 빠질 수 있습니다.
  LEVELS 를 바꾸면 private.level_table() 을 다시 만드는 새 마이그레이션을 함께 넣습니다 (가장 나중 마이그레이션의 표를 봄).
- 레벨 부스터의 가장 큰 배수는 서버 app_config 의 exp_cap_mult (처음 5) 이하여야 합니다.
- 일일 퀘스트·도전과제의 기본 설정과 범위(core/balance/quests.py)는 서버 private.quest_default()·quest_daily_types()·quest_ach_types()
  (가장 나중 마이그레이션)와 같아야 합니다. 서버는 설정이 없거나 깨지면 이 기본값으로 받기를 확인합니다.
- '만렙 찍은 작물 개수' 도전과제(이슈 #207)의 서버 내장 만렙 private.crop_level_max() 는 앱 내장 작물 표의 레벨표 길이와 같아야 합니다.
  레벨디자인을 바꿔 작물 만렙이 달라지면 이 함수를 다시 만드는 새 마이그레이션을 함께 넣습니다(안 넣으면 서버가 만렙 작물을 세지 못해 받기를 거절).
실행:  uv run python -m unittest discover tests"""
import json
import pathlib
import re
import unittest

from ssalmeok.core.balance import level_design
from ssalmeok.core.balance.arcade import MAIL_ITEM_N_MAX, MAIL_ITEM_ONE
from ssalmeok.core.balance.boosts import LEVEL_BOOSTS, RETIRED_LEVEL_BOOSTS
from ssalmeok.core.balance.levels import LEVELS
from ssalmeok.core.balance.quests import (ACH_STEPS, DAILY_TARGETS, DEFAULT_QUESTS, GEMS_RANGE, ID_PATTERN, LINES_MAX,
                                          MAX_RANGE, NAME_MAX, ONE_TIME_KINDS, QUEST_ITEMS_MAX, QUEST_ITEM_KINDS,
                                          SERVER_KINDS, SETS_MAX, SET_ID_PATTERN, SET_NEED_KINDS, SET_NEED_MAX)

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


def server_fn_body(name, schema="private"):
    """가장 나중에 private.<name>() (schema 로 다른 스키마) 을 만든 마이그레이션의 함수 본문 ($$ 사이). 없으면 None"""
    head = re.compile(r"create\s+(?:or\s+replace\s+)?function\s+" + schema + r"\." + name + r"\s*\(", re.I)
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
        top = max(b["mult"] for b in LEVEL_BOOSTS + RETIRED_LEVEL_BOOSTS)      # 없앤 것도 켜 둔 것은 끝날 때까지 이어 켬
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

    def test_set_rules_match_server(self):
        """세트 도전과제의 범위 (이슈 #262, 20270101000060_collect_sets.sql)"""
        need = server_fn_body("set_need_ok") or ""
        self.assertIn(f"not between 1 and {SET_NEED_MAX}", need, "모을 것 수가 서버와 달라요")
        kinds = re.search(r"not in \(([^)]*)\)", need)
        self.assertIsNotNone(kinds, "private.set_need_ok 의 종류 목록을 찾지 못했어요")
        self.assertEqual(tuple(re.findall(r"'(\w+)'", kinds.group(1))), SET_NEED_KINDS, "모을 것 종류가 서버와 달라요")
        self.assertIn(f"'^{SET_ID_PATTERN}$'", server_fn_body("set_no") or "", "세트 id 모양이 서버와 달라요")
        save = server_fn_body("admin_save_set", "public") or ""
        self.assertIn(f">= {SETS_MAX} then", save, "세트 수 한도가 서버와 달라요")
        self.assertIn(f"char_length(v_name) not between 1 and {NAME_MAX}", save, "이름 글자 수가 서버와 달라요")
        self.assertIn(f"private.quest_int(p_def -> 'gems', {GEMS_RANGE[0]}, {GEMS_RANGE[1]})", save, "보석 범위가 서버와 달라요")

    def test_quest_kinds_match_server(self):
        """1회성·서버 기록 종류와 도전과제 보상 물건 규칙 (이슈 #224, 20270101000040_quest_items.sql)"""
        def arr(name):
            body = server_fn_body(name) or ""
            m = re.search(r"array\s*\[(.*?)\]", body, re.S)
            return tuple(re.findall(r"'(\w+)'", m.group(1))) if m else None
        self.assertEqual(arr("quest_one_time_kinds"), ONE_TIME_KINDS, "1회성 과제 종류가 서버와 달라요")
        self.assertEqual(arr("quest_server_kinds"), SERVER_KINDS, "서버 기록으로 세는 종류가 서버와 달라요")
        items = server_fn_body("quest_items_ok") or ""
        kinds = re.search(r"not in \(([^)]*)\)", items)
        self.assertIsNotNone(kinds, "private.quest_items_ok 의 종류 목록을 찾지 못했어요")
        self.assertEqual(tuple(re.findall(r"'(\w+)'", kinds.group(1))), QUEST_ITEM_KINDS, "보상 물건 종류가 서버와 달라요")
        self.assertIn(f"jsonb_array_length(p_items) <= {QUEST_ITEMS_MAX}", items, "보상 물건 줄 수가 서버와 달라요")
        self.assertIn(f"then {MAIL_ITEM_N_MAX} else 1", items, "보상 동물 수 한도가 서버와 달라요")
        self.assertEqual(set(QUEST_ITEM_KINDS) - {"animal"}, set(QUEST_ITEM_KINDS) & set(MAIL_ITEM_ONE),
                         "동물이 아닌 보상 물건은 한 번만 의미가 있어야 해요 (서버는 n 을 1로 봄)")

    def test_crop_level_max_matches_app(self):
        body = server_fn_body("crop_level_max")
        self.assertIsNotNone(body, "supabase/migrations 에서 private.crop_level_max() 를 찾지 못했어요")
        nums = re.findall(r"\d+", body)
        self.assertEqual(len(nums), 1, "private.crop_level_max() 는 숫자 하나를 돌려줘야 해요")
        tops = {len(c["levels"]) for c in level_design.CROPS}
        self.assertEqual(len(tops), 1, f"앱 내장 작물의 만렙이 작물마다 달라요({sorted(tops)}). 서버 private.crop_level_max() 는 하나뿐이라 "
                                       "private.crop_top_level 을 작물마다 보게 고쳐야 해요.")
        self.assertEqual(int(nums[0]), tops.pop(),
                         "서버 내장 작물 만렙(private.crop_level_max())이 앱 작물 표의 레벨표 길이와 달라요. "
                         "레벨디자인을 바꿨으면 private.crop_level_max() 를 다시 만드는 새 마이그레이션을 넣어 주세요 "
                         "(그대로 두면 서버가 '만렙 찍은 작물 개수' 받기를 거절해요).")


if __name__ == "__main__":
    unittest.main()
