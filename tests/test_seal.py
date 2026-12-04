"""기록 변조 막기 (앱 쪽) 테스트: 저장 파일 봉인(storage/seal.py), 농장 'dev' 표시(core/farm.py 의 mark_dev),
디버그 기능의 표시(controller), 불러오기 경고와 의심 안내 글(view/online.py), 봉인 키 파일 만들기(scripts/write_seal_key.py).
진짜 저장 폴더는 건드리지 않고 임시 폴더에 씁니다. 키는 테스트용 값을 seal.KEY 에 바꿔 넣습니다.
실행:  uv run python -m unittest discover tests"""
import copy
import importlib.util
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from test_farm import rich_farm
from test_game import Clock, FakeRng
from test_store import TempSave

import ssalmeok.storage.save as store  # noqa: E402
from ssalmeok.core.balance.boosts import BOOSTS, LEVEL_BOOSTS  # noqa: E402
from ssalmeok.core.farm import DEV_MARKS, clean_farm, clean_farm_report, mark_dev, new_farm  # noqa: E402
from ssalmeok.core.game import Game  # noqa: E402
from ssalmeok.storage import seal  # noqa: E402
from ssalmeok.ui.controller import Controller  # noqa: E402
from ssalmeok.view import online as V  # noqa: E402

KEY = bytes(range(32))
ROOT = pathlib.Path(__file__).resolve().parent.parent


def with_key(key=KEY):
    return mock.patch.object(seal, "KEY", key)


class MarkDevTest(unittest.TestCase):
    def test_new_farm_has_no_mark(self):
        self.assertNotIn("dev", new_farm())

    def test_priority(self):
        """edited > debug: 더 강한 표시를 낮추지 않음"""
        f = new_farm()
        self.assertTrue(mark_dev(f, "debug"))
        self.assertEqual(f["dev"], "debug")
        self.assertFalse(mark_dev(f, "debug"))
        self.assertTrue(mark_dev(f, "edited"))
        self.assertFalse(mark_dev(f, "debug"))
        self.assertEqual(f["dev"], "edited")

    def test_unknown_existing_value_is_replaced(self):
        f = new_farm()
        f["dev"] = "abc"
        self.assertTrue(mark_dev(f, "debug"))
        self.assertEqual(f["dev"], "debug")

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValueError):
            mark_dev(new_farm(), "cheat")

    def test_clean_farm_keeps_known_marks(self):
        for m in DEV_MARKS:
            f = rich_farm()
            f["dev"] = m
            self.assertEqual(clean_farm(json.loads(json.dumps(f)))["dev"], m)

    def test_clean_farm_drops_other_values_quietly(self):
        for bad in ("", "Edited", 1, None, ["debug"], {"x": 1}):
            f = rich_farm()
            f["dev"] = bad
            farm, problems = clean_farm_report(f)
            self.assertNotIn("dev", farm, bad)
            self.assertEqual(problems, [], bad)                         # 문제로 치지 않음
        self.assertEqual(clean_farm(rich_farm(), strict=True), rich_farm())


