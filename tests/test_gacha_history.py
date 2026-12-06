"""뽑기 이력 (이슈 #110): 이 컴퓨터 이력 파일(net/game_log.py 의 GachaHistory), 서버 이력 읽기(GameLog.my_log, gacha_history:
예전 서버·오프라인·로그인 전이면 이 컴퓨터 이력), ctl.game_log 연결(뽑으면 로그인과 상관없이 남김), 글자(view/gacha_history.py),
뽑기 창 '이력' 탭. SSALMEOK_SHOTS=<폴더> 로 돌리면 탭 그림을 저장합니다. 가짜 서버(online_fake.FakeCloud)와 임시 폴더만 씁니다."""
import itertools
import json
import os
import tempfile
import unittest

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import closed_url
from online_fake import FakeCloud
from test_net_account import KEY, FakeAuth
from test_online_service import OnlineCase
from test_window import APP, ShotCase

from PySide6.QtWidgets import QLabel  # noqa: E402

from ssalmeok.core.balance.gacha import GACHA_COST  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.net import game_log as N  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.ui.theme.consts import GACHA_TABS  # noqa: E402
from ssalmeok.view import gacha_history as V  # noqa: E402
from ssalmeok.view.online import when_text  # noqa: E402

NEW_CAT = {"kind": "animal", "id": "cat", "count": 1}
DUP_CAT = {"kind": "animal", "id": "cat", "count": 3}
COIN = {"kind": "coin", "amount": 5000}
GEM = {"kind": "gem", "amount": 1}
TEN = [NEW_CAT, DUP_CAT, GEM] + [COIN] * 7
T0 = 1_800_000_000

CIDS = itertools.count(1)


def new_cid():
    return f"d0000000-0000-0000-0000-{next(CIDS):012d}"


def gacha_rows(results, uid="u1", cost=5, now=T0, device="dev-1"):
    return [N.make_event("gacha", d, device, "2.10.1", now, uid, new_cid=new_cid) for d in N.gacha_data(results, cost)]


class ViewTest(unittest.TestCase):
    def row(self, results, cost=5, at=T0, device_id="", device_name=""):
        (d,) = N.gacha_data(results, cost)
        return N.history_row(at, d, device_id=device_id, device_name=device_name)

    def test_single_pulls(self):
        e = V.entry_lines(self.row([NEW_CAT]))
        self.assertEqual(e["head"], f"{when_text(T0)} · 1회 · 보석 5")
        self.assertEqual((e["summary"], e["new"], e["items"], e["total"]), ("고양이 (새 동물)", True, [], ""))
        self.assertEqual(V.entry_lines(self.row([DUP_CAT]))["summary"], "고양이 (중복, 3마리째)")
        self.assertEqual(V.entry_lines(self.row([COIN]))["summary"], "코인 +5,000")
        self.assertEqual(V.entry_lines(self.row([GEM]))["summary"], "보석 +1")

    def test_ten_pull(self):
        e = V.entry_lines(self.row(TEN, cost=5))
        self.assertEqual(e["head"], f"{when_text(T0)} · 10연속 · 보석 50")
        self.assertEqual(e["summary"], "새 동물 1 · 중복 1 · 코인 7 · 보석 1")
        self.assertEqual(e["total"], "코인 +35,000 · 보석 +1")
        self.assertEqual([t for t, _ in e["items"]][:4], ["고양이 (새 동물)", "고양이 (중복, 3마리째)", "보석 +1", "코인 +5,000"])
        self.assertEqual(len(e["items"]), 10)
        self.assertTrue(e["new"])

    def test_device_only_when_other(self):
        r = self.row([COIN], device_id="dev-2", device_name="노트북")
        self.assertEqual(V.entry_lines(r, "dev-1")["device"], "노트북에서 뽑음")
        self.assertEqual(V.entry_lines(r, "dev-2")["device"], "")
        self.assertEqual(V.entry_lines(r, "")["device"], "")                      # 이 기기를 모르면 적지 않음
        self.assertEqual(V.entry_lines(self.row([COIN], device_id="dev-3"), "dev-1")["device"], "다른 기기에서 뽑음")

    def test_broken_rows_do_not_raise(self):
        for data in ({}, {"results": "x"}, {"batch": 10, "cost": None, "results": [None, {"kind": "hack"}]}):
            e = V.entry_lines({"at": None, "data": data})
            self.assertEqual(e["summary"], "결과 없음")
            self.assertIn("모름", e["head"])

    def test_source_lines(self):
        self.assertEqual(V.source_lines({"source": "server"})[0], "서버 기록")
        for why in ("login", "offline", "old", None):
            name, note = V.source_lines({"source": "local", "why": why})
            self.assertEqual(name, "이 컴퓨터 기록")
            self.assertTrue(note)
        self.assertIn("로그인", V.source_lines({"source": "local", "why": "login"})[1])

    def test_more_visible(self):
        self.assertTrue(V.more_visible(50, [1] * 60, False))
        self.assertTrue(V.more_visible(50, [1] * 50, True))
        self.assertFalse(V.more_visible(50, [1] * 50, False))


class LocalHistoryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = os.path.join(self._tmp.name, "쌀먹", N.HISTORY_FILE)

    def test_add_persists_newest_first(self):
        h = N.GachaHistory(self.path)
        self.assertEqual(h.entries(), [])
        self.assertEqual(h.add(N.gacha_data([COIN], 5), T0), 1)
        self.assertEqual(h.add(N.gacha_data(TEN, 5), T0 + 60), 1)
        again = N.GachaHistory(self.path)
        rows = again.entries()
        self.assertEqual([r["data"]["batch"] for r in rows], [10, 1])              # 최근 것이 위
        self.assertEqual([r["at"] for r in rows], [T0 + 60, T0])
        self.assertEqual(rows[0]["kind"], "gacha")
        with open(self.path, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["version"], N.HISTORY_VERSION)
        self.assertEqual(set(d["rows"][0]), {"at", "data"})

    def test_cap_keeps_newest(self):
        h = N.GachaHistory(self.path)
        for i in range(N.HISTORY_MAX + 5):
            h.add(N.gacha_data([{"kind": "coin", "amount": i + 1}], 5), T0 + i)
        self.assertEqual(len(h), N.HISTORY_MAX)
        self.assertEqual(len(N.GachaHistory(self.path)), N.HISTORY_MAX)
        self.assertEqual(h.entries()[0]["data"]["results"][0]["n"], N.HISTORY_MAX + 5)
        self.assertEqual(h.entries()[-1]["data"]["results"][0]["n"], 6)            # 오래된 다섯은 버림

    def test_broken_file_and_bad_rows(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{깨진")
        self.assertEqual(len(N.GachaHistory(self.path)), 0)
        good = N.gacha_data([GEM], 5)[0]
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "rows": [{"at": "어제", "data": good}, {"at": "2026-12-06T00:00:00+00:00", "data": {"batch": 2}},
                                              "x", {"at": "2026-12-06T00:00:00+00:00", "data": good}]}, f)
        h = N.GachaHistory(self.path)
        self.assertEqual(len(h), 1)
        self.assertEqual(h.add([{"batch": 3}], T0), 0)                              # 모양이 틀린 것은 남기지 않음

    def test_write_failure_does_not_raise(self):
        os.makedirs(self.path)                                                       # 파일 자리에 폴더가 있어 쓰지 못함
        h = N.GachaHistory(self.path)
        self.assertEqual(h.add(N.gacha_data([COIN], 5), T0), 1)
        self.assertEqual(len(h.entries()), 1)                                        # 이번 실행에서는 메모리에 남음


