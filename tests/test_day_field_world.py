"""낮의 들판 지키기: 한 판의 규칙 (적이 나오는 양, 보스, 무기·보조, 상자·카드, 규칙, 점수와 서버 확인)"""
import dataclasses
import math
import random
import unittest

from ssalmeok.core.arcade.day_field import COUNT_KEYS, check, spawn
from ssalmeok.core.arcade.day_field.cards import chest, offer
from ssalmeok.core.arcade.day_field.enemies import Enemy
from ssalmeok.core.arcade.day_field.maps import CELL
from ssalmeok.core.arcade.day_field.today import today
from ssalmeok.core.arcade.day_field.weapons import spec
from ssalmeok.core.arcade.day_field.world import Input, World
from ssalmeok.core.balance import day_field as B

DT = B.STEP
FIELD = dataclasses.replace(today("2026-12-20"), start="seed")      # 시작 무기는 볍씨로 고정 (날마다 다름)
CFG = {"swarm_kps": B.KPS_DEFAULT}


def field(rule=None, map_id="paddy"):
    got = {"map_id": map_id}
    if rule:
        got["rule_id"] = rule
    return dataclasses.replace(FIELD, **got)


def make(rule=None, map_id="paddy", owned=None, seed=1):
    """시험용 판: 적이 저절로 나오지 않게 멈춰 둠"""
    w = World(field(rule, map_id), random.Random(seed))
    w.spawning = False
    if owned is not None:
        w.owned = dict(owned)
    return w


def run(w, seconds, inp=None, dt=DT, auto=True, each=None):
    """seconds 동안 step. auto 면 카드는 첫 장, 상자는 그대로 받음. 일어난 일을 모두 모아 돌려줌"""
    out = []
    for _ in range(round(seconds / dt)):
        if auto and w.state == "pick":
            w.pick(0)
        elif auto and w.state == "chest":
            w.take_chest()
        out += w.step(dt, inp or Input())
        if each:
            each(w)
    return out


def names(ev):
    return [e[0] for e in ev]


def alive(w):
    return [e for e in w.en if not e.dead]


def raw_score(w, kill_points):
    return int(round((B.ALIVE_POINTS * min(int(w.time), B.LIMIT_SECONDS) + kill_points) * w.field.mult, 6))


class LimitTest(unittest.TestCase):
    """5:00 뒤 한계 단계와 보스 시간표 (설계 docs/plans/2026-12-20-낮의-들판-끝없는-판.md)"""

    def test_stage(self):
        self.assertEqual([spawn.stage(t) for t in (0, 299.9, 300, 359.9, 360, 600)], [0, 0, 1, 1, 2, 6])

    def test_boss_schedule(self):
        self.assertEqual([spawn.boss_due(n) for n in range(5)], [150, 300, 420, 540, 660])
        self.assertEqual([spawn.boss_count(a) for a in (149, 150, 300, 419, 420, 1800)], [0, 1, 2, 2, 3, 14])

    def test_slots_are_half_minutes(self):
        self.assertEqual(spawn.slot(29.9), 0)
        self.assertEqual(spawn.slot(30), 1)
        self.assertEqual(spawn.slot(10_000), len(B.SPAWN_RATE) - 1)

    def test_rate_grows_after_limit(self):
        base = sum(r for _, r in spawn.rate(299, FIELD))
        self.assertAlmostEqual(sum(r for _, r in spawn.rate(360, FIELD)), base * B.LIMIT_SPAWN ** 2)

    def test_elite_rate(self):
        self.assertEqual(spawn.elite_rate(B.ELITE_FROM - 1, FIELD), 0)
        self.assertAlmostEqual(spawn.elite_rate(B.ELITE_FROM, FIELD), FIELD.rule.get("elite", 1.0) / B.ELITE_EVERY)
        self.assertAlmostEqual(spawn.elite_rate(300, FIELD), FIELD.rule.get("elite", 1.0) / B.LIMIT_ELITE_EVERY)

    def test_stage_makes_enemies_stronger_but_not_bosses(self):
        e0, e3 = Enemy("aphid", 0, 0), Enemy("aphid", 0, 0, stage=3)
        self.assertAlmostEqual(e3.max_hp, e0.max_hp * B.LIMIT_HP ** 3)
        self.assertAlmostEqual(e3.dmg, e0.dmg * B.LIMIT_DMG ** 3)
        self.assertAlmostEqual(e3.speed, e0.speed * (1 + 3 * B.LIMIT_SPEED))
        self.assertAlmostEqual(Enemy("aphid", 0, 0, stage=50).speed, e0.speed * B.LIMIT_SPEED_MAX)
        b = Enemy("toad", 0, 0, final=True, stage=5, boss_hp=B.LIMIT_BOSS_HP ** 2)
        self.assertAlmostEqual(b.max_hp, B.BOSSES["toad"]["hp"] * B.FINAL_BOSS_HP * B.LIMIT_BOSS_HP ** 2)
        self.assertEqual(b.points, 0)


