"""웹 규칙 점검용 정답 파일(web/test/golden/*.json) 테스트.
파이썬 Game 이 만든 정답과 커밋된 파일이 같은지, 장면마다 보려던 것이 정말 들어 있는지 확인합니다.
실행:  uv run python -m unittest discover -s tests -p "test_web_golden.py" """
import importlib.util
import json
import math
import pathlib
import random
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "web" / "test" / "golden"

_spec = importlib.util.spec_from_file_location("web_golden", ROOT / "scripts" / "web_golden.py")
wg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wg)
TABLE_VERSION = wg.TABLE_VERSION

NAMES = ["crops_grow_harvest", "macro_cap", "suspect", "rates_fraction", "shop_all",
         "round_price_half_even", "gacha", "remote_gems", "season_reset", "unknown_ids",
         "gacha_multi", "gacha_empty_pool", "farm_arcade", "basket_rules", "farm_basket",
         "farm_life", "farm_boosts", "farm_table", "farm_quest", "quest_counters", "farm_rent", "field"]


def load(name):
    return json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))


def results(g, op):
    """장면 g 에서 op 단계의 (단계, 결과) 목록"""
    return [(s, a["result"]) for s, a in zip(g["steps"], g["after"]) if s["op"] == op]


class FilesTest(unittest.TestCase):
    def test_scenario_names(self):
        self.assertEqual(sorted(wg.SCENARIOS), sorted(NAMES))
        files = sorted(p.stem for p in GOLDEN.glob("*.json"))
        self.assertEqual(files, sorted(NAMES))

    def test_committed_files_match_regenerated(self):
        built = wg.build_all()
        for name in NAMES:
            with self.subTest(name=name):
                have = (GOLDEN / f"{name}.json").read_text(encoding="utf-8").replace("\r\n", "\n")
                self.assertEqual(have, wg.dump(built[name]))

    def test_stale_message_none_when_fresh(self):
        self.assertIsNone(wg.stale_message())

    def test_deterministic(self):
        self.assertEqual({k: wg.dump(v) for k, v in wg.build_all().items()},
                         {k: wg.dump(v) for k, v in wg.build_all().items()})

    def test_shape_and_bytes(self):
        for name in NAMES:
            with self.subTest(name=name):
                raw = (GOLDEN / f"{name}.json").read_bytes().replace(b"\r\n", b"\n")     # git 이 CRLF 로 바꿔 받아도 같게 봄
                self.assertNotIn(b"\r", raw)
                self.assertTrue(raw.endswith(b"\n"))
                g = json.loads(raw)
                keys = ["name", "start", "rates", "rng", "steps", "after"]
                if g.get("hide_animals"):                   # 펫을 모두 숨긴 장면만: rates 뒤에 한 줄
                    keys.insert(3, "hide_animals")
                self.assertEqual(list(g), keys)
                self.assertEqual(g["name"], name)
                self.assertEqual(sorted(g["start"]), ["farm", "total"])
                self.assertEqual(len(g["steps"]), len(g["after"]))
                self.assertGreater(len(g["steps"]), 3)
                for a in g["after"]:
                    self.assertTrue({"total", "farm", "result", "suspect"} <= set(a))

    def test_korean_not_escaped(self):
        self.assertIn("데이지".encode("utf-8"), (GOLDEN / "crops_grow_harvest.json").read_bytes())


