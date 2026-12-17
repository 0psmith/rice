"""스킨·효과 썸네일 (이슈 #198): 디스크 캐시(ui/theme/thumbs.py), 백그라운드로 만들기와 스피너(ui/widgets/spinner.py),
바뀐 콘텐츠만 캐시에서 비우기(SkinArt.forget, content_sync.refresh_assets), 상점 배경 탭·마이페이지 도감이 기다리지 않는지."""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from test_window import APP, WindowCase  # noqa: E402  (offscreen, 임시 APPDATA 와 저장 폴더)

from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402

from ssalmeok.ui import content_sync  # noqa: E402
from ssalmeok.ui.theme import thumbs  # noqa: E402
from ssalmeok.ui.theme.consts import SHOP_TABS, SKIN_DIR  # noqa: E402
from ssalmeok.ui.theme.skinart import ART, KIND_FRAME, SkinArt  # noqa: E402
from ssalmeok.ui.windows.content import previews  # noqa: E402
from ssalmeok.ui.widgets.spinner import Spinner, ThumbSlot  # noqa: E402

from ssalmeok.core.farm import new_farm  # noqa: E402

ART_SKIN = "study"              # 배경 그림이 있는 내장 스킨 (test_cosmetic_tabs 와 같음)


def make_sheet(path, colors, fw=252, fh=100):
    """프레임마다 한 색인 시트 PNG (기본 화면 비율 1008:400 과 같은 252:100)"""
    img = QImage(fw * len(colors), fh, QImage.Format_ARGB32)
    for i, c in enumerate(colors):
        for x in range(i * fw, (i + 1) * fw):
            for y in range(fh):
                img.setPixelColor(x, y, QColor(*c))
    assert img.save(path, "PNG")
    return path


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ssalmeok_thumbs_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.sheet = make_sheet(os.path.join(self.dir, "s_normal_sheet.png"), [(255, 0, 0), (0, 0, 255)])
        self.cache = os.path.join(self.dir, "thumbs")
        self.src = [(self.sheet, KIND_FRAME["normal"])]

    def test_first_frame_and_disk_cache(self):
        img = thumbs.render(self.src, 80, 32, self.cache)
        self.assertEqual((img.width(), img.height()), (80, 32))
        self.assertEqual(img.pixelColor(40, 16).red(), 255)                 # 첫 프레임(빨강)
        files = os.listdir(self.cache)
        self.assertEqual(len(files), 1)
        with mock.patch.object(thumbs, "_first_frame", side_effect=AssertionError("시트를 다시 읽음")):
            again = thumbs.render(self.src, 80, 32, self.cache)               # 두 번째는 디스크 캐시
        self.assertEqual(again.pixelColor(40, 16).red(), 255)

    def test_changed_source_makes_new_thumb(self):
        thumbs.render(self.src, 80, 32, self.cache)
        time.sleep(0.01)
        make_sheet(self.sheet, [(0, 255, 0)])
        img = thumbs.render(self.src, 80, 32, self.cache)
        self.assertEqual(img.pixelColor(40, 16).green(), 255)
        self.assertEqual(len(os.listdir(self.cache)), 2)

    def test_missing_or_bad_sources(self):
        self.assertIsNone(thumbs.render([(os.path.join(self.dir, "없음.png"), (216, 216))], 10, 10, self.cache))
        bad = os.path.join(self.dir, "bad.png")
        with open(bad, "wb") as f:
            f.write(b"not a png")
        self.assertIsNone(thumbs.render([(bad, (216, 216))], 10, 10, self.cache))
        img = thumbs.render([(bad, (216, 216))] + self.src, 80, 32, self.cache)  # 읽히는 다음 시트
        self.assertEqual(img.pixelColor(1, 1).red(), 255)
        self.assertIsNone(thumbs.render(self.src, 0, 10, self.cache))

    def test_no_cache_dir_and_unwritable(self):
        self.assertIsNotNone(thumbs.render(self.src, 20, 8, None))
        blocker = os.path.join(self.dir, "file")
        open(blocker, "w").close()
        self.assertIsNotNone(thumbs.render(self.src, 20, 8, os.path.join(blocker, "thumbs")))   # 못 써도 그림은 줌

    def test_thumb_frame_picks_nth_frame(self):
        sheet = make_sheet(os.path.join(self.dir, "t_normal_sheet.png"), [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
        src = [(sheet, KIND_FRAME["normal"])]
        for frame, want in ((1, "red"), (2, "green"), (3, "blue")):
            img = thumbs.render(src, 80, 32, self.cache, frame)
            self.assertEqual(getattr(img.pixelColor(40, 16), want)(), 255, frame)

    def test_grid_sheet_order(self):
        """여러 줄 시트(이슈 #265): 썸네일·관리 창 미리보기·화면 프레임이 모두 왼쪽 위부터 줄 순서로"""
        colors = [(10, 0, 0), (60, 0, 0), (110, 0, 0), (160, 0, 0), (210, 0, 0), (250, 0, 0)]
        img = QImage(216 * 3, 216 * 2, QImage.Format_ARGB32)
        p = QPainter(img)
        for i, c in enumerate(colors):
            p.fillRect((i % 3) * 216, (i // 3) * 216, 216, 216, QColor(*c))
        p.end()
        sheet = os.path.join(self.dir, "g_mini_sheet.png")
        self.assertTrue(img.save(sheet, "PNG"))
        want = [c[0] for c in colors]
        self.assertEqual([thumbs.render([(sheet, KIND_FRAME["mini"])], 40, 40, None, n + 1).pixelColor(20, 20).red()
                          for n in range(6)], want)
        self.assertEqual([previews.first_frame(sheet, "mini", n + 1).pixelColor(5, 5).red() for n in range(6)], want)
        with mock.patch("ssalmeok.ui.theme.skinart.sheet_path", return_value=sheet):
            frames = SkinArt().frames("g", "mini", 216, 216)
        self.assertEqual([f.toImage().pixelColor(5, 5).red() for f in frames], want)

    def test_thumb_frame_clamped_to_last(self):
        sheet = make_sheet(os.path.join(self.dir, "t_normal_sheet.png"), [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
        img = thumbs.render([(sheet, KIND_FRAME["normal"])], 80, 32, self.cache, 99)
        self.assertEqual(img.pixelColor(40, 16).blue(), 255)                   # 시트보다 크면 마지막 프레임
        self.assertEqual(thumbs.render([(sheet, KIND_FRAME["normal"])], 80, 32, self.cache, 0).pixelColor(40, 16).red(), 255)

    def test_disk_name_includes_frame(self):
        a = thumbs.disk_name(self.sheet, KIND_FRAME["normal"], 80, 32, 1)
        self.assertNotEqual(a, thumbs.disk_name(self.sheet, KIND_FRAME["normal"], 80, 32, 2))
        self.assertEqual(a, thumbs.disk_name(self.sheet, KIND_FRAME["normal"], 80, 32))        # 기본은 첫 프레임
        thumbs.render(self.src, 80, 32, self.cache, 1)
        thumbs.render(self.src, 80, 32, self.cache, 2)
        self.assertEqual(len(os.listdir(self.cache)), 2)                       # 프레임마다 따로 캐시

    def test_prune(self):
        os.makedirs(self.cache)
        for i in range(5):
            p = os.path.join(self.cache, f"{i}.png")
            open(p, "w").close()
            os.utime(p, (1000 + i, 1000 + i))
        self.assertEqual(thumbs.prune(self.cache, keep=3), 2)
        self.assertEqual(sorted(os.listdir(self.cache)), ["2.png", "3.png", "4.png"])     # 오래된 것부터 지움


class AsyncTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ssalmeok_thumbs_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.sheet = make_sheet(os.path.join(self.dir, "s_normal_sheet.png"), [(255, 0, 0)])
        self.art = SkinArt()
        self.paths = {"a": self.sheet, "b": self.sheet}
        p1 = mock.patch("ssalmeok.ui.theme.skinart.sheet_path",
                        lambda sid, kind, folder=SKIN_DIR: self.paths.get(sid) if kind == "normal" else None)
        p2 = mock.patch("ssalmeok.ui.theme.skinart.thumb_dir", lambda: os.path.join(self.dir, "thumbs"))
        for p in (p1, p2):
            p.start()
            self.addCleanup(p.stop)

    def test_loading_then_callback_and_cache(self):
        got = []
        self.assertIs(self.art.thumb_async("a", 40, 16, got.append), thumbs.LOADING)
        self.assertIs(self.art.thumb_async("a", 40, 16, got.append), thumbs.LOADING)     # 같은 일은 한 번만
        self.assertEqual(len(self.art.loader.waiting), 1)
        self.assertTrue(self.art.wait_thumbs())
        self.assertEqual(len(got), 2)
        self.assertEqual((got[0].width(), got[0].height()), (40, 16))
        self.assertIs(self.art.thumb_async("a", 40, 16, got.append), got[0])            # 이제 캐시에서 바로
        self.assertIsNone(self.art.thumb_async("없음", 40, 16, got.append))              # 그림 없는 스킨은 바로 None
        self.assertFalse(self.art.loader.timer.isActive())                               # 기다리는 것이 없으면 타이머 멈춤

    def test_result_after_clear_not_cached(self):
        got = []
        self.art.thumb_async("a", 40, 16, got.append)
        self.art.clear()                                                                 # 그새 그림이 바뀜
        self.art.wait_thumbs()
        self.assertEqual(len(got), 1)                                                    # 기다리던 쪽은 받음
        self.assertNotIn(("a", 40, 16, 1), self.art.thumbs)                             # 캐시에는 넣지 않음

    def test_thumb_key_follows_content_frame(self):
        self.assertEqual(self.art.thumb_key("a", 40, 16, frame=6), ("a", 40, 16, 6))
        self.assertNotEqual(self.art.thumb_key("a", 40, 16, frame=1), self.art.thumb_key("a", 40, 16, frame=6))
        with mock.patch("ssalmeok.core.content.thumb_frame_of", lambda kind, i: 3 if i == "a" else 1):
            self.assertEqual(self.art.thumb_frame("a"), 3)
            self.art.thumb("a", 40, 16)
            self.art.thumb("b", 40, 16)
        self.assertIn(("a", 40, 16, 3), self.art.thumbs)                       # 프레임이 열쇠에 들어 있음
        self.assertIn(("b", 40, 16, 1), self.art.thumbs)

    def test_forget_only_changed(self):
        for sid in ("a", "b"):
            self.art.thumb(sid, 40, 16)
            self.art.count(sid, "normal")
            self.art.frames(sid, "normal", 50, 20)
        fx = os.path.join("effects", "weather")
        self.art.thumbs[(fx, "a", 10, 10, ("mini", "normal"), 1)] = None               # 같은 id 의 효과
        self.art.forget([("skin", "a"), ("font", "x")])
        self.assertNotIn(("a", 40, 16, 1), self.art.thumbs)
        self.assertIn(("b", 40, 16, 1), self.art.thumbs)
        self.assertIn((fx, "a", 10, 10, ("mini", "normal"), 1), self.art.thumbs)       # 효과는 그대로
        self.assertEqual({k[1] for k in self.art.scaled}, {"b"})
        self.assertEqual({k[1] for k in self.art.counts}, {"b"})
        self.assertEqual(self.art.bytes, sum(self.art.sizes.values()))
        self.art.forget([("effect", "a")])
        self.assertNotIn((fx, "a", 10, 10, ("mini", "normal"), 1), self.art.thumbs)

    def test_refresh_assets_selective(self):
        with mock.patch.object(ART, "forget") as forget, mock.patch.object(ART, "clear") as clear_all:
            content_sync.refresh_assets([("skin", "a")])
            forget.assert_called_once_with([("skin", "a")])
            clear_all.assert_not_called()
            content_sync.refresh_assets()                                                # 파일을 다시 받음: 모두
            clear_all.assert_called_once()


class ContentFrameTest(unittest.TestCase):
    """서버 효과의 thumb_frame 이 도감·상점 썸네일(ART.mini_thumb)에 그대로 쓰이는지 (이슈 #209)"""

    def setUp(self):
        from content_files import restore_content
        self.addCleanup(restore_content)
        self.dir = tempfile.mkdtemp(prefix="ssalmeok_thumbs_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        colors = [(i * 30, 0, 0) for i in range(1, 9)]                       # 프레임 i 의 빨강 = 30 * i
        mini = make_sheet(os.path.join(self.dir, "m.png"), colors, 216, 216)
        normal = make_sheet(os.path.join(self.dir, "n.png"), colors, 252, 100)
        self.item = {"kind": "effect", "id": "praise", "status": "active", "sort": 1, "rev": 1,
                     "files": {"normal": normal, "mini": mini}}
        self.art = SkinArt()
        p = mock.patch("ssalmeok.ui.theme.skinart.thumb_dir", lambda: os.path.join(self.dir, "thumbs"))
        p.start()
        self.addCleanup(p.stop)

    def apply(self, frame):
        from content_files import effect_data
        from ssalmeok.core import content
        data = effect_data("참 잘했어요")
        if frame is not None:
            data["thumb_frame"] = frame
        content.apply_server([dict(self.item, data=data)])
        self.art.clear()
        return self.art.mini_thumb("praise", 20, "effects\\weather")

    def test_frame_used_and_clamped(self):
        self.assertEqual(self.apply(None).toImage().pixelColor(10, 10).red(), 30)       # 칸이 없으면 첫 프레임
        self.assertEqual(self.apply(6).toImage().pixelColor(10, 10).red(), 180)          # 6번째 프레임
        self.assertEqual(self.apply(50).toImage().pixelColor(10, 10).red(), 240)         # 시트(8장)보다 크면 마지막


class SlotTest(unittest.TestCase):
    def test_spinner_then_picture(self):
        slot = ThumbSlot(40, 20)
        slot.fill(thumbs.LOADING)
        slot.show()
        APP.processEvents()
        self.assertTrue(slot.loading())
        self.assertTrue(slot.spinner.timer.isActive())
        pm = ART.thumb(ART_SKIN, 38, 18)
        slot.done(pm)
        self.assertFalse(slot.loading())
        self.assertFalse(slot.pixmap().isNull())
        slot.close()

    def test_done_after_delete(self):
        slot = ThumbSlot(40, 20)
        slot.fill(thumbs.LOADING)
        slot.deleteLater()
        APP.processEvents()
        from PySide6.QtCore import QCoreApplication, QEvent
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        slot.done(None)                                                                  # 오류 없이 넘어감

    def test_spinner_stops_when_hidden(self):
        s = Spinner(16)
        s.show()
        self.assertTrue(s.timer.isActive())
        a = s.angle
        s.step()
        self.assertNotEqual(s.angle, a)
        s.hide()
        self.assertFalse(s.timer.isActive())
        s.close()


class WindowTest(WindowCase):
    def window(self, **farm_items):
        f = new_farm()
        f.update(farm_items)
        self.write_save(1000, {"auto_update": False, "walk_normal": False, "walk_mini": False}, f)
        win = self.make_window()
        win.show()
        APP.processEvents()
        return win

    def test_shop_background_tab_does_not_wait(self):
        """배경 탭: 썸네일을 기다리지 않고 스피너로 열고, 다 되면 그림으로 바뀜. 다음에 열면 바로 그림"""
        ART.clear()
        win = self.window(coins=10 ** 6)
        win.open_shop()
        win.shop_win.select_tab(SHOP_TABS.index("배경"))
        slots = win.shop_win.scroll.widget().findChildren(ThumbSlot)
        self.assertTrue(slots)
        self.assertTrue(all(s.loading() for s in slots))            # 결과는 화면 쓰레드가 꺼낼 때만 들어오므로 아직 스피너
        self.assertTrue(ART.wait_thumbs())
        self.assertFalse(any(s.loading() for s in slots))
        self.assertTrue(all(not s.pixmap().isNull() for s in slots))
        save_dir = os.path.dirname(self.path)
        self.assertTrue(os.listdir(os.path.join(save_dir, "thumbs")))                   # 저장 폴더에 디스크 캐시
        win.shop_win.select_tab(0)
        win.shop_win.select_tab(SHOP_TABS.index("배경"))
        slots = win.shop_win.scroll.widget().findChildren(ThumbSlot)
        self.assertFalse(any(s.loading() for s in slots))                                # 메모리 캐시에서 바로

    def test_dex_skin_cells(self):
        ART.clear()
        win = self.window(skins=["green", ART_SKIN])
        from ssalmeok.ui.theme.consts import COLLECTION_TABS, MYPAGE_TABS
        win.open_mypage(MYPAGE_TABS.index("도감"))
        APP.processEvents()
        dex = win.mypage_win.dex_tab
        dex.select_sub(COLLECTION_TABS.index("배경"))
        APP.processEvents()
        self.assertTrue(ART.wait_thumbs())
        slots = win.mypage_win.findChildren(ThumbSlot)
        self.assertTrue(slots)
        self.assertTrue(all(not s.loading() and not s.pixmap().isNull() for s in slots))


if __name__ == "__main__":
    unittest.main()