class SurgeTest(unittest.TestCase):
    """3:00부터 40초마다 오는 해충 떼: 포위(사방에서 조여 옴)와 몰이(한쪽에서 빠른 무리), 보스 앞뒤는 쉼"""

    def surge(self, t, seed=1, w=None):
        """t 초의 떼 하나만 내보냄 (그 프레임에 저절로 나오는 적은 섞지 않음). (world, 떼 일, 떼로 나온 적)"""
        w = w or make(seed=seed)
        w.time = t
        before = set(map(id, w.en))
        w.ev = []
        i = next(i for i in range(100) if spawn.surge_at(i) == t)
        w._surge(i, len(alive(w)))
        got = [e for e in w.ev if e[0] == "surge"]
        return w, got, [e for e in w.en if id(e) not in before and not e.dead]

    def test_schedule_skips_boss_time(self):
        self.assertEqual(list(spawn.surge_times(500)), [180, 220, 260, 340, 380, 460, 500])
        self.assertEqual(spawn.surge_kind(0), "ring")
        self.assertEqual(spawn.surge_kind(1), "pack")
        w = make()
        w.spawning, w.iframe = True, 1e9
        w.time, w.boss_next = B.SURGE_FROM - 0.5, 2
        self.assertNotIn("surge", names(run(w, 0.4)))
        self.assertEqual([e for e in run(w, 0.2) if e[0] == "surge"], [("surge", "ring", None)])

    def test_ring_surrounds_with_a_gap(self):
        w, got, new = self.surge(180)
        self.assertEqual([g[1] for g in got], ["ring"])
        ring = [e for e in new if abs(math.hypot(e.x - w.x, e.y - w.y) - B.SURGE_RING_R) < 1]
        self.assertGreaterEqual(len(ring), B.SURGE_RING_N * 0.6)
        for e in ring:
            self.assertAlmostEqual(math.hypot(e.x - w.x, e.y - w.y), B.SURGE_RING_R, delta=1)
        angles = sorted(math.atan2(e.y - w.y, e.x - w.x) for e in ring)
        gaps = [b - a for a, b in zip(angles, angles[1:])] + [angles[0] + math.tau - angles[-1]]
        self.assertGreaterEqual(max(gaps), B.SURGE_GAP - 0.01)         # 빠져나갈 틈이 있음
        self.assertGreater(math.tau - max(gaps), math.pi)               # 반 바퀴 넘게 둘러쌈

    def test_pack_comes_from_one_side(self):
        w, got, new = self.surge(220)
        self.assertEqual([g[1] for g in got], ["pack"])
        pack = new
        self.assertTrue(all(e.kind == got[0][2] for e in pack))
        self.assertGreaterEqual(len(pack), B.SURGE_PACK_N * 0.6)
        fast = max((k for k, r in spawn.rate(220, w.field)), key=lambda k: B.ENEMIES[k]["speed"])
        self.assertEqual(got[0][2], fast)
        cx, cy = sum(e.x for e in pack) / len(pack), sum(e.y for e in pack) / len(pack)
        for e in pack:
            self.assertLess(math.hypot(e.x - cx, e.y - cy), B.SURGE_PACK_SPREAD * 1.5)
            self.assertGreater(math.hypot(e.x - w.x, e.y - w.y), B.VIEW_H / 2)          # 화면 밖에서 옴
            base = Enemy(e.kind, 0, 0, speed=w.rule.get("speed", 1.0), stage=w.stage).speed
            self.assertAlmostEqual(e.speed, base * B.SURGE_PACK_SPEED)                  # 캐릭터보다 빠름

    def test_surges_grow(self):
        _, _, early = self.surge(180)
        _, _, late = self.surge(340)
        self.assertGreater(len(late), len(early))

    def test_full_field_still_surges(self):
        w = make(owned={})
        w.time = 170
        for _ in range(B.MAX_ALIVE):
            x, y = spawn.ring_spot(w.map, w.x, w.y, 14, w.rng)
            w.add("aphid", x, y)
        w, got, new = self.surge(180, w=w)
        self.assertEqual(len(got), 1)
        self.assertGreaterEqual(len(new), B.SURGE_RING_N * 0.6)
        self.assertLessEqual(len(alive(w)), B.MAX_ALIVE)

    def test_time_skip_makes_one_surge(self):
        w = make()
        w.spawning, w.iframe = True, 1e9
        w.time = 400
        ev = w.step(DT, Input())
        self.assertEqual(sum(1 for e in ev if e[0] == "surge"), 1)       # 밀린 떼를 한꺼번에 내보내지 않음
        self.assertEqual([e for e in run(w, 1) if e[0] == "surge"], [])


class FairMixin:
    def assertFair(self, w):
        self.assertIsNone(check(w.score, w.counts(), w.time, CFG), (w.score, w.counts(), w.time))


class SpawnTest(FairMixin, unittest.TestCase):
    def test_calm_start(self):
        calm = min(m for m in B.SPAWN_FROM.values() if m) * B.SPAWN_STEP     # 처음 1분 30초: 진딧물·메뚜기만
        self.assertEqual(calm, 90)
        for t in range(0, calm, 5):
            kinds = {k for k, r in spawn.rate(t, FIELD) if r > 0}
            self.assertEqual(kinds, {"aphid", "hopper"}, t)
        self.assertEqual({k for k, _ in spawn.rate(450, FIELD)}, set(B.ENEMIES))
        self.assertEqual(spawn.elite_rate(B.ELITE_FROM - 1, FIELD), 0)
        w = World(FIELD, random.Random(1))
        peak = [0]

        def watch(w):
            peak[0] = max(peak[0], len(alive(w)))
        run(w, calm - 1, each=watch)
        self.assertEqual(w.state, "play")
        self.assertGreater(peak[0], 0)
        self.assertLessEqual(peak[0], 30)
        self.assertFair(w)

    def test_mid_and_final_boss(self):
        w = make()
        w.spawning, w.iframe = True, 1e9
        w.time = B.MID_BOSS_AT - 2.0
        self.assertNotIn("boss_in", names(run(w, 1.5)))
        ev = [e for e in run(w, 1.0) if e[0] == "boss_in"]
        self.assertEqual(len(ev), 1)
        boss = ev[0][1]
        self.assertTrue(boss.boss)
        self.assertEqual(boss.kind, FIELD.mid_boss)
        self.assertEqual(boss.max_hp, B.BOSSES[FIELD.mid_boss]["hp"] * B.MID_BOSS_HP)     # 중간 보스는 몸풀기
        self.assertAlmostEqual(boss.dmg, B.BOSSES[FIELD.mid_boss]["dmg"] * B.MID_BOSS_DMG)
        w.time = B.BOSS_AT - 0.5
        ev = [e for e in run(w, 1.0) if e[0] == "boss_in"]
        self.assertEqual(len(ev), 1)
        final = ev[0][1]
        self.assertEqual(final.kind, FIELD.boss)
        self.assertTrue(final.final)
        self.assertEqual(final.max_hp, B.BOSSES[FIELD.boss]["hp"] * B.FINAL_BOSS_HP)
        self.assertNotIn("boss_in", names(run(w, 2.0)))

    def test_max_alive(self):
        w = make(owned={})
        w.spawning, w.iframe = True, 1e9
        w.time = B.BOSS_AT - 8
        for _ in range(B.MAX_ALIVE - 3):
            x, y = spawn.ring_spot(w.map, w.x, w.y, 14, w.rng)
            w.add("caterpillar", x, y)
        top = [0]

        def watch(w):
            n = len(alive(w))
            top[0] = max(top[0], n)
            self.assertLessEqual(n, B.MAX_ALIVE)
        ev = run(w, 12, each=watch)
        self.assertEqual(top[0], B.MAX_ALIVE)
        self.assertIn("boss_in", names(ev))          # 꽉 차 있어도 보스는 나옴
        self.assertTrue(any(e.boss for e in alive(w)))

    def test_hot_enemies_weighted(self):
        rates = dict(spawn.rate(450, FIELD))
        hot = [k for k in B.ENEMIES if k in FIELD.hot]
        cold = [k for k in B.ENEMIES if k not in FIELD.hot]
        self.assertEqual(len(hot), 2)
        per = {k: rates[k] / B.ENEMIES[k]["weight"] for k in B.ENEMIES}
        for h in hot:
            for c in cold:
                self.assertAlmostEqual(per[h] / per[c], B.HOT_WEIGHT)

    def test_boss_eases_spawn(self):
        w = make(owned={})
        w.spawning, w.iframe = True, 1e9
        w.time = B.MID_BOSS_AT - 12

        def normal(ev):
            return sum(1 for e in ev if e[0] == "spawn" and not (e[1].boss or e[1].minion or e[1].elite))
        before = normal(run(w, 10))
        ev = run(w, 2.1)
        self.assertIn("boss_in", names(ev))
        after = normal(run(w, 8))
        self.assertGreater(before, 5)
        self.assertLess(after, before * 0.6)

    def test_enemy_hp_grows(self):
        w = make()
        hp = []
        for t in (0, 60, 125, 299):
            w.time = t
            hp.append(w.add("aphid", w.x + 200, w.y).hp)
        base = B.ENEMIES["aphid"]["hp"]
        for got, minutes in zip(hp, (0, 1, 2, 4)):
            self.assertAlmostEqual(got, base * (1 + B.ENEMY_HP_PER_MIN * minutes))


