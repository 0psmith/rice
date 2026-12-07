"""C4: 업데이트로 다시 켤 때 부스트 남은 시간을 넘기는 파일(carry.json) 테스트.
진짜 저장 폴더(%APPDATA%\\쌀먹)는 건드리지 않고 임시 폴더에 씁니다.
실행:  uv run python -m unittest discover tests"""
import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core.farm import new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402


class Clock:
    """가짜 시계: t 를 직접 옮깁니다."""
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeRng:
    def random(self):
        return 0.99

    def choices(self, seq, weights=None):
        return [seq[0]]

OLD_PID = 4321
NOW = 1_800_000_000.0           # 가짜 벽시계 (파일에 적는 쓴 시각)


class CarryBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = os.path.join(self._tmp.name, "쌀먹")
        self.path = os.path.join(self.dir, "carry.json")
        for p in (mock.patch.object(store, "SAVE_DIR", self.dir),
                  mock.patch.object(store, "SAVE_PATH", os.path.join(self.dir, "data.json")),
                  mock.patch("ssalmeok.ui.controller.save", return_value=True),
                  mock.patch("sys.stderr", mock.MagicMock())):           # 저장 쪽 로그는 조용히
            p.start()
            self.addCleanup(p.stop)

    def make_ctl(self, start=0.0):
        """부스트를 살 코인과 보석이 넉넉한 controller. 단조 시계는 프로세스마다 따로"""
        clk = Clock(start)
        farm = new_farm()
        farm.update({"coins": 10**7, "gems": 100})
        game = Game(farm, clock=clk, mono=clk, rng=FakeRng())
        ctl = Controller(game, {})
        self.addCleanup(ctl.deleteLater)
        return ctl, clk

    def raw(self, obj):
        os.makedirs(self.dir, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))

    def good(self, **over):
        d = {"version": 1, "pid": OLD_PID, "written": NOW,
             "boosts": {"crop": {"id": "b2", "left": 1000.0}, "level": {"mult": 2, "left": 200.0}}}
        d.update(over)
        return d