class ScriptRngTest(unittest.TestCase):
    def test_random_pops_in_order_and_runs_out(self):
        r = wg.ScriptRng([0.5, 0.25])
        self.assertEqual((r.random(), r.random()), (0.5, 0.25))
        with self.assertRaises(RuntimeError):
            r.random()

    def test_choices_same_as_cpython(self):
        """파이썬 random.choices(weights, k=1) 와 같은 고르기: 난수 목록만 같으면 같은 것을 고름"""
        class Scripted(random.Random):
            def __init__(self, nums):
                super().__init__(0)
                self.nums = list(nums)

            def random(self):
                return self.nums.pop(0)

        gen = random.Random(2026)
        pools = [[1.0], [1.0, 1.0, 1.0], [0.4, 0.5, 0.5, 1.0, 1.0, 0.3], [1.0] * 20 + [0.4, 0.5] * 5, [0.1, 7.0, 0.1]]
        for weights in pools:
            pool = list(range(len(weights)))
            for _ in range(300):
                x = gen.random()
                want = Scripted([x]).choices(pool, weights=weights)
                got = wg.ScriptRng([x]).choices(pool, weights=weights)
                self.assertEqual(got, want, (weights, x))

    def test_choices_boundary_goes_right(self):
        pool = ["a", "b", "c"]
        w = [1.0, 1.0, 1.0]
        # 누적 [1,2,3], 합 3: 난수 x 에 대해 x*3 == 1.0 이면 bisect_right 라서 b
        self.assertEqual(wg.ScriptRng([1 / 3]).choices(pool, weights=w), ["b"])
        self.assertEqual(wg.ScriptRng([math.nextafter(1 / 3, 0)]).choices(pool, weights=w), ["a"])

    def test_choices_keeps_one_returns_list(self):
        self.assertEqual(wg.ScriptRng([0.99]).choices(["x", "y"], weights=[1, 1]), ["y"])


