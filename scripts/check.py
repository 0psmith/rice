"""CI 확인 (빌드 전에): 버전이 한곳으로 맞는지, 노트 파일이 있는지, 릴리스 자산 이름, 봉인 키 파일이 커밋되지 않는지,
모든 모듈이 import 되는지, 층 규칙, pyobjc(macOS 전용)를 함수 안에서만 import 하는지, 단위 테스트. Windows 와 macOS 에서 같은 내용으로 돕니다.
사용법:  uv run python scripts/check.py [태그]      예: scripts/check.py v2.3  (태그를 주면 태그와 버전이 같은지도 봄)
화면 없이 돌도록 QT_QPA_PLATFORM=offscreen 을 넣습니다. ssalmeok 패키지는 uv sync 가 설치해 두므로 그대로 import 합니다."""
import ast
import faulthandler
import gc
import importlib
import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PKG = ROOT / "src" / "ssalmeok"
VERSION_FILE = "src/ssalmeok/update/version.py"
WORKFLOW_FILE = ".github/workflows/build.yml"
SEAL_KEY_FILE = "src/ssalmeok/storage/_seal_key.py"     # 저장 파일 봉인 키 (빌드 때만 생김, 저장소가 공개라 커밋 금지)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ssalmeok.update.updater import ASSET_NAME, MAC_ASSET_NAME, SETUP_ASSET_NAME  # noqa: E402
from ssalmeok.update.version import VERSION, parse_version  # noqa: E402

# 층 규칙: 이 아래의 모듈은 Qt 와 화면(ui), Windows API(platform)를 import 하지 않음 (docs/plans/2026-12-04-점검-결과와-재설계.md 3절)
# devtools 는 디버그 모드의 개발 도구 (docs/plans/2026-12-04-디버그-모드와-펫-관리.md)
# net 은 온라인 통신 층 (docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md). 비밀 값 보관은 platform/secret_store.py 가 맡음
PURE = ("core", "storage", "update", "view", "devtools", "net", "paths.py")
FORBIDDEN = ("PySide6", "ssalmeok.ui", "ssalmeok.platform")
# 알고 있는 예외 (파일, import 하는 모듈). 지금은 없음. 꼭 필요할 때만 적고, 고치면 여기서도 지움
ALLOWED = set()
# macOS 전용 라이브러리(pyobjc). Windows 에는 설치되지 않으므로 어느 파일이든 함수 안에서만 import 해야 함
# (모듈 맨 위에서 import 하면 Windows 에서 그 모듈을 import 할 수 없게 되고, 아래 import 확인이 실패함)
MAC_ONLY = ("Quartz", "AppKit", "Foundation", "CoreFoundation", "objc", "PyObjCTools")

errors = []


def fail(msg):
    errors.append(msg)
    print("  X", msg)


