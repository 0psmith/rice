"""플레이 기록 (이슈 #71): net/game_log.py (줄 만들기·모아 두는 파일·보내기·같은 줄 다시 보내기), ui/game_log.py (Controller 연결:
로그인했을 때만 모음, 같이 치는 기기는 없음, 오프라인이면 파일에 남겼다가 나중에), 관리 창 '기록' 탭, view/game_log.py.
SSALMEOK_SHOTS=<폴더> 로 돌리면 탭 그림을 저장합니다 (검토용). 가짜 서버(online_fake.FakeCloud, admin_fake.AdminCloud)와 임시 폴더만 씁니다."""
import itertools
import json
import os
import tempfile
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import closed_url
from online_fake import FakeCloud
from test_admin import AdminUICase
from test_net_account import KEY, FakeAuth
from test_online_service import OnlineCase
from test_online_ui import buttons, texts

from PySide6.QtGui import QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QLineEdit  # noqa: E402

from ssalmeok.core.balance.arcade import MAIL_KEY_BASE  # noqa: E402
from ssalmeok.core.balance.crops import CROPS  # noqa: E402
from ssalmeok.core.balance.gacha import GACHA_COST  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.net import game_log as N  # noqa: E402
from ssalmeok.net.admin import AdminApiError, AdminError  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.ui import game_log as UI  # noqa: E402
from ssalmeok.ui.windows import admin as W  # noqa: E402
from ssalmeok.update.version import VERSION  # noqa: E402
from ssalmeok.view import game_log as G  # noqa: E402

if os.environ.get("SSALMEOK_SHOTS"):        # 그림으로 볼 때만 한글 글꼴(맑은 고딕)을 등록
    for _name in ("malgun.ttf", "malgunbd.ttf"):
        _path = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", _name)
        if os.path.exists(_path):
            QFontDatabase.addApplicationFont(_path)

NEW_CAT = {"kind": "animal", "id": "cat", "count": 1}
DUP_CAT = {"kind": "animal", "id": "cat", "count": 2}
COIN = {"kind": "coin", "amount": 5000}
GEM = {"kind": "gem", "amount": 1}
TEN = [NEW_CAT, DUP_CAT, GEM] + [COIN] * 7
SELL = {"crop": "쌀", "count": 3, "coins": 90, "bal": [10, 100]}

CIDS = itertools.count(1)       # 테스트 전체에서 줄마다 다른 번호 (같은 cid 는 서버가 한 번만 저장)


def new_cid():
    return f"c0000000-0000-0000-0000-{next(CIDS):012d}"


def event(kind="sell", data=None, uid="u1", now=1_800_000_000, device="dev-1"):
    return N.make_event(kind, SELL if data is None else data, device, "2.9.1", now, uid, new_cid=new_cid)


def rows_for(results, uid="u1", cost=5, now=1_800_000_000, device="dev-1"):
    """뽑기 결과 -> gacha 줄 목록"""
    return [N.make_event("gacha", d, device, "2.9.1", now, uid, new_cid=new_cid) for d in N.gacha_data(results, cost)]


