"""펫 출력 크기 (이슈 #287): 펫마다 64 / 96 / 128px 로 걷는 크기를 정함.
- 값 정리(core/animals.clean_size, animals.json 의 선택 칸 size), 크기 맞춤 계획(view/sprites.walk_plan), 작업표시줄 창 높이
- 저장: 디버그 창의 LocalPetStore(animals.json), 서버 ServerPetStore(pets.size, size 칸이 없는 예전 서버), 서버 펫 캐시
- 화면: 걷는 그림(AnimalAssets.walk_frames)만 크기를 따르고 다른 곳(frames)은 64 그대로, 동물 줄·창 높이, 작업표시줄 창 높이
진짜 서버와 진짜 저장 폴더는 건드리지 않습니다."""
import json
import os
import random
import shutil
import tempfile
import unittest

from test_window import APP, WindowCase  # noqa: E402  (offscreen, 임시 APPDATA 를 먼저 정함)

from test_pets_server_store import FakeAuth, FakePetServer, make_gif  # noqa: E402

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.core.petfiles import PetError, parse_size, sha_of  # noqa: E402
from ssalmeok.devtools import pets as dev  # noqa: E402
from ssalmeok.net import pet_store as S  # noqa: E402
from ssalmeok.net import pets as P  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.ui.main import animals as ui_animals  # noqa: E402
from ssalmeok.view import monitors, sprites  # noqa: E402

KEY = "sb_publishable_test"


def restore_animals():
    animals.apply_server([])
    animals.reload()


# ---------- 값 정리 ----------
class CleanSizeTest(unittest.TestCase):
    def test_clean_size(self):
        self.assertEqual(animals.PET_SIZES, (64, 96, 128))
        self.assertEqual(animals.DEFAULT_PET_SIZE, sprites.ANIMAL_DISPLAY)     # 기본 = 예전 걷는 크기
        for v in (64, 96, 128, 96.0):
            self.assertEqual(animals.clean_size(v), int(v))
            self.assertIsInstance(animals.clean_size(v), int)
        for v in (None, 0, 32, 100, 256, -96, "96", True, float("nan"), [96], {"size": 96}):
            self.assertEqual(animals.clean_size(v), 64, v)

    def test_pet_size_lookup(self):
        table = {"a": {"id": "a", "size": 128}, "b": {"id": "b"}, "c": {"id": "c", "size": 7}}
        self.assertEqual(animals.pet_size("a", table), 128)
        self.assertEqual(animals.pet_size("b", table), 64)
        self.assertEqual(animals.pet_size("c", table), 64)
        self.assertEqual(animals.pet_size("없음", table), 64)

    def test_animals_json_and_entries(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "animals.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump([{"id": "a", "name": "가"}, {"id": "b", "name": "나", "size": 96},
                       {"id": "c", "name": "다", "size": 33}], f)
        got = {a["id"]: a for a in animals.load_animals(path)}
        self.assertNotIn("size", got["a"])                  # 안 적었으면 칸도 없음 (예전 목록 모양 그대로)
        self.assertEqual(got["b"]["size"], 96)
        self.assertEqual(got["c"]["size"], 64)              # 이상한 값은 기본
        self.assertEqual(animals._clean_entry({"id": "x", "size": "big"})["size"], 64)
        self.assertNotIn("size", animals._clean_entry({"id": "x"}))

    def test_parse_size(self):
        self.assertIsNone(parse_size(None))
        self.assertEqual([parse_size(v) for v in (64, 96, 128, "96", " 128 ")], [64, 96, 128, 96, 128])
        for v in (0, 32, 100, "큰", "", True, 96.5):
            with self.assertRaises(PetError):
                parse_size(v)


