"""콘텐츠 관리 창 테스트: view/content_admin.py(목록 글자·표시, 입력 칸 <-> 정보, 저장 전 검사, 보낼 파일, 버튼을 켤지)와
관리자로 로그인한 창(offscreen, 가짜 서버 online_fake.FakeCloud): 탭마다 내장 목록, 새 스킨 저장, 크기가 틀린 그림은 저장 못 함,
내장 작물 가격 바꾸기, 작물 이름 잠금, 숨기기 / 다시 보이기, 관리자가 아니면 메뉴에 없음,
펫 탭(예전 '펫 관리' 창: 서버 펫 목록(숨긴 것 포함), 새 펫 저장·수정, 숨기기 / 다시 보이기, 권한 없음·오프라인 안내, 창 크기 그대로).
진짜 서버와 진짜 저장 폴더는 쓰지 않습니다. SSALMEOK_SHOTS=<폴더> 로 돌리면 창 그림을 그 폴더에 저장합니다
(예: .ai/content_admin)."""
import os
import tempfile
import time
import unittest
from unittest import mock

import shutil

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from content_files import FONT_FILE, make_png, restore_content
from net_fake import closed_url
from test_debug import drop, url_mime
from test_online_ui import OnlineUICase, buttons, texts
from test_pets_server_store import make_gif
from test_window import APP

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.core import content as C  # noqa: E402
from ssalmeok.core.petfiles import MOTIONS, sha_of  # noqa: E402
from ssalmeok.net.client import Client, NetError  # noqa: E402
from ssalmeok.net.content import ContentInvalidError, ContentPermissionError  # noqa: E402
from ssalmeok.net.pet_store import NO_PERMISSION, ServerPetStore  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui import content_sync, pet_sync  # noqa: E402
from ssalmeok.ui.theme.consts import CONTENT_W  # noqa: E402
from ssalmeok.net import policy as net_policy  # noqa: E402
from ssalmeok.net.admin import ADMIN_MESSAGES  # noqa: E402
from ssalmeok.view import admin as AD  # noqa: E402
from ssalmeok.view import content_admin as A  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")


def write_png(folder, name, w, h, rgb=(200, 40, 40)):
    path = os.path.join(folder, name)
    with open(path, "wb") as f:
        f.write(make_png(w, h, rgb))
    return path


