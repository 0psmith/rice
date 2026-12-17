"""테두리 테스트 (이슈 #222): 서버 콘텐츠 종류 frame(검사·그림 크기·팔지 않음), 농장 frames(정리·해시), 우편 물건 frame(Game.grant·글자),
마이페이지 대표 테두리(view/mypage.py 규칙, net/showcase.py 통신, 창: 테두리 탭·저장·카드 글자 자리), 친구 카드의 테두리,
도감 테두리 탭, 콘텐츠 관리 창 테두리 탭. 가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다.
환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 창 그림(222-*.png)을 저장합니다 (예: .ai/shots)."""
import os
import tempfile
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPolygonF
from content_files import make_png, restore_content
from online_fake import KEY, FakeCloud
from test_content_admin import ContentAdminCase
from test_mypage import rich_farm
from test_net_account import FakeAuth
from test_online_ui import OnlineUICase, buttons, texts
from test_window import APP

from ssalmeok.core import content as C
from ssalmeok.core.farm import clean_farm_report, new_farm
from ssalmeok.core.game import Game
from ssalmeok.net.client import ApiError, Client
from ssalmeok.net.showcase import Showcase, clean_showcase
from ssalmeok.net.sync import record_hash
from ssalmeok.ui.theme import images
from ssalmeok.ui.theme.consts import COLL_IMG, COLLECTION_TABS, HERO_H, MYPAGE_TABS
from ssalmeok.ui.widgets.spinner import ThumbSlot
from ssalmeok.ui.windows.farm_card import FarmCard
from ssalmeok.view import collection as COL
from ssalmeok.view import content_admin as A
from ssalmeok.view import mail as MAIL
from ssalmeok.view import mypage as M

SHOTS = os.environ.get("SSALMEOK_SHOTS")