class SealCheckTest(unittest.TestCase):
    def record(self, total=100, farm=None):
        farm = rich_farm() if farm is None else farm
        return json.loads(json.dumps({"total": total, "settings": {"x": 1}, "farm": farm, "seal": seal.make(total, farm)}))

    def test_no_key_writes_source_and_checks_nothing(self):
        with with_key(None):
            self.assertFalse(seal.has_key())
            self.assertEqual(seal.make(1, new_farm()), {"v": 1, "by": "source"})
            self.assertIsNone(seal.check({"total": 1, "farm": {}}))
            self.assertIsNone(seal.load_mark({"total": 1, "farm": {}}, marker=True))
            self.assertIsNone(seal.import_mark({}))
        with with_key(b""):                                            # 빈 키는 없는 것과 같음
            self.assertFalse(seal.has_key())

    def test_valid(self):
        with with_key():
            rec = self.record()
            self.assertEqual(set(rec["seal"]), {"v", "mac"})
            self.assertEqual(seal.check(rec), seal.OK)
            rec["settings"] = {"y": 2}                                  # 창 설정은 봉인 밖
            self.assertEqual(seal.check(rec), seal.OK)
            rec["farm"] = dict(reversed(list(rec["farm"].items())))     # 항목 순서는 상관없음
            self.assertEqual(seal.check(rec), seal.OK)
            self.assertIsNone(seal.load_mark(rec, marker=True))
            self.assertIsNone(seal.import_mark(rec))

    def test_edited(self):
        with with_key():
            for change in (lambda r: r["farm"].update(coins=r["farm"]["coins"] + 1),
                           lambda r: r.update(total=r["total"] + 1),
                           lambda r: r["farm"].pop("dev", None) or r["farm"].update(gems=1),
                           lambda r: r["seal"].update(mac="0" * 64),
                           lambda r: r["seal"].update(mac="가"),
                           lambda r: r["seal"].update(mac=None),
                           lambda r: r["seal"].update(v=2),
                           lambda r: r.update(seal="x"),
                           lambda r: r.update(seal=None)):
                rec = self.record()
                change(rec)
                self.assertEqual(seal.check(rec), seal.EDITED)
                self.assertEqual(seal.load_mark(rec, marker=False), "edited")
                self.assertEqual(seal.import_mark(rec), "edited")

    def test_other_key_is_edited(self):
        with with_key(b"other-key-other-key"):
            rec = self.record()
        with with_key():
            self.assertEqual(seal.check(rec), seal.EDITED)

    def test_removing_mark_breaks_seal(self):
        with with_key():
            f = rich_farm()
            f["dev"] = "debug"
            rec = self.record(farm=f)
            self.assertEqual(seal.check(rec), seal.OK)
            del rec["farm"]["dev"]
            self.assertEqual(seal.check(rec), seal.EDITED)

    def test_source(self):
        with with_key(None):
            rec = self.record()
        with with_key():
            self.assertEqual(seal.check(rec), seal.DEBUG)
            self.assertEqual(seal.load_mark(rec, marker=False), "debug")
            self.assertEqual(seal.import_mark(rec), "debug")

    def test_missing(self):
        with with_key():
            rec = self.record()
            del rec["seal"]
            self.assertEqual(seal.check(rec), seal.MISSING)
            self.assertIsNone(seal.load_mark(rec, marker=False))       # 예전 버전에서 올린 뒤 처음 켬
            self.assertEqual(seal.load_mark(rec, marker=True), "edited")
            self.assertEqual(seal.import_mark(rec), "edited")          # 내보낸 파일은 예전 것인지 알 수 없음