# ---------- 크기 맞춤 계획 / 움직임 / 작업표시줄 창 ----------
class PlanTest(unittest.TestCase):
    def test_default_is_unchanged(self):
        for w, h in ((32, 32), (16, 16), (48, 48), (64, 64), (128, 128), (96, 96), (40, 30)):
            self.assertEqual(sprites.walk_plan(w, h), sprites.fit_plan(w, h))
            self.assertEqual(sprites.walk_plan(w, h, 64), sprites.fit_plan(w, h))

    def test_bigger_sizes_hit_exact_height(self):
        self.assertEqual(sprites.walk_plan(32, 32, 96), ("zoom", 3))
        self.assertEqual(sprites.walk_plan(32, 32, 128), ("zoom", 4))
        self.assertEqual(sprites.walk_plan(64, 64, 128), ("zoom", 2))
        self.assertEqual(sprites.walk_plan(128, 128, 128), ("zoom", 1))
        self.assertEqual(sprites.walk_plan(64, 64, 96), ("pixel", 96, 96))      # 정수 배가 아니면 가까운 픽셀
        self.assertEqual(sprites.walk_plan(48, 40, 96), ("pixel", 115, 96))     # 가로세로 비율 그대로
        self.assertEqual(sprites.walk_plan(128, 128, 96), ("shrink", 96, 96))   # 원본이 더 크면 줄임
        self.assertEqual(sprites.walk_plan(0, 0, 96), ("zoom", 1))

    def test_walker_geo_size(self):
        work = (0, 0, 1920, 1040)
        self.assertEqual(monitors.walker_geo(work), (0, 1040 - 68, 1920, 68))    # 기본 64 + 여유 4 (예전과 같음)
        for size in (96, 128):
            x, y, w, h = monitors.walker_geo(work, size)
            self.assertEqual((x, w, y + h, h), (0, 1920, 1040, size + monitors.WALK_PAD))   # 아래 끝(바닥) 그대로

    def test_step_uses_size_for_edges(self):
        rng = random.Random(3)
        sp = {"big": sprites.new_sprite(rng)}
        frames = {"walk": ["w"], "idle": ["i"], "rest": ["r"]}
        sizes = {"big": 128}
        W = 600
        for _ in range(400):
            sprites.step_sprites(sp, W, 0.1, 0, 12, lambda a, s, f: frames[s], lambda a, s: None, rng,
                                 size_of=sizes.get)
            self.assertGreaterEqual(sp["big"]["x"], 0)
            self.assertLessEqual(sp["big"]["x"], W - 128)        # 큰 그림도 칸 오른쪽 밖으로 나가지 않음


# ---------- 디버그 창: animals.json ----------
class LocalStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "animals")
        os.makedirs(self.root)
        with open(os.path.join(self.root, "animals.json"), "w", encoding="utf-8") as f:
            f.write('[\n {"id": "bear", "name": "곰"}\n]\n')
        self.src = {}
        for i, m in enumerate(("walk", "idle", "rest")):
            p = os.path.join(self.tmp, f"{m}.gif")
            with open(p, "wb") as f:
                f.write(make_gif(frames=i + 2, seed=i))
            self.src[m] = p
        self.store = dev.LocalPetStore(self.root, trash=lambda p: True)

    def data(self):
        with open(os.path.join(self.root, "animals.json"), encoding="utf-8") as f:
            return {d["id"]: d for d in json.load(f)}

    def test_add_update_size(self):
        self.store.add("g_big", "큰 펫", "", self.src, size=128)
        self.store.add("g_small", "보통 펫", "", self.src, size=64)
        self.store.add("g_none", "안 고름", "", self.src)
        d = self.data()
        self.assertEqual(d["g_big"]["size"], 128)
        self.assertNotIn("size", d["g_small"])                   # 기본 64 는 적지 않음
        self.assertNotIn("size", d["g_none"])
        self.assertEqual(self.store.get("g_big")["size"], 128)
        self.assertEqual(self.store.get("bear")["size"], 64)
        self.assertEqual({r["id"]: r["size"] for r in self.store.list()}, {"bear": 64, "g_big": 128, "g_small": 64,
                                                                          "g_none": 64})
        self.store.update("g_big", "g_big", "큰 펫", "", {})          # size 를 안 주면 그대로
        self.assertEqual(self.data()["g_big"]["size"], 128)
        self.store.update("g_big", "g_big", "큰 펫", "", {}, size=96)
        self.assertEqual(self.data()["g_big"]["size"], 96)
        self.store.update("g_big", "g_big", "큰 펫", "", {}, size=64)  # 64 로 돌리면 칸이 빠짐
        self.assertNotIn("size", self.data()["g_big"])
        with self.assertRaises(PetError):
            self.store.update("bear", "bear", "곰", "", {}, size=100)
        self.assertNotIn("size", self.data()["bear"])                  # 실패하면 아무것도 안 바뀜
        self.assertEqual(animals.load_animals(os.path.join(self.root, "animals.json"))[0]["id"], "bear")


