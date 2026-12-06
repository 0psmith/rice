"""펫 걷기 미리보기 테스트 (이슈 #34): 콘텐츠 관리 창 펫 탭의 단추로 펫 하나를 기본 화면 동물 줄에 걸어 봅니다.
- view/pet_preview.py: 줄에 세울 동물, 단추 글자·켜짐
- Controller.preview_pet: 저장·농장과 상관없음, 모르는 펫은 끔, 같은 펫이면 다시 알리지 않음
- 창(offscreen, 가짜 서버): 켜면 동물 줄에 정확히 1마리가 더해지고 농장·저장은 그대로, 다른 펫을 고르면 바뀜,
  새 펫·탭 떠남·창 닫기·권한 빠짐이면 꺼짐, 디버그 창의 펫 탭도 같은 단추
SSALMEOK_SHOTS=<폴더> 로 돌리면 창 그림을 그 폴더에 저장합니다 (예: .ai/pet_preview)."""
import copy
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from content_files import restore_content  # noqa: F401
from test_content_admin import ContentAdminCase, restore_animals, wait_until
from test_pets_server_store import make_gif
from test_window import APP

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.core.petfiles import MOTIONS, sha_of  # noqa: E402
from ssalmeok.view import content_admin as A  # noqa: E402
from ssalmeok.view import pet_preview as PP  # noqa: E402


class ViewTest(unittest.TestCase):
    def test_strip_ids(self):
        self.assertEqual(PP.strip_ids(["fox"], True, None), ["fox"])
        self.assertEqual(PP.strip_ids(["fox"], True, "cat"), ["fox", "cat"])
        self.assertEqual(PP.strip_ids(["fox", "cat"], True, "cat"), ["fox", "cat"])      # 겹치면 한 마리
        self.assertEqual(PP.strip_ids(["fox"], False, "cat"), ["cat"])                   # 줄을 꺼도 미리보기는 보임
        self.assertEqual(PP.strip_ids(["fox"], False, None), [])

    def test_button(self):
        self.assertEqual(PP.button_text(None, "cat"), PP.ON_TEXT)
        self.assertEqual(PP.button_text("cat", "cat"), PP.OFF_TEXT)
        self.assertEqual(PP.button_text("cat", "dog"), PP.ON_TEXT)
        self.assertEqual(PP.button_state(None, {"cat"})[0], False)
        self.assertEqual(PP.button_state("zzz", {"cat"}), (False, PP.MISSING_TIP))
        self.assertEqual(PP.button_state("cat", {"cat"}), (True, PP.SAVED_TIP))


