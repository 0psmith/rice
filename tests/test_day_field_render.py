"""낮의 들판 지키기 그리기 테스트 (offscreen): 다섯 맵이 그려짐, 그림 파일이 없어도 판이 돎, 이펙트 상한·히트스톱·느린 동작,
보물상자 연출이 끝남, 화면 글자."""
import dataclasses
import math
import os
import random
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])
from ssalmeok.core.arcade.day_field import spawn  # noqa: E402
from ssalmeok.core.arcade.day_field.enemies import Enemy  # noqa: E402
from ssalmeok.core.arcade.day_field.maps import MAPS  # noqa: E402
from ssalmeok.core.arcade.day_field.today import today  # noqa: E402
from ssalmeok.core.arcade.day_field.world import Gem, Input, Item, World  # noqa: E402
from ssalmeok.core.arcade.day_field.weapons import Shot  # noqa: E402
from ssalmeok.core.balance import day_field as B  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui.windows.arcade.day_field import sprites  # noqa: E402
from ssalmeok.ui.windows.arcade.day_field.fx import MAX_NUMS, MAX_PARTS, SLOW_SCALE, Fx  # noqa: E402
from ssalmeok.ui.windows.arcade.day_field.hud import Hud  # noqa: E402
from ssalmeok.ui.windows.arcade.day_field.render import H, W, Scene  # noqa: E402
from ssalmeok.view import day_field as T  # noqa: E402

FIELD = today("2026-12-20")
RULES = ("sunny", "harvest", "shower", "windy", "heat")


def field(map_id="paddy", rule_id="sunny"):
    return dataclasses.replace(FIELD, map_id=map_id, rule_id=rule_id)


def colors(img):
    """그림에 쓰인 색의 수 (성기게 훑음). 빈 화면이면 한두 가지"""
    return len({img.pixel(x, y) for x in range(0, img.width(), 7) for y in range(0, img.height(), 7)})


def canvas():
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0))
    return img


def cam_of(w):
    return spawn.camera(w.x, w.y, w.map.size * 32)


def play(f, seconds, draw_every=30):
    """원을 그리며 걷는 캐릭터로 seconds 초 돌리며 가끔 그림. (world, fx, 마지막 그림)"""
    art = sprites.Art(f, T.DEFAULT_PET)
    while art.load_step() > 0:
        pass
    w, fx, scene, hud = World(f, random.Random(1)), Fx(), Scene(art), Hud(art)
    img, n = canvas(), 0
    while w.time < seconds and w.state not in ("over", "dusk"):
        if w.state == "pick":
            w.pick(0)
        elif w.state == "chest":
            w.take_chest()
        k = int(w.time / 2) % 4
        inp = Input(*((1, 0), (0, 1), (-1, 0), (0, -1))[k])
        fx.feed(w.step(B.STEP, inp), w)
        fx.step(B.STEP)
        n += 1
        if n % draw_every == 0:
            img = canvas()
            p = QPainter(img)
            scene.draw(p, w, fx, cam_of(w))
            hud.draw(p, w, fx)
            p.end()
    return w, fx, img


