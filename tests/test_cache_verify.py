"""받아 둔 서버 파일 바꿔치기 막기 (net/filecheck.py): 저장 폴더의 pets/ (서버 펫 그림)와 content/ (서버 스킨·효과·글꼴·작물)의
파일을 다른 파일로 바꿔도 그 파일을 쓰지 않고, 서버에서 진짜 파일을 다시 받아 스스로 고쳐지는지.
- 캐시만: 바꿔치기 찾기, 쓰지 않기, 다시 받기, 확인 기록(크기·시각), 바뀌지 않은 파일은 다시 읽지 않기, 오프라인, 지문 없는 행,
  캐시 목록의 이상한 경로.
- PetSync: 1분 확인은 모두 멀쩡하면 정책 번호만 묻고, 바꿔치기가 있을 때만 전체를 받음. 켤 때 바꿔치기된 파일은 쓰지 않음.
진짜 서버(가짜 서버 online_fake.FakeCloud)와 진짜 저장 폴더는 쓰지 않습니다."""
import hashlib
import os
import shutil
import stat
import tempfile
import time
import unittest
from unittest import mock

import test_window  # noqa: F401  (APPDATA 를 임시 폴더로 바꾸고 QApplication 을 만듦)
from content_files import font_bytes, restore_content, sheet_files, skin_data, font_data
from net_fake import closed_url
from online_fake import KEY, FakeCloud
from test_pets_server_core import make_gif
from test_policy import PolicySyncCase
from test_season_online import wait_until

from ssalmeok.core import animals  # noqa: E402
from ssalmeok.core import content  # noqa: E402
from ssalmeok.core.petfiles import sha_of  # noqa: E402
from ssalmeok.net import filecheck  # noqa: E402
from ssalmeok.net import pets as P  # noqa: E402
from ssalmeok.net.client import Client  # noqa: E402
from ssalmeok.net.content import ContentCache  # noqa: E402
from ssalmeok.paths import resource_path  # noqa: E402
from ssalmeok.ui import content_sync, pet_sync  # noqa: E402

OTHER_FONT = resource_path(os.path.join("fonts", "Gaegu-Regular.ttf"))


def put_pet(cloud, aid, seed, sha=True):
    """가짜 서버에 펫 하나 (모션 GIF 셋 + 행). {모션: 내용}"""
    motions, files = {}, {}
    for i, m in enumerate(P.MOTIONS):
        data = make_gif(frames=i + 2, seed=seed + i)
        path = f"{aid}/{aid}_{m}_32px.gif"
        cloud.pet_objects[path] = data
        files[m] = data
        motions[m] = {"path": path, "size": 32, "frames": i + 2, "sha": sha_of(data) if sha else None}
    cloud.pet_rows[aid] = {"id": aid, "name": aid, "weight": 1, "status": "active", "fps": None, "motions": motions,
                           "rev": 1, "updated_at": "t"}
    return files


def read(path):
    with open(path, "rb") as f:
        return f.read()


def swap(dest, src_path=None, data=None):
    """dest 를 다른 파일 내용으로 바꿈 (플레이어가 탐색기에서 덮어쓴 것처럼)"""
    if data is None:
        data = read(src_path)
    with open(dest, "wb") as f:
        f.write(data)


def anon(url):
    return Client(url, KEY, retries=0, sleep=lambda s: None, timeout=3)