class SealSaveTest(TempSave):
    """저장 파일에 봉인을 쓰고, 읽을 때 확인해 'dev' 표시를 남김"""
    def marker(self):
        return os.path.join(self.dir, store.MARKER_NAME)

    def test_round_trip_with_key(self):
        with with_key():
            farm = rich_farm()
            self.assertTrue(store.save(2_000_000, {"mini": True}, farm))
            d = self.read()
            self.assertEqual(set(d["seal"]), {"v", "mac"})
            self.assertTrue(os.path.exists(self.marker()))             # 처음 저장(.bak 없음)이면 바로 만듦
            self.assertEqual(store.load(), (2_000_000, {"mini": True}, farm))
            self.assertEqual(store.last_load_mark, "")
            self.assertNotIn("dev", farm)
            store.save(2_000_001, {}, farm)                             # .bak 도 봉인된 사본
            self.assertEqual(seal.check(self.read(self.path + ".bak")), seal.OK)

    def test_no_key_writes_source_and_accepts_everything(self):
        with with_key(None):
            store.save(10, {}, new_farm())
            self.assertEqual(self.read()["seal"], {"v": 1, "by": "source"})
            self.assertFalse(os.path.exists(self.marker()))
            d = self.read()
            d["farm"]["coins"] = 999
            del d["seal"]
            self.write(d)
            open(self.marker(), "w").close()
            total, _, farm = store.load()
            self.assertEqual((farm["coins"], "dev" in farm, store.last_load_mark), (999, False, ""))

    def test_edited_file_is_marked_and_mark_sticks(self):
        with with_key():
            store.save(10, {}, good_farm(1))
            d = self.read()
            d["farm"]["coins"] = 10**9                                  # 메모장으로 고침
            self.write(d)
            total, settings, farm = store.load()
            self.assertEqual((farm["coins"], farm["dev"], store.last_load_mark), (10**9, "edited", "edited"))
            self.assertIn("'edited' 표시", self.log.getvalue())
            self.assertEqual(self.log.getvalue().count("봉인이 맞지 않아"), 1)
            store.save(total, settings, farm)                           # 표시가 봉인과 함께 남음
            self.assertEqual(self.read()["farm"]["dev"], "edited")
            self.assertEqual(store.load()[2]["dev"], "edited")
            self.assertEqual(store.last_load_mark, "")                  # 이번에는 새로 남긴 것이 아님
            d = self.read()
            del d["farm"]["dev"]                                        # 표시를 손으로 지우면 봉인이 깨져 다시 표시
            self.write(d)
            self.assertEqual(store.load()[2]["dev"], "edited")

    def test_source_file_is_debug(self):
        with with_key(None):
            store.save(10, {}, good_farm(1))
        with with_key():
            farm = store.load()[2]
            self.assertEqual((farm["dev"], store.last_load_mark), ("debug", "debug"))

    def test_debug_mark_upgrades_to_edited(self):
        with with_key():
            f = good_farm(1)
            f["dev"] = "debug"
            store.save(10, {}, f)
            d = self.read()
            d["total"] = 99
            self.write(d)
            self.assertEqual(store.load()[2]["dev"], "edited")

    def test_upgrade_from_old_version(self):
        """봉인 없는 예전 파일: .seal 이 없으면 받아들임. 두 번 저장해 .bak 까지 봉인된 뒤에 .seal 을 만듦"""
        with with_key():
            self.write({"total": 50, "settings": {}, "farm": good_farm(5)})
            total, settings, farm = store.load()
            self.assertEqual((farm["coins"], "dev" in farm, store.last_load_mark), (5, False, ""))
            store.save(total, settings, farm)
            self.assertFalse(os.path.exists(self.marker()))             # .bak 이 아직 예전(봉인 없는) 파일
            os.replace(self.path + ".bak", self.path)                   # 그 .bak 으로 되살려도 표시 없음
            self.assertNotIn("dev", store.load()[2])
            store.save(total, settings, farm)
            store.save(total, settings, farm)
            self.assertTrue(os.path.exists(self.marker()))

    def test_missing_seal_with_marker_is_edited(self):
        with with_key():
            store.save(10, {}, good_farm(1))
            d = self.read()
            del d["seal"]
            d["farm"]["gems"] = 10**6
            self.write(d)
            self.assertEqual(store.load()[2]["dev"], "edited")

    def test_backup_restore_checks_seal(self):
        with with_key():
            store.save(10, {}, good_farm(1))
            store.save(20, {}, good_farm(2))
            self.write("{broken")
            total, _, farm = store.load()
            self.assertEqual((total, farm["coins"], store.last_load_kind), (10, 1, "backup"))
            self.assertNotIn("dev", farm)

    def test_old_app_reads_new_file(self):
        """예전 앱의 읽기(read_record)는 모르는 'seal' 항목을 무시함"""
        with with_key():
            store.save(10, {}, good_farm(1))
        total, _, farm, problems = store.read_record(self.read())
        self.assertEqual((total, farm["coins"], problems), (10, 1, []))