class DrawTest(unittest.TestCase):
    def test_draws_every_map(self):
        for map_id, rule_id in zip(B.MAP_IDS, RULES):
            with self.subTest(map_id=map_id, rule_id=rule_id):
                w, _, img = play(field(map_id, rule_id), 30)
                self.assertGreater(w.time, 29.9)
                self.assertEqual((img.width(), img.height()), (W, H))
                self.assertGreater(colors(img), 25)

    def test_missing_art_does_not_crash(self):
        """그림 폴더가 비어 있어도 색 도형으로 대신해 판이 돎 (상자·카드·소개·클리어 화면까지)"""
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(sprites, "resource_path", lambda p: os.path.join(d, p)):
                w, fx, img = play(field("creek", "shower"), 8, draw_every=10)
                art = sprites.Art(field("creek", "shower"), "no_such_pet")
                while art.load_step() > 0:
                    pass
        hud = Hud(art)
        w.chest_items, w.chest_big = ["sickle", "rice", "riceball", "bees", "wide"], True
        w.offers = ["seed", "feet", "riceball"]
        p = QPainter(img)
        Scene(art).draw(p, w, fx, cam_of(w))
        hud.draw(p, w, fx)
        hud.draw_cards(p, w, 0.3)
        hud.draw_chest(p, w, 2.0)
        hud.draw_intro(p, w.field, ["no_such_pet", T.DEFAULT_PET], 0)
        hud.draw_dusk(p, 1.0)
        hud.draw_over(p, 1.0, w, True)
        p.end()
        self.assertGreater(w.time, 7.9)
        self.assertGreater(colors(img), 10)

    def test_half_loaded_art_draws(self):
        """읽는 도중 어느 때 그려도 안 죽음 (바닥을 다 구운 바로 뒤, 보석·아이템을 굽기 전 포함). 다 읽기 전에는 장면을 비워 둠"""
        f = field("orchard", "sunny")
        art = sprites.Art(f, T.DEFAULT_PET)
        for name in ("gems", "gems_big", "items", "glows", "shadows", "chests", "cards", "cards_tiny", "pet", "feather"):
            self.assertTrue(hasattr(art, name), name)
        w, fx = World(f, random.Random(2)), Fx()
        w.spawning = False
        w.add("boar", w.x + 40, w.y, elite=True)
        w.add("aphid", w.x - 50, w.y + 20)
        w.gems += [Gem(w.x + 30, w.y + 30, 1), Gem(w.x - 30, w.y + 40, 50)]
        w.items += [Item(w.x + 60, w.y - 20, "food", False), Item(w.x - 60, w.y - 30, "magnet", False),
                    Item(w.x, w.y + 60, "chest", True)]
        w.offers = ["seed", "feet", "riceball"]
        w.chest_items, w.chest_big = ["sickle", "rice"], False
        scene, hud, seen_ground_not_ready = Scene(art), Hud(art), False
        while True:
            img = canvas()
            p = QPainter(img)
            scene.draw(p, w, fx, cam_of(w))
            hud.draw(p, w, fx)
            hud.draw_cards(p, w, 0.4)
            done = hud.draw_chest(p, w, 5.0)
            p.end()
            if art.ground is not None and not art.ready:
                seen_ground_not_ready = True
            if not art.ready:
                self.assertFalse(done)
                self.assertLessEqual(colors(img), 2)        # 읽는 중에는 바탕색만
            if art.load_step() <= 0 and art.ready:
                break
        self.assertTrue(seen_ground_not_ready)
        img = canvas()
        p = QPainter(img)
        scene.draw(p, w, fx, cam_of(w))
        hud.draw(p, w, fx)
        p.end()
        self.assertGreater(colors(img), 25)

    def test_drawing_does_not_change_the_game(self):
        art = sprites.Art(field(), T.DEFAULT_PET)
        while art.load_step() > 0:
            pass
        w, fx = World(field(), random.Random(3)), Fx()
        w.spawning = False
        w.add("boar", w.x + 40, w.y, elite=True)
        before = (w.x, w.y, w.hp, w.score, len(w.en), w.en[0].x)
        img = canvas()
        p = QPainter(img)
        Scene(art).draw(p, w, fx, cam_of(w))
        Hud(art).draw(p, w, fx)
        p.end()
        self.assertEqual((w.x, w.y, w.hp, w.score, len(w.en), w.en[0].x), before)

    def test_every_limit_boss_has_art(self):
        """한계 보스는 세 종류가 돌아가며 나오므로, 오늘 보스가 아닌 종류도 그림이 있어야 보임."""
        f = field()
        art = sprites.Art(f, T.DEFAULT_PET)
        while art.load_step() > 0:
            pass
        w = World(f, random.Random(1))
        kinds = {w._boss_of(n)[0] for n in range(5)}
        self.assertEqual(set(art.bosses), set(B.BOSS_IDS))
        self.assertTrue(kinds <= set(art.bosses))

    def test_forget_releases_and_draw_survives(self):
        art = sprites.Art(field(), T.DEFAULT_PET)
        while art.load_step() > 0:
            pass
        self.assertTrue(art.ready)
        art.forget()
        self.assertIsNone(art.ground)
        w = World(field(), random.Random(1))
        img = canvas()
        p = QPainter(img)
        Scene(art).draw(p, w, Fx(), cam_of(w))      # 놓은 뒤에 불려도 죽지 않음
        p.end()


