"""Qt 창 연기 테스트 (화면 없이 offscreen). 기본 창을 만들고 모든 별도 창을 열어 보고 닫을 때 오류가 없는지 봅니다.
저장은 임시 폴더에, 업데이트 확인은 네트워크 없이(updater.check 를 바꿔 끼움) 합니다.
실행:  uv run python -m unittest discover tests"""
import json
import os
import tempfile
import threading
import time
import traceback
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_TMP = tempfile.TemporaryDirectory()
os.environ["APPDATA"] = _TMP.name               # store 를 처음 import 하는 곳이 여기여도 진짜 저장 폴더가 아니게
os.environ["SSALMEOK_SUPABASE_URL"] = "http://127.0.0.1:9"     # 창이 만드는 온라인 기능이 진짜 서버에 닿지 않게 (닫힌 주소)

from PySide6.QtCore import QEvent, QObject, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMenu, QWidget  # noqa: E402

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.update import updater  # noqa: E402
from ssalmeok.net import policy as net_policy  # noqa: E402
from ssalmeok.core.animals import ANIMALS  # noqa: E402
from ssalmeok.core.farm import give_animal, new_farm  # noqa: E402
from ssalmeok.ui.main_window import MainWindow  # noqa: E402
from ssalmeok.ui import gc_guard  # noqa: E402
from ssalmeok.ui.theme.skinart import ART  # noqa: E402
from test_farm import rich_farm  # noqa: E402

APP = QApplication.instance() or QApplication([])
gc_guard.install(APP)    # 앱처럼 순환 GC 는 화면 스레드에서만 (다른 스레드의 GC 가 지난 테스트의 Qt 객체를 지우면 죽음, 이슈 #120)
_patches = []

WINDOW_CLASSES = {"MainWindow", "WalkerWindow", "TipWindow"}     # 처음부터 따로 뜨게 만든 창 (QDialog·QMenu 도)
SRC_MARK = os.sep + "ssalmeok" + os.sep


class StrayWatch(QObject):
    """앱 코드가 부모 없는 위젯을 보여서 이름 없는 작은 창이 잠깐 뜬 것을 적습니다 (이슈 #202).
    예: label() 로 만든 것을 레이아웃에 붙이기 전에 setVisible(True). 테스트 코드가 일부러 따로 띄운 위젯은 셈하지 않음."""

    def __init__(self):
        super().__init__()
        self.found = []

    def eventFilter(self, o, e):
        if (e.type() == QEvent.Show and isinstance(o, QWidget) and o.isWindow() and o.parentWidget() is None
                and not isinstance(o, (QDialog, QMenu)) and type(o).__name__ not in WINDOW_CLASSES):
            src = [f for f in traceback.extract_stack() if SRC_MARK in f.filename]
            if src:
                self.found.append(f"{type(o).__name__}#{o.objectName()} {src[-1].filename}:{src[-1].lineno}")
        return False


STRAY = StrayWatch()
APP.installEventFilter(STRAY)


def setUpModule():
    """이 파일 동안은 저장 위치를 통째로 임시 폴더로 (테스트마다 또 바꿈. 혹시 남은 창이 저장해도 진짜 파일이 아니게)"""
    d = os.path.join(_TMP.name, "쌀먹")
    _patches[:] = [mock.patch.object(store, "SAVE_DIR", d), mock.patch.object(store, "SAVE_PATH", os.path.join(d, "data.json"))]
    for p in _patches:
        p.start()


def tearDownModule():
    for p in _patches:
        p.stop()


class NoSecretStore:
    """로그인 기억 저장소 대신 (운영체제 보안 저장소·키체인의 진짜 로그인을 읽지 않게): 늘 비어 있음"""

    def __init__(self, *a, **kw):
        pass

    def load(self):
        return None

    def save(self, secret):
        return False

    def delete(self):
        pass


def wait_until(cond, timeout=8.0):
    """cond() 가 참이 될 때까지 이벤트를 돌림. 정한 시간만 기다리는 QTest.qWait 는 밀린 일이 많은 러너에서 타이머를 처리하지 못하고 끝날 수 있음 (이슈 #281)"""
    end = time.monotonic() + timeout
    while not cond() and time.monotonic() < end:
        QTest.qWait(10)
    return cond()


