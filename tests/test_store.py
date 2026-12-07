"""저장 파일(store) 테스트. 진짜 저장 파일(%APPDATA%\\쌀먹)은 건드리지 않고 임시 폴더에 씁니다.
실행:  uv run python -m unittest discover tests"""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import ssalmeok.storage.save as store
from ssalmeok.core.farm import new_farm
from test_farm import rich_farm


class TempSave(unittest.TestCase):
    """store 의 저장 위치를 임시 폴더로 바꿔 둡니다."""
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self._tmp.name, "쌀먹")
        self.path = os.path.join(self.dir, "data.json")
        self.log = io.StringIO()                       # 저장 쪽 로그(stderr)를 모아 봄
        for p in (mock.patch.object(store, "SAVE_DIR", self.dir), mock.patch.object(store, "SAVE_PATH", self.path),
                  mock.patch.object(store, "_save_failing", False, create=True), mock.patch("sys.stderr", self.log)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._tmp.cleanup)

    def files(self):
        return sorted(os.listdir(self.dir)) if os.path.isdir(self.dir) else []

    def write(self, obj, path=None):
        os.makedirs(self.dir, exist_ok=True)
        text = obj if isinstance(obj, str) else json.dumps(obj)
        with open(path or self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, path=None):
        with open(path or self.path, encoding="utf-8") as f:
            return json.load(f)


class SaveLoadTest(TempSave):
    def test_missing_file_is_new_farm(self):
        self.assertEqual(store.load(), (0, {}, new_farm()))

    def test_round_trip(self):
        farm = rich_farm()
        settings = {"qt_pos": [10, 20], "mini": True, "effect_pick": {"weather": "rain"}}
        store.save(2_000_000, settings, farm)
        self.assertEqual(store.load(), (2_000_000, settings, farm))

    def test_old_file_exp_from_total(self):
        """경험치 항목이 없는 예전 파일은 총 타자 수로 채움"""
        farm = new_farm()
        del farm["exp"]
        self.write({"total": 1234, "keys": {"a": 3}, "settings": {}, "farm": farm})
        total, settings, f = store.load()
        self.assertEqual((total, f["exp"]), (1234, 1234))
        store.save(total, settings, f)
        self.assertNotIn("keys", self.read())               # 키별 기록은 다시 쓰지 않음

    def test_save_writes_only_counts(self):
        store.save(5, {"topmost": True}, new_farm())
        self.assertEqual(set(self.read()), {"total", "settings", "farm", "seal"})     # seal: storage/seal.py


class ExportImportTest(TempSave):
    def test_export_parse_round_trip(self):
        farm = rich_farm()
        settings = {"qt_pos": [1, 2], "qt_mini_pos": [3, 4], "walk_monitor": "x", "walk_taskbar": False,
                    "topmost": True, "mini": True, "bg_anim": False, "show_strip": False}
        out = os.path.join(self._tmp.name, "백업.json")
        self.assertIsNone(store.write_export(out, 2_000_000, settings, farm))
        with open(out, encoding="utf-8") as f:
            exported = json.load(f)
        self.assertNotIn("qt_pos", exported["settings"])
        self.assertNotIn("walk_taskbar", exported["settings"])              # 컴퓨터마다 (이슈 #133)
        self.assertIn("topmost", exported["settings"])
        total, st, f = store.read_import(out)
        self.assertEqual(total, 2_000_000)
        self.assertEqual(f, farm)
        self.assertEqual(st, {"bg_anim": False, "show_strip": False})     # 창 설정은 빠짐

    def test_merge_keeps_walk_taskbar(self):
        out = store.merge_settings({"walk_taskbar": False}, {"walk_taskbar": True, "bg_anim": False})
        self.assertEqual(out, {"walk_taskbar": False, "bg_anim": False})

    def test_merge_keeps_window_settings(self):
        cur = {"qt_pos": [1, 2], "topmost": True, "mini": False, "bg_anim": True}
        out = store.merge_settings(cur, {"bg_anim": False, "mini": True})
        self.assertEqual(out, {"bg_anim": False, "mini": False, "qt_pos": [1, 2], "topmost": True})

    def test_parse_import_rejects(self):
        for text in ("not json", "[]", json.dumps({"farm": {}}), json.dumps({"total": 1, "farm": {"crops": {}}}),
                     json.dumps({"total": -1, "farm": {"crops": []}})):
            with self.assertRaises(ValueError, msg=text):
                store.parse_import(text)

    def test_parse_import_old_settings(self):
        total, st, f = store.parse_import(json.dumps({"total": 3, "settings": None, "farm": {"crops": []}}))
        self.assertEqual((total, st, f["exp"]), (3, {}, 3))

    def test_export_name(self):
        self.assertRegex(store.export_name(0), r"^쌀먹_백업_\d{8}_\d{4}\.json$")

    def test_read_import_missing_file(self):
        with self.assertRaises(ValueError):
            store.read_import(os.path.join(self._tmp.name, "없음.json"))