class FightTest(FairMixin, unittest.TestCase):
    def test_starts_with_todays_weapon(self):
        for wid, level in B.START_WEAPONS.items():
            w = World(dataclasses.replace(FIELD, start=wid), random.Random(1))
            self.assertEqual(w.owned, {wid: level})
        w = World(dataclasses.replace(FIELD, start="bees", rule_id="windy"), random.Random(1))
        w.state, w.pending, w.offers = "pick", [2], ["seed"]        # 볍씨 없이 시작해 카드로 받음
        w.pick(0)
        self.assertEqual(w.owned["seed"], 1)
        w.add("caterpillar", w.x + 60, w.y)
        self.assertIn("seed", {x[3] for x in run(w, 2) if x[0] == "hit"})

    def test_seed_weapon_auto_fires(self):
        w = make()
        self.assertEqual(w.owned, {"seed": 1})
        e = w.add("caterpillar", w.x + 60, w.y)
        ev = run(w, 1)
        self.assertTrue(any(x[0] == "hit" and x[1] is e and x[3] == "seed" for x in ev))

    def test_each_weapon_hits(self):
        for wid in B.WEAPON_IDS:
            w = make(owned={wid: 1})
            w.iframe = 1e9
            for i in range(10):
                a = i * math.tau / 10
                for d in (55, 95):
                    w.add("caterpillar", w.x + math.cos(a) * d, w.y + math.sin(a) * d)
            ev = run(w, 3)
            hits = [x for x in ev if x[0] == "hit"]
            self.assertTrue(hits, wid)
            self.assertEqual({x[3] for x in hits}, {wid}, wid)

    def test_weapon_events(self):
        want = {"sickle": "swing", "can": "splash", "popcorn": "pop", "bees": "sting", "scarecrow": "boom",
                "ducks": "quack", "pepper": "sprinkle", "spark": "zap"}
        for wid, name in want.items():
            w = make(owned={wid: 1})
            w.iframe = 1e9
            for i in range(10):
                a = i * math.tau / 10
                w.add("caterpillar", w.x + math.cos(a) * 60, w.y + math.sin(a) * 60)
            self.assertIn(name, names(run(w, 3)), wid)

    def _shots(self, w, kind):
        return [s for s in w.shots if s.kind == kind]

    def test_weapons_wait_without_enemies(self):
        """적이 없으면 오리와 번개는 헛쏘지 않고, 적이 나오면 바로 쏨"""
        for wid, name in (("ducks", "quack"), ("spark", "zap")):
            w = make(owned={wid: 1})
            self.assertNotIn(name, names(run(w, 2)))
            self.assertEqual(w.shots, [])
            w.add("caterpillar", w.x + 60, w.y)
            w.step(DT, Input())
            self.assertTrue(w.shots, wid)

    def test_duck_hits_each_enemy_once(self):
        w = make(owned={"ducks": 1})
        w.iframe = 1e9
        e = w.add("boar", w.x + 80, w.y)
        e.hp = e.max_hp = 1e9
        w.step(DT, Input())
        ducks = self._shots(w, "duck")
        self.assertEqual(len(ducks), B.WEAPONS["ducks"][0]["count"])
        w.cd["ducks"] = 1e9                                 # 이 한 줄만 봄
        ev = run(w, 5)
        self.assertEqual(self._shots(w, "duck"), [])        # 화면을 지나면 사라짐
        hits = [x for x in ev if x[0] == "hit"]
        self.assertTrue(1 <= len(hits) <= len(ducks), len(hits))

    def test_ducks_leave_the_moving_screen(self):
        """같은 쪽·반대쪽으로 걸어도 오리는 화면 안에서 사라지지 않음"""
        for way in (-1, 1):
            for side in (-1, 1):
                w = make(owned={"ducks": 1})
                w.add("boar", w.x + 200, w.y).hp = 1e9
                w.rng.choice = lambda seq, side=side: side if tuple(seq) == (-1, 1) else seq[0]
                w.step(DT, Input())
                w.cd["ducks"] = 1e9
                last, n = {}, 0
                while self._shots(w, "duck") and n < 60 * 21:
                    for d in self._shots(w, "duck"):
                        left, _ = spawn.camera(w.x, w.y, w.map.size * 32)
                        last[id(d)] = d.x - left
                    w.iframe = 1e9
                    w.step(DT, Input(way, 0))
                    n += 1
                self.assertEqual(self._shots(w, "duck"), [])
                for x in last.values():
                    self.assertTrue(x > B.VIEW_W if side > 0 else x < 0, (way, side, x))

    def test_spark_stays_on_screen(self):
        """넓은 밭으로 거리가 화면보다 길어져도 화면 밖의 적은 맞지 않음"""
        w = make(owned={"spark": 5, "wide": 5})
        e = w.add("boar", w.x, w.y - B.VIEW_H / 2 - 30)
        e.hp = 1e6
        w.step(DT, Input())
        self.assertEqual(self._shots(w, "bolt"), [])
        self.assertEqual(e.hp, 1e6)

    def test_ducks_cross_obstacles(self):
        """오리는 장애물에 막히지 않고 같은 빠르기로 곧게 감"""
        over = 0
        for map_id in B.MAP_IDS:
            w = make(map_id=map_id, owned={"ducks": 1})
            w.iframe = 1e9
            run(w, 5, Input(1, 1))                          # 처음 자리 둘레는 비어 있어 장애물 쪽으로 걸음
            w.add("caterpillar", w.x + 60, w.y)
            w.step(DT, Input())
            ducks = self._shots(w, "duck")
            start = [(d.x, d.y) for d in ducks]
            for _ in range(90):
                w.step(DT, Input())
                over += any(w.map.solid(d.x, d.y, 4) for d in ducks)
            for d, (x, y) in zip(ducks, start):
                self.assertAlmostEqual(abs(d.x - x), B.WEAPONS["ducks"][0]["speed"] * 1.5, delta=1)
                self.assertEqual(d.y, y)
        self.assertGreater(over, 0)                         # 정말 장애물 위를 지나간 판이 있음

    def test_pumpkin_bounces_and_stays_out_of_walls(self):
        bounced = 0
        for map_id in B.MAP_IDS:
            for k, inp in enumerate((Input(1, 0), Input(0, 1), Input(-1, -1), Input(1, -1))):
                w = make(map_id=map_id, owned={"pumpkin": 5}, seed=k)
                run(w, 6, inp)                              # 장애물·울타리에 닿을 때까지 걸음

                def each(w):
                    size = w.map.size * CELL
                    for s in self._shots(w, "pumpkin"):
                        self.assertFalse(w.map.solid(s.x, s.y, 6), (map_id, k))
                        self.assertTrue(0 < s.x < size and 0 < s.y < size)
                bounced += names(run(w, 6, inp, each=each)).count("bounce")
        self.assertGreater(bounced, 0)

    def test_pumpkin_hits_again_after_gap(self):
        w = make(owned={"pumpkin": 1})
        w.iframe = 1e9
        e = w.add("boar", w.x + 40, w.y)
        e.hp = e.max_hp = 1e9
        s = spec(w, "pumpkin")
        times = []

        def each(w):
            times.extend(w.time for x in w.ev if x[0] == "hit")
        w.step(DT, Input())
        w.cd["pumpkin"] = 1e9
        run(w, 4, each=each)
        self.assertTrue(times)
        for a, b in zip(times, times[1:]):
            self.assertGreaterEqual(b - a, s["hit_gap"] - 1e-6)

    def test_pepper_ticks_once_when_stacked(self):
        """겹친 자국 위에서도 한 적은 틱 간격마다 한 번만 맞음"""
        w = make(owned={"pepper": 1})
        w.iframe = 1e9
        w.step(DT, Input())
        first = self._shots(w, "pepper")[0]
        for _ in range(3):
            extra = type(first)("pepper", first.x, first.y, life=1e9, r=first.r, dmg=first.dmg)
            extra.gap = first.gap
            w.shots.append(extra)
        e = w.add("caterpillar", w.x, w.y)
        e.hp = e.max_hp = 1e9
        hits = names(run(w, 2)).count("hit")
        self.assertTrue(3 <= hits <= 5, hits)

    def test_pepper_does_not_pile_up(self):
        w = make(owned={"pepper": 5, "busy": 5})
        run(w, 10)
        self.assertEqual(len(self._shots(w, "pepper")), 1)
        most = 0

        def each(w):
            nonlocal most
            most = max(most, len(self._shots(w, "pepper")))
        for inp in (Input(1, 0), Input(0, 1), Input(-1, 0), Input(0, -1)):
            run(w, 3, inp, each=each)
        self.assertTrue(3 < most <= 20, most)
        run(w, 6)
        self.assertEqual(len(self._shots(w, "pepper")), 1)      # 멈추면 지난 자국은 사라짐

    def test_no_damage_after_over(self):
        for wid in ("ducks", "pumpkin", "pepper", "spark"):
            w = make(owned={wid: 5})
            for i in range(8):
                w.add("aphid", w.x + 30 + i, w.y)
            w.step(DT, Input())
            w.iframe = 0
            w.hurt(1e9)
            kills = w.kills
            run(w, 2)
            self.assertEqual((w.state, w.kills), ("over", kills), wid)

    def test_spark_chains_without_repeat(self):
        for level in (1, 5):
            w = make(owned={"spark": level})
            for i in range(12):
                w.add("boar", w.x + 60 + 30 * i, w.y)
            w.step(DT, Input())
            hits = [x[1] for x in w.ev if x[0] == "hit"]
            n = B.WEAPONS["spark"][level - 1]["count"]
            self.assertEqual(len(hits), n)
            self.assertEqual(len(set(map(id, hits))), n)
            self.assertEqual(len(next(x for x in w.ev if x[0] == "zap")[1]), n + 1)     # 하늘 + 맞은 적
        w = make(owned={"spark": 5})
        w.add("boar", w.x + 60, w.y)
        w.add("boar", w.x + 600, w.y)                       # 튀기에 너무 멂
        w.step(DT, Input())
        self.assertEqual(names(w.ev).count("hit"), 1)

    def test_new_weapons_scale_with_passives(self):
        ids = ("ducks", "pumpkin", "pepper", "spark")
        base = make(owned={i: 1 for i in ids})
        w = make(owned={**{i: 1 for i in ids}, "wide": 5, "busy": 5, "compost": 5})
        for wid, keys in (("ducks", ("radius",)), ("pumpkin", ("radius",)), ("pepper", ("radius",)), ("spark", ("range", "jump"))):
            a, b = spec(base, wid), spec(w, wid)
            self.assertAlmostEqual(b["damage"], a["damage"] * 1.5)
            self.assertAlmostEqual(b["cooldown"], a["cooldown"] * 0.6)
            for k in keys:
                self.assertAlmostEqual(b[k], a[k] * 1.5, msg=(wid, k))
            if "hit_gap" in a:
                self.assertAlmostEqual(b["hit_gap"], a["hit_gap"] * 0.6)

    def test_hat(self):
        for level in (0, 1, 5):
            w = make(owned={"seed": 1, **({"hat": level} if level else {})})
            w.hurt(10)
            want = 10 * (B.PASSIVES["hat"][level - 1]["hurt"] if level else 1)
            self.assertAlmostEqual(B.PLAYER_HP - w.hp, want)
            self.assertAlmostEqual(next(x for x in w.ev if x[0] == "hurt")[1], want)
        self.assertLess(B.PASSIVES["hat"][4]["hurt"], 1)

    def test_clover(self):
        """주먹밥·자석이 떨어지는 확률의 경계에서 네잎클로버가 있을 때만 떨어짐"""
        row = B.PASSIVES["clover"][4]
        self.assertGreater(row["food"], 1)
        self.assertGreater(row["luck"], row["food"])

        def drop(owned, roll):
            w = make("sunny", owned=owned)
            w.rng.random = lambda: roll
            e = w.add("aphid", 500, 500)
            w.damage(e, 99, "seed")
            return [i.kind for i in w.items]
        roll = B.FOOD_CHANCE * (1 + row["food"]) / 2
        self.assertEqual(drop({"seed": 1, "clover": 5}, roll), ["food"])
        self.assertNotEqual(drop({"seed": 1}, roll), ["food"])
        roll = B.FOOD_CHANCE * row["food"] + B.MAGNET_CHANCE * (row["luck"] - 0.01)
        self.assertEqual(drop({"seed": 1, "clover": 5}, roll), ["magnet"])
        self.assertEqual(drop({"seed": 1}, roll), [])

    def test_passives(self):
        weapons = {"seed": 1, "sickle": 1, "can": 1, "popcorn": 1}
        base = make(owned=weapons)
        self.assertEqual(base.max_hp, B.PLAYER_HP)
        for p in B.PASSIVE_IDS:
            w = make(owned={**weapons, p: 5})
            if p == "rice":
                self.assertEqual(w.max_hp, B.PLAYER_HP + 100)
            elif p == "feet":
                self.assertAlmostEqual(w.speed, B.PLAYER_SPEED * 1.4)
            elif p == "magnet":
                self.assertAlmostEqual(w.pickup_r, B.PICKUP_R * 2.25)
            elif p == "compost":
                self.assertAlmostEqual(spec(w, "seed")["damage"], spec(base, "seed")["damage"] * 1.5)
                self.assertAlmostEqual(spec(w, "popcorn")["damage"], spec(base, "popcorn")["damage"] * 1.5)
            elif p == "busy":
                self.assertAlmostEqual(spec(w, "seed")["cooldown"], spec(base, "seed")["cooldown"] * 0.6)
                self.assertAlmostEqual(spec(w, "sickle")["hit_gap"], spec(base, "sickle")["hit_gap"] * 0.6)
            elif p == "wide":
                self.assertAlmostEqual(spec(w, "sickle")["radius"], spec(base, "sickle")["radius"] * 1.5)
                self.assertAlmostEqual(spec(w, "can")["range"], spec(base, "can")["range"] * 1.5)
                self.assertAlmostEqual(spec(w, "popcorn")["radius"], spec(base, "popcorn")["radius"] * 1.5)
        # 잰걸음은 실제로 더 멀리 가고, 대각선도 같은 속도
        for owned, speed in (({"seed": 1}, B.PLAYER_SPEED), ({"seed": 1, "feet": 5}, B.PLAYER_SPEED * 1.4)):
            for inp in (Input(1, 0), Input(-1, 1)):
                w = make(owned=owned)
                x, y = w.x, w.y
                run(w, 1, inp)
                self.assertAlmostEqual(math.hypot(w.x - x, w.y - y), speed, delta=1.0)
                self.assertTrue(w.moving)
                self.assertEqual(w.face, inp.dx)

    def test_player_blocked_by_obstacle(self):
        w = make(map_id="creek")
        run(w, 30, Input(0, 1))
        self.assertFalse(w.map.solid(w.x, w.y, B.PLAYER_R))
        self.assertLess(w.y, 44 * CELL)                 # 개울(물)을 건너지 못함

    def test_regen_and_iframe(self):
        w = make(owned={})
        w.add("caterpillar", w.x + 5, w.y)
        ev = w.step(DT, Input())
        hurt = [e for e in ev if e[0] == "hurt"]
        self.assertEqual(hurt, [("hurt", B.ENEMIES["caterpillar"]["dmg"])])
        self.assertNotIn("hurt", names(run(w, B.IFRAME - 0.05)))
        self.assertIn("hurt", names(run(w, 0.1)))
        w = make(owned={})
        w.hp = 50.0
        run(w, 2)
        self.assertAlmostEqual(w.hp, 50 + 2 * B.REGEN, delta=0.02)
        w.hp = w.max_hp - 0.1
        run(w, 2)
        self.assertEqual(w.hp, w.max_hp)

    def test_crow_crosses_obstacles(self):
        def trip(kind):
            w = make(map_id="greenhouse", owned={})
            w.iframe = 1e9
            w.x, w.y = 25 * CELL + 16, 15 * CELL + 16
            e = w.add(kind, 25 * CELL + 16, 8 * CELL + 16)
            over = [False]

            def watch(w):
                over[0] |= w.map.blocked(int(e.x) // CELL, int(e.y) // CELL)
            run(w, 6, each=watch)
            return over[0], e
        crossed, crow = trip("crow")
        self.assertTrue(crossed)
        self.assertLess(math.hypot(crow.x - 25 * CELL - 16, crow.y - 15 * CELL - 16), 3 * CELL)
        crossed, mouse = trip("mouse")
        self.assertFalse(crossed)

    def test_boss_moves(self):
        # 까마귀 대장: 신호 뒤 깃털 부채꼴, 까마귀 부르기
        w = make(owned={})
        b = w.add("crow_king", w.x + 200, w.y)
        states = set()
        ev = run(w, 5, each=lambda w: states.add(b.st))
        self.assertIn("windup", states)
        self.assertIn("hurt", names(ev))
        self.assertTrue(any(e[0] == "spawn" and e[1].kind == "crow" and e[1].minion for e in ev))
        w = make(owned={})
        w.add("crow_king", w.x + 200, w.y)
        run(w, 2.5)
        self.assertTrue(w.bad and all(f.kind == "feather" for f in w.bad))
        # 왕두꺼비: 웅크림 -> 뜀 -> 충격파
        w = make(owned={})
        b = w.add("toad", w.x + 150, w.y)
        states = set()
        ev = run(w, 3, each=lambda w: states.add(b.st))
        self.assertTrue({"crouch", "jump"} <= states)
        self.assertTrue(any(e[0] == "slam" for e in ev))
        # 장수풍뎅이: 뿔 내리고 돌진하다 하우스에 박혀 기절
        w = make(map_id="greenhouse", owned={})
        w.iframe = 1e9
        w.x, w.y = 25 * CELL + 16, 15 * CELL + 16
        b = w.add("beetle", 25 * CELL + 16, 8 * CELL + 16)
        ev = run(w, 4)
        self.assertIn(("stun", b), ev)
        # 오늘의 보스는 부하를 부름 (MINION_MAX 까지)
        w = make(owned={})
        w.iframe = 1e9
        w.add("toad", w.x + 300, w.y, final=True)
        ev = run(w, 40)
        self.assertTrue(any(e[0] == "spawn" and e[1].minion for e in ev))
        self.assertLessEqual(sum(1 for e in alive(w) if e.minion), B.MINION_MAX)

    def test_enemies_reach_player_around_obstacles(self):
        w = make(map_id="creek", owned={})
        w.iframe = 1e9
        w.x, w.y = 30 * CELL + 16, 40 * CELL + 16       # 개울 북쪽
        e = w.add("mouse", 30 * CELL + 16, 52 * CELL + 16)  # 개울 남쪽 (다리로 돌아와야 함)
        run(w, 15)
        self.assertLess(math.hypot(e.x - w.x, e.y - w.y), 2 * CELL)


class LootTest(FairMixin, unittest.TestCase):
    def test_elite_drops_small_chest(self):
        w = make()
        w.time = 200
        e = w.add("aphid", w.x + 150, w.y, elite=True)
        spec_ = B.ENEMIES["aphid"]
        self.assertAlmostEqual(e.r, spec_["r"] * B.ELITE_SIZE)
        self.assertAlmostEqual(e.max_hp, spec_["hp"] * (1 + 3 * B.ENEMY_HP_PER_MIN) * B.ELITE_HP)
        w.damage(e, e.hp + 1, "seed")
        self.assertIn(("kill", e, spec_["points"] * B.ELITE_SCORE * w.heat), w.ev)
        self.assertEqual((w.kills, w.elites, w.bosses), (1, 1, 0))
        box = [i for i in w.items if i.kind == "chest"]
        self.assertEqual(len(box), 1)
        self.assertFalse(box[0].big)
        owned = dict(w.owned)
        w.gems = []                             # 같이 떨어진 보석으로 레벨이 오르지 않게
        w.x, w.y = box[0].x, box[0].y
        ev = w.step(DT, Input())
        self.assertEqual(w.state, "chest")
        self.assertEqual(w.chest_items, chest(w.deck, 0, owned, False))
        self.assertEqual(len(w.chest_items), 1)
        self.assertFalse(w.chest_big)
        self.assertIn(("chest", w.chest_items, False), ev)
        self.assertEqual(w.step(DT, Input()), [])
        w.take_chest()
        self.assertEqual(w.state, "play")
        self.assertFair(w)

    def test_boss_drops_big_chest(self):
        w = make()
        w.time = 320
        b = w.add(FIELD.mid_boss, w.x + 200, w.y)
        w.damage(b, b.hp + 1, "popcorn")
        self.assertIn(("kill", b, B.BOSS_SCORE), w.ev)
        self.assertIn(("boss_kill", b), w.ev)
        self.assertEqual((w.kills, w.bosses), (1, 1))
        box = [i for i in w.items if i.kind == "chest"]
        self.assertEqual(len(box), 1)
        self.assertTrue(box[0].big)
        owned = dict(w.owned)
        w.gems = []                             # 같이 떨어진 보석으로 레벨이 오르지 않게
        w.x, w.y = box[0].x, box[0].y
        w.step(DT, Input())
        self.assertEqual(w.state, "chest")
        self.assertIn(len(w.chest_items), (3, 5))
        self.assertTrue(w.chest_big)
        self.assertEqual(w.chest_items, chest(w.deck, 0, owned, True))
        w.take_chest()
        self.assertEqual(w.state, "play")
        self.assertFair(w)

    def test_level_up_offers(self):
        w = make()
        self.assertEqual((w.level, w.xp_next), (1, B.XP_BASE + B.XP_STEP))
        w.add_gem(w.x, w.y, w.xp_next)
        ev = w.step(DT, Input())
        self.assertIn(("level", 2), ev)
        self.assertEqual(w.state, "pick")
        self.assertEqual(w.offers, offer(w.deck, 2, {"seed": 1}))
        self.assertEqual(w.step(DT, Input()), [])
        got = w.offers[0]
        self.assertTrue(w.pick(0))
        self.assertEqual(w.state, "play")
        self.assertEqual(w.owned.get(got), 1 + (got == "seed"))
        self.assertFalse(w.pick(0))
        # 한 번에 두 레벨: 카드를 두 번 고름
        w.add_gem(w.x, w.y, w.xp_next + B.XP_BASE + (w.level + 1) * B.XP_STEP)
        ev = w.step(DT, Input())
        self.assertEqual([e for e in ev if e[0] == "level"], [("level", 3), ("level", 4)])
        self.assertEqual(w.offers, offer(w.deck, 3, w.owned))
        w.pick(1)
        self.assertEqual(w.state, "pick")
        self.assertEqual(w.offers, offer(w.deck, 4, w.owned))
        w.pick(0)
        self.assertEqual(w.state, "play")
        self.assertEqual(w.level, 4)

    def test_deck_differs_each_game(self):
        """같은 날이라도 판마다 카드·상자가 다르고, 같은 씨앗이면 같음"""
        a, same, b = make(seed=1), make(seed=1), make(seed=2)

        def cards(w):
            return [offer(w.deck, n, {"seed": 1}) for n in range(2, 12)], [chest(w.deck, k, {"seed": 1}, True) for k in range(5)]
        self.assertEqual(a.field, b.field)
        self.assertEqual(cards(a), cards(same))
        self.assertNotEqual(cards(a)[0], cards(b)[0])
        self.assertNotEqual(cards(a)[1], cards(b)[1])

    def test_card_and_chest_no_score(self):
        w = make()
        w.time = 250
        e = w.add("boar", w.x + 150, w.y, elite=True)
        w.damage(e, e.hp + 1, "seed")
        w.add_gem(w.x, w.y, w.xp_next)
        w.step(DT, Input())
        self.assertEqual(w.state, "pick")
        score = w.score
        w.pick(0)
        self.assertEqual(w.score, score)
        box = next(i for i in w.items if i.kind == "chest")
        w.x, w.y = box.x, box.y
        w.step(DT, Input())
        self.assertEqual(w.state, "chest")
        score = w.score
        w.take_chest()
        self.assertEqual(w.score, score)

    def test_riceball_and_magnet(self):
        w = make(owned={})
        w.hp = 40.0
        w.add_item(w.x, w.y, "food")
        ev = w.step(DT, Input())
        self.assertIn(("pickup", "food"), ev)
        self.assertAlmostEqual(w.hp, 40 + B.FOOD_HEAL, delta=0.1)
        n = B.XP_BASE + B.XP_STEP - 1          # 첫 레벨업 바로 아래
        for i in range(n):
            w.add_gem(w.x + 600 + i, w.y, 1)
        w.add_item(w.x, w.y, "magnet")
        ev = w.step(DT, Input())
        self.assertIn(("magnet",), ev)
        run(w, 3)
        self.assertEqual(w.gems, [])
        self.assertEqual(w.xp, n)

    def test_gem_merge(self):
        w = make(owned={})
        for i in range(B.GEM_MAX + 1):
            w.add_gem(100 + (i % 30) * 10, 100 + (i // 30) * 10, B.GEM_VALUES[i % 3])
        total = sum(g.value for g in w.gems)
        ev = w.step(DT, Input())
        self.assertIn("merge", names(ev))
        self.assertLessEqual(len(w.gems), B.GEM_MAX)
        self.assertEqual(sum(g.value for g in w.gems), total)


class RuleTest(unittest.TestCase):
    def test_rules(self):
        # 풍년: 적 1.2배, 보석 1.5배
        sunny, harvest = (sum(r for _, r in spawn.rate(300, field(rule))) for rule in ("sunny", "harvest"))
        self.assertAlmostEqual(harvest, sunny * B.RULES["harvest"]["spawn"])
        for rule, xp in (("sunny", 4), ("harvest", 4 * B.RULES["harvest"]["gem"])):
            w = make(rule)
            w.add_gem(w.x, w.y, 4)
            w.step(DT, Input())
            self.assertAlmostEqual(w.xp, xp)
        # 소나기: 물웅덩이에 들어간 적이 느려짐, 물뿌리개 +30%
        wet = make("shower", owned={})
        self.assertTrue(wet.puddles)
        dry = make("sunny", owned={})
        self.assertEqual(dry.puddles, [])
        px, py, _ = wet.puddles[0]
        moved = []
        for w in (wet, dry):
            w.x, w.y = px + 400, py
            if w.map.solid(w.x, w.y, B.PLAYER_R):
                w.x, w.y = px - 400, py
            w.x, w.y = min(max(w.x, 100), 1948), w.y
            e = w.add("caterpillar", px, py)
            run(w, 0.5)
            moved.append(math.hypot(e.x - px, e.y - py))
        self.assertAlmostEqual(moved[0], moved[1] * B.RULES["shower"]["puddle_slow"], delta=0.5)
        for rule, hit in (("sunny", False), ("shower", True)):
            w = make(rule, owned={"can": 1})
            reach = B.WEAPONS["can"][0]["range"] * B.RULES["shower"]["spray_range"]     # 맑은 날 닿는 끝(범위 + 몸) 너머
            e = w.add("caterpillar", w.x + reach, w.y)
            ev = run(w, 0.2)
            self.assertEqual(any(x[0] == "hit" and x[1] is e for x in ev), hit, rule)
        self.assertAlmostEqual(spec(make("shower"), "can")["range"],
                               spec(make("sunny"), "can")["range"] * B.RULES["shower"]["spray_range"])
        # 바람: 볍씨가 바람 쪽으로 휨, 줍는 범위 +50%
        for rule in ("sunny", "windy"):
            w = make(rule)
            w.add("caterpillar", w.x, w.y - 250)
            w.step(DT, Input())
            shot = next(s for s in w.shots if s.kind == "seed")
            v0 = (shot.vx, shot.vy)
            run(w, 0.3)
            bend = (shot.vx - v0[0]) * w.wind[0] + (shot.vy - v0[1]) * w.wind[1]
            if rule == "windy":
                self.assertGreater(bend, 1.0)
            else:
                self.assertEqual(w.wind, (0.0, 0.0))
                self.assertEqual((shot.vx, shot.vy), v0)
        self.assertAlmostEqual(make("windy").pickup_r, B.PICKUP_R * 1.5)
        # 장날: 정예 두 배
        self.assertAlmostEqual(spawn.elite_rate(200, field("market")), 2 * spawn.elite_rate(200, field("sunny")))
        self.assertGreater(spawn.elite_rate(200, field("sunny")), 0)
        # 무더위: 적 10% 빠름, 주먹밥 두 배
        self.assertAlmostEqual(make("heat").add("mouse", 0, 0).speed, B.ENEMIES["mouse"]["speed"] * B.RULES["heat"]["speed"])
        food = []
        for rule in ("sunny", "heat"):
            w = make(rule)
            for _ in range(6000):
                w.damage(w.add("aphid", 500, 500), 99, "seed")
            food.append(sum(1 for i in w.items if i.kind == "food"))
        self.assertGreater(food[0], 20)
        f = B.RULES["heat"]["food"]
        self.assertGreater(food[1] / food[0], f * 0.8)
        self.assertLess(food[1] / food[0], f * 1.25)


class EndTest(FairMixin, unittest.TestCase):
    def test_dusk_at_limit(self):
        """30분이면 해가 짐: 남은 적·보스는 처치로 세지 않고, 그때까지의 점수 그대로 확인 통과"""
        w = make(owned={})
        w.iframe = 1e9
        w.time = B.LIMIT_SECONDS - 0.01
        w.add(FIELD.boss, w.x - 150, w.y, final=True)
        ev = w.step(DT, Input())
        self.assertIn(("dusk",), ev)
        self.assertEqual((w.state, w.alive), ("dusk", B.LIMIT_SECONDS))
        self.assertEqual(w.counts(), {"alive": 1800, "kills": 0, "elites": 0, "bosses": 0})
        self.assertEqual(w.score, raw_score(w, 0))
        self.assertIsNone(check(w.score, w.counts(), B.LIMIT_SECONDS, CFG))
        self.assertEqual(w.step(DT, Input()), [])

    def test_no_dusk_while_picking(self):
        """카드를 고르는 동안은 시간이 흐르지 않아 30분이 되지 않음"""
        w = make()
        w.time = B.LIMIT_SECONDS - 0.01
        w.level += 1
        w.pending.append(w.level)
        w._menu()
        self.assertEqual(w.state, "pick")
        w.step(DT, Input())
        self.assertEqual(w.state, "pick")

    def test_stage_event_once(self):
        w = make()
        w.time = B.LIMIT_FROM - 0.01
        self.assertIn(("stage", 1), w.step(DT, Input()))
        self.assertNotIn(("stage", 1), w.step(DT, Input()))
        self.assertEqual(w.stage, 1)

    def test_bosses_in_order_and_two_alive(self):
        """보스는 차례대로 나오고, 앞 보스가 살아 있어도 다음 보스가 나옴. 한계 보스는 오늘의 보스 다음 차례부터"""
        w = make(owned={})
        w.spawning, w.iframe = True, 1e9
        for at in (150, 300, 420):
            w.time = at - 0.001
            run(w, 0.2, auto=False)
        bosses = [e for e in w.en if e.boss and not e.dead]
        self.assertEqual([e.kind for e in bosses][:2], [FIELD.mid_boss, FIELD.boss])
        nxt = B.BOSS_IDS[(B.BOSS_IDS.index(FIELD.boss) + 1) % 3]
        self.assertEqual(len(bosses), 3)
        self.assertEqual(bosses[2].kind, nxt)
        self.assertTrue(bosses[2].final)
        self.assertAlmostEqual(bosses[2].max_hp, B.BOSSES[nxt]["hp"] * B.FINAL_BOSS_HP * B.LIMIT_BOSS_HP)

    def test_boss_points_by_kill_order(self):
        """보스 점수는 잡은 차례로: 1번째 1,000, 2번째 2,000 (어느 보스든)"""
        w = make(owned={})
        w.time = B.LIMIT_BOSS_FROM                       # 보스 셋이 나왔을 때
        late, early = w.add("toad", w.x + 300, w.y, final=True), w.add("beetle", w.x - 300, w.y)
        w.damage(late, 1e9, "seed")
        w.damage(early, 1e9, "seed")
        self.assertEqual(w.kill_points, B.BOSS_SCORE * (1 + 2))
        self.assertIn(("kill", early, 2 * B.BOSS_SCORE), w.ev)
        self.assertFair(w)

    def test_heat_multiplies_kill_points(self):
        w = make(owned={})
        w.time = 125.0                                   # 2분째: x(1 + 2 x HEAT_PER_MIN)
        self.assertEqual(w.heat, 1 + 2 * B.HEAT_PER_MIN)
        self.assertEqual(w.heat, 2.0)
        w.damage(w.add("boar", w.x + 300, w.y), 1e9, "seed")
        self.assertEqual(w.kill_points, B.ENEMIES["boar"]["points"] * w.heat)

    def test_debug_skip_over_many_bosses(self):
        """시간을 한꺼번에 건너뛰면(디버그 F5) 밀린 보스가 프레임마다 하나씩 나오고 단계도 맞음"""
        w = make(owned={})
        w.spawning, w.iframe = True, 1e9
        w.time = 700.0                                   # 150·300·420·540·660 이 밀림
        for _ in range(30):                              # 프레임마다 하나 (자리를 못 찾은 프레임은 다음에)
            w.step(DT, Input())
        self.assertEqual(w.boss_next, 5)
        self.assertEqual(w.stage, spawn.stage(w.time))

    def test_over_counts_alive(self):
        w = make(owned={})
        w.time = 123.4
        w.hp = 1.0
        w.add("caterpillar", w.x + 5, w.y)
        ev = w.step(DT, Input())
        self.assertIn(("over",), ev)
        self.assertEqual(w.state, "over")
        self.assertEqual(w.hp, 0)
        self.assertEqual(w.counts(), {"alive": 123, "kills": 0, "elites": 0, "bosses": 0})
        self.assertEqual(w.score, raw_score(w, 0))
        self.assertFair(w)
        self.assertEqual(w.step(DT, Input()), [])

    def test_score_formula(self):
        w = make("harvest", owned={})
        w.time = 100.0
        for _ in range(4):
            w.damage(w.add("boar", w.x + 300, w.y), 1e6, "seed")
        w.damage(w.add("aphid", w.x + 300, w.y, elite=True), 1e6, "seed")
        points = 4 * B.ENEMIES["boar"]["points"] + B.ENEMIES["aphid"]["points"] * B.ELITE_SCORE
        self.assertEqual(points, 25)
        # 1분째라 처치 점수 x1.5, 배율은 합에 한 번: (1000 + 37.5) x 1.05 = 1089.375 -> 1089
        self.assertEqual(w.score, int((B.ALIVE_POINTS * 100 + points * (1 + B.HEAT_PER_MIN)) * B.RULES["harvest"]["mult"]))
        self.assertEqual(w.score, 1089)
        self.assertEqual(w.counts()["kills"], 5)
        self.assertEqual(w.counts()["elites"], 1)
        self.assertFair(w)

    def test_damage_only_while_playing(self):
        """버티는 중(play)이 아니면 피해·처치·점수가 늘지 않음 (해 질 녘·쓰러짐 뒤, 카드·상자 고르는 중)"""
        for state in ("dusk", "over", "pick", "chest"):
            w = make(owned={})
            w.time = 100.0
            e = w.add("aphid", w.x + 300, w.y)
            w.state = state
            before = (w.score, w.kills, w.kill_points, e.hp)
            w.ev = []
            w.damage(e, 1e6, "seed")
            self.assertEqual((w.score, w.kills, w.kill_points, e.hp), before, state)
            self.assertFalse(e.dead, state)
            self.assertEqual(w.ev, [], state)
        w = make(owned={})
        e = w.add("aphid", w.x + 300, w.y)
        w.damage(e, 1e6, "seed")
        w.damage(e, 1e6, "seed")                        # 이미 죽은 적은 다시 세지 않음
        self.assertEqual(w.kills, 1)

    def test_long_frame_is_capped(self):
        w = make()
        w.step(1.0, Input())
        self.assertAlmostEqual(w.time, B.MAX_FRAME)
        self.assertEqual(make().step(0, Input()), [])

    def test_counts_always_pass_check(self):
        for day in ("2026-12-20", "2026-12-21", "2026-12-24", "2027-01-03"):
            w = World(today(day), random.Random(7))
            mark = 60
            while w.state in ("play", "pick", "chest") and w.time < B.LIMIT_SECONDS:
                if w.state == "pick":
                    w.pick(0)
                elif w.state == "chest":
                    w.take_chest()
                else:
                    w.step(B.MAX_FRAME, Input())
                if w.time >= mark:
                    self.assertFair(w)
                    mark += 60
            self.assertIn(w.state, ("over", "dusk"))
            self.assertEqual(tuple(w.counts()), COUNT_KEYS)
            self.assertLessEqual(w.counts()["alive"], B.LIMIT_SECONDS)
            self.assertFair(w)

    def test_full_run_passes_check(self):
        """맞지 않는 캐릭터가 원을 그리며 8분: 보스 셋과 한계 단계가 지나가고, 내내 check() 통과"""
        w = World(today("2026-12-21"), random.Random(3))
        w.iframe = 1e12
        seen, i = set(), 0
        while w.time < 8 * 60:
            if w.state == "pick":
                w.pick(0)
            elif w.state == "chest":
                w.take_chest()
            else:
                i += 1
                seen |= set(names(w.step(B.MAX_FRAME, Input(round(math.cos(i / 40)), round(math.sin(i / 40))))))
                self.assertFair(w)
            self.assertNotEqual(w.state, "over")
        self.assertTrue({"boss_in", "chest", "level", "kill", "stage"} <= seen, seen)
        self.assertEqual(w.boss_next, 3)                 # 2:30, 5:00, 7:00 (다음은 9:00)
        self.assertGreater(w.level, 10)
        self.assertGreater(w.elites, 0)

    def test_same_seed_same_run(self):
        def play():
            w = World(today("2026-12-22"), random.Random(5))
            for i in range(1800):
                if w.state == "pick":
                    w.pick(i % len(w.offers))
                elif w.state == "chest":
                    w.take_chest()
                w.step(DT, Input(1 if i % 300 < 150 else -1, 1 if i % 200 < 100 else 0))
            return w.score, w.kills, w.level, round(w.x, 6), round(w.y, 6), [(e.kind, round(e.x, 6)) for e in w.en]
        self.assertEqual(play(), play())


if __name__ == "__main__":
    unittest.main()
