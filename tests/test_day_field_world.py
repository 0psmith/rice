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
FIELD = today("2026-12-20")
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


def raw_score(w, kill_points, clear=0, hp=0):
    return int(round((B.ALIVE_POINTS * min(int(w.time), B.FIELD_SECONDS) + kill_points
                      + clear * (B.CLEAR_BONUS + B.HP_POINTS * hp)) * w.field.mult, 6))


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
        self.assertEqual(spawn.elite_rate(59, FIELD), 0)
        self.assertAlmostEqual(spawn.elite_rate(60, FIELD), FIELD.rule.get("elite", 1.0) / B.ELITE_EVERY)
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


class FairMixin:
    def assertFair(self, w):
        self.assertIsNone(check(w.score, w.counts(), w.time, CFG), (w.score, w.counts(), w.time))


class SpawnTest(FairMixin, unittest.TestCase):
    def test_calm_start(self):
        calm = min(m for m in B.SPAWN_FROM.values() if m) * 60     # 처음 2분: 진딧물·메뚜기만
        self.assertEqual(calm, 120)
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
        self.assertEqual(boss.max_hp, B.BOSSES[FIELD.mid_boss]["hp"])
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
        self.assertGreater(before, 10)
        self.assertLess(after, before * 0.6)

    def test_enemy_hp_grows(self):
        w = make()
        hp = []
        for t in (0, 60, 125, 599):
            w.time = t
            hp.append(w.add("aphid", w.x + 200, w.y).hp)
        base = B.ENEMIES["aphid"]["hp"]
        for got, minutes in zip(hp, (0, 1, 2, 9)):
            self.assertAlmostEqual(got, base * (1 + B.ENEMY_HP_PER_MIN * minutes))


class FightTest(FairMixin, unittest.TestCase):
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
        want = {"sickle": "swing", "can": "splash", "popcorn": "pop", "bees": "sting", "scarecrow": "boom"}
        for wid, name in want.items():
            w = make(owned={wid: 1})
            w.iframe = 1e9
            for i in range(10):
                a = i * math.tau / 10
                w.add("caterpillar", w.x + math.cos(a) * 60, w.y + math.sin(a) * 60)
            self.assertIn(name, names(run(w, 3)), wid)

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
        self.assertIn(("kill", e, spec_["points"] * B.ELITE_SCORE), w.ev)
        self.assertEqual((w.kills, w.elites, w.bosses), (1, 1, 0))
        box = [i for i in w.items if i.kind == "chest"]
        self.assertEqual(len(box), 1)
        self.assertFalse(box[0].big)
        owned = dict(w.owned)
        w.gems = []                             # 같이 떨어진 보석으로 레벨이 오르지 않게
        w.x, w.y = box[0].x, box[0].y
        ev = w.step(DT, Input())
        self.assertEqual(w.state, "chest")
        self.assertEqual(w.chest_items, chest(w.field, 0, owned, False))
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
        self.assertEqual(w.chest_items, chest(w.field, 0, owned, True))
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
        self.assertEqual(w.offers, offer(w.field, 2, {"seed": 1}))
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
        self.assertEqual(w.offers, offer(w.field, 3, w.owned))
        w.pick(1)
        self.assertEqual(w.state, "pick")
        self.assertEqual(w.offers, offer(w.field, 4, w.owned))
        w.pick(0)
        self.assertEqual(w.state, "play")
        self.assertEqual(w.level, 4)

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
        for i in range(10):                     # 첫 레벨업(11) 아래
            w.add_gem(w.x + 600 + i, w.y, 1)
        w.add_item(w.x, w.y, "magnet")
        ev = w.step(DT, Input())
        self.assertIn(("magnet",), ev)
        run(w, 3)
        self.assertEqual(w.gems, [])
        self.assertEqual(w.xp, 10)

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
            reach = B.WEAPONS["can"][0]["range"] * 1.15
            e = w.add("caterpillar", w.x + reach, w.y)
            ev = run(w, 0.2)
            self.assertEqual(any(x[0] == "hit" and x[1] is e for x in ev), hit, rule)
        self.assertAlmostEqual(spec(make("shower"), "can")["range"], spec(make("sunny"), "can")["range"] * 1.3)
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
        self.assertAlmostEqual(make("heat").add("mouse", 0, 0).speed, B.ENEMIES["mouse"]["speed"] * 1.1)
        food = []
        for rule in ("sunny", "heat"):
            w = make(rule)
            for _ in range(6000):
                w.damage(w.add("aphid", 500, 500), 99, "seed")
            food.append(sum(1 for i in w.items if i.kind == "food"))
        self.assertGreater(food[0], 20)
        self.assertGreater(food[1] / food[0], 1.6)
        self.assertLess(food[1] / food[0], 2.5)