class RevertEditedTest(TempSave):
    """앱 밖에서 바뀐 저장 파일은 쓰지 않고 마지막 정상 기록으로 되돌림 (주인 결정 2026-12-05)"""
    def setUp(self):
        super().setUp()
        p = mock.patch.object(store, "_edited_copied", False)
        p.start()
        self.addCleanup(p.stop)
    def kept(self):
        return [n for n in self.files() if n.startswith("data.json.edited-")]

    def two_saves_then_edit(self, change):
        store.save(10, {"mini": True}, good_farm(1))
        store.save(20, {"mini": True}, good_farm(2))                    # .bak = 첫 기록 (봉인 맞음)
        d = self.read()
        change(d)
        self.write(d)

    def test_edited_main_reverts_to_good_bak(self):
        with with_key():
            self.two_saves_then_edit(lambda d: d["farm"].update(coins=10**9))
            total, settings, farm = store.load()
            self.assertEqual((total, settings, farm["coins"]), (10, {"mini": True}, 1))
            self.assertNotIn("dev", farm)                               # 정상 기록을 쓰므로 표시 없음
            self.assertEqual((store.last_load_kind, store.last_load_mark, store.last_load_edited,
                              store.last_load_used_edited), ("reverted", "", True, False))
            self.assertIn("앱 밖에서 바뀌어서 마지막 정상 기록으로 되돌렸어요", store.last_load_note)
            [kept] = self.kept()                                        # 바뀐 파일은 지우지 않고 옮겨 둠
            self.assertIn(kept, store.last_load_note)
            self.assertEqual(self.read(os.path.join(self.dir, kept))["farm"]["coins"], 10**9)
            self.assertFalse(os.path.exists(self.path))
            self.assertEqual(self.log.getvalue().count("되돌림"), 1)    # 로그 한 줄
            self.assertNotIn("표시를 남김", self.log.getvalue())
            store.save(total, settings, farm)                           # 다시 저장: .bak 은 그대로 정상 기록
            self.assertEqual(self.read(self.path + ".bak")["farm"]["coins"], 1)
            self.assertEqual(seal.check(self.read()), seal.OK)
            self.assertEqual(store.load()[2]["coins"], 1)
            self.assertEqual((store.last_load_kind, store.last_load_edited), ("", False))   # 안내는 한 번만

    def test_edited_total_and_removed_seal_revert(self):
        for change in (lambda d: d.update(total=10**7), lambda d: d.pop("seal")):
            with self.subTest(change=change), with_key():
                for n in self.files():
                    os.remove(os.path.join(self.dir, n))
                self.two_saves_then_edit(change)
                total, _, farm = store.load()
                self.assertEqual((total, farm["coins"], store.last_load_kind), (10, 1, "reverted"))
                self.assertNotIn("dev", farm)

    def test_good_tmp_is_used_before_bak(self):
        """저장 도중 끝나 남은 다 쓴 .tmp 가 봉인이 맞으면 그것으로 (.bak 보다 새 기록)"""
        with with_key():
            self.two_saves_then_edit(lambda d: d["farm"].update(gems=10**6))
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                f.write(store._record_text(30, {}, good_farm(3)))
            total, _, farm = store.load()
            self.assertEqual((total, farm["coins"], store.last_load_kind), (30, 3, "reverted"))

    def test_no_good_copy_falls_back_to_mark(self):
        """정상 기록이 없으면 예전처럼 바뀐 기록을 'edited' 표시와 함께 씀. 다음 저장에서 바뀐 파일은 .bak 이 아니라 따로 남김"""
        with with_key():
            store.save(10, {}, good_farm(1))                            # 처음 저장이라 .bak 없음
            d = self.read()
            d["farm"]["coins"] = 10**9
            self.write(d)
            total, settings, farm = store.load()
            self.assertEqual((farm["coins"], farm["dev"]), (10**9, "edited"))
            self.assertEqual((store.last_load_kind, store.last_load_mark, store.last_load_edited,
                              store.last_load_used_edited), ("", "edited", True, True))
            store.save(total, settings, farm)
            self.assertFalse(os.path.exists(self.path + ".bak"))        # 바뀐 파일을 백업으로 돌리지 않음
            [kept] = self.kept()
            self.assertNotIn("dev", self.read(os.path.join(self.dir, kept))["farm"])
            self.assertEqual(self.read()["farm"]["dev"], "edited")

    def test_locked_edited_file_is_copied_once(self):
        """바뀐 본 파일을 옮기지 못하면(잠김) 이번 실행에서 한 번만 복사해 둠 (저장할 때마다 쌓이지 않음)"""
        with with_key():
            store.save(10, {}, good_farm(1))
            d = self.read()
            d["farm"]["coins"] = 10**9
            self.write(d)
            total, settings, farm = store.load()                        # 정상 기록 없음: 표시하고 씀
            with mock.patch("os.rename", side_effect=OSError("잠김")):
                store._rotate_backup()
                store._rotate_backup()
                store._rotate_backup()
            self.assertEqual(len(self.kept()), 1)
            self.assertFalse(os.path.exists(self.path + ".bak"))        # 바뀐 파일을 백업으로 돌리지 않음

    def test_edited_bak_is_not_a_good_copy(self):
        with with_key():
            self.two_saves_then_edit(lambda d: d["farm"].update(coins=10**9))
            b = self.read(self.path + ".bak")
            b["farm"]["coins"] = 5 * 10**8
            self.write(b, self.path + ".bak")
            farm = store.load()[2]
            self.assertEqual((farm["coins"], farm["dev"], store.last_load_kind), (10**9, "edited", ""))
            self.assertEqual(self.kept(), [])

    def test_debug_main_is_kept_with_mark(self):
        """개발용 실행이 쓴 파일은 예전처럼 표시만 남기고 씀 (되돌리지 않음)"""
        with with_key():
            store.save(10, {}, good_farm(1))
        with with_key(None):
            store.save(20, {}, good_farm(2))
        with with_key():
            farm = store.load()[2]
            self.assertEqual((farm["coins"], farm["dev"], store.last_load_kind, store.last_load_edited),
                             (2, "debug", "", False))

    def test_untouched_files(self):
        with with_key():
            self.two_saves_then_edit(lambda d: None)
            total, _, farm = store.load()
            self.assertEqual((total, farm["coins"], store.last_load_kind, store.last_load_edited), (20, 2, "", False))
            self.assertNotIn("dev", farm)
            self.assertEqual(self.kept(), [])

    def test_source_run_uses_edited_file(self):
        """키가 없는 실행(소스)은 확인하지 않음: 고친 파일도 그대로"""
        with with_key():
            self.two_saves_then_edit(lambda d: d["farm"].update(coins=10**9))
        with with_key(None):
            total, _, farm = store.load()
            self.assertEqual((total, farm["coins"], store.last_load_kind, store.last_load_edited),
                             (20, 10**9, "", False))
            self.assertNotIn("dev", farm)
            store.save(total, {}, farm)
            self.assertEqual(self.read(self.path + ".bak")["farm"]["coins"], 10**9)    # 백업도 예전처럼 돌림
            self.assertEqual(self.kept(), [])