class ServerHistoryTest(unittest.TestCase):
    def setUp(self):
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.queue = N.GameLogQueue(os.path.join(self._tmp.name, N.QUEUE_FILE))
        self.local = N.GachaHistory(os.path.join(self._tmp.name, N.HISTORY_FILE))
        self.local.add(N.gacha_data([GEM], 5), T0)
        self.auth = FakeAuth("u1", "acc-u1")
        self.client = Client(self.cloud.srv.url, KEY, token=self.auth.access_token, sleep=lambda s: None)
        self.api = N.GameLog(self.client, self.auth, self.queue)

    def send(self, results, uid="u1", **kw):
        rows = gacha_rows(results, uid=uid, **kw)
        self.queue.add(rows)
        if uid == "u1":
            self.assertEqual(self.api.flush(), len(rows))
        return rows

    def test_server_rows_newest_first(self):
        self.send([COIN])
        self.send(TEN)
        self.queue.add([N.make_event("buy", {"item": "skin", "id": "x", "price": 1, "cur": "coin"}, "d", "2.10.1", T0, "u1")])
        self.api.flush()
        res = N.gacha_history(self.api, self.local)
        self.assertEqual((res["source"], res["why"], res["more"]), ("server", None, False))
        self.assertEqual([r["data"]["batch"] for r in res["rows"]], [10, 1])         # gacha 만, 최근 것이 위
        self.assertTrue(all(r["cid"] and r["id"] for r in res["rows"]))
        self.assertEqual(self.cloud.my_log_asks[-1], {"p_kind": "gacha", "p_limit": N.HISTORY_PAGE})

    def test_other_users_rows_are_not_shown(self):
        self.send([COIN])
        other = N.GameLog(Client(self.cloud.srv.url, KEY, token=lambda force=False: "acc-u2", sleep=lambda s: None),
                          FakeAuth("u2", "acc-u2"), self.queue)
        self.queue.add(gacha_rows([GEM], uid="u2"))
        other.flush()
        self.assertEqual(len(N.gacha_history(self.api, self.local)["rows"]), 1)
        self.assertEqual(len(N.gacha_history(other, self.local)["rows"]), 1)

    def test_unsent_rows_are_merged_on_top_once(self):
        sent = self.send([COIN])
        self.cloud.log_fail = (500, {"message": "busy"})
        waiting = gacha_rows([GEM], now=T0 + 10)
        self.queue.add(waiting)
        self.api.flush()                                                              # 못 보냄: 파일에 남음
        self.queue.add(sent)                                                          # 이미 서버에 있는 줄이 남아 있어도 한 번만
        res = N.gacha_history(self.api, self.local)
        self.assertEqual([r["cid"] for r in res["rows"]], [waiting[0]["cid"], sent[0]["cid"]])
        self.assertIsNone(res["rows"][0]["id"])                                       # 아직 서버 번호가 없음

    def test_paging(self):
        for i in range(5):
            self.send([{"kind": "coin", "amount": i + 1}])
        page = self.api.my_log("gacha", 2)
        self.assertTrue(page["more"])
        self.assertEqual([r["data"]["results"][0]["n"] for r in page["rows"]], [5, 4])
        page2 = self.api.my_log("gacha", 2, before=page["rows"][-1]["id"])
        self.assertEqual([r["data"]["results"][0]["n"] for r in page2["rows"]], [3, 2])
        page3 = self.api.my_log("gacha", 2, before=page2["rows"][-1]["id"])
        self.assertEqual(([r["data"]["results"][0]["n"] for r in page3["rows"]], page3["more"]), ([1], False))
        self.assertEqual(self.cloud.my_log_asks[-1]["p_before"], page2["rows"][-1]["id"])

    def test_old_server_falls_back_to_local_silently(self):
        self.cloud.my_log_old = True
        res = N.gacha_history(self.api, self.local)
        self.assertEqual((res["source"], res["why"], len(res["rows"])), ("local", "old", 1))
        n = len(self.cloud.my_log_asks)
        N.gacha_history(self.api, self.local)
        self.assertEqual(len(self.cloud.my_log_asks), n)                              # 이번 실행에서는 다시 묻지 않음
        self.assertIsNone(self.api.my_log())

    def test_server_error_and_offline_fall_back(self):
        self.cloud.my_log_fail = (500, {"message": "boom"})
        res = N.gacha_history(self.api, self.local)
        self.assertEqual((res["source"], res["why"]), ("local", "offline"))
        api = N.GameLog(Client(closed_url(), KEY, token=self.auth.access_token, sleep=lambda s: None, retries=0), self.auth)
        res = N.gacha_history(api, self.local)
        self.assertEqual((res["source"], res["why"], len(res["rows"])), ("local", "offline", 1))

    def test_not_logged_in_uses_local_without_asking(self):
        self.auth.user_id = None
        res = N.gacha_history(self.api, self.local)
        self.assertEqual((res["source"], res["why"]), ("local", "login"))
        self.assertEqual(N.gacha_history(None, None), {"source": "local", "rows": [], "more": False, "why": "login"})
        self.assertEqual(self.cloud.my_log_asks, [])