class EndTest(FairMixin, unittest.TestCase):
    def test_clear_at_600(self):
        w = make(owned={})
        w.iframe = 1e9
        w.time = B.FIELD_SECONDS - 0.1
        for i in range(5):
            w.add("aphid", w.x + 100 + 10 * i, w.y)
        w.add(FIELD.boss, w.x - 150, w.y, final=True)
        w.hp = 77.0
        ev = run(w, 0.5)
        self.assertIn(("clear",), ev)
        self.assertEqual(w.state, "clear")
        self.assertEqual(w.time, B.FIELD_SECONDS)
        self.assertEqual((w.kills, w.bosses), (0, 0))
        hp = int(100 * w.hp / w.max_hp)
        self.assertEqual(w.counts(), {"alive": 600, "kills": 0, "elites": 0, "bosses": 0, "clear": 1, "hp": hp})
        self.assertEqual(w.score, raw_score(w, 0, clear=1, hp=hp))
        self.assertFair(w)
        self.assertEqual(w.step(DT, Input()), [])

    def test_over_counts_alive(self):
        w = make(owned={})
        w.time = 123.4
        w.hp = 1.0
        w.add("caterpillar", w.x + 5, w.y)
        ev = w.step(DT, Input())
        self.assertIn(("over",), ev)
        self.assertEqual(w.state, "over")
        self.assertEqual(w.hp, 0)
        self.assertEqual(w.counts(), {"alive": 123, "kills": 0, "elites": 0, "bosses": 0, "clear": 0, "hp": 0})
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
        # 배율은 합에 한 번: (1000 + 25) x 1.05 = 1076.25 -> 1076 (처치마다 버리면 1075)
        self.assertEqual(w.score, int((B.ALIVE_POINTS * 100 + points) * B.RULES["harvest"]["mult"]))
        self.assertEqual(w.score, 1076)
        self.assertEqual(w.counts()["kills"], 5)
        self.assertEqual(w.counts()["elites"], 1)
        self.assertFair(w)

    def test_damage_only_while_playing(self):
        """버티는 중(play)이 아니면 피해·처치·점수가 늘지 않음 (클리어·쓰러짐 뒤, 카드·상자 고르는 중)"""
        for state in ("clear", "over", "pick", "chest"):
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
            while w.state in ("play", "pick", "chest") and w.time < B.FIELD_SECONDS:
                if w.state == "pick":
                    w.pick(0)
                elif w.state == "chest":
                    w.take_chest()
                else:
                    w.step(B.MAX_FRAME, Input())
                if w.time >= mark:
                    self.assertFair(w)
                    mark += 60
            self.assertIn(w.state, ("over", "clear"))
            self.assertEqual(tuple(w.counts()), COUNT_KEYS)
            self.assertLessEqual(w.counts()["alive"], B.FIELD_SECONDS)
            self.assertFair(w)

    def test_full_run_passes_check(self):
        """맞지 않는 캐릭터가 원을 그리며 10분: 보스 둘이 나오고 클리어, 내내 check() 통과"""
        w = World(today("2026-12-21"), random.Random(3))
        w.iframe = 1e12
        seen, i = set(), 0
        while w.state != "clear":
            if w.state == "pick":
                w.pick(0)
            elif w.state == "chest":
                w.take_chest()
            else:
                i += 1
                seen |= set(names(w.step(B.MAX_FRAME, Input(round(math.cos(i / 40)), round(math.sin(i / 40))))))
                self.assertFair(w)
            self.assertNotEqual(w.state, "over")
        self.assertTrue({"boss_in", "chest", "level", "kill", "clear"} <= seen, seen)
        self.assertGreater(w.level, 10)
        self.assertGreater(w.elites, 0)
        self.assertEqual(w.counts()["clear"], 1)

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
