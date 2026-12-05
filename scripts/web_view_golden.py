"""웹 화면 글자·움직임 점검용 정답 파일 web/test/golden_view/*.json 을 파이썬 view/ 함수로 만듭니다 (docs/plans/2026-12-05-웹-버전.md).
웹(TypeScript)의 web/src/ui/sprites.ts(동물 자르기·크기 맞춤·걷기)와 web/src/ui/view.ts(작물 %·레벨 진행·배율 표시·매크로 경고 글)는
이 파일들과 같은 값을 내야 합니다. 정답은 늘 파이썬이 정하고, 웹 쪽이 손으로 고치지 않습니다.
view/sprites.py, view/progress.py, view/rates.py, view/macro.py 를 바꾸면 이 스크립트를 다시 돌립니다. scripts/check.py 가 파일이 최신인지 확인합니다.
장면은 내장 표만 씁니다 (서버 콘텐츠 없음: scripts/web_golden.py 의 _Tables 와 같음).
사용법:  uv run python scripts/web_view_golden.py

[파일]
  sprites.json   {"consts": {...}, "cut_plan": [...], "fit_plan": [...]}
    - consts: view/sprites.py 의 숫자 (웹 상수와 같아야 함)
    - cut_plan[i] = {"sw", "sh", "want", "empty": [[칸 x, 칸 y], ...], "out": [fs, {상태: [[x0, y0], ...]}] | null}
      empty 는 비어 있는(투명한) 칸 번호 (x0 // fs, y0 // fs)
    - fit_plan[i] = {"w", "h", "target", "out": ["zoom", 배율] | ["shrink", 너비, 높이]}
  walk_<n>.json  {"ids", "frames", "period", "rng", "steps": [{"W", "dt", "idle", "cps"}], "start": 스프라이트들, "after": [{"changed", "sprites"}]}
      ids 순서로 new_sprite(rng) 를 만들고(start), steps 를 차례로 step_sprites 에 넣은 결과입니다.
      frames: "<id>|<상태>|<0 또는 1(좌우 반전)>" -> 그림 이름 목록 (없으면 빈 목록), period: id -> 상태 -> 초 (없으면 null = GIF)
      스프라이트 하나 = {"x", "dir", "speed", "mult", "state", "fi", "ft", "turn", "img", "shown": [그림 이름, int(x)] | null}
  progress.json  {"crops": [{"st", "pct", "stage_text"}], "levels": [{"exp", "total", "lines", "tip", "progress": [레벨, 글자, 비율]}]}
  rates.json     {"names": {...}, "cases": [{"rates", "badge": [글자, 말풍선] | null}]}
  macro.json     {"BAND_TEXT", "MINI_BAND_TEXT", "CARD_TEXT", "SURPRISE", "LOCK"}

[난수 ScriptRng] 정해 둔 숫자를 차례로 내놓습니다. 웹도 같은 것을 만들어 씁니다.
  random()        -> 다음 숫자
  uniform(a, b)   -> a + (b - a) * random()           (CPython random.uniform 과 같은 식)
  choice(seq)     -> seq[int(random() * len(seq))]    (CPython 의 choice 는 random() 을 쓰지 않으므로 이 정의로 맞춤)

파일은 UTF-8(한글 그대로), 줄바꿈 LF, 끝에 줄바꿈 하나. 항목마다 한 줄입니다."""
import importlib.util
import json
import pathlib
import random

from ssalmeok.view import macro, progress, rates, sprites

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "web" / "test" / "golden_view"
HOW = "uv run python scripts/web_view_golden.py"


