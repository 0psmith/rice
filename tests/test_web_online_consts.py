"""웹 온라인 서비스(web/src/app/online.ts)의 시간표 숫자가 파이썬 원본(src/ssalmeok/ui/online.py)과 같은지 봅니다.
ui/online.py 는 PySide6 를 import 하므로 불러오지 않고 글자로 읽어 숫자 식(예: 5 * 1000)만 계산합니다.
실행:  uv run python -m unittest discover -s tests -p test_web_online_consts.py"""
import ast
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PY = ROOT / "src" / "ssalmeok" / "ui" / "online.py"
TS = ROOT / "web" / "src" / "app" / "online.ts"


def number(expr):
    """정수와 * 만 있는 식을 계산합니다 (그 밖의 것은 오류)"""
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            return ev(node.left) * ev(node.right)
        raise ValueError(f"숫자 식이 아니에요: {expr!r}")
    return ev(ast.parse(expr.strip(), mode="eval"))


def py_value(text, name):
    m = re.search(rf"^{name}\s*=\s*([0-9_ *]+?)\s*(#.*)?$", text, re.M)
    if not m:
        raise AssertionError(f"{PY.name} 에 {name} 이 없어요")
    return number(m.group(1))


def ts_value(text, name):
    m = re.search(rf"^export const {name}\s*=\s*([0-9_ *]+?)\s*(//.*)?$", text, re.M)
    if not m:
        raise AssertionError(f"{TS.name} 에 {name} 이 없어요")
    return number(m.group(1))  # 5_000 같은 밑줄은 파이썬도 읽음


class OnlineConstsTest(unittest.TestCase):
    def setUp(self):
        self.py = PY.read_text(encoding="utf-8")
        self.ts = TS.read_text(encoding="utf-8")

    def test_fast(self):
        self.assertEqual(ts_value(self.ts, "FAST_MS"), py_value(self.py, "FAST_MS"))

    def test_soon(self):
        self.assertEqual(ts_value(self.ts, "SOON_MS"), py_value(self.py, "SOON_MS"))

    def test_report_every(self):
        # 파이썬은 초, 웹은 ms
        self.assertEqual(ts_value(self.ts, "REPORT_EVERY_MS"), py_value(self.py, "REPORT_EVERY") * 1000)

    def test_number_rejects_other_code(self):
        with self.assertRaises(ValueError):
            number("__import__('os')")


if __name__ == "__main__":
    unittest.main()