class MakeEventTest(unittest.TestCase):
    def test_single_pull(self):
        (row,) = rows_for([NEW_CAT])
        self.assertEqual(row["kind"], "gacha")
        self.assertEqual(row["data"], {"batch": 1, "cost": 5, "results": [{"kind": "animal", "id": "cat", "n": 1, "dup": False}]})
        self.assertEqual((row["uid"], row["device_id"], row["app_version"]), ("u1", "dev-1", "2.9.1"))
        self.assertIsNone(N.row_problem(row))

    def test_ten_pull(self):
        (row,) = rows_for(TEN)
        d = row["data"]
        self.assertEqual((d["batch"], d["cost"]), (10, 50))
        self.assertEqual([e["kind"] for e in d["results"]], ["animal", "animal", "gem"] + ["coin"] * 7)
        self.assertEqual(d["results"][1], {"kind": "animal", "id": "cat", "n": 2, "dup": True})   # 두 번째 고양이는 중복
        self.assertEqual(d["results"][2], {"kind": "gem", "n": 1})
        self.assertIsNone(N.row_problem(row))

    def test_other_counts_split_into_valid_rows(self):
        rows = rows_for([COIN] * 12)                  # 버튼은 1회·10연속뿐이지만, 다른 수도 서버가 받는 줄로 쪼갬
        self.assertEqual([r["data"]["batch"] for r in rows], [10, 1, 1])
        self.assertEqual([r["data"]["cost"] for r in rows], [50, 5, 5])
        self.assertTrue(all(N.row_problem(r) is None for r in rows))
        self.assertEqual(len({r["cid"] for r in rows}), 3)

    def test_unknown_results_are_dropped_and_values_clamped(self):
        rows = rows_for([{"kind": "weapon"}, {"kind": "animal", "id": "Bad Id", "count": 1}, {"kind": "coin", "amount": 0},
                         {"kind": "gem", "amount": 99999}, "x", None])
        self.assertEqual([r["data"]["results"] for r in rows], [[{"kind": "coin", "n": 1}], [{"kind": "gem", "n": 1000}]])
        self.assertTrue(all(N.row_problem(r) is None for r in rows))
        self.assertEqual(rows_for([]), [])

    def test_every_kind_makes_a_valid_row(self):
        for kind in N.KINDS:
            row = N.make_event(kind, {"x": 1} if kind != "gacha" else rows_for([COIN])[0]["data"], "d", "2.9.1", 1_800_000_000, "u1")
            self.assertIsNone(N.row_problem(row), kind)
        self.assertIsNone(N.make_event("hack", {}, "d", "2.9.1", 1_800_000_000, "u1"))

    def test_data_is_cut_to_fit(self):
        big = {"before": {"lv": 1}, "after": {"lv": 2}, "pets_new": [f"pet{i}" for i in range(400)], "pets_lost": ["cat"]}
        row = N.make_event("sync", big, "d", "2.9.1", 1_800_000_000, "u1")
        self.assertNotIn("pets_new", row["data"])                          # 덜 중요한 칸부터 뺌
        self.assertEqual(row["data"]["pets_lost"], ["cat"])
        self.assertIsNone(N.row_problem(row))
        huge = N.make_event("buy", {"x": "가" * 5000}, "d", "2.9.1", 1_800_000_000, "u1")
        self.assertEqual(huge["data"], {"truncated": True})
        self.assertEqual(N.make_event("buy", {"x": float("nan")}, "d", "2.9.1", 1_800_000_000, "u1")["data"], {"error": "data"})
        self.assertEqual(N.make_event("buy", None, "d", "2.9.1", 1_800_000_000, "u1")["data"], {})
        self.assertIsNone(N.row_problem(huge))

    def test_row_problem(self):
        good = rows_for([COIN])[0]
        self.assertIsNone(N.row_problem(good))
        for key, value in (("cid", "nope"), ("at", "내일"), ("device_id", "x" * 101), ("app_version", "v" * 33), ("kind", "hack"),
                           ("data", [1]), ("data", {"batch": 2, "cost": 5, "results": good["data"]["results"]})):
            self.assertIsNotNone(N.row_problem(dict(good, **{key: value})), (key, value))
        for bad in ([{"kind": "coin", "n": 5, "id": "cat"}], [{"kind": "animal", "n": 1}], []):
            self.assertIsNotNone(N.row_problem(dict(good, data={"batch": 1, "cost": 5, "results": bad})))
        self.assertIsNotNone(N.row_problem(dict(good, data={"batch": 1, "cost": -1, "results": good["data"]["results"]})))
        self.assertIsNotNone(N.row_problem(dict(good, data={"batch": 1, "cost": 5, "results": good["data"]["results"], "x": 1})))

    def test_clean_log(self):
        d = N.clean_log({"nickname": "에이", "rows": [
            {"id": 3, "at": "2026-12-06T05:00:00+00:00", "created_at": "2026-12-06T05:01:00+00:00", "device_id": "d1",
             "device_name": "사무실 PC", "app_version": "2.9.1", "kind": "sell", "data": SELL},
            {"id": 4, "kind": "hack", "data": {}}, {"id": "bad"}, "nope"]})
        self.assertEqual(d["nickname"], "에이")
        self.assertEqual(len(d["rows"]), 1)
        r = d["rows"][0]
        self.assertEqual((r["id"], r["kind"], r["device_name"], r["data"]), (3, "sell", "사무실 PC", SELL))
        self.assertEqual(N.clean_log(None), {"nickname": "", "rows": []})


class QueueTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = os.path.join(self._tmp.name, "쌀먹", N.QUEUE_FILE)

    def test_persists_and_drops_invalid_on_load(self):
        q = N.GameLogQueue(self.path)
        self.assertEqual(q.add(rows_for([NEW_CAT]) + rows_for(TEN)), 2)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["rows"]), 2)
        again = N.GameLogQueue(self.path)
        self.assertEqual(len(again), 2)
        self.assertEqual(again.rows[0]["data"]["results"][0]["id"], "cat")
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        data["rows"].append({"uid": "u1", "cid": "bad"})                  # 틀린 줄은 읽을 때 거름
        data["rows"].append(dict(data["rows"][0]))                         # 같은 cid 는 한 번만
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(len(N.GameLogQueue(self.path)), 2)

    def test_broken_file_starts_empty(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{깨진 파일")
        q = N.GameLogQueue(self.path)
        self.assertEqual(len(q), 0)
        q.add(rows_for([COIN]))
        self.assertEqual(len(N.GameLogQueue(self.path)), 1)

    def test_cap_drops_oldest(self):
        q = N.GameLogQueue(self.path)
        for i in range(N.QUEUE_MAX + 25):
            q.add([N.make_event("sell", SELL, "d", "2.9.1", 1_800_000_000, "u1", new_cid=lambda i=i: f"c0000000-0000-0000-0000-{i:012d}")])
        self.assertEqual(len(q), N.QUEUE_MAX)
        self.assertEqual(q.rows[0]["cid"], f"c0000000-0000-0000-0000-{25:012d}")
        self.assertEqual(len(N.GameLogQueue(self.path)), N.QUEUE_MAX)

    def test_per_user(self):
        q = N.GameLogQueue(self.path)
        q.add(rows_for([COIN], uid="a") + rows_for([GEM], uid="b"))
        self.assertEqual((q.count_for("a"), q.count_for("b"), q.count_for("c")), (1, 1, 0))
        self.assertEqual([r["uid"] for r in q.pending("a")], ["a"])


class FlushTest(unittest.TestCase):
    def setUp(self):
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.queue = N.GameLogQueue(os.path.join(self._tmp.name, N.QUEUE_FILE))
        self.auth = FakeAuth("u1", "acc-u1")
        self.client = Client(self.cloud.srv.url, KEY, token=self.auth.access_token, sleep=lambda s: None)
        self.api = N.GameLog(self.client, self.auth, self.queue)

    def test_flush_sends_and_clears(self):
        self.queue.add(rows_for([NEW_CAT]) + [event("buy", {"item": "skin", "id": "sakura", "price": 900, "cur": "coin"})])
        self.assertEqual(self.api.flush(), 2)
        self.assertEqual(len(self.queue), 0)
        self.assertEqual([g["kind"] for g in self.cloud.log_rows], ["gacha", "buy"])
        sent = self.cloud.srv.find("POST", "/rest/v1/rpc/log_events")[0].json()["p_rows"]
        self.assertNotIn("uid", sent[0])                                   # 앱 안의 uid 는 서버에 보내지 않음
        self.assertEqual(set(sent[0]), {"cid", "device_id", "app_version", "at", "kind", "data"})
        self.assertEqual(self.api.flush(), 0)                              # 보낼 것이 없으면 서버를 부르지 않음
        self.assertEqual(len(self.cloud.srv.find("POST", "/rest/v1/rpc/log_events")), 1)

    def test_sends_at_most_twenty_per_call(self):
        for _ in range(45):
            self.queue.add([event()])
        self.assertEqual(self.api.flush(), 45)
        self.assertEqual(self.cloud.log_calls, [20, 20, 5])
        self.assertEqual(len(self.cloud.log_rows), 45)

    def test_retry_after_lost_reply_does_not_duplicate(self):
        rows = rows_for([NEW_CAT])
        self.queue.add(rows)
        self.api._send(rows)                                               # 서버는 저장했지만 앱은 답을 못 받음 (줄이 남음)
        self.assertEqual(len(self.queue), 1)
        self.assertEqual(self.api.flush(), 1)                              # 다시 보내도
        self.assertEqual(len(self.cloud.log_rows), 1)                      # 서버에는 한 줄
        self.assertEqual(len(self.queue), 0)

    def test_offline_keeps_rows(self):
        self.queue.add([event()])
        api = N.GameLog(Client(closed_url(), KEY, token=self.auth.access_token, sleep=lambda s: None, retries=0),
                        self.auth, self.queue)
        self.assertEqual(api.flush(), 0)
        self.assertEqual(len(self.queue), 1)
        self.assertEqual(self.api.flush(), 1)                              # 연결되면 보냄

    def test_server_error_keeps_rows(self):
        self.queue.add([event()])
        self.cloud.log_fail = (500, {"message": "서버 오류 흉내"})
        self.assertEqual(self.api.flush(), 0)
        self.assertEqual(len(self.queue), 1)
        self.cloud.log_fail = None
        self.assertEqual(self.api.flush(), 1)

    def test_daily_limit_keeps_rows_and_stops(self):
        self.cloud.log_cap = 1
        self.queue.add([event(), event()])
        self.assertEqual(self.api.flush(), 0)
        self.assertEqual(len(self.queue), 2)
        self.assertEqual(self.cloud.log_calls, [2])                        # 계속 두드리지 않음

    def test_missing_function_keeps_rows_and_stops_this_run(self):
        self.cloud.log_old = True
        self.queue.add([event()])
        self.assertEqual(self.api.flush(), 0)
        self.assertTrue(self.api.unsupported)
        self.assertEqual(self.api.flush(), 0)
        self.assertEqual(self.cloud.log_calls, [1])                        # 두 번째는 서버를 부르지 않음
        self.assertEqual(len(self.queue), 1)

    def test_invalid_row_dropped_alone(self):
        good, bad = event(), event()
        self.queue.add([good, bad])
        real = self.cloud._log_events

        def picky(req):                                                    # 서버가 한 줄만 거절하는 경우 (앱이 모르는 규칙)
            rows = req.json()["p_rows"]
            if any(r["cid"] == bad["cid"] for r in rows):
                self.cloud.log_calls.append(len(rows))
                from online_fake import err
                return err("game_log_invalid")
            return real(req)
        self.cloud.srv.on("POST", "/rest/v1/rpc/log_events", picky)
        self.assertEqual(self.api.flush(), 1)
        self.assertEqual(len(self.queue), 0)                               # 거절된 줄은 버림 (다시 보내도 같음)
        self.assertEqual([g["cid"] for g in self.cloud.log_rows], [good["cid"]])

    def test_only_current_user_rows_are_sent(self):
        self.queue.add([event(uid="u2"), event(uid="u1")])
        self.assertEqual(self.api.flush(), 1)
        self.assertEqual(self.queue.count_for("u2"), 1)                    # 다른 계정의 줄은 그 계정이 로그인할 때까지 둠
        self.assertEqual([g["user_id"] for g in self.cloud.log_rows], ["u1"])

    def test_not_logged_in(self):
        self.queue.add([event()])
        self.auth.user_id = None
        self.assertEqual(self.api.flush(), 0)
        self.assertEqual(self.cloud.log_calls, [])

    def test_admin_log_errors(self):
        with self.assertRaises(AdminError):
            self.api.admin_log("  ")
        self.cloud.srv.on("POST", "/rest/v1/rpc/admin_game_log", (400, {"code": "P0001", "message": "not_admin"}))
        with self.assertRaises(AdminApiError) as cm:
            self.api.admin_log("에이")
        self.assertEqual(str(cm.exception), "관리자만 쓸 수 있어요.")


class ServiceTest(OnlineCase):
    """Controller 의 일 -> ctl.game_log (로그인했을 때만 모으고 보냄)"""

    def setUpService(self, uid="u1", farm=None, early=()):
        if uid and uid not in self.cloud.users:
            self.cloud.add_user(uid, "에이")
        svc = self.make(token=f"ref-{uid}" if uid else None, farm=farm)
        self.ctl.early_log.extend(early)
        svc.start()
        self.idle()
        self.assertEqual(svc.logged_in, bool(uid))
        self.ctl.game.gems = 1000
        self.log = self.ctl.start_game_log()
        self.addCleanup(self.log._timer.stop)
        return svc

    def logged(self):
        return [g["kind"] for g in self.cloud.log_rows]

    def last(self):
        return self.cloud.log_rows[-1]["data"]

    def test_pull_logged_in_sends_to_server(self):
        self.setUpService()
        res = self.ctl.pull()
        self.assertIsNotNone(res)
        self.idle()
        (g,) = self.cloud.log_rows
        d = g["data"]
        self.assertEqual((g["kind"], g["user_id"], d["batch"], d["cost"], g["app_version"]), ("gacha", "u1", 1, GACHA_COST, VERSION))
        self.assertEqual(g["device_id"], self.svc.sync.device_id)
        self.assertEqual(d["results"][0]["kind"], res["kind"])
        if res["kind"] == "animal":
            self.assertEqual((d["results"][0]["id"], d["results"][0]["n"]), (res["id"], res["count"]))
        self.assertEqual(len(self.log.queue), 0)                          # 보냈으니 비움
        self.assertTrue(os.path.exists(os.path.join(self.dir, N.QUEUE_FILE)))

    def test_pull_many_is_one_row_of_ten(self):
        self.setUpService()
        res = self.ctl.pull_many(10)
        self.idle()
        (g,) = self.cloud.log_rows
        d = g["data"]
        self.assertEqual((d["batch"], d["cost"], len(d["results"])), (10, GACHA_COST * 10, 10))
        self.assertEqual([e["kind"] for e in d["results"]], [r["kind"] for r in res])

    def test_sell_logs_crop_count_and_coins(self):
        self.setUpService()
        name = CROPS[0]["name"]
        self.ctl.game.farm["basket"]["crops"][name] = {"n": {"1": 3}, "coins": 90}
        self.ctl.game.farm["coins"] = 10
        self.assertEqual(self.ctl.sell(name), 90)
        self.idle()
        self.assertEqual(self.logged(), ["sell"])
        self.assertEqual(self.last(), {"crop": name, "count": 3, "coins": 90, "bal": [10, 100]})
        self.assertIsNone(self.ctl.sell(name))                             # 팔 것이 없으면 남기지 않음
        self.idle()
        self.assertEqual(self.logged(), ["sell"])

    def test_buy_logs_item_price_and_balance(self):
        self.setUpService()
        self.ctl.game.farm["coins"] = 10 ** 9
        price = self.ctl.game.price_for("basket")
        self.assertTrue(self.ctl.buy("basket"))
        self.idle()
        self.assertEqual(self.logged(), ["buy"])
        d = self.last()
        self.assertEqual((d["item"], d["price"], d["cur"]), ("basket", price, "coin"))
        self.assertEqual(d["coins"], [10 ** 9, 10 ** 9 - price])
        self.ctl.game.farm["coins"] = 0
        self.assertFalse(self.ctl.buy("basket"))                           # 못 산 것은 남기지 않음
        self.idle()
        self.assertEqual(self.logged(), ["buy"])

    def test_buy_slot_and_nickname_log_gems(self):
        self.setUpService()
        self.ctl.game.farm["coins"] = 10 ** 9
        gems = self.ctl.game.gems
        res = self.ctl.buy_slot()
        self.idle()
        if res:
            self.assertEqual(self.last()["item"], "slot")
            self.assertEqual(self.last()["gems"][0], gems)

    def test_mail_claim_logs_each_item_result(self):
        self.setUpService()
        self.ctl.game.farm["animals"]["cat"] = 1
        items = [{"kind": "animal", "id": "cat", "n": 1}, {"kind": "skin", "id": "green", "n": 1}]
        res = self.ctl.mail_bonus(MAIL_KEY_BASE + 7, 30, 500, items)
        self.assertIsNotNone(res)
        self.idle()
        self.assertEqual(self.logged(), ["mail"])
        d = self.last()
        self.assertEqual((d["id"], d["gems"], d["coins"]), (7, 30, 500))
        self.assertEqual([(i["kind"], i["got"], i["why"]) for i in d["items"]], [("animal", 1, None), ("skin", 0, "owned")])
        self.assertEqual(d["gems_bal"][1] - d["gems_bal"][0], 30)
        self.assertIsNone(self.ctl.mail_bonus(MAIL_KEY_BASE + 7, 30, 500, items))   # 이미 받은 번호는 남기지 않음
        self.idle()
        self.assertEqual(self.logged(), ["mail"])

    def test_arcade_weekly_bonus_is_arcade_kind(self):
        self.setUpService()
        self.assertIsNotNone(self.ctl.mail_bonus(5, 100, 0))
        self.idle()
        self.assertEqual(self.logged(), ["arcade"])
        self.assertEqual((self.last()["id"], self.last()["gems"]), (5, 100))

    def test_exchange_dups_logs(self):
        self.setUpService()
        self.ctl.game.farm["animals"]["cat"] = 4
        if self.ctl.exchange_dups():
            self.idle()
            self.assertEqual(self.logged(), ["exchange"])
            self.assertEqual(self.last()["pets"][0] - self.last()["pets"][1], self.last()["dups"])

    def test_record_replaced_logs_before_after_and_lost_pets(self):
        self.setUpService()
        self.ctl.game.farm["animals"]["cat"] = 2
        self.ctl.game.gems = 77
        farm = new_farm()
        farm["gems"] = 5
        self.ctl.apply_synced(10, farm)
        self.idle()
        self.assertEqual(self.logged(), ["sync"])
        d = self.last()
        self.assertEqual((d["before"]["gems"], d["after"]["gems"]), (77, 5))
        self.assertEqual(d["pets_lost"], ["cat"])
        self.assertEqual(d["pets_new"], [])
        self.assertEqual((d["before"]["pets"], d["after"]["pets"]), (2, 0))

    def test_reset_import_season_kinds(self):
        self.setUpService()
        self.assertTrue(self.ctl.reset())
        self.assertTrue(self.ctl.import_data(5, {}, new_farm()))
        self.ctl.apply_season(0, new_farm())
        self.idle()
        self.assertEqual(self.logged(), ["reset", "import", "season"])

    def test_mirror_is_not_logged(self):
        self.setUpService()
        farm = new_farm()
        self.ctl.apply_mirror(3, farm)                                     # 같이 치는 기기가 20초마다 화면을 맞추는 것: 너무 잦아서 남기지 않음
        self.idle()
        self.assertEqual(self.cloud.log_rows, [])

    def test_debug_actions_are_logged_with_before_snapshot(self):
        self.setUpService()
        self.ctl.debug_add(coins=5, gems=7)
        self.idle()
        self.assertEqual(self.logged(), ["debug"])
        d = self.last()
        self.assertEqual((d["act"], d["coins"], d["gems"]), ("add", 5, 7))
        self.assertEqual(d["before"]["gems"], 1000)

    def test_revert_at_startup_is_logged_after_login(self):
        self.setUpService(early=[(1_800_000_000.0, "revert", {"why": "edited_reverted", "after": {"lv": 3}})])
        self.assertTrue(self.log.flush())                                  # 켠 지 1분 뒤 확인이 부르는 것
        self.idle()
        self.assertEqual(self.logged(), ["revert"])
        self.assertEqual(self.last()["why"], "edited_reverted")
        self.assertEqual(self.ctl.early_log, [])

    def test_revert_waits_when_not_logged_in(self):
        self.setUpService(uid=None, early=[(1_800_000_000.0, "revert", {"why": "edited_reverted"})])
        self.assertFalse(self.log.flush())
        self.assertEqual(len(self.log.queue), 0)
        self.assertEqual(len(self.log.early), 1)                           # 로그인하면 남김
        self.assertEqual(self.cloud.log_calls, [])

    def test_not_logged_in_records_nothing(self):
        self.setUpService(uid=None)
        self.ctl.pull()
        self.ctl.pull_many(10)
        self.ctl.game.farm["coins"] = 10 ** 9
        self.ctl.buy("basket")
        self.idle()
        self.assertEqual(len(self.log.queue), 0)
        self.assertFalse(os.path.exists(os.path.join(self.dir, N.QUEUE_FILE)))
        self.assertEqual(self.cloud.log_calls, [])                         # 서버에 아무것도 묻지 않음

    def test_not_enough_gems_records_nothing(self):
        self.setUpService()
        self.ctl.game.gems = 0
        self.assertIsNone(self.ctl.pull())
        self.idle()
        self.assertEqual(self.cloud.log_calls, [])

    def test_helper_device_records_nothing(self):
        self.setUpService()
        self.svc.helping = True
        self.assertFalse(self.log.record("sell", SELL))
        self.assertEqual(self.log.record_gacha([COIN]), 0)
        self.assertEqual(len(self.log.queue), 0)

    def test_offline_queues_then_sends_later(self):
        self.setUpService()
        self.cloud.log_fail = (503, {"message": "점검 중"})
        self.ctl.pull()
        self.ctl.pull_many(10)
        self.idle()
        self.assertEqual(len(self.log.queue), 2)
        self.assertEqual(self.log.pending(), 2)
        self.assertEqual(len(N.GameLogQueue(os.path.join(self.dir, N.QUEUE_FILE))), 2)   # 꺼져도 남음
        self.cloud.log_fail = None
        self.assertTrue(self.log.flush())                                  # 5분마다 / 1분 뒤 확인이 부르는 것
        self.idle()
        self.assertEqual(len(self.cloud.log_rows), 2)
        self.assertEqual(self.log.pending(), 0)

    def test_restart_sends_leftover(self):
        self.setUpService()
        self.cloud.log_fail = (503, {"message": "점검 중"})
        self.ctl.pull()
        self.idle()
        self.assertEqual(len(self.cloud.log_rows), 0)
        self.cloud.log_fail = None
        again = UI.GameLogService(self.ctl, self.dir)                      # 앱을 다시 켬: 파일에서 읽음
        self.assertEqual(len(again.queue), 1)
        self.assertTrue(again.flush())
        self.idle()
        self.assertEqual(len(self.cloud.log_rows), 1)

    def test_game_not_blocked_by_errors(self):
        self.setUpService()
        with mock.patch("ssalmeok.ui.game_log.gacha_data", side_effect=RuntimeError("boom")):
            with mock.patch("traceback.print_exc"):
                self.assertIsNotNone(self.ctl.pull())                      # 기록이 망가져도 뽑기는 됨
        self.assertLess(self.ctl.game.gems, 1000)                          # 값은 치름 (보석이 나오면 조금 돌려받음)
        with mock.patch("ssalmeok.ui.game_log.make_event", side_effect=RuntimeError("boom")):
            with mock.patch("traceback.print_exc"):
                self.ctl.game.farm["coins"] = 10 ** 9
                self.assertTrue(self.ctl.buy("basket"))                    # 구매도 그대로

    def test_no_service_no_error(self):
        self.setUpService()
        self.ctl.game_log = None
        self.assertIsNotNone(self.ctl.pull())                              # start_game_log 를 안 했거나 없어도 뽑기는 그대로
        self.assertTrue(self.ctl.reset())

    def test_other_account_rows_wait_for_that_account(self):
        self.setUpService()
        self.log.queue.add(rows_for([COIN], uid="someone-else"))
        self.ctl.pull()
        self.idle()
        self.assertEqual(self.log.queue.count_for("someone-else"), 1)
        self.assertEqual([g["user_id"] for g in self.cloud.log_rows], ["u1"])

    def test_shutdown_sends_within_time_limit(self):
        self.setUpService()
        self.cloud.log_fail = (503, {"message": "점검 중"})
        self.ctl.pull()
        self.idle()
        self.cloud.log_fail = None
        self.log.shutdown()
        self.assertEqual(len(self.cloud.log_rows), 1)
        self.log.shutdown()                                                # 두 번 불러도 안전
        self.assertFalse(self.log.flush())                                 # 끈 뒤에는 보내지 않음

    def test_shutdown_does_not_wait_for_slow_server(self):
        import time
        self.setUpService()
        self.cloud.log_fail = (503, {"message": "점검 중"})
        self.ctl.pull()
        self.idle()
        real = N.GameLog.flush
        with mock.patch.object(N.GameLog, "flush", lambda self_: time.sleep(5)):
            t = time.monotonic()
            self.log.shutdown(timeout=0.3)
            self.assertLess(time.monotonic() - t, 2)
        self.assertIs(N.GameLog.flush, real)
        self.assertEqual(len(self.log.queue), 1)


class StartupTest(unittest.TestCase):
    """Controller.from_disk 가 저장 파일을 되돌렸다는 일을 early_log 에 둠 (로그인 전이라 서비스가 나중에 남김)"""

    def from_disk(self, kind, used_edited=False):
        from ssalmeok.ui.controller import Controller
        with mock.patch("ssalmeok.ui.controller.load", return_value=(7, {}, new_farm())),                 mock.patch("ssalmeok.ui.content_sync.apply_cached"), mock.patch.object(Controller, "save_now"),                 mock.patch.object(test_window.store, "last_load_kind", kind),                 mock.patch.object(test_window.store, "last_load_used_edited", used_edited):
            ctl, _ = Controller.from_disk()
        return ctl

    def test_reverted_is_recorded_for_later(self):
        ctl = self.from_disk("reverted")
        (e,) = ctl.early_log
        self.assertEqual((e[1], e[2]["why"], e[2]["after"]["total"]), ("revert", "edited_reverted", 7))
        self.assertIsNone(N.row_problem(N.make_event(e[1], e[2], "d", "2.9.1", e[0], "u1")))

    def test_used_edited_is_recorded_and_normal_start_is_not(self):
        self.assertEqual(self.from_disk("", True).early_log[0][2]["why"], "edited_used")
        self.assertEqual(self.from_disk("").early_log, [])


class ViewTest(unittest.TestCase):
    def test_results_text(self):
        res = [{"kind": "animal", "id": "cat", "n": 1, "dup": False}, {"kind": "animal", "id": "cat", "n": 3, "dup": True},
               {"kind": "coin", "n": 100}, {"kind": "coin", "n": 50}, {"kind": "gem", "n": 1}]
        self.assertEqual(G.results_text(res), "고양이 (새) · 고양이 (중복, 3마리째) · 코인 2번 합계 150 · 보석 1번 합계 1")
        self.assertEqual(G.results_text([]), "결과 없음")

    def row(self, kind, data, **kw):
        return dict({"kind": kind, "data": data, "at": 1_800_000_000.0, "created_at": 1_800_000_030.0, "device_name": "사무실 PC",
                     "device_id": "d1", "app_version": "2.9.1"}, **kw)

    def test_gacha_row_and_late_arrival(self):
        r = self.row("gacha", {"batch": 10, "cost": 50, "results": [{"kind": "coin", "n": 5}]})
        title, line, tail = G.row_lines(r)
        self.assertEqual(title, "뽑기 10연속 · 보석 50 씀")
        self.assertNotIn("도착", tail)
        self.assertIn("사무실 PC (v2.9.1)", tail)
        self.assertIn("서버에는", G.row_lines(dict(r, created_at=r["at"] + 3600))[2])      # 한 시간 늦게 닿음
        self.assertEqual(G.row_lines(dict(r, data={"batch": 1, "cost": 5, "results": []}))[0], "뽑기 1회 · 보석 5 씀")
        self.assertIn("abcdefgh", G.row_lines(dict(r, device_name="", device_id="abcdefghijkl"))[2])

    def test_every_kind_has_text(self):
        data = {"gacha": {"batch": 1, "cost": 5, "results": []}, "buy": {"item": "skin", "id": "x", "price": 9, "cur": "coin",
                                                                       "coins": [10, 1], "gems": [1, 1]},
                "sell": SELL, "exchange": {"dups": 3, "gems": 9, "gems_bal": [1, 10], "pets": [9, 6]},
                "mail": {"id": 7, "gems": 30, "coins": 0, "items": [{"kind": "animal", "id": "cat", "n": 1, "got": 0, "why": "owned"}],
                         "gems_bal": [1, 31], "coins_bal": [0, 0]},
                "arcade": {"id": 5, "gems": 100, "gems_bal": [0, 100]},
                "sync": {"before": {"lv": 3, "gems": 5}, "after": {"lv": 1, "gems": 0}, "pets_lost": ["cat"], "pets_new": []},
                "season": {"before": {}, "after": {}}, "import": {}, "reset": {}, "revert": {"why": "edited_reverted"},
                "debug": {"act": "add", "coins": 5, "before": {"lv": 1}},
                "quest": {"grant": 3, "gems": 16, "daily": ["login", "gacha"], "ach": {"animals": [0, 10]}, "gems_bal": [1, 17]}}
        self.assertEqual(set(data), set(G.KIND_NAMES))
        self.assertEqual(set(data), set(N.ALL_KINDS))
        for kind, d in data.items():
            title, line, tail = G.row_lines(self.row(kind, d))
            self.assertTrue(title and tail, kind)
        self.assertIn("고양이 1개 중 0개 받음 (이미 가짐)", G.row_lines(self.row("mail", data["mail"]))[1])
        self.assertIn("줄거나 없어진 동물: 고양이", G.row_lines(self.row("sync", data["sync"]))[1])
        self.assertEqual(G.row_lines(self.row("sell", SELL))[0], "판매 · 쌀 3개 · 코인 +90")
        self.assertEqual(G.row_lines(self.row("quest", data["quest"]))[0], "퀘스트 보상 #3 · 보석 +16")
        self.assertIn("도전과제 animals 0→10", G.row_lines(self.row("quest", data["quest"]))[1])
        self.assertEqual(G.row_lines(self.row("hack", {}))[0], "hack")      # 모르는 종류도 깨지지 않음
        self.assertTrue(G.row_lines(self.row("buy", "이상한 값"))[0])

    def test_summary(self):
        rows = [{"kind": "gacha"}, {"kind": "gacha"}, {"kind": "sell"}]
        self.assertEqual(G.summary_text(rows), "3건 · 뽑기 2 · 판매 1")
        self.assertEqual(G.summary_text([]), "")


class AdminLogTabTest(AdminUICase):
    def seed(self):
        self.cloud.add_user("a", "에이", save=None)
        self.cloud.devices.append(("a", {"p_device_id": "dev-1", "p_device_name": "사무실 PC"}))
        now = self.cloud.server_time()
        ten = rows_for(TEN, uid="a")[0]
        late = rows_for([NEW_CAT], uid="a", device="dev-2")[0]
        sell = event("sell", SELL, uid="a")
        mail = event("mail", {"id": 7, "gems": 30, "coins": 0, "gems_bal": [1, 31], "coins_bal": [0, 0],
                              "items": [{"kind": "animal", "id": "cat", "n": 1, "got": 0, "why": "owned"}]}, uid="a")
        sync = event("sync", {"before": {"lv": 9, "gems": 300}, "after": {"lv": 2, "gems": 5}, "pets_lost": ["cat"]}, uid="a")
        for i, (r, at, made) in enumerate([(ten, now - 600, now - 590), (late, now - 7200, now - 100), (sell, now - 300, now - 290),
                                           (mail, now - 200, now - 190), (sync, now - 100, now - 90)], 1):
            self.cloud.log_rows.append(dict({k: v for k, v in r.items() if k != "uid"}, id=i, user_id="a", at=at, created_at=made))

    def open_tab(self):
        win, aw = self.open_admin()
        self.tab(aw, W.GLOG)
        return win, aw

    def test_tab_and_search(self):
        self.seed()
        win, aw = self.open_tab()
        self.assertEqual(W.ADMIN_TABS[W.GLOG], "기록")
        t = texts(aw)
        for want in (G.LOG_HEAD, G.LOG_NICK, G.LOG_START):
            self.assertIn(want, t)
        self.assertEqual(self.calls("admin_game_log"), [])                 # 열 때는 서버를 부르지 않음 (닉네임을 정한 뒤)
        aw.findChildren(QLineEdit)[0].setText(" 에이 ")
        buttons(aw, G.LOG_VIEW)[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_game_log"), [{"p_nickname": "에이", "p_kinds": None, "p_limit": 100}])
        t = texts(aw)
        self.assertIn("뽑기 10연속 · 보석 50 씀", t)
        self.assertIn("뽑기 1회 · 보석 5 씀", t)
        self.assertIn("판매 · 쌀 3개 · 코인 +90", t)
        self.assertTrue(any("고양이 (새) · 고양이 (중복, 2마리째) · 코인 7번 합계 35,000 · 보석 1번 합계 1" == x for x in t), t)
        self.assertTrue(any("고양이 1개 중 0개 받음 (이미 가짐)" in x for x in t), t)
        self.assertTrue(any("줄거나 없어진 동물: 고양이" in x for x in t), t)
        self.assertTrue(any("사무실 PC (v2.9.1)" in x for x in t), t)
        self.assertTrue(any(x.startswith("5건") for x in t), t)
        self.assertTrue(any("서버에는" in x and "도착" in x for x in t), t)       # 오프라인 뒤 늦게 닿은 줄은 알려 줌
        self.shot(aw, "admin_game_log")

    def test_kind_filter(self):
        self.seed()
        win, aw = self.open_tab()
        aw.findChildren(QLineEdit)[0].setText("에이")
        box = next(b for b in aw.findChildren(W.PickBox) if b.findData("sell") >= 0)
        self.assertEqual([box.itemText(i) for i in range(box.count())][:3], [G.LOG_ALL, "뽑기", "구매"])
        box.setCurrentIndex(box.findData("sell"))
        buttons(aw, G.LOG_VIEW)[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_game_log"), [{"p_nickname": "에이", "p_kinds": ["sell"], "p_limit": 100}])
        t = texts(aw)
        self.assertIn("판매 · 쌀 3개 · 코인 +90", t)
        self.assertFalse(any("뽑기 1회" in x for x in t), t)
        self.shot(aw, "admin_game_log_sell")

    def test_unknown_nickname_and_empty(self):
        self.seed()
        self.cloud.add_user("b", "비")
        win, aw = self.open_tab()
        aw.findChildren(QLineEdit)[0].setText("없는사람")
        buttons(aw, G.LOG_VIEW)[0].click()
        self.idle()
        self.assertIn("그 닉네임을 찾지 못했어요.", texts(aw))
        aw.findChildren(QLineEdit)[0].setText("비")
        buttons(aw, G.LOG_VIEW)[0].click()
        self.idle()
        self.assertIn(G.LOG_EMPTY, texts(aw))

    def test_blank_nickname_does_not_call(self):
        win, aw = self.open_tab()
        buttons(aw, G.LOG_VIEW)[0].click()
        self.idle()
        self.assertEqual(self.calls("admin_game_log"), [])


if __name__ == "__main__":
    unittest.main()