# ---------------------------------------------------------------------------
# view/content_admin.py
# ---------------------------------------------------------------------------
class ViewTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(restore_content)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def test_texts(self):
        self.assertEqual(A.TAB_NAMES, ["스킨", "효과", "글꼴", "작물", "테두리"])
        self.assertEqual(A.WINDOW_TAB_NAMES, ["스킨", "효과", "글꼴", "작물", "테두리", "펫", "도전과제"])
        self.assertEqual(A.WINDOW_TABS, tuple(A.TABS) + (A.PET_TAB, A.SET_TAB))
        self.assertEqual((A.hint_text("skin"), A.hint_text(A.PET_TAB)), (A.HINT, A.PET_HINT))
        self.assertEqual((A.price_text(0), A.price_text(1500)), ("무료", "1,500코인"))
        self.assertEqual((A.josa("스킨", "을", "를"), A.josa("효과", "을", "를")), ("을", "를"))
        self.assertEqual(A.size_text(2048), "2KB")
        self.assertTrue(A.done_text(A.SAVE_DONE, "네온").startswith("'네온'을 저장했어요."))
        self.assertTrue(A.done_text(A.HIDE_DONE, "바다 파랑").startswith("'바다 파랑'을 숨겼어요."))

    def test_live_rows_are_bundled(self):
        for kind in A.TABS:
            rows = A.rows_from_live(kind)
            self.assertEqual([r["id"] for r in rows], [b["id"] for b in C.bundled(kind)])
            self.assertTrue(all(A.badges(r) == [A.BUNDLED] for r in rows))
        daisy = next(r for r in A.rows_from_live("crop") if r["id"] == "daisy")
        self.assertEqual(A.row_title(daisy), "데이지")
        self.assertIn("Lv.1 해금", A.row_desc(daisy))
        self.assertIn("무료", A.row_desc(daisy))

    def test_server_rows_merge(self):
        blue = C.bundled_item("skin", "blue")
        server = [{"kind": "skin", "id": "zeta", "data": dict(blue["data"], name="제타"), "files": {}, "status": "active",
                   "sort": 5, "rev": 1, "hidden": False, "local": {}},
                  {"kind": "skin", "id": "alpha", "data": dict(blue["data"], name="알파"), "files": {},
                   "status": "active", "sort": 1, "rev": 1, "hidden": False, "local": {}},
                  {"kind": "skin", "id": "blue", "data": dict(blue["data"], price=4321), "files": {},
                   "status": "hidden", "sort": 0, "rev": 2, "hidden": True, "local": {}},
                  {"kind": "crop", "id": "rice", "data": dict(C.bundled_item("crop", "rice")["data"], name="딴이름"),
                   "files": {}, "status": "active", "sort": 0, "rev": 1, "hidden": False, "local": {}}]
        rows = A.rows_from_server("skin", server)
        ids = [r["id"] for r in rows]
        self.assertEqual(ids[-2:], ["alpha", "zeta"])                      # 서버에만 있는 것은 뒤에 sort 순서
        b = next(r for r in rows if r["id"] == "blue")
        self.assertEqual(A.badges(b), [A.SERVER, A.HIDDEN])
        self.assertEqual(b["data"]["price"], 4321)
        self.assertEqual(A.count_text("skin", rows), f"스킨 {len(rows)}개 (서버 3 · 숨김 1)")
        rice = next(r for r in A.rows_from_server("crop", server) if r["id"] == "rice")
        self.assertEqual(rice["data"]["name"], "쌀")                       # 작물 이름은 내장 그대로

    def test_form_round_trip(self):
        for kind in A.TABS:
            for b in C.bundled(kind):
                form = A.form_from_data(kind, b["data"])
                clean, errors = C.validate(kind, A.data_from_form(kind, form), id=b["id"])
                self.assertEqual(errors, [], (kind, b["id"]))
                self.assertEqual(clean, C.validate(kind, b["data"])[0], (kind, b["id"]))
        self.assertEqual([A.parse_int(x) for x in ("1,000", " 7 ", "", "abc", "1.5")], [1000, 7, None, "abc", "1.5"])

    def test_thumb_frame_form(self):
        """썸네일 프레임 칸 (이슈 #209): 스킨·효과에만, 새 항목은 1, 글자·정보 왔다 갔다"""
        for kind in ("skin", "effect"):
            self.assertEqual(A.new_data(kind)["thumb_frame"], 1)
            form = A.form_from_data(kind, dict(A.new_data(kind), thumb_frame=6))
            self.assertEqual(form["thumb_frame"], 6)
            self.assertEqual(A.data_from_form(kind, form)["thumb_frame"], 6)
            self.assertEqual(A.form_from_data(kind, {"name": "x"})["thumb_frame"], 1)            # 칸이 없는 예전 항목
            self.assertEqual(A.form_from_data(kind, {"thumb_frame": 0})["thumb_frame"], 1)
        for kind in ("font", "crop"):
            self.assertNotIn("thumb_frame", A.new_data(kind))
            self.assertNotIn("thumb_frame", A.form_from_data(kind, A.new_data(kind)))
        row = A.make_row("effect", "x", dict(A.new_data("effect"), name="이름", thumb_frame=6), {})
        self.assertIn("썸네일 6번째 프레임", A.row_desc(row))
        row = A.make_row("effect", "x", dict(A.new_data("effect"), name="이름"), {})
        self.assertNotIn("썸네일", A.row_desc(row))                                              # 기본이면 안 보임
        bad = A.form_from_data("effect", A.new_data("effect"))
        bad["thumb_frame"] = 0
        self.assertTrue(any("썸네일 프레임" in e for e in A.check("effect", "x", bad, {}, False)[1]))

    def test_check_new_items(self):
        skins = A.rows_from_live("skin")
        form = A.form_from_data("skin", A.new_data("skin"))
        _, errors = A.check("skin", "Bad Id", form, {}, True, skins)
        self.assertIn(C.check_id("Bad Id"), errors)
        self.assertIn("이름을 적어 주세요", errors)
        form["name"] = "새 스킨"
        _, errors = A.check("skin", "blue", form, {}, True, skins)
        self.assertEqual(errors, [A.ID_TAKEN])
        clean, errors = A.check("skin", "neon", form, {}, True, skins)
        self.assertEqual(errors, [])                                       # 스킨 그림은 없어도 됨
        self.assertEqual(clean["price"], 1000)
        form["colors"]["HOT"] = "red"
        self.assertTrue(any("HOT" in e for e in A.check("skin", "neon", form, {}, True, skins)[1]))
        # 효과는 그림 두 칸이 꼭 필요
        eform = A.form_from_data("effect", dict(A.new_data("effect"), name="눈"))
        _, errors = A.check("effect", "snowy", eform, {}, True, A.rows_from_live("effect"))
        self.assertEqual(errors, ["기본 화면 그림을 넣어 주세요", "미니 화면 그림을 넣어 주세요"])
        # 작물: 다른 작물과 이름이 겹치면 안 됨
        cform = A.form_from_data("crop", dict(A.new_data("crop"), name="호두"))
        slots = {s: A.slot_state(write_png(self.tmp, f"{s}.png", 32, 32)) for s in C.SLOTS["crop"]}
        _, errors = A.check("crop", "nut2", cform, slots, True, A.rows_from_live("crop"))
        self.assertEqual(errors, ["'호두' 은 이미 다른 작물이 쓰는 이름이에요"])
        cform["name"] = "구스베리"
        cform["levels"] = [["10", "5"]]
        _, errors = A.check("crop", "gooseberry", cform, slots, True, A.rows_from_live("crop"))
        self.assertEqual(errors, ["레벨 1 의 올리는 비용은 0 이어야 해요"])

    def test_slots(self):
        good = write_png(self.tmp, "good.png", 2016, 400)
        bad = write_png(self.tmp, "bad.png", 1000, 400)
        info, err = A.check_slot("skin", "normal", good)
        self.assertIsNone(err)
        self.assertTrue(A.slot_desc("skin", "normal", info).startswith("2016×400px · 프레임 2개 · "))
        info, err = A.check_slot("skin", "normal", bad)
        self.assertIn("가로가 1008px 의 배수", err)
        st = A.slot_state("/old.png")
        self.assertEqual(A.slot_file(st), "/old.png")
        st["cleared"] = True
        self.assertIsNone(A.slot_file(st))
        st["new"] = good
        self.assertEqual(A.slot_file(st), good)
        self.assertTrue(A.can_clear("skin", "normal"))
        self.assertFalse(A.can_clear("effect", "normal"))

    def test_files_to_send(self):
        walnut = next(r for r in A.rows_from_live("crop") if r["id"] == "walnut")
        slots = {s: A.slot_state(p) for s, p in walnut["files"].items()}
        self.assertEqual(A.files_to_send("crop", walnut, slots), walnut["files"])       # 처음 올릴 때는 그림째
        server = dict(walnut, server=True)
        self.assertEqual(A.files_to_send("crop", server, slots), {})                     # 서버 것 그대로
        slots["seed"]["new"] = "/new.png"
        self.assertEqual(A.files_to_send("crop", server, slots), {"seed": "/new.png"})
        skin = A.make_row("skin", "neon", {}, {"normal": "/n.png", "mini": None}, server=True)
        sslots = {"normal": dict(A.slot_state("/n.png"), cleared=True), "mini": A.slot_state()}
        self.assertEqual(A.files_to_send("skin", skin, sslots), {"normal": None})        # 서버에서도 비움
        self.assertEqual(A.files_to_send("skin", None, sslots), {})

    def test_buttons(self):
        green = A.rows_from_live("skin")[0]
        self.assertEqual(A.hide_state("skin", green), (A.HIDE_TEXT, False, "기본 스킨은 숨길 수 없어요"))
        daisy = A.rows_from_live("crop")[0]
        self.assertFalse(A.hide_state("crop", daisy)[1])
        self.assertEqual(A.hide_state("skin", None), (A.HIDE_TEXT, False, A.HIDE_AFTER_SAVE))
        blue = A.rows_from_live("skin")[1]
        self.assertEqual(A.hide_state("skin", blue), (A.HIDE_TEXT, True, ""))
        self.assertEqual(A.hide_state("skin", dict(blue, hidden=True)), (A.SHOW_TEXT, True, ""))
        self.assertEqual(A.save_state(["x"]), (False, "고칠 곳이 있어요"))
        self.assertEqual(A.save_state([], busy=True)[0], False)
        self.assertEqual(A.save_state([]), (True, ""))
        self.assertIsNone(A.price_confirm(None, {"price": 5}))
        self.assertIsNone(A.price_confirm(blue, {"price": blue["data"]["price"]}))
        self.assertIn("1,000코인에서 2,000코인(으)로", A.price_confirm(blue, {"price": 2000}))
        self.assertIn("'바다 파랑'을 숨길까요?", A.hide_confirm(blue))

    def test_error_lines(self):
        self.assertEqual(A.error_lines(ContentInvalidError(["가", "나"])), ["가", "나"])
        self.assertEqual(A.error_lines(ContentPermissionError()), ["관리자만 고칠 수 있어요."])
        self.assertEqual(A.error_lines(NetError()), ["서버에 연결하지 못했어요. 인터넷 연결을 확인해 주세요."])
        self.assertEqual(A.error_lines(ValueError()), ["알 수 없는 문제가 생겼어요 (ValueError)"])
        self.assertEqual(A.errors_text(["a", "b", "c", "d", "e"]), "· a\n· b\n· c\n· 그 밖에 2개")

    def test_font_preview_spec(self):
        self.assertEqual(A.font_preview_spec("Galmuri11", 11, 1.0, True, 16), ("Galmuri11", "px", 22, False))
        self.assertEqual(A.font_preview_spec("Do Hyeon", "", 1.5, True, 12), ("Do Hyeon", "pt", 18, True))


