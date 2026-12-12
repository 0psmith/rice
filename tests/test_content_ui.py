"""서버 콘텐츠 - 화면 쪽 테스트 (offscreen): 켤 때 받아 둔 콘텐츠를 농장을 읽기 전에 반영하는지, 표에 없는 작물·스킨을
저장 파일에서 지우지 않는지, 펫 확인(PetSync)과 같이 받아 바로 반영하는지 (서버 스킨 그림이 배경에, 서버 작물이 상점과 카드에
그림과 함께, 서버 글꼴 등록, 바뀐 가격), 고른 스킨이 숨겨지거나 표에서 빠져도 오류 없이 기본 모양으로.
SSALMEOK_SHOTS=<폴더> 로 돌리면 창 그림을 그 폴더에 저장합니다. 진짜 서버와 진짜 저장 폴더는 건드리지 않습니다."""
import os
import time
from unittest import mock

from test_window import APP, WindowCase  # noqa: E402  (offscreen, 임시 APPDATA 를 먼저 정함)

from content_files import crop_data, crop_files, font_bytes, font_data, restore_content, sheet_files, \
    skin_data  # noqa: E402
from online_fake import FakeCloud  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core import content as C  # noqa: E402
from ssalmeok.core.farm import new_crop, new_farm  # noqa: E402
from ssalmeok.net.content import ContentCache  # noqa: E402
from ssalmeok.net.pets import PetCache  # noqa: E402
from ssalmeok.ui import content_sync, pet_sync  # noqa: E402
from ssalmeok.ui.theme import style  # noqa: E402
from ssalmeok.ui.theme.images import crop_pixmap  # noqa: E402
from ssalmeok.ui.theme.skinart import ART  # noqa: E402
from ssalmeok.view.shop import SHOP_TAB_SECTIONS, tab_items  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")


