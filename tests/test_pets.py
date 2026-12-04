"""펫 관리 도구(devtools/pets.py) 테스트: GIF 헤더, zip 풀기, 모션 짐작, 배치, id·가중치 검사, animals.json 읽고 쓰기,
추가·수정(id 변경 포함)·삭제. 모두 임시 폴더에서 하고 resources/animals 는 읽기만 합니다.
실행:  uv run python -m unittest discover tests"""
import json
import os
import shutil
import struct
import tempfile
import unittest
import zipfile

from ssalmeok.core import animals
from ssalmeok.devtools import pets
from ssalmeok.devtools.pets import AnimalsJson, Board, PetError
from ssalmeok.paths import resource_path

REAL_JSON = resource_path(os.path.join("animals", "animals.json"))
SHIBA = resource_path(os.path.join("animals", "g_shiba"))


def make_gif(w=32, h=32, frames=3, comment=b"", local_table=False, trailer=True):
    """작은 GIF 바이트. 그림은 1x1 이지만 헤더(논리 화면)는 w x h. comment 가 있으면 주석 확장을 넣습니다."""
    out = bytearray(b"GIF89a" + struct.pack("<HHBBB", w, h, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff")
    out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"          # 반복 확장
    if comment:
        out += b"\x21\xfe" + bytes([len(comment)]) + comment + b"\x00"
    for _ in range(frames):
        out += b"\x21\xf9\x04\x00\x0a\x00\x00\x00"                   # 그래픽 제어 (100ms)
        packed = 0x80 if local_table else 0
        out += b"\x2c" + struct.pack("<HHHHB", 0, 0, 1, 1, packed)
        if local_table:
            out += b"\x00\x00\x00\xff\xff\xff"
        out += b"\x02\x02\x44\x01\x00"                               # LZW 2, 데이터 2바이트, 끝
    if trailer:
        out += b"\x3b"
    return bytes(out)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)


class GifTest(TmpCase):
    def test_size_and_frames(self):
        self.assertEqual(pets.gif_info_bytes(make_gif(48, 40, 5)), {"width": 48, "height": 40, "frames": 5})

    def test_extension_bytes_are_skipped(self):
        # 주석 안의 0x2C(',') 를 프레임으로 세면 안 됨
        data = make_gif(32, 32, 2, comment=b",,,,\x2c\x2c" * 3)
        self.assertEqual(pets.gif_info_bytes(data)["frames"], 2)

    def test_local_color_table(self):
        self.assertEqual(pets.gif_info_bytes(make_gif(64, 64, 4, local_table=True))["frames"], 4)

    def test_truncated_counts_whole_frames(self):
        data = make_gif(32, 32, 3, trailer=False)
        self.assertEqual(pets.gif_info_bytes(data[:-3])["frames"], 2)       # 마지막 프레임 데이터가 잘림
        self.assertEqual(pets.gif_info_bytes(data)["frames"], 3)             # 끝 표시가 없어도 온전하면 셈

    def test_not_gif(self):
        for data in (b"", b"PNG.....", b"GIF89a\x00\x00"):
            with self.assertRaises(PetError):
                pets.gif_info_bytes(data)
        with self.assertRaises(PetError):
            pets.gif_info_bytes(make_gif(0, 32))
        with self.assertRaises(PetError):
            pets.gif_info_bytes(make_gif(32, 32, 0))

    def test_real_gifs(self):
        info = pets.gif_info(os.path.join(SHIBA, "g_shiba_walk_32px.gif"))
        self.assertEqual((info["width"], info["height"]), (32, 32))
        self.assertGreater(info["frames"], 1)
        big = resource_path(os.path.join("animals", "jin_kosongi_santa", "jin_kosongi_santa_walk_64px.gif"))
        self.assertEqual(pets.gif_info(big)["width"], 64)

    def test_missing_file(self):
        with self.assertRaises(PetError):
            pets.gif_info(self.path("없음.gif"))


class ZipTest(TmpCase):
    def make_zip(self, entries, utf8=True):
        zp = self.path("in.zip")
        with zipfile.ZipFile(zp, "w") as zf:
            for name, data in entries:
                zf.writestr(name, data)
        return zp

    def test_extract(self):
        g = make_gif()
        zp = self.make_zip([("cat/walk.gif", g), ("cat/sub/idle.GIF", g), ("__MACOSX/cat/._walk.gif", b"junk"),
                            ("._rest.gif", b"junk"), ("readme.txt", b"hi"), ("cat/folder/", b""),
                            ("other/walk.gif", g), ("../../evil.gif", g)])
        dest = self.path("out")
        got = pets.extract_zip(zp, dest)
        self.assertEqual([x["name"] for x in got], ["cat/walk.gif", "cat/sub/idle.GIF", "other/walk.gif", "evil.gif"])
        for x in got:
            self.assertEqual(os.path.dirname(x["path"]), dest)               # 모두 dest 바로 아래 (밖으로 안 나감)
            self.assertEqual(pets.gif_info(x["path"])["frames"], 3)
        self.assertEqual(len({x["path"] for x in got}), 4)                   # 같은 이름은 겹치지 않게
        self.assertFalse(os.path.exists(self.path("evil.gif")))

    def test_bad_zip(self):
        bad = write(self.path("bad.zip"), b"not a zip")
        with self.assertRaises(PetError):
            pets.extract_zip(bad, self.path("out"))

    def test_empty(self):
        self.assertEqual(pets.extract_zip(self.make_zip([("a.txt", b"x")]), self.path("out")), [])


class GuessTest(unittest.TestCase):
    def test_guess(self):
        cases = {"g_shiba_walk_32px.gif": "walk", "Running.gif": "walk", "cat-move.gif": "walk", "걷기.gif": "walk",
                 "idle.gif": "idle", "standing2.gif": "idle", "멈춤.gif": "idle", "대기.gif": "idle",
                 "rest.gif": "rest", "cat_SLEEP.gif": "rest", "sitting.gif": "rest", "쉬기.gif": "rest",
                 "forest.gif": None, "cat.gif": None, "sit_idle.gif": None, "remove.gif": None,
                 "walk/1.gif": "walk", "pack.zip/sleep/cat.gif": "rest", "idle/cat_walk.gif": "walk"}
        for name, want in cases.items():
            self.assertEqual(pets.guess_motion(name), want, name)


class BoardTest(unittest.TestCase):
    def test_auto_place_and_move(self):
        b = Board()
        self.assertEqual(b.add(1, "walk.gif"), "walk")
        self.assertEqual(b.add(2, "walk2.gif"), "queue")          # 칸이 차 있으면 대기열
        self.assertEqual(b.add(3, "a.gif"), "queue")
        self.assertEqual(b.slots, {"walk": 1, "idle": None, "rest": None})
        self.assertTrue(b.move(3, "idle"))
        self.assertEqual((b.slots["idle"], b.queue), (3, [2]))
        self.assertTrue(b.move(2, "walk"))                        # 대기열 -> 찬 칸: 있던 것은 대기열로
        self.assertEqual((b.slots["walk"], b.queue), (2, [1]))
        self.assertTrue(b.move(2, "idle"))                        # 칸 -> 찬 칸: 서로 바꿈
        self.assertEqual(b.slots, {"walk": 3, "idle": 2, "rest": None})
        self.assertTrue(b.move(3, "queue"))
        self.assertEqual((b.slots["walk"], b.queue), (None, [1, 3]))
        self.assertFalse(b.move(3, "queue"))                      # 이미 거기
        self.assertFalse(b.move(99, "walk"))                      # 없는 항목
        self.assertFalse(b.move(1, "jump"))                       # 없는 칸
        self.assertEqual(b.placed(), {"idle": 2})
        b.remove(2)
        self.assertEqual(b.placed(), {})


class CheckTest(unittest.TestCase):
    def test_id(self):
        self.assertEqual(pets.check_id("g_new_1", {"cat"}), "")
        for bad in ("", "Cat", "고양이", "a-b", "a b", "a.b"):
            self.assertTrue(pets.check_id(bad, set()), bad)
        self.assertIn("이미", pets.check_id("cat", {"cat"}))

    def test_weight(self):
        self.assertEqual(pets.parse_weight(""), 1)
        self.assertEqual(pets.parse_weight(" 0.5 "), 0.5)
        self.assertEqual(pets.parse_weight("2.0"), 2)
        self.assertIsInstance(pets.parse_weight("2.0"), int)
        for bad in ("0", "-1", "abc", "inf", "nan"):
            with self.assertRaises(PetError, msg=bad):
                pets.parse_weight(bad)


SAMPLE = ('[\n {\n  "id": "cat",\n  "name": "고양이"\n },\n {\n  "id": "bear",\n  "name": "곰",\n  "fps": {\n   "walk": 10\n  },\n'
          '  "frames": {\n   "walk": 4\n  }\n },\n {"id": "g_fox", "name": "(근)여우", "weight": 0.5}\n]')


class JsonTest(TmpCase):
    def test_real_file_round_trip(self):
        with open(REAL_JSON, "rb") as f:
            raw = f.read()
        p = write(self.path("animals.json"), raw)
        doc = AnimalsJson.load(p)
        self.assertEqual(doc.dumps().encode("utf-8"), raw)
        for it in doc.items:                                      # 모든 항목을 다시 만들어도 같은 글자
            doc.touch(it)
        self.assertEqual(doc.dumps().encode("utf-8"), raw)
        self.assertEqual(doc.ids(), [a["id"] for a in json.loads(raw.decode("utf-8-sig"))])

    def test_styles_bom_crlf(self):
        for bom, nl in (("", "\n"), ("﻿", "\r\n")):
            text = bom + SAMPLE.replace("\n", nl) + nl
            p = write(self.path("animals.json"), text.encode("utf-8"))
            doc = AnimalsJson.load(p)
            for it in doc.items:
                doc.touch(it)
            self.assertEqual(doc.dumps(), text)
            doc.add({"id": "new", "name": "새"})
            doc.save()
            with open(p, "rb") as f:
                out = f.read().decode("utf-8")
            self.assertTrue(out.startswith(bom + "[" + nl))
            self.assertIn(f'}},{nl} {{{nl}  "id": "new",{nl}  "name": "새"{nl} }}{nl}]{nl}', out)
            self.assertEqual([a["id"] for a in json.loads(out.lstrip("﻿"))], ["cat", "bear", "g_fox", "new"])

    def test_missing_file_starts_with_defaults(self):
        doc = AnimalsJson.load(self.path("없음.json"))
        self.assertEqual(doc.ids(), [a for a, _ in animals.DEFAULT_ANIMALS])

    def test_broken_file(self):
        for text in ("{}", "[1, 2]", '[{"id": "a"} {"id": "b"}]', '[{"id": "a"}] x', "["):
            p = write(self.path("animals.json"), text.encode("utf-8"))
            with self.assertRaises(PetError, msg=text):
                AnimalsJson.load(p)


class OpsTest(TmpCase):
    """임시 resources/animals 에서 추가·수정·삭제"""

    def setUp(self):
        super().setUp()
        self.root = self.path("animals")
        write(os.path.join(self.root, "animals.json"), SAMPLE.encode("utf-8"))
        write(os.path.join(self.root, "bear", "bear_sheet.png"), b"png")
        write(os.path.join(self.root, "bear", "bear_walk_32px.gif"), make_gif())
        write(os.path.join(self.root, "bear", "notes.txt"), b"x")
        self.src = {m: write(self.path("src", f"{m}.gif"), make_gif(32, 32, i + 2)) for i, m in enumerate(pets.MOTIONS)}

    def read_json(self):
        with open(os.path.join(self.root, "animals.json"), encoding="utf-8") as f:
            text = f.read()
        return text, json.loads(text)

    def test_add(self):
        before, _ = self.read_json()
        src = dict(self.src, rest=write(self.path("src", "big.gif"), make_gif(64, 64)))
        plan = pets.plan_add(self.root, "g_new", src)
        self.assertEqual([os.path.basename(p) for _, _, p in plan],
                         ["g_new_walk_32px.gif", "g_new_idle_32px.gif", "g_new_rest_64px.gif"])
        data = pets.add_pet(self.root, "g_new", " 새 펫 ", "0.5", src)
        self.assertEqual(data, {"id": "g_new", "name": "새 펫", "weight": 0.5})
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "g_new"))),
                         ["g_new_idle_32px.gif", "g_new_rest_64px.gif", "g_new_walk_32px.gif"])
        text, items = self.read_json()
        self.assertEqual(items[-1], data)
        self.assertTrue(text.startswith(before[:-2]))             # 앞의 글자는 그대로 (끝의 "\n]" 앞까지)
        self.assertTrue(text.endswith(' {\n  "id": "g_new",\n  "name": "새 펫",\n  "weight": 0.5\n }\n]'))
        pets.add_pet(self.root, "g_one", "하나", "", self.src)
        self.assertNotIn("weight", self.read_json()[1][-1])        # 가중치 1 은 적지 않음

    def test_add_errors(self):
        cases = [("cat", "고양이2", self.src), ("Bad", "x", self.src), ("ok", "", self.src),
                 ("ok", "x", dict(self.src, idle=None)), ("ok", "x", dict(self.src, rest=self.path("src", "없음.gif")))]
        for aid, name, src in cases:
            with self.assertRaises(PetError):
                pets.add_pet(self.root, aid, name, "", src)
        notgif = write(self.path("src", "x.gif"), b"nope")
        with self.assertRaises(PetError):
            pets.add_pet(self.root, "ok", "x", "", dict(self.src, walk=notgif))
        os.makedirs(os.path.join(self.root, "orphan"))
        with self.assertRaises(PetError):
            pets.add_pet(self.root, "orphan", "x", "", self.src)  # 폴더만 남아 있는 id
        self.assertFalse(os.path.exists(os.path.join(self.root, "ok")))
        self.assertEqual([a["id"] for a in self.read_json()[1]], ["cat", "bear", "g_fox"])

    def test_update_name_weight_and_motion(self):
        pets.update_pet(self.root, "g_fox", "g_fox", "여우!", "1")
        text, items = self.read_json()
        self.assertEqual(items[2], {"id": "g_fox", "name": "여우!"})
        self.assertIn(' {"id": "g_fox", "name": "여우!"}\n]', text)  # 한 줄 항목은 한 줄로
        big = write(self.path("src", "big.gif"), make_gif(64, 64))
        pets.update_pet(self.root, "bear", "bear", "곰", "", {"walk": big})
        names = sorted(os.listdir(os.path.join(self.root, "bear")))
        self.assertEqual(names, ["bear_sheet.png", "bear_walk_64px.gif", "notes.txt"])   # 크기가 달라도 예전 파일은 지움
        self.assertEqual(self.read_json()[1][1]["fps"], {"walk": 10})

    def test_rename(self):
        pets.update_pet(self.root, "bear", "big_bear", "큰곰", "0.2", {"idle": self.src["idle"]})
        self.assertFalse(os.path.exists(os.path.join(self.root, "bear")))
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "big_bear"))),
                         ["big_bear_idle_32px.gif", "big_bear_sheet.png", "big_bear_walk_32px.gif", "notes.txt"])
        items = self.read_json()[1]
        self.assertEqual([a["id"] for a in items], ["cat", "big_bear", "g_fox"])   # 자리 그대로
        self.assertEqual(list(items[1]), ["id", "name", "fps", "frames", "weight"])
        self.assertEqual((items[1]["frames"], items[1]["weight"]), ({"walk": 4}, 0.2))
        with self.assertRaises(PetError):
            pets.update_pet(self.root, "big_bear", "cat", "x", "")   # 있는 id
        with self.assertRaises(PetError):
            pets.update_pet(self.root, "nobody", "x", "x", "")
        pets.update_pet(self.root, "cat", "kitty", "고양이", "")     # 폴더가 없는 펫도 id 는 바뀜
        self.assertEqual(self.read_json()[1][0]["id"], "kitty")

    def test_delete(self):
        got = []

        def fake_trash(path):
            got.append(path)
            shutil.rmtree(path)
            return True

        pets.delete_pet(self.root, "bear", fake_trash)
        self.assertEqual(got, [os.path.join(self.root, "bear")])
        self.assertFalse(os.path.exists(os.path.join(self.root, "bear")))
        self.assertEqual([a["id"] for a in self.read_json()[1]], ["cat", "g_fox"])
        with self.assertRaises(PetError):
            pets.delete_pet(self.root, "bear", fake_trash)

    def test_delete_trash_fails(self):
        with self.assertRaises(PetError):
            pets.delete_pet(self.root, "bear", lambda p: False)
        self.assertTrue(os.path.isdir(os.path.join(self.root, "bear")))
        self.assertEqual(len(self.read_json()[1]), 3)

    def test_rows(self):
        rows = pets.pet_rows(self.root)
        self.assertEqual([r["id"] for r in rows], ["cat", "bear", "g_fox"])
        bear = rows[1]["files"]
        self.assertTrue(bear["sheet"].endswith("bear_sheet.png"))
        self.assertTrue(bear["walk"].endswith("bear_walk_32px.gif"))
        self.assertIsNone(bear["idle"])
        self.assertEqual(rows[2]["weight"], 0.5)


class ReloadTest(TmpCase):
    def test_reload_in_place(self):
        lst, by_id = animals.ANIMALS, animals.ANIMAL_BY_ID
        p = write(self.path("animals.json"), SAMPLE.encode("utf-8"))
        try:
            animals.reload(p)
            self.assertIs(animals.ANIMALS, lst)
            self.assertIs(animals.ANIMAL_BY_ID, by_id)
            self.assertEqual([a["id"] for a in lst], ["cat", "bear", "g_fox"])
            self.assertEqual(by_id["bear"]["fps"], {"walk": 10})
        finally:
            animals.reload()
        self.assertEqual(len(lst), len(animals.load_animals()))
        self.assertIn(lst[0]["id"], by_id)


if __name__ == "__main__":
    unittest.main()
