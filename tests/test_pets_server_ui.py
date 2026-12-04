"""서버 펫 - 화면 쪽 테스트 (offscreen): 그림 파일 고르기(받아 둔 서버 그림이 먼저, 없으면 resources),
목록이 바뀌면 그림 캐시가 스스로 비워지는지, PetSync(켤 때 캐시를 네트워크 없이 바로 반영 -> 서버 확인 -> 30분마다,
실패는 조용히), 펫 관리 창(서버 저장할 곳, 가짜 서버)에서 새 펫 저장·수정·숨기기, 디버그 창은 그대로 resources/animals.
진짜 서버와 진짜 저장 폴더는 건드리지 않습니다."""
import os
import shutil
import tempfile
import time
from unittest import mock

from test_window import APP, WindowCase  # noqa: E402  (offscreen, 임시 APPDATA 를 먼저 정함)

from PySide6.QtCore import QMimeData, QObject, QPointF, Qt, QUrl, Signal  # noqa: E402
from PySide6.QtGui import QDropEvent  # noqa: E402

from net_fake import closed_url  # noqa: E402
from test_pets_server_store import FakeAuth, FakePetServer, make_gif  # noqa: E402

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.net import pets as P  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.net.pet_store import ServerPetStore  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui import pet_sync  # noqa: E402
from ssalmeok.ui.main import animals as ui_animals  # noqa: E402
from ssalmeok.ui.main_window import MainWindow  # noqa: E402
from ssalmeok.ui.theme import consts  # noqa: E402
from ssalmeok.ui.windows.pets import PetManagerWindow, open_pet_manager  # noqa: E402

KEY = "sb_publishable_test"
SHIBA = resource_path(os.path.join("animals", "g_shiba"))


def wait_until(cond, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    APP.processEvents()
    return cond()


def drop_files(widget, paths):
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(p) for p in paths])
    widget.dropEvent(QDropEvent(QPointF(5, 5), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier))
    APP.processEvents()


class FakeCtl(QObject):
    changed = Signal(object)

    def __init__(self):
        super().__init__()
        self.got = []
        self.changed.connect(self.got.append)


def restore_animals():
    animals.apply_server([])
    animals.reload()