class ServiceTest(OnlineCase):
    """ctl.game_log: 뽑으면 이 컴퓨터 이력에 늘 남기고, load_history 는 로그인했으면 서버, 아니면 이 컴퓨터"""

    def start(self, uid="u1"):
        if uid and uid not in self.cloud.users:
            self.cloud.add_user(uid, "에이")
        svc = self.make(token=f"ref-{uid}" if uid else None)
        svc.start()
        self.idle()
        self.ctl.game.gems = 1000
        self.log = self.ctl.start_game_log()
        self.addCleanup(self.log._timer.stop)
        return svc

    def load(self):
        got = []
        self.log.load_history(got.append)
        self.idle()
        APP.processEvents()
        self.assertEqual(len(got), 1)
        return got[0]

    def test_not_logged_in_pull_is_kept_locally(self):
        self.start(uid=None)
        self.ctl.pull()
        self.ctl.pull_many(10)
        self.idle()
        self.assertTrue(os.path.exists(os.path.join(self.dir, N.HISTORY_FILE)))
        self.assertFalse(os.path.exists(os.path.join(self.dir, N.QUEUE_FILE)))       # 서버로 보낼 줄은 없음
        res = self.load()
        self.assertEqual((res["source"], res["why"]), ("local", "login"))
        self.assertEqual([r["data"]["batch"] for r in res["rows"]], [10, 1])
        self.assertEqual(res["rows"][1]["data"]["cost"], GACHA_COST)
        self.assertEqual(self.cloud.my_log_asks, [])
        self.assertEqual(self.log.my_device(), "")

    def test_logged_in_reads_server(self):
        self.start()
        self.ctl.pull_many(10)
        self.idle()
        res = self.load()
        self.assertEqual(res["source"], "server")
        (row,) = res["rows"]
        self.assertEqual((row["data"]["batch"], row["device_id"]), (10, self.svc.sync.device_id))
        self.assertEqual(self.log.my_device(), self.svc.sync.device_id)
        self.assertEqual(len(self.log.history), 1)                                    # 이 컴퓨터에도 남음
        got = []
        self.log.more_history(row["id"], got.append)
        self.idle()
        APP.processEvents()
        self.assertEqual(got, [{"rows": [], "more": False}])

    def test_old_server_reads_local(self):
        self.start()
        self.cloud.my_log_old = True
        self.ctl.pull()
        self.idle()
        res = self.load()
        self.assertEqual((res["source"], res["why"], len(res["rows"])), ("local", "old", 1))


