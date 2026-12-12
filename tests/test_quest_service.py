"""일일 퀘스트·도전과제 받기 (ui/quest.py 의 QuestService, net/quest.py) 테스트. 설계 docs/plans/2026-12-08-일일-퀘스트와-도전과제.md 7절 3단계:
받기 순서(올림 → quest_claim → 보석·번호 → 저장 → 올림 → quest_ack), 3과 5 사이에 꺼짐(번호 없음: 되살려 넣음), 5와 6 사이에 꺼짐
(번호 있음: ack 만), 올리기 실패(받지 않음), 로그인 안 함(서버에 묻지 않음), 같이 치는 기기(막힘), 예전 앱처럼 quest 칸이 빠진 농장으로
다시 받기 → 서버가 거절, 예전 서버(퀘스트 함수 없음), 날짜가 바뀜(quest_day), 설정 캐시·PetSync 받기.
가짜 서버(online_fake.FakeCloud)와 임시 저장 폴더만 씁니다. 화면 없이(offscreen) 돕니다."""
import copy
import os
import tempfile
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import closed_url
from online_fake import err
from test_online_service import OnlineCase
from test_policy import PolicySyncCase
from test_window import APP

from ssalmeok.core.balance.crops import CROPS, CROP_BY_NAME  # noqa: E402
from ssalmeok.core.balance.quests import DEFAULT_QUESTS, QUEST_KEY_BASE  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.core.quest import clean_config  # noqa: E402
from ssalmeok.net import quest as NQ  # noqa: E402
from ssalmeok.net.client import ApiError  # noqa: E402
from ssalmeok.ui import quest as UQ  # noqa: E402
from ssalmeok.view import quests as V  # noqa: E402
from ssalmeok.view.online import SYNCED  # noqa: E402


