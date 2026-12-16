"""밤의 농장 지키기: 한 판의 규칙 (이동, 무기, 적과 보스, 웨이브, 강화, 점수)"""
import dataclasses
import math
import random
import unittest

from ssalmeok.core.arcade.night_farm import check
from ssalmeok.core.arcade.night_farm.enemies import Enemy
from ssalmeok.core.arcade.night_farm.tonight import tonight
from ssalmeok.core.arcade.night_farm.upgrades import UPGRADES
from ssalmeok.core.arcade.night_farm.world import Input, World
from ssalmeok.core.balance import night_farm as B
from ssalmeok.devtools.night_farm_bot import Bot

DT = 1 / 60
CFG = {"max_kps": 8}


def make(rule="calm", map_id="paddy", seed=1):
    """시험용 판: 첫 웨이브가 시작되지 않게 멈춰 두고 폭발통을 치움"""
    night = dataclasses.replace(tonight("2026-12-17"), rule_id=rule, map_id=map_id)
    w = World(night, random.Random(seed))
    w.wait, w.barrels = 1e9, []
    w.wave = 1
    return w


def put(w, kind, dist=3.0, **kw):
    """바라보는 쪽 dist 칸 앞에 적 하나"""
    e = Enemy(kind, w.x + math.cos(w.ang) * dist, w.y + math.sin(w.ang) * dist, rng=w.rng, **kw)
    w.en.append(e)
    return e


def run(w, seconds, inp=None, until=None):
    out = []
    for _ in range(round(seconds / DT)):
        out += w.step(DT, inp or Input())
        if until and until(out):
            break
    return out


def names(ev):
    return [e[0] for e in ev]


class MoveTest(unittest.TestCase):
    def test_walk_and_wall(self):
        w = make()
        y = w.y
        run(w, 1, Input(fwd=1))
        self.assertAlmostEqual(y - w.y, B.PLAYER_SPEED, delta=0.6)
        run(w, 20, Input(fwd=1))
        self.assertFalse(w.map.solid(w.x, w.y, B.PLAYER_R))

    def test_dash(self):
        w = make()
        y = w.y
        ev = run(w, B.DASH_SECONDS, Input(fwd=1, dash=True))
        self.assertEqual(names(ev).count("dash"), 1)
        self.assertGreater(y - w.y, 2.0)
        w = make()
        w.step(DT, Input(fwd=1, dash=True))
        w.hurt(30, 0, 0)
        self.assertEqual(w.hp, B.PLAYER_HP)                 # 대시 중에는 안 맞음

    def test_long_frame_is_capped(self):
        """화면이 멎었다 돌아와도 벽을 뚫거나 한꺼번에 맞지 않음"""
        w = make()
        put(w, "hopper", 2)
        y = w.y
        w.step(30.0, Input(fwd=1, dash=True))
        self.assertLess(y - w.y, 1.0)
        self.assertEqual(w.hp, B.PLAYER_HP)
        self.assertLess(w.time, 0.1)
        for _ in range(400):
            w.step(5.0, Input(fwd=1, side=1, dash=True))
            self.assertFalse(w.map.solid(w.x, w.y, B.PLAYER_R))

    def test_rain_is_slippery(self):
        dry, wet = make(), make("rain")
        for w in (dry, wet):
            run(w, 1, Input(side=1))
            run(w, 0.2)
        self.assertGreater(abs(wet.vx), abs(dry.vx) * 2)