def good_farm(coins):
    f = rich_farm()
    f["coins"] = coins
    return f


class AtomicSaveTest(TempSave):
    """C1: 저장은 원자적이고, 직전의 멀쩡한 파일은 .bak 으로 남음"""
    def test_backup_keeps_previous(self):
        self.assertTrue(store.save(10, {}, good_farm(1)))
        self.assertEqual(self.files(), ["data.json"])
        self.assertTrue(store.save(20, {}, good_farm(2)))
        self.assertEqual(self.files(), ["data.json", "data.json.bak"])
        self.assertEqual(self.read()["farm"]["coins"], 2)
        self.assertEqual(self.read(self.path + ".bak")["farm"]["coins"], 1)

    def test_failed_write_leaves_old_file(self):
        """쓰는 도중 실패해도 본 파일은 그대로 (예전에는 파일을 먼저 비워서 기록이 날아감)"""
        store.save(10, {}, good_farm(1))
        self.assertFalse(store.save(20, {"bad": object()}, good_farm(2)))     # json 으로 못 바꾸는 값
        self.assertEqual(self.read()["farm"]["coins"], 1)
        self.assertEqual(store.load()[2]["coins"], 1)

    def test_replace_failure_returns_false_and_logs(self):
        """C8: 실패를 알려 주고 로그에 남김. 본 파일은 그대로"""
        store.save(10, {}, good_farm(1))
        with mock.patch("os.replace", side_effect=PermissionError("잠김")):
            self.assertFalse(store.save(20, {}, good_farm(2)))
        self.assertIn("저장하지 못함", self.log.getvalue())
        self.assertEqual(self.read()["farm"]["coins"], 1)
        self.assertNotIn("data.json.tmp", self.files())
        self.assertTrue(store.save(30, {}, good_farm(3)))
        self.assertIn("저장이 다시 됨", self.log.getvalue())

    def test_crash_between_renames_reads_tmp(self):
        """본 파일을 .bak 으로 옮긴 직후에 꺼지면, 다 쓴 .tmp 가 최신 기록이라 그것을 읽음"""
        store.save(10, {}, good_farm(1))
        self.write({"total": 20, "settings": {}, "farm": good_farm(2)}, self.path + ".tmp")
        os.replace(self.path, self.path + ".bak")
        total, _, farm = store.load()
        self.assertEqual((total, farm["coins"]), (20, 2))
        self.assertEqual(store.last_load_kind, "")


