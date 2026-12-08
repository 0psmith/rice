"""서버 배율과 시즌의 규칙 테스트 (화면 없이): Game 의 배율(경험치·작물 자람·수확 코인·클릭 보석), 시즌 초기화(season_reset)와
농장 시즌 번호, 배율 표시 글자, 배율·시즌 받기와 rates.json, 시즌 백업 파일 이름, 동기화의 시즌 판단(season_plan).
설계: docs/plans/2026-12-04-관리자-기능.md. 진짜 저장 폴더와 네트워크는 쓰지 않습니다."""
import copy
import json
import os
import tempfile
import unittest

from ssalmeok.core.balance.boosts import GEM_CHANCE, LEVEL_BOOSTS
from ssalmeok.core.balance.rates import DEFAULT_RATES, clean_rates, is_default
from ssalmeok.core.farm import SEASON_KEEP, clean_farm, clean_farm_report, new_farm, season_of, season_reset
from ssalmeok.core.game import Game
from ssalmeok.net import game as G
from ssalmeok.net import sync as S
from ssalmeok.net.client import ApiError, NetError, OnlineError
from ssalmeok.storage.save import parse_import, season_backup_path, write_season_backup
from ssalmeok.view.rates import rate_text, rates_badge


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeRng:
    def __init__(self, value=0.99):
        self.value = value

    def random(self):
        return self.value

    def choices(self, seq, weights=None):
        return [seq[0]]


def make(rates=None, rng=None, **farm):
    f = new_farm()
    f.update(farm)
    g = Game(f, clock=Clock(), rng=rng or FakeRng())
    if rates:
        g.set_rates(rates)
    return g


def play(g, n, step=1):
    """키 입력 n번을 step 번씩 나눠 셈 (자동 수확이 매번 일어나게)"""
    for _ in range(0, n, step):
        g.count_presses(step)