class GunTest(unittest.TestCase):
    def test_shotgun_kills_a_hopper(self):
        w = make()
        e = put(w, "hopper", 2)
        ev = w.step(DT, Input(fire=True))
        self.assertTrue(e.dead)
        self.assertEqual(names(ev).count("shot"), 1)
        self.assertEqual(w.score, 100)
        self.assertEqual(w.counts(), {"wave": 1, "kills": 1, "elites": 0, "bosses": 0})
        self.assertEqual(w.en, [])

    def test_wall_blocks(self):
        w = make()
        w.x, w.y, w.ang = 2.5, 4.5, 0.0                     # 앞(오른쪽)에 짚더미가 있음
        e = put(w, "hopper", 6)
        w.step(DT, Input(fire=True))
        self.assertEqual(e.hp, e.max_hp)

    def test_far_shots_are_weaker(self):
        got = []
        for dist in (4, 8):
            w = make()
            w.have, w.ammo, w.gun, w.y = [True, True, False], [-1, 50, 0], 1, 14.5
            e = put(w, "boar", dist)
            for _ in range(400):
                w.step(DT, Input(fire=True))
                if e.hp < e.max_hp:
                    break
                e.x, e.y = w.x, w.y - dist
            got.append(e.max_hp - e.hp)
        self.assertAlmostEqual(got[0], 9)
        self.assertAlmostEqual(got[1], 9 * B.FAR_MULT)

    def test_new_guns_at_waves_2_and_3(self):
        w = make()
        for n, have, gun in ((2, [True, True, False], 1), (3, [True, True, True], 2)):
            w._start(n)
            w.queue = []
            self.assertEqual(w.have, have)
            self.assertIn(("wave", n, w.night.waves[n - 1], gun), w.ev)
            w.state = "play"
            run(w, 0.5)
            w.state = "play"
            self.assertEqual(w.gun, gun)
            self.assertEqual(w.ammo[gun], B.GUNS[gun]["ammo"])

    def test_empty_gun_switches(self):
        w = make()
        w.have, w.ammo, w.gun = [True, True, False], [-1, 1, 0], 1
        run(w, 1, Input(fire=True))
        self.assertEqual((w.gun, w.ammo[1]), (0, 0))

    def test_melon_explodes_and_chains(self):
        w = make()
        w.have, w.ammo, w.gun = [True, True, True], [-1, 0, 5], 2
        a, b = put(w, "hopper", 4), put(w, "hopper", 4.8)
        w.barrels.append(Enemy("barrel", a.x + 1, a.y))
        ev = run(w, 1, Input(fire=True), until=lambda o: "explode" in names(o))
        self.assertTrue(a.dead and b.dead)
        self.assertEqual([e[5] for e in ev if e[0] == "explode"], ["melon", "barrel"])
        self.assertEqual(w.ammo[2], 4)


