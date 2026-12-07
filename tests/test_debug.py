"""디버그 모드 화면 테스트 (offscreen): 디버그가 아니면(exe, --no-debug) 메뉴·F12 가 없는지, 디버그 창의 탭과 게임 조작,
펫 편집기에 파일을 끌어다 놓고(놓기 이벤트를 흉내) 칸으로 옮긴 뒤 저장하면 목록에 나오는지, 수정·id 변경·삭제.
펫 폴더는 임시 폴더로 바꿔서 resources/animals 는 건드리지 않습니다.
실행:  uv run python -m unittest discover tests"""
import json
import os
import shutil
import tempfile
import zipfile
from unittest import mock

from test_window import APP, WindowCase  # noqa: E402  (offscreen, 임시 APPDATA 를 먼저 정함)

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDropEvent, QKeySequence  # noqa: E402

from ssalmeok.app import debug_requested  # noqa: E402
from ssalmeok.core import animals  # noqa: E402
from ssalmeok.devtools import pets  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui.main_window import MainWindow  # noqa: E402

SHIBA = resource_path(os.path.join("animals", "g_shiba"))
ITEM_MIME = "application/x-ssalmeok-pet-item"


def drop(widget, md):
    """widget 에 끌어다 놓기를 흉내 냅니다 (들어옴 -> 놓음)."""
    ev = QDropEvent(QPointF(5, 5), Qt.CopyAction | Qt.MoveAction, md, Qt.LeftButton, Qt.NoModifier)
    widget.dropEvent(ev)
    APP.processEvents()
    return ev


def url_mime(paths):
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(p) for p in paths])
    return md


def item_mime(key):
    md = QMimeData()
    md.setData(ITEM_MIME, str(key).encode())
    return md


def menu_texts(win):
    menu = win.build_menu()
    try:
        return [a.text() for a in menu.actions()]
    finally:
        menu.deleteLater()


class DebugFlagTest(WindowCase):
    def make(self, debug):
        win = MainWindow(debug=debug)
        win.updates.timer.stop()
        self.addCleanup(self.close_window, win)
        return win

    def test_argv(self):
        self.assertTrue(debug_requested(["app"], frozen=False))               # 소스 실행은 늘 디버그
        self.assertFalse(debug_requested(["app", "--no-debug"], frozen=False))
        self.assertFalse(debug_requested(["app"], frozen=True))                # exe 는 늘 아님

    def test_no_debug_without_flag(self):
        win = self.make(False)
        self.assertNotIn("디버그", menu_texts(win))
        self.assertFalse(hasattr(win, "debug_key"))                           # F12 없음
        win.open_debug()
        self.assertIsNone(win.debug_win)

    def test_debug_menu_and_f12(self):
        win = self.make(True)
        win.show()
        self.assertIn("디버그", menu_texts(win))
        self.assertEqual(win.debug_key.key(), QKeySequence(Qt.Key_F12))
        win.debug_key.activated.emit()
        APP.processEvents()
        dw = win.debug_win
        self.assertTrue(dw is not None and dw.isVisible())
        for i in range(3):
            dw.select_tab(i)
            APP.processEvents()
        self.assertIn("버전", dw.info.values)

    def test_game_actions(self):
        win = self.make(True)
        win.show()
        win.open_debug()
        dw = win.debug_win
        dw.select_tab(1)
        ctl, g = win.ctl, win.game
        ctl.debug_add(coins=1000, gems=7, presses=500)
        self.assertEqual((g.farm["coins"], g.gems, g.total, g.exp), (1000, 7, 500, 500))
        ctl.debug_grow_all()
        self.assertTrue(all(st["stage"] == 3 for st in g.farm["crops"]))
        ctl.debug_boost("crop", "b2")
        ctl.debug_boost("level", 2)
        self.assertIsNotNone(g.boost_info("crop"))
        self.assertEqual(g.boost_info("level")[0], 2)
        self.assertGreater(ctl.debug_grant_animals(), 0)
        self.assertTrue(all(g.farm["animals"].get(a["id"]) for a in animals.ANIMALS))
        self.assertIn("1,000", dw.game_tab.status.text())                   # 열린 탭이 바로 다시 그려짐
        dw.game_tab.fake_update()
        APP.processEvents()
        self.assertTrue(win.update_win.isVisible())
        self.assertFalse(win.update_win.go_btn.isEnabled())                 # 소스 실행: 받기는 안 됨
        self.assertIn("저장", dw.game_tab.save_now())


