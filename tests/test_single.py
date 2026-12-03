"""한 번만 실행(qt_single) 테스트. 진짜 프로그램과 겹치지 않게 테스트마다 다른 뮤텍스 이름을 씁니다.
실행:  uv run python -m unittest discover tests"""
import os
import pathlib
import subprocess
import sys
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / "qt"), str(ROOT / "src")]

import qt_single  # noqa: E402


def mutex_name(tag):
    return f"Local\\ssalmeok-test-{os.getpid()}-{tag}"


@unittest.skipUnless(os.name == "nt", "Windows 전용")
class SingleInstanceTest(unittest.TestCase):
    def test_second_acquire_fails_until_released(self):
        name = mutex_name("a")
        self.addCleanup(qt_single.release, name)
        self.assertTrue(qt_single.acquire(name))
        self.assertFalse(qt_single.acquire(name))         # 이미 누가 가짐
        qt_single.release(name)
        self.assertTrue(qt_single.acquire(name))

    def test_other_process_is_blocked(self):
        """두 번째 프로세스는 뮤텍스를 못 잡음 (두 번 실행)"""
        name = mutex_name("b")
        self.addCleanup(qt_single.release, name)
        self.assertTrue(qt_single.acquire(name))
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import qt_single; "
                "print(qt_single.acquire(sys.argv[2]))")
        out = subprocess.run([sys.executable, "-c", code, str(ROOT / "src" / "qt"), name],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)

    def test_wait_for_previous_to_exit(self):
        """업데이트 뒤: 이전 프로그램이 뮤텍스를 놓을 때까지 기다렸다가 잡음"""
        name = mutex_name("c")
        self.addCleanup(qt_single.release, name)
        self.assertTrue(qt_single.acquire(name))
        threading.Timer(0.5, qt_single.release, args=(name,)).start()
        t0 = time.monotonic()
        self.assertTrue(qt_single.acquire(name, wait=5.0, step=0.05))
        self.assertGreaterEqual(time.monotonic() - t0, 0.4)

    def test_wait_gives_up(self):
        name = mutex_name("d")
        self.addCleanup(qt_single.release, name)
        self.assertTrue(qt_single.acquire(name))
        self.assertFalse(qt_single.acquire(name, wait=0.3, step=0.05))

    def test_find_window_ignores_missing(self):
        self.assertIsNone(qt_single.find_window("쌀먹-없는-창-제목-테스트"))
        self.assertFalse(qt_single.activate_existing("쌀먹-없는-창-제목-테스트"))


if __name__ == "__main__":
    unittest.main()