class FxTest(unittest.TestCase):
    def setUp(self):
        self.w = World(field(), random.Random(1))
        self.w.spawning = False
        self.fx = Fx(random.Random(1))

    def enemy(self, kind="aphid", elite=False):
        return Enemy(kind, self.w.x + 30, self.w.y, elite=elite)

    def test_fx_caps(self):
        e = self.enemy()
        self.fx.feed([("kill", e, 1) for _ in range(1000)] + [("hit", e, 3.0, "seed") for _ in range(1000)], self.w)
        self.assertLessEqual(len(self.fx.parts), MAX_PARTS)
        self.assertLessEqual(len(self.fx.nums), MAX_NUMS)
        self.assertEqual((MAX_PARTS, MAX_NUMS), (600, 40))
        for _ in range(int(5 / B.STEP)):
            self.fx.step(B.STEP)
        self.assertEqual((self.fx.parts, self.fx.nums), ([], []))

    def test_fx_low_mode(self):
        self.fx.low = True
        e = self.enemy()
        self.fx.feed([("kill", e, 1) for _ in range(1000)] + [("hit", e, 3.0, "seed") for _ in range(100)], self.w)
        self.assertEqual(len(self.fx.nums), 0)
        self.assertLessEqual(len(self.fx.parts), 200)

    def test_hitstop_and_slowmo(self):
        self.assertEqual(self.fx.time_scale, 1.0)
        self.fx.feed([("kill", self.enemy("boar", elite=True), 25)], self.w)
        self.assertLess(self.fx.time_scale, 1.0)
        self.fx.step(0.04)
        self.assertLess(self.fx.time_scale, 1.0)
        self.fx.step(0.02)
        self.assertEqual(self.fx.time_scale, 1.0)
        boss = Enemy("toad", self.w.x + 60, self.w.y)
        self.fx.feed([("kill", boss, 1000), ("boss_kill", boss)], self.w)
        self.assertEqual(self.fx.time_scale, 0.0)           # 멈칫 0.08초
        self.fx.step(0.05)
        self.assertEqual(self.fx.time_scale, 0.0)
        self.fx.step(0.05)                                  # 멈칫이 끝나고 남은 0.02초는 느린 동작에서 뺌
        self.assertEqual(self.fx.time_scale, SLOW_SCALE)
        for _ in range(11):                                 # 느린 동작은 멈칫 뒤 0.6초를 다 씀
            self.fx.step(0.05)
        self.assertEqual(self.fx.time_scale, SLOW_SCALE)
        self.fx.step(0.04)
        self.assertEqual(self.fx.time_scale, 1.0)

    def test_offscreen_hits_make_no_numbers(self):
        """화면 밖 피해 숫자는 만들지 않음 (보이는 숫자가 상한에서 밀려나지 않게). cam 을 주면 그 화면으로 봄"""
        near = self.enemy("aphid")
        far = Enemy("aphid", self.w.x + 2000, self.w.y + 2000)
        self.fx.feed([("hit", near, 3, "seed")], self.w)
        self.assertEqual(len(self.fx.nums), 1)
        self.fx.feed([("hit", far, 3, "seed")] * (MAX_NUMS + 5), self.w)
        self.assertEqual(len(self.fx.nums), 1)
        self.fx.feed([("hit", far, 3, "seed")], self.w, cam=(far.x - 240, far.y - 200))
        self.assertEqual(len(self.fx.nums), 2)

    def test_shake_and_banner(self):
        boss = Enemy("crow_king", self.w.x + 200, self.w.y)
        self.fx.feed([("spawn", boss), ("boss_in", boss)], self.w)
        self.assertEqual(self.fx.banner[0], "까마귀 대장이 나타났어요!")
        dx, dy = self.fx.shake
        self.fx.step(0.03)
        self.assertNotEqual(self.fx.shake, (0.0, 0.0))
        for _ in range(200):
            self.fx.step(0.05)
        self.assertEqual(self.fx.shake, (0.0, 0.0))
        self.assertIsNone(self.fx.banner)

    def test_surge_banner_under_boss(self):
        self.fx.banner = None
        self.fx.feed([("surge", "pack", "hopper")], self.w)
        self.assertEqual(self.fx.banner[0], "메뚜기 떼가 몰려와요!")
        self.assertGreater(self.fx.hurt, 0)
        boss = Enemy("toad", self.w.x + 200, self.w.y)
        self.fx.feed([("boss_in", boss), ("surge", "ring", None)], self.w)
        self.assertEqual(self.fx.banner[0], "왕두꺼비가 나타났어요!")      # 보스 띠를 덮지 않음

    def test_every_event_is_handled(self):
        """규칙이 내는 모든 일어난 일을 받아도 죽지 않고, 무기 일은 파티클을 만듦"""
        e, boss = self.enemy(), Enemy("beetle", self.w.x + 80, self.w.y)
        x, y = self.w.x, self.w.y
        events = [("spawn", e), ("boss_in", boss), ("hit", e, 2.5, "can"), ("kill", e, 1), ("boss_kill", boss),
                  ("gem", x, y, 5), ("pickup", "gem"), ("pickup", "food"), ("pickup", "magnet"), ("magnet",), ("merge", x, y),
                  ("level", 2), ("chest", ["seed"], False), ("hurt", 4), ("swing", x, y, 0.5), ("splash", x, y, 0.0, 110),
                  ("pop", x, y, 50), ("sting", x, y), ("boom", x, y, 70), ("slam", x, y, 100), ("stun", boss), ("stage", 2), ("surge", "ring", None),
                  ("quack", x, y), ("bounce", x, y), ("sprinkle", x, y, 22), ("zap", [(x, y - 90), (x, y), (x + 40, y)]), ("dusk",), ("over",)]
        self.fx.feed(events, self.w)
        self.assertGreater(len(self.fx.parts), 50)
        self.assertGreater(len(self.fx.rings), 3)