class PetEditorTest(WindowCase):
    """펫 폴더를 임시 폴더로 바꾸고 편집기로 추가·수정·삭제"""

    def setUp(self):
        super().setUp()
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        self.root = os.path.join(tmp, "animals")
        os.makedirs(self.root)
        with open(os.path.join(self.root, "animals.json"), "w", encoding="utf-8") as f:
            f.write('[\n {\n  "id": "g_shiba",\n  "name": "(근)시바",\n  "weight": 0.5\n }\n]')
        shutil.copytree(SHIBA, os.path.join(self.root, "g_shiba"))
        # 키워드 없는 이름의 GIF 세 개 + 키워드 있는 GIF 들을 담은 zip
        self.src = os.path.join(tmp, "받은 파일")
        os.makedirs(self.src)
        self.plain = []
        for i, m in enumerate(pets.MOTIONS):
            p = os.path.join(self.src, f"pic{i + 1}.gif")
            shutil.copy(os.path.join(SHIBA, f"g_shiba_{m}_32px.gif"), p)
            self.plain.append(p)
        self.zip = os.path.join(self.src, "펫.zip")
        with zipfile.ZipFile(self.zip, "w") as zf:
            for m in pets.MOTIONS:
                zf.write(os.path.join(SHIBA, f"g_shiba_{m}_32px.gif"), f"dog/anim/dog_{m}.gif")
            zf.writestr("__MACOSX/dog/._dog_walk.gif", b"junk")
            zf.writestr("dog/readme.txt", b"hi")
        p = mock.patch("ssalmeok.ui.debug.pets.animals_root", return_value=self.root)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(animals.reload)                     # 진짜 동물 목록으로 되돌림
        self.win = MainWindow(debug=True)
        self.win.updates.timer.stop()
        self.addCleanup(self.close_window, self.win)
        self.win.show()
        self.win.open_debug()
        self.dw = self.win.debug_win
        self.tab = self.dw.pets
        APP.processEvents()

    def read_json(self):
        with open(os.path.join(self.root, "animals.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_list(self):
        self.assertEqual(list(self.tab.list.rows), ["g_shiba"])
        self.assertIn("1마리", self.tab.list.count.text())

    def test_drop_move_and_save(self):
        tab = self.tab
        tab.new_pet()
        ed = tab.editor
        self.assertTrue(tab.editing())
        drop(ed.queue, url_mime(self.plain))                # 이름으로 못 정하면 모두 대기열
        self.assertEqual(len(ed.board.queue), 3)
        self.assertEqual(set(ed.queue.tiles), set(ed.board.queue))
        k1, k2, k3 = ed.board.queue
        drop(ed.slots["walk"], item_mime(k1))               # 대기열 -> 칸
        drop(ed.slots["idle"], item_mime(k2))
        drop(ed.slots["rest"], item_mime(k3))
        self.assertEqual(ed.board.slots, {"walk": k1, "idle": k2, "rest": k3})
        drop(ed.slots["idle"], item_mime(k1))               # 칸 -> 칸: 서로 바뀜
        self.assertEqual((ed.board.slots["walk"], ed.board.slots["idle"]), (k2, k1))
        drop(ed.queue, item_mime(k1))                       # 칸 -> 대기열
        self.assertEqual((ed.board.slots["idle"], ed.board.queue), (None, [k1]))
        ed.slots["walk"].clear_btn.click()                  # ✕ 로도 대기열로
        self.assertEqual(ed.board.queue, [k1, k2])
        drop(ed.slots["walk"], item_mime(k1))
        drop(ed.slots["idle"], item_mime(k2))
        self.assertEqual(ed.slots["idle"].key, k2)
        self.assertIn("새 파일", ed.slots["idle"].info.text())

        ed.name_ed.setText("새 강아지")
        ed.id_ed.setText("Bad Id")
        self.assertFalse(ed.save())                         # id 검사
        self.assertIn("영문 소문자", ed.msg.text())
        ed.id_ed.setText("t_dog")
        ed.weight_ed.setText("0.3")
        self.assertIn("t_dog_walk_32px.gif", ed.plan.text())
        self.assertTrue(ed.save())
        APP.processEvents()
        self.assertFalse(tab.editing())
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "t_dog"))),
                         ["t_dog_idle_32px.gif", "t_dog_rest_32px.gif", "t_dog_walk_32px.gif"])
        self.assertEqual(self.read_json()[-1], {"id": "t_dog", "name": "새 강아지", "weight": 0.3})
        self.assertIn("t_dog", tab.list.rows)               # 목록에 바로 나옴
        self.assertIn("t_dog", animals.ANIMAL_BY_ID)        # 게임 쪽 목록도 그 자리에서 다시 읽음
        self.assertEqual(animals.ANIMALS[-1]["name"], "새 강아지")

    def test_zip_drop_auto_places(self):
        tab = self.tab
        tab.new_pet()
        ed = tab.editor
        ev = drop(ed, url_mime([self.zip, os.path.join(self.src, "없는.txt")]))    # 편집기 어디에 놓아도 됨
        self.assertEqual(ev.dropAction(), Qt.CopyAction)                    # 바깥 파일은 복사로 받음 (원본 그대로)
        self.assertTrue(os.path.exists(self.zip))
        self.assertEqual(set(ed.board.placed()), set(pets.MOTIONS))         # dog_walk 등은 바로 그 칸에
        self.assertEqual(ed.board.queue, [])
        self.assertIn("GIF나 zip", ed.msg.text())                           # zip 이 아닌 파일은 알림
        tmpdirs = list(ed.tmpdirs)
        self.assertTrue(tmpdirs and all(os.path.isdir(d) for d in tmpdirs))
        names = [ed.items[k]["name"] for k in ed.board.placed().values()]
        self.assertTrue(all(n.startswith("펫.zip/dog/anim/") for n in names), names)
        ed.id_ed.setText("z_dog")
        ed.name_ed.setText("zip 강아지")
        self.assertTrue(ed.save())
        self.assertFalse(any(os.path.exists(d) for d in tmpdirs))           # 푼 임시 폴더는 지움
        self.assertIn("z_dog", tab.list.rows)

    def test_new_needs_all_motions(self):
        self.tab.new_pet()
        ed = self.tab.editor
        drop(ed.slots["walk"], url_mime(self.plain[:1]))   # 칸에 파일을 바로 놓으면 그 칸으로
        self.assertEqual(list(ed.board.placed()), ["walk"])
        ed.id_ed.setText("half")
        ed.name_ed.setText("반쪽")
        self.assertFalse(ed.save())
        self.assertIn("세 모션", ed.msg.text())
        self.assertFalse(os.path.exists(os.path.join(self.root, "half")))

    def test_edit_rename_and_delete(self):
        tab = self.tab
        tab.edit_pet("g_shiba")
        ed = tab.editor
        self.assertEqual((ed.name_ed.text(), ed.id_ed.text(), ed.weight_ed.text()), ("(근)시바", "g_shiba", "0.5"))
        self.assertIn("지금 파일", ed.slots["walk"].info.text())
        big = resource_path(os.path.join("animals", "jin_kosongi_santa", "jin_kosongi_santa_rest_64px.gif"))
        drop(ed.slots["rest"], url_mime([big]))             # 쉬기만 바꿈 (64px)
        ed.id_ed.setText("g_shiba2")
        ed.weight_ed.setText("")
        asked = []
        with mock.patch.object(tab, "ask", side_effect=lambda t, x, **k: asked.append(x) or False):
            self.assertFalse(ed.save())                      # 경고에서 아니요
        self.assertTrue(asked and "사라져요" in asked[0])
        self.assertTrue(os.path.isdir(os.path.join(self.root, "g_shiba")))
        with mock.patch.object(tab, "ask", return_value=True):
            self.assertTrue(ed.save())
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "g_shiba2"))),
                         ["g_shiba2_idle_32px.gif", "g_shiba2_rest_64px.gif", "g_shiba2_walk_32px.gif"])
        self.assertFalse(os.path.exists(os.path.join(self.root, "g_shiba")))
        self.assertEqual(self.read_json(), [{"id": "g_shiba2", "name": "(근)시바"}])
        self.assertEqual(list(tab.list.rows), ["g_shiba2"])

        def fake_trash(path):
            shutil.rmtree(path)
            return True

        with mock.patch.object(tab, "ask", return_value=True), \
                mock.patch("ssalmeok.ui.debug.pets.trash", side_effect=fake_trash):
            self.assertTrue(tab.delete_pet("g_shiba2"))
        self.assertEqual(self.read_json(), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "g_shiba2")))
        self.assertEqual(tab.list.rows, {})

    def test_cancel_cleans_temp(self):
        self.tab.new_pet()
        ed = self.tab.editor
        drop(ed.queue, url_mime([self.zip]))
        tmpdirs = list(ed.tmpdirs)
        ed.cancel()
        self.assertFalse(self.tab.editing())
        self.assertFalse(any(os.path.exists(d) for d in tmpdirs))

    def test_preview_button(self):
        """디버그 창의 펫 탭에도 걷기 미리보기 단추가 있고, 창을 닫으면 꺼짐 (이슈 #34)"""
        self.dw.animals_changed()                           # 임시 폴더의 animals.json 을 동물 목록에 올림
        self.assertIn("g_shiba", self.tab.list.rows)
        self.tab.select("g_shiba")
        btn = self.tab.list.preview_btn
        self.assertTrue(btn.isEnabled())
        btn.click()
        self.assertEqual(self.win.ctl.pet_pv, "g_shiba")
        self.assertEqual(list(self.win.animals.sprites), ["g_shiba"])
        self.assertEqual(self.win.ctl.game.farm["animal_on"], [])
        self.dw.close()
        self.assertIsNone(self.win.ctl.pet_pv)
        self.assertEqual(list(self.win.animals.sprites), [])