def _web_golden():
    """scripts/web_golden.py (내장 표만 쓰게 하는 _Tables 를 같이 씀)"""
    spec = importlib.util.spec_from_file_location("web_golden", ROOT / "scripts" / "web_golden.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------- 난수 ----------
class ScriptRng:
    def __init__(self, numbers):
        self.numbers = list(numbers)
        self.used = 0

    def random(self):
        if self.used >= len(self.numbers):
            raise RuntimeError("rng 목록이 모자라요")
        v = self.numbers[self.used]
        self.used += 1
        return v

    def uniform(self, a, b):
        return a + (b - a) * self.random()

    def choice(self, seq):
        return seq[int(self.random() * len(seq))]


def _numbers(seed, n=400):
    r = random.Random(seed)
    return [r.random() for _ in range(n)]


# ---------- 동물 ----------
def sprite_consts():
    return {"SHEET_ROWS": list(sprites.SHEET_ROWS), "SHEET_FPS": sprites.SHEET_FPS, "ANIMAL_BASE": sprites.ANIMAL_BASE,
            "ANIMAL_ZOOM": sprites.ANIMAL_ZOOM, "ANIMAL_DISPLAY": sprites.ANIMAL_DISPLAY,
            "ANIMAL_FACE_RIGHT": sprites.ANIMAL_FACE_RIGHT, "ANIMAL_SPEED_MIN": sprites.ANIMAL_SPEED_MIN,
            "ANIMAL_SPEED_MAX": sprites.ANIMAL_SPEED_MAX, "ANIMAL_SPEED_PER_CPS": sprites.ANIMAL_SPEED_PER_CPS,
            "ANIMAL_ACCEL": sprites.ANIMAL_ACCEL, "ANIMAL_DECEL": sprites.ANIMAL_DECEL,
            "ANIMAL_REST_SEC": sprites.ANIMAL_REST_SEC, "DEFAULT_PERIOD": sprites.DEFAULT_PERIOD}


CUT_CASES = [
    # (sw, sh, want, 빈 칸 [(칸 x, 칸 y)])
    (128, 96, {}, []),
    (128, 96, {}, [(2, 0), (3, 0), (1, 2)]),
    (128, 96, {"walk": 2}, [(0, 0), (1, 0)]),          # 적어 둔 칸 수는 비었어도 그대로
    (128, 96, {"walk": 9, "rest": 1}, []),             # 칸 수보다 많이 적으면 칸 수까지
    (192, 96, {}, [(0, 0), (0, 1)]),                   # 걷기·서기 줄 첫 칸이 비면 None
    (100, 96, {}, [(3, 2)]),                          # 너비가 칸의 배수가 아님
    (128, 2, {}, []),                                 # 칸 한 변 0
    (20, 96, {}, []),                                 # 너비가 한 칸보다 좁음
    (96, 96, {"idle": "2"}, [(1, 1), (2, 1)]),        # 글자 숫자도 int 로
]

FIT_CASES = [(32, 32), (16, 16), (48, 48), (64, 64), (24, 32), (96, 96), (128, 96), (100, 70), (5, 128), (7, 128),
             (0, 10), (10, 0), (33, 65), (200, 128)]


def cut_cases():
    out = []
    for sw, sh, want, empty in CUT_CASES:
        holes = set(empty)

        def is_empty(x0, y0, fs, holes=holes):
            return (x0 // fs, y0 // fs) in holes

        got = sprites.cut_plan(sw, sh, want, is_empty)
        res = None if got is None else [got[0], {k: [list(c) for c in v] for k, v in got[1].items()}]
        out.append({"sw": sw, "sh": sh, "want": want, "empty": [list(e) for e in empty], "out": res})
    return out


def fit_cases():
    return [{"w": w, "h": h, "target": sprites.ANIMAL_DISPLAY, "out": list(sprites.fit_plan(w, h))} for w, h in FIT_CASES] + \
        [{"w": 32, "h": 32, "target": 48, "out": list(sprites.fit_plan(32, 32, 48))},
         {"w": 64, "h": 64, "target": 48, "out": list(sprites.fit_plan(64, 64, 48))}]


# 동물 그림 이름 목록: a 는 시트(걷기 4·서기 2·쉬기 2, 좌우 반전 따로), b 는 GIF 처럼 한 장씩, c 는 걷는 그림이 없음(서기로), d 는 그림 없음
def _frames():
    f = {}
    for flip in (0, 1):
        for state, n in (("walk", 4), ("idle", 2), ("rest", 2)):
            f[f"a|{state}|{flip}"] = [f"a-{state}-{flip}-{i}" for i in range(n)]
            f[f"b|{state}|{flip}"] = [f"b-{state}-{flip}"]
        f[f"c|idle|{flip}"] = [f"c-idle-{flip}-{i}" for i in range(3)]
        f[f"c|rest|{flip}"] = [f"c-rest-{flip}-0"]
    return f


def _steps(seed):
    """dt·cps·쉰 시간을 바꿔 가며 (화면 배치 전 W<100 한 번, 처음엔 멈춤, 빠르게 침, 천천히, 멈춤, 오래 쉼)"""
    r = random.Random(seed)
    steps = [{"W": 50, "dt": 0.05, "idle": 0.0, "cps": 0}]
    t_idle = 0.0
    for i in range(160):
        phase = i // 20
        cps = [0, 12, 12, 3, 0, 0, 25, 1][phase]
        dt = [0.05, 0.05, 0.2, 0.033, 0.05, 0.5, 0.05, 0.016][phase]
        t_idle = 0.0 if cps else t_idle + dt * (6 if phase == 5 else 1)
        W = 390 if i < 120 else 160
        steps.append({"W": W, "dt": dt + r.choice((0.0, 0.001, 0.0005)), "idle": round(t_idle, 3), "cps": cps})
    return steps


def _sprite_json(sp):
    return {"x": sp["x"], "dir": sp["dir"], "speed": sp["speed"], "mult": sp["mult"], "state": sp["state"],
            "fi": sp["fi"], "ft": sp["ft"], "turn": sp["turn"], "img": sp["img"],
            "shown": None if sp["shown"] is None else [sp["img"], sp["shown"][1]]}


def run_case(ids, seed, period):
    frames = _frames()
    # 같은 그림 이름은 같은 객체 (파이썬 id(img) 비교가 이름 비교와 같아짐)
    objs = {k: list(v) for k, v in frames.items()}

    def frames_of(aid, state, flip):
        return objs.get(f"{aid}|{state}|{int(flip)}", [])

    def period_of(aid, state):
        return (period.get(aid) or {}).get(state)

    rng = ScriptRng(_numbers(seed))
    sp = {aid: sprites.new_sprite(rng) for aid in ids}
    start = {aid: _sprite_json(s) for aid, s in sp.items()}
    steps = _steps(seed)
    after = []
    for s in steps:
        changed = sprites.step_sprites(sp, s["W"], s["dt"], s["idle"], s["cps"], frames_of, period_of, rng)
        after.append({"changed": changed, "sprites": {aid: _sprite_json(x) for aid, x in sp.items()}})
    return {"ids": ids, "frames": frames, "period": period, "rng": rng.numbers[:rng.used], "steps": steps,
            "start": start, "after": after}


def build_sprites():
    return {"consts": sprite_consts(), "cut_plan": cut_cases(), "fit_plan": fit_cases()}


WALK_RUNS = {
    "walk_1": (["a", "b", "c", "d"], 11, {"a": {"walk": 1 / 6, "idle": 1 / 6, "rest": 0.25}}),
    "walk_2": (["b", "a"], 23, {}),
    "walk_3": (["a"], 5, {"a": {"walk": 0.1, "idle": 0.5, "rest": 0.5}}),
}


# ---------- 진행 글자 ----------
def build_progress():
    from ssalmeok.core.balance.crops import CROPS
    crops = []
    for c in CROPS:
        steps = c["steps"]
        for stage in range(4):
            if stage == 3:
                crops.append({"id": c["name"], "level": 1, "stage": 3, "progress": 0.0})
                continue
            for prog in (0.0, 1.0, steps[stage] * 0.333, steps[stage] - 0.01, steps[stage] / 2 + 0.7):
                crops.append({"id": c["name"], "level": 2, "stage": stage, "progress": prog})
    rows = [{"st": st, "pct": progress.crop_pct(st), "stage_text": progress.crop_stage_text(st)} for st in crops]

    class G:
        def __init__(self, exp, total):
            self.exp, self.total = exp, total

    from ssalmeok.core.balance.levels import LEVELS
    pairs = [(0, 0), (5, 5), (99, 99), (100, 80), (12345, 12000), (99999, 10), (123456789, 123456789)]
    pairs += [(LEVELS[i], LEVELS[i]) for i in (1, 10, 50)] + [(LEVELS[i] - 1, 0) for i in (2, 30)]
    pairs += [(LEVELS[-1], LEVELS[-1]), (LEVELS[-1] + 5000, 7), (10 ** 12, 10 ** 12 - 3)]
    levels = []
    for exp, total in pairs:
        g = G(exp, total)
        lv, text, ratio = progress.level_progress(exp)
        levels.append({"exp": exp, "total": total, "lines": progress.exp_lines(g), "tip": progress.exp_tip_text(g),
                       "progress": [lv, text, ratio]})
    return {"crops": rows, "levels": levels}


# ---------- 배율 표시 ----------
RATE_CASES = [
    None, {}, {"exp": 1}, {"exp": 2}, {"grow": 1.5}, {"coin": 0.5}, {"gem": 3}, {"gacha_animal": 0.4},
    {"gacha_animal": 0.123}, {"gacha_cost": 0.5}, {"gacha_cost": 2}, {"gacha_coin": 2},
    {"exp": 2, "grow": 2}, {"exp": 2, "grow": 3, "coin": 1.5}, {"exp": 2, "coin": 0.5},
    {"exp": 2, "gacha_animal": 0.3}, {"gacha_animal": 0.5, "gacha_cost": 0.8}, {"exp": 0.25, "grow": 0.25},
    {"exp": 1.25, "grow": 10}, {"exp": "x"}, {"exp": 99}, {"gem": 0.1, "gacha_cost": 10}, {"exp": 1.125}, {"grow": 2.375},
    {"gacha_animal": 0.125}, {"gacha_animal": 0.07},
]


def build_rates():
    cases = []
    for r in RATE_CASES:
        b = rates.rates_badge(r)
        cases.append({"rates": r, "badge": None if b is None else list(b)})
    return {"names": rates.RATE_NAMES, "cases": cases}


def build_macro():
    return {"BAND_TEXT": macro.BAND_TEXT, "MINI_BAND_TEXT": macro.MINI_BAND_TEXT, "CARD_TEXT": macro.CARD_TEXT,
            "SURPRISE": macro.SURPRISE, "LOCK": macro.LOCK}


def build_all():
    with _web_golden()._Tables():
        out = {"sprites": build_sprites(), "progress": build_progress(), "rates": build_rates(), "macro": build_macro()}
        for name, (ids, seed, period) in WALK_RUNS.items():
            out[name] = run_case(ids, seed, period)
        return out


# ---------- 파일 ----------
def _j(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


def dump(g):
    """맨 위 칸마다 한 줄, 목록 칸은 항목마다 한 줄"""
    parts = []
    for k, v in g.items():
        if isinstance(v, list):
            parts.append(_j(k) + ": [\n" + ",\n".join(_j(x) for x in v) + "\n]")
        else:
            parts.append(_j(k) + ": " + _j(v))
    return "{\n" + ",\n".join(parts) + "\n}\n"


def stale_message():
    """커밋된 파일이 지금 파이썬으로 다시 만든 것과 같으면 None, 다르거나 없으면 한국어 안내 글"""
    built = build_all()
    bad = []
    for name, g in built.items():
        path = OUT_DIR / f"{name}.json"
        try:
            have = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        except OSError:
            bad.append(f"{path.relative_to(ROOT).as_posix()} 가 없어요")
            continue
        if have != dump(g):
            bad.append(f"{path.relative_to(ROOT).as_posix()} 가 파이썬 view/ 와 달라요")
    extra = sorted(p.name for p in OUT_DIR.glob("*.json") if p.stem not in built) if OUT_DIR.is_dir() else []
    bad += [f"web/test/golden_view/{n} 은 만들지 않는 파일이에요" for n in extra]
    if bad:
        return "웹 화면 정답 파일: " + "; ".join(bad) + f". `{HOW}` 를 돌려 주세요"
    return None


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    built = build_all()
    for p in OUT_DIR.glob("*.json"):
        if p.stem not in built:
            p.unlink()
    for name, g in built.items():
        with open(OUT_DIR / f"{name}.json", "w", encoding="utf-8", newline="\n") as f:
            f.write(dump(g))
    print(f"정답 파일 {len(built)}개를 web/test/golden_view/ 에 썼어요")


if __name__ == "__main__":
    main()