def check_version(tag):
    print(f"버전: {VERSION}")
    if parse_version(VERSION) is None or not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
        fail(f"{VERSION_FILE} 의 VERSION 은 세 자리(주.부.수, 예: 2.5.0)여야 해요: {VERSION}")
    m = re.search(r'^version = "([^"]*)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    if not m or m.group(1) != VERSION:
        fail(f"pyproject.toml 버전({m.group(1) if m else '없음'})이 {VERSION_FILE}({VERSION})와 달라요")
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    m = re.search(r'name = "ssalmeok"\nversion = "([^"]*)"', lock)
    if not m or m.group(1) != VERSION:
        fail(f"uv.lock 버전({m.group(1) if m else '없음'})이 {VERSION} 과 달라요 (uv lock 필요)")
    if not (ROOT / "releases" / f"{VERSION}.md").is_file():
        fail(f"releases/{VERSION}.md 가 없어요")
    if tag:
        if parse_version(tag) != parse_version(VERSION) or not tag.startswith("v"):
            fail(f"태그 {tag} 가 버전 v{VERSION} 과 달라요")


# 릴리스 자산 세 가지: (build.yml 최상위 env 이름, updater 상수 이름, 값). 포터블 exe, 설치 파일 (docs/adr/0002-인스톨러.md),
# Mac 앱 zip (docs/adr/0003-macOS.md)
ASSETS = (("ASSET", "ASSET_NAME", ASSET_NAME), ("SETUP_ASSET", "SETUP_ASSET_NAME", SETUP_ASSET_NAME),
          ("MAC_ASSET", "MAC_ASSET_NAME", MAC_ASSET_NAME))


def check_asset_name():
    """릴리스 자산 이름이 updater(ASSET_NAME, SETUP_ASSET_NAME, MAC_ASSET_NAME)와 build.yml 의 env(ASSET, SETUP_ASSET, MAC_ASSET)에
    따로 적혀 있어서 같은지 봄.
    어긋나면 릴리스는 만들어져도 앱이 파일을 못 찾아 업데이트가 조용히 멈춤 (yaml 라이브러리 없이 최상위 env 블록만 읽음)"""
    text = (ROOT / WORKFLOW_FILE).read_text(encoding="utf-8")
    m = re.search(r"^env:[ \t]*\n((?:[ \t]+[^\n]*\n?|[ \t]*\n)*)", text, re.M)
    print(f"자산 이름: {', '.join(value for _, _, value in ASSETS)}")
    for env, const, value in ASSETS:
        a = re.search(rf"^[ \t]+{env}:[ \t]*[\"']?([^\s\"'#]+)", m.group(1), re.M) if m else None
        if not a:
            fail(f"{WORKFLOW_FILE} 의 최상위 env.{env} 을 찾지 못했어요")
        elif a.group(1) != value:
            fail(f"{WORKFLOW_FILE} 의 {env}({a.group(1)})이 updater.{const}({value})과 달라요")


def _git(*args):
    """git 명령 결과 (종료 코드, 출력). git 이 없으면 None"""
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    except OSError:
        return None
    return r.returncode, r.stdout.strip()


def check_seal_key():
    """봉인 키 파일(SEAL_KEY_FILE)이 git 에 올라가 있지 않고, .gitignore 로 빠져 있는지 봄 (키 값은 읽지 않음).
    키가 공개 저장소에 올라가면 누구나 저장 파일을 고친 뒤 다시 봉인할 수 있음 (src/ssalmeok/storage/seal.py)"""
    print(f"봉인 키 파일: {SEAL_KEY_FILE} (커밋 금지)")
    tracked = _git("ls-files", "--", SEAL_KEY_FILE)
    if tracked is None or tracked[0] != 0:
        print("  - git 을 쓸 수 없어 건너뜀")
        return
    if tracked[1]:
        fail(f"{SEAL_KEY_FILE} 가 git 에 올라가 있어요. git rm --cached 로 빼고 주인에게 알려 주세요 "
             "(GitHub 에 저장된 적이 있으면 키가 공개된 것이라 봉인이 더 이상 막지 못함)")
    ignored = _git("check-ignore", "-q", "--no-index", "--", SEAL_KEY_FILE)
    if ignored is None or ignored[0] != 0:
        fail(f"{SEAL_KEY_FILE} 가 .gitignore 에 없어요")


def module_name(path):
    """src/ssalmeok/a/b.py -> ssalmeok.a.b (__init__.py 는 패키지 이름)"""
    parts = list(path.relative_to(PKG.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def check_imports():
    # __main__ 은 import 하면 프로그램이 켜지므로 뺌 (app.main 이 같은 내용)
    mods = sorted(module_name(p) for p in PKG.rglob("*.py") if p.name != "__main__.py")
    print(f"import: {len(mods)}개 모듈")
    for name in mods:
        try:
            importlib.import_module(name)
        except Exception as e:
            fail(f"{name} import 실패: {e!r}")


def imported_modules(path):
    """파일 안의 모든 import 문 (함수 안 포함): (줄, 모듈, 검사할 이름들). 상대 import 는 절대 이름으로 바꿈"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    pkg = module_name(path).split(".")
    if path.name != "__init__.py":
        pkg = pkg[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name, [a.name]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = ".".join(pkg[:len(pkg) - node.level + 1] + ([base] if base else []))
            # from ssalmeok import ui 같은 모양도 잡도록 base.이름 도 검사
            yield node.lineno, base, [base] + [f"{base}.{a.name}" for a in node.names]


def check_layers():
    files = []
    for part in PURE:
        p = PKG / part
        files += sorted(p.rglob("*.py")) if p.is_dir() else [p]
    print(f"층 규칙: {len(files)}개 파일")
    used = set()
    for path in files:
        rel = path.relative_to(PKG).as_posix()
        for line, mod, names in imported_modules(path):
            bad = [f for f in FORBIDDEN for n in names if n == f or n.startswith(f + ".")]
            if not bad:
                continue
            if (rel, mod) in ALLOWED:
                used.add((rel, mod))
                print(f"  - 허용된 예외: {rel}:{line} -> {mod}")
            else:
                fail(f"층 규칙 위반: {rel}:{line} 이(가) {mod} 를 import 해요 ({bad[0]} 금지)")
    for rel, mod in sorted(ALLOWED - used):
        fail(f"허용 목록의 예외가 더 이상 없어요. scripts/check.py 의 ALLOWED 에서 지워 주세요: {rel} -> {mod}")


def top_level_imports(tree):
    """모듈을 import 할 때 바로 실행되는 import 문 (함수 안은 빼고, 클래스 몸통·if·try 안은 포함): (줄, 모듈 이름)"""
    todo = list(tree.body)
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name
        elif isinstance(node, ast.ImportFrom) and not node.level:
            yield node.lineno, node.module or ""
        else:
            todo.extend(ast.iter_child_nodes(node))


def check_mac_imports():
    files = sorted(PKG.rglob("*.py"))
    print(f"macOS 라이브러리는 함수 안에서만: {len(files)}개 파일")
    for path in files:
        rel = path.relative_to(PKG).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for line, mod in top_level_imports(tree):
            if mod.split(".")[0] in MAC_ONLY:
                fail(f"{rel}:{line} 이(가) {mod} 를 맨 위에서 import 해요 (macOS 전용이라 함수 안에서 import 해야 함)")


def check_web_data():
    """웹 버전이 읽는 숫자 파일(web/src/data/game-data.json)이 지금 파이썬 숫자와 같은지 봄.
    숫자나 표를 바꾸고 파일을 다시 뽑지 않으면 웹이 옛 숫자로 돌기 때문 (scripts/export_web_data.py)"""
    print("웹 숫자 파일: web/src/data/game-data.json")
    spec = importlib.util.spec_from_file_location("export_web_data", ROOT / "scripts" / "export_web_data.py")
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        msg = mod.stale_message()
    except Exception as e:
        fail(f"웹 숫자 파일을 확인하지 못했어요: {e!r}")
        return
    if msg:
        fail(msg)


def check_web_golden():
    """웹 버전 규칙 점검용 정답 파일(web/test/golden/*.json)이 지금 파이썬 Game 규칙으로 다시 만든 것과 같은지 봄.
    규칙이나 숫자를 바꾸고 파일을 다시 만들지 않으면 웹이 옛 규칙을 정답으로 믿기 때문 (scripts/web_golden.py)"""
    print("웹 정답 파일: web/test/golden/*.json")
    spec = importlib.util.spec_from_file_location("web_golden", ROOT / "scripts" / "web_golden.py")
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        msg = mod.stale_message()
    except Exception as e:
        fail(f"웹 정답 파일을 확인하지 못했어요: {e!r}")
        return
    if msg:
        fail(msg)


def check_web_view_golden():
    """웹 화면 점검용 정답 파일(web/test/golden_view/*.json: 동물 걷기·작물 %·레벨 진행·배율 표시·매크로 글)이 지금 파이썬 view/ 로
    다시 만든 것과 같은지 봄 (scripts/web_view_golden.py)"""
    print("웹 화면 정답 파일: web/test/golden_view/*.json")
    spec = importlib.util.spec_from_file_location("web_view_golden", ROOT / "scripts" / "web_view_golden.py")
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        msg = mod.stale_message()
    except Exception as e:
        fail(f"웹 화면 정답 파일을 확인하지 못했어요: {e!r}")
        return
    if msg:
        fail(msg)


# npm 호출마다 기다리는 최대 시간(초). 넘으면 멈춘 것으로 보고 실패로 칩니다 (설치가 네트워크에서 멈추는 경우 등)
WEB_TIMEOUTS = {"ci": 600, "run": 300, "test": 300}
# 환경 변수로 웹 점검(npm)을 건너뜀: 자동 빌드의 `web` job 이 따로 하므로 build / build-mac / check job 은 이 값을 줌 (check_web_workflow 가 확인)
SKIP_WEB_ENV = "SSALMEOK_SKIP_WEB"
JOB_RE = r"^  {}:[ \t]*\n((?:(?:[ \t]{{4,}}[^\n]*|[ \t]*)\n?)*)"    # build.yml 의 job 하나 (들여쓰기 2칸 이름 + 그 아래 줄들)


def check_web_workflow():
    """build.yml 이 SSALMEOK_SKIP_WEB 으로 웹 점검(npm)을 건너뛰게 한 곳이 있으면, 그것을 대신하는 `web` job 이 있는지 봄.
    (파이썬 쪽 웹 점검 check_web_data·check_web_golden·check_web_view_golden 은 건너뛰지 않으므로 그대로 모든 job 에서 돎)
    web job 이 지워지거나 타입 점검·테스트를 안 하게 되면 웹 점검이 조용히 사라지므로 여기서 실패로 칩니다"""
    text = (ROOT / WORKFLOW_FILE).read_text(encoding="utf-8")
    if SKIP_WEB_ENV not in text:
        return
    print(f"웹 job: {WORKFLOW_FILE} 의 web job (건너뛴 웹 점검을 대신함)")
    m = re.search(JOB_RE.format("web"), text, re.M)
    if not m:
        fail(f"{WORKFLOW_FILE} 에서 {SKIP_WEB_ENV} 로 웹 점검을 건너뛰는데, 대신할 web job 이 없어요")
        return
    for need in ("npm ci", "npm run typecheck", "npm test", "npm run build"):
        if need not in m.group(1):
            fail(f"{WORKFLOW_FILE} 의 web job 에 '{need}' 단계가 없어요")
    rel = re.search(JOB_RE.format("release"), text, re.M)
    needs = re.search(r"^[ \t]+needs:[ \t]*\[([^\]]*)\]", rel.group(1), re.M) if rel else None
    if not needs or "web" not in [x.strip() for x in needs.group(1).split(",")]:
        fail(f"{WORKFLOW_FILE} 의 release job 이 web job 을 기다리지 않아요 (needs 에 web 이 있어야 해요)")


WEB_NODE_MIN = 24     # web/package.json 의 engines.node 와 같게


def _node_major():
    """`node --version`(예: v24.14.0)의 큰 숫자. 못 알아내면 None"""
    node = shutil.which("node")
    try:
        r = subprocess.run([node, "--version"], capture_output=True, text=True, encoding="utf-8", timeout=30)
        return int(r.stdout.strip().lstrip("v").split(".")[0])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def check_web():
    """웹 버전(web/)의 타입 점검과 테스트: npm run typecheck, npm test (테스트에는 파이썬 정답 파일과 같은지 보는 것도 있음).
    처음이라 web/node_modules 가 없으면 npm ci 로 먼저 설치합니다. Node 가 없으면 건너뜁니다(실패 아님).
    환경 변수 CI 가 있으면(GitHub 의 자동 빌드) Node 가 없을 때 실패로 칩니다.
    환경 변수 SSALMEOK_SKIP_WEB=1 이면 통째로 건너뜁니다 (자동 빌드의 web job 이 이미 하는 job 에서 두 번 하지 않으려고)."""
    web = ROOT / "web"
    print("웹 점검: web/ (타입 점검, 테스트)")
    if os.environ.get(SKIP_WEB_ENV):
        print(f"  - {SKIP_WEB_ENV} 이(가) 있어 건너뛰었어요 (자동 빌드의 web job 이 따로 해요)")
        return
    npm = shutil.which("npm")         # Windows 에서는 npm.cmd 의 전체 경로 (그대로 실행할 수 있음)
    if npm is None or shutil.which("node") is None:
        if os.environ.get("CI"):
            fail("Node가 없어 웹 점검을 하지 못했어요 (자동 빌드에서는 Node 가 있어야 해요)")
        else:
            print("  - Node가 없어 웹 점검은 건너뛰었어요")
        return
    major = _node_major()
    if major is None or major < WEB_NODE_MIN:
        found = "버전을 알 수 없는 Node" if major is None else f"Node {major}"
        msg = f"웹 점검에는 Node {WEB_NODE_MIN} 이상이 필요한데 {found} 만 있어요"
        if os.environ.get("CI"):
            fail(msg + " (자동 빌드에서는 맞는 Node 가 있어야 해요)")
        else:
            print(f"  - {msg}. 웹 점검은 건너뛰었어요")
        return
    steps = [] if (web / "node_modules").is_dir() else [("ci",)]
    steps += [("run", "typecheck"), ("test",)]
    env = dict(os.environ, FORCE_COLOR="0", NO_COLOR="1")
    for args in steps:
        what = "npm " + " ".join(args)
        limit = WEB_TIMEOUTS.get(args[0], 300)
        try:
            r = subprocess.run([npm, *args], cwd=web, env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=limit)
        except subprocess.TimeoutExpired:
            fail(f"웹 점검: {what} 이(가) {limit}초 안에 끝나지 않아 멈췄어요")
            return
        except OSError as e:
            fail(f"웹 점검: {what} 을(를) 실행하지 못했어요: {e!r}")
            return
        if r.returncode != 0:
            tail = (r.stdout + r.stderr).strip().splitlines()[-30:]
            print("\n".join("    " + line for line in tail))
            fail(f"웹 점검 실패: {what}")
            return
        print(f"  - {what}: 통과")


class _NowResult(unittest.TextTestResult):
    """실패·오류를 그 자리에서 바로 찍음: 뒤에서 프로세스가 갑자기 죽어도(CI) 무엇이 왜 실패했는지 남게"""

    def _now(self, kind, test, err):
        self.stream.writeln(f"\n{kind}: {test.id()}\n{self._exc_info_to_string(err, test)}")
        self.stream.flush()

    def addError(self, test, err):
        super().addError(test, err)
        self._now("ERROR", test, err)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._now("FAIL", test, err)

    def stopTest(self, test):
        super().stopTest(test)
        if not gc.isenabled():              # Qt 테스트가 자동 GC 를 껐으면(ui/gc_guard.py) 테스트 사이에 화면 스레드에서 모음
            from ssalmeok.ui.gc_guard import collect_if_due
            collect_if_due()


def run_tests():
    faulthandler.enable()                   # 네이티브 크래시면 그때의 파이썬 스택을 찍음
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    res = unittest.TextTestRunner(verbosity=1, resultclass=_NowResult).run(suite)
    print(f"테스트: {res.testsRun}개")
    if not res.wasSuccessful():
        fail("단위 테스트 실패")


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else ""
    check_version(tag)
    check_asset_name()
    check_seal_key()
    check_imports()
    check_layers()
    check_mac_imports()
    check_web_data()
    check_web_golden()
    check_web_view_golden()
    check_web_workflow()
    check_web()
    run_tests()
    if errors:
        print(f"\n실패 {len(errors)}건")
        sys.exit(1)
    print("\n모두 통과")


if __name__ == "__main__":
    main()
