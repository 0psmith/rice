"""관리자 전체 초기화와 배율의 앱 쪽 테스트 (화면 없이, 가짜 서버 online_fake.FakeCloud). 초기화 번호는 예전 시즌 기계 그대로라
코드 이름에 season 이 남아 있습니다 (docs/adr/0007-전체-초기화.md):
- 로그인한 동기화: 초기화 뒤 켜기, 올리기 거절 -> 새 농장 -> 한 번 다시, 지난 번호 서버 기록 받기, 초기화 백업(덮어쓰지 않음),
  안내는 한 번, 로그인하지 않으면 그대로, 같이 치는 기기는 건드리지 않음, 서버 펫 확인이 알려 준 새 번호,
  서버 전체 초기화(admin_full_reset 흉내: saves 행도 새 농장으로) 뒤 켜 있던 앱·다시 켠 앱.
- 서버 펫 확인(ui/pet_sync.py)이 배율·초기화 번호를 같이 받아 rates.json 에 두고, 켤 때 바로 씀. 오프라인이면 조용히.
- 상단 바의 배율 표시, 초기화 알림 상자 (환경 변수 SSALMEOK_SHOTS 에 폴더를 주면 그림을 저장, 예: .ai/admin).
진짜 저장 폴더와 네트워크는 쓰지 않습니다."""
import copy
import glob
import os
import tempfile
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from net_fake import closed_url
from online_fake import KEY, FakeCloud, iso
from test_online_service import OnlineCase
from test_window import APP, WindowCase

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.core.balance.rates import DEFAULT_RATES  # noqa: E402
from ssalmeok.core.farm import clean_farm, new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.net import game as net_game  # noqa: E402
from ssalmeok.net import sync as S  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.net.pets import PetCache  # noqa: E402
from ssalmeok.storage.save import parse_import  # noqa: E402
from ssalmeok.ui import pet_sync  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.ui.online import RESET_NOTICE  # noqa: E402
from ssalmeok.view.online import HELPER, OFF, OFFLINE, SYNCED  # noqa: E402

SHOTS = os.environ.get("SSALMEOK_SHOTS")
if SHOTS:                                   # 그림으로 볼 때만: offscreen 에는 한글·그림 글자 글꼴이 없어 직접 등록
    from PySide6.QtGui import QFontDatabase
    for _name in ("malgun.ttf", "malgunbd.ttf", "seguiemj.ttf"):
        _path = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", _name)
        if os.path.exists(_path):
            QFontDatabase.addApplicationFont(_path)


