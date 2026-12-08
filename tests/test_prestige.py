"""프레스티지(시즌 초기화 보상, 이슈 #191) 테스트 (화면 없이):
보상 표·경계(9·10·19·1000레벨), season_reset 의 보상·회차·last·평생 누적, 농장 'prestige' 정리, 동기화 해시와
시즌 판단(season_plan: 한 번만 받음, 두 시즌 건너뜀, 잃는 것이 없는 기록은 회차가 오르지 않음), 새 시즌 안내 줄."""
import copy
import json
import unittest

from ssalmeok.core.balance import prestige as table
from ssalmeok.core.balance.levels import LEVELS, level_of
from ssalmeok.core.farm import (COIN_MAX, PRESTIGE_N_MAX, SEASON_KEEP, clean_farm, clean_farm_report, new_farm, prestige_n,
                                season_reset)
from ssalmeok.core.prestige import prestige_reward, reward_level
from ssalmeok.net import sync as S
from ssalmeok.view.online import prestige_line


def exp_of(level):
    """레벨 level 이 막 된 경험치"""
    return LEVELS[level - 1]


def played(level, **kw):
    f = new_farm()
    f.update(exp=exp_of(level), coins=777, gems=42, auto=True, **kw)
    return f


class TableTest(unittest.TestCase):
    def test_anchor_values(self):
        coins = dict(table.PRESTIGE_COINS)
        want = {10: 15, 20: 90, 50: 1_840, 100: 19_640, 500: 15_353_240, 810: 206_853_240, 1000: 817_853_240}
        self.assertEqual({k: coins[k] for k in want}, want)

    def test_shape(self):
        lv = [x for x, _ in table.PRESTIGE_COINS]
        self.assertEqual(lv, list(range(10, 1001, 10)))
        c = [x for _, x in table.PRESTIGE_COINS]
        self.assertEqual(c, sorted(c))                          # 누적이라 줄어들지 않음
        self.assertLess(c[-1], COIN_MAX)
        self.assertEqual(len(LEVELS), lv[-1])                   # 표의 끝 = 최고 레벨
        self.assertEqual(table.PRESTIGE_GEMS_PER_100, 0)        # 기획 답 전까지 0