def frame_png(path, scale=1, title="쌀먹왕"):
    """보기 좋은 시험용 테두리 (462x240 x scale, 가운데 투명): 무지개 둘레, 왼쪽 위 띠에 왕관과 칭호"""
    w, h = C.FRAME_W * scale, C.FRAME_H * scale
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    try:
        p.scale(scale, scale)
        colors = ["#e53935", "#fb8c00", "#fdd835", "#43a047", "#1e88e5", "#8e24aa", "#e53935"]
        b = C.FRAME_BORDER
        for i in range(b // 2):                                     # 둘레: 2px 씩 무지개 줄
            p.setPen(QPen(QColor(colors[i % len(colors)]), 2))
            p.drawRect(QRectF(1 + 2 * i, 1 + 2 * i, C.FRAME_W - 2 - 4 * i, C.FRAME_H - 2 - 4 * i))
        p.setPen(QPen(QColor("#5d4037"), 2))                         # 왼쪽 위 띠: 칭호 판과 왕관
        p.setBrush(QColor("#fff3c4"))
        p.drawRoundedRect(QRectF(b + 4, 8, 150, C.FRAME_BAND - 14), 6, 6)
        p.setBrush(QColor("#ffca28"))
        crown = QPolygonF([QPointF(b + 10, 34), QPointF(b + 10, 14), QPointF(b + 18, 24), QPointF(b + 26, 10),
                           QPointF(b + 34, 24), QPointF(b + 42, 14), QPointF(b + 42, 34)])
        p.drawPolygon(crown)
        f = QFont()
        f.setPixelSize(16)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#5d4037"))
        p.drawText(QRectF(b + 48, 8, 106, C.FRAME_BAND - 14), Qt.AlignVCenter | Qt.AlignLeft, title)
    finally:
        p.end()
    img.save(path, "PNG")
    return path


def frame_item(iid, path, name="무지개", status="active", sort=0):
    return {"kind": "frame", "id": iid, "data": {"name": name}, "files": {"frame": path}, "status": status,
            "sort": sort, "rev": 1}


class FrameFiles(unittest.TestCase):
    """임시 폴더에 테두리 그림을 만들고 서버 콘텐츠 표에 넣는 도우미 (끝나면 내장 표로 되돌림)"""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.addCleanup(lambda: (restore_content(), images.clear()))

    def add_frames(self, *ids, hidden=()):
        items = []
        for i, iid in enumerate(ids):
            path = frame_png(os.path.join(self.tmp, f"{iid}.png"), title=["쌀먹왕", "금손"][i % 2])
            items.append(frame_item(iid, path, name={"rainbow": "무지개", "gold": "금빛"}.get(iid, iid),
                                    status="hidden" if iid in hidden else "active", sort=i))
        C.apply_server(items)
        images.clear()


# ---------- core/content.py ----------
class ContentTest(FrameFiles):
    def test_kind(self):
        self.assertIn("frame", C.KINDS)
        self.assertEqual(C.KIND_NAMES["frame"], "테두리")
        self.assertEqual(C.SLOTS["frame"], ("frame", "thumb"))
        self.assertEqual(C.REQUIRED["frame"], ("frame",))           # 도감 그림은 없어도 됨 (이슈 #266)
        self.assertEqual(C.bundled("frame"), [])                    # 내장 테두리는 없음

    def test_validate_name_only(self):
        data, errors = C.validate("frame", {"name": "무지개", "price": 500, "colors": {}})
        self.assertEqual((data, errors), ({"name": "무지개"}, []))  # 값·다른 칸은 버림 (팔지 않음)
        self.assertTrue(C.validate("frame", {"name": ""})[1])

    def test_file_size_rule(self):
        def info(w, h, fmt="png"):
            return {"format": fmt, "w": w, "h": h, "bytes": 100}
        for w, h in ((462, 240), (924, 480), (1848, 960)):
            self.assertIsNone(C.check_file("frame", "frame", info(w, h)), (w, h))
        for w, h in ((2310, 1200), (462, 241), (924, 240), (100, 52), (0, 0)):
            self.assertIn("462x240", C.check_file("frame", "frame", info(w, h)) or "", (w, h))
        self.assertIn("PNG", C.check_file("frame", "frame", info(462, 240, "gif")))
        path = frame_png(os.path.join(self.tmp, "f.png"), scale=2)
        self.assertIsNone(C.check_file("frame", "frame", C.file_info(path)))

    def test_thumb_size_rule(self):
        def check(w, h, fmt="png"):
            return C.check_file("frame", "thumb", {"format": fmt, "w": w, "h": h, "bytes": 100})
        for n in (64, 128):
            self.assertIsNone(check(n, n), n)
        for w, h in ((64, 128), (48, 48), (96, 96), (256, 256), (462, 240), (0, 0)):
            self.assertIn("64x64 또는 128x128px", check(w, h) or "", (w, h))
        self.assertIn("PNG", check(64, 64, "gif"))

    def test_thumb_picture(self):
        """도감 그림이 있으면 64px 로, 없거나 파일이 사라졌으면 테두리 그림을 줄여서 (이슈 #266)"""
        self.add_frames("rainbow")
        self.assertEqual(images.frame_thumb("rainbow", 48).width(), 48)
        thumb = os.path.join(self.tmp, "thumb.png")
        with open(thumb, "wb") as f:
            f.write(make_png(128, 128, (10, 200, 30)))
        it = frame_item("rainbow", os.path.join(self.tmp, "rainbow.png"))
        it["files"]["thumb"] = thumb
        C.apply_server([it])
        images.clear()
        pm = images.frame_thumb("rainbow", 48)
        self.assertEqual((pm.width(), pm.height()), (64, 64))
        self.assertEqual(pm.toImage().pixelColor(32, 32).getRgb()[:3], (10, 200, 30))
        self.assertEqual(images.frame_pixmap("rainbow", 92, 48, keep=True).width(), 92)     # 대표선택·카드는 테두리 그림
        os.remove(thumb)
        images.clear()
        self.assertEqual(images.frame_thumb("rainbow", 48).width(), 48)
        self.assertIsNone(images.frame_thumb("nope", 48))

    def test_server_frame_not_sold(self):
        self.add_frames("rainbow", "gold", hidden=("gold",))
        self.assertEqual([f["id"] for f in C.FRAMES], ["rainbow", "gold"])
        self.assertFalse(C.sellable("frame", "rainbow"))
        self.assertTrue(C.file_of("frame", "rainbow", "frame").endswith("rainbow.png"))
        self.assertEqual([f["id"] for f in C.listed("frame", set())], ["rainbow"])      # 숨긴 것은 가졌을 때만
        self.assertEqual([f["id"] for f in C.listed("frame", {"gold"})], ["rainbow", "gold"])
        bad = frame_item("nofile", "")
        bad["files"] = {}
        C.apply_server([bad])
        self.assertNotIn("nofile", C.FRAME_BY_ID)                   # 그림이 없는 테두리는 받지 않음


# ---------- 농장 기록 ----------
class FarmTest(unittest.TestCase):
    def test_new_and_clean(self):
        self.assertEqual(new_farm()["frames"], [])
        f, problems = clean_farm_report(dict(new_farm(), frames=["rainbow", "rainbow", "zz_unknown", "BAD ID", 3]))
        self.assertEqual(f["frames"], ["rainbow", "zz_unknown"])   # 모르는 id 도 남김, 겹침·이상한 모양은 뺌
        self.assertEqual(problems, ["frames[4]"])
        old = new_farm()
        del old["frames"]
        f, problems = clean_farm_report(old)                        # 예전 기록: 없으면 빈 목록
        self.assertEqual((f["frames"], problems), ([], []))
        f, problems = clean_farm_report(dict(new_farm(), frames="rainbow"))
        self.assertEqual(f["frames"], [])
        self.assertIn("frames", problems)

    def test_record_hash(self):
        f = new_farm()
        old = dict(f)
        del old["frames"]
        self.assertEqual(record_hash(0, f), record_hash(0, old))   # 빈 목록은 해시에 넣지 않음 (예전 앱 해시와 같음)
        self.assertNotEqual(record_hash(0, dict(f, frames=["rainbow"])), record_hash(0, f))


# ---------- 우편 물건 ----------
class MailTest(FrameFiles):
    def test_grant_frame(self):
        g = Game(new_farm())
        res = g.grant([{"kind": "frame", "id": "rainbow", "n": 3}])
        self.assertEqual((res[0]["got"], res[0]["why"]), (1, None))         # 한 번뿐
        self.assertEqual(g.farm["frames"], ["rainbow"])
        res = g.grant([{"kind": "frame", "id": "rainbow", "n": 1}, {"kind": "frame", "id": "not_yet", "n": 1}])
        self.assertEqual([(r["got"], r["why"]) for r in res], [(0, "owned"), (1, None)])     # 아직 못 받은 테두리도 id 로
        self.assertEqual(g.farm["frames"], ["rainbow", "not_yet"])

    def test_texts_and_choices(self):
        self.add_frames("rainbow", "gold", hidden=("gold",))
        self.assertEqual(MAIL.KIND_NAMES["frame"], "테두리")
        self.assertIn("frame", MAIL.KIND_ORDER)
        self.assertEqual(MAIL.item_text({"kind": "frame", "id": "rainbow", "n": 1}), "테두리: 무지개")
        self.assertEqual(MAIL.item_name("frame", "nope"), "nope")
        self.assertEqual(MAIL.item_choices("frame"), [("rainbow", "무지개"), ("gold", "금빛 (숨김)")])
        self.assertFalse(MAIL.has_count("frame"))

    def test_grant_kinds(self):
        """우편으로 테두리를 받으면 꾸미기 화면도 다시 그림 (Controller.GRANT_KINDS)"""
        from ssalmeok.ui.controller import Controller
        self.assertEqual(Controller.GRANT_KINDS["frame"], "cosmetics")


# ---------- view/mypage.py, view/collection.py ----------
class ViewTest(FrameFiles):
    def test_pick_rules(self):
        self.add_frames("rainbow", "gold")
        farm = dict(rich_farm(), frames=["zz_new", "gold", "rainbow"])
        self.assertEqual(M.owned_frames(farm), ["rainbow", "gold", "zz_new"])     # 표 순서, 모르는 것은 뒤에
        self.assertEqual((M.frame_name("gold"), M.frame_name("zz_new")), ("금빛", "zz_new"))
        pick = M.toggle_frame(M.empty_pick(), "gold")
        self.assertEqual(pick["frame"], "gold")
        self.assertIsNone(M.toggle_frame(pick, "gold")["frame"])
        self.assertEqual(M.toggle_frame(pick, "rainbow")["frame"], "rainbow")
        self.assertEqual(M.toggle_animal(pick, "cat")[0]["frame"], "gold")         # 다른 칸을 눌러도 테두리 그대로
        self.assertIsNone(M.fit_pick({"frame": "silver"}, farm)["frame"])         # 가지지 않은 테두리는 뺌
        self.assertEqual(M.fit_pick({"frame": "gold"}, farm)["frame"], "gold")
        self.assertFalse(M.same_pick(pick, M.empty_pick()))

    def test_friend_card_frame(self):
        data = {"level": 3, "keys_all": 1, "clicks_all": 1, "crop_count": 1, "skin_count": 1, "effect_count": 0,
                "animal_count": 1, "animals": ["cat"], "skin": "green"}
        self.assertIsNone(M.friend_card(data, "친구")["frame"])                   # 예전 서버: 칸이 없음
        self.assertEqual(M.friend_card(dict(data, frame="rainbow"), "친구")["frame"], "rainbow")
        self.assertIsNone(M.friend_card(dict(data, frame="BAD ID"), "친구")["frame"])

    def test_collection(self):
        self.add_frames("rainbow", "gold", hidden=("gold",))
        self.assertIn("테두리", COLLECTION_TABS)
        cells = COL.collection_cells("frame", dict(new_farm(), frames=["rainbow"]))
        self.assertEqual([(c["id"], c["owned"]) for c in cells], [("rainbow", True)])
        self.assertEqual(COL.count_text("frame", cells), "테두리 1 / 1")
        cells = COL.collection_cells("frame", dict(new_farm(), frames=["gold"]))
        self.assertEqual([(c["id"], c["owned"]) for c in cells], [("rainbow", False), ("gold", True)])
        self.assertIn("운영 우편", COL.cell_tip("frame", cells[0]))
        self.assertEqual(COL.badge_text("frame", cells[1]), "")

    def test_content_admin_texts(self):
        self.assertIn("테두리", A.TAB_NAMES)
        self.assertIn("462", A.slot_rule("frame", "frame"))
        self.assertIn("64 또는 128px", A.slot_rule("frame", "thumb"))
        self.assertEqual((A.slot_title("frame", "thumb"), A.can_clear("frame", "thumb")), ("도감 그림 (없어도 돼요)", True))
        self.assertFalse(A.can_clear("frame", "frame"))
        self.assertEqual(A.new_data("frame"), {"name": ""})


# ---------- net/showcase.py ----------
class NetTest(unittest.TestCase):
    def setUp(self):
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        self.cloud.add_user("u1", "쌀먹왕", save={"farm": dict(rich_farm(), frames=["rainbow", "gold"])})
        auth = FakeAuth("u1", "acc-u1")
        self.sc = Showcase(Client(self.cloud.srv.url, KEY, token=auth.access_token, sleep=lambda s: None), auth)

    def test_save_frame(self):
        self.assertTrue(self.sc.mine()["frames_ok"])
        got = self.sc.save(None, ["cat"], "rainbow", frames_ok=True)
        self.assertEqual(got["frame"], "rainbow")
        self.assertEqual(self.cloud.showcase_calls[-1], {"crop": None, "animals": ["cat"], "frame": "rainbow"})
        self.assertEqual(self.sc.mine()["frame"], "rainbow")
        self.sc.save(None, ["dog"])                                     # 테두리를 보내지 않으면(예전 앱) 그대로
        self.assertNotIn("frame", self.cloud.showcase_calls[-1])
        self.assertEqual(self.sc.mine()["frame"], "rainbow")
        self.sc.save(None, [], None, frames_ok=True)                    # 테두리 없음은 '' -> 모두 비면 정하지 않은 사람
        self.assertEqual(self.cloud.showcase_calls[-1]["frame"], "")
        self.assertNotIn("u1", self.cloud.showcases)
        with self.assertRaises(ApiError) as cm:
            self.sc.save(None, [], "silver", frames_ok=True)            # 가지지 않은 테두리
        self.assertTrue(cm.exception.matches("showcase_not_owned"))

    def test_frame_old_server(self):
        self.cloud.frame_old = True
        mine = self.sc.mine()
        self.assertFalse(mine["frames_ok"])                             # 테두리 전 서버: 화면은 테두리 고르기만 끔
        self.assertIsNone(mine["frame"])
        self.sc.save(None, ["cat"], "rainbow", frames_ok=False)         # p_frame 을 보내지 않으므로 저장됨
        self.assertNotIn("frame", self.cloud.showcase_calls[-1])

    def test_clean(self):
        self.assertEqual(clean_showcase({"crop": None, "animals": [], "frame": "BAD ID"})["frame"], None)
        self.assertEqual(clean_showcase({"animals": [], "frame": "gold"})["frame"], "gold")


# ---------- 창 ----------
class FrameWindowTest(OnlineUICase):
    def setUp(self):
        super().setUp()
        p = mock.patch("ssalmeok.ui.main.menu_panel.screen_area", return_value=None)
        p.start()
        self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.addCleanup(lambda: (restore_content(), images.clear()))

    def put_frames(self):
        """서버 테두리 둘 (창을 만든 뒤에: 창을 만들 때 받아 둔 콘텐츠 캐시로 표를 다시 채우므로)"""
        C.apply_server([frame_item("rainbow", frame_png(os.path.join(self.tmp, "rainbow.png"))),
                        frame_item("gold", frame_png(os.path.join(self.tmp, "gold.png"), title="금손"), name="금빛",
                                   sort=1)])
        images.clear()

    def login_window(self, farm):
        self.cloud.add_user("u1", "쌀먹왕")
        self.write_save(1000, {}, farm)
        win = self.window()
        self.put_frames()
        self.login_as("u1")
        self.idle()
        return win

    def wait_background(self, card):
        if SHOTS:                                                   # 배경 그림은 백그라운드로 만들어짐 (그림에만 필요)
            for _ in range(100):
                if card.background() is not None:
                    break
                APP.processEvents()
                time.sleep(0.02)

    def card(self, w):
        return w.scroll.widget().findChildren(FarmCard)[0]

    def test_pick_frame_and_card(self):
        win = self.login_window(dict(rich_farm(), frames=["rainbow", "gold"]))
        win.open_mypage()
        self.idle()
        w = win.mypage_win
        card = self.card(w)
        self.assertFalse(card.framed())                             # 고르기 전: 테두리 없는 카드 그대로
        self.assertIsNone(card.strip)
        self.assertEqual(card.height(), HERO_H)
        buttons(w, "테두리")[0].click()
        self.assertEqual(w.pick_tab, "frame")
        self.assertIn(M.FRAME_HEAD, texts(w))
        self.assertIn("무지개", texts(w))
        w.click_frame("rainbow")
        card = self.card(w)
        self.assertTrue(card.framed())                              # 고르면 바로 카드에 (저장 전 미리보기)
        APP.processEvents()
        band = card.band()
        self.assertGreaterEqual(card.title_lbl.parentWidget().y(), band)     # 제목 줄은 위쪽 띠(장식 자리) 아래
        self.assertGreaterEqual(card.title_lbl.parentWidget().x(), C.FRAME_BORDER)
        self.assertTrue(buttons(w, "저장")[0].isEnabled())
        self.wait_background(card)
        self.shot(w, "222-mypage-frame")
        buttons(w, "저장")[0].click()
        self.idle()
        self.assertEqual(self.cloud.showcases["u1"]["frame"], "rainbow")
        self.assertEqual(self.cloud.showcase_calls[-1]["frame"], "rainbow")
        self.assertFalse(buttons(w, "저장")[0].isEnabled())
        w.click_frame("rainbow")                                    # 다시 누르면 테두리 없음
        self.assertFalse(self.card(w).framed())
        self.wait_background(self.card(w))
        self.shot(w, "222-mypage-no-frame")

    def test_no_frames_and_old_server(self):
        win = self.login_window(rich_farm())
        win.open_mypage()
        self.idle()
        w = win.mypage_win
        w.select_pick_tab("frame")
        self.assertIn(M.FRAME_NONE, texts(w))
        self.shot(w, "222-mypage-frame-none")
        self.cloud.frame_old = True                                 # 테두리 전 서버: 테두리 탭이 없음
        w.close()
        w.saved = w.draft = None
        win.open_mypage()
        self.idle()
        self.assertFalse(w.frames_ok)
        self.assertFalse(buttons(w, "테두리"))
        self.assertEqual(w.pick_tab, "crop")

    def test_unknown_frame_draws_plain(self):
        """고른 테두리의 그림이 없으면(아직 못 받음) 테두리 없는 카드 그대로"""
        card = FarmCard(None, "green", "제목", "Lv.1", [], frame="not_here")
        self.assertFalse(card.framed())
        self.assertIsNone(card.strip)

    def test_friend_card_frame(self):
        crop = "데이지"
        self.cloud.add_user("u2", "친구1", save={"farm": {"crops": [{"id": crop, "level": 1}], "frames": ["gold"]}})
        self.cloud.friend_rows = [{"id": 1, "user_id": "u2", "nickname": "친구1", "status": "accepted", "direction": "friend"}]
        self.cloud.farms["u2"] = {"user_id": "u2", "nickname": "친구1", "level": 12, "total": 12345, "animal_count": 3,
                                  "animals": ["cat", "dog", "fox"], "skin": "spring", "keys_all": 2345678,
                                  "clicks_all": 4321, "crop_count": 9, "skin_count": 4, "effect_count": 2, "prestige": 0}
        self.cloud.showcases["u2"] = {"crop": None, "animals": ["fox", "cat"], "frame": "gold"}
        win = self.login_window(rich_farm())
        win.open_mypage(MYPAGE_TABS.index("친구"))
        self.idle()
        w = win.mypage_win
        buttons(w, "농장 보기")[0].click()
        self.idle()
        card = self.card(w)
        self.assertEqual(card.frame, "gold")
        self.assertTrue(card.framed())
        close = buttons(card, "닫기")
        self.assertTrue(close and card.strip.isAncestorOf(close[0]))   # [닫기]는 위쪽 띠 오른쪽 (제목 줄은 띠 아래)
        self.wait_background(card)
        self.shot(w, "222-friend-card-frame")
        self.cloud.frame_old = True                                 # 테두리 전 서버: 테두리 없이
        buttons(card, "닫기")[0].click()
        self.idle()
        buttons(w, "농장 보기")[0].click()
        self.idle()
        self.assertFalse(self.card(w).framed())

    def test_collection_tab(self):
        win = self.login_window(dict(rich_farm(), frames=["gold"]))
        win.open_mypage(MYPAGE_TABS.index("도감"))
        self.idle()
        page = win.mypage_win.pages[MYPAGE_TABS.index("도감")]
        page.select_sub(COLLECTION_TABS.index("테두리"))
        APP.processEvents()
        t = texts(win.mypage_win)
        self.assertIn("테두리 1 / 2", t)
        self.assertIn("금빛", t)
        self.shot(win.mypage_win, "222-collection-frame")

    def test_collection_thumb(self):
        """도감 그림을 등록한 테두리는 그 그림이 칸을 꽉 채움, 등록하지 않은 것은 예전 크기 그대로 (이슈 #266)"""
        win = self.login_window(dict(rich_farm(), frames=["rainbow", "gold"]))
        thumb = os.path.join(self.tmp, "thumb.png")
        with open(thumb, "wb") as f:
            f.write(make_png(128, 128, (10, 200, 30)))
        rainbow = frame_item("rainbow", os.path.join(self.tmp, "rainbow.png"))
        rainbow["files"]["thumb"] = thumb
        C.apply_server([rainbow, frame_item("gold", os.path.join(self.tmp, "gold.png"), name="금빛", sort=1)])
        images.clear()
        win.open_mypage(MYPAGE_TABS.index("도감"))
        self.idle()
        win.mypage_win.pages[MYPAGE_TABS.index("도감")].select_sub(COLLECTION_TABS.index("테두리"))
        APP.processEvents()
        slots = win.mypage_win.findChildren(ThumbSlot)
        self.assertEqual([s.width() for s in slots], [C.FRAME_THUMB, COLL_IMG])
        for s in slots:                                             # 칸(72px) 밖으로 나가지 않음
            self.assertTrue(s.parentWidget().contentsRect().contains(s.geometry()), s.geometry())
        self.shot(win.mypage_win, "266-collection-thumb")


class FrameContentAdminTest(ContentAdminCase):
    def test_frame_tab_create(self):
        win, cw = self.open_content()
        self.tab(cw, "frame")
        self.assertEqual(list(cw.row_widgets), [])                  # 내장 테두리는 없음
        cw.new_item()
        ed = cw.editor
        self.assertNotIn("price", ed.fields)                        # 팔지 않음: 이름과 그림만
        ed.fields["id"].setText("rainbow")
        ed.fields["name"].setText("무지개")
        self.assertFalse(ed.save_btn.isEnabled())                   # 그림이 없음
        bad = os.path.join(self.tmp, "bad.png")
        with open(bad, "wb") as f:
            f.write(make_png(400, 240))
        ed.set_file("frame", bad)
        self.assertTrue(any("462x240" in p for p in ed.problems), ed.problems)
        ed.set_file("frame", frame_png(os.path.join(self.tmp, "ok.png"), scale=2))
        self.assertEqual(ed.problems, [])
        self.assertTrue(ed.save_btn.isEnabled())
        self.shot_editor(cw, "222-content-frame-editor", "frame")
        self.assertTrue(ed.save())
        self.idle()
        row = self.cloud.content[("frame", "rainbow")]
        self.assertEqual(row["data"], {"name": "무지개"})
        self.assertTrue(row["files"]["frame"]["path"].startswith("frame/rainbow/frame_"))
        self.assertIn("rainbow", cw.row_widgets)
        self.shot(cw, "222-content-frame-list")

    def test_thumb_upload_and_clear(self):
        """도감 그림 올리기 → 서버 files.thumb, 비우기 → 빠지고 테두리 그림은 그대로 (이슈 #266)"""
        win, cw = self.open_content()
        self.tab(cw, "frame")
        cw.new_item()
        ed = cw.editor
        ed.fields["id"].setText("rainbow")
        ed.fields["name"].setText("무지개")
        ed.set_file("frame", frame_png(os.path.join(self.tmp, "ok.png")))
        for n in (100, 128):
            path = os.path.join(self.tmp, f"t{n}.png")
            with open(path, "wb") as f:
                f.write(make_png(n, n, (10, 200, 30)))
            ed.set_file("thumb", path)
            self.assertEqual(ed.save_btn.isEnabled(), n == 128, ed.problems)
        self.shot_editor(cw, "266-content-frame-thumb", "thumb")
        self.assertTrue(ed.save())
        self.idle()
        files = self.cloud.content[("frame", "rainbow")]["files"]
        self.assertEqual(set(files), {"frame", "thumb"})
        self.assertTrue(files["thumb"]["path"].startswith("frame/rainbow/thumb_"))
        cw.edit_item("rainbow")
        cw.editor.clear_slot("thumb")
        self.assertTrue(cw.editor.save())
        self.idle()
        self.assertEqual(self.cloud.content[("frame", "rainbow")]["files"], {"frame": files["frame"]})


if __name__ == "__main__":
    unittest.main()