class PetServerCase(WindowCase):
    """임시 저장 폴더 + 가짜 펫 서버 (pets 표, 버킷)"""

    def setUp(self):
        super().setUp()
        self.addCleanup(restore_animals)
        self.fake = FakePetServer()
        self.addCleanup(self.fake.close)
        self.tmp = tempfile.mkdtemp(prefix="ssalmeok_petui_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.save_dir = os.path.join(self.tmp, "save")
        for p in (mock.patch.object(pet_sync, "PET_SYNC_FIRST_MS", 10 ** 9), mock.patch.object(pet_sync, "_log")):
            self.log = p.start()
            self.addCleanup(p.stop)

    def window_sync(self, win):
        """창이 만든 PetSync (없으면 새로) 를 가짜 서버 캐시로 바꿔 끼움"""
        sync = pet_sync.find(win.ctl)
        if sync is None:
            sync = pet_sync.PetSync(win.ctl, cache=P.PetCache(self.save_dir, self.client()))
        self.assertTrue(wait_until(lambda: not sync.busy))      # 켤 때 시작한 확인(닫힌 주소)이 끝나길 기다림
        sync.cache = P.PetCache(self.save_dir, self.client())
        return sync

    def client(self, url=None):
        return Client(url or self.fake.url, KEY, token=lambda force=False: "user-token", retries=0, sleep=lambda s: None,
                      timeout=2)

    def add_server_pet(self, aid, name, hidden=False, seed=0):
        """가짜 서버에 펫 하나를 바로 넣습니다 (그림 + 행)"""
        motions = {}
        for i, m in enumerate(P.MOTIONS):
            data = make_gif(frames=i + 2, seed=seed + i)
            path = f"{aid}/{aid}_{m}_32px.gif"
            self.fake.objects[path] = data
            motions[m] = {"path": path, "size": 32, "frames": i + 2, "sha": P.sha_of(data)}
        self.fake.rows[aid] = {"id": aid, "name": name, "weight": 1, "status": "hidden" if hidden else "active",
                               "fps": None, "motions": motions, "rev": 1, "updated_at": "t"}


# ---------- 그림 파일 고르기 ----------
class ImagePathTest(PetServerCase):
    def test_server_file_first_then_resources(self):
        cache = P.PetCache(self.save_dir, self.client())
        self.add_server_pet("cat", "서버 고양이")          # 내장 cat 은 시트(png)만 있음 -> 서버 GIF 가 이김
        self.add_server_pet("zz_new", "새 펫", seed=5)
        cache.sync()
        animals.apply_server(cache.animals())
        walk = ui_animals.gif_path("cat", "walk")
        self.assertTrue(walk.startswith(cache.root), walk)
        self.assertIsNone(ui_animals.sheet_path("cat"))     # 서버 펫이면 내장 시트를 쓰지 않음
        self.assertTrue(ui_animals.gif_path("zz_new", "idle").startswith(cache.root))
        self.assertEqual(ui_animals.gif_path("g_shiba", "walk"), os.path.join(SHIBA, "g_shiba_walk_32px.gif"))
        self.assertTrue(ui_animals.sheet_path("dog").endswith("dog_sheet.png"))
        animals.ANIMAL_BY_ID["zz_new"]["files"]["rest"] = os.path.join(self.tmp, "없음.gif")
        self.assertIsNone(ui_animals.gif_path("zz_new", "rest"))   # 파일이 없고 resources 에도 없음

    def test_assets_clear_when_list_changes(self):
        assets = ui_animals.AnimalAssets()
        self.assertTrue(assets.available("g_shiba"))
        self.assertFalse(assets.available("zz_new"))
        cache = P.PetCache(self.save_dir, self.client())
        self.add_server_pet("zz_new", "새 펫")
        cache.sync()
        animals.apply_server(cache.animals())
        self.assertTrue(assets.available("zz_new"))          # 비우지 않아도 목록이 바뀐 것을 알아봄
        self.assertEqual(len(assets.frames("zz_new", "idle", False)), 3)
        animals.apply_server([])
        self.assertFalse(assets.available("zz_new"))


# ---------- PetSync ----------
class PetSyncTest(PetServerCase):
    def prepared_cache(self):
        """가짜 서버로 한 번 받아 둔 캐시"""
        self.add_server_pet("zz_owl", "부엉이")
        cache = P.PetCache(self.save_dir, self.client())
        cache.sync()
        return cache

    def test_start_applies_cache_offline_before_network(self):
        self.prepared_cache()
        offline = P.PetCache(self.save_dir, self.client(closed_url()))
        ctl = FakeCtl()
        sync = pet_sync.PetSync(ctl, cache=offline)
        with mock.patch.object(offline.client, "_once", side_effect=AssertionError("네트워크 쓰면 안 됨")):
            sync.start()
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)        # 켜자마자 (서버 확인 전에)
        self.assertEqual(ctl.got, [frozenset({"animals"})])
        self.assertTrue(sync.timer.isActive())
        self.assertEqual(sync.timer.interval(), consts.PET_SYNC_EVERY_MS)
        self.assertEqual(consts.PET_SYNC_EVERY_MS, 30 * 60 * 1000)
        self.assertFalse(sync.busy)                          # 첫 서버 확인은 잠시 뒤
        sync.check_now()                                     # 오프라인: 조용히, 캐시 그대로
        self.assertTrue(wait_until(lambda: not sync.busy))
        self.assertEqual(sync.last, pet_sync.OFFLINE)
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)
        self.assertEqual(ctl.got, [frozenset({"animals"})])  # 바뀐 게 없으니 다시 알리지 않음
        sync.stop()

    def test_server_changes_applied(self):
        ctl = FakeCtl()
        sync = pet_sync.PetSync(ctl, cache=P.PetCache(self.save_dir, self.client()))
        counts = []
        sync.updated.connect(counts.append)
        sync.start()
        self.assertEqual(ctl.got, [])                        # 캐시가 비어 있으면 알릴 것 없음
        self.add_server_pet("zz_owl", "부엉이")
        self.assertTrue(sync.check_now())
        self.assertTrue(wait_until(lambda: not sync.busy))
        self.assertEqual(animals.ANIMAL_BY_ID["zz_owl"]["name"], "부엉이")
        self.assertEqual(counts, [1])
        self.assertEqual(ctl.got, [frozenset({"animals"})])
        self.assertIn("새로 받았어요", sync.last)
        # 숨기기
        self.fake.rows["zz_owl"].update(status="hidden", rev=2)
        sync.check_now()
        self.assertTrue(wait_until(lambda: not sync.busy))
        self.assertTrue(animals.ANIMAL_BY_ID["zz_owl"]["hidden"])
        self.assertNotIn("zz_owl", [a["id"] for a in animals.gacha_pool()])
        self.assertEqual(len(ctl.got), 2)
        # 그대로면 알리지 않음
        sync.check_now()
        self.assertTrue(wait_until(lambda: not sync.busy))
        self.assertEqual(sync.last, pet_sync.UP_TO_DATE)
        self.assertEqual(len(ctl.got), 2)
        sync.stop()

    def test_failure_is_silent_and_retried(self):
        ctl = FakeCtl()
        sync = pet_sync.PetSync(ctl, cache=P.PetCache(self.save_dir, self.client()))
        self.fake.fail[("GET", "/rest/v1/pets")] = (503, {"message": "paused"})
        with mock.patch("PySide6.QtWidgets.QMessageBox.warning", side_effect=AssertionError("창을 띄우면 안 됨")):
            sync.check_now()
            self.assertTrue(wait_until(lambda: not sync.busy))
        self.assertEqual(sync.last, pet_sync.FAILED)
        self.assertTrue(self.log.called)
        self.fake.fail.clear()
        self.add_server_pet("zz_owl", "부엉이")
        sync.check_now()                                      # 다음 확인에서 받음
        self.assertTrue(wait_until(lambda: not sync.busy))
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)

    def test_check_while_busy_runs_again(self):
        sync = pet_sync.PetSync(FakeCtl(), cache=P.PetCache(self.save_dir, self.client()))
        self.assertTrue(sync.check_now())
        self.assertFalse(sync.check_now())                   # 확인 중: 끝난 뒤 한 번 더
        self.assertTrue(wait_until(lambda: not sync.busy and not sync._again))
        self.assertTrue(wait_until(lambda: not sync.busy))
        self.assertEqual(len([r for r in self.fake.requests if r.path == "/rest/v1/pets"]), 2)

    def test_find_and_ensure(self):
        ctl = FakeCtl()
        self.assertIsNone(pet_sync.find(ctl))
        sync = pet_sync.PetSync(ctl, cache=P.PetCache(self.save_dir, self.client()))
        self.assertIs(pet_sync.find(ctl), sync)
        self.assertIs(pet_sync.ensure(ctl), sync)

    def test_real_window_updates_on_animals(self):
        """기본 창: 서버 펫이 들어오면 켜 둔 동물 줄에 바로 나옴 (changed({"animals"}) 만으로)"""
        win = self.make_window()
        win.game.farm["animals"]["zz_owl"] = 1
        win.game.farm["animal_on"] = ["zz_owl"]
        win.ctl.changed.emit(frozenset({"animals"}))
        self.assertNotIn("zz_owl", win.animals.sprites)       # 아직 모르는 펫: 저장 기록엔 있고 화면에는 없음
        sync = self.window_sync(win)
        self.add_server_pet("zz_owl", "부엉이")
        sync.check_now()
        self.assertTrue(wait_until(lambda: not sync.busy))
        self.assertIn("zz_owl", win.animals.sprites)