# ---------- 서버: 저장할 곳과 캐시 ----------
class OldPetServer(FakePetServer):
    """size 칸이 없는 예전 서버 (20270101000090_pet_size.sql 전): size 를 읽거나 쓰면 PostgREST 처럼 거절"""

    def table(self, req):
        if req.method == "GET" and "size" in (req.query.get("select") or "").split(","):
            return 400, {"code": "42703", "message": "column pets.size does not exist"}, None
        if req.method in ("POST", "PATCH"):
            body = req.json()
            rows = body if isinstance(body, list) else [body]
            if any("size" in r for r in rows):
                return 400, {"code": "PGRST204", "message": "Could not find the 'size' column of 'pets' in the schema cache"}, None
        return super().table(req)


class ServerSizeTest(unittest.TestCase):
    server_class = FakePetServer

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ssalmeok_petsize_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fake = self.server_class()
        self.addCleanup(self.fake.close)
        self.client = Client(self.fake.url, KEY, token=lambda force=False: "user-token", retries=0, sleep=lambda s: None)
        self.save_dir = os.path.join(self.tmp, "save")
        self.store = S.ServerPetStore(self.client, FakeAuth(), save_dir=self.save_dir)
        self.gifs = {}
        for i, m in enumerate(("walk", "idle", "rest")):
            p = os.path.join(self.tmp, f"{m}.gif")
            with open(p, "wb") as f:
                f.write(make_gif(frames=i + 2, seed=i))
            self.gifs[m] = p

    def put_row(self, aid, size=None):
        motions = {}
        for i, m in enumerate(P.MOTIONS):
            data = make_gif(frames=i + 2, seed=i)
            path = f"{aid}/{aid}_{m}_32px.gif"
            self.fake.objects[path] = data
            motions[m] = {"path": path, "size": 32, "frames": i + 2, "sha": sha_of(data)}
        row = {"id": aid, "name": aid, "weight": 1, "status": "active", "fps": None, "motions": motions, "rev": 1,
               "updated_at": "t"}
        if size is not None:
            row["size"] = size
        self.fake.rows[aid] = row