def wait_until(cond, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    APP.processEvents()
    return cond()


def rgb(pm, x=None, y=None):
    img = pm.toImage()
    c = img.pixelColor(img.width() // 2 if x is None else x, img.height() // 2 if y is None else y)
    return c.red(), c.green(), c.blue()


class ContentUICase(WindowCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.restore)
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        p = mock.patch.object(pet_sync, "_log")
        self.log = p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def restore():
        restore_content()
        content_sync.refresh_assets()

    def shot(self, widget, name):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            widget.grab().save(os.path.join(SHOTS, name))

    def prepare_cache(self):
        """저장 폴더(self.dir)에 서버 콘텐츠를 받아 둔 캐시를 만들고, 표는 내장으로 되돌림 (새로 켠 앱처럼)"""
        cache = ContentCache(self.dir, self.cloud.client())
        cache.sync()
        restore_content()
        return cache

    def sync_window(self, win):
        """창이 만든 PetSync 를 가짜 서버로 바꿔 끼우고 한 번 확인합니다"""
        sync = pet_sync.find(win.ctl)
        self.assertIsNotNone(sync)
        self.assertTrue(wait_until(lambda: not sync.busy))
        sync.cache = PetCache(self.dir, self.cloud.client())
        sync.content_cache = ContentCache(self.dir, self.cloud.client())
        self.assertTrue(sync.check_now())
        self.assertTrue(wait_until(lambda: not sync.busy))
        APP.processEvents()
        return sync

    def shop_rows(self, win, section):
        tab = SHOP_TAB_SECTIONS.index(section)
        return {r["arg"]: r for kind, r in tab_items(win.game, tab, ART.has_art) if kind == "row"}


class StartupTest(ContentUICase):
    def farm(self):
        f = new_farm()
        f["crops"].append({"id": "구스베리", "level": 2, "stage": 3, "progress": 0.0})
        f["field"] = ["데이지", "구스베리"]
        f["skins"].append("neon")
        f["skin"] = "neon"
        f["coins"] = 5000
        return f

    def test_cache_applied_before_farm_is_read(self):
        self.cloud.put_content("crop", "gooseberry", crop_data(levels=((50, 0), (60, 100), (70, 200))), crop_files())
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files((200, 0, 0)))
        self.prepare_cache()
        self.assertNotIn("구스베리", C.CROP_BY_NAME)
        self.write_save(123, {}, self.farm())
        seen = []
        real_load = store.load

        def load(*a, **kw):
            seen.append(("구스베리" in C.CROP_BY_NAME, "neon" in C.SKIN_BY_ID))
            return real_load(*a, **kw)

        with mock.patch("ssalmeok.ui.controller.load", load):
            win = self.make_window()
        self.assertEqual(seen, [(True, True)])
        self.assertIn("구스베리", [st["id"] for st in win.game.crops()])
        self.assertIn("구스베리", win.strip.card_ids())
        self.assertEqual(win.ctl.look_ids()[0], "neon")
        win.show()
        APP.processEvents()
        self.assertEqual(rgb(win.backdrop.bg_pixmap()), (200, 0, 0))
        self.shot(win, "startup_server_skin_and_crop.png")

    def test_unknown_kept_in_save_without_cache(self):
        self.write_save(123, {}, self.farm())
        win = self.make_window()
        win.show()
        APP.processEvents()
        self.assertNotIn("구스베리", [st["id"] for st in win.game.crops()])
        self.assertNotIn("구스베리", win.strip.card_ids())
        self.assertEqual(win.ctl.look_ids()[0], "neon")                 # 고른 것은 그대로, 모양만 기본
        self.assertIsNone(win.backdrop.bg_pixmap())
        self.assertEqual(style.skin_colors("neon"), style.skin_colors("green"))
        win.ctl.debug_add(presses=1000)                                 # 자라기·저장 (표에 없는 작물은 그대로)
        win.ctl.save_now()
        farm = self.read_save()["farm"]
        self.assertIn({"id": "구스베리", "level": 2, "stage": 3, "progress": 0.0}, farm["crops"])
        self.assertEqual((farm["skins"], farm["skin"]), (["green", "neon"], "neon"))
        self.shot(win, "startup_without_cache.png")


class LiveApplyTest(ContentUICase):
    def test_server_skin_crop_font_and_price(self):
        f = new_farm()
        f["coins"] = 10 ** 6
        self.write_save(0, {}, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        got = []
        win.ctl.changed.connect(got.append)
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files((220, 20, 20)))
        self.cloud.put_content("crop", "gooseberry", crop_data(), crop_files((10, 10, 230)))
        self.cloud.put_content("font", "srvfont", font_data(), {"font": font_bytes()})
        blue = C.bundled_item("skin", "blue")
        self.cloud.put_content("skin", "blue", dict(blue["data"], price=4321))
        sync = self.sync_window(win)
        self.assertIn(frozenset({"all"}), got)
        self.assertEqual(sync.content_result["failed"], {})
        # 스킨: 배경 그림이 있는 스킨으로 배경 구역에, 사서 고르면 배경에 그림
        self.assertTrue(ART.has_art("neon"))
        self.assertIn("neon", self.shop_rows(win, "background"))
        win.ctl.buy("skin", "neon")
        self.assertIn("neon", win.game.farm["skins"])
        win.ctl.set_skin("neon")
        APP.processEvents()
        self.assertEqual(rgb(win.backdrop.bg_pixmap()), (220, 20, 20))
        # 작물: 상점 새 작물에 그림과 가격
        rows = self.shop_rows(win, "crop_new")
        self.assertEqual(rows["구스베리"]["price"], 100)
        self.assertEqual(rgb(crop_pixmap("구스베리", 3, 32)), (10, 10, 230))
        # 글꼴: 등록되어 살 수 있음
        self.assertTrue(C.FONT_BY_ID["srvfont"]["ok"])
        self.assertEqual(style.FAMILY["srvfont"], "Do Hyeon")
        self.assertEqual(self.shop_rows(win, "font")["srvfont"]["price"], 10)
        # 바뀐 가격
        self.assertEqual(self.shop_rows(win, "color")["blue"]["price"], 4321)
        win.open_shop()
        shop = win.shop_win
        shop.select_tab(0)
        APP.processEvents()
        bar = shop.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())                                     # 서버 작물은 내장 작물 뒤
        APP.processEvents()
        self.shot(shop, "shop_server_crop.png")
        shop.select_tab(SHOP_TAB_SECTIONS.index("font"))
        APP.processEvents()
        self.shot(shop, "shop_server_font.png")
        shop.select_tab(SHOP_TAB_SECTIONS.index("color"))
        APP.processEvents()
        self.shot(shop, "shop_price_change.png")
        # 작물을 사면 카드에 그림
        self.assertTrue(win.game.buy("crop", "구스베리"))
        win.ctl.emit({"crops", "money"})
        APP.processEvents()
        self.assertIn("구스베리", win.strip.card_ids())
        self.shot(win, "live_server_skin_and_crop.png")
        # 쓰고 있는 스킨의 그림이 서버에서 바뀌면 다시 받아 바로 반영
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files((20, 200, 20)), rev=2)
        self.sync_window(win)
        self.assertEqual(rgb(win.backdrop.bg_pixmap()), (20, 200, 20))
        # 숨겨도 가진 사람은 그대로 씀, 상점에는 산 것으로만
        self.cloud.content[("skin", "neon")].update(status="hidden", rev=3)
        self.sync_window(win)
        self.assertTrue(C.SKIN_BY_ID["neon"]["hidden"])
        self.assertEqual(win.ctl.look_ids()[0], "neon")
        self.assertEqual(self.shop_rows(win, "background")["neon"]["act"], "equip")
        # 표에서 아예 빠지면(받은 캐시를 잃음 흉내) 오류 없이 기본 모양, 기록은 그대로
        content_sync.apply_items([], win.ctl)
        APP.processEvents()
        self.assertIsNone(win.backdrop.bg_pixmap())
        self.assertEqual(win.game.farm["skin"], "neon")
        self.assertNotIn("구스베리", win.strip.card_ids())
        self.assertIn("구스베리", [st["id"] for st in win.game.farm["crops"]])
        self.shot(win, "content_removed_fallback.png")

    def test_preview_of_hidden_item_is_dropped(self):
        win = self.make_window()
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files())
        self.sync_window(win)
        win.ctl.preview("skin", "neon")
        self.assertEqual(win.ctl.pv["skin"], "neon")
        self.cloud.content[("skin", "neon")].update(status="hidden", rev=2)
        self.sync_window(win)
        self.assertIsNone(win.ctl.pv["skin"])

    def test_levels_shrink_fits_crop_level(self):
        f = new_farm()
        f["crops"].append(dict(new_crop("쌀"), level=15))               # 쌀 Lv.15
        self.write_save(0, {}, f)
        win = self.make_window()
        rice = C.bundled_item("crop", "rice")
        with open(rice["files"]["seed"], "rb") as s, open(rice["files"]["growing"], "rb") as g, \
                open(rice["files"]["harvest"], "rb") as h:
            files = {"seed": s.read(), "growing": g.read(), "harvest": h.read()}
        self.cloud.put_content("crop", "rice", dict(rice["data"], levels=[[20, 0], [25, 10]]), files)
        self.sync_window(win)
        self.assertEqual(win.game.crop_state("쌀")["level"], 2)
        self.assertTrue(win.ctl.unsaved)