class NewWeaponDrawTest(unittest.TestCase):
    def test_new_shots_are_drawn(self):
        """오리·호박·고춧가루·번개가 저마다 화면에 보임 (그림 파일이 있든 없든)"""
        for missing in (False, True):
            with mock.patch.object(sprites, "load", return_value=None) if missing else mock.patch.object(sprites, "FAKE", 1, create=True):
                art = sprites.Art(field(), T.DEFAULT_PET)
                while art.load_step() > 0:
                    pass
            w = World(art.field, random.Random(1))

            def shot():
                img, fx = canvas(), Fx()
                fx.feed([], w)
                p = QPainter(img)
                Scene(art).draw(p, w, fx, cam_of(w))
                p.end()
                return img
            empty = shot()
            x, y = w.x + 70, w.y + 40
            for kind in ("duck", "pumpkin", "pepper", "bolt"):
                s = Shot(kind, x, y, vx=100, life=0.1, r=20)
                s.pts = [(x, y - 90), (x, y), (x + 40, y + 10)]
                w.shots = [s]
                self.assertNotEqual(shot(), empty, (kind, missing))


class HudTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.art = sprites.Art(field("orchard", "market"), T.DEFAULT_PET)
        while cls.art.load_step() > 0:
            pass

    def setUp(self):
        self.w = World(self.art.field, random.Random(1))
        self.hud = Hud(self.art)

    def test_intro_shows_start_weapon(self):
        seen = set()
        for wid, level in B.START_WEAPONS.items():
            f = dataclasses.replace(self.art.field, start=wid)
            want = B.NAMES[wid] + (" Lv 2" if level == 2 else "")
            self.assertEqual(T.intro(f)["start"], want)
            self.assertIn(f"시작 무기: {want}", T.intro_lines(f))
            img = canvas()
            p = QPainter(img)
            self.hud.draw_intro(p, f, [T.DEFAULT_PET], 0)
            p.end()
            seen.add(bytes(img.constBits()))
        self.assertEqual(len(seen), len(B.START_WEAPONS))

    def test_chest_animation_ends(self):
        self.w.chest_items, self.w.chest_big = ["sickle", "rice", "riceball", "bees", "wide"], True
        img = canvas()
        p = QPainter(img)
        done, t = [], 0.0
        while t <= 4.0:
            done.append(self.hud.draw_chest(p, self.w, t))
            t += 1 / 30
        p.end()
        self.assertFalse(done[0])
        self.assertTrue(done[-1])
        self.assertLess(done.index(True) / 30, 4.0)
        self.assertGreater(done.index(True) / 30, 2.9)

    def test_small_chest_and_three_end(self):
        for items, big in ((["seed"], False), (["seed", "can", "riceball"], True)):
            with self.subTest(n=len(items)):
                self.w.chest_items, self.w.chest_big = items, big
                img = canvas()
                p = QPainter(img)
                self.assertFalse(self.hud.draw_chest(p, self.w, 0.5))
                self.assertTrue(self.hud.draw_chest(p, self.w, 4.0))
                p.end()

    def test_rule_desc_fits_intro(self):
        """소개 칸의 규칙 설명은 한 줄이라 칸 너비(안쪽 여백 12씩)를 넘으면 잘림"""
        for rule, r in B.RULES.items():
            self.assertLessEqual(self.hud.fm[11].horizontalAdvance(r["desc"]), W - 80 - 24, rule)

    def test_cards_and_intro_draw(self):
        self.w.offers = ["seed", "sickle", "rice"]
        img = canvas()
        p = QPainter(img)
        self.hud.draw_cards(p, self.w, 0.6)
        self.hud.draw_intro(p, self.w.field, [T.DEFAULT_PET], 0)
        self.hud.draw_dusk(p, 2.0)
        p.end()
        self.assertGreater(colors(img), 10)

    def drawn(self, fx=None, best=None, state="play"):
        """HUD 한 장을 그리며 쓴 글자들"""
        fx = fx or Fx()
        got = []
        real = Hud.text
        with mock.patch.object(Hud, "text", lambda h, p, x, y, s, *a, **k: (got.append(s), real(h, p, x, y, s, *a, **k))):
            img = canvas()
            p = QPainter(img)
            self.hud.draw(p, self.w, fx, best)
            if state == "over":
                self.hud.draw_over(p, 2.0, self.w, True)
            p.end()
        return got

    def test_top_before_and_after_limit(self):
        """5:00 전에는 지난 시간과 다음 보스, 뒤에는 한계 단계까지"""
        self.w.time = 125.0
        got = self.drawn()
        self.assertIn("2:05", got)
        self.assertIn("다음 보스까지 0:25", got)
        self.assertFalse(any("한계" in s for s in got))
        self.w.time = 462.9
        got = self.drawn()
        self.assertIn("7:42", got)
        self.assertIn(T.stage_text(self.w.stage), got)

    def test_best_line(self):
        self.assertFalse(any("이번 주 최고" in s for s in self.drawn(best=None)))
        self.assertIn(T.best_text(self.w.score, 500), self.drawn(best=500))

    def test_banners_and_over(self):
        fx = Fx()
        fx.feed([("stage", 3)], self.w)
        self.assertEqual(fx.banner[0], T.stage_banner(3))
        self.assertGreater(fx.hurt, 0)
        fx.banner_gold(T.BEST_BANNER)
        fx.step(0.3)                                    # 띠가 다 펼쳐진 뒤에 글이 보임
        got = self.drawn(fx)
        self.assertIn(T.stage_banner(3), got)
        self.assertIn(T.BEST_BANNER, got)
        self.w.time = 462.0
        got = self.drawn(state="over")
        self.assertIn(T.over_line(self.w.alive, self.w.stage), got)
        self.assertIn(T.NEW_BEST, got)

    def test_boss_bar_shows_the_last_boss(self):
        self.w.spawning = False
        self.w.add("crow_king", self.w.x + 100, self.w.y)
        self.w.add("toad", self.w.x - 100, self.w.y, final=True)
        got = self.drawn()
        self.assertIn(T.boss_name("toad"), got)
        self.assertNotIn(T.boss_name("crow_king"), got)