class ScoreTest(unittest.TestCase):
    def test_combo_and_rule_mult(self):
        w = make("angry")
        for i in range(30):
            w._kill(Enemy("hopper", 5, 5), "gun")
        want = sum(int(100 * min(5, 1 + c // 5) * B.RULES["angry"]["mult"]) for c in range(1, 31))
        self.assertEqual(w.score, want)
        self.assertEqual(w.combo_mult, 5)
        e = put(w, "crow", 5)
        e.pain = 99                                         # 가만히 있는 적이 있어야 콤보 시간이 흐름
        run(w, B.COMBO_SECONDS + 0.2)
        self.assertEqual(w.combo, 30)                       # 성난 떼: 콤보가 더 오래 감
        run(w, 0.4)
        self.assertEqual(w.combo, 0)

    def test_combo_waits_between_waves(self):
        w = make()
        w._kill(Enemy("hopper", 5, 5), "gun")
        run(w, 10)
        self.assertEqual(w.combo, 1)

    def test_elite(self):
        w = make()
        e = put(w, "hopper", 3, elite=True)
        plain = B.ENEMIES["hopper"]
        self.assertEqual(e.hp, plain["hp"] * B.ELITE_HP)
        w._kill(e, "gun")
        self.assertEqual(w.score, 300)
        self.assertEqual(w.counts()["elites"], 1)
        self.assertEqual(len(w.items), 1)                   # 꼭 떨어뜨림


class EnemyTest(unittest.TestCase):
    def test_hopper_bites(self):
        w = make()
        put(w, "hopper", 3)
        ev = run(w, 4, until=lambda o: "hurt" in names(o))
        self.assertIn("hurt", names(ev))
        self.assertEqual(w.hp, B.PLAYER_HP - B.ENEMIES["hopper"]["dmg"])

    def test_hopper_walks_around_walls(self):
        w = make()
        w.x, w.y = 2.5, 4.5
        w.flow = w.map.flow(w.x, w.y)
        w.en.append(Enemy("hopper", 8.5, 4.5, rng=w.rng))   # 사이에 짚더미
        ev = run(w, 8, until=lambda o: "hurt" in names(o))
        self.assertIn("hurt", names(ev))

    def test_nobody_gets_stuck_on_a_corner(self):
        """보이지만 몸이 벽 모서리에 걸리는 자리에서도 다가옴 (땅속 두더지가 걸려 웨이브가 끝나지 않던 문제)"""
        for (px, py), (ex, ey) in (((21.23, 9.37), (21.23, 6.54)), ((2.74, 5.21), (5.43, 5.21))):
            for kind in ("mole", "boar", "hopper"):
                w = make(map_id="orchard")
                w.x, w.y = px, py
                w.flow = w.map.flow(px, py)
                e = Enemy(kind, ex, ey, elite=True, rng=w.rng)
                e.cd = 99
                if kind == "mole":
                    e.set("under")
                w.en.append(e)
                run(w, 5, until=lambda o: math.hypot(e.x - w.x, e.y - w.y) < 1.7)
                self.assertLess(math.hypot(e.x - w.x, e.y - w.y), 1.7, (kind, ex, ey))

    def test_shooters(self):
        for kind, shot in (("crow", "ember"), ("wasp", "sting")):
            w = make()
            put(w, kind, 5)
            run(w, 4, until=lambda o: w.bad)
            self.assertEqual(w.bad[0][6], shot)
            run(w, 3, until=lambda o: "hurt" in names(o))
            self.assertLess(w.hp, B.PLAYER_HP)

    def test_bomber(self):
        w = make()
        put(w, "bomber", 2)
        ev = run(w, 3, until=lambda o: "explode" in names(o))
        self.assertIn("explode", names(ev))
        self.assertLess(w.hp, B.PLAYER_HP)
        self.assertEqual(w.kills, 0)                        # 스스로 터진 것은 잡은 것이 아님
        w = make()                                          # 먼저 쏘면 둘레의 적도 휘말림
        a, b = put(w, "bomber", 5), put(w, "hopper", 5.8)
        w.damage(a, 99)
        self.assertTrue(b.dead)
        self.assertEqual(w.kills, 2)

    def test_boar_charges_and_stuns(self):
        w = make()
        e = put(w, "boar", 5)
        e.cd = 0
        run(w, 0.3)
        self.assertEqual(e.st, "windup")
        w.x += 3                                            # 비켜서면 벽까지 달려감
        ev = run(w, 0.5, until=lambda o: e.st == "charge")
        e.ax, e.ay = 0.0, 1.0
        e.y = 21.0
        ev = run(w, 2, until=lambda o: "stun" in names(o))
        self.assertIn(("stun", e), ev)
        self.assertEqual(e.st, "stun")

    def test_mole_digs(self):
        w = make()
        e = put(w, "mole", 7)
        run(w, 4, until=lambda o: e.under)
        self.assertTrue(e.under)
        hp = e.hp
        w.damage(e, 50)
        self.assertEqual(e.hp, hp)                          # 땅속에서는 안 맞음
        ev = run(w, 4, until=lambda o: not e.under)
        self.assertIn("dig", names(ev))
        self.assertLess(math.hypot(e.x - w.x, e.y - w.y), 2)
        run(w, 1)
        self.assertLess(w.hp, B.PLAYER_HP)

    def test_pumpkin(self):
        w = make()
        e = put(w, "pumpkin", 6, wave=5)
        e.cd = 0
        run(w, 2, until=lambda o: w.bad)
        self.assertEqual(len(w.bad), 9)
        e.hp, e.cd, w.bad = e.max_hp * 0.4, 0, []
        e.set("walk")
        run(w, 2, until=lambda o: w.bad)
        self.assertEqual(len(w.bad), 14)

    def test_queen(self):
        w = make()
        e = put(w, "queen", 6, wave=5)
        seen = set()
        for _ in range(60 * 25):
            w.hp = 100
            w.step(DT, Input())
            seen.add(e.st)
        self.assertTrue({"windup", "charge", "strike"} <= seen)
        self.assertGreater(e.adds, 0)

    def test_combine_stun_takes_double(self):
        w = make()
        e = put(w, "combine", 5, wave=5)
        w.damage(e, 100)
        self.assertEqual(e.hp, e.max_hp - 100)
        e.set("stun", 3)
        w.damage(e, 100)
        self.assertEqual(e.hp, e.max_hp - 300)

    def test_boss_adds_are_capped(self):
        w = make()
        e = put(w, "pumpkin", 6, wave=20)
        from ssalmeok.core.arcade.night_farm.enemies import call
        for _ in range(200):
            w.queue = []
            call(w, e, ("hopper", "wasp"))
        self.assertEqual(e.adds, B.BOSS_ADDS)

    def test_boss_down_ends_the_fight(self):
        w = make()
        boss = put(w, "pumpkin", 6, wave=5)
        put(w, "hopper", 4)
        w.queue = [("hopper", False)] * 3
        w.damage(boss, 1e9)
        self.assertEqual(w.counts(), {"wave": 1, "kills": 2, "elites": 0, "bosses": 1})
        self.assertEqual(w.queue, [])
        self.assertEqual(len(w.items), 6)

    def test_boss_health_grows(self):
        hp = [Enemy("queen", 5, 5, wave=n).max_hp for n in (5, 10, 15, 20)]
        self.assertEqual(hp, [1300 * m for m in B.BOSS_HP])


class UpgradeTest(unittest.TestCase):
    def picked(self, *ids, **kw):
        w = make(**kw)
        for uid in ids:
            w.state, w.offers = "pick", [uid]
            self.assertTrue(w.pick(uid))
        w.wait, w.state = 1e9, "play"
        return w

    def test_pick_only_what_is_offered(self):
        w = make()
        self.assertFalse(w.pick("pellets"))
        w.state, w.offers = "pick", ["pump"]
        self.assertFalse(w.pick("pellets"))
        self.assertTrue(w.pick("pump"))
        self.assertEqual((w.state, w.owned, w.wait), ("play", {"pump": 1}, B.BREAK_SECONDS))

    def test_shotgun_upgrades(self):
        w = self.picked("pellets", "pump")
        ev = w.step(DT, Input(fire=True))
        self.assertEqual(names(ev).count("trace"), B.GUNS[0]["n"] + 3)
        self.assertAlmostEqual(w.cd, B.GUNS[0]["cd"] * 0.85)

    def test_burn(self):
        w = self.picked("burn")
        e = put(w, "boar", 2)
        w.step(DT, Input(fire=True))
        hp = e.hp
        run(w, B.BURN_SECONDS + 0.2)
        self.assertAlmostEqual(hp - e.hp, B.BURN_DPS * B.BURN_SECONDS, delta=1.5)

    def test_pierce(self):
        for owned, want in (((), 1), (("pierce",), 2)):
            w = self.picked(*owned)
            w.have, w.ammo, w.gun = [True, True, False], [-1, 50, 0], 1
            es = [put(w, "boar", d) for d in (2, 3, 4)]
            w.step(DT, Input(fire=True))
            self.assertEqual(sum(e.hp < e.max_hp for e in es), want)

    def test_bigmelon_and_pouch(self):
        w = self.picked("bigmelon", "pouch")
        self.assertAlmostEqual(w.melon_r, B.MELON_R * 1.2)
        w.have, w.ammo = [True, True, True], [-1, 0, 0]
        w._gain("corn")
        w._gain("melon")
        self.assertEqual(w.ammo, [-1, 90, 6])

    def test_wisp(self):
        w = self.picked("wisp", "wisp", "wisp")
        zaps = 0
        for _ in range(200):
            a, b = put(w, "hopper", 4), put(w, "boar", 5)
            w.ev = []
            w._kill(a, "gun")
            zaps += "zap" in names(w.ev)
            w.en = []
        self.assertTrue(120 < zaps < 180, zaps)

    def test_swift_and_bash(self):
        w = self.picked("swift")
        run(w, 1, Input(fwd=1))
        self.assertAlmostEqual(math.hypot(w.vx, w.vy), B.PLAYER_SPEED * 1.1, delta=0.05)
        w = self.picked("bash")
        e = put(w, "boar", 1.5)
        run(w, 0.3, Input(fwd=1, dash=True))
        self.assertAlmostEqual(e.max_hp - e.hp, B.BASH_DMG)

    def test_hearty_groove_tough(self):
        w = self.picked("hearty")
        self.assertEqual((w.max_hp, w.hp), (125, 125))
        w = self.picked("groove")
        self.assertAlmostEqual(w.combo_seconds, B.COMBO_SECONDS + 0.8)
        w = self.picked("tough")
        w.hp = 50
        w._clear()
        self.assertEqual(w.hp, 62)

    def test_every_upgrade_is_covered(self):
        self.assertEqual(set(UPGRADES), {"pellets", "pump", "burn", "pierce", "bigmelon", "pouch", "wisp", "swift", "bash",
                                         "hearty", "groove", "tough"})


class WaveTest(unittest.TestCase):
    def test_clear_then_pick(self):
        w = make()
        w.wait = 0
        ev = run(w, 0.1)
        self.assertIn(("clear", 1), ev)
        self.assertEqual((w.state, len(w.offers), w.score), ("pick", 3, B.WAVE_BONUS))
        self.assertEqual(w.step(DT, Input(fwd=1)), [])      # 고르는 동안 시간이 멈춤

    def test_dawn(self):
        w = make("angry")
        w.wave, w.wait = B.LAST_WAVE, 0
        ev = run(w, 0.1)
        self.assertIn(("dawn",), ev)
        self.assertEqual(w.state, "dawn")
        mult = B.RULES["angry"]["mult"]
        self.assertEqual(w.score, int(B.WAVE_BONUS * 20 * mult) + int(B.DAWN_BONUS * mult))

    def test_supply_wave(self):
        w = make()
        n = next(i + 1 for i, k in enumerate(w.night.waves) if k == "supply")
        w._start(n)
        self.assertEqual([i[2] for i in w.items], ["crate"] * B.SUPPLY_CRATES)

    def test_barrel_rule(self):
        calm = World(dataclasses.replace(tonight("2026-12-17"), rule_id="calm"), random.Random(1))
        many = World(dataclasses.replace(tonight("2026-12-17"), rule_id="barrels"), random.Random(1))
        self.assertGreater(len(many.barrels), len(calm.barrels) * 2)

    def test_alive_cap_and_siege(self):
        w = World(tonight("2026-12-17"), random.Random(3))
        n = next(i + 1 for i, k in enumerate(w.night.waves) if k == "siege")
        w._start(n)
        w.wait, w.wave = 0, n
        most = 0
        for _ in range(60 * 12):
            w.hp = 100
            w.state = "play"
            w.step(DT, Input())
            most = max(most, len(w.en))
        self.assertTrue(B.SIEGE_GROUP <= most <= B.MAX_ALIVE, most)


class WholeRunTest(unittest.TestCase):
    def test_bot_runs_pass_the_server_check(self):
        """날짜 여섯 개를 끝까지 하고, 웨이브가 바뀔 때마다 서버 점수 확인을 통과함"""
        for i, day in enumerate(("2026-12-17", "2026-12-18", "2026-12-19", "2026-12-20", "2026-12-21", "2026-12-22")):
            def ok(w, ev):
                if any(e[0] in ("clear", "over", "dawn") for e in ev):
                    self.assertIsNone(check(w.score, w.counts(), w.time, CFG), (day, w.wave, w.score, w.counts()))
            w = Bot(i, skill=1.4).play(day, on_step=ok)
            self.assertIn(w.state, ("over", "dawn"), (day, w.time))

    def test_fastest_possible_run_passes_the_wave_check(self):
        """나오자마자 모두 죽어도(사람은 못 함) 웨이브·처치 속도 조건에 걸리지 않음"""
        for day in ("2026-12-17", "2026-12-18", "2026-12-25", "2027-01-03"):
            w = World(tonight(day), random.Random(1))
            while w.state != "dawn":
                if w.state == "pick":
                    w.pick(w.offers[0])
                w.hp = 100
                w.step(0.05, Input())
                for e in list(w.en):
                    if e.under:
                        e.set("walk")
                    w.damage(e, 1e9)
                self.assertIn(check(0, w.counts(), w.time, CFG), (None,), (day, w.wave, w.time, w.counts()))
            self.assertIsNone(check(w.score, w.counts(), w.time, CFG))


if __name__ == "__main__":
    unittest.main()