def shot(widget, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        widget.grab().save(os.path.join(SHOTS, name))


def played_farm(season=1):
    """초기화 전까지 키운 농장: 코인·경험치·자동 수확·작물 성장, 동물·보석·스킨 (초기화하면 모두 처음으로)"""
    f = new_farm()
    f.update(coins=777, exp=5000, gems=42, auto=True, animals={"cat": 2}, animal_on=["cat"],
             skins=["green", "pink"], skin="pink", season=season)
    f["crops"][0].update(level=2, stage=2, progress=5.0)
    return f


PLAYED_NOTICE = RESET_NOTICE


class SeasonAsker:
    """FakeAsker + 초기화 알림"""

    def __init__(self):
        self.conflicts = []
        self.blocked = []
        self.seasons = []

    def conflict(self, local, server, save_dir):
        self.conflicts.append((local, server))
        return None

    def helper_blocked(self, text):
        self.blocked.append(text)
        return False

    def season_started(self, text):
        self.seasons.append(text)


class SeasonSyncTest(OnlineCase):
    def make(self, total=0, farm=None, token=None, client=None, asker=None):
        return super().make(total, farm, token, client, asker or SeasonAsker())

    def backups(self):
        return sorted(os.path.basename(p) for p in glob.glob(os.path.join(self.dir, "data.json.season-*")))

    def start_synced(self, total=5000, farm=None):
        """번호 1 에 로그인해 서버와 맞춘 상태 (이 기기가 주 기기)"""
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(total=total, farm=farm or played_farm(), token="ref-u1")
        svc.start()
        self.idle()
        self.assertEqual(svc.status, SYNCED)
        self.assertEqual(self.cloud.users["u1"]["save"]["season"], 1)
        return svc

    def restart(self):
        """앱을 다시 켬 (같은 저장 폴더, 지금 기록 그대로)"""
        total, farm = self.ctl.snapshot()
        self.svc.shutdown(0.1)
        self.__dict__.setdefault("_kept", []).append((self.ctl, self.svc))     # 앞 앱을 붙잡아 둠 (정리 때 타이머가 지워져 있지 않게)
        svc = self.make(total=total, farm=farm, token="ref-u1")
        svc.start()
        self.idle()
        return svc

    def assert_reset(self, season=2):
        """화면·저장·서버 기록이 모두 아무것도 남지 않은 새 농장 (이슈 #219)"""
        g = self.ctl.game
        self.assertEqual((g.total, g.exp, g.farm["coins"], g.farm["auto"]), (0, 0, 0, False))
        self.assertEqual(g.farm["crops"], new_farm()["crops"])
        self.assertEqual((g.gems, g.farm["animals"], g.farm["animal_on"], g.farm["skin"]), (0, {}, [], "green"))
        self.assertEqual(g.farm["season"], season)
        self.assertNotIn("prestige", g.farm)
        row = self.cloud.users["u1"]["save"]
        rf = clean_farm(row["farm"])            # 서버 초기화가 남긴 {season} 농장은 받아서 쓸 뿐 다시 올리지 않을 수 있음
        self.assertEqual((row["season"], row["total"], rf["season"], rf["coins"], rf["gems"], rf["animals"]),
                         (season, 0, season, 0, 0, {}))

    def test_start_after_reset_number_backs_up_and_notices_once(self):
        self.start_synced()
        self.cloud.start_season("겨울")
        svc = self.restart()
        self.assertEqual(svc.status, SYNCED)
        self.assert_reset()
        self.assertEqual(self.backups(), ["data.json.season-1.bak"])
        with open(os.path.join(self.dir, "data.json.season-1.bak"), encoding="utf-8") as f:
            total, _, farm = parse_import(f.read())           # 불러오기로 다시 쓸 수 있는 초기화 전 기록
        self.assertEqual((total, farm["coins"], farm["season"]), (5000, 777, 1))
        self.assertTrue(svc.notice.startswith(RESET_NOTICE))
        self.assertIn("data.json.season-1.bak", svc.notice)
        self.assertEqual(self.asker.seasons, [PLAYED_NOTICE])
        self.assertEqual(self.cloud.season_refusals, [])     # 올리기 전에 알아서 바꿈 (거절당하지 않음)
        saved = self.read_save()                              # 이 컴퓨터 저장 파일도 새 번호
        self.assertEqual((saved["total"], saved["farm"]["season"]), (0, 2))
        # 다시 켜도: 백업·안내를 또 하지 않음
        svc = self.restart()
        self.assertEqual(self.backups(), ["data.json.season-1.bak"])
        self.assertEqual(svc.notice, "")
        self.assertEqual(self.asker.seasons, [])

    def test_upload_refused_resets_and_retries_once(self):
        svc = self.start_synced()
        self.cloud.start_season()
        self.ctl.game.count_presses(10)
        self.ctl.unsaved = True
        svc.periodic()
        self.idle()
        self.assertEqual(len(self.cloud.season_refusals), 1)     # 한 번 거절 -> 켤 때 판단 -> 새 번호로 올림
        self.assertEqual(svc.status, SYNCED)
        self.assert_reset()
        self.assertEqual(self.backups(), ["data.json.season-1.bak"])
        self.assertEqual(self.asker.seasons, [PLAYED_NOTICE])
        self.assertEqual(svc._season_tries, 0)

    def test_refused_twice_stops(self):
        svc = self.start_synced()
        self.cloud.start_season()
        with mock.patch.object(self.cloud, "_season_guard",
                               side_effect=lambda uid, new, old=None: (400, {"code": "P0001", "message": "season_changed",
                                                                            "details": "2"})):
            self.ctl.game.count_presses(10)
            self.ctl.unsaved = True
            svc.periodic()
            self.idle()
        self.assertEqual(svc.status, OFFLINE)                    # 끝없이 다시 하지 않음
        self.assertIn("초기화", svc.error)
        self.assertEqual(svc._season_tries, 1)

    def test_backup_never_overwritten(self):
        self.start_synced()
        os.makedirs(self.dir, exist_ok=True)
        old = os.path.join(self.dir, "data.json.season-1.bak")
        with open(old, "w", encoding="utf-8") as f:
            f.write("그대로")
        self.cloud.start_season()
        self.restart()
        self.assertEqual(self.backups(), ["data.json.season-1-2.bak", "data.json.season-1.bak"])
        with open(old, encoding="utf-8") as f:
            self.assertEqual(f.read(), "그대로")

    def test_download_old_season_server_record(self):
        """이 기기에서 처음 로그인(빈 기록), 서버에는 오래 안 켠 지난 번호 기록: 새 농장으로 받고 서버도 새 번호로"""
        self.cloud.add_user("u1", "쌀먹왕", save={"user_id": "u1", "total": 5000, "farm": played_farm(), "level": 9,
                                                  "app_version": "2.3", "device_id": "old-pc", "device_name": "옛 PC",
                                                  "updated_at": iso(time.time() - 86400 * 30), "season": 1})
        self.cloud.start_season()
        svc = self.make(total=0, farm=new_farm(), token="ref-u1")
        svc.start()
        self.idle()
        self.assertEqual(svc.status, SYNCED)
        self.assert_reset()
        self.assertEqual(self.backups(), [])                    # 이 컴퓨터 기록은 비어 있었음: 남길 것 없음
        self.assertEqual(self.asker.seasons, [PLAYED_NOTICE])   # 받은 기록이 새 농장으로 바뀜

    def test_new_account_keeps_offline_progress(self):
        """로그인 전에 혼자 하던 새 사용자 (서버 기록 없음): 초기화하지 않고 번호만 지금 번호로"""
        self.cloud.start_season()
        self.cloud.add_user("u1", "쌀먹왕")
        svc = self.make(total=5000, farm=played_farm(), token="ref-u1")
        svc.start()
        self.idle()
        g = self.ctl.game
        self.assertEqual((g.total, g.farm["coins"], g.farm["season"]), (5000, 777, 2))
        row = self.cloud.users["u1"]["save"]
        self.assertEqual((row["season"], row["total"]), (2, 5000))
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.asker.seasons, [])
        self.assertEqual(svc.status, SYNCED)

    def test_not_logged_in_untouched(self):
        self.cloud.start_season()
        svc = self.make(total=5000, farm=played_farm())
        svc.start()
        self.idle()
        self.assertEqual(svc.status, OFF)
        g = self.ctl.game
        self.assertEqual((g.total, g.farm["coins"], g.farm["season"]), (5000, 777, 1))
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.cloud.srv.requests, [])
        svc.season_seen(2)                                      # 서버 펫 확인이 새 번호를 알려도 그대로
        self.idle()
        self.assertEqual(self.ctl.game.total, 5000)

    def test_helper_is_not_reset(self):
        """다른 기기가 주 기기로 켜 있음: 같이 치기로 켜지고, 이 컴퓨터 기록을 번호 때문에 초기화하지 않음 (주 기기가 바꿈)"""
        self.cloud.add_user("u1", "쌀먹왕", save={"user_id": "u1", "total": 900, "farm": played_farm(), "level": 9,
                                                  "app_version": "2.3", "device_id": "main-pc", "device_name": "본체",
                                                  "updated_at": iso(), "season": 1})
        self.cloud.start_season()
        svc = self.make(total=0, farm=new_farm(), token="ref-u1")
        svc.start()
        self.idle()
        self.assertTrue(svc.helping)
        self.assertEqual(svc.status, HELPER)
        self.assertEqual(self.ctl.game.total, 900)              # 서버 기록(공유 농장)을 그대로 보여 줌
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.asker.seasons, [])
        self.assertEqual(self.cloud.season_refusals, [])

    def test_season_seen_from_pet_sync(self):
        svc = self.start_synced()
        self.cloud.start_season()
        self.ctl.set_server_season({"id": 2, "name": "시즌 2", "started_at": ""})
        self.idle()
        self.assert_reset()
        self.assertEqual(self.cloud.season_refusals, [])
        self.ctl.set_server_season({"id": 2, "name": "시즌 2", "started_at": ""})   # 같은 번호: 아무 일 없음
        self.assertEqual(svc.jobs, 0)

    def test_server_full_reset_then_restart(self):
        """서버 전체 초기화(admin_full_reset) 뒤 다시 켬: 이 컴퓨터 기록은 백업하고 서버의 새 농장을 받음, 안내는 한 번"""
        self.start_synced()
        self.ctl.game.count_presses(30)                        # 맞춘 뒤 친 것이 있어도 고르게 하지 않음
        self.cloud.full_reset()
        svc = self.restart()
        self.assertEqual(svc.status, SYNCED)
        self.assert_reset()
        self.assertEqual(self.asker.conflicts, [])
        self.assertEqual(self.backups(), ["data.json.season-1.bak"])
        self.assertEqual(self.asker.seasons, [PLAYED_NOTICE])
        self.assertEqual(self.cloud.users["u1"]["save"]["device_id"], svc.sync.device_id)    # 다시 주 기기가 됨
        svc = self.restart()
        self.assertEqual(self.asker.seasons, [])

    def test_server_full_reset_while_running(self):
        """켜 있는 동안 서버 전체 초기화: 다음 올리기가 거절되고, 한 번 다시 판단해 새 농장을 받음 (지난 기록을 다시 올리지 않음)"""
        svc = self.start_synced()
        self.cloud.full_reset()
        self.ctl.game.count_presses(10)
        self.ctl.unsaved = True
        svc.periodic()
        self.idle()
        self.assertEqual(svc.status, SYNCED)
        self.assert_reset()
        self.assertEqual(self.asker.conflicts, [])
        self.assertEqual(self.asker.seasons, [PLAYED_NOTICE])

    def test_reset_keeps_season_number(self):
        self.start_synced()
        self.cloud.start_season()
        self.restart()
        self.ctl.game.count_presses(5)
        self.assertTrue(self.ctl.reset())
        self.assertEqual(self.ctl.game.farm["season"], 2)       # 개인 기록 초기화는 초기화 번호를 지난 번호로 되돌리지 않음