# ---------- 펫 관리 창 (서버) ----------
class ManagerWindowTest(PetServerCase):
    def setUp(self):
        super().setUp()
        self.win = self.make_window()
        self.win.show()
        self.store = ServerPetStore(self.client(), FakeAuth(), save_dir=self.save_dir)
        self.sync = self.window_sync(self.win)
        self.add_server_pet("aa_cat", "서버 고양이")
        self.add_server_pet("aa_old", "숨긴 펫", hidden=True, seed=3)
        self.src = os.path.join(self.tmp, "src")
        os.makedirs(self.src)
        self.plain = []
        for i, m in enumerate(P.MOTIONS):
            p = os.path.join(self.src, f"pic{i + 1}.gif")
            shutil.copy(os.path.join(SHIBA, f"g_shiba_{m}_32px.gif"), p)
            self.plain.append(p)

    def open(self):
        w = open_pet_manager(self.win, self.win.ctl, self.store)
        tab = w.pets
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading))
        return w, tab

    def test_list_save_edit_hide(self):
        w, tab = self.open()
        self.assertIsInstance(w, PetManagerWindow)
        self.assertIs(open_pet_manager(self.win, self.win.ctl, self.store), w)        # 다시 열면 같은 창
        self.assertTrue(wait_until(lambda: not tab.busy))
        self.assertEqual(sorted(tab.list.rows), ["aa_cat", "aa_old"])
        self.assertIn("숨김 1", tab.list.count.text())
        self.assertFalse(tab.list.add_btn.isHidden())
        self.assertTrue(tab.list.reload_btn.isVisibleTo(tab.list))
        # 새 펫
        tab.new_pet()
        ed = tab.editor
        drop_files(ed.queue, self.plain)
        k1, k2, k3 = ed.board.queue
        for m, k in zip(P.MOTIONS, (k1, k2, k3)):
            ed.move(k, m)
        ed.name_ed.setText("새 강아지")
        ed.id_ed.setText("t_dog")
        ed.weight_ed.setText("0.3")
        self.assertIn("서버 pets/t_dog/", ed.plan.text())
        self.assertTrue(ed.save())                           # 시작함 (스레드)
        self.assertFalse(ed.save_btn.isEnabled())            # 저장하는 동안 막음
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.editing() and not tab.list.loading))
        self.assertEqual(self.fake.rows["t_dog"]["name"], "새 강아지")
        self.assertIn("t_dog", tab.list.rows)
        self.assertTrue(wait_until(lambda: not self.sync.busy and "t_dog" in animals.ANIMAL_BY_ID))   # 이 컴퓨터에 바로
        # 수정: 코드값은 못 바꿈
        tab.edit_pet("t_dog")
        self.assertTrue(tab.editing())
        self.assertTrue(ed.id_ed.isReadOnly())
        self.assertIn("지금 파일", ed.slots["walk"].info.text())
        ed.id_ed.setText("t_cat")
        self.assertFalse(ed.save())
        self.assertIn("바꿀 수 없어요", ed.msg.text())
        ed.id_ed.setText("t_dog")
        ed.name_ed.setText("고친 강아지")
        self.assertTrue(ed.save())
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.editing() and not tab.list.loading))
        self.assertEqual(self.fake.rows["t_dog"]["name"], "고친 강아지")
        # 숨기기 / 다시 보이기 (지우기 없음)
        with mock.patch.object(tab, "ask", return_value=True):
            self.assertTrue(tab.hide_pet("t_dog", True))
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading))
        self.assertEqual(self.fake.rows["t_dog"]["status"], "hidden")
        self.assertTrue(tab.list.data["t_dog"]["hidden"])
        texts = [b.text() for b in tab.list.rows["t_dog"].findChildren(type(tab.list.add_btn))]
        self.assertIn("다시 보이기", texts)
        self.assertNotIn("삭제", texts)
        self.assertTrue(tab.hide_pet("t_dog", False))
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading))
        self.assertEqual(self.fake.rows["t_dog"]["status"], "active")
        self.assertEqual([r.method for r in self.fake.requests if r.method == "DELETE"], [])

    def test_errors_shown_in_editor(self):
        w, tab = self.open()
        self.fake.admin = False
        tab.new_pet()
        ed = tab.editor
        drop_files(ed.queue, self.plain)
        for m, k in zip(P.MOTIONS, list(ed.board.queue)):
            ed.move(k, m)
        ed.name_ed.setText("권한 없음")
        ed.id_ed.setText("t_no")
        ed.save()
        self.assertTrue(wait_until(lambda: not tab.busy))
        self.assertTrue(tab.editing())                         # 실패하면 편집기에 남음
        self.assertEqual(ed.msg.text(), "펫 관리 권한이 없어요.")
        self.assertTrue(ed.save_btn.isEnabled())
        ed.cancel()
        self.assertFalse(tab.editing())

    def test_offline_list_message(self):
        self.store = ServerPetStore(self.client(closed_url()), FakeAuth(), save_dir=self.save_dir)
        w, tab = self.open()
        self.assertEqual(tab.list.rows, {})
        msgs = [lbl.text() for lbl in tab.list.scroll.widget().findChildren(type(tab.list.count))]
        self.assertTrue(any("연결" in t for t in msgs), msgs)


# ---------- 디버그 창은 그대로 로컬 ----------
class DebugStillLocalTest(WindowCase):
    def test_debug_pet_tab_uses_local_store(self):
        from ssalmeok.devtools.pets import LocalPetStore
        win = MainWindow(debug=True)
        win.updates.timer.stop()
        self.addCleanup(self.close_window, win)
        win.show()
        win.open_debug()
        tab = win.debug_win.pets
        self.assertIsInstance(tab.store, LocalPetStore)
        self.assertFalse(tab.store.remote)
        self.assertGreater(len(tab.list.rows), 10)
        self.assertIn("resources/animals", tab.list.count.text())
        texts = [b.text() for b in next(iter(tab.list.rows.values())).findChildren(type(tab.list.add_btn))]
        self.assertIn("삭제", texts)


if __name__ == "__main__":
    import unittest
    unittest.main()
