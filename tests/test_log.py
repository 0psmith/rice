"""platform.log 단위 테스트: 오류를 로그 파일에 한 번만 적는지 (임시 폴더에서, 진짜 저장 폴더는 건드리지 않음).
실행:  uv run python -m unittest discover tests"""
import faulthandler
import io
import os
import sys
import tempfile
import threading
import unittest

from ssalmeok.platform import log


def _raise(exc):
    try:
        raise exc
    except Exception:
        return sys.exc_info()


class LogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (sys.stderr, sys.stdout, sys.excepthook, threading.excepthook, faulthandler.is_enabled())

    def tearDown(self):
        sys.stderr, sys.stdout, sys.excepthook, threading.excepthook, fh = self.saved
        if not fh:
            faulthandler.disable()
        for f in log._keep:
            f.close()
        log._keep.clear()
        self.tmp.cleanup()

    def read(self):
        with open(os.path.join(self.tmp.name, "qt_log.txt"), encoding="utf-8") as f:
            return f.read()

    def test_traceback_once_without_console(self):
        """콘솔을 숨긴 exe(stderr 가 None)에서는 stderr 가 로그 파일이 되므로, 훅이 두 번 적으면 안 됨"""
        sys.stderr = sys.stdout = None
        self.assertEqual(log.setup(self.tmp.name), os.path.join(self.tmp.name, "qt_log.txt"))
        self.assertIs(sys.stderr, log._keep[0])
        sys.excepthook(*_raise(ZeroDivisionError("하나만")))
        text = self.read()
        self.assertEqual(text.count("ZeroDivisionError: 하나만"), 1)
        self.assertEqual(text.count("--- 오류"), 1)

    def test_thread_error_once_without_console(self):
        sys.stderr = sys.stdout = None
        log.setup(self.tmp.name)
        t = threading.Thread(target=lambda: 1 / 0)
        t.start()
        t.join()
        self.assertEqual(self.read().count("ZeroDivisionError"), 1)

    def test_with_console_both_get_one(self):
        """콘솔이 있으면(py로 실행) 로그 파일과 콘솔에 각각 한 번씩"""
        console = io.StringIO()
        sys.stderr = console
        log.setup(self.tmp.name)
        sys.excepthook(*_raise(ValueError("둘 다")))
        self.assertEqual(self.read().count("ValueError: 둘 다"), 1)
        self.assertEqual(console.getvalue().count("ValueError: 둘 다"), 1)

    def test_qt_message_goes_to_stderr(self):
        sys.stderr = sys.stdout = None
        log.setup(self.tmp.name)
        log.qt_message(None, None, "Qt 경고")
        self.assertEqual(self.read().count("Qt 경고"), 1)


if __name__ == "__main__":
    unittest.main()
