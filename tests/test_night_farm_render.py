"""밤의 농장 지키기 그리기 테스트 (offscreen): 다섯 맵과 여섯 규칙이 그려짐, 그림 파일이 빠지거나 깨져도 판이 돎, 이펙트가 쌓이지 않음."""
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])
from ssalmeok.core.arcade.night_farm.enemies import Enemy  # noqa: E402
from ssalmeok.core.arcade.night_farm.tonight import Night, tonight  # noqa: E402
from ssalmeok.core.arcade.night_farm.world import Input, World  # noqa: E402
from ssalmeok.core.balance import night_farm as B  # noqa: E402
from ssalmeok.devtools.night_farm_bot import Bot  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui.windows.arcade.night_farm import sprites  # noqa: E402
from ssalmeok.ui.windows.arcade.night_farm.fx import MAX_CHUNKS, MAX_CORPSES, MAX_PARTS, Fx  # noqa: E402
from ssalmeok.ui.windows.arcade.night_farm.hud import Hud  # noqa: E402
from ssalmeok.ui.windows.arcade.night_farm.render import H, W, Scene  # noqa: E402

DT = 1 / 30


def night_of(map_id, rule_id):
    n = tonight("2026-12-17")
    return Night(n.day, map_id, rule_id, n.bosses, n.waves)


def colors(pm):
    """그림에 쓰인 색의 수 (성기게 훑음). 빈 화면이면 한두 가지"""
    img = pm.toImage()
    return len({img.pixel(x, y) for x in range(0, img.width(), 7) for y in range(0, img.height(), 7)})


def play(night, seconds, seed=1, low=False):
    """봇으로 seconds 초 돌리며 매 프레임 그림. (world, fx, 마지막 장면)"""
    art = sprites.Art(night).load_all()
    w, fx, scene, hud, bot = World(night, random.Random(seed)), Fx(art, random.Random(2)), Scene(art, low), Hud(), Bot(seed)
    shot = scene.draw(w, fx)
    while w.time < seconds and w.state != "over":
        if w.state == "pick":
            w.pick(w.offers[0])
        inp = bot.think(w)
        fx.feed(w.step(DT, inp), w)
        fx.step(DT, w, inp.turn)
        shot = scene.draw(w, fx)
        screen = QPixmap(W, H)
        p = QPainter(screen)
        hud.draw(p, w, fx, scene)
        p.end()
    return w, fx, shot


class DrawTest(unittest.TestCase):
    def test_every_map_and_rule_draws(self):
        for map_id, rule_id in zip(B.MAP_IDS + B.MAP_IDS[:1], B.RULES):
            with self.subTest(map_id=map_id, rule_id=rule_id):
                w, _, shot = play(night_of(map_id, rule_id), 4)
                self.assertGreater(w.time, 3.9)
                self.assertEqual((shot.width(), shot.height()), (W, H))
                self.assertGreater(colors(shot), 200)

    def test_low_draws_half_size(self):
        _, _, shot = play(night_of("paddy", "calm"), 1, low=True)
        self.assertEqual((shot.width(), shot.height()), (W // 2, H // 2))
        self.assertGreater(colors(shot), 100)

    def test_art_files_exist_for_every_night(self):
        names = [f"walls/{m}{i}" for m in B.MAP_IDS for i in (1, 2)] + [f"floors/{m}" for m in B.MAP_IDS] + [f"skies/{m}" for m in B.MAP_IDS]
        names += [f"props/{m}{i}" for m in B.MAP_IDS for i in (1, 2)] + [f"props/{n}" for n in sprites.PROPS]
        names += [f"enemies/{k}" for k in (*B.ENEMIES, "mound")] + [f"bosses/{k}" for k in B.BOSSES] + [f"guns/{g['id']}" for g in B.GUNS]
        names += [f"fx/{n}" for n in ("boom", "melon", "poof", "dust", "muzzle", "flame")] + ["upgrades", "cabinet", "icon"]
        for n in names:
            with self.subTest(n):
                self.assertTrue(os.path.exists(resource_path(f"arcade/night_farm/{n}.png")))

    def test_sheets_have_expected_size(self):
        for name, w, h in [(f"enemies/{k}", 1024, 128) for k in B.ENEMIES] + [(f"bosses/{k}", 1536, 256) for k in B.BOSSES] \
                + [(f"guns/{g['id']}", 1280, 220) for g in B.GUNS] + [("upgrades", 48 * len(B.UPGRADES), 48)] \
                + [(f"skies/{m}", sprites.SKY_W, sprites.SKY_H) for m in B.MAP_IDS]:
            with self.subTest(name):
                pm = QPixmap(resource_path(f"arcade/night_farm/{name}.png"))
                self.assertEqual((pm.width(), pm.height()), (w, h))

    def test_missing_art_does_not_crash(self):
        """그림이 하나도 없거나 깨졌어도 판은 돎"""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "arcade/night_farm/walls").mkdir(parents=True)
            (Path(d) / "arcade/night_farm/walls/paddy1.png").write_bytes(b"not a png")
            with mock.patch.object(sprites, "resource_path", lambda p: os.path.join(d, p)):
                w, _, shot = play(night_of("paddy", "rain"), 8)
        self.assertGreater(w.time, 7.9)
        self.assertEqual(shot.width(), W)


class FxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.art = sprites.Art(night_of("barn", "calm")).load_all()

    def setUp(self):
        self.w = World(self.art.night, random.Random(1))
        self.fx = Fx(self.art, random.Random(1))

    def test_kill_freezes_then_recovers(self):
        e = Enemy("hopper", self.w.x + 2, self.w.y)
        self.fx.feed([("kill", e, 100, "bullet")], self.w)
        self.assertEqual(self.fx.scale, 0.0)
        for _ in range(10):
            self.fx.step(DT, self.w)
        self.assertEqual(self.fx.scale, 1.0)

    def test_effects_are_bounded_and_fade(self):
        for i in range(60):
            self.fx.feed([("explode", 5 + i % 7, 6, 0.3, 2.5, "melon"), ("trace", 5, 5, 0.5, None), ("zap", 4, 4, 6, 6), ("shot", 0)], self.w)
        self.assertLessEqual(len(self.fx.parts), MAX_PARTS)
        self.assertLessEqual(len(self.fx.corpses), MAX_CORPSES)
        self.assertLessEqual(len(self.fx.chunks), MAX_CHUNKS)
        self.assertLessEqual(self.fx.shake, 16)
        for _ in range(int(6 / DT)):
            self.fx.step(DT, self.w)
        self.assertEqual((self.fx.parts, self.fx.booms, self.fx.rings, self.fx.zaps, self.fx.tracers, self.fx.shells), ([], [], [], [], [], []))
        self.assertLess(self.fx.shake, 0.01)

    def test_drawing_does_not_change_the_game(self):
        before = (self.w.x, self.w.y, self.w.ang, self.w.hp, self.w.score)
        Scene(self.art).draw(self.w, self.fx)
        self.assertEqual((self.w.x, self.w.y, self.w.ang, self.w.hp, self.w.score), before)
        self.assertEqual(self.w.step(0, Input()), [])


if __name__ == "__main__":
    unittest.main()