class WindowCase(unittest.TestCase):
    """저장 위치를 임시 폴더로, 업데이트 확인은 '새 버전 없음'으로, 로그인 기억 저장소는 빈 것으로 바꾼 채로 창을 만듭니다."""
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = os.path.join(self._tmp.name, "쌀먹")
        self.path = os.path.join(self.dir, "data.json")
        for p in (mock.patch.object(store, "SAVE_DIR", self.dir), mock.patch.object(store, "SAVE_PATH", self.path),
                  mock.patch.object(updater, "check", return_value=None),
                  # 켠 지 5초 뒤 첫 확인: 테스트가 길어지면 앞 테스트 창의 타이머가 패치가 풀린 뒤 울려 진짜 확인을 함
                  mock.patch("ssalmeok.ui.windows.update.UPDATE_FIRST_MS", 10**9),
                  mock.patch("ssalmeok.ui.pet_sync.PET_SYNC_FIRST_MS", 10**9),     # 서버 펫 확인도 멈춤
                  mock.patch("ssalmeok.ui.game_log.FIRST_MS", 10**9),             # 플레이 기록의 첫 확인도 멈춤
                  mock.patch("ssalmeok.platform.secret_store.SecretStore", NoSecretStore),
                  mock.patch.object(net_policy, "CLOCK", net_policy.ServerClock()),   # 서버 시각 차이는 테스트마다 새로
                  mock.patch.object(store, "_log", create=True)):          # 저장 쪽 로그는 조용히
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.join_pet_sync)      # 창을 닫은 뒤, 임시 폴더를 지우기 전에 (addCleanup 은 거꾸로 돎)
        STRAY.found.clear()
        self.addCleanup(self.check_stray)        # 창을 닫은 뒤에

    @staticmethod
    def join_pet_sync():
        """서버 확인 스레드(ui/pet_sync.py)가 끝나기를 기다림. 관리 창의 동작이 시작한 확인이 아직 파일을 쓰는 중이면
        임시 폴더를 지울 때 '사용 중' 오류로 시험이 가끔 실패했음 (이슈 #326)"""
        for t in threading.enumerate():
            if t.name == "pet-sync":
                t.join(15)

    def check_stray(self):
        found, STRAY.found[:] = list(STRAY.found), []
        self.assertEqual(found, [], "부모 없는 위젯이 따로 창으로 떴어요: 레이아웃에 붙인 뒤에 보이세요 (이슈 #202)")

    def write_save(self, total, settings, farm):
        os.makedirs(self.dir, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"total": total, "settings": settings, "farm": farm}, f)

    def read_save(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def make_window(self):
        win = MainWindow()
        win.updates.timer.stop()
        if hasattr(win.poller, "get_key"):          # 이 컴퓨터의 진짜 키보드를 읽지 않음 (점검 중에 사람이 치면 횟수가 바뀌므로)
            win.poller.get_key = lambda vk: 0
        self.addCleanup(self.close_window, win)
        return win

    @staticmethod
    def close_window(win):
        win.poller.stop()
        win.close()
        APP.processEvents()                                         # 미뤄 둔 일(refit 등)을 창이 있을 때 끝냄
        ART.wait_thumbs()                                           # 썸네일 워커가 임시 저장 폴더(thumbs/)에 다 쓴 뒤에 지우게 (이슈 #198)
        for sig in (APP.aboutToQuit, APP.commitDataRequest):       # 지난 테스트의 창이 나중 신호에 저장하지 않게
            try:
                sig.disconnect(win.save_on_quit)
            except (RuntimeError, TypeError, AttributeError):
                pass
        win.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        APP.processEvents()


class SmokeTest(WindowCase):
    def test_open_everything(self):
        farm = rich_farm()
        farm["animals"] = {ANIMALS[0]["id"]: 3, ANIMALS[1]["id"]: 1}
        farm["animal_on"] = [ANIMALS[0]["id"]]
        farm["walk_on"] = [ANIMALS[1]["id"]]
        self.write_save(2_000_000, {"auto_update": False, "walk_normal": True}, farm)
        win = self.make_window()
        win.show()
        APP.processEvents()
        self.assertEqual(win.game.total, 2_000_000)
        self.assertEqual(win.game.farm["coins"], farm["coins"])

        win.open_shop()
        for i in range(len(win.shop_win.tab_btns)):
            win.shop_win.select_tab(i)
            APP.processEvents()
        win.ctl.preview("skin", "pink")
        sw = win.shop_win                               # 알림 줄: 이름과 남은 초, 시간이 다 되면 숨음 (이슈 #264)
        self.assertTrue(sw.banner.isVisible())
        self.assertEqual(sw.banner_lbl.text(), "미리보기 중 (15초): 벚꽃 분홍")
        win.ctl.pv_timer.start(2500)
        sw.update_banner()
        self.assertIn("(3초)", sw.banner_lbl.text())
        win.ctl.pv_timer.start(1)
        self.assertTrue(wait_until(lambda: not any(win.ctl.pv.values())))
        self.assertEqual(win.ctl.look_ids()[0], win.game.farm["skin"])
        self.assertFalse(sw.banner.isVisible() or sw.banner_tick.isActive())

        win.open_gacha()
        g = win.gacha_win
        for i in range(len(g.tab_btns)):
            g.select_tab(i)
            APP.processEvents()
        g.select_tab(0)                                 # 뽑기 탭
        g.do_pull()

        win.open_mypage()                               # 마이페이지: 내 농장 / 내동물 / 효과 / 도감 / 친구 (이슈 #157, #158, #263)
        m = win.mypage_win
        for i in range(len(m.tab_btns)):
            m.select_tab(i)
            APP.processEvents()
        m.animals_tab.select_dex_mode(1)
        m.animals_tab.select_dex_mode(0)
        for i in range(4):
            m.dex_tab.select_sub(i)
            APP.processEvents()

        win.open_settings()
        for i in range(len(win.settings_win.tab_btns)):
            win.settings_win.select_tab(i)
            APP.processEvents()

        win.open_levels()
        win.open_crop_info("데이지")
        win.open_crop_info("호두")
        win.open_notice()
        win.updates.show_window({"version": "99.0", "notes": [("99.0", "- 테스트 노트")], "url": "http://x/exe"})
        APP.processEvents()
        self.assertTrue(win.update_win.isVisible())

        win.set_mode(True)
        APP.processEvents()
        self.assertTrue(win.mini)
        win.on_press(5)
        win.ui_flush()
        win.set_mode(False)
        APP.processEvents()
        self.assertFalse(win.mini)

        win.ctl.reset()
        farm = new_farm()
        give_animal(farm, "snail")                                    # 초기화한 농장에는 기본 동물 달팽이가 있음 (이슈 #213)
        self.assertEqual(win.game.farm, farm)
        win.close()
        APP.processEvents()
        self.assertEqual(self.read_save()["total"], 0)

    def test_fresh_start(self):
        win = self.make_window()
        win.show()
        APP.processEvents()
        self.assertEqual(win.game.farm, new_farm())
        win.on_press(3)
        win.ctl.save_now()
        self.assertEqual(self.read_save()["total"], 3)


class ShotCase(WindowCase):
    """SSALMEOK_SHOTS 에 폴더를 주면 창 그림을 저장하는 창 테스트"""

    @classmethod
    def setUpClass(cls):
        if os.environ.get("SSALMEOK_SHOTS"):                         # 그림으로 볼 때만: offscreen 에는 한글 글꼴이 없어
            from PySide6.QtGui import QFontDatabase                   # 맑은 고딕을 창을 만들기 전에 직접 등록
            for font in ("malgun.ttf", "malgunbd.ttf"):
                path = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", font)
                if os.path.exists(path):
                    QFontDatabase.addApplicationFont(path)

    def shot(self, widget, name):
        shots = os.environ.get("SSALMEOK_SHOTS")
        if shots:
            from PySide6.QtTest import QTest
            QTest.qWait(500)                                          # 결과 그림이 튀어나오는 움직임(POP_MS)이 끝난 뒤
            os.makedirs(shots, exist_ok=True)
            widget.grab().save(os.path.join(shots, f"{name}.png"))


class GachaPullTest(ShotCase):
    """뽑기 탭의 1회 / 10회 버튼과 10회 결과 (이슈 #18). SSALMEOK_SHOTS 에 폴더를 주면 그림을 저장합니다 (예: .ai/gacha)."""

    class Rng:
        """random() 은 정해 둔 값을 차례로, choices() 는 첫 동물 (새 동물·중복·코인·보석이 모두 나오게)"""
        def __init__(self, values):
            self.values = list(values)

        def random(self):
            return self.values.pop(0) if self.values else 0.5

        def choices(self, seq, weights=None):
            return [seq[0]]

    def test_ten_pull(self):
        from ssalmeok.ui.theme.consts import GACHA_TABS
        farm = new_farm()
        farm["gems"] = 55
        self.write_save(0, {"auto_update": False}, farm)
        win = self.make_window()
        win.show()
        win.open_gacha()
        g = win.gacha_win
        g.select_tab(GACHA_TABS.index("뽑기"))
        APP.processEvents()
        self.assertFalse(g.pull_btn.dimmed or g.multi_btn.dimmed)
        self.shot(g, "pull_tab")
        win.game.rng = self.Rng([0.1, 0.1, 0.5, 0.5, 0.95, 0.5, 0.5, 0.5, 0.5, 0.5])
        g.do_multi_pull()
        APP.processEvents()
        self.assertIsInstance(g.result, list)
        self.assertEqual(len(g.result), 10)
        self.assertEqual(win.game.gems, 6)                            # 55 - 50 + 보석 1
        self.assertEqual(self.read_save()["farm"]["gems"], 6)          # 한 번에 저장됨
        self.assertTrue(g.multi_btn.dimmed)                              # 이제 모자라서 10회는 꺼짐
        self.assertFalse(g.pull_btn.dimmed)
        self.shot(g, "multi_result")
        before = win.game.gems
        g.do_multi_pull()                                              # 모자라면 아무것도 안 바뀜
        self.assertEqual(win.game.gems, before)
        from PySide6.QtTest import QTest
        QTest.mouseClick(g.multi_btn, Qt.LeftButton)                   # 흐린 버튼을 눌러도 아무 일 없음
        APP.processEvents()
        self.assertEqual(win.game.gems, before)
        win.game.rng = self.Rng([0.95])
        g.do_pull()                                                    # 1회 결과는 예전 모양 그대로 (보석 결과)
        APP.processEvents()
        self.assertEqual(g.result, {"kind": "gem", "amount": 1})
        self.shot(g, "gem_result")


class GachaPickupTabTest(ShotCase):
    """픽업 탭은 아직 '준비 중' 안내만 보임 (이슈 #32). SSALMEOK_SHOTS 로 그림 저장."""

    def test_pickup_tab_is_coming_soon(self):
        from ssalmeok.ui.theme.consts import GACHA_TABS
        from ssalmeok.view.gacha import PICKUP_SOON, PICKUP_TITLE
        self.assertEqual(GACHA_TABS, ["뽑기", "픽업", "이력"])          # '내 동물'은 마이페이지로 (이슈 #158)
        self.write_save(0, {"auto_update": False}, new_farm())
        win = self.make_window()
        win.show()
        win.open_gacha()
        g = win.gacha_win
        g.select_tab(GACHA_TABS.index("픽업"))
        APP.processEvents()
        texts = [lb.text() for lb in g.scroll.widget().findChildren(QLabel)]
        self.assertIn(PICKUP_TITLE, texts)
        self.assertIn(PICKUP_SOON, texts)
        self.assertEqual(PICKUP_SOON, "이벤트 픽업 뽑기는 준비 중이에요.")
        self.shot(g, "pickup_tab")
        g.select_tab(GACHA_TABS.index("뽑기"))                     # 다른 탭으로 가면 안내는 사라짐
        APP.processEvents()
        self.assertNotIn(PICKUP_SOON, [lb.text() for lb in g.scroll.widget().findChildren(QLabel)])


class GachaDexExchangeTest(ShotCase):
    """마이페이지 내동물 탭(예전 뽑기 창 '내 동물', 이슈 #158)의 중복 교환 버튼은 중복이 있든 없든 늘 보이고, 없으면 꺼짐 (이슈 #20).
    SSALMEOK_SHOTS 로 그림 저장."""

    def open_dex(self, animals):
        from ssalmeok.ui.theme.consts import MYPAGE_TABS
        farm = new_farm()
        farm["animals"] = animals
        self.write_save(0, {"auto_update": False}, farm)
        win = self.make_window()
        win.show()
        win.open_mypage(MYPAGE_TABS.index("내동물"))
        APP.processEvents()
        return win, win.mypage_win

    def test_disabled_without_dups(self):
        from ssalmeok.ui.widgets import tips
        win, g = self.open_dex({"cat": 1})
        btn = g.animals_tab.exchange_btn
        self.assertTrue(btn.isVisible())
        self.assertFalse(btn.isEnabled())
        self.assertEqual(btn.text(), "중복 일괄 교환")
        self.assertIn("중복 동물이 없어요", btn.toolTip())
        APP.sendEvent(btn, QEvent(QEvent.Enter))                      # 꺼져 있어도 말풍선은 뜸
        self.assertIs(tips._current, btn)
        APP.sendEvent(btn, QEvent(QEvent.Leave))
        with mock.patch.object(g, "confirm") as ask:
            btn.click()                                                # 꺼진 버튼은 눌려도 아무 일 없음
            ask.assert_not_called()
        self.assertEqual(win.game.gems, 0)
        self.shot(g, "dex_exchange_off")

    def test_enabled_with_dups_same_place(self):
        win, g = self.open_dex({"cat": 1})
        off = g.animals_tab.exchange_btn.mapTo(g, g.animals_tab.exchange_btn.rect().topRight())
        win.game.farm["animals"]["cat"] = 3
        win.ctl.changed.emit(frozenset({"animals"}))
        APP.processEvents()
        btn = g.animals_tab.exchange_btn
        self.assertTrue(btn.isEnabled())
        self.assertTrue(btn.text().startswith("중복 일괄 교환 (+"))
        self.assertEqual(btn.toolTip(), "")
        self.assertEqual(btn.mapTo(g, btn.rect().topRight()).y(), off.y())    # 세로 자리는 같음
        self.shot(g, "dex_exchange_on")
        with mock.patch.object(g, "confirm", return_value=True) as ask:
            btn.click()
            ask.assert_called_once()
        APP.processEvents()
        self.assertEqual(win.game.gems, 4)                             # 중복 2마리 x 2
        self.assertFalse(g.animals_tab.exchange_btn.isEnabled())       # 바꾸고 나면 다시 꺼짐
        self.assertTrue(g.animals_tab.exchange_btn.isVisible())


class SaveSafetyTest(WindowCase):
    def test_broken_save_is_kept_and_announced(self):
        """C1: 깨진 파일로 켜면 안내 말풍선이 한 번 뜨고, 5초 뒤 자동 저장이 돌아도 깨진 파일은 남아 있음"""
        os.makedirs(self.dir, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write('{"total": 123456, "farm": {"coins": 7')
        win = self.make_window()
        self.assertEqual(win.game.farm, new_farm())
        self.assertTrue(win.load_note)
        with mock.patch("ssalmeok.ui.main_window.show_note") as note:
            win.show_load_note()
            win.show_load_note()
        note.assert_called_once()                           # 한 번만
        self.assertIn("새로 시작", note.call_args[0][1])
        self.assertEqual(win.load_note, "")
        win.ctl.autosave()
        kept = [n for n in os.listdir(self.dir) if n.startswith("data.json.broken-")]
        self.assertEqual(len(kept), 1)
        with open(os.path.join(self.dir, kept[0]), encoding="utf-8") as f:
            self.assertIn("123456", f.read())

    def test_settings_null_starts(self):
        """C7: settings 가 null 이어도 창이 만들어짐"""
        self.write_save(5, None, new_farm())
        win = self.make_window()
        self.assertEqual(win.game.total, 5)
        self.assertIsInstance(win.settings, dict)

    def test_failed_save_stays_unsaved(self):
        """C8: 저장에 실패하면 '안 저장됨'이 남아 자동 저장이 다시 시도함"""
        win = self.make_window()
        win.on_press(3)
        with mock.patch("ssalmeok.ui.controller.save", return_value=False) as fake:
            self.assertFalse(win.ctl.save_now())
            self.assertTrue(win.ctl.unsaved)
            win.ctl.autosave()
            self.assertEqual(fake.call_count, 2)
        self.assertTrue(win.ctl.save_now())
        self.assertFalse(win.ctl.unsaved)

    def test_save_on_quit(self):
        """C15: 프로그램이 끝날 때(aboutToQuit) 저장하지 않은 기록을 저장. 이미 저장했으면 다시 쓰지 않음"""
        win = self.make_window()
        win.ctl.save_now()
        win.on_press(7)
        APP.aboutToQuit.emit()
        self.assertEqual(self.read_save()["total"], 7)
        with mock.patch("ssalmeok.ui.controller.save", return_value=True) as fake:
            APP.aboutToQuit.emit()
            fake.assert_not_called()

    def test_commit_data_request_connected(self):
        """C15: 로그오프 때 오는 commitDataRequest 에도 저장이 연결됨"""
        win = self.make_window()
        self.assertGreaterEqual(APP.receivers("2commitDataRequest(QSessionManager&)"), 1)
        self.assertGreaterEqual(APP.receivers("2aboutToQuit()"), 1)


if __name__ == "__main__":
    unittest.main()