class RecoverTest(TempSave):
    """C1: 깨진 파일은 백업에서 되살리거나, 남겨 둔 채 새로 시작하고 그 사실을 알림"""
    def test_good_file_no_note(self):
        store.save(10, {}, good_farm(1))
        store.load()
        self.assertEqual((store.last_load_kind, store.last_load_note), ("", ""))

    def test_broken_without_backup_is_preserved(self):
        broken = json.dumps({"total": 999, "settings": {}, "farm": good_farm(5)})[:-40]
        self.write(broken)
        self.assertEqual(store.load(), (0, {}, new_farm()))
        self.assertEqual(store.last_load_kind, "broken")
        self.assertIn("새로 시작", store.last_load_note)
        kept = [n for n in self.files() if n.startswith("data.json.broken-")]
        self.assertEqual(len(kept), 1)
        with open(os.path.join(self.dir, kept[0]), encoding="utf-8") as f:
            self.assertEqual(f.read(), broken)                 # 원래 내용 그대로
        self.assertIn(kept[0], store.last_load_note)
        store.save(0, {}, new_farm())                          # 자동 저장이 돌아도 남겨 둔 파일은 그대로
        self.assertIn(kept[0], self.files())

    def test_empty_file(self):
        self.write("")
        store.load()
        self.assertEqual(store.last_load_kind, "broken")

    def test_broken_with_backup_recovers(self):
        store.save(10, {}, good_farm(1))
        store.save(20, {}, good_farm(2))                      # .bak = coins 1
        self.write("{\"total\": 20, \"farm\": {\"crops")
        total, _, farm = store.load()
        self.assertEqual((total, farm["coins"]), (10, 1))
        self.assertEqual(store.last_load_kind, "backup")
        self.assertTrue(any(n.startswith("data.json.broken-") for n in self.files()))

    def test_main_and_backup_broken(self):
        self.write("{")
        self.write("[", self.path + ".bak")
        self.assertEqual(store.load()[2], new_farm())
        self.assertEqual(store.last_load_kind, "broken")
        self.assertEqual(len([n for n in self.files() if ".broken-" in n]), 2)

    def test_partly_bad_file_is_fixed_and_copied(self):
        f = good_farm(7)
        f["gems"] = "많이"
        self.write({"total": 10, "settings": {}, "farm": f})
        total, _, farm = store.load()
        self.assertEqual((farm["coins"], farm["gems"], farm["animals"]), (7, 0, rich_farm()["animals"]))
        self.assertEqual(store.last_load_kind, "fixed")
        self.assertIn("gems", store.last_load_note)
        self.assertIn("data.json", self.files())               # 본 파일은 그대로 두고 복사본을 남김
        self.assertTrue(any(n.startswith("data.json.broken-") for n in self.files()))

    def test_unmovable_broken_file_blocks_saving(self):
        self.write("{")
        with mock.patch.object(store, "_preserve", return_value=None):
            store.load()
        self.assertEqual(store.last_load_kind, "blocked")
        self.assertFalse(store.save(5, {}, new_farm()))
        with open(self.path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "{")                    # 덮어쓰지 않음
        store.load()                                           # 다음 실행에서는 다시 시도


class LoadValidationTest(TempSave):
    """C7: settings 가 dict 가 아니거나 total 이 이상해도 켜짐"""
    def test_settings_not_dict(self):
        for bad in (None, [], "x", 3):
            self.write({"total": 5, "settings": bad, "farm": new_farm()})
            self.assertEqual(store.load()[1], {}, bad)

    def test_total_bad(self):
        for bad in (-5, "많이", None, 1e400):
            self.write(json.dumps({"total": bad, "settings": {}, "farm": good_farm(3)}).replace("Infinity", "1e400"))
            total, _, farm = store.load()
            self.assertEqual((total, farm["coins"]), (0, 3), bad)


class StrictImportTest(TempSave):
    """C2: 불러오기는 이상한 값을 조용히 고치지 않고 ValueError(한국어 안내)"""
    def test_audit_sample_rejected(self):
        text = json.dumps({"total": 4_000_000, "farm": {"crops": [None], "coins": 9_999_999, "gems": 77}})
        with self.assertRaises(ValueError) as cm:
            store.parse_import(text)
        self.assertIn("올바르지 않아요", str(cm.exception))
        self.assertIn("crops[0]", str(cm.exception))

    def test_bad_fields_rejected(self):
        for mut in (lambda f: f.update(coins=float("inf")), lambda f: f.update(skins=None),
                    lambda f: f["animals"].update(dog="two"), lambda f: f["crops"].append("x")):
            f = rich_farm()
            mut(f)
            with self.assertRaises(ValueError):
                store.parse_import(json.dumps({"total": 1, "settings": {}, "farm": f}))

    def test_many_problems_are_shortened(self):
        f = rich_farm()
        f["crops"] += [None] * 8
        with self.assertRaises(ValueError) as cm:
            store.parse_import(json.dumps({"total": 1, "farm": f}))
        self.assertIn("외 3개", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