class ServerStoreSizeTest(ServerSizeTest):
    def test_parse_row_size(self):
        base = {"id": "a", "motions": {"walk": {"path": "a/a_walk_32px.gif"}}}
        self.assertEqual(P.parse_row(dict(base, size=128))["size"], 128)
        self.assertEqual(P.parse_row(base)["size"], 64)                 # 예전 서버 행
        self.assertEqual(P.parse_row(dict(base, size=100))["size"], 64)
        self.assertIn("size", P.COLUMNS.split(","))
        self.assertNotIn("size", P.OLD_COLUMNS.split(","))

    def test_add_and_update_send_size(self):
        self.store.add("t_big", "큰 펫", "", self.gifs, size=128)
        self.assertEqual(self.fake.rows["t_big"]["size"], 128)
        rows = {r["id"]: r for r in self.store.list()}
        self.assertEqual(rows["t_big"]["size"], 128)
        self.assertTrue(self.store.sized)
        self.store.update("t_big", "t_big", "큰 펫", "", {}, size=96)
        self.assertEqual(self.fake.rows["t_big"]["size"], 96)
        self.store.update("t_big", "t_big", "큰 펫 2", "", {})             # size 를 안 주면 보내지 않음 (서버 값 그대로)
        self.assertEqual(self.fake.rows["t_big"]["size"], 96)
        with self.assertRaises(PetError):
            self.store.update("t_big", "t_big", "큰 펫", "", {}, size=200)
        self.assertEqual(S.seed_row("a", "가", 1, {}), {"id": "a", "name": "가", "weight": 1, "motions": {}})

    def test_cache_carries_size_to_animals(self):
        self.put_row("zz_big", 128)
        self.put_row("zz_mid", 96)
        self.put_row("zz_def")
        cache = P.PetCache(self.save_dir, self.client)
        cache.sync()
        got = {a["id"]: a for a in cache.animals()}
        self.assertEqual(got["zz_big"]["size"], 128)
        self.assertEqual(got["zz_mid"]["size"], 96)
        self.assertNotIn("size", got["zz_def"])                       # 64 는 안 붙임 (예전 캐시와 같은 모양)
        self.fake.rows["zz_big"]["size"] = 64                         # 크기만 바뀜: 그림은 다시 받지 않고 크기는 최신으로
        self.fake.rows["zz_big"]["rev"] = 2
        before = len([r for r in self.fake.requests if "/storage/" in r.path])
        cache.sync()
        self.assertEqual(len([r for r in self.fake.requests if "/storage/" in r.path]), before)
        self.assertNotIn("size", {a["id"]: a for a in cache.animals()}["zz_big"])
        try:
            animals.apply_server(cache.animals())
            self.assertEqual(animals.pet_size("zz_mid"), 96)
            self.assertEqual(animals.pet_size("zz_big"), 64)
        finally:
            restore_animals()

    def test_old_index_without_size(self):
        """size 를 적기 전(2.15 이하)에 받아 둔 캐시 목록도 그대로 읽고 64"""
        self.put_row("zz_old")
        cache = P.PetCache(self.save_dir, self.client)
        cache.sync()
        index = cache.load_index()
        index["pets"]["zz_old"].pop("size", None)
        cache._save_index(index)
        self.assertNotIn("size", cache.animals()[0])


class OldServerSizeTest(ServerSizeTest):
    server_class = OldPetServer

    def test_reads_without_size_column(self):
        self.put_row("zz_old")
        cache = P.PetCache(self.save_dir, self.client)
        result = cache.sync()
        self.assertEqual((result["offline"], result["updated"]), (False, ["zz_old"]))
        self.assertEqual([a["id"] for a in cache.animals()], ["zz_old"])
        rows = self.store.list()
        self.assertEqual((rows[0]["size"], self.store.sized), (64, False))

    def test_save_on_old_server(self):
        self.store.list()                                             # 예전 서버인 것을 알아 둠
        self.store.add("t_dog", "강아지", "", self.gifs, size=64)        # 64 는 칸을 빼고 보내 저장됨
        self.assertNotIn("size", self.fake.rows["t_dog"])
        self.store.update("t_dog", "t_dog", "멍멍이", "", {}, size=64)
        self.assertEqual(self.fake.rows["t_dog"]["name"], "멍멍이")
        with self.assertRaises(PetError) as cm:
            self.store.update("t_dog", "t_dog", "멍멍이", "", {}, size=128)
        self.assertEqual(str(cm.exception), S.NO_SIZE_COLUMN)


# ---------- 화면: 걷는 그림, 동물 줄, 작업표시줄 ----------
def resize_pet(aid, size):
    """지금 동물 목록에서 그 펫의 출력 크기만 바꿉니다 (서버 펫을 받은 것처럼). 그림 캐시는 generation 으로 비워짐"""
    animals.set_animals([dict(a, size=size) if a["id"] == aid else a for a in animals.ANIMALS])