# ---------- 서버 펫 확인이 받는 배율·초기화 번호 ----------
class FakeOnline:
    def __init__(self):
        self.seen = []

    def season_seen(self, sid):
        self.seen.append(sid)


def wait_until(cond, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    return False


class PetSyncRatesTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: (animals.apply_server([]), animals.reload()))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(pet_sync, "_log")
        self.log = p.start()
        self.addCleanup(p.stop)
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)

    def controller(self):
        ctl = Controller(Game(new_farm(), clock=time.time, mono=time.monotonic), {})
        ctl.online = FakeOnline()
        kinds = []
        ctl.changed.connect(kinds.append)
        return ctl, kinds

    def run_check(self, sync):
        self.assertTrue(sync.check_now())
        self.assertTrue(wait_until(lambda: not sync.busy))

    def test_fetch_apply_and_cache(self):
        self.cloud.rates = {"exp": 2, "grow": 1, "coin": 3, "gem": 1}
        self.cloud.start_season("겨울")
        ctl, kinds = self.controller()
        sync = pet_sync.PetSync(ctl, cache=PetCache(self.tmp.name, self.cloud.client()))
        self.assertEqual(sync.game_dir, self.tmp.name)
        self.run_check(sync)
        sync.stop()
        self.assertEqual((ctl.game.rates["exp"], ctl.game.rates["coin"]), (2.0, 3.0))
        self.assertIn(frozenset({"money"}), kinds)
        self.assertEqual(ctl.server_season["id"], 2)
        self.assertEqual(ctl.online.seen, [2])
        rates, season = net_game.load_cache(self.tmp.name)
        self.assertEqual((rates["exp"], season["id"]), (2.0, 2))
        # 로그인 없이(익명 키) 읽음
        for r in self.cloud.srv.requests:
            if r.path.startswith("/rest/v1/rpc/"):
                self.assertNotIn("acc-", r.headers.get("authorization", ""))
        # 다음에 켤 때 (오프라인): 받아 둔 배율을 바로 씀
        ctl2, _ = self.controller()
        off = pet_sync.PetSync(ctl2, cache=PetCache(self.tmp.name, Client(closed_url(), KEY, retries=0)))
        off.apply_cached_game()
        self.assertEqual(ctl2.game.rates["exp"], 2.0)
        self.assertEqual(ctl2.online.seen, [])                  # 받아 둔 초기화 번호로는 아무것도 하지 않음

    def test_never_fetched_is_one(self):
        ctl, kinds = self.controller()
        sync = pet_sync.PetSync(ctl, cache=PetCache(self.tmp.name, Client(closed_url(), KEY, retries=0)))
        sync.apply_cached_game()
        self.assertEqual(ctl.game.rates, DEFAULT_RATES)
        self.assertEqual(kinds, [])                             # 바뀐 것이 없으면 알리지 않음

    def test_offline_is_quiet_and_keeps_cache(self):
        net_game.save_cache(self.tmp.name, {"exp": 2}, None)
        ctl, _ = self.controller()
        sync = pet_sync.PetSync(ctl, cache=PetCache(self.tmp.name, Client(closed_url(), KEY, retries=0)))
        sync.apply_cached_game()
        before = os.path.getmtime(os.path.join(self.tmp.name, net_game.CACHE_NAME))
        for _ in range(3):
            self.run_check(sync)
        sync.stop()
        self.assertEqual(sync.last, pet_sync.OFFLINE)
        self.assertEqual(self.log.call_count, 1)                # 서버 펫의 '오프라인' 한 줄뿐 (배율은 적지 않음)
        self.assertIsNone(sync.game_result)
        self.assertEqual(ctl.game.rates["exp"], 2.0)
        self.assertEqual(os.path.getmtime(os.path.join(self.tmp.name, net_game.CACHE_NAME)), before)
        self.assertFalse([r for r in self.cloud.srv.requests])

    def test_old_server_without_rates_is_quiet(self):
        """배율 함수가 없는 예전 서버 (404): 조용히 지난 값 그대로, 펫 확인은 평소처럼"""
        self.cloud.drop_policy()
        self.cloud.srv.routes.pop(("POST", "/rest/v1/rpc/game_rates"))
        ctl, _ = self.controller()
        sync = pet_sync.PetSync(ctl, cache=PetCache(self.tmp.name, self.cloud.client()))
        self.run_check(sync)
        sync.stop()
        self.assertEqual(sync.last, pet_sync.UP_TO_DATE)
        self.assertEqual(self.log.call_count, 0)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, net_game.CACHE_NAME)))
        self.assertEqual(ctl.game.rates["exp"], 1.0)