class PreviewTest(ContentAdminCase):
    """서버 목록에 이 컴퓨터 동물 목록에 이미 있는 내장 펫(cat, dog)과 아직 모르는 펫(aa_cat)을 올려 둡니다."""

    def setUp(self):
        super().setUp()
        self.addCleanup(restore_animals)
        self.put_pet("aa_cat", "서버 고양이")
        self.put_pet("cat", "서버 고양이", seed=5)
        self.put_pet("dog", "서버 강아지", seed=9)

    def put_pet(self, aid, name, seed=0):
        """가짜 서버에 펫 하나를 바로 넣습니다 (그림 + 행)"""
        motions = {}
        for i, m in enumerate(MOTIONS):
            data = make_gif(frames=i + 2, seed=seed + i)
            path = f"{aid}/{aid}_{m}_32px.gif"
            self.cloud.pet_objects[path] = data
            motions[m] = {"path": path, "size": 32, "frames": i + 2, "sha": sha_of(data)}
        self.cloud.pet_rows[aid] = {"id": aid, "name": name, "weight": 1, "status": "active",
                                    "fps": None, "motions": motions, "rev": 1, "updated_at": "t"}

    def open_pets(self):
        win, cw = self.open_content("admin")
        cw.select_tab(A.WINDOW_TABS.index(A.PET_TAB))
        tab = cw.pets
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading))
        return win, cw, tab

    def strip_ids(self, win):
        return sorted(win.animals.sprites)

    def open_preview(self):
        win, cw, tab = self.open_pets()
        self.assertIn("cat", tab.list.rows)
        self.assertIsNotNone(tab.selected)                           # 목록을 받으면 첫 펫이 골라져 있음
        return win, cw, tab

    def test_toggle_adds_one_without_touching_farm(self):
        win, cw, tab = self.open_preview()
        ctl = win.ctl
        farm, total, unsaved = copy.deepcopy(ctl.game.farm), ctl.game.total, ctl.unsaved
        saves = []
        ctl.save_now = lambda *a, **k: saves.append(1)               # 저장하면 안 됨
        self.assertEqual(self.strip_ids(win), [])
        tab.select("cat")
        self.assertEqual(self.strip_ids(win), [])                    # 고르기만 해서는 안 켜짐
        btn = tab.list.preview_btn
        self.assertTrue(btn.isEnabled())
        self.assertEqual(btn.text(), PP.ON_TEXT)
        btn.click()
        self.assertEqual(ctl.pet_pv, "cat")
        self.assertEqual(self.strip_ids(win), ["cat"])               # 가진 동물과 상관없이 정확히 1마리
        self.assertEqual(btn.text(), PP.OFF_TEXT)
        self.assertEqual(ctl.game.farm, farm)                        # 농장·총 입력·저장 그대로
        self.assertEqual((ctl.game.total, ctl.unsaved, saves), (total, unsaved, []))
        self.assertEqual(ctl.game.farm["animal_on"], [])
        win.animals.grab()                                           # '미리보기' 표시를 그려도 문제없음
        btn.click()                                                  # 끄기
        self.assertIsNone(ctl.pet_pv)
        self.assertEqual(self.strip_ids(win), [])
        self.assertEqual(btn.text(), PP.ON_TEXT)
        self.assertEqual(ctl.game.farm, farm)

    def test_switch_pet_while_on(self):
        win, cw, tab = self.open_preview()
        tab.select("cat")
        tab.list.preview_btn.click()
        self.assertEqual(self.strip_ids(win), ["cat"])
        tab.select("dog")                                            # 다른 펫을 고르면 그 펫으로 (1마리 유지)
        self.assertEqual(win.ctl.pet_pv, "dog")
        self.assertEqual(self.strip_ids(win), ["dog"])
        self.assertEqual(tab.list.preview_btn.text(), PP.OFF_TEXT)
        row = tab.list.rows["dog"]
        self.assertEqual(row.property("sel"), "true")
        self.assertEqual(tab.list.rows["cat"].property("sel"), "false")
        tab.edit_pet("cat")                                          # 편집기를 열어도 고치는 펫을 따라감
        self.assertTrue(tab.editing())
        self.assertEqual(self.strip_ids(win), ["cat"])
        self.assertTrue(tab.editor.preview_btn.isVisibleTo(tab.editor))
        self.assertEqual(tab.editor.preview_btn.text(), PP.OFF_TEXT)
        tab.editor.preview_btn.click()                               # 편집기에서도 끌 수 있음
        self.assertEqual(self.strip_ids(win), [])

    def test_added_to_owned_animals(self):
        win, cw, tab = self.open_preview()
        ctl = win.ctl
        ctl.game.farm["animals"]["fox"] = 1
        ctl.toggle_animal(False, "fox")
        self.assertEqual(self.strip_ids(win), ["fox"])
        tab.select("cat")
        tab.list.preview_btn.click()
        self.assertEqual(self.strip_ids(win), ["cat", "fox"])        # 내 동물에 더해짐
        tab.select("dog")
        self.assertEqual(self.strip_ids(win), ["dog", "fox"])        # 미리보기만 바뀜
        ctl.set_switch("show_strip", False)                          # 동물 줄을 꺼도 미리보기는 보임
        self.assertEqual(self.strip_ids(win), ["dog"])
        ctl.set_switch("show_strip", True)
        tab.list.preview_btn.click()
        self.assertEqual(self.strip_ids(win), ["fox"])
        self.assertEqual(ctl.game.farm["animal_on"], ["fox"])

    def test_turns_off(self):
        win, cw, tab = self.open_preview()
        ctl = win.ctl

        def on():
            tab.select("cat")
            if ctl.pet_pv is None:
                tab.list.preview_btn.click()
            self.assertEqual(self.strip_ids(win), ["cat"])

        on()                                                         # 새 펫을 만들러 가면 고른 펫이 없어져 꺼짐
        tab.new_pet()
        self.assertIsNone(ctl.pet_pv)
        self.assertEqual(self.strip_ids(win), [])
        self.assertFalse(tab.editor.preview_btn.isVisibleTo(tab.editor))
        tab.editor.cancel()
        on()                                                         # 다른 탭으로
        cw.select_tab(0)
        self.assertIsNone(ctl.pet_pv)
        self.assertEqual(self.strip_ids(win), [])
        cw.select_tab(A.WINDOW_TABS.index(A.PET_TAB))
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading))
        on()                                                         # 창을 닫으면
        cw.close()
        self.assertIsNone(ctl.pet_pv)
        self.assertEqual(self.strip_ids(win), [])
        win.open_content_admin()
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading))
        self.assertEqual(tab.list.preview_btn.text(), PP.ON_TEXT)
        on()                                                         # 권한이 빠지면
        self.svc.profile["role"] = "user"
        self.svc.changed()
        APP.processEvents()
        self.assertIsNone(ctl.pet_pv)
        self.assertEqual(self.strip_ids(win), [])

    def test_logout_and_new_store_turn_off(self):
        win, cw, tab = self.open_preview()
        tab.select("cat")
        tab.list.preview_btn.click()
        self.assertEqual(win.ctl.pet_pv, "cat")
        tab.set_store(cw.pet_store())                                # 로그인이 바뀌어 저장할 곳을 새로 만듦
        self.assertIsNone(win.ctl.pet_pv)
        self.assertEqual(tab.list.preview_btn.text(), PP.ON_TEXT)

    def test_unknown_pet_disabled_and_ignored(self):
        win, cw, tab = self.open_preview()
        ctl = win.ctl
        self.assertTrue(ctl.preview_pet("aa_cat") is False)          # 이 컴퓨터가 모르는 펫 (서버에만 있음)
        self.assertIsNone(ctl.pet_pv)
        tab.select("aa_cat")
        self.assertNotIn("aa_cat", animals.ANIMAL_BY_ID)
        self.assertFalse(tab.list.preview_btn.isEnabled())
        tab.list.preview_btn.click()
        self.assertEqual(self.strip_ids(win), [])
        tab.select("cat")
        tab.list.preview_btn.click()
        tab.select("aa_cat")                                         # 모르는 펫을 고르면 꺼짐 (없는 걸 걷게 하지 않음)
        self.assertIsNone(ctl.pet_pv)

    def test_controller_emits_once(self):
        win, cw, tab = self.open_preview()
        ctl = win.ctl
        got = []
        ctl.changed.connect(lambda kinds: got.append(set(kinds)))
        self.assertTrue(ctl.preview_pet("cat"))
        self.assertTrue(ctl.preview_pet("cat"))                      # 같은 펫이면 다시 알리지 않음
        self.assertEqual(got, [{"pet_preview"}])
        ctl.end_pet_preview()
        ctl.end_pet_preview()
        self.assertEqual(got, [{"pet_preview"}, {"pet_preview"}])

    def test_screenshots(self):
        win, cw, tab = self.open_preview()
        win.show()
        APP.processEvents()
        tab.select("cat")
        self.shot(cw, "pet_tab_button")
        tab.list.preview_btn.click()
        strip = win.animals
        self.assertTrue(strip.active)                                 # 기본 화면이 보이는 중이라 움직임
        sp = strip.sprites["cat"]
        sp["x"] = 300.0                                               # 사진을 찍기 좋게 가운데쯤에 세움
        strip.tick()
        self.assertIsNotNone(sp["img"])                               # 그림이 정해짐 (미리보기 표시가 그려짐)
        self.shot(cw, "pet_tab_button_on")
        self.shot(win, "main_window_preview")
        tab.edit_pet("cat")
        self.shot(cw, "pet_editor_button")


if __name__ == "__main__":
    unittest.main()