class FileTest(CarryBase):
    def test_write_and_take(self):
        boosts = {"crop": {"id": "b2", "left": 1500.5}}
        self.assertTrue(store.write_carry(boosts, OLD_PID, now=NOW))
        self.assertFalse(os.path.exists(self.path + ".tmp"))               # 원자적으로 쓰고 임시 파일은 남지 않음
        with open(self.path, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual((d["version"], d["pid"], d["written"], d["boosts"]), (1, OLD_PID, NOW, boosts))
        self.assertEqual(store.take_carry(OLD_PID, now=NOW + 3), (boosts, 3.0))

    def test_deleted_after_use(self):
        store.write_carry({"crop": {"id": "b2", "left": 10}}, OLD_PID, now=NOW)
        self.assertIsNotNone(store.take_carry(OLD_PID, now=NOW))
        self.assertFalse(os.path.exists(self.path))
        self.assertIsNone(store.take_carry(OLD_PID, now=NOW))              # 한 번만

    def test_pid_mismatch_ignored_and_deleted(self):
        store.write_carry({"crop": {"id": "b2", "left": 10}}, OLD_PID, now=NOW)
        self.assertIsNone(store.take_carry(OLD_PID + 1, now=NOW))
        self.assertFalse(os.path.exists(self.path))

    def test_corrupt_ignored_and_deleted(self):
        for text in ("{not json", "[]", "null", '{"version": 1}', json.dumps(self.good(boosts=[1])),
                     json.dumps(self.good(pid="abc")), json.dumps(self.good(pid=True)),
                     json.dumps(self.good(written="x")), json.dumps(self.good(version=2)), "\x00\x01"):
            self.raw(text)
            self.assertIsNone(store.take_carry(OLD_PID, now=NOW), text)
            self.assertFalse(os.path.exists(self.path), text)

    def test_stale_ignored_and_deleted(self):
        self.raw(self.good())
        self.assertIsNone(store.take_carry(OLD_PID, now=NOW + store.CARRY_STALE_SECS + 1))
        self.assertFalse(os.path.exists(self.path))

    def test_elapsed_capped_and_never_negative(self):
        self.raw(self.good())
        self.assertEqual(store.take_carry(OLD_PID, now=NOW + 200)[1], store.CARRY_MAX_ELAPSED)
        self.raw(self.good())
        self.assertEqual(store.take_carry(OLD_PID, now=NOW - 5000)[1], 0.0)    # 벽시계가 뒤로 갔으면 0

    def test_missing_file(self):
        self.assertIsNone(store.take_carry(OLD_PID))

    def test_nothing_to_carry_removes_old_file(self):
        self.raw(self.good())
        self.assertFalse(store.write_carry({}, OLD_PID))
        self.assertFalse(os.path.exists(self.path))

    def test_write_failure_does_not_raise(self):
        with mock.patch("os.replace", side_effect=OSError("denied")):
            self.assertFalse(store.write_carry({"crop": {"id": "b2", "left": 5}}, OLD_PID))
        self.assertFalse(os.path.exists(self.path))
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_only_boost_times_are_stored(self):
        """개인정보 원칙: 키 입력 기록은 없고 부스트 남은 시간만"""
        ctl, clk = self.make_ctl()
        ctl.buy("boost", "b2")
        ctl.game.press(500)
        ctl.write_carry()
        with open(self.path, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(set(d), {"version", "pid", "written", "boosts"})
        self.assertEqual(set(d["boosts"]), {"crop"})


class ControllerCarryTest(CarryBase):
    def test_round_trip_through_files(self):
        old, oc = self.make_ctl(start=100.0)
        old.buy("boost", "b2")                                  # 30분
        old.buy_level_boost(2)                                  # 5분
        oc.t += 600                                             # 10분 뒤: 작물 20분, 레벨은 이미 끝남
        self.assertTrue(old.write_carry())
        self.assertEqual(old.game.carry_state().keys(), {"crop"})

        new, nc = self.make_ctl(start=9000.0)                   # 새 프로세스 (다른 단조 시계)
        got = []
        new.changed.connect(got.append)
        self.assertEqual(new.restore_carry(os.getpid()), ["crop"])
        self.assertEqual(new.game.boost["id"], "b2")
        self.assertLessEqual(new.game.boost_left("crop"), 1200.0)
        self.assertGreater(new.game.boost_left("crop"), 1200.0 - 30)           # 몇 초 안에 켜졌으니 거의 그대로
        self.assertEqual(new.game.boost_mult(), 2)
        self.assertEqual(got, [frozenset({"money"})])
        self.assertFalse(os.path.exists(self.path))
        nc.t += 1200
        self.assertFalse(new.game.boost_active())               # 남은 시간이 지나면 끝남

    def test_both_boosts_restored(self):
        old, oc = self.make_ctl()
        old.buy("boost", "b2")
        old.buy_level_boost(2)
        self.assertTrue(old.write_carry())
        new, _ = self.make_ctl()
        self.assertEqual(sorted(new.restore_carry(os.getpid())), ["crop", "level"])
        self.assertEqual((new.game.boost_mult(), new.game.lvl_mult()), (2, 2))

    def test_retired_five_x_from_old_app(self):
        """#24: 5배를 없애기 전 앱이 쓴 carry.json (작물 b5, 레벨 5배)도 깨지지 않고 남은 시간까지 이어 켬"""
        store.write_carry({"crop": {"id": "b5", "left": 150.0}, "level": {"mult": 5, "left": 100.0}}, os.getpid())
        new, nc = self.make_ctl(start=500.0)
        self.assertEqual(sorted(new.restore_carry(os.getpid())), ["crop", "level"])
        self.assertEqual((new.game.boost_mult(), new.game.lvl_mult()), (5, 5))
        self.assertEqual(new.buy_level_boost(2), "blocked")                # 켜진 5배가 끝날 때까지는 2배 못 삼
        nc.t += 150
        self.assertEqual((new.game.boost_mult(), new.game.lvl_mult()), (1, 1))
        self.assertEqual(new.buy_level_boost(2), "ok")
        self.assertFalse(new.buy("boost", "b5"))                           # 다시 살 수는 없음

    def test_pid_mismatch_gives_no_boost(self):
        old, _ = self.make_ctl()
        old.buy("boost", "b2")
        old.write_carry()
        new, _ = self.make_ctl()
        self.assertEqual(new.restore_carry(os.getpid() + 1), [])
        self.assertFalse(new.game.boost_active())
        self.assertFalse(os.path.exists(self.path))

    def test_corrupt_file_gives_no_boost(self):
        self.raw("{broken")
        new, _ = self.make_ctl()
        self.assertEqual(new.restore_carry(OLD_PID), [])
        self.assertFalse(os.path.exists(self.path))

    def test_normal_start_discards_leftover(self):
        old, _ = self.make_ctl()
        old.buy("boost", "b2")
        old.write_carry()
        new, _ = self.make_ctl()
        new.discard_carry()
        self.assertTrue(not os.path.exists(self.path))
        self.assertFalse(new.game.boost_active())

    def test_no_boost_writes_nothing(self):
        old, _ = self.make_ctl()
        self.assertFalse(old.write_carry())
        self.assertFalse(os.path.exists(self.path))

    def test_expired_boost_not_written(self):
        old, oc = self.make_ctl()
        old.buy("boost", "b2")
        oc.t += 1800
        self.assertFalse(old.write_carry())

    def test_save_has_boost_end_time(self):
        """부스트는 남은 시간이 아니라 끝나는 시각만 농장 'boosts' 칸에 들어감 (이슈 #179, carry.json 과 따로)"""
        old, _ = self.make_ctl()
        old.buy("boost", "b2")
        self.assertEqual(set(old.game.farm["boosts"]), {"crop"})
        self.assertEqual(old.game.farm["boosts"]["crop"]["id"], "b2")
        self.assertNotIn("left", json.dumps(old.game.farm))


class NormalQuitTest(CarryBase):
    """보통 끌 때는 carry.json 을 남기지 않음 (부스트는 농장 'boosts' 칸으로 이어짐, 이슈 #179)"""

    def test_quit_without_update_leaves_no_carry(self):
        ctl, _ = self.make_ctl()
        ctl.buy("boost", "b2")
        ctl.save_now()                                         # 닫을 때 하는 일
        self.assertFalse(os.path.exists(self.path))


class FromDiskTest(CarryBase):
    def test_from_disk_uses_monotonic_for_durations(self):
        import time
        with mock.patch("ssalmeok.ui.controller.load", return_value=(0, {}, new_farm())):
            ctl, _ = Controller.from_disk(clock=lambda: time.time())
        self.addCleanup(ctl.deleteLater)
        self.assertIs(ctl.game.mono, time.monotonic)

    def test_from_disk_restores_boost_by_server_time(self):
        """다시 켜면 농장 'boosts' 칸의 끝나는 시각을 서버 시각 추정값으로 재어 남은 만큼 이어 켬 (이슈 #179)"""
        farm = new_farm()
        farm["boosts"] = {"crop": {"id": "b2", "until": int(NOW) + 500}}
        with mock.patch("ssalmeok.ui.controller.load", return_value=(0, {}, farm)), \
                mock.patch("ssalmeok.net.policy.server_now", return_value=NOW):
            ctl, _ = Controller.from_disk()
            self.addCleanup(ctl.deleteLater)
            self.assertTrue(ctl.game.boost_active())
            self.assertAlmostEqual(ctl.game.boost_left("crop"), 500, delta=2)


if __name__ == "__main__":
    unittest.main()