class WalkFramesTest(WindowCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(restore_animals)

    def test_walk_frames_follow_size_others_stay_64(self):
        assets = ui_animals.AnimalAssets()
        self.assertEqual(assets.frames("g_shiba", "walk", False)[0].height(), 64)
        self.assertIs(assets.walk_frames("g_shiba", "walk", False), assets.frames("g_shiba", "walk", False))
        for size in (96, 128):
            resize_pet("g_shiba", size)
            self.assertEqual(assets.walk_size("g_shiba"), size)
            walk = assets.walk_frames("g_shiba", "walk", True)
            self.assertTrue(walk)
            self.assertEqual({pm.height() for pm in walk}, {size})
            self.assertEqual(assets.frames("g_shiba", "idle", False)[0].height(), 64)     # 도감·뽑기 쪽은 그대로
            self.assertEqual(ui_animals.AnimalStills(assets).get("g_shiba").height(), 64)
        resize_pet("cat", 128)                                          # 시트 펫도 같음
        self.assertEqual({pm.height() for pm in assets.walk_frames("cat", "walk", False)}, {128})
        self.assertEqual(assets.frames("cat", "walk", False)[0].height(), 64)

    def test_pixel_scale_stays_crisp(self):
        from PySide6.QtGui import QColor, QPixmap
        pm = QPixmap(2, 2)
        pm.fill(QColor(255, 0, 0))
        img = pm.toImage()
        img.setPixelColor(1, 1, QColor(0, 0, 255))
        out = ui_animals.walk_pixmap(QPixmap.fromImage(img), 3).toImage()    # 2 -> 3 은 정수 배가 아님
        self.assertEqual((out.width(), out.height()), (3, 3))
        colors = {out.pixelColor(x, y).name() for x in range(3) for y in range(3)}
        self.assertEqual(colors, {"#ff0000", "#0000ff"})             # 섞인 색 없음 (가까운 픽셀)


class StripAndWalkerTest(WindowCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(restore_animals)

    def test_strip_and_window_grow_for_big_pet(self):
        win = self.make_window()
        ctl = win.ctl
        h0, strip0 = win.height(), win.animals.height()
        self.assertEqual(strip0, ui_animals.STRIP_H)
        ctl.game.farm["animals"].update({"g_shiba": 1, "fox": 1})
        ctl.game.farm["animal_slots"] = 3
        ctl.toggle_animal(False, "fox")
        APP.processEvents()
        self.assertEqual((win.height(), win.animals.height()), (h0, strip0))   # 64 펫은 예전 그대로
        resize_pet("g_shiba", 128)
        self.assertEqual(ctl.toggle_animal(False, "g_shiba"), "on")
        APP.processEvents()
        self.assertEqual(win.animals.minimumHeight(), 128 + ui_animals.STRIP_PAD)
        # 창은 늘어난 줄이 들어갈 만큼만 커짐 (지금 글꼴이 고정 높이보다 작으면 남는 자리부터 써서 64 보다 덜 커질 수 있음)
        self.assertGreater(win.height(), h0 - 1)
        self.assertLessEqual(win.height(), h0 + 128 - 64)
        self.assertGreaterEqual(win.height(), win.layout().sizeHint().height())
        strip = win.animals
        strip.set_active(True)
        strip.resize(strip.width(), strip.minimumHeight())
        for _ in range(5):
            strip.tick()
        for aid, sp in strip.sprites.items():
            if sp["img"] is not None:
                self.assertEqual(sp["img"].height(), 128 if aid == "g_shiba" else 64)
        strip.grab()                                                   # 그려도 문제없음 (발은 줄 아래 2px 위)
        ctl.toggle_animal(False, "g_shiba")                            # 큰 펫을 끄면 돌아옴
        APP.processEvents()
        self.assertEqual((win.height(), win.animals.minimumHeight()), (h0, strip0))

    def test_taskbar_window_height(self):
        win = self.make_window()
        ctl = win.ctl
        wk = win.walkers
        made = []
        wk.make_window = lambda: made.append(wk.size) or False      # 진짜 맨 위 창은 띄우지 않음 (크기만 봄)
        ctl.game.farm["animals"].update({"g_shiba": 1, "fox": 1})
        ctl.game.farm["walk_slots"] = 3
        ctl.toggle_animal(True, "fox")
        self.assertEqual(wk.size, 64)
        resize_pet("g_shiba", 96)
        self.assertEqual(ctl.toggle_animal(True, "g_shiba"), "on")
        self.assertEqual(wk.size, 96)                                   # 걷는 펫 중 가장 큰 크기
        ctl.toggle_animal(True, "g_shiba")
        self.assertEqual(wk.size, 64)
        self.assertTrue(made)


if __name__ == "__main__":
    unittest.main()
