"""딱 열 상자 밸런스 확인: 사람을 흉내 낸 봇(devtools/crate_bot.py)이 날마다 규칙마다 여러 판을 하고 점수를 잽니다.
기준은 설계 문서(docs/plans/2026-12-28-오락실-딱-열-상자.md)의 '완료 기준'입니다.
- 네 빠르기 모두에서 규칙마다 점수 중앙값이 보통 날의 ±10% 안, 점수 확인 실패 0
봇이 찾는 데 걸리는 시간은 가정이라, 점수 자체가 아니라 규칙끼리의 차이만 봅니다.
사람이 읽는 도구라 기준을 벗어나도 종료 코드는 0 입니다.

사용법: uv run python scripts/crate_balance.py [--rules plain fall …] [--games 400] [--seed 0]"""
import argparse
import multiprocessing
import os
import random
import statistics
import time

from ssalmeok.core.arcade.crate import check
from ssalmeok.core.arcade.crate.today import Rule
from ssalmeok.core.balance import crate as B
from ssalmeok.devtools.crate_bot import SPEEDS, play


def one(job):
    """한 판: (규칙, 빠르기, 점수, 묶은 횟수, 섞은 횟수, 새 판 횟수, 확인 문제)"""
    rid, slow, seed = job
    w, (mixed, dealt) = play(Rule("2027-01-04", rid), random.Random(f"{rid}-{slow}-{seed}"), slow)
    return rid, slow, w.score, w.crates, mixed, dealt, check(w.score, w.counts(), w.time, {"max_bps": 2})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules", nargs="+", default=list(B.RULES), choices=list(B.RULES))
    ap.add_argument("--games", type=int, default=400)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rules = ["plain"] + [r for r in a.rules if r != "plain"]            # 비교하려면 보통 날이 늘 있어야 함
    jobs = [(r, s, a.seed + n) for s in SPEEDS for r in rules for n in range(a.games)]
    t = time.perf_counter()
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) // 2)) as pool:
        rows = pool.map(one, jobs, chunksize=8)
    for s in SPEEDS:
        base = statistics.median(x[2] for x in rows if x[:2] == ("plain", s))
        print(f"[느림 {s}]  보통 날 중앙 {base:.0f}")
        for r in rules:
            v = [x for x in rows if x[:2] == (r, s)]
            sc = [x[2] for x in v]
            q = statistics.quantiles(sc, n=4)
            print(f"  {r:6} {statistics.median(sc):4.0f} ({statistics.median(sc) / base * 100 - 100:+4.0f}%)  25~75% {q[0]:4.0f}~{q[2]:4.0f}"
                  f"  최고 {max(sc):4}  묶음 {statistics.median(x[3] for x in v):3.0f}  섞음 {sum(x[4] for x in v) / len(v):.2f}"
                  f"  새 판 {sum(x[5] for x in v) / len(v):.2f}  확인 실패 {sum(x[6] is not None for x in v)}")
    print(f"{len(jobs)}판 {time.perf_counter() - t:.0f}초")


if __name__ == "__main__":
    main()
