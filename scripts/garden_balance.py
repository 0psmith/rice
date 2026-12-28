"""또르르 텃밭 밸런스 확인: 봇(devtools/garden_bot.py)이 날마다 규칙마다 여러 판을 하고 점수·판 길이·물리를 잽니다.
기준은 설계 문서(docs/plans/2026-12-23-또르르-텃밭.md, 2026-12-27-또르르-텃밭-새-밭.md)의 '완료 기준'입니다.
- 규칙마다 greedy 점수 중앙값이 보통 밭의 ±10% 안, greedy 가 random 보다 40% 넘게 높음
  (판마다 편차가 커서 40~60판으로는 보통 밭의 중앙값도 ±7% 흔들림. 150판으로 판단함)
- 멈춘 작물의 겹침 2px 이하, 벽 밖으로 나간 작물 0, 두 스텝(60fps 한 프레임) 5ms 이하, 점수 확인 실패 0
사람이 읽는 도구라 기준을 벗어나도 종료 코드는 0 입니다.

사용법: uv run python scripts/garden_balance.py [--rules plain tilt …] [--games 150] [--seed 0] [--skill greedy random]"""
import argparse
import multiprocessing
import os
import statistics
import time

from ssalmeok.core.arcade.garden import check
from ssalmeok.core.arcade.garden.today import Rule
from ssalmeok.core.balance import garden as B
from ssalmeok.devtools.garden_bot import Bot, Strain


def one(job):
    """한 판: (규칙, 봇, 점수, 놓은 수, 가장 깊은 겹침, 벽 밖 수, 스텝 시간 목록의 p99, 확인 문제, 가장 많은 작물, 끝 상태, 합친 횟수)"""
    rid, skill, seed = job
    strain, ms, last = Strain(), [], [time.perf_counter()]

    def on_step(w):
        ms.append((time.perf_counter() - last[0]) * 1000)
        strain(w)
        last[0] = time.perf_counter()

    w = Bot(seed, skill).play(Rule("2027-01-04", rid), on_step=on_step)
    ms.sort()
    return (rid, skill, w.score, w.drops, strain.deep, strain.out, ms[int(len(ms) * 0.99)],
            check(w.score, w.counts(), w.time, {"max_dps": B.DPS_DEFAULT}), strain.most, w.state, tuple(w.merges))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules", nargs="+", default=list(B.RULES), choices=list(B.RULES))
    ap.add_argument("--games", type=int, default=150)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--skill", nargs="+", default=["greedy", "random"], choices=("greedy", "random"))
    a = ap.parse_args()
    rules = ["plain"] + [r for r in a.rules if r != "plain"]            # 비교하려면 보통 밭이 늘 있어야 함
    jobs = [(r, k, a.seed + s) for k in a.skill for r in rules for s in range(a.games)]
    t = time.perf_counter()
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) // 2)) as pool:
        rows = pool.map(one, jobs, chunksize=2)
    base = {k: statistics.median(x[2] for x in rows if x[:2] == ("plain", k)) for k in a.skill}
    for k in a.skill:
        print(f"[{k}]  보통 밭 중앙 {base[k]:.0f}")
        for r in rules:
            v = [x for x in rows if x[:2] == (r, k)]
            sc = sorted(x[2] for x in v)
            q = statistics.quantiles(sc, n=4)
            print(f"  {r:9} {statistics.median(sc):6.0f} ({statistics.median(sc) / base[k] * 100 - 100:+4.0f}%)"
                  f"  25~75% {q[0]:6.0f}~{q[2]:6.0f}  놓음 {statistics.median(x[3] for x in v):4.0f}  최대 {max(x[8] for x in v):3}개"
                  f"  겹침 {max(x[4] for x in v):.1f}px  벽 밖 {sum(x[5] for x in v)}  스텝 p99 {max(x[6] for x in v):.2f}ms"
                  f"  확인 실패 {sum(x[7] is not None for x in v)}  상한 {sum(x[9] != 'over' for x in v)}"
                  f"  호박 {sum(x[10][9] for x in v) / len(v):.1f}")
    if len(a.skill) == 2:
        mid = {(r, k): statistics.median(x[2] for x in rows if x[:2] == (r, k)) for r in rules for k in a.skill}
        print("greedy / random  " + "  ".join(f"{r} {mid[r, 'greedy'] / mid[r, 'random']:.2f}배" for r in rules))
    print(f"{len(jobs)}판 {time.perf_counter() - t:.0f}초")


if __name__ == "__main__":
    main()