# ---------------------------------------------------------------------------
# 창 (offscreen)
# ---------------------------------------------------------------------------
def wait_until(cond, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    APP.processEvents()
    return cond()


class ContentAdminCase(OnlineUICase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.restore)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        p = mock.patch.object(pet_sync, "_log")                         # 서버 펫 확인 로그는 조용히
        p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def restore():
        restore_content()
        content_sync.refresh_assets()

    def shot(self, widget, name):
        APP.processEvents()
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            widget.grab().save(os.path.join(SHOTS, f"{name}.png"))

    def shot_editor(self, cw, name, slot=None):
        """편집기 위쪽, 그리고 그림 칸까지 내린 모습 (slot 칸이 보이게)"""
        if not SHOTS:
            return
        ed = cw.editor
        ed.scroll.verticalScrollBar().setValue(0)
        self.shot(cw, name)
        box = ed.boxes.get(slot) or list(ed.boxes.values())[-1]
        ed.scroll.ensureWidgetVisible(box)
        self.shot(cw, f"{name}_files")

    def open_content(self, role="admin", live=False):
        """관리자로 로그인해 콘텐츠 관리 창을 엽니다. live 가 아니면 저장 뒤 서버 확인(pet_sync)은 가짜로"""
        if not live:
            p = mock.patch.object(pet_sync, "ensure")
            self.ensure = p.start()
            self.addCleanup(p.stop)
        self.cloud.add_user("u1", "관리왕", role=role)
        win = self.window()
        self.login_as("u1")
        win.open_content_admin()
        self.idle()
        return win, win.content_win

    def tab(self, cw, kind):
        cw.select_tab(A.TABS.index(kind))
        APP.processEvents()

    def edit(self, cw, kind, iid):
        self.tab(cw, kind)
        cw.edit_item(iid)
        APP.processEvents()
        self.assertTrue(cw.editing())
        return cw.editor


class ListTest(ContentAdminCase):
    def test_each_tab_lists_bundled(self):
        win, cw = self.open_content()
        self.assertTrue(cw.isVisible())
        self.assertEqual(cw.server, [])                                 # 서버 목록을 받음 (아직 비어 있음)
        for kind in A.TABS:
            self.tab(cw, kind)
            ids = [b["id"] for b in C.bundled(kind)]
            self.assertEqual(list(cw.row_widgets), ids)
            t = texts(cw)
            if ids:                                                     # 테두리는 내장이 없음 (서버 콘텐츠만)
                self.assertIn(A.BUNDLED, t)
            self.assertIn(A.count_text(kind, A.rows_from_live(kind)), t)
            self.assertEqual(len(buttons(cw, A.EDIT_TEXT)), len(ids))
            self.shot(cw, f"content_tab_{kind}")
        for w in cw.findChildren(type(cw.scroll)):                       # 목록이 창 너비 안에 (잘리지 않음)
            self.assertLessEqual(w.width(), cw.width())

    def test_list_failed_shows_local(self):
        self.cloud.content_fail = (500, {"message": "서버 오류 흉내"})
        win, cw = self.open_content()
        t = texts(cw)
        self.assertTrue(any(x.startswith(A.LIST_FAILED) for x in t))
        self.assertEqual(list(cw.row_widgets), [b["id"] for b in C.bundled("skin")])

    def test_menu_only_for_admin(self):
        self.cloud.add_user("u1", "쌀먹왕", role="user")
        win = self.window()
        self.login_as("u1")
        for role, shown in (("user", False), ("pet_admin", False), ("admin", True), ("owner", True)):
            self.svc.profile["role"] = role
            self.svc.changed()
            self.assertEqual("콘텐츠 관리" in [a.text() for a in win.build_menu().actions()], shown, role)
        self.svc.profile["role"] = "pet_admin"
        win.open_content_admin()
        self.assertIsNone(win.content_win)                              # 관리자가 아니면 열리지 않음
        self.svc.profile["role"] = "admin"
        next(a for a in win.build_menu().actions() if a.text() == "콘텐츠 관리").trigger()
        self.idle()
        self.assertTrue(win.content_win.isVisible())
        self.assertIn(win.content_win, win.popups())
        self.svc.profile["role"] = "user"                               # 권한이 빠지면 안내만
        self.svc.changed()
        APP.processEvents()
        self.assertIn(A.NOT_ADMIN, texts(win.content_win))
        self.assertFalse(win.content_win.new_btn.isEnabled())


class SkinTest(ContentAdminCase):
    def fill_new_skin(self, cw):
        self.tab(cw, "skin")
        cw.new_item()
        ed = cw.editor
        self.assertTrue(cw.editing())
        self.assertFalse(ed.save_btn.isEnabled())                       # 코드값·이름이 비어 있음
        ed.fields["id"].setText("neon")
        ed.fields["name"].setText("네온")
        ed.fields["price"].setText("1,500")
        ed.set_color("HOT", "#ff00aa")
        return ed

    def test_create_skin_with_sheets(self):
        win, cw = self.open_content(live=True)
        ed = self.fill_new_skin(cw)
        ed.set_file("normal", write_png(self.tmp, "n.png", 2016, 400, (220, 20, 20)))
        ed.set_file("mini", write_png(self.tmp, "m.png", 216, 216, (220, 20, 20)))
        self.assertEqual(ed.problems, [])
        self.assertTrue(ed.save_btn.isEnabled())
        self.assertIn("2016×400px · 프레임 2개", ed.boxes["normal"].info_lbl.text())
        self.shot_editor(cw, "content_editor_skin", "normal")
        self.assertTrue(ed.save())
        self.idle()
        row = self.cloud.content[("skin", "neon")]
        self.assertEqual(row["data"]["name"], "네온")
        self.assertEqual(row["data"]["price"], 1500)
        self.assertEqual(row["data"]["colors"]["HOT"], "#ff00aa")
        self.assertEqual(set(row["files"]), {"normal", "mini"})
        self.assertTrue(row["files"]["normal"]["path"].startswith("skin/neon/normal_"))     # 내용마다 새 이름
        self.assertIn(row["files"]["normal"]["path"], self.cloud.content_objects)
        self.assertFalse(cw.editing())
        self.assertIn("neon", cw.row_widgets)
        listed = next(r for r in cw.rows_of("skin") if r["id"] == "neon")
        self.assertEqual(A.badges(listed), [A.SERVER, A.PENDING])                     # 2분 뒤에 나타남 (예약)
        self.assertTrue(any(t.startswith(A.done_text(A.SAVE_DONE, "네온")) and "바뀌는 때: " in t for t in texts(cw)),
                        texts(cw))
        self.shot(cw, "content_saved_list")
        # 서버 확인을 바로 돌려도 적용 시각 전이라 아직 없음
        sync = pet_sync.find(win.ctl)
        self.assertTrue(wait_until(lambda: sync.content_result is not None and not sync.busy, 10))
        self.assertNotIn("neon", C.SKIN_BY_ID)
        self.assertIsNotNone(sync.due_at)                                              # 그 시각에 바꿀 타이머
        self.assertTrue(sync.due.isActive())
        # 적용 시각이 지나면 (서버를 다시 묻지 않고) 이 컴퓨터에도 반영 (상점에 나옴)
        later = mock.Mock()
        later.now.return_value = sync.due_at + 1
        with mock.patch.object(sync, "clock", later),                 mock.patch.object(sync.content_cache.client, "_once", side_effect=AssertionError("네트워크 쓰면 안 됨")):
            sync.apply_schedule()
        self.assertIn("neon", C.SKIN_BY_ID)
        self.assertTrue(C.SKIN_BY_ID["neon"]["server"])

    def test_editor_time_picker(self):
        """편집기의 적용 시각: 끄면 서버가 2분 뒤로, 켜면 고른 시각. 너무 가깝거나 멀면 [저장]이 꺼짐. 예약 중인 항목은 안내"""
        win, cw = self.open_content()
        ed = self.fill_new_skin(cw)
        for text in (AD.AT_HEAD, AD.AT_SWITCH, AD.AT_DEFAULT):
            self.assertIn(text, texts(cw))
        self.assertIsNone(ed.at())
        ed.picker.set_on(True)
        at = ed.at()
        self.assertTrue(time.time() + 600 <= at < time.time() + 900)
        self.assertTrue(ed.save_btn.isEnabled())
        ed.scroll.ensureWidgetVisible(ed.picker)
        self.shot(cw, "content_editor_time")
        ed.picker.set_value(time.time() + 30)                           # 너무 가까움
        self.assertIn(ADMIN_MESSAGES["policy_too_soon"], ed.problems)
        self.assertFalse(ed.save_btn.isEnabled())
        ed.picker.set_value(time.time() + 40 * 86400)                   # 너무 멂
        self.assertIn(ADMIN_MESSAGES["policy_too_late"], ed.problems)
        self.assertFalse(ed.save_btn.isEnabled())
        ed.picker.set_value(at)
        ed.picker.step(3600)                                            # [+1시간]
        self.assertTrue(ed.save_btn.isEnabled())
        self.assertTrue(ed.save())
        self.idle()
        row = self.cloud.content[("skin", "neon")]
        self.assertEqual(row["effective_at"], net_policy.iso_time(at + 3600))
        listed = next(r for r in cw.rows_of("skin") if r["id"] == "neon")
        self.assertEqual(A.badges(listed), [A.SERVER, A.PENDING])
        self.assertTrue(any(t.startswith("예약: ") for t in texts(cw)), texts(cw))
        self.shot(cw, "content_pending_list")
        ed = self.edit(cw, "skin", "neon")                              # 예약 중인 항목을 다시 열면 안내
        self.assertTrue(any("시각을 정하지 않으면 이 예약 시각을 그대로 써요" in t for t in texts(cw)), texts(cw))
        self.shot(cw, "content_editor_pending")

    def test_bad_sheet_blocks_save(self):
        win, cw = self.open_content()
        ed = self.fill_new_skin(cw)
        ed.set_file("normal", write_png(self.tmp, "bad.png", 1000, 400))
        err = ed.boxes["normal"].error_lbl.text()
        self.assertIn("가로가 1008px 의 배수", err)
        self.assertTrue(ed.boxes["normal"].error_lbl.isVisibleTo(cw))
        self.assertIn(err, ed.errors.text())
        self.assertFalse(ed.save_btn.isEnabled())
        self.shot_editor(cw, "content_editor_error", "normal")
        self.assertFalse(ed.save())
        self.idle()
        self.assertNotIn(("skin", "neon"), self.cloud.content)
        ed.clear_slot("normal")                                         # 비우면 (스킨은 그림 없어도 됨) 저장 가능
        self.assertTrue(ed.save_btn.isEnabled())
        ed.set_file("mini", write_png(self.tmp, "mini.png", 200, 216))
        self.assertIn("가로가 216px 의 배수", ed.boxes["mini"].error_lbl.text())
        self.assertFalse(ed.save_btn.isEnabled())

    def test_new_id_taken(self):
        win, cw = self.open_content()
        ed = self.fill_new_skin(cw)
        ed.fields["id"].setText("blue")
        self.assertIn(A.ID_TAKEN, ed.problems)
        self.assertFalse(ed.save_btn.isEnabled())

    def test_hide_and_show(self):
        win, cw = self.open_content()
        ed = self.edit(cw, "skin", "blue")
        self.assertTrue(ed.hide_btn.isEnabled())
        self.assertEqual(ed.hide_btn.text(), A.HIDE_TEXT)
        with mock.patch.object(cw, "confirm", return_value=False):      # 취소하면 아무것도 안 함
            self.assertFalse(ed.toggle_hidden())
        self.assertNotIn(("skin", "blue"), self.cloud.content)
        with mock.patch.object(cw, "confirm", return_value=True) as ask:
            self.assertTrue(ed.toggle_hidden())
            self.idle()
        self.assertIn("숨길까요?", ask.call_args[0][1])
        self.assertEqual(self.cloud.content[("skin", "blue")]["status"], "hidden")
        self.assertFalse(cw.editing())
        row = next(r for r in cw.rows_of("skin") if r["id"] == "blue")
        self.assertEqual(A.badges(row), [A.SERVER, A.HIDDEN, A.PENDING])               # 2분 뒤에 숨겨짐
        self.assertTrue(any(t.startswith(A.done_text(A.HIDE_DONE, "바다 파랑")) for t in texts(cw)), texts(cw))
        self.ensure.return_value.check_now.assert_called()
        self.shot(cw, "content_hidden_list")
        ed = self.edit(cw, "skin", "blue")
        self.assertEqual(ed.hide_btn.text(), A.SHOW_TEXT)
        self.assertTrue(ed.toggle_hidden())                              # 다시 보이기는 묻지 않음
        self.idle()
        self.assertEqual(self.cloud.content[("skin", "blue")]["status"], "active")

    def test_default_skin_cannot_hide(self):
        win, cw = self.open_content()
        ed = self.edit(cw, "skin", "green")
        self.assertFalse(ed.hide_btn.isEnabled())
        self.assertEqual(ed.hide_why.text(), "기본 스킨은 숨길 수 없어요")
        self.assertTrue(ed.fields["id"].isReadOnly())

    def test_permission_error_in_window(self):
        win, cw = self.open_content()
        self.cloud.users["u1"]["profile"]["role"] = "user"              # 서버에서는 권한이 빠짐
        ed = self.fill_new_skin(cw)
        self.assertTrue(ed.save())
        self.idle()
        self.assertTrue(cw.editing())                                    # 고치던 것은 그대로
        self.assertIn("관리자만 고칠 수 있어요.", ed.errors.text())
        self.assertNotIn(("skin", "neon"), self.cloud.content)


class CropTest(ContentAdminCase):
    def test_bundled_crop_price_saved(self):
        win, cw = self.open_content()
        ed = self.edit(cw, "crop", "walnut")
        self.assertTrue(ed.fields["name"].isReadOnly())                 # 작물 이름은 잠금
        self.assertIn(A.NAME_LOCKED, texts(cw))
        ed.fields["price"].setText("450")
        self.assertTrue(ed.save_btn.isEnabled())
        self.shot_editor(cw, "content_editor_crop")
        with mock.patch.object(cw, "confirm", return_value=False):
            self.assertFalse(ed.save())
        self.assertNotIn(("crop", "walnut"), self.cloud.content)
        with mock.patch.object(cw, "confirm", return_value=True) as ask:
            self.assertTrue(ed.save())
            self.idle()
        self.assertIn("47,000코인에서 450코인(으)로", ask.call_args[0][1])
        row = self.cloud.content[("crop", "walnut")]
        self.assertEqual((row["data"]["name"], row["data"]["price"]), ("호두", 450))
        self.assertEqual(set(row["files"]), {"seed", "growing", "harvest"})   # 처음 올릴 때 내장 그림째
        self.assertEqual(next(r for r in cw.rows_of("crop") if r["id"] == "walnut")["data"]["price"], 450)

    def test_new_crop_levels_and_images(self):
        win, cw = self.open_content()
        self.tab(cw, "crop")
        cw.new_item()
        ed = cw.editor
        self.assertFalse(ed.fields["name"].isReadOnly())
        ed.fields["id"].setText("gooseberry")
        ed.fields["name"].setText("호두")
        self.assertIn("'호두' 은 이미 다른 작물이 쓰는 이름이에요", ed.problems)
        ed.fields["name"].setText("구스베리")
        n = len(ed.form["levels"])
        ed.levels.add()
        self.assertEqual(len(ed.form["levels"]), n + 1)
        ed.levels.edits[-1][1].setText("abc")
        self.assertTrue(any("올리는 비용" in e for e in ed.problems))
        ed.levels.remove(n)
        self.assertEqual(len(ed.form["levels"]), n)
        self.assertTrue(ed.levels.edits[0][1].isReadOnly())
        ed.set_file("seed", write_png(self.tmp, "seed.png", 20, 30))
        self.assertIn("정사각형", ed.boxes["seed"].error_lbl.text())
        self.shot_editor(cw, "content_editor_crop_error", "seed")
        for s in C.SLOTS["crop"]:
            ed.set_file(s, write_png(self.tmp, f"{s}.png", 32, 32, (20, 20, 220)))
        self.assertEqual(ed.problems, [])
        self.assertTrue(ed.save())
        self.idle()
        row = self.cloud.content[("crop", "gooseberry")]
        self.assertEqual(row["data"]["name"], "구스베리")
        ed = self.edit(cw, "crop", "gooseberry")                         # 서버에 생긴 작물도 이름 잠금
        self.assertTrue(ed.fields["name"].isReadOnly())

    def test_starter_crop_cannot_hide(self):
        win, cw = self.open_content()
        ed = self.edit(cw, "crop", "daisy")
        self.assertFalse(ed.hide_btn.isEnabled())
        self.assertEqual(ed.hide_why.text(), "처음부터 가지고 시작하는 작물은 숨길 수 없어요")


class FontEffectTest(ContentAdminCase):
    def test_new_font_reads_family(self):
        win, cw = self.open_content()
        self.tab(cw, "font")
        cw.new_item()
        ed = cw.editor
        ed.fields["id"].setText("dohyeon2")
        ed.fields["name"].setText("도현 둘")
        self.assertIn("글꼴 파일을 넣어 주세요", ed.problems)
        ed.set_file("font", FONT_FILE)
        self.assertEqual(ed.fields["family"].text(), "Do Hyeon")
        self.assertTrue(ed.fields["family"].isReadOnly())
        self.assertEqual(ed.problems, [])
        ed.fields["scale"].setValue(1.2)
        self.assertIn("Do Hyeon", ed.sample.styleSheet())
        self.shot_editor(cw, "content_editor_font")
        bad = write_png(self.tmp, "notfont.png", 16, 16)
        ed.set_file("font", bad)
        self.assertIn("TTF 또는 OTF", ed.boxes["font"].error_lbl.text())
        ed.set_file("font", FONT_FILE)
        self.assertTrue(ed.save())
        self.idle()
        row = self.cloud.content[("font", "dohyeon2")]
        self.assertEqual((row["data"]["family"], row["data"]["scale"]), ("Do Hyeon", 1.2))
        self.assertTrue(row["files"]["font"]["path"].startswith("font/dohyeon2/font_"))
        self.assertTrue(row["files"]["font"]["path"].endswith(".ttf"))
        self.assertIn(row["files"]["font"]["path"], self.cloud.content_objects)

    def test_effect_needs_both_sheets(self):
        win, cw = self.open_content()
        self.tab(cw, "effect")
        cw.new_item()
        ed = cw.editor
        ed.fields["id"].setText("snow2")
        ed.fields["name"].setText("눈 둘")
        ed.fields["fps"].setValue(12)
        ed.set_file("normal", write_png(self.tmp, "n.png", 1008, 400, (240, 240, 255)))
        self.assertEqual(ed.problems, ["미니 화면 그림을 넣어 주세요"])
        self.assertFalse(ed.boxes["normal"].clear_btn.isVisible())        # 꼭 필요한 칸은 비우기 없음
        self.shot_editor(cw, "content_editor_effect", "normal")
        drop(ed.boxes["mini"], url_mime([write_png(self.tmp, "m.png", 432, 216, (240, 240, 255))]))   # 끌어다 놓기
        self.assertEqual(os.path.basename(ed.slots["mini"]["new"]), "m.png")
        self.assertIn("프레임 2개", ed.boxes["mini"].info_lbl.text())
        self.assertTrue(ed.save())
        self.idle()
        self.assertEqual(self.cloud.content[("effect", "snow2")]["data"]["fps"], 12)

    def test_effect_thumb_frame_field(self):
        win, cw = self.open_content()
        self.tab(cw, "effect")
        cw.new_item()
        ed = cw.editor
        self.assertEqual(ed.fields["thumb_frame"].value(), 1)
        ed.fields["id"].setText("praise")
        ed.fields["name"].setText("참 잘했어요")
        ed.set_file("normal", write_png(self.tmp, "n6.png", 1008 * 8, 400, (240, 240, 255)))
        ed.set_file("mini", write_png(self.tmp, "m6.png", 216 * 8, 216, (240, 240, 255)))
        ed.fields["thumb_frame"].setValue(6)                                  # 칸을 고치면 그 프레임으로 검사·저장
        self.assertEqual(ed.clean["thumb_frame"], 6)
        self.assertEqual(ed.problems, [])
        self.assertTrue(ed.save())
        self.idle()
        self.assertEqual(self.cloud.content[("effect", "praise")]["data"]["thumb_frame"], 6)


# ---------------------------------------------------------------------------
# 펫 탭 (예전 '펫 관리' 창: ui/windows/pets 의 PetTab 을 서버 저장할 곳으로)
# ---------------------------------------------------------------------------
SHIBA = resource_path(os.path.join("animals", "g_shiba"))


def restore_animals():
    animals.apply_server([])
    animals.reload()


class PetTabTest(ContentAdminCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(restore_animals)
        self.put_pet("aa_cat", "서버 고양이")
        self.put_pet("aa_old", "숨긴 펫", hidden=True, seed=3)
        self.plain = []                                                 # 이름에 모션 낱말이 없는 GIF 셋
        for i, m in enumerate(MOTIONS):
            p = os.path.join(self.tmp, f"pic{i + 1}.gif")
            shutil.copy(os.path.join(SHIBA, f"g_shiba_{m}_32px.gif"), p)
            self.plain.append(p)

    def put_pet(self, aid, name, hidden=False, seed=0):
        """가짜 서버에 펫 하나를 바로 넣습니다 (그림 + 행)"""
        motions = {}
        for i, m in enumerate(MOTIONS):
            data = make_gif(frames=i + 2, seed=seed + i)
            path = f"{aid}/{aid}_{m}_32px.gif"
            self.cloud.pet_objects[path] = data
            motions[m] = {"path": path, "size": 32, "frames": i + 2, "sha": sha_of(data)}
        self.cloud.pet_rows[aid] = {"id": aid, "name": name, "weight": 1, "status": "hidden" if hidden else "active",
                                    "fps": None, "motions": motions, "rev": 1, "updated_at": "t"}

    def open_pets(self, role="admin", live=False):
        win, cw = self.open_content(role, live)
        self.size = cw.size()                                           # 콘텐츠 탭일 때 창 크기
        cw.select_tab(A.WINDOW_TABS.index(A.PET_TAB))
        tab = cw.pets
        self.assertIsNotNone(tab)
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading))
        return win, cw, tab

    def wait_tab(self, tab):
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.editing() and not tab.list.loading, 10))

    def fill_new(self, tab, aid="t_dog", name="새 강아지"):
        tab.new_pet()
        ed = tab.editor
        drop(ed.queue, url_mime(self.plain))
        for m, k in zip(MOTIONS, list(ed.board.queue)):
            ed.move(k, m)
        ed.name_ed.setText(name)
        ed.id_ed.setText(aid)
        ed.weight_ed.setText("0.3")
        return ed

    def test_list_save_edit_hide(self):
        win, cw, tab = self.open_pets(live=True)
        self.assertEqual([b.text() for b in cw.tab_btns], A.WINDOW_TAB_NAMES)
        self.assertIs(cw.stack.currentWidget(), tab)
        self.assertEqual(cw.hint.text(), A.PET_HINT)
        self.assertIsInstance(tab.store, ServerPetStore)
        self.assertTrue(tab.store.remote and tab.store.hide_only)
        self.assertEqual(sorted(tab.list.rows), ["aa_cat", "aa_old"])   # 숨긴 펫도 목록에
        self.assertIn("숨김 1", tab.list.count.text())
        self.assertIn("다시 보이기", [b.text() for b in buttons(tab.list.rows["aa_old"], "다시 보이기")])
        self.assertEqual(cw.size(), self.size)                          # 펫 탭이 들어와도 창 크기 그대로 (잘리지 않음)
        self.assertLessEqual(tab.list.scroll.width(), CONTENT_W)
        self.shot(cw, "content_tab_pet")
        # 새 펫: 끌어다 놓기 -> 모션 칸 -> 서버에 저장
        ed = self.fill_new(tab)
        self.assertIn("서버 pets/t_dog/", ed.plan.text())
        APP.processEvents()
        self.assertEqual(cw.size(), self.size)                          # 편집기도 창 안에
        for box in ed.slots.values():
            self.assertLessEqual(box.geometry().right(), ed.width())
        self.assertLessEqual(ed.save_btn.mapTo(cw, ed.save_btn.rect().bottomRight()).y(), cw.height())
        self.shot(cw, "content_pet_editor")
        self.assertTrue(ed.save())                                      # 시작함 (스레드)
        self.assertFalse(ed.save_btn.isEnabled())                       # 저장하는 동안 막음
        self.assertTrue(cw.busy())
        cw.select_tab(0)                                                # 서버 일 중에는 탭을 바꾸지 않음
        self.assertTrue(cw.on_pet_tab())
        self.wait_tab(tab)
        row = self.cloud.pet_rows["t_dog"]
        self.assertEqual((row["name"], row["weight"]), ("새 강아지", 0.3))
        self.assertEqual(set(row["motions"]), set(MOTIONS))
        self.assertIn("t_dog/t_dog_walk_32px.gif", self.cloud.pet_objects)
        self.assertIn("t_dog", tab.list.rows)
        self.assertTrue(wait_until(lambda: "t_dog" in animals.ANIMAL_BY_ID, 10))   # 이 컴퓨터에 바로
        sync = pet_sync.find(win.ctl)
        self.assertTrue(wait_until(lambda: not sync.busy, 10))
        # 수정: 코드값은 못 바꿈
        tab.edit_pet("t_dog")
        self.assertTrue(tab.editing())
        self.assertTrue(ed.id_ed.isReadOnly())
        self.assertIn("지금 파일", ed.slots["walk"].info.text())
        self.shot(cw, "content_pet_edit")
        ed.id_ed.setText("t_cat")
        self.assertFalse(ed.save())
        self.assertIn("바꿀 수 없어요", ed.msg.text())
        ed.id_ed.setText("t_dog")
        ed.name_ed.setText("고친 강아지")
        self.assertTrue(ed.save())
        self.wait_tab(tab)
        self.assertEqual(self.cloud.pet_rows["t_dog"]["name"], "고친 강아지")
        # 숨기기 / 다시 보이기 (지우기 없음)
        with mock.patch.object(tab, "ask", return_value=True):
            self.assertTrue(tab.hide_pet("t_dog", True))
        self.wait_tab(tab)
        self.assertEqual(self.cloud.pet_rows["t_dog"]["status"], "hidden")
        self.assertTrue(tab.list.data["t_dog"]["hidden"])
        row_texts = [b.text() for b in tab.list.rows["t_dog"].findChildren(type(tab.list.add_btn))]
        self.assertIn("다시 보이기", row_texts)
        self.assertNotIn("삭제", row_texts)
        self.assertTrue(tab.hide_pet("t_dog", False))
        self.wait_tab(tab)
        self.assertEqual(self.cloud.pet_rows["t_dog"]["status"], "active")
        self.assertEqual(self.cloud.srv.find("DELETE"), [])
        self.assertTrue(wait_until(lambda: not sync.busy, 10))

    def test_output_size(self):
        """출력 크기 고르기 (이슈 #287): 새 펫은 64 가 골라져 있고, 고른 값이 서버 pets.size 로, 다시 열면 그 값"""
        win, cw, tab = self.open_pets(live=True)
        ed = self.fill_new(tab, "t_big", "큰 강아지")
        self.assertEqual(ed.size, 64)
        self.assertEqual([n for n, b in ed.size_btns.items() if b.isChecked()], [64])
        self.assertEqual([b.text() for b in ed.size_btns.values()], ["64px (기본)", "96px", "128px"])
        ed.size_btns[128].click()
        self.assertEqual([n for n, b in ed.size_btns.items() if b.isChecked()], [128])
        self.assertIn("출력 128px", ed.plan.text())
        self.assertLessEqual(ed.save_btn.mapTo(cw, ed.save_btn.rect().bottomRight()).y(), cw.height())   # 줄이 늘어도 창 안
        self.assertTrue(ed.save())
        self.wait_tab(tab)
        self.assertEqual(self.cloud.pet_rows["t_big"]["size"], 128)
        self.assertIn("출력 128px", tab.list.rows["t_big"].findChild(type(tab.list.count), "rdesc").text())
        self.assertNotIn("출력", tab.list.rows["aa_cat"].findChild(type(tab.list.count), "rdesc").text())
        self.assertTrue(wait_until(lambda: animals.pet_size("t_big") == 128, 10))    # 이 컴퓨터에도 바로
        sync = pet_sync.find(win.ctl)
        self.assertTrue(wait_until(lambda: not sync.busy, 10))
        tab.edit_pet("t_big")
        self.assertEqual([n for n, b in ed.size_btns.items() if b.isChecked()], [128])
        ed.size_btns[96].click()
        self.assertTrue(ed.save())
        self.wait_tab(tab)
        self.assertEqual(self.cloud.pet_rows["t_big"]["size"], 96)
        tab.new_pet()                                                    # 새 펫은 다시 기본
        self.assertEqual([n for n, b in ed.size_btns.items() if b.isChecked()], [64])
        tab.editor.cancel()
        self.assertTrue(wait_until(lambda: not sync.busy, 10))

    def test_server_refusal_shown_in_editor(self):
        win, cw, tab = self.open_pets()
        self.cloud.users["u1"]["profile"]["role"] = "user"              # 그새 서버에서 관리자가 아니게 됨
        ed = self.fill_new(tab, "t_no", "권한 없음")
        ed.save()
        self.assertTrue(wait_until(lambda: not tab.busy))
        self.assertTrue(tab.editing())                                  # 실패하면 편집기에 남음
        self.assertEqual(ed.msg.text(), NO_PERMISSION)
        self.assertTrue(ed.save_btn.isEnabled())
        self.assertNotIn("t_no", self.cloud.pet_rows)
        ed.cancel()
        self.assertFalse(tab.editing())

    def test_offline_list_message(self):
        win, cw, tab = self.open_pets()
        client = Client(closed_url(), "sb_publishable_test", token=lambda force=False: "acc-u1", retries=0,
                        sleep=lambda s: None, timeout=2)
        tab.set_store(ServerPetStore(client, self.svc.auth))
        tab.refresh()
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading))
        self.assertEqual(tab.list.rows, {})
        msgs = [lbl.text() for lbl in tab.list.scroll.widget().findChildren(type(tab.list.count))]
        self.assertTrue(any("연결" in t for t in msgs), msgs)

    def test_role_lost_and_back(self):
        win, cw, tab = self.open_pets()
        tab.new_pet()
        self.assertTrue(tab.editing())
        drop(tab.editor.queue, url_mime(self.plain * 3))                # 대기열이 넘치면 스크롤 (한 줄 5개, 창 너비 안)
        self.assertEqual(len(tab.editor.board.queue), 9)
        self.assertEqual(tab.editor.queue.cols, 5)
        for tile in tab.editor.queue.tiles.values():
            self.assertLessEqual(tile.mapTo(tab.editor.queue, tile.rect().topRight()).x(), tab.editor.queue.width())
        self.assertEqual(cw.size(), self.size)
        self.shot(cw, "content_pet_queue")
        self.svc.profile["role"] = "user"                               # 앱에서 권한이 빠지면 안내만 (고치던 것은 버림)
        self.svc.changed()
        APP.processEvents()
        self.assertIs(cw.stack.currentWidget(), cw.list_page)
        self.assertIn(A.NOT_ADMIN, texts(cw))
        self.assertFalse(tab.editing())
        self.svc.profile["role"] = "owner"
        self.svc.changed()
        APP.processEvents()
        self.assertIs(cw.stack.currentWidget(), tab)
        cw.close()                                                      # 다시 열면 목록을 새로 받음
        self.cloud.pet_rows.pop("aa_old")
        win.open_content_admin()
        self.assertTrue(cw.on_pet_tab())
        self.assertTrue(wait_until(lambda: not tab.busy and not tab.list.loading and "aa_old" not in tab.list.rows))
        self.assertEqual(sorted(tab.list.rows), ["aa_cat"])

    def test_other_tabs_unchanged(self):
        win, cw, tab = self.open_pets()
        self.tab(cw, "crop")
        self.assertIs(cw.stack.currentWidget(), cw.list_page)
        self.assertEqual(cw.hint.text(), A.HINT)
        self.assertEqual(list(cw.row_widgets), [b["id"] for b in C.bundled("crop")])
        self.assertEqual(cw.size(), self.size)


if __name__ == "__main__":
    unittest.main()