class ViewTextTest(unittest.TestCase):
    def test_view_texts(self):
        self.assertEqual(T.time_left(462), "7:42")
        self.assertEqual(T.time_left(0), "0:00")
        self.assertEqual(T.time_left(59.2), "1:00")
        self.assertEqual(T.pet_choices(["x"], set()), ["g_hamster"])
        self.assertEqual(T.pet_choices(["x", "cat", "cat", "dog"], {"cat", "dog"}), ["cat", "dog"])
        self.assertEqual(T.DEFAULT_PET, "g_hamster")
        self.assertEqual(T.DUSK_TEXT, "해가 졌어요")
        self.assertEqual(T.DUSK_SUB, "들판을 끝까지 지켜냈어요!")
        self.assertFalse(hasattr(T, "CLEAR_TEXT"))
        lines = T.intro_lines(FIELD)
        self.assertTrue(any(MAPS[FIELD.map_id].name in s for s in lines))
        self.assertTrue(any(FIELD.rule["name"] in s for s in lines))
        self.assertEqual(lines[-1], T.ENDLESS_LINE)
        # 보스가 나오는 때는 HUD 시계(지난 시간)와 같은 말로: 2:30 에 중간 보스, 5:00 에 오늘의 보스
        self.assertEqual(T.boss_when(B.MID_BOSS_AT), "2:30")
        self.assertEqual(T.boss_when(B.BOSS_AT), "5:00")
        info = T.intro(FIELD)
        self.assertEqual((info["mid_when"], info["boss_when"]), ("2:30", "5:00"))
        self.assertIn(f"중간 보스: {T.boss_name(FIELD.mid_boss)} (2:30에 나와요)", lines)
        self.assertIn(f"오늘의 보스: {T.boss_name(FIELD.boss)} (5:00에 나와요)", lines)

    def test_endless_texts(self):
        self.assertEqual(T.clock(462.9), "7:42")
        self.assertEqual(T.clock(0), "0:00")
        self.assertEqual(T.stage_text(2), "한계 2단계")
        self.assertEqual(T.stage_banner(3), "한계 3단계 — 적이 더 세졌어요")
        self.assertEqual(T.next_boss_text(41.2), "다음 보스까지 0:42")
        self.assertIsNone(T.best_text(100, None))
        self.assertIsNone(T.best_text(100, 0))
        self.assertEqual(T.best_text(100, 100), "이번 주 최고까지 0")
        self.assertEqual(T.best_text(100, 12345), "이번 주 최고까지 12,245")
        self.assertEqual(T.best_text(101, 100), T.BEST_KEEP)
        self.assertEqual(T.BEST_KEEP, "최고 기록 갱신 중")
        self.assertEqual(T.BEST_BANNER, "최고 기록 갱신!")
        self.assertEqual(T.over_line(462, 3), "버틴 시간 7:42 · 한계 3단계")
        self.assertEqual(T.over_line(250, 0), "버틴 시간 4:10")
        self.assertEqual(T.NEW_BEST, "최고 기록!")
        self.assertEqual(T.ENDLESS_LINE, "그 뒤로는 끝없이 세져요. 얼마나 버틸 수 있을까요?")
        self.assertEqual(T.surge_banner("ring", None), "해충이 사방에서 몰려와요!")
        self.assertEqual(T.surge_banner("pack", "mouse"), "들쥐 떼가 몰려와요!")

    def test_boss_banner(self):
        self.assertEqual(T.boss_banner("crow_king"), "까마귀 대장이 나타났어요!")
        self.assertEqual(T.boss_banner("toad"), "왕두꺼비가 나타났어요!")
        self.assertEqual(T.boss_banner("beetle"), "장수풍뎅이가 나타났어요!")

    def test_every_item_has_art(self):
        """무기·보조마다 카드 그림, 새 투사체 그림이 있음 (없으면 임시 도형으로 그려져 눈치채기 어려움)"""
        for name in [f"card_{i}" for i in (*B.WEAPON_IDS, *B.PASSIVE_IDS)] + ["weapon_ducks", "weapon_pumpkin"]:
            self.assertTrue(os.path.isfile(resource_path(f"arcade/day_field/{name}.png")), name)

    def test_card_text(self):
        name, desc = T.card_text("sickle", 0)
        self.assertEqual(name, "회전 낫")
        self.assertTrue(desc)
        name, desc = T.card_text("seed", 1)
        self.assertIn("Lv 2", name)
        self.assertIn("알 +1", desc)
        self.assertEqual(T.card_text("riceball", 0)[0], "주먹밥")
        for i in (*B.WEAPON_IDS, *B.PASSIVE_IDS):
            for lv in range(B.ITEM_MAX):
                with self.subTest(i=i, lv=lv):
                    self.assertTrue(all(T.card_text(i, lv)))
                    if i in B.WEAPON_IDS and lv:
                        self.assertNotEqual(T.card_text(i, lv)[1], "더 강해져요")     # 무엇이 오르는지 보임
        for word in ("맞는 적 +", "피해 +", "거리 +"):
            self.assertIn(word, T.card_text("spark", 1)[1])
        self.assertIn("받는 피해", T.card_text("hat", 2)[1])