class RewardTest(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(prestige_reward(0), (0, 0, 0))
        self.assertEqual(prestige_reward(exp_of(9)), (0, 0, 0))
        self.assertEqual(prestige_reward(exp_of(10) - 1), (0, 0, 0))     # 아직 9레벨
        self.assertEqual(prestige_reward(exp_of(10)), (10, 15, 0))
        self.assertEqual(prestige_reward(exp_of(19)), (10, 15, 0))       # 10 단위로 내림
        self.assertEqual(prestige_reward(exp_of(20) - 1), (10, 15, 0))
        self.assertEqual(prestige_reward(exp_of(20)), (20, 90, 0))
        self.assertEqual(prestige_reward(exp_of(999)), (990, 761_853_240, 0))
        self.assertEqual(prestige_reward(exp_of(1000)), (1000, 817_853_240, 0))
        self.assertEqual(prestige_reward(exp_of(1000) * 10), (1000, 817_853_240, 0))   # 최고 레벨 넘어도 그대로

    def test_weird_exp_is_zero(self):
        for bad in (-1, None, "100000", True, float("nan"), float("inf")):
            self.assertEqual(reward_level(bad), 0, bad)

    def test_gems_per_100(self):
        from unittest import mock
        from ssalmeok.core import prestige as P
        with mock.patch.object(P, "PRESTIGE_GEMS_PER_100", 3):
            self.assertEqual(P.prestige_reward(exp_of(99))[2], 0)
            self.assertEqual(P.prestige_reward(exp_of(100))[2], 3)
            self.assertEqual(P.prestige_reward(exp_of(412))[2], 12)
            self.assertEqual(P.prestige_reward(exp_of(1000))[2], 30)


class SeasonResetTest(unittest.TestCase):
    def test_reward_counter_last_and_life(self):
        f = played(412, prestige={"n": 3, "last": {"season": 2, "level": 50, "coins": 1840, "gems": 0}})
        f["life"]["coins"], f["life"]["gems"] = 1000, 5
        before = copy.deepcopy(f)
        r = season_reset(f, 4)
        self.assertEqual(f, before)                                       # 받은 농장은 그대로
        self.assertEqual((r["coins"], r["gems"], r["exp"], r["auto"]), (6_003_240, 42, 0, False))
        self.assertEqual(r["prestige"], {"n": 4, "last": {"season": 4, "level": 412, "coins": 6_003_240, "gems": 0}})
        self.assertEqual((r["life"]["coins"], r["life"]["gems"]), (1000 + 6_003_240, 5))
        self.assertEqual(clean_farm(json.loads(json.dumps(r))), r)        # 저장했다 읽어도 그대로

    def test_below_10_still_counts(self):
        r = season_reset(played(9), 2)
        self.assertEqual((r["coins"], r["prestige"]), (0, {"n": 1, "last": {"season": 2, "level": 9, "coins": 0, "gems": 0}}))

    def test_gems_and_caps(self):
        from unittest import mock
        from ssalmeok.core import farm as F
        f = played(1000, life={"harvest": {}, "animals": {}, "coins": COIN_MAX - 5, "gems": 10 ** 12})
        with mock.patch.object(F, "prestige_reward", lambda exp: (1000, 817_853_240, 30)):
            r = season_reset(f, 2)
        self.assertEqual((r["coins"], r["gems"]), (817_853_240, 72))
        self.assertEqual((r["life"]["coins"], r["life"]["gems"]), (COIN_MAX, 10 ** 12))   # 상한까지
        self.assertEqual(r["prestige"]["last"]["gems"], 30)

    def test_old_farm_without_prestige_and_n_cap(self):
        f = played(30)
        del f["prestige"]
        del f["life"]
        r = season_reset(f, 2)
        self.assertEqual(r["prestige"]["n"], 1)
        self.assertEqual(r["life"]["coins"], 370)
        self.assertEqual(season_reset(played(30, prestige={"n": PRESTIGE_N_MAX}), 2)["prestige"]["n"], PRESTIGE_N_MAX)
        self.assertEqual(season_reset(played(30, prestige="x"), 2)["prestige"]["n"], 1)

    def test_kept_across_reset_and_twice(self):
        self.assertIn("prestige", SEASON_KEEP)
        r = season_reset(season_reset(played(100), 2), 3)
        self.assertEqual(r["prestige"], {"n": 2, "last": {"season": 3, "level": 1, "coins": 0, "gems": 0}})

    def test_without_reward(self):
        r = season_reset(played(412), 2, reward=False)
        self.assertEqual((r["coins"], r["prestige"]), (0, {"n": 0}))


class CleanTest(unittest.TestCase):
    LAST = {"season": 3, "level": 412, "coins": 6_003_240, "gems": 0}

    def check(self, raw, want, problems):
        farm, got = clean_farm_report(dict(new_farm(), prestige=raw))
        self.assertEqual((farm["prestige"], got), (want, problems), raw)

    def test_default_and_old_file(self):
        self.assertEqual(new_farm()["prestige"], {"n": 0})
        old = new_farm()
        del old["prestige"]
        self.assertEqual(clean_farm_report(old), (new_farm(), []))
        self.check(None, {"n": 0}, [])

    def test_cases(self):
        self.check({"n": 4, "last": self.LAST, "junk": 1}, {"n": 4, "last": self.LAST}, [])
        self.check({"n": 4, "last": dict(self.LAST, extra=1)}, {"n": 4, "last": self.LAST}, [])
        self.check({"n": 4, "last": None}, {"n": 4}, [])
        self.check("x", {"n": 0}, ["prestige"])
        self.check([], {"n": 0}, ["prestige"])
        for bad in (-1, 1.5, "3", True, None, PRESTIGE_N_MAX + 1):
            self.check({"n": bad}, {"n": 0}, ["prestige.n"])
        self.check({"n": PRESTIGE_N_MAX}, {"n": PRESTIGE_N_MAX}, [])
        for bad in ("x", [], {"season": 3}, dict(self.LAST, season=0), dict(self.LAST, coins=-1),
                    dict(self.LAST, gems=1.5), dict(self.LAST, level=True), dict(self.LAST, coins=COIN_MAX + 1)):
            self.check({"n": 2, "last": bad}, {"n": 2}, ["prestige.last"])
        with self.assertRaises(ValueError):
            clean_farm(dict(new_farm(), prestige={"n": -1}), strict=True)

    def test_prestige_n(self):
        self.assertEqual([prestige_n(x) for x in ({}, None, {"prestige": {"n": 3}}, {"prestige": {"n": True}},
                                                  {"prestige": "x"})], [0, 0, 3, 0, 0])


# ---------- 동기화 ----------
def row(rec, updated="s1", device="other"):
    return {"user_id": "u", "total": rec[0], "farm": rec[1], "level": 1, "updated_at": updated,
            "device_id": device, "device_name": "노트북"}


def plan(state, local, server, season, user="u"):
    d = S.decide_start(state, *local, server, "me", user, 2_000_000_000.0)
    return S.season_plan(d, state, *local, server, season, user)


class SyncTest(unittest.TestCase):
    A = (exp_of(412), played(412))

    def synced(self, rec):
        return {"user_id": "u", "last_synced_local_hash": S.record_hash(*rec), "last_synced_server_updated_at": "s1"}

    def test_hash_ignores_default(self):
        f = new_farm()
        old = copy.deepcopy(f)
        del old["prestige"]
        self.assertEqual(S.record_hash(0, f), S.record_hash(0, old))       # 항목을 모르는 예전 앱과 같게
        self.assertNotEqual(S.record_hash(0, f), S.record_hash(0, dict(f, prestige={"n": 1})))

    def test_plan_grants_once(self):
        """이 컴퓨터 기록과 서버 기록이 같은 지난 시즌 기록: 둘 다 같은 결과로 초기화되고, 올리는 것은 하나뿐 (두 번 받지 않음)"""
        d, srv = plan(self.synced(self.A), self.A, row(self.A), 2)
        self.assertEqual(d.action, S.UPLOAD)
        self.assertTrue(d.local_reset)
        total, f = d.record
        self.assertEqual((total, f["coins"], f["prestige"]["n"]), (0, 6_003_240, 1))
        self.assertEqual(S.record_hash(*d.record), S.record_hash(srv["total"], srv["farm"]))   # 같은 입력 -> 같은 결과
        # 올린 뒤 다시 판단해도 (이미 새 시즌) 또 받지 않음
        d2, _ = plan(self.synced(d.record), d.record, row(d.record, updated="s1"), 2)
        self.assertEqual((d2.action, d2.local_reset, d2.record[1]["prestige"]["n"]), (S.NOTHING, False, 1))

    def test_skipped_two_seasons_resets_once(self):
        d, _ = plan(self.synced(self.A), self.A, row(self.A), 3)
        self.assertEqual(d.record[1]["prestige"], {"n": 1, "last": {"season": 3, "level": 412, "coins": 6_003_240, "gems": 0}})

    def test_new_account_first_upload_does_not_reward(self):
        d, _ = plan({}, self.A, None, 3)
        self.assertFalse(d.local_reset)
        self.assertEqual((d.record[1]["coins"], d.record[1]["exp"], d.record[1]["prestige"]), (777, exp_of(412), {"n": 0}))

    def test_nothing_lost_does_not_count(self):
        """새로 시작한 기록(잃을 것이 없음)이 지난 시즌 번호면: 초기화로 치지 않고 번호만 (회차도 그대로)"""
        fresh = (0, new_farm())
        d, srv = plan(self.synced(fresh), fresh, row(fresh), 2)
        self.assertFalse(d.local_reset)
        self.assertEqual((d.record[1]["season"], d.record[1]["prestige"]), (2, {"n": 0}))
        self.assertEqual((srv["farm"]["season"], srv["farm"]["prestige"]), (2, {"n": 0}))
        total, f, reset = S.to_season(*fresh, 2)
        self.assertEqual((total, f["season"], f["prestige"], reset), (0, 2, {"n": 0}, False))

    def test_download_stale_server_record_rewards_server_level(self):
        d, srv = plan({}, (0, new_farm()), row(self.A), 2)
        self.assertEqual(d.action, S.DOWNLOAD)
        self.assertEqual((srv["farm"]["coins"], srv["farm"]["prestige"]["n"]), (6_003_240, 1))


class NoticeTest(unittest.TestCase):
    def test_line(self):
        r = season_reset(played(412, prestige={"n": 3}), 4)
        self.assertEqual(prestige_line(r), "지난 시즌 Lv 412 → 코인 6,003,240 · 4회차")
        self.assertEqual(prestige_line(r, 4), "지난 시즌 Lv 412 → 코인 6,003,240 · 4회차")
        self.assertEqual(prestige_line(r, 5), "")                       # 다른 시즌의 기록
        self.assertEqual(prestige_line(season_reset(played(7), 2)), "지난 시즌 Lv 7 → 보상 없음 · 1회차")
        last = {"season": 2, "level": 1000, "coins": 817_853_240, "gems": 30}
        self.assertEqual(prestige_line({"prestige": {"n": 2, "last": last}}),
                         "지난 시즌 Lv 1000 → 코인 817,853,240 · 보석 30 · 2회차")
        for farm in (None, {}, new_farm(), {"prestige": {"n": 1, "last": dict(last, coins=-1)}}, {"prestige": "x"}):
            self.assertEqual(prestige_line(farm), "", farm)

    def test_level_matches_level_of(self):
        r = season_reset(played(412), 2)
        self.assertEqual(r["prestige"]["last"]["level"], level_of(exp_of(412)))


if __name__ == "__main__":
    unittest.main()