class HistoryTabTest(ShotCase):
    """뽑기 창 '이력' 탭 (offscreen). 창 테스트는 로그인하지 않으므로 이 컴퓨터 이력, 서버 쪽은 가짜 서비스로"""

    def open_tab(self, gems=200):
        farm = new_farm()
        farm["gems"] = gems
        self.write_save(0, {"auto_update": False}, farm)
        win = self.make_window()
        win.show()
        win.open_gacha()
        g = win.gacha_win
        return win, g

    def texts(self, g):
        return [lb.text() for lb in g.scroll.widget().findChildren(QLabel)]

    def test_local_history_after_pulls(self):
        win, g = self.open_tab()
        g.select_tab(GACHA_TABS.index("이력"))
        APP.processEvents()
        self.assertIn(V.HIST_EMPTY, self.texts(g))
        self.assertIn(V.SOURCE_LOCAL, self.texts(g))
        g.select_tab(GACHA_TABS.index("뽑기"))
        g.do_pull()
        g.do_multi_pull()
        APP.processEvents()
        g.select_tab(GACHA_TABS.index("이력"))
        APP.processEvents()
        texts = self.texts(g)
        self.assertIn(V.SOURCE_LOCAL, texts)
        self.assertIn(V.WHY_TEXT["login"], texts)
        heads = [t for t in texts if " · 보석 " in t and ("1회" in t or "10연속" in t)]
        self.assertEqual(len(heads), 2)
        self.assertIn("10연속", heads[0])                                             # 최근 것이 위
        self.assertTrue(os.path.exists(os.path.join(self.dir, N.HISTORY_FILE)))
        self.shot(g, "history_local")

    def test_server_history_paging_and_refresh(self):
        win, g = self.open_tab()

        def row(i):
            d = N.gacha_data([{"kind": "coin", "amount": i}], 5)[0]
            return N.history_row(T0 + i, d, cid=f"e0000000-0000-0000-0000-{i:012d}", device_id="dev-x", device_name="노트북", rid=i)

        class FakeLog:
            def __init__(self):
                self.loads = 0
                self.mores = []

            def my_device(self):
                return "dev-me"

            def load_history(self, done):
                self.loads += 1
                self.pending = done                                                   # 스레드 답을 흉내: 나중에 부름

            def more_history(self, before, done):
                self.mores.append(before)
                rows = [row(i) for i in range(before - 1, max(before - 51, 0), -1)]
                done({"rows": rows, "more": False})

        fake = FakeLog()
        self.addCleanup(setattr, win.ctl, "game_log", win.ctl.game_log)             # 창을 닫기 전에 진짜 서비스로 되돌림
        win.ctl.game_log = fake
        g.select_tab(GACHA_TABS.index("이력"))
        APP.processEvents()
        self.assertEqual(fake.loads, 1)
        self.assertIn(V.HIST_LOADING, self.texts(g))
        self.assertFalse(g.hist_refresh_btn.isEnabled())
        fake.pending({"source": "server", "rows": [row(i) for i in range(120, 0, -1)][:60], "more": True, "why": None})
        APP.processEvents()
        texts = self.texts(g)
        self.assertIn(V.SOURCE_SERVER, texts)
        self.assertIn("노트북에서 뽑음", texts)
        self.assertEqual(sum(1 for t in texts if t == "코인 +120"), 1)
        self.assertNotIn("코인 +70", texts)                                           # 처음에는 50줄만
        g.show_more()                                                                 # 받아 둔 나머지 10줄
        APP.processEvents()
        self.assertIn("코인 +61", self.texts(g))
        self.assertEqual(fake.mores, [])
        g.show_more()                                                                 # 다 보였으니 서버 다음 쪽
        APP.processEvents()
        self.assertEqual(fake.mores, [61])
        self.assertIn("코인 +11", self.texts(g))
        self.assertIsNone(g.hist_more_btn)                                            # 더 없음
        self.shot(g, "history_server")
        g.reload_history()                                                            # 새로 고침: 다시 받음
        self.assertEqual(fake.loads, 2)
        late = fake.pending
        g.select_tab(GACHA_TABS.index("뽑기"))
        g.select_tab(GACHA_TABS.index("이력"))                                        # 탭을 다시 열면 또 받음
        self.assertEqual(fake.loads, 3)
        late({"source": "server", "rows": [row(1)], "more": False, "why": None})     # 늦게 온 예전 답은 버림
        self.assertIsNone(g.hist)


if __name__ == "__main__":
    unittest.main()