# ---------- 상단 바 배율 표시 ----------
class RatesBadgeWindowTest(WindowCase):
    def test_badge_and_tip(self):
        win = self.make_window()
        self.addCleanup(win.close)
        tb = win.topbar
        win.show()
        APP.processEvents()
        self.assertTrue(tb.rates_lbl.isHidden())                # 배율이 모두 1이면 안 보임
        win.ctl.set_rates({"exp": 2})
        APP.processEvents()
        self.assertFalse(tb.rates_lbl.isHidden())
        self.assertEqual(tb.rates_lbl.text(), "🎉 경험치 ×2")
        shot(tb, "topbar_rates_one.png")
        win.ctl.set_rates({"exp": 2, "grow": 1.5, "coin": 3, "gem": 2})
        APP.processEvents()
        self.assertEqual(tb.rates_lbl.text(), "🎉 ×3 외 3")
        self.assertIn("경험치 ×2 · 작물 자람 ×1.5 · 수확 코인 ×3 · 클릭 보석 ×2", tb.rates_lbl.toolTip())
        shot(tb, "topbar_rates_all.png")
        shot(win, "window_rates_all.png")
        win.ctl.set_rates({})
        APP.processEvents()
        self.assertTrue(tb.rates_lbl.isHidden())

    def test_reset_notice_box_is_not_modal(self):
        from PySide6.QtWidgets import QLabel

        from ssalmeok.ui.windows.sync_choice import DialogAsker
        win = self.make_window()
        self.addCleanup(win.close)
        asker = DialogAsker(win)
        box = asker.season_started(RESET_NOTICE)
        APP.processEvents()
        self.assertTrue(box.isVisible())
        self.assertFalse(box.isModal())                         # 게임·다른 창은 그대로
        self.assertIs(asker.season_started(RESET_NOTICE), box)     # 떠 있으면 하나만
        self.assertIn("초기화", box.windowTitle() + " ".join(w.text() for w in box.findChildren(QLabel)))
        shot(box, "reset_notice.png")
        box.by_value[True].click()
        APP.processEvents()
        import shiboken6
        self.assertTrue(not shiboken6.isValid(box) or not box.isVisible())     # 닫히면 지워짐
        self.assertIsNot(asker.season_started(RESET_NOTICE), box)               # 닫힌 뒤에는 새로 띄움


if __name__ == "__main__":
    unittest.main()
