"""Windows 키 세기(platform/keys.py KeyPoller)의 건너뛰기 규칙. 진짜 키보드 대신 가짜 키 상태와 가짜 입력 시각을 넣어
어느 운영체제에서나 돕니다. 세는 규칙(새로 눌린 키만, 마우스는 on_click)은 건너뛰기를 넣기 전과 같아야 합니다.
실행:  uv run python -m unittest discover tests"""
import unittest

import test_window  # noqa: F401  (QApplication 을 만듦)

from ssalmeok.platform import keys  # noqa: E402
from ssalmeok.platform.keys import CHECK_EVERY, QUIET_SCANS, KeyPoller  # noqa: E402

A, B = 0x41, 0x42


class FakeInput:
    """가짜 키보드·마우스: 눌린 가상키 집합과 마지막 입력 시각. 키를 몇 번 읽었는지(reads)도 셉니다."""

    def __init__(self):
        self.pressed = set()
        self.time = 1000
        self.reads = 0

    def get_key(self, vk):
        self.reads += 1
        return -32768 if vk in self.pressed else 0          # 0x8000 (c_short 로는 음수)

    def last_input(self):
        return self.time

    def press(self, vk, stamp=True):
        self.pressed.add(vk)
        if stamp:
            self.time += 16

    def release(self, vk, stamp=True):
        self.pressed.discard(vk)
        if stamp:
            self.time += 16


class KeyGateTest(unittest.TestCase):
    def make(self, last_input="fake"):
        self.inp = FakeInput()
        self.presses, self.clicks = [], []
        li = self.inp.last_input if last_input == "fake" else last_input
        self.p = KeyPoller(self.presses.append, lambda: self.clicks.append(1), get_key=self.inp.get_key, last_input=li)
        return self.p

    def scans(self, n):
        """n번 검사하고, 그중 키를 전부 읽은 횟수"""
        full = 0
        for _ in range(n):
            before = self.inp.reads
            self.p.scan()
            if self.inp.reads != before:
                full += 1
        return full

    def settle(self):
        """입력 시각을 본 뒤 조용한 상태(건너뛰기)가 될 때까지 검사"""
        self.scans(QUIET_SCANS + 1)

    def test_idle_skips_full_scan(self):
        self.make()
        self.assertEqual(self.scans(1), 1)                 # 처음은 늘 검사
        self.assertEqual(self.scans(QUIET_SCANS), QUIET_SCANS)     # 입력 시각이 바뀐 직후 잠깐은 계속 검사
        quiet = CHECK_EVERY * 10
        full = self.scans(quiet)
        self.assertEqual(full, (QUIET_SCANS + quiet) // CHECK_EVERY - QUIET_SCANS // CHECK_EVERY)   # 가끔 하는 확인만
        self.assertLess(full, quiet // 5)
        self.assertEqual(self.presses, [])
        self.assertEqual(self.clicks, [])

    def test_new_input_scans_and_counts(self):
        self.make()
        self.settle()
        self.inp.press(A)
        self.assertEqual(self.scans(1), 1)
        self.assertEqual(self.presses, [1])
        self.inp.release(A)
        self.scans(1)
        self.inp.press(A)                                  # 다시 누르면 다시 셈
        self.inp.press(B)
        self.scans(1)
        self.assertEqual(self.presses, [1, 2])

    def test_held_key_scans_every_time_until_release(self):
        self.make()
        self.settle()
        self.inp.press(A)
        self.scans(1)
        self.assertEqual(self.presses, [1])
        n = CHECK_EVERY * 5
        self.assertEqual(self.scans(n), n)                 # 누른 채이면 입력 시각이 그대로여도 매번 검사
        self.assertEqual(self.presses, [1])                # 누르고 있는 동안 또 세지 않음
        self.inp.release(A, stamp=False)                   # 입력 시각이 안 바뀌어도 떼는 것을 봄
        self.scans(1)
        self.assertEqual(self.p.held, 0)
        self.assertFalse(self.p.down[A])
        self.settle()
        self.assertLessEqual(self.scans(CHECK_EVERY * 3), 3)   # 다시 조용하면 건너뜀 (가끔 하는 확인만)
        self.inp.press(A)
        self.scans(1)
        self.assertEqual(self.presses, [1, 1])

    def test_mouse_buttons_click_not_press(self):
        self.make()
        self.settle()
        self.inp.press(1)
        self.scans(1)
        self.assertEqual((self.presses, self.clicks), ([], [1]))
        self.assertEqual(self.scans(CHECK_EVERY * 2), CHECK_EVERY * 2)    # 버튼을 누른 채이면 매번 검사
        self.inp.release(1, stamp=False)
        self.scans(1)
        self.inp.press(2)
        self.inp.press(4)
        self.scans(1)
        self.assertEqual(len(self.clicks), 3)
        self.assertEqual(self.presses, [])

    def test_same_stamp_right_after_input(self):
        """입력 시각은 약 16ms 단위라 바로 이어진 입력이 같은 시각으로 찍힐 수 있음: 그래도 놓치지 않음"""
        self.make()
        self.settle()
        self.inp.press(A)
        self.scans(1)
        self.inp.release(A)
        self.scans(1)
        self.inp.press(B, stamp=False)                     # 앞 입력과 같은 시각
        self.scans(1)
        self.assertEqual(self.presses, [1, 1])

    def test_unstamped_press_found_by_periodic_check(self):
        """입력 시각을 바꾸지 않는 입력이 있어도, 누른 채로 있으면 가끔 하는 확인에서 찾음"""
        self.make()
        self.settle()
        self.inp.press(A, stamp=False)
        self.scans(CHECK_EVERY)
        self.assertEqual(self.presses, [1])

    def test_fallback_when_last_input_fails(self):
        self.make(last_input=lambda: None)                 # GetLastInputInfo 실패: 늘 검사
        self.assertEqual(self.scans(30), 30)

        def broken():
            raise OSError("없음")
        self.make(last_input=broken)                        # 오류가 나면 그 뒤로는 늘 검사
        self.assertEqual(self.scans(30), 30)
        self.assertIsNone(self.p.last_input)

    def test_injected_keys_without_clock_always_scan(self):
        """키만 바꿔 넣으면(진짜 입력 시각과 맞지 않으니) 건너뛰지 않음"""
        inp = FakeInput()
        p = KeyPoller(lambda n: None, lambda: None, get_key=inp.get_key)
        self.assertIsNone(p.last_input)
        for _ in range(20):
            before = inp.reads
            p.scan()
            self.assertGreater(inp.reads, before)

    def test_counts_only(self):
        """바깥으로 나가는 것은 횟수뿐이고, 건너뛰기를 위해 더 기억하는 것은 입력 시각 숫자 하나뿐"""
        self.make()
        self.inp.press(A)
        self.inp.press(B)
        self.scans(1)
        self.assertEqual(self.presses, [2])
        self.assertEqual(self.p.seen, self.inp.time)                    # 기억하는 입력 정보는 시각 숫자 하나

    def test_windows_last_input_fallback_off_windows(self):
        """Windows 가 아니면(또는 준비에 실패하면) None: 늘 검사"""
        if hasattr(keys.ctypes, "windll"):
            fn = keys._windows_last_input()
            self.assertIsNotNone(fn)
            self.assertIsInstance(fn(), int)
        else:
            self.assertIsNone(keys._windows_last_input())


if __name__ == "__main__":
    unittest.main()