# ---------- 배율 ----------
class RatesTableTest(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(clean_rates(None), DEFAULT_RATES)
        self.assertEqual(clean_rates({"exp": 2, "grow": 1.5}), {"exp": 2.0, "grow": 1.5, "coin": 1.0, "gem": 1.0,
                                                                "gacha_animal": 0.2, "gacha_coin": 1.0,
                                                                "gacha_cost": 1.0})
        bad = {"exp": "2", "grow": 0.05, "coin": 11, "gem": True}
        self.assertEqual(clean_rates(bad), DEFAULT_RATES)
        self.assertEqual(clean_rates({"exp": float("nan"), "coin": float("inf")}), DEFAULT_RATES)
        self.assertEqual(clean_rates({"exp": 0.1, "coin": 10}), dict(DEFAULT_RATES, exp=0.1, coin=10.0))
        self.assertTrue(is_default({"exp": 1}))
        self.assertFalse(is_default({"gem": 2}))
        # 뽑기 값: 동물 확률은 0.01 ~ 1 (기본 0.2), 나머지는 배수 0.1 ~ 10 (기본 1)
        self.assertEqual(clean_rates({"gacha_animal": 0.5})["gacha_animal"], 0.5)
        for bad_p in (0.005, 1.5, "0.5", True):
            self.assertEqual(clean_rates({"gacha_animal": bad_p})["gacha_animal"], 0.2, bad_p)
        self.assertEqual(clean_rates({"gacha_animal": 0.01, "gacha_coin": 10, "gacha_cost": 0.1}),
                         dict(DEFAULT_RATES, gacha_animal=0.01, gacha_coin=10.0, gacha_cost=0.1))
        self.assertEqual(clean_rates({"gacha_cost": 11})["gacha_cost"], 1.0)
        self.assertTrue(is_default({"gacha_animal": 0.2}))
        self.assertFalse(is_default({"gacha_animal": 0.3}))


class GameRatesTest(unittest.TestCase):
    def test_default_is_unchanged(self):
        """배율이 모두 1이면 배율이 없던 때와 똑같은 결과 (정수 그대로)"""
        for auto in (False, True):
            a, b = make(auto=auto), make(auto=auto)
            self.assertFalse(b.set_rates({"exp": 1, "grow": 1, "coin": 1, "gem": 1}))
            for g in (a, b):
                play(g, 1000, 7)
                g.remote_input(12345, 50)
            self.assertEqual(a.farm, b.farm)
            self.assertEqual((a.total, a.exp), (b.total, b.exp))
            self.assertIsInstance(b.exp, int)
            self.assertIsInstance(b.farm["coins"], int)
            self.assertEqual(b.gem_chance(), GEM_CHANCE)

    def test_exp_rate(self):
        g = make({"exp": 2})
        g.count_presses(10)
        self.assertEqual((g.total, g.exp), (10, 20))             # 총 횟수는 그대로, 경험치만 배로
        g.gems = 10
        self.assertEqual(g.buy_level_boost(LEVEL_BOOSTS[0]["mult"]), "ok")
        g.count_presses(10)                                     # 레벨 부스터 2배 x 경험치 배율 2
        self.assertEqual((g.total, g.exp), (20, 60))

    def test_exp_fraction_accumulates(self):
        g = make({"exp": 1.5})
        seen = []
        for _ in range(4):
            g.count_presses(1)
            seen.append(g.exp)
            self.assertIsInstance(g.exp, int)
        self.assertEqual(seen, [1, 3, 4, 6])                    # 1.5, 3.0, 4.5, 6.0 (소수점 아래는 모았다가)
        g.set_rates({"exp": 0.1})
        g.count_presses(30)                                     # 0.1 * 30 = 3 (오차로 2가 되지 않음)
        self.assertEqual(g.exp, 9)

    def test_grow_rate(self):
        g = make({"grow": 2})
        g.count_presses(35)                                     # 데이지 첫 단계 70 = 35번 x 2
        daisy = g.crop_state("데이지")
        self.assertEqual((daisy["stage"], daisy["progress"]), (1, 0))
        self.assertEqual((g.total, g.exp), (35, 35))            # 경험치·총 횟수는 그대로
        g.set_rates({"grow": 0.5})
        g.count_presses(100)
        self.assertEqual(daisy["progress"], 50)

    def test_grow_rate_with_crop_boost(self):
        g = make({"grow": 1.5})
        g.start_boost("b2")
        self.assertEqual(g.grow_mult(), 3.0)
        g.count_presses(10)
        self.assertEqual(g.crop_state("데이지")["progress"], 30)

    def test_coin_rate_manual_and_display(self):
        g = make({"coin": 3})
        play(g, 300)
        daisy = g.crop_state("데이지")
        base = g.base_coins(daisy)
        self.assertEqual(g.harvest_coins(daisy), base * 3)      # 카드에 보이는 값도 배율 반영
        before = g.income_per_1000()
        self.assertEqual(g.harvest("데이지"), base * 3)
        self.assertEqual(g.basket_value(), base * 3)            # 수확 때 배율을 곱해 바구니에 담음 (D3)
        self.assertEqual(g.sell("데이지"), base * 3)
        self.assertEqual(g.farm["coins"], base * 3)
        self.assertEqual(make().income_per_1000(), before)      # 가격 계산은 배율 없이

    def test_coin_fraction_accumulates(self):
        g = make({"coin": 1.5})
        daisy = g.crop_state("데이지")
        base = g.base_coins(daisy)
        got = []
        for _ in range(4):
            daisy["stage"] = 3
            got.append(g.harvest("데이지"))
        self.assertEqual(sum(got), int(base * 1.5 * 4))
        self.assertIsInstance(g.farm["coins"], int)

    def test_coin_rate_auto_harvest(self):
        g, base = make({"coin": 2}, auto=True), make(auto=True)
        play(g, 3000, 3)
        play(base, 3000, 3)
        self.assertGreater(base.basket_value(), 0)
        self.assertEqual(g.basket_value(), base.basket_value() * 2)
        self.assertEqual(g.total, base.total)

    def test_gem_rate(self):
        rng = FakeRng(0.015)
        g = make(rng=rng)
        self.assertFalse(g.click(now=1.0))                      # 1% 확률: 0.015 는 못 얻음
        g.set_rates({"gem": 2})
        self.assertTrue(g.click(now=2.0))                       # 2%: 얻음
        g.set_rates({"gem": 10})
        self.assertAlmostEqual(g.gem_chance(), 0.1)
        g.rates["gem"] = 1000                                   # 규칙 표를 넘는 값이 들어와도 확률은 1을 넘지 않음
        self.assertEqual(g.gem_chance(), 1.0)

    def test_remote_input_uses_same_rates(self):
        local, remote = make({"exp": 2, "grow": 2, "coin": 3, "gem": 2}, rng=FakeRng(0.015), auto=True), \
            make({"exp": 2, "grow": 2, "coin": 3, "gem": 2}, rng=FakeRng(0.015), auto=True)
        play(local, 600)
        res = remote.remote_input(600, 5)
        self.assertEqual((remote.total, remote.exp), (local.total, local.exp))
        self.assertEqual((remote.total, remote.exp), (600, 1200))
        self.assertEqual(remote.farm["coins"], local.farm["coins"])
        self.assertEqual(res["gems"], 5)                        # 2% (0.015 < 0.02)

    def test_replace_keeps_rates_and_drops_fractions(self):
        g = make({"exp": 1.5})
        g.count_presses(1)
        g.replace(0, new_farm())
        self.assertEqual(g.rates["exp"], 1.5)
        g.count_presses(1)
        self.assertEqual(g.exp, 1)                              # 지난 기록의 0.5 는 넘어오지 않음


class BadgeTest(unittest.TestCase):
    def test_texts(self):
        self.assertIsNone(rates_badge(DEFAULT_RATES))
        self.assertIsNone(rates_badge(None))
        self.assertEqual(rates_badge({"exp": 2})[0], "🎉 경험치 ×2")
        self.assertEqual(rates_badge({"exp": 2, "gem": 2})[0], "🎉 ×2")
        text, tip = rates_badge({"exp": 2, "grow": 1.5, "coin": 3, "gem": 2})
        self.assertEqual(text, "🎉 ×3 외 3")
        self.assertIn("경험치 ×2 · 작물 자람 ×1.5 · 수확 코인 ×3 · 클릭 보석 ×2", tip)
        self.assertEqual(rates_badge({"coin": 0.5})[0], "배율 수확 코인 ×0.5")
        self.assertEqual([rate_text(v) for v in (2, 1.5, 0.25, 10.0)], ["2", "1.5", "0.25", "10"])


# ---------- 시즌: 농장 ----------
def rich_farm():
    f = new_farm()
    f.update(coins=777, auto=True, exp=5000, gems=42, skins=["green", "pink"], skin="pink",
             effects=["rain"], fonts=["default"], font="default", animals={"cat": 2, "dog": 1},
             animal_slots=4, animal_on=["cat"], walk_slots=7, walk_on=["dog"], dev="debug", season=1,
             basket={"cap": 300, "crops": {"데이지": {"n": {"3": 2}, "coins": 24}}})
    f["crops"][0].update(level=3, stage=2, progress=5.0)
    return f


class SeasonFarmTest(unittest.TestCase):
    def test_new_and_old_files(self):
        self.assertEqual(new_farm()["season"], 1)
        old = new_farm()
        del old["season"]
        self.assertEqual(clean_farm(old)["season"], 1)          # 예전 저장 파일: 1, 문제 아님
        self.assertEqual(clean_farm_report(old)[1], [])
        self.assertEqual(clean_farm(dict(new_farm(), season=3))["season"], 3)
        farm, problems = clean_farm_report(dict(new_farm(), season="x"))
        self.assertEqual((farm["season"], problems), (1, ["season"]))
        self.assertEqual(clean_farm(dict(new_farm(), season=0))["season"], 1)
        self.assertEqual([season_of(x) for x in ({}, {"season": 2}, {"season": True}, None)], [1, 2, 1, 1])

    def test_season_reset_field_by_field(self):
        f = rich_farm()
        before = copy.deepcopy(f)
        r = season_reset(f, 2)
        self.assertEqual(f, before)                             # 받은 농장은 그대로
        fresh = new_farm()
        # 처음으로: 코인(프레스티지 보상만: 경험치 5000 = 13레벨 -> 10레벨 보상 15), 작물, 자동 수확, 경험치
        self.assertEqual(r["coins"], 15)
        self.assertEqual(r["prestige"], {"n": 1, "last": {"season": 2, "level": 13, "coins": 15, "gems": 0}})
        self.assertEqual(season_reset(f, 2, reward=False)["coins"], 0)
        self.assertEqual(r["crops"], fresh["crops"])
        self.assertFalse(r["auto"])
        self.assertEqual(r["exp"], 0)
        # 남김: 보석, 동물과 칸·켜 둔 것, 스킨·글꼴·효과, 'dev' 표시
        for k in ("gems", "animals", "animal_slots", "animal_on", "walk_slots", "walk_on",
                  "skins", "skin", "fonts", "font", "effects", "dev"):
            self.assertEqual(r[k], f[k], k)
        self.assertEqual(r["season"], 2)
        self.assertEqual(set(r), set(f))                        # 모든 항목을 정함 (새 항목이 생기면 이 테스트가 알려 줌)
        self.assertEqual(r["basket"], fresh["basket"])         # 바구니는 내용·칸 모두 처음으로 (주인 결정 D4)
        self.assertEqual(set(SEASON_KEEP) | {"coins", "crops", "auto", "exp", "season", "basket", "table"},
                         set(new_farm()) | {"dev"})
        self.assertEqual(r["table"], fresh["table"])           # 새 시즌 농장은 지금 레벨디자인 표 (이슈 #153)
        self.assertEqual(clean_farm(r), r)
        r["animals"]["cat"] = 9
        self.assertEqual(f["animals"]["cat"], 2)                # 복사본

    def test_reset_without_dev_mark(self):
        f = rich_farm()
        del f["dev"]
        self.assertNotIn("dev", season_reset(f, 2))


# ---------- 시즌: 백업 파일 ----------
class SeasonBackupTest(unittest.TestCase):
    def test_names_never_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p1 = write_season_backup(d, 1, 500, {"qt_pos": [1, 2], "topmost": True}, rich_farm())
            self.assertEqual(os.path.basename(p1), "data.json.season-1.bak")
            p2 = write_season_backup(d, 1, 7, {}, new_farm())
            self.assertEqual(os.path.basename(p2), "data.json.season-1-2.bak")
            self.assertEqual(os.path.basename(season_backup_path(d, 1)), "data.json.season-1-3.bak")
            with open(p1, encoding="utf-8") as f:
                total, settings, farm = parse_import(f.read())  # 불러오기로 다시 쓸 수 있는 모양
            self.assertEqual((total, farm["coins"]), (500, 777))
            self.assertNotIn("qt_pos", settings)


# ---------- 배율·시즌 받기 (net/game.py) ----------
class RpcClient:
    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def rpc(self, name, args=None):
        self.calls.append(name)
        a = self.answers[name]
        if isinstance(a, Exception):
            raise a
        return a


class NetGameTest(unittest.TestCase):
    def test_rates(self):
        self.assertEqual(G.game_rates(RpcClient({"game_rates": {"exp": 2, "grow": 1, "coin": 1, "gem": 1}})),
                         dict(DEFAULT_RATES, exp=2.0))
        self.assertEqual(G.game_rates(RpcClient({"game_rates": {"exp": 99, "gem": "x"}})), DEFAULT_RATES)
        for odd in ({"odd": 1}, [], "x", None):
            with self.assertRaises(G.GameConfigError):
                G.game_rates(RpcClient({"game_rates": odd}))

    def test_season(self):
        ok = [{"id": 2, "name": "겨울", "started_at": "2026-12-11T00:00:00+00:00"}]
        self.assertEqual(G.current_season(RpcClient({"current_season": ok}))["id"], 2)
        for odd in ([], {}, [{"id": 0}], [{"id": "2"}], [{"id": True}], None, "x"):
            self.assertIsNone(G.current_season(RpcClient({"current_season": odd})), odd)

    def test_fetch_and_old_server(self):
        c = RpcClient({"game_rates": {"exp": 2}, "current_season": ApiError(404, "PGRST202", "no function")})
        rates, season = G.fetch(c)
        self.assertEqual((rates["exp"], season), (2.0, None))
        with self.assertRaises(NetError):
            G.fetch(RpcClient({"game_rates": NetError()}))

    def test_cache(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(G.load_cache(d), (DEFAULT_RATES, None))       # 받은 적 없음: 1
            self.assertTrue(G.save_cache(d, {"exp": 2}, {"id": 3, "name": "봄"}))
            rates, season = G.load_cache(d)
            self.assertEqual((rates["exp"], season["id"]), (2.0, 3))
            with open(os.path.join(d, G.CACHE_NAME), "w", encoding="utf-8") as f:
                f.write("{broken")
            self.assertEqual(G.load_cache(d), (DEFAULT_RATES, None))
            with open(os.path.join(d, G.CACHE_NAME), "w", encoding="utf-8") as f:
                json.dump({"rates": {"exp": 50}}, f)
            self.assertEqual(G.load_cache(d)[0], DEFAULT_RATES)


# ---------- 동기화의 시즌 판단 (순수) ----------
def farm(coins=0, exp=0, gems=0, animals=None, season=1):
    f = new_farm()
    f.update(coins=coins, exp=exp, gems=gems, animals=animals or {}, season=season)
    return f


A = (500, farm(coins=50, exp=500, gems=3, animals={"cat": 1}))
H_A = S.record_hash(*A)


def row(rec, updated="s1", device="other"):
    return {"user_id": "u", "total": rec[0], "farm": rec[1], "level": 1, "updated_at": updated,
            "device_id": device, "device_name": "노트북"}


def plan(state, local, server, season, user="u"):
    d = S.decide_start(state, *local, server, "me", user, 2_000_000_000.0)
    return S.season_plan(d, state, *local, server, season, user)


class SeasonPlanTest(unittest.TestCase):
    synced = {"user_id": "u", "last_synced_local_hash": H_A, "last_synced_server_updated_at": "s1"}

    def test_unknown_season_or_same_season_is_unchanged(self):
        d0 = S.decide_start(self.synced, *A, row(A), "me", "u", 0)
        self.assertIs(S.season_plan(d0, self.synced, *A, row(A), None, "u")[0], d0)
        d, srv = plan(self.synced, A, row(A), 1)
        self.assertEqual((d.action, d.moved, d.local_reset, d.stale), (S.NOTHING, False, False, False))

    def test_both_old_nothing_becomes_upload_of_reset(self):
        d, srv = plan(self.synced, A, row(A), 2)
        self.assertEqual(d.action, S.UPLOAD)
        self.assertTrue(d.local_reset and d.moved and d.stale)
        self.assertEqual(d.old_season, 1)
        total, f = d.record
        self.assertEqual((total, f["season"], f["coins"], f["exp"], f["gems"], f["animals"]), (0, 2, 0, 0, 3, {"cat": 1}))
        self.assertEqual((srv["total"], srv["farm"]["season"], srv[S.STALE]), (0, 2, True))
        self.assertEqual(d.local["total"], 0)

    def test_local_changed_uploads_reset(self):
        played = (600, farm(coins=60, exp=600, gems=3, animals={"cat": 1}))
        d, _ = plan(self.synced, played, row(A), 2)
        self.assertEqual(d.action, S.UPLOAD)
        self.assertTrue(d.local_reset)

    def test_other_device_already_moved_to_new_season(self):
        """다른 기기가 먼저 새 시즌으로 올림: 이 컴퓨터는 바뀐 것이 없으면 서버 것을 받음 (이 컴퓨터 기록은 백업 대상)"""
        new = (30, farm(coins=3, exp=30, gems=3, animals={"cat": 1}, season=2))
        d, srv = plan(self.synced, A, row(new, updated="s2"), 2)
        self.assertEqual(d.action, S.DOWNLOAD)
        self.assertFalse(d.stale)
        self.assertTrue(d.local_reset)
        self.assertNotIn(S.STALE, srv)

    def test_download_old_server_record_for_empty_local(self):
        """이 기기에서 처음이고 이 컴퓨터 기록이 비었음: 서버의 지난 시즌 기록을 초기화해서 받음 (빈 기록은 백업하지 않음)"""
        d, srv = plan({}, (0, new_farm()), row(A), 2)
        self.assertEqual(d.action, S.DOWNLOAD)
        self.assertTrue(d.stale)
        self.assertFalse(d.local_reset)
        self.assertEqual((srv["total"], srv["farm"]["season"], srv["farm"]["animals"]), (0, 2, {"cat": 1}))

    def test_new_account_keeps_local_progress(self):
        d, srv = plan({}, A, None, 3)
        self.assertEqual(d.action, S.UPLOAD)
        self.assertFalse(d.local_reset)
        self.assertTrue(d.moved)
        self.assertEqual((d.record[0], d.record[1]["coins"], d.record[1]["season"]), (500, 50, 3))
        self.assertIsNone(srv)

    def test_known_device_without_server_record_resets(self):
        d, _ = plan(self.synced, A, None, 2)
        self.assertEqual(d.action, S.UPLOAD)
        self.assertTrue(d.local_reset)

    def test_conflict_shows_reset_summaries(self):
        b = (900, farm(coins=90, exp=900, gems=7, animals={"dog": 1}))
        d, srv = plan({"user_id": "u", "last_synced_local_hash": "zzz", "last_synced_server_updated_at": "s0"},
                      A, row(b), 2)
        self.assertEqual(d.action, S.CONFLICT)
        self.assertEqual((d.local["total"], d.local["gems"], d.server["total"], d.server["gems"]), (0, 3, 0, 7))
        self.assertTrue(srv[S.STALE])

    def test_other_device_and_outdated_untouched(self):
        import time
        active = row(A, updated=S.datetime.datetime.fromtimestamp(time.time(), S.datetime.timezone.utc).isoformat())
        d0 = S.decide_start(self.synced, *A, active, "me", "u", time.time())
        self.assertEqual(d0.action, S.OTHER_DEVICE)
        d, srv = S.season_plan(d0, self.synced, *A, active, 2, "u")
        self.assertIs(d, d0)
        self.assertIs(srv, active)

    def test_season_number_ahead_is_clamped(self):
        ahead = (500, farm(coins=50, exp=500, season=5))
        d, _ = plan({}, ahead, None, 2)
        self.assertEqual((d.record[0], d.record[1]["coins"], d.record[1]["season"]), (500, 50, 2))
        self.assertFalse(d.local_reset)


class SeasonErrorTest(unittest.TestCase):
    def test_error_is_online_error(self):
        e = S.SeasonChangedError(3)
        self.assertIsInstance(e, OnlineError)
        self.assertEqual(e.season, 3)


if __name__ == "__main__":
    unittest.main()