class ScenarioTest(unittest.TestCase):
    def test_macro_cap_first_step_total_90(self):
        g = load("macro_cap")
        self.assertEqual(g["steps"][0]["op"], "press")
        self.assertEqual(g["steps"][0]["n"], 120)
        self.assertEqual(g["after"][0]["total"], 90)
        self.assertEqual(g["after"][0]["result"], 90)

    def test_macro_cap_has_both_paths(self):
        g = load("macro_cap")
        self.assertTrue(any("times" in s for s in g["steps"]))
        self.assertTrue(any(s["op"] == "press" and "times" not in s and s["n"] > 20 for s in g["steps"]))
        self.assertTrue(any(s["op"] == "press" and "times" not in s and s["n"] <= 20 for s in g["steps"]))

    def test_suspect_turns_on_clears_and_returns(self):
        g = load("suspect")
        flags = [a["suspect"] for a in g["after"]]
        self.assertFalse(flags[0])
        edges = [i for i in range(1, len(flags)) if flags[i] != flags[i - 1]]
        self.assertGreaterEqual(len(edges), 4)              # 켜짐, 풀림, 다시 켜짐, 다시 풀림
        self.assertEqual([flags[i] for i in edges][:4], [True, False, True, False])
        on = edges[0]
        self.assertLess(g["after"][on]["result"], g["steps"][on]["n"])      # 켜지는 입력에서 일부만 셈
        self.assertEqual(g["after"][on + 1]["result"], 0)                   # 의심 중에는 하나도 안 셈

    def test_crops_grow_harvest_auto_and_batches(self):
        g = load("crops_grow_harvest")
        self.assertFalse(g["start"]["farm"]["auto"])
        sizes = {s["n"] for s in g["steps"] if s["op"] in ("press", "count")}
        self.assertGreaterEqual(len(sizes), 6)
        self.assertTrue(any(s["op"] == "buy" and s["act"] == "auto" for s in g["steps"]))
        auto_on = next(i for i, a in enumerate(g["after"]) if a["farm"]["auto"])
        auto_counts = [a["result"] for s, a in zip(g["steps"][auto_on:], g["after"][auto_on:]) if s["op"] == "count"]
        self.assertTrue(any(r and r > 0 for r in auto_counts))      # 자동 수확이 일어남
        manual = [r for s, r in results(g, "harvest")]
        self.assertTrue(any(r is None for r in manual) and any(r for r in manual))

    def test_rates_fraction_keeps_fractions(self):
        g = load("rates_fraction")
        self.assertEqual(g["rates"], {"exp": 1.3, "coin": 0.7, "grow": 2.5})
        exps = [a["farm"]["exp"] for a in g["after"]]
        self.assertTrue(all(isinstance(e, int) for e in exps))
        progress = [st["progress"] for a in g["after"] for st in a["farm"]["crops"]]
        self.assertTrue(any(isinstance(p, float) and p != int(p) for p in progress))     # 자람 2.5: 소수 진행
        self.assertTrue(any(s["op"] == "rates" for s in g["steps"]))

    def test_shop_all_covers_buys(self):
        g = load("shop_all")
        acts = {s["act"] for s in g["steps"] if s["op"] == "buy"}
        self.assertTrue({"crop", "level", "auto", "boost", "skin", "font", "effect"} <= acts)
        self.assertTrue(any(s["op"] == "level_boost" for s in g["steps"]))
        buys = [r for s, r in results(g, "buy")]
        self.assertIn(True, buys)
        self.assertIn(False, buys)
        lv = [r for s, r in results(g, "level_boost")]
        self.assertTrue({"ok", None} <= set(lv))        # 레벨 부스터가 2배 하나뿐이라 'blocked' 는 나올 수 없음 (5배는 없앰)
        self.assertEqual({r for s, r in results(g, "buy") if s["arg"] == "b5"}, {False})     # 없앤 3분 5배는 못 삼
        for op in ("skin", "font"):
            self.assertTrue({True, None} <= {r for s, r in results(g, op)}, op)
        # 레벨이 모자라 못 사는 작물: 고추는 코인은 충분한데(그 단계 직전 코인 >= 가격) 안 사짐 = 레벨 때문
        from ssalmeok.core.balance.crops import CROP_BY_NAME
        from ssalmeok.core.balance.levels import level_of
        before = [g["start"]] + g["after"][:-1]
        hits = [(b, s, a) for b, s, a in zip(before, g["steps"], g["after"])
                if s["op"] == "buy" and s["act"] == "crop" and s["arg"] == "고추"]
        self.assertTrue(hits)
        for b, s, a in hits:
            self.assertIs(a["result"], False)
            self.assertGreaterEqual(b["farm"]["coins"], CROP_BY_NAME["고추"]["price"])
            self.assertLess(level_of(b["farm"]["exp"]), CROP_BY_NAME["고추"]["unlock"])
            self.assertEqual(a["farm"]["coins"], b["farm"]["coins"])

    def test_round_price_half_even(self):
        g = load("round_price_half_even")
        from ssalmeok.core.balance.gacha import GACHA_COIN_RATIO
        from ssalmeok.core.game import Game
        from ssalmeok.core.farm import clean_farm
        with wg._Tables():                  # 내장 표만 (서버 콘텐츠가 남아 있어도 결과가 안 바뀌게)
            income = Game(clean_farm(g["start"]["farm"]), clock=lambda: 0.0).income_per_1000()
        rate = 1.0
        seen = 0
        even_floor = 0
        for step, after in zip(g["steps"], g["after"]):
            if step["op"] == "rates":
                rate = step["rates"].get("gacha_coin", rate)
            if step["op"] == "pull" and after["result"] and after["result"]["kind"] == "coin":
                x = income * GACHA_COIN_RATIO * rate
                digits = len(str(int(x)))
                unit = 10 ** (digits - 2) if digits > 2 else 1
                q = x / unit
                self.assertEqual(q - math.floor(q), 0.5, (x, unit))      # 정확히 .5
                self.assertEqual(after["result"]["amount"], int(round(q)) * unit)
                seen += 1
                if math.floor(q) % 2 == 0:
                    even_floor += 1
                    self.assertNotEqual(after["result"]["amount"], int(math.floor(q + 0.5)) * unit)   # 반올림과 다름
        self.assertGreaterEqual(seen, 6)
        self.assertGreaterEqual(even_floor, 4)

    def test_gacha_has_animal_dup_coin_and_none(self):
        g = load("gacha")
        self.assertEqual(g["rates"], {"gacha_cost": 1.5, "gacha_animal": 0.5, "gacha_coin": 2})
        pulls = [r for s, r in results(g, "pull")]
        self.assertTrue(any(r and r["kind"] == "animal" and r["count"] >= 2 for r in pulls))
        self.assertTrue(any(r and r["kind"] == "coin" for r in pulls))
        self.assertIn(None, pulls)                                    # 보석이 모자람
        self.assertTrue(any(r and r["kind"] == "gem" for r in pulls))  # 보석 결과
        ops = {s["op"] for s in g["steps"]}
        self.assertTrue({"exchange", "slot", "walk_slot", "toggle"} <= ops)
        toggles = {r for s, r in results(g, "toggle")}
        self.assertTrue({"on", "off", "full", None} <= toggles)
        self.assertTrue(any(r > 0 for s, r in results(g, "exchange")))

    def test_gacha_multi(self):
        g = load("gacha_multi")
        pulls = [r for s, r in results(g, "pulls")]
        tens = [r for s, r in results(g, "pulls") if s["n"] == 10 and r]
        self.assertTrue(any({x["kind"] for x in r} == {"animal", "coin", "gem"} for r in tens))   # 10연속에 셋이 섞임
        self.assertTrue(all(len(r) == 10 for r in tens))
        self.assertIn(None, pulls)
        for s, a, b in zip(g["steps"], g["after"], [g["start"]] + g["after"][:-1]):
            if s["op"] == "pulls" and a["result"] is None:          # 모자라거나 n < 1: 아무것도 안 바뀜
                self.assertEqual(a["farm"], b["farm"])
        odds = [r for s, r in results(g, "odds")]
        self.assertIn([1.0, 0.0, 0.0], odds)
        for o in odds:
            self.assertAlmostEqual(sum(o), 1.0)
        self.assertEqual(len({r for s, r in results(g, "gacha_coins")}), len(results(g, "gacha_coins")) - 1)  # 배율 없음 = 1

    def test_gacha_empty_pool(self):
        g = load("gacha_empty_pool")
        self.assertIs(g.get("hide_animals"), True)
        kinds = [r["kind"] for s, r in results(g, "pull") if r] +                 [x["kind"] for s, r in results(g, "pulls") if r for x in r]
        self.assertNotIn("animal", kinds)
        self.assertTrue({"coin", "gem"} <= set(kinds))
        self.assertEqual(g["after"][-1]["farm"]["animals"], {})
        self.assertLess(min(g["rng"]), 0.2)                         # 동물 자리 난수도 코인

    def test_auto_count(self):
        for name in ("crops_grow_harvest", "remote_gems"):
            r = results(load(name), "auto_count")[-1][1]
            self.assertTrue(r and all(v > 0 for v in r.values()), name)

    def test_remote_gems(self):
        g = load("remote_gems")
        rs = [r for s, r in results(g, "remote")]
        self.assertTrue(any(r["gems"] > 0 and r["clicks"] > 0 for r in rs))
        self.assertTrue(any(s["gems"] and s["gems"] > 1000 for s, r in results(g, "remote")))
        self.assertTrue(any(r["gems"] == 1000 for r in rs))           # 한 번에 받는 상한
        self.assertTrue(any(r["harvested"] > 0 for r in rs))

    def test_season_reset(self):
        g = load("season_reset")
        i = next(i for i, s in enumerate(g["steps"]) if s["op"] == "season")
        before, after = g["after"][i - 1], g["after"][i]
        self.assertGreater(before["farm"]["gems"], 0)
        self.assertEqual(after["total"], 0)                                  # 관리자 전체 초기화: 통째로 새 농장 (이슈 #219)
        self.assertEqual((after["farm"]["coins"], after["farm"]["gems"], after["farm"]["animals"]), (0, 0, {}))
        self.assertEqual(after["farm"]["counts"], {"keys": 0, "clicks": 0})
        self.assertNotIn("dev", after["farm"])
        self.assertEqual(after["farm"]["season"], g["steps"][i]["n"])
        cleaned = results(g, "clean")[0][1]                                 # 예전 기록의 프레스티지 칸은 문제 없이 빠짐
        self.assertNotIn("prestige", cleaned["farm"])
        self.assertEqual(cleaned["problems"], [])

    def test_unknown_ids_stay(self):
        g = load("unknown_ids")
        last = g["after"][-1]["farm"]
        self.assertIn("구아바", [c["id"] for c in last["crops"]])
        self.assertIn("neon_x", last["skins"])
        self.assertEqual(last["dev"], "edited")
        self.assertIn("ghost_cat", last["animals"])
        guava = next(c for c in last["crops"] if c["id"] == "구아바")
        self.assertEqual((guava["stage"], guava["progress"], guava["level"]), (1, 5.0, 3))   # 자라지 않음

    def test_farm_arcade_by_game(self):
        """오락실 게임별 셈(arcade.by_game): 있음·없음(채움)·망가짐·gems 보다 큼·이상한 키를 모두 다루고, 읽어 들인 뒤 남음"""
        g = load("farm_arcade")
        cleaned = [(s["data"], r) for s, r in results(g, "clean")]
        filled = {"word_rain": 12}                                           # 2.9.0 전 기록은 소나기가 번 것으로 읽음
        outs = [r["farm"]["arcade"]["by_game"] for _, r in cleaned]
        self.assertIn({"whack": 7, "word_rain": 5}, outs)                     # 그대로
        self.assertTrue(any(r["farm"]["arcade"]["by_game"] == filled and not r["problems"] for _, r in cleaned))   # 예전 기록
        self.assertTrue(any(r["farm"]["arcade"]["by_game"] == filled and r["problems"] == ["arcade"] for _, r in cleaned))
        self.assertIn({"whack": 4}, outs)                                     # gems 보다 큼: 줄임
        bad = [(d, r) for d, r in cleaned if isinstance(d.get("arcade"), dict)
               and isinstance(d["arcade"].get("by_game"), dict) and "Bad Id" in d["arcade"]["by_game"]]
        self.assertEqual(bad[0][1]["farm"]["arcade"]["by_game"], {"x": 4})
        self.assertEqual(bad[0][1]["problems"], ["arcade"])
        loads = [i for i, s in enumerate(g["steps"]) if s["op"] == "load"]
        self.assertEqual(g["after"][loads[0]]["farm"]["arcade"]["by_game"], filled)
        season = next(i for i, s in enumerate(g["steps"]) if s["op"] == "season")
        self.assertEqual(g["after"][season - 1]["farm"]["arcade"]["by_game"], {"whack": 7, "word_rain": 5})   # 규칙을 지나도 남음
        self.assertEqual(g["after"][season]["farm"]["arcade"], {"day": "", "gems": 0, "claimed": [], "by_game": {}})  # 전체 초기화
        self.assertEqual({r for _, r in results(g, "pay_gems")}, {0, 3, 6, 10})

    def test_basket_rules(self):
        """바구니: 손 수확이 바구니로, 꽉 차면 'full', 자동 수확(키 한 번씩·한꺼번에 계산)도 꽉 차면 멈춤, 팔기, 칸 늘리기 끝까지, 시즌 초기화"""
        from ssalmeok.core.balance.basket import BASKET_MAX, BASKET_START
        g = load("basket_rules")
        harvests = [r for _, r in results(g, "harvest")]
        self.assertIn("full", harvests)
        self.assertTrue(any(isinstance(r, int) and r > 0 for r in harvests))
        sold = [r for _, r in results(g, "sell")]
        self.assertIn(None, sold)
        self.assertIn(777, sold)                                        # 표에 없는 작물(구아바)도 적힌 값으로 팜
        remote = [r["harvested"] for _, r in results(g, "remote")]
        self.assertIn(5, remote)                                        # 남은 칸 5: 앞의 5개만
        self.assertIn(100, remote)                                      # 빈 바구니 100칸을 다 채우고 멈춤
        infos = [r for _, r in results(g, "basket")]
        self.assertTrue(any(i["free"] == 0 for i in infos))
        self.assertTrue(any(i["cap"] == BASKET_MAX and i["price"] is None for i in infos))
        buys = [r for s, r in results(g, "buy") if s["act"] == "basket"]
        self.assertEqual(buys.count(True), (BASKET_MAX - BASKET_START) // 100)
        self.assertIn(False, buys)
        seasons = [i for i, s in enumerate(g["steps"]) if s["op"] == "season"]
        self.assertEqual(g["after"][seasons[-1]]["farm"]["basket"], {"cap": BASKET_START, "crops": {}})
        for a in g["after"]:                                            # 수확은 코인이 아니라 바구니: 코인은 팔 때만 늘어남
            self.assertIn("basket", a["farm"])

    def test_farm_basket_cleaning(self):
        """바구니 정리: 칸 맞추기·문제 이름·너무 많으면 비움·모르는 작물 이름은 남음"""
        g = load("farm_basket")
        cleaned = [(s["data"], r) for s, r in results(g, "clean")]
        problems = {p for _, r in cleaned for p in r["problems"]}
        self.assertTrue({"basket", "basket.cap", "basket.crops", "basket.쌀"} <= problems)
        caps = {r["farm"]["basket"]["cap"] for _, r in cleaned}
        self.assertTrue({100, 200, 1900, 2000} <= caps)
        names = {n for _, r in cleaned for n in r["farm"]["basket"]["crops"]}
        self.assertTrue({"구아바", "__proto__", "constructor"} <= names)
        self.assertTrue(any(r["problems"] == ["basket"] and not r["farm"]["basket"]["crops"] for _, r in cleaned))

    def test_farm_life(self):
        """평생 누적(life): 정리 문제 이름, 예전 기록은 동물만 가진 수부터, 수확·판매·뽑기·교환·같이 치는 기기 보석이 쌓이고
        꽉 차서 못 담은 수확은 세지 않으며, 쓴 것은 빼지 않고 전체 초기화로 처음으로"""
        g = load("farm_life")
        problems = {p for _, r in results(g, "clean") for p in r["problems"]}
        self.assertTrue({"life", "life.harvest", "life.animals", "life.coins", "life.gems", "life.harvest.", "life.animals.x"} <= problems)
        names = {n for _, r in results(g, "clean") for n in r["farm"]["life"]["harvest"]}
        self.assertTrue({"구아바", "__proto__"} <= names)
        loads = [i for i, s in enumerate(g["steps"]) if s["op"] == "load"]
        self.assertEqual(g["after"][loads[0]]["farm"]["life"]["animals"], {"cat": 3, "ghost_cat": 2})
        harvests = [(s["name"], r, g["after"][i]["farm"]["life"]["harvest"]) for i, (s, r) in
                    enumerate((s, a["result"]) for s, a in zip(g["steps"], g["after"])) if s["op"] == "harvest"]
        full = next(h for h in harvests if h[1] == "full")
        self.assertNotIn(full[0], full[2])                              # 꽉 차서 못 담은 작물은 세지 않음
        ops = {s["op"]: a["farm"]["life"] for s, a in zip(g["steps"], g["after"])}
        self.assertGreater(ops["remote"]["gems"], 0)
        self.assertGreater(ops["exchange"]["gems"], ops["pulls"]["gems"])
        self.assertEqual(ops["level_boost"], ops["exchange"])              # 보석을 써도 줄지 않음
        seasons = [i for i, s in enumerate(g["steps"]) if s["op"] == "season"]
        self.assertEqual(g["after"][seasons[0]]["farm"]["life"], {"harvest": {}, "animals": {}, "coins": 0, "gems": 0})   # 전체 초기화
        self.assertEqual(g["after"][loads[1]]["farm"]["life"]["animals"], {"cat": 9, "dog": 2})

    def test_farm_boosts(self):
        """진행 중인 부스트(boosts, 이슈 #179): 정리 문제 이름, 사면 끝나는 시각이 적히고, 다시 읽어도 이어지며, 끝나면 칸에서 빠지고,
        모르는 것은 켜지 않아도 칸은 남고, 전체 초기화로 비워짐"""
        g = load("farm_boosts")
        problems = {p for _, r in results(g, "clean") for p in r["problems"]}
        self.assertEqual(problems, {"boosts", "boosts.crop", "boosts.level"})
        kept = [r["farm"]["boosts"] for _, r in results(g, "clean")]
        self.assertIn({"crop": {"id": "b2", "until": 1800}, "level": {"mult": 2, "until": 300}}, kept)
        self.assertIn({"crop": {"id": "nope", "until": 5}, "level": {"mult": 2.5, "until": 5}}, kept)
        steps, after = g["steps"], g["after"]
        first = next(i for i, s in enumerate(steps) if s["op"] == "count")
        self.assertEqual(after[first]["farm"]["boosts"], {"crop": {"id": "b2", "until": 1800}, "level": {"mult": 2, "until": 600}})
        loads = [i for i, s in enumerate(steps) if s["op"] == "load"]
        self.assertEqual(after[loads[0] + 1]["farm"]["boosts"], after[first]["farm"]["boosts"])      # 다시 읽어도 그대로
        self.assertFalse(after[loads[0] + 2]["result"])                                                # 켜져 있어 다시 못 삼
        self.assertEqual(after[loads[0] + 4]["farm"]["boosts"], {"crop": {"id": "b2", "until": 1800}})   # 레벨 끝남
        self.assertEqual(after[loads[0] + 6]["farm"]["boosts"], {})                                  # 작물도 끝남
        self.assertEqual(after[loads[2] + 1]["farm"]["boosts"]["crop"]["id"], "nope")                # 모르는 것은 칸 그대로
        self.assertEqual(after[loads[2] + 2]["farm"]["boosts"]["crop"]["id"], "b2")                  # 사면 덮어씀
        season = next(i for i, s in enumerate(steps) if s["op"] == "season")
        self.assertEqual(after[season]["farm"]["boosts"], {})

    def test_farm_table(self):
        """레벨디자인 v1·v2 기록을 v3 로 옮기기 (이슈 #153·#216): 표시 정리, 회수·환불, 한 번만, 해금 레벨 경계, v2 기록, 전체 초기화 뒤에도 표시"""
        g = load("farm_table")
        cleaned = results(g, "clean")
        self.assertEqual([("table" in r["farm"], r["farm"].get("table"), r["problems"]) for _, r in cleaned], [
            (False, None, []), (True, 2, []), (True, 1, []), (True, 3, []), (True, 10 ** 6, []), (False, None, ["table"]),
            (False, None, ["table"]), (False, None, ["table"]), (True, 2, []), (False, None, ["table"]),
            (False, None, ["table"]), (False, None, ["table"]), (False, None, ["table"]), (False, None, ["table"])])
        moved = [r for _, r in results(g, "table_moved")]
        refund = 300 + 800 + 1300 + 6100000 + 890000                   # 호두 Lv3 + 고구마 Lv2 (별은 v3 표에 없어 그대로 둠)
        first = {"crops": ["호두", "고구마"], "coins": refund}
        none = {"crops": [], "coins": 0}
        self.assertEqual(moved, [first, None, first, first, None, none, none, none,
                                 none, {"crops": ["쌀"], "coins": 100 + 170 + 250}, {"crops": ["쌀"], "coins": 0}])
        loads = [i for i, s in enumerate(g["steps"]) if s["op"] == "load"]
        farm = g["after"][loads[0]]["farm"]
        self.assertEqual([c["id"] for c in farm["crops"]], ["데이지", "쌀", "별", "감자", "구아바"])
        self.assertEqual(farm["crops"][1], {"id": "쌀", "level": 3, "stage": 2, "progress": 7.0})
        self.assertEqual((farm["coins"], farm["auto"], farm["table"]), (1000 + refund, True, TABLE_VERSION))
        self.assertEqual(farm["basket"], {"cap": 300, "crops": {"호두": {"n": {"3": 2}, "coins": 300}}})
        self.assertEqual(farm["life"]["coins"], 77)                     # 환불은 번 코인이 아님
        self.assertEqual(g["after"][loads[1]]["farm"]["crops"], g["steps"][loads[1]]["data"]["crops"])
        v2 = g["after"][loads[6]]["farm"]                              # v2 기록: 회수 없음, 레벨은 만렙 20 안으로
        self.assertEqual([(c["id"], c["level"]) for c in v2["crops"]], [("데이지", 20), ("국화", 20), ("호두", 3)])
        seasons = [i for i, s in enumerate(g["steps"]) if s["op"] == "season"]
        self.assertEqual(g["after"][seasons[0]]["farm"]["table"], TABLE_VERSION)
        self.assertTrue(all(a["farm"]["table"] == TABLE_VERSION for a in g["after"][loads[0]:]))

    def test_farm_quest(self):
        """퀘스트 진행도(quest) 정리: 문제 이름, 빈 기본값, 모르는 칸 이름은 모양이 맞으면 남김, seen 한도,
        예전 기록을 읽으면 지금 농장에서 seen 을 채우고 keys0 를 평생 키 입력 아래로 맞춤"""
        g = load("farm_quest")
        cleaned = results(g, "clean")
        problems = {p for _, r in cleaned for p in r["problems"]}
        self.assertTrue({"quest", "quest.day", "quest.keys0", "quest.n", "quest.seen"} <= problems)
        self.assertEqual(cleaned[0][1]["farm"]["quest"], {"day": "", "keys0": 0, "n": {}, "seen": []})
        names = {n for _, r in cleaned for n in r["farm"]["quest"]["n"]}
        self.assertIn("new_kind", names)
        self.assertNotIn("Bad", names)
        self.assertTrue(all(len(r["farm"]["quest"]["seen"]) <= 64 for _, r in cleaned))
        loads = [i for i, s in enumerate(g["steps"]) if s["op"] == "load"]
        self.assertEqual(g["after"][loads[0]]["farm"]["quest"]["seen"], ["auto", "basket_full"])
        self.assertEqual(g["after"][loads[1]]["farm"]["quest"]["seen"], [])
        self.assertEqual(g["after"][loads[2]]["farm"]["quest"]["keys0"], 300)
        seasons = [i for i, s in enumerate(g["steps"]) if s["op"] == "season"]
        self.assertEqual(g["after"][seasons[0]]["farm"]["quest"]["seen"], [])           # 전체 초기화: 처음으로
        self.assertEqual(g["after"][seasons[0]]["farm"]["quest"]["n"], {})

    def test_quest_counters(self):
        """퀘스트 카운터: 첫 roll 만 날짜를 넘김, 10연속 + 1회 = 11 (모자라면 안 셈), quest false 판매는 안 셈, 자동 수확을 사면 seen,
        하루가 지나면 다음 입력에 새로 셈(keys0 = 그때 평생 키 입력), 미래 날짜는 그대로, 꽉 차면 seen, 전체 초기화로 처음으로"""
        g = load("quest_counters")
        ops = [s["op"] for s in g["steps"]]
        after = g["after"]
        q = [a["farm"]["quest"] for a in after]
        self.assertEqual((after[0]["result"], after[1]["result"]), (True, False))
        self.assertEqual(q[0]["keys0"], g["start"]["farm"]["counts"]["keys"])
        pulls = [i for i, o in enumerate(ops) if o in ("pulls", "pull")]
        self.assertEqual(q[pulls[1]]["n"]["gacha"], 11)
        self.assertEqual(q[pulls[2]], q[pulls[1]])
        sells = [i for i, o in enumerate(ops) if o == "sell"]
        self.assertEqual([q[i]["n"].get("sell", 0) for i in sells], [1, 1, 1])
        self.assertIn("auto", q[ops.index("buy")]["seen"])
        wait = ops.index("wait")
        self.assertNotEqual(q[wait + 1]["day"], q[wait - 1]["day"])
        self.assertEqual(q[wait + 1]["keys0"], after[wait]["farm"]["counts"]["keys"])
        load_at = ops.index("load")
        self.assertEqual(q[load_at + 1]["day"], "2099-01-01")
        self.assertIn("basket_full", q[load_at + 2]["seen"])
        self.assertEqual(q[load_at + 2]["n"]["harvest"], 1)
        season = ops.index("season")
        self.assertEqual((q[season]["n"], q[season]["seen"]), ({}, []))


if __name__ == "__main__":
    unittest.main()