def good_farm(coins):
    f = rich_farm()
    f["coins"] = coins
    return f


class SealExportImportTest(TempSave):
    def export(self, farm=None, total=500):
        out = os.path.join(self._tmp.name, "백업.json")
        self.assertIsNone(store.write_export(out, total, {"topmost": True}, farm or good_farm(3)))
        return out

    def test_export_has_seal_and_imports_clean(self):
        with with_key():
            out = self.export()
            self.assertEqual(set(self.read(out)["seal"]), {"v", "mac"})
            total, st, farm, mark = store.read_import(out, report=True)
            self.assertEqual((total, farm["coins"], mark, "dev" in farm), (500, 3, None, False))
            self.assertEqual(len(store.read_import(out)), 3)            # report 없이는 예전 모양 그대로

    def test_edited_export_is_refused(self):
        with with_key():
            out = self.export()
            d = self.read(out)
            d["farm"]["coins"] = 10**9
            self.write(d, out)
            for report in (True, False):
                with self.assertRaises(ValueError) as e:
                    store.read_import(out, report=report)
                self.assertEqual(str(e.exception), store.IMPORT_EDITED)
            d["seal"] = {"v": 1, "mac": "0" * 64}
            self.write(d, out)
            with self.assertRaises(ValueError):
                store.read_import(out)

    def test_export_without_seal_is_refused(self):
        """내보낸 파일에는 버전이 없어 예전 파일인지 봉인을 지운 파일인지 알 수 없음: 받지 않음"""
        with with_key():
            text = json.dumps({"total": 5, "settings": {}, "farm": good_farm(1)})
            with self.assertRaises(ValueError) as e:
                store.parse_import(text, report=True)
            self.assertEqual(str(e.exception), store.IMPORT_NO_SEAL)

    def test_source_run_imports_anything(self):
        """키가 없는 실행(소스)은 확인하지 않음: 고친 파일·봉인 없는 파일도 예전처럼 받음"""
        with with_key():
            out = self.export()
        d = self.read(out)
        d["farm"]["coins"] = 10**9
        self.write(d, out)
        with with_key(None):
            _, _, farm, mark = store.read_import(out, report=True)
            self.assertEqual((farm["coins"], mark, "dev" in farm), (10**9, None, False))
            del d["seal"]
            self.assertEqual(store.parse_import(json.dumps(d), report=True)[3], None)

    def test_source_export_is_debug(self):
        with with_key(None):
            out = self.export()
            self.assertEqual(store.read_import(out, report=True)[3], None)     # 키 없는 실행은 확인하지 않음
        with with_key():
            _, _, farm, mark = store.read_import(out, report=True)
            self.assertEqual((mark, farm["dev"]), ("debug", "debug"))

    def test_already_marked_export(self):
        """봉인이 맞고 원래 'debug' 표시가 있던 기록: 새로 남긴 표시는 없지만 표시는 그대로 (화면은 IMPORT_MARKED 로 알림)"""
        with with_key():
            f = good_farm(1)
            f["dev"] = "debug"
            out = self.export(f)
            _, _, farm, mark = store.read_import(out, report=True)
            self.assertEqual((mark, farm["dev"]), (None, "debug"))
            self.assertEqual(V.import_warning(mark, farm), V.IMPORT_MARKED)

    def test_sync_backup_file_is_sealed(self):
        """동기화가 남기는 .bak (build_export) 도 봉인돼 다시 불러와도 표시가 없음"""
        with with_key():
            text = json.dumps(store.build_export(7, {}, good_farm(2)))
            self.assertIsNone(store.parse_import(text, report=True)[3])