class CacheBase(unittest.TestCase):
    def setUp(self):
        self.addCleanup(restore_content)
        self.addCleanup(lambda: (animals.apply_server([]), animals.reload()))
        self.cloud = FakeCloud()
        self.addCleanup(self.cloud.close)
        self.tmp = tempfile.mkdtemp(prefix="ssalmeok_verify_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        filecheck.forget()

    def pet_downloads(self):
        return [r.path for r in self.cloud.srv.requests if r.path.startswith("/storage/v1/object/public/pets/")]

    def content_downloads(self):
        return [r.path for r in self.cloud.srv.requests if r.path.startswith("/storage/v1/object/public/content/")]


# ---------- 펫 캐시 ----------
class PetCacheVerifyTest(CacheBase):
    def setUp(self):
        super().setUp()
        self.owl = put_pet(self.cloud, "zz_owl", 10)        # 가진 펫
        self.rare = put_pet(self.cloud, "zz_rare", 50)      # 귀한 펫
        self.cache = P.PetCache(self.tmp, anon(self.cloud.url))
        self.cache.sync()
        self.walk = self.cache.file_path("zz_owl/zz_owl_walk_32px.gif")
        self.rare_walk = self.cache.file_path("zz_rare/zz_rare_walk_32px.gif")

    def ids(self, cache=None):
        return [a["id"] for a in (cache or self.cache).animals()]

    def test_swap_detected_not_used_and_restored(self):
        swap(self.walk, self.rare_walk)
        self.assertEqual(self.cache.bad_files(), {"zz_owl/zz_owl_walk_32px.gif"})
        self.assertEqual(self.ids(), ["zz_rare"])                       # 바꿔치기된 펫은 그림이 없는 펫처럼
        self.assertTrue(os.path.exists(self.walk))                      # 읽기만 하는 확인은 지우지 않음
        n = len(self.pet_downloads())
        res = self.cache.sync()
        self.assertEqual(res["updated"], ["zz_owl"])                     # 바꿔치기된 펫만 다시 받음
        self.assertEqual(len(self.pet_downloads()), n + 3)
        self.assertEqual(read(self.walk), self.owl["walk"])              # 진짜 그림으로 돌아옴
        self.assertEqual(self.ids(), ["zz_owl", "zz_rare"])
        self.assertEqual(self.cache.bad_files(), set())
        rec = self.cache.load_index()["checked"]["zz_owl/zz_owl_walk_32px.gif"]
        self.assertEqual(rec["st"], filecheck.stat_of(self.walk))       # 확인 기록도 새 파일로
        self.assertEqual(rec["sha"], hashlib.sha256(self.owl["walk"]).hexdigest())

    def test_verify_removes_and_next_sync_restores(self):
        swap(self.walk, self.rare_walk)
        self.assertEqual(self.cache.verify(), {"zz_owl/zz_owl_walk_32px.gif"})
        self.assertFalse(os.path.exists(self.walk))                     # 지워서 평소 받기 길이 다시 받게
        self.assertEqual(self.ids(), ["zz_rare"])
        self.assertEqual(self.cache.sync()["updated"], ["zz_owl"])
        self.assertEqual(read(self.walk), self.owl["walk"])

    def test_unchanged_files_are_not_rehashed(self):
        filecheck.forget()                                             # 다시 켠 것처럼 (메모리 기록 없음)
        h = filecheck.hashes
        self.cache.animals()
        self.cache.bad_files()
        self.assertEqual(filecheck.hashes, h)                           # 화면 스레드: 받을 때 적은 크기·시각 그대로, 읽지 않음
        self.assertEqual(self.cache.verify(), set())
        self.assertEqual(filecheck.hashes, h + 6)                       # 확인 스레드의 이번 실행 첫 확인만 모두 읽음
        self.assertEqual(self.cache.verify(), set())
        self.cache.animals()
        self.assertEqual(filecheck.hashes, h + 6)                       # 그 뒤로는 읽지 않음
        os.utime(self.walk, ns=(time.time_ns(), time.time_ns() + 5_000_000_000))   # 내용은 그대로, 시각만 바뀜
        self.assertEqual(self.cache.verify(), set())
        self.assertEqual(filecheck.hashes, h + 7)                       # 그 파일만 다시 읽음
        self.assertEqual(self.cache.verify(), set())
        self.assertEqual(filecheck.hashes, h + 7)

    def test_upgrade_without_records_hashes_once(self):
        index = self.cache.load_index()
        index.pop("checked")                                           # 예전 버전이 만든 캐시 목록
        self.cache._save_index(index)
        filecheck.forget()
        h = filecheck.hashes
        self.assertEqual(self.ids(), ["zz_owl", "zz_rare"])            # 화면 스레드(켤 때): 읽어서 확인, 적지는 않음
        self.assertEqual(filecheck.hashes, h + 6)
        self.assertNotIn("checked", self.cache.load_index())
        self.assertEqual(self.cache.verify(), set())                   # 확인 스레드: 첫 확인은 모두 읽고 적음
        self.assertEqual(len(self.cache.load_index()["checked"]), 6)
        h = filecheck.hashes
        filecheck.forget()                                             # 다음에 켬: 화면 스레드는 기록으로 건너뜀
        self.assertEqual(self.ids(), ["zz_owl", "zz_rare"])
        self.assertEqual(filecheck.hashes, h)

    def test_forged_record_found_by_first_background_verify(self):
        swap(self.walk, self.rare_walk)
        index = self.cache.load_index()                                # 기록을 바꾼 파일에 맞춰 손으로 고침
        index["checked"]["zz_owl/zz_owl_walk_32px.gif"] = {"st": filecheck.stat_of(self.walk),
                                                           "sha": hashlib.sha256(self.owl["walk"]).hexdigest()}
        self.cache._save_index(index)
        filecheck.forget()                                             # 다시 켬
        self.assertEqual(self.cache.bad_files(), set())                # 화면 스레드는 기록으로 건너뛰어 못 알아봄
        self.assertEqual(self.cache.verify(), {"zz_owl/zz_owl_walk_32px.gif"})   # 확인 스레드의 첫 확인이 찾음
        self.assertFalse(os.path.exists(self.walk))
        self.assertEqual(self.cache.sync()["updated"], ["zz_owl"])
        self.assertEqual(read(self.walk), self.owl["walk"])

    def test_read_only_swapped_file_is_restored(self):
        swap(self.walk, self.rare_walk)
        os.chmod(self.walk, stat.S_IREAD)                              # 읽기 전용으로 바꿔 지우기를 막음
        self.assertEqual(self.cache.verify(), {"zz_owl/zz_owl_walk_32px.gif"})
        self.assertFalse(os.path.exists(self.walk))
        self.assertEqual(self.cache.sync()["updated"], ["zz_owl"])
        self.assertEqual(read(self.walk), self.owl["walk"])
        dest = os.path.join(self.tmp, "ro.bin")                        # 읽기 전용 파일 위에 바꿔 넣기
        swap(dest, data=b"old")
        os.chmod(dest, stat.S_IREAD)
        part = dest + ".part"
        swap(part, data=b"new")
        filecheck.replace(part, dest)
        self.assertEqual(read(dest), b"new")

    def test_offline_swap_not_used(self):
        offline = P.PetCache(self.tmp, anon(closed_url()))
        swap(self.walk, self.rare_walk)
        self.assertTrue(offline.sync()["offline"])
        self.assertEqual(self.ids(offline), ["zz_rare"])
        offline.verify()
        self.assertEqual(self.ids(offline), ["zz_rare"])                # 서버에 닿을 때까지 계속 안 씀
        self.cache.sync()
        self.assertEqual(read(self.walk), self.owl["walk"])

    def test_rows_without_sha_use_recorded_hash(self):
        old = put_pet(self.cloud, "zz_old", 90, sha=False)
        self.cache.sync()
        path = self.cache.file_path("zz_old/zz_old_idle_32px.gif")
        self.assertEqual(self.cache.load_index()["checked"]["zz_old/zz_old_idle_32px.gif"]["sha"],
                         hashlib.sha256(old["idle"]).hexdigest())
        swap(path, self.rare_walk)
        self.assertNotIn("zz_old", self.ids())
        self.assertEqual(self.cache.sync()["updated"], ["zz_old"])     # rev 는 그대로여도 다시 받음
        self.assertEqual(read(path), old["idle"])

    def test_index_tampering(self):
        outside = os.path.join(self.tmp, "data.json")
        swap(outside, data=b"{}")
        index = self.cache.load_index()
        index["pets"]["zz_owl"]["files"]["walk"] = "../data.json"       # 캐시 폴더 밖
        index["pets"]["zz_rare"]["shas"]["walk"] = "0" * 16              # 지문을 손으로 고침
        self.cache._save_index(index)
        self.assertNotIn("zz_owl", self.ids())
        self.cache.verify()
        self.assertTrue(os.path.exists(outside))                       # 캐시 폴더 밖 파일은 지우지 않음
        self.assertEqual(sorted(self.cache.sync()["updated"]), ["zz_owl", "zz_rare"])   # 서버 정보로 다시
        self.assertEqual(self.ids(), ["zz_owl", "zz_rare"])


# ---------- 콘텐츠 캐시 ----------
class ContentCacheVerifyTest(CacheBase):
    def setUp(self):
        super().setUp()
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files((255, 0, 0)))
        self.cloud.put_content("skin", "gold", skin_data(name="금빛"), sheet_files((255, 200, 0)))
        self.cloud.put_content("font", "srvfont", font_data(), {"font": font_bytes()})
        self.cache = ContentCache(self.tmp, anon(self.cloud.url))
        self.cache.sync(server_now=self.cloud.server_time())
        self.neon = self.cache.file_path("skin/neon/normal.png")
        self.font = self.cache.file_path("font/srvfont/font.ttf")

    def keys(self, cache=None):
        return sorted(f"{it['kind']}/{it['id']}" for it in (cache or self.cache).items(self.cloud.server_time()))

    def test_skin_sheet_swap(self):
        original = read(self.neon)
        swap(self.neon, self.cache.file_path("skin/gold/normal.png"))
        self.assertEqual(self.keys(), ["font/srvfont", "skin/gold"])     # 그 스킨은 내장·기본 모양으로
        content.apply_server(self.cache.items(self.cloud.server_time()))
        self.assertIsNone(content.get("skin", "neon"))
        n = len(self.content_downloads())
        res = self.cache.sync(server_now=self.cloud.server_time())
        self.assertEqual(res["updated"], ["skin/neon"])
        self.assertEqual(len(self.content_downloads()), n + 2)
        self.assertEqual(read(self.neon), original)
        self.assertEqual(self.keys(), ["font/srvfont", "skin/gold", "skin/neon"])
        self.assertEqual(self.cache.load_index()["checked"]["skin/neon/normal.png"]["st"], filecheck.stat_of(self.neon))

    def test_font_swap_not_registered(self):
        from ssalmeok.ui.theme import style
        swap(self.font, OTHER_FONT)
        content_sync.apply_cached(cache=self.cache, now=self.cloud.server_time())
        self.assertIsNone(content.get("font", "srvfont"))                # 표에 없으니 등록도 하지 않음
        style.register_fonts()
        st = os.stat(self.font)
        self.assertNotIn((os.path.normcase(os.path.abspath(self.font)), st.st_size, st.st_mtime_ns), style._REGISTERED)
        self.cache.sync(server_now=self.cloud.server_time())
        self.assertEqual(read(self.font), font_bytes())
        content_sync.apply_cached(cache=self.cache, now=self.cloud.server_time())
        self.assertEqual(content.file_of("font", "srvfont", "font"), self.font)

    def test_bad_id_in_index_is_ignored(self):
        outside = os.path.join(self.tmp, "x", "normal.png")
        os.makedirs(os.path.dirname(outside), exist_ok=True)
        swap(outside, data=b"keep")
        bad_id = "..\\..\\x"
        index = self.cache.load_index()
        index["items"][f"skin/{bad_id}"] = {"kind": "skin", "id": bad_id, "data": {}, "status": "active", "sort": 0,
                                            "rev": 1, "paths": {"normal": f"skin/{bad_id}/normal.png"},
                                            "shas": {"normal": "0" * 16}}
        self.cache._save_index(index)
        self.cache.verify()
        self.assertEqual(read(outside), b"keep")                       # 캐시 폴더 밖은 건드리지 않음
        self.assertNotIn(f"skin/{bad_id}", self.keys())

    def test_offline_and_unchanged(self):
        self.cache.verify()                                            # 이번 실행 첫 확인 (모두 읽음)
        h = filecheck.hashes
        self.cache.verify()
        self.assertEqual(filecheck.hashes, h)
        offline = ContentCache(self.tmp, anon(closed_url()))
        swap(self.neon, self.cache.file_path("skin/gold/normal.png"))
        self.assertTrue(offline.sync()["offline"])
        self.assertNotIn("skin/neon", self.keys(offline))
        self.assertEqual(offline.verify(), {"skin/neon/normal.png"})
        self.assertFalse(os.path.exists(self.neon))
        self.assertNotIn("skin/neon", self.keys(offline))