class PerfShape(unittest.TestCase):
    def test_late_scene_draws_with_many_enemies(self):
        """적 250 + 파티클 600 장면이 예외 없이 그려짐 (시간은 보고서에서 잼)"""
        f = field("sunflower", "harvest")
        art = sprites.Art(f, T.DEFAULT_PET)
        while art.load_step() > 0:
            pass
        w, fx = World(f, random.Random(5)), Fx(random.Random(5))
        w.spawning = False
        w.time = 500.0
        rng = random.Random(9)
        kinds = list(B.ENEMIES)
        while len(w.en) < 250:
            a, d = rng.uniform(0, math.tau), rng.uniform(40, 260)
            w.add(kinds[len(w.en) % len(kinds)], w.x + math.cos(a) * d, w.y + math.sin(a) * d, elite=len(w.en) % 40 == 0)
        e = w.en[0]
        fx.feed([("kill", e, 1)] * 200 + [("hit", e, 3.0, "seed")] * 60, w)
        self.assertGreaterEqual(len(fx.parts), 500)
        img = canvas()
        p = QPainter(img)
        Scene(art).draw(p, w, fx, cam_of(w))
        Hud(art).draw(p, w, fx)
        p.end()
        self.assertGreater(colors(img), 25)


if __name__ == "__main__":
    unittest.main()
