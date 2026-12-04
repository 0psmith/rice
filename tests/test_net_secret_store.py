"""비밀 값 보관(platform/secret_store.py) 테스트: Windows DPAPI(임시 폴더), macOS 키체인 명령(가짜 실행기),
지원하지 않는 운영체제에서는 평문으로 남기지 않음. 진짜 저장 폴더와 키체인은 건드리지 않습니다."""
import os
import shutil
import subprocess
import tempfile
import unittest

from ssalmeok.platform import secret_store as ss


class TempDir(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ssalmeok_secret_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)


@unittest.skipUnless(os.name == "nt", "Windows 전용 (DPAPI)")
class WindowsTest(TempDir):
    def test_roundtrip_encrypted(self):
        secret = "refresh-토큰-123"
        self.assertTrue(ss.save(secret, self.dir))
        path = os.path.join(self.dir, ss.FILE_NAME)
        with open(path, "rb") as f:
            raw = f.read()
        self.assertNotIn(b"refresh", raw)                 # 평문이 아님
        self.assertEqual(ss.load(self.dir), secret)
        store = ss.SecretStore(self.dir)
        self.assertEqual(store.load(), secret)
        store.delete()
        self.assertFalse(os.path.exists(path))
        self.assertIsNone(store.load())
        store.delete()                                    # 없어도 괜찮음

    def test_overwrite_and_accounts(self):
        ss.save("one", self.dir)
        ss.save("two", self.dir)
        ss.save("other", self.dir, account="second")
        self.assertEqual(ss.load(self.dir), "two")
        self.assertEqual(ss.load(self.dir, account="second"), "other")
        self.assertTrue(os.path.exists(os.path.join(self.dir, "session-second.bin")))

    def test_broken_file(self):
        with open(os.path.join(self.dir, ss.FILE_NAME), "wb") as f:
            f.write(b"garbage")
        self.assertIsNone(ss.load(self.dir))

    def test_empty_secret(self):
        self.assertFalse(ss.save("", self.dir))
        self.assertIsNone(ss.load(self.dir))


class Run:
    """security 명령 흉내: 키체인 dict"""

    def __init__(self):
        self.calls = []
        self.items = {}

    def __call__(self, args, **kw):
        self.calls.append(args)
        cmd = args[1]
        acc = args[args.index("-a") + 1]
        if cmd == "add-generic-password":
            self.items[acc] = args[args.index("-w") + 1]
            return subprocess.CompletedProcess(args, 0, "", "")
        if cmd == "find-generic-password":
            if acc in self.items:
                return subprocess.CompletedProcess(args, 0, self.items[acc] + "\n", "")
            return subprocess.CompletedProcess(args, ss.NOT_FOUND, "", "not found")
        if cmd == "delete-generic-password":
            return subprocess.CompletedProcess(args, 0 if self.items.pop(acc, None) else ss.NOT_FOUND, "", "")
        raise AssertionError(cmd)


class MacTest(TempDir):
    def test_keychain_commands(self):
        run = Run()
        store = ss.SecretStore(self.dir, platform="darwin", run=run)
        self.assertIsNone(store.load())
        self.assertTrue(store.save("tok"))
        self.assertEqual(store.load(), "tok")
        store.delete()
        self.assertIsNone(store.load())
        add = run.calls[1]
        self.assertEqual(add[:3], [ss.SECURITY, "add-generic-password", "-U"])
        self.assertEqual(add[add.index("-s") + 1], "ssalmeok")
        self.assertEqual(os.listdir(self.dir), [])                # 파일로 남기지 않음

    def test_failures(self):
        def fail(args, **kw):
            raise subprocess.TimeoutExpired(args, 10)
        self.assertFalse(ss.save("x", platform="darwin", run=fail))
        self.assertIsNone(ss.load(platform="darwin", run=fail))
        ss.delete(platform="darwin", run=fail)

        def refuse(args, **kw):
            return subprocess.CompletedProcess(args, 1, "", "denied")
        self.assertFalse(ss.save("x", platform="darwin", run=refuse))


class OtherTest(TempDir):
    def test_refuses_plaintext(self):
        self.assertFalse(ss.available("linux"))
        self.assertTrue(ss.available("darwin"))
        self.assertFalse(ss.save("tok", self.dir, platform="linux"))
        self.assertIsNone(ss.load(self.dir, platform="linux"))
        self.assertEqual(os.listdir(self.dir), [])


if __name__ == "__main__":
    unittest.main()