def wait_until(cond, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    return False


class QuestCase(OnlineCase):
    def service(self, uid="u1", farm=None, total=0):
        """로그인(uid 가 있으면 기억한 로그인으로 되살림)해 동기화를 마친 Controller + OnlineService + QuestService"""
        if uid and uid not in self.cloud.users:
            self.cloud.add_user(uid, "쌀먹왕")
        svc = self.make(total=total, farm=farm, token=f"ref-{uid}" if uid else None)
        svc.start()
        self.idle()
        self.assertEqual(svc.logged_in, bool(uid))
        if uid:
            self.assertEqual(svc.status, SYNCED)
            self.assertTrue(svc.started)
        self.q = self.ctl.start_quest(self.dir)
        self.addCleanup(self.q.timer.stop)
        self.settle()
        return self.q

    def settle(self):
        """퀘스트 일(서버 읽기·받기·되살리기)이 다 끝날 때까지"""
        APP.processEvents()
        self.assertTrue(wait_until(lambda: self.svc.jobs == 0 and not self.q.busy and not self.q.loading
                                   and not self.q._settling), "퀘스트 일이 끝나지 않았어요")
        self.idle()

    def quest_calls(self):
        return [c[0] for c in self.cloud.quest_calls]

    def rpc_paths(self):
        """서버가 받은 요청 차례 (퀘스트 RPC 이름과 기록 올리기 'saves')"""
        out = []
        for r in self.cloud.srv.requests:
            if r.path.startswith("/rest/v1/rpc/quest_"):
                out.append(r.path.rsplit("/", 1)[-1])
            elif r.path == "/rest/v1/saves" and r.method in ("POST", "PATCH"):
                out.append("saves")
        return out

    def server_farm(self, uid="u1"):
        return self.cloud.users[uid]["save"]["farm"]


class ClaimTest(QuestCase):
    def test_claim_order_and_ack_after_upload(self):
        q = self.service()
        self.assertTrue(q.loaded())
        self.assertIn("login", q.ready()[0])
        self.assertTrue(q.badge())
        gems = self.ctl.game.gems
        before = len(self.rpc_paths())
        self.assertTrue(q.claim(daily=["login"], ach=[]))
        self.settle()
        self.assertEqual(self.ctl.game.gems, gems + 1)
        key = QUEST_KEY_BASE + 1
        self.assertIn(key, self.ctl.game.farm["arcade"]["claimed"])
        seq = self.rpc_paths()[before:]
        # 올림(오늘 날짜가 든 농장) → 받기 → 올림(번호가 든 농장) → 알림 → 다시 읽기
        self.assertEqual(seq[seq.index("quest_claim") - 1], "saves")
        self.assertLess(seq.index("quest_claim"), seq.index("quest_ack"))
        self.assertIn("saves", seq[seq.index("quest_claim"):seq.index("quest_ack")])
        self.assertIn(key, self.server_farm()["arcade"]["claimed"])       # 알리기 전에 번호가 서버 기록에 들어감
        self.assertIsNotNone(self.cloud.quest_grants[0]["delivered_at"])
        self.assertEqual(self.read_save()["farm"]["gems"], gems + 1)      # 저장됨
        self.assertEqual(q.notice, V.bonus_text(1))
        self.assertNotIn("login", q.ready()[0])
        self.assertEqual(q.lines()[0][0][3], V.CLAIMED)

    def test_claim_all_daily_and_achievements_one_grant(self):
        farm = new_farm()
        farm["animals"] = {f"a{i}": 1 for i in range(25)}                 # 동물 모음 10마리 단계 둘
        q = self.service(farm=farm)
        d, a = q.ready()
        self.assertIn("login", d)
        self.assertIn("animals", a)
        gems = self.ctl.game.gems
        self.assertTrue(q.claim())
        self.settle()
        self.assertEqual(len(self.cloud.quest_grants), 1)                 # [모두 받기]는 한 번에 grant 하나
        grant = self.cloud.quest_grants[0]
        self.assertEqual(grant["detail"]["ach"]["animals"], [0, 20])
        self.assertEqual(self.ctl.game.gems, gems + grant["gems"])
        self.assertEqual(q.upto()["animals"], 20)
        self.assertEqual(q.ready(), ([], []))
        self.assertFalse(q.badge())

    def test_claim_one_achievement_stage_at_a_time(self):
        """[수령]은 한 단계씩: 3단계가 쌓였으면 세 번 눌러야 다 받음 (이슈 #207)"""
        farm = new_farm()
        farm["animals"] = {f"a{i}": 1 for i in range(35)}                 # 동물 모음 10마리 단계 셋
        q = self.service(farm=farm)
        row = next(r for r in q.achievements() if r["id"] == "animals")
        self.assertEqual((row["ready"], row["gems"], row["gems_all"]), (3, 5, 15))
        self.assertEqual(next(ln for ln in q.lines()[1] if ln[0] == "animals")[2], "보석 5개 · 받을 단계 3")
        gems = self.ctl.game.gems
        for n in (1, 2, 3):
            self.assertTrue(q.claim(daily=[], ach=["animals"]))
            self.settle()
            self.assertEqual(q.upto()["animals"], 10 * n)
            self.assertEqual(self.ctl.game.gems, gems + 5 * n)
        self.assertEqual([g["gems"] for g in self.cloud.quest_grants], [5, 5, 5])
        self.assertEqual([g["detail"]["ach"]["animals"] for g in self.cloud.quest_grants], [[0, 10], [10, 20], [20, 30]])
        sent = [c[2] for c in self.cloud.quest_calls if c[0] == "claim"]
        self.assertTrue(all("p_all" not in b for b in sent))              # [수령]은 p_all 을 보내지 않음
        self.assertNotIn("animals", q.ready()[1])
        self.assertFalse(q.claim(daily=[], ach=["animals"]))

    def test_claim_all_whole_sends_p_all(self):
        """[모두 받기](창의 claim_all 은 whole=True): 쌓인 단계를 모두 한 번에"""
        farm = new_farm()
        farm["animals"] = {f"a{i}": 1 for i in range(35)}
        q = self.service(farm=farm)
        self.assertTrue(q.claim(daily=[], ach=["animals"], whole=True))
        self.settle()
        self.assertEqual(q.upto()["animals"], 30)
        self.assertEqual(self.cloud.quest_grants[0]["gems"], 15)
        self.assertIs([c[2] for c in self.cloud.quest_calls if c[0] == "claim"][-1].get("p_all"), True)

    def test_claim_all_on_old_server_retries_without_p_all(self):
        """p_all 을 모르는 예전 서버(늘 쌓인 단계 모두): 함수를 못 찾으면 p_all 없이 다시 보냄"""
        self.cloud.quest_stage_old = True
        farm = new_farm()
        farm["animals"] = {f"a{i}": 1 for i in range(35)}
        q = self.service(farm=farm)
        self.assertTrue(q.claim(daily=[], ach=["animals"], whole=True))
        self.settle()
        self.assertEqual(q.upto()["animals"], 30)
        self.assertEqual(len(self.cloud.quest_grants), 1)
        sent = [c[2] for c in self.cloud.quest_calls if c[0] == "claim"]
        self.assertEqual(["p_all" in b for b in sent], [True, False])

    def test_crop_max_sends_progress_hint(self):
        """만렙 찍은 작물 개수: 앱이 센 수를 p_progress 로 보내고 서버는 작은 쪽"""
        farm = new_farm()
        names = [c["name"] for c in CROPS[:2]]
        farm["crops"] = [{"id": n, "level": len(CROP_BY_NAME[n]["levels"]), "stage": 0, "progress": 0.0} for n in names]
        q = self.service(farm=farm)
        self.assertIn("crop_max", q.ready()[1])
        self.assertTrue(q.claim(daily=[], ach=["crop_max"]))
        self.settle()
        body = [c[2] for c in self.cloud.quest_calls if c[0] == "claim"][-1]
        self.assertEqual(body["p_progress"], {"crop_max": 2})
        self.assertEqual(q.upto()["crop_max"], 1)
        self.assertEqual(self.cloud.quest_grants[-1]["gems"], 10)

    def test_not_logged_in_asks_nothing(self):
        q = self.service(uid=None)
        rows = q.lines()[0]
        self.assertEqual(next(r for r in rows if r[0] == "login")[3], V.WAIT)     # 로그인 안 함: 진행도 0/1
        self.assertFalse(q.badge())
        self.assertFalse(q.claim(daily=["login"], ach=[]))
        self.assertEqual(q.notice, V.LOGIN_HINT)
        self.settle()
        self.assertEqual(self.cloud.quest_calls, [])
        self.assertEqual([r.path for r in self.cloud.srv.requests if "/rpc/quest_" in r.path], [])

    def test_not_logged_in_done_row_shows_login(self):
        farm = new_farm()
        q = self.service(uid=None, farm=farm)
        self.ctl.game.quest_roll()
        self.ctl.game.farm["quest"]["n"]["gacha"] = 1
        row = next(r for r in q.lines()[0] if r[0] == "gacha")
        self.assertEqual(row[1:], ("뽑기 1회 하기 (1/1)", "보석 5개", V.LOGIN))

    def test_helper_device_is_blocked(self):
        q = self.service()
        blocked = []
        self.ctl.blocked.connect(blocked.append)
        self.svc.helping = True
        self.assertFalse(q.badge())                                       # 같이 치는 기기: 빨간 점 없음
        self.assertFalse(q.claim(daily=["login"], ach=[]))
        self.settle()
        self.assertTrue(blocked)                                          # [여기를 주 기기로] 상자
        self.assertNotIn("claim", self.quest_calls())
        self.svc.helping = False

    def test_upload_failure_does_not_claim(self):
        q = self.service()
        gems = self.ctl.game.gems
        self.ctl.game.earn_coins(5)                                       # 올릴 것이 생김
        self.ctl.unsaved = True
        client = self.svc.client
        client.url, client.retries = closed_url(), 0
        self.assertTrue(q.claim(daily=["login"], ach=[]))
        self.settle()
        client.url = self.cloud.url
        self.assertEqual(q.notice, V.UPLOAD_FAILED)
        self.assertNotIn("claim", self.quest_calls())
        self.assertEqual(self.ctl.game.gems, gems)
        self.assertEqual(self.cloud.quest_grants, [])

    def test_day_changed_refreshes(self):
        q = self.service()
        self.cloud.quest_fail["claim"] = err("quest_day")
        n = self.quest_calls().count("state")
        self.assertTrue(q.claim(daily=["login"], ach=[]))
        self.settle()
        self.assertEqual(q.notice, V.DAY_CHANGED)
        self.assertGreater(self.quest_calls().count("state"), n)          # 진행도를 새로 그림

    def test_refused_text(self):
        q = self.service()
        q.state["daily"] = {}                                             # 앱은 아직 안 받은 줄 앎
        self.cloud.quest_daily[("u1", "login", self.cloud.quest_today())] = {"gems": 1, "grant_id": None,
                                                                            "claimed_at": time.time()}
        self.assertTrue(q.claim(daily=["login"], ach=[]))
        self.settle()
        self.assertEqual(q.notice, V.refused_text([{"id": "login", "why": "claimed"}]))
        self.assertEqual(self.cloud.quest_grants, [])


class RestoreTest(QuestCase):
    def test_crash_between_claim_and_save_restores(self):
        """3과 5 사이에 꺼짐: 서버에는 grant 가 있고 농장에는 번호가 없음 -> 다음에 읽을 때 넣고 올린 뒤 알림"""
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.quest_grants.append({"id": 7, "user_id": "u1", "gems": 12, "detail": {}, "delivered_at": None})
        q = self.service()
        self.assertIn(QUEST_KEY_BASE + 7, self.ctl.game.farm["arcade"]["claimed"])
        self.assertEqual(self.ctl.game.gems, 12)
        self.assertIn(QUEST_KEY_BASE + 7, self.server_farm()["arcade"]["claimed"])
        self.assertIsNotNone(self.cloud.quest_grants[0]["delivered_at"])
        self.assertIn(V.RESTORED, q.notice)

    def test_crash_between_save_and_ack_only_acks(self):
        """5와 6 사이에 꺼짐: 농장에 번호가 있음 -> 보석을 다시 넣지 않고 알리기만"""
        farm = new_farm()
        farm["gems"] = 30
        farm["arcade"]["claimed"] = [QUEST_KEY_BASE + 7]
        self.cloud.add_user("u1", "쌀먹왕")
        self.cloud.quest_grants.append({"id": 7, "user_id": "u1", "gems": 12, "detail": {}, "delivered_at": None})
        self.service(farm=farm)
        self.assertEqual(self.ctl.game.gems, 30)
        self.assertIsNotNone(self.cloud.quest_grants[0]["delivered_at"])

    def test_helper_does_not_restore(self):
        self.cloud.add_user("u1", "쌀먹왕")
        q = self.service()
        self.svc.helping = True
        self.cloud.quest_grants.append({"id": 3, "user_id": "u1", "gems": 5, "detail": {}, "delivered_at": None})
        gems = self.ctl.game.gems
        q.refresh()
        self.settle()
        self.assertEqual(self.ctl.game.gems, gems)
        self.assertIsNone(self.cloud.quest_grants[0]["delivered_at"])
        self.svc.helping = False


class ServerRuleTest(QuestCase):
    def test_old_app_farm_without_quest_is_refused(self):
        """예전 앱이 quest 칸을 지운 농장을 올림: 오늘 받은 일일을 다시 받으려 하면 서버가 날짜로 거절, 도전과제는 받은 데까지로 거절"""
        farm = new_farm()
        farm["animals"] = {f"a{i}": 1 for i in range(10)}
        q = self.service(farm=farm)
        self.ctl.game.quest_roll()
        self.ctl.game.farm["quest"]["n"]["gacha"] = 1
        self.assertTrue(q.claim())
        self.settle()
        self.assertEqual(len(self.cloud.quest_grants), 1)
        old = copy.deepcopy(self.server_farm())
        old.pop("quest")                                                  # 예전 앱이 올린 농장
        self.cloud.users["u1"]["save"]["farm"] = old
        api = NQ.Quests(self.svc.client, self.svc.auth)
        with self.assertRaises(ApiError) as cm:
            api.claim(["gacha", "login"], [])
        self.assertTrue(cm.exception.matches("quest_day"))
        got = api.claim([], ["animals"])
        self.assertIsNone(got["grant"])
        self.assertEqual(got["refused"], [{"id": "animals", "why": "not_done"}])
        self.assertEqual(len(self.cloud.quest_grants), 1)

    def test_old_server_without_quests(self):
        self.cloud.drop_quests()
        q = self.service()
        self.assertTrue(q.missing)
        self.assertFalse(q.loaded())
        self.assertFalse(q.badge())
        self.assertFalse(q.claim(daily=["login"], ach=[]))
        self.assertEqual(q.notice, V.MISSING)


class ConfigTest(QuestCase):
    def test_cache_and_reload(self):
        q = self.service(uid=None)
        self.assertEqual(q.cfg, clean_config(None))
        cfg = copy.deepcopy(DEFAULT_QUESTS)
        cfg["daily"][0]["gems"] = 9
        self.assertTrue(NQ.save_cache(self.dir, cfg))
        seen = []
        q.changed.connect(lambda: seen.append(1))
        q.reload_config()
        self.assertEqual(q.cfg["daily"][0]["gems"], 9)
        self.assertEqual(seen, [1])
        self.assertEqual(q.lines()[0][0][2], "보석 9개")

    def test_cache_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(NQ.load_cache(d))
            self.assertTrue(NQ.save_cache(os.path.join(d, "새 폴더"), DEFAULT_QUESTS))
            self.assertEqual(NQ.load_cache(os.path.join(d, "새 폴더")), clean_config(DEFAULT_QUESTS))
            with open(os.path.join(d, NQ.CACHE_NAME), "w", encoding="utf-8") as f:
                f.write("{깨짐")
            self.assertIsNone(NQ.load_cache(d))


class NetCleanTest(unittest.TestCase):
    def test_clean_state(self):
        got = NQ.clean_state({"now": "2026-12-08T00:00:00+00:00", "day": "2026-12-08", "daily": {"login": "t", 3: "x"},
                              "ach": {"animals": "20", "bad": -1, "keys": True}, "arcade_today": 2,
                              "pending": [{"id": 4, "gems": 7}, {"id": 0, "gems": 1}, {"id": "5", "gems": "2"}, "x"]})
        self.assertEqual(got["daily"], {"login": "t"})
        self.assertEqual(got["ach"], {"animals": 20})
        self.assertEqual(got["pending"], [{"id": 4, "gems": 7}, {"id": 5, "gems": 2}])
        self.assertEqual(got["arcade_today"], 2)
        with self.assertRaises(NQ.QuestError):
            NQ.clean_state("<html>")

    def test_clean_claim(self):
        got = NQ.clean_claim({"grant": {"id": 3, "gems": 10}, "done": ["login", 5],
                              "refused": [{"id": "x", "why": "odd"}, {"why": "claimed"}]})
        self.assertEqual(got, {"grant": {"id": 3, "gems": 10}, "done": ["login"], "refused": [{"id": "x", "why": "unknown"}]})
        self.assertIsNone(NQ.clean_claim({"grant": None})["grant"])
        with self.assertRaises(NQ.QuestError):
            NQ.clean_claim({"grant": {"id": 0, "gems": 1}})

    def test_key(self):
        self.assertEqual(NQ.key_of(5), 2 * 10 ** 12 + 5)


class ViewTextTest(unittest.TestCase):
    def test_lines(self):
        row = {"id": "login", "name": "로그인하기", "target": 1, "gems": 1, "progress": 0, "claimed": False, "ready": False}
        self.assertEqual(V.daily_line(row), ("login", "로그인하기 (0/1)", "보석 1개", V.WAIT))
        self.assertEqual(V.daily_line(dict(row, progress=1, ready=True))[3], V.READY)
        self.assertEqual(V.daily_line(dict(row, progress=1, claimed=True))[3], V.CLAIMED)
        keys = {"id": "keys1", "name": "타자치기 (1)", "target": 10000, "gems": 10, "progress": 3201, "claimed": False,
                "ready": False}
        self.assertEqual(V.daily_line(keys)[1], "타자치기 (1) (3,201/10,000)")
        ach = {"id": "animals", "name": "동물 모음", "stage": 2, "next": 20, "progress": 10, "ready": 0, "gems": 0, "done": False}
        self.assertEqual(V.ach_line(ach, 5), ("animals", "동물 모음(2) (10/20)", "보석 5개", V.WAIT))
        self.assertEqual(V.ach_line(dict(ach, stage=1, ready=2, gems=5, progress=25), 5)[2:], ("보석 5개 · 받을 단계 2", V.READY))
        self.assertEqual(V.ach_line(dict(ach, stage=2, ready=1, gems=5, progress=25), 5)[2:], ("보석 5개", V.READY))
        self.assertEqual(V.ach_line(dict(ach, done=True, name="자동 수확을 구매함"), 20)[1:3],
                         ("자동 수확을 구매함 (완료)", "보석 20개"))
        self.assertEqual(V.ach_line(dict(ach, ready=1), 5, logged_in=False)[3], V.LOGIN)
        self.assertEqual(V.refused_text([]), "")
        self.assertEqual(V.refused_text([{"id": "a", "why": "claimed"}, {"id": "b", "why": "claimed"}]),
                         "2개는 받지 못했어요 (이미 받음).")


class PetSyncQuestTest(PolicySyncCase):
    def test_full_fetch_saves_quests_and_reloads(self):
        ctl = self.controller()
        quest = mock.Mock()
        ctl.quest = quest
        self.cloud.quests = clean_config(dict(DEFAULT_QUESTS, daily=[dict(DEFAULT_QUESTS["daily"][0], gems=3)]))
        s = self.sync(ctl)
        s.check_now()
        self.wait(s)
        APP.processEvents()
        self.assertEqual(NQ.load_cache(self.tmp.name)["daily"][0]["gems"], 3)
        quest.reload_config.assert_called_once()
        self.assertEqual(s.version, self.cloud.policy_version)
        s.check_now()                                                    # 같은 설정이면 다시 부르지 않음
        self.wait(s)
        APP.processEvents()
        quest.reload_config.assert_called_once()

    def test_failed_quests_keeps_version_unknown(self):
        self.cloud.quest_fail["config"] = (500, {"message": "흉내"})
        s = self.sync()
        s.check_now()
        self.wait(s)
        self.assertIsNone(s.version)

    def test_old_server_without_quests(self):
        self.cloud.drop_quests()
        s = self.sync()
        s.check_now()
        self.wait(s)
        self.assertEqual(s.version, self.cloud.policy_version)
        self.assertIsNone(NQ.load_cache(self.tmp.name))


class ControllerBonusTest(QuestCase):
    def test_quest_bonus_once_and_logged(self):
        self.service(uid=None)
        log = mock.Mock()
        self.ctl.game_log = log
        gems = self.ctl.game.gems
        self.assertEqual(self.ctl.quest_bonus(4, 6, {"daily": ["login"], "ach": {"animals": [0, 10]}}), (True, True))
        self.assertEqual(self.ctl.quest_bonus(4, 6), (False, True))       # 같은 번호는 한 번만
        self.assertEqual(self.ctl.game.gems, gems + 6)
        log.record.assert_called_once_with("quest", {"grant": 4, "gems": 6, "gems_bal": [gems, gems + 6],
                                                     "daily": ["login"], "ach": {"animals": [0, 10]}})
        self.ctl.game_log = None


if __name__ == "__main__":
    unittest.main()
