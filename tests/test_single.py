"""한 번만 실행(platform.single_instance) 테스트. 진짜 프로그램과 겹치지 않게 테스트마다 다른 뮤텍스 이름을 씁니다.
실행:  uv run python -m unittest discover tests"""
import os
import subprocess
import sys
import threading
import time
import unittest

from ssalmeok.platform import single_instance


def mutex_name(tag):
    return f"Local\\ssalmeok-test-{os.getpid()}-{tag}"


@unittest.skipUnless(os.name == "nt", "Windows 전용")
class SingleInstanceTest(unittest.TestCase):
    def test_second_acquire_fails_until_released(self):
        name = mutex_name("a")
        self.addCleanup(single_instance.release, name)
        self.assertTrue(single_instance.acquire(name))
        self.assertFalse(single_instance.acquire(name))         # 이미 누가 가짐
        single_instance.release(name)
        self.assertTrue(single_instance.acquire(name))

    def test_other_process_is_blocked(self):
        """두 번째 프로세스는 뮤텍스를 못 잡음 (두 번 실행)"""
        name = mutex_name("b")
        self.addCleanup(single_instance.release, name)
        self.assertTrue(single_instance.acquire(name))
        code = ("import sys; from ssalmeok.platform import single_instance; "
                "print(single_instance.acquire(sys.argv[1]))")
        out = subprocess.run([sys.executable, "-c", code, name],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)

    def test_wait_for_previous_to_exit(self):
        """업데이트 뒤: 이전 프로그램이 뮤텍스를 놓을 때까지 기다렸다가 잡음"""
        name = mutex_name("c")
        self.addCleanup(single_instance.release, name)
        self.assertTrue(single_instance.acquire(name))
        threading.Timer(0.5, single_instance.release, args=(name,)).start()
        t0 = time.monotonic()
        self.assertTrue(single_instance.acquire(name, wait=5.0, step=0.05))
        self.assertGreaterEqual(time.monotonic() - t0, 0.4)

    def test_wait_gives_up(self):
        name = mutex_name("d")
        self.addCleanup(single_instance.release, name)
        self.assertTrue(single_instance.acquire(name))
        self.assertFalse(single_instance.acquire(name, wait=0.3, step=0.05))

    def test_find_window_ignores_missing(self):
        self.assertIsNone(single_instance.find_window("쌀먹-없는-창-제목-테스트"))
        self.assertFalse(single_instance.activate_existing("쌀먹-없는-창-제목-테스트"))


if __name__ == "__main__":
    unittest.main()