class ControllerMarkTest(unittest.TestCase):
    """디버그 기능은 농장에 'debug' 표시를 남김 (매크로 경고 보기·동물 목록 다시 읽기는 남기지 않음)"""
    def setUp(self):
        self.game = Game(new_farm(), clock=Clock(1000.0), rng=FakeRng(0.0))
        self.ctl = Controller(self.game, {})
        p = mock.patch("ssalmeok.ui.controller.save", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_debug_functions_mark(self):
        calls = (lambda c: c.debug_add(coins=5), lambda c: c.debug_grow_all(),
                 lambda c: c.debug_boost("crop", BOOSTS[0]["id"]),
                 lambda c: c.debug_boost("level", LEVEL_BOOSTS[0]["mult"]),
                 lambda c: c.debug_grant_animals())
        for call in calls:
            self.ctl.game.farm.pop("dev", None)
            call(self.ctl)
            self.assertEqual(self.ctl.game.farm.get("dev"), "debug")

    def test_toggle_suspect_and_reload_do_not_mark(self):
        self.ctl.debug_toggle_suspect()
        self.ctl.debug_toggle_suspect()
        self.ctl.debug_animals_reloaded()
        self.assertNotIn("dev", self.game.farm)

    def test_edited_not_downgraded_and_reset_clears(self):
        self.game.farm["dev"] = "edited"
        self.ctl.debug_add(gems=1)
        self.assertEqual(self.game.farm["dev"], "edited")
        self.ctl.reset()
        self.assertNotIn("dev", self.ctl.game.farm)

    def test_snapshot_carries_mark(self):
        """서버에 올리는 기록(snapshot)에도 표시가 들어감 (서버가 farm.dev 를 봄)"""
        self.ctl.debug_add(coins=1)
        self.assertEqual(self.ctl.snapshot()[1]["dev"], "debug")


class FromDiskTest(TempSave):
    def test_marked_load_is_saved_soon(self):
        with with_key():
            store.save(10, {}, good_farm(1))
            d = self.read()
            d["total"] = 10**7
            self.write(d)
            ctl, _ = Controller.from_disk(clock=Clock(1000.0))
            self.assertEqual(ctl.game.farm["dev"], "edited")
            self.assertTrue(ctl.unsaved)                                # 다음 자동 저장에서 봉인과 함께 남김
            ctl.autosave()
            self.assertEqual(seal.check(self.read()), seal.OK)
            self.assertEqual(self.read()["farm"]["dev"], "edited")

    def test_clean_load_is_not_unsaved(self):
        with with_key():
            store.save(10, {}, good_farm(1))
            ctl, _ = Controller.from_disk(clock=Clock(1000.0))
            self.assertFalse(ctl.unsaved)
            self.assertFalse(ctl.prefer_server)

    def test_reverted_load(self):
        """되돌렸으면: 표시 없이 정상 기록, 켠 뒤 안내 글, 바로 다시 저장, 로그인하면 서버 기록을 씀(prefer_server)"""
        with with_key():
            store.save(10, {}, good_farm(1))
            store.save(20, {}, good_farm(2))
            d = self.read()
            d["farm"]["coins"] = 10**9
            self.write(d)
            ctl, note = Controller.from_disk(clock=Clock(1000.0))
            self.assertEqual((ctl.game.total, ctl.game.farm["coins"]), (10, 1))
            self.assertNotIn("dev", ctl.game.farm)
            self.assertIn("마지막 정상 기록으로 되돌렸어요", note)
            self.assertEqual((self.read()["farm"]["coins"], seal.check(self.read())), (1, seal.OK))   # 바로 저장
            self.assertFalse(ctl.unsaved)
            self.assertEqual((ctl.prefer_server, ctl.edited_in_use), (True, False))
            self.assertTrue(ctl.prefers_server(*ctl.snapshot()))
            ctl.game.total += 1                                         # 그 뒤 계속 침: 평소대로 판단
            self.assertFalse(ctl.prefers_server(*ctl.snapshot()))

    def test_marked_load_prefers_server_until_import_or_reset(self):
        with with_key():
            store.save(10, {}, good_farm(1))
            d = self.read()
            d["total"] = 10**7
            self.write(d)
            ctl, _ = Controller.from_disk(clock=Clock(1000.0))
            self.assertEqual((ctl.prefer_server, ctl.edited_in_use), (True, True))
            ctl.game.total += 1                                         # 계속 쳐도 바뀐 기록 위라 서버 기록을 씀
            self.assertTrue(ctl.prefers_server(*ctl.snapshot()))
            ctl.reset()
            self.assertEqual((ctl.prefer_server, ctl.edited_in_use, ctl.load_hash), (False, False, None))

    def test_legit_old_mark_is_not_in_use(self):
        """예전 규칙으로 'edited' 표시가 붙은 정상 봉인 기록: 바뀐 파일이 아니므로 아무것도 하지 않음"""
        with with_key():
            f = good_farm(1)
            f["dev"] = "edited"
            store.save(10, {}, f)
            ctl, _ = Controller.from_disk(clock=Clock(1000.0))
            self.assertEqual((ctl.prefer_server, ctl.edited_in_use), (False, False))


class TextsTest(unittest.TestCase):
    def test_flag_texts(self):
        for reason in ("debug", "edited"):
            title, desc, note = V.flag_texts(reason)
            self.assertIn("디버그 기능이나 저장 파일을 바꾼 흔적이 있어 전체 순위에서 빠졌어요.", desc)
            self.assertIn("디버그 기능이나 저장 파일을 바꾼 흔적이 있어 전체 순위에서 빠졌어요.", note)
        for reason in (None, "speed", "day", "first", "level", "모름"):
            self.assertEqual(V.flag_texts(reason), (V.FLAG_TITLE, V.FLAG_DESC, V.FLAG_RANK_NOTE))
        for text in V.flag_texts("edited") + (V.IMPORT_DEBUG, V.IMPORT_MARKED, store.IMPORT_EDITED,
                                              store.IMPORT_NO_SEAL):
            self.assertFalse(any(c.isdigit() for c in text), text)      # 기준 숫자는 쓰지 않음

    def test_import_warning(self):
        self.assertEqual(V.import_warning("debug", {"dev": "debug"}), V.IMPORT_DEBUG)
        self.assertEqual(V.import_warning(None, {"dev": "edited"}), V.IMPORT_MARKED)
        self.assertEqual(V.import_warning(None, new_farm()), "")
        self.assertIn("온라인 순위에서 빠져요", V.IMPORT_DEBUG)


class SettingsImportWarningTest(test_window.WindowCase):
    """설정 창의 불러오기: 표시가 붙을 파일이면 확인 상자가 가져오기 전에 순위에서 빠진다고 알림"""
    def ask(self, record):
        out = os.path.join(self._tmp.name, "가져올.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(record, f)
        win = self.make_window()
        win.open_settings()
        sw = win.settings_win
        asked = []
        with mock.patch.object(sw, "pick_open_path", return_value=out), \
                mock.patch.object(sw, "confirm", side_effect=lambda *a: asked.append(a) or False):
            sw.request_import()
        [(title, text, yes, no, icon)] = asked
        self.assertNotIn("dev", win.game.farm)                          # 취소했으니 기록은 그대로
        return text, icon

    def test_edited_file_is_refused(self):
        """쌀먹 밖에서 바뀐 파일: 묻지 않고 받지 않음, 기록은 그대로"""
        with with_key():
            rec = store.build_export(10, {}, good_farm(1))
            rec["farm"]["coins"] = 10**9
            out = os.path.join(self._tmp.name, "가져올.json")
            with open(out, "w", encoding="utf-8") as f:
                json.dump(rec, f)
            win = self.make_window()
            before = copy.deepcopy(win.game.farm)
            win.open_settings()
            sw = win.settings_win
            with mock.patch.object(sw, "pick_open_path", return_value=out), \
                    mock.patch.object(sw, "confirm", side_effect=AssertionError("묻지 않아야 함")):
                sw.request_import()
        self.assertEqual(sw.msg, f"불러오지 못했어요: {store.IMPORT_EDITED} (기록은 그대로예요)")
        self.assertEqual(win.game.farm, before)

    def test_debug_file_warns(self):
        from PySide6.QtWidgets import QMessageBox
        with with_key(None):
            rec = store.build_export(10, {}, good_farm(1))
        with with_key():
            text, icon = self.ask(rec)
        self.assertTrue(text.startswith(V.IMPORT_DEBUG), text)
        self.assertIn("그래도 이 파일로 기록을 바꿀까요?", text)
        self.assertEqual(icon, QMessageBox.Warning)

    def test_clean_file_no_warning(self):
        from PySide6.QtWidgets import QMessageBox
        with with_key():
            text, icon = self.ask(store.build_export(10, {}, good_farm(1)))
        self.assertTrue(text.startswith("이 파일로 기록을 바꿀까요?"), text)
        self.assertEqual(icon, QMessageBox.Question)


def load_write_seal_key():
    spec = importlib.util.spec_from_file_location("write_seal_key", ROOT / "scripts" / "write_seal_key.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class WriteSealKeyTest(unittest.TestCase):
    """빌드 때 봉인 키 파일 만들기 (진짜 src 대신 임시 파일에 씀)"""
    def setUp(self):
        self.mod = load_write_seal_key()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = pathlib.Path(tmp.name) / "_seal_key.py"
        p = mock.patch.object(self.mod, "KEY_FILE", self.out)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(self.mod, "ROOT", pathlib.Path(tmp.name))
        p.start()
        self.addCleanup(p.stop)

    def run_main(self, env):
        with mock.patch("builtins.print") as pr:
            code = self.mod.main(env)
        return code, " ".join(str(a) for c in pr.call_args_list for a in c.args)

    def test_writes_key(self):
        code, said = self.run_main({"SAVE_SEAL_KEY": KEY.hex(), "GITHUB_REF_TYPE": "tag"})
        self.assertEqual(code, 0)
        ns = {}
        exec(self.out.read_text(encoding="utf-8"), ns)
        self.assertEqual(ns["KEY"], KEY)
        self.assertNotIn(KEY.hex(), said)                                # 키 값은 화면에 쓰지 않음

    def test_empty_key(self):
        self.assertEqual(self.run_main({"SAVE_SEAL_KEY": "", "GITHUB_REF_TYPE": "branch"})[0], 0)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.run_main({"GITHUB_REF_TYPE": "tag"})[0], 1)  # 새 버전 게시 빌드는 키가 꼭 있어야 함
        self.assertFalse(self.out.exists())

    def test_bad_key(self):
        for bad in ("xyz", "abcd", "0" * 31):
            code, said = self.run_main({"SAVE_SEAL_KEY": bad})
            self.assertEqual(code, 1, bad)
            self.assertNotIn(bad, said)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
