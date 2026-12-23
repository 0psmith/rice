"""PyInstaller 로 묶은 exe 안에서도 pymunk(네이티브 라이브러리)가 도는지 보는 작은 프로그램.
빌드 job(.github/workflows/build.yml)이 앱을 빌드하기 전에 이 파일을 묶어서 켜 봅니다.
pymunk 용 PyInstaller 훅이 없어서, 앱은 켜지는데 또르르 텃밭만 열리지 않는 일을 막으려는 것입니다.

사용법: python scripts/pack_probe.py --build   (묶어서 켜 봄. 결과물은 build/pack_probe)
        묶인 exe 를 인자 없이 켜면 물리를 60스텝 돌리고 'pack ok' 를 찍음"""
import subprocess
import sys
from pathlib import Path


def probe():
    from ssalmeok.core.arcade.garden.physics import Space
    sp = Space(260, 330)
    a, b = sp.add(100, 310, 20, 0), sp.add(135, 310, 20, 0)
    seen = {p for _ in range(60) for p in sp.step()}
    if (a, b) not in seen:
        raise SystemExit("pack fail: 닿은 공을 알아채지 못했어요")
    print("pack ok")


def build():
    root = Path(__file__).resolve().parent.parent
    out = root / "build" / "pack_probe"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN", "--console",
                    "--onefile", "--name", "pack_probe", "--paths", str(root / "src"), "--distpath", str(out / "dist"),
                    "--workpath", str(out / "work"), "--specpath", str(out), __file__], check=True, cwd=root)
    exe = out / "dist" / ("pack_probe.exe" if sys.platform == "win32" else "pack_probe")
    r = subprocess.run([str(exe)], capture_output=True, timeout=120)
    sys.stdout.write(r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace"))
    if r.returncode or b"pack ok" not in r.stdout:
        raise SystemExit("묶은 exe 에서 pymunk 가 돌지 않아요")


if __name__ == "__main__":
    build() if "--build" in sys.argv else probe()