# ---------- PetSync ----------
class PetSyncVerifyTest(PolicySyncCase):
    def setUp(self):
        super().setUp()
        filecheck.forget()
        self.addCleanup(restore_content)
        self.owl = put_pet(self.cloud, "zz_owl", 10)
        put_pet(self.cloud, "zz_rare", 50)
        self.cloud.put_content("skin", "neon", skin_data(), sheet_files((255, 0, 0)))
        self.cloud.put_content("skin", "gold", skin_data(name="금빛"), sheet_files((255, 200, 0)))
        self.pets_root = os.path.join(self.tmp.name, P.CACHE_DIR)
        self.walk = os.path.join(self.pets_root, "zz_owl", "zz_owl_walk_32px.gif")
        self.rare_walk = os.path.join(self.pets_root, "zz_rare", "zz_rare_walk_32px.gif")
        self.neon = os.path.join(self.tmp.name, "content", "skin", "neon", "normal.png")
        self.gold = os.path.join(self.tmp.name, "content", "skin", "gold", "normal.png")

    def counts(self):
        return self.rpc("policy_head"), self.rpc("game_policy"), self.reads("pets"), self.reads("content")

    def started(self, client=None):
        s = self.sync(client=client)
        s.check_now()
        self.wait(s)
        return s

    def test_tick_does_full_check_only_when_something_is_wrong(self):
        s = self.started()
        self.assertEqual(s.version, self.cloud.policy_version)
        neon = read(self.neon)
        head, game, pets, cont = self.counts()
        h = filecheck.hashes
        for _ in range(3):                                              # 모두 멀쩡: 번호만, 파일은 os.stat 만
            self.assertTrue(s.tick())
            self.wait(s)
        self.assertEqual(self.counts(), (head + 3, game, pets, cont))
        self.assertEqual(filecheck.hashes, h)
        self.assertEqual(s.repairs, 0)
        gen = animals.generation()
        swap(self.walk, self.rare_walk)
        swap(self.neon, self.gold)
        with mock.patch.object(content_sync, "refresh") as refresh:
            self.assertTrue(s.tick())
            self.wait(s)
        self.assertEqual(self.counts(), (head + 3, game + 1, pets + 1, cont + 1))   # 번호는 묻지 않고 전체
        self.assertEqual((read(self.walk), read(self.neon)), (self.owl["walk"], neon))
        self.assertEqual((s.repairs, s._repair), (1, False))
        self.assertGreater(animals.generation(), gen)                   # 읽어 둔 그림을 버리게
        refresh.assert_called_once_with(s.ctl)
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)
        s.tick()
        self.wait(s)
        self.assertEqual(self.counts(), (head + 4, game + 1, pets + 1, cont + 1))

    def test_persistent_failure_backs_off(self):
        s = self.started()
        swap(self.neon, self.gold)
        self.cloud.content_fail = (500, {"message": "고장"})
        cont = self.reads("content")
        for _ in range(4):
            s.tick()
            self.wait(s)
        self.assertEqual(self.reads("content"), cont + 2)               # 두 번 이어 실패하면 그 뒤 1분 확인은 번호만
        self.assertTrue(s._repair_content)
        self.assertFalse(s._repair_pets)                                # 펫은 따로: 붙잡히지 않음
        self.assertIsNone(content.get("skin", "neon"))                  # 그동안 바꿔치기된 그림은 안 씀
        self.cloud.content_fail = None
        s._repair_at -= pet_sync.REPAIR_BACKOFF_S                      # 10분 지남
        s.tick()
        self.wait(s)
        self.assertEqual(self.reads("content"), cont + 3)
        self.assertFalse(s._repair)
        self.assertEqual(s._repair_tries, 0)
        self.assertIsNotNone(content.get("skin", "neon"))

    def test_offline_tick_falls_back_until_server_is_back(self):
        s = self.started()
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)
        self.assertIsNotNone(content.get("skin", "neon"))
        online = (s.cache, s.content_cache)
        s.cache = P.PetCache(self.tmp.name, Client(closed_url(), KEY, retries=0))
        s.content_cache = ContentCache(self.tmp.name, s.cache.client)
        swap(self.walk, self.rare_walk)
        swap(self.neon, self.gold)
        s.tick()
        self.wait(s)
        self.assertEqual(s.last, pet_sync.OFFLINE)
        self.assertNotIn("zz_owl", animals.ANIMAL_BY_ID)                # 바꿔치기된 그림 대신 '그림 없음'
        self.assertIsNone(content.get("skin", "neon"))                  # 기본 모양
        self.assertFalse(os.path.exists(self.walk))
        self.assertTrue(s._repair)
        s.cache, s.content_cache = online
        head, game, pets, cont = self.counts()
        s.tick()                                                        # 서버에 다시 닿음: 번호가 같아도 전체
        self.wait(s)
        self.assertEqual(self.counts(), (head, game + 1, pets + 1, cont + 1))
        self.assertEqual(read(self.walk), self.owl["walk"])
        self.assertIn("zz_owl", animals.ANIMAL_BY_ID)
        self.assertIsNotNone(content.get("skin", "neon"))
        self.assertFalse(s._repair)

    def test_start_does_not_use_swapped_files(self):
        s = self.started()
        s.stop()
        animals.apply_server([])
        restore_content()
        swap(self.walk, self.rare_walk)
        swap(self.neon, self.gold)
        filecheck.forget()                                              # 다시 켬
        off = pet_sync.PetSync(self.controller(), cache=P.PetCache(self.tmp.name, Client(closed_url(), KEY, retries=0)),
                               clock=self.clock)
        self.addCleanup(off.stop)
        with mock.patch.object(pet_sync, "PET_SYNC_FIRST_MS", 10 ** 9):
            off.start()
        self.assertIn("zz_rare", animals.ANIMAL_BY_ID)
        self.assertNotIn("zz_owl", animals.ANIMAL_BY_ID)
        self.assertIsNone(content.get("skin", "neon"))
        self.assertTrue(off._repair)                                    # 첫 확인에서 다시 받음
        self.assertTrue(os.path.exists(self.walk))                      # 켤 때(화면 스레드)는 읽기만

    def test_legacy_minute_tick_checks_files_locally(self):
        self.cloud.drop_policy()
        s = self.started()
        self.assertEqual(s.mode, pet_sync.LEGACY)
        pets = self.reads("pets")
        self.assertFalse(s.tick())                                      # 5분 전, 멀쩡: 서버에 묻지 않음
        self.assertEqual(self.reads("pets"), pets)
        swap(self.walk, self.rare_walk)
        self.assertTrue(s.tick())                                       # 바꿔치기: 바로 전체
        self.wait(s)
        self.assertEqual(self.reads("pets"), pets + 1)
        self.assertEqual(read(self.walk), self.owl["walk"])


if __name__ == "__main__":
    unittest.main()
