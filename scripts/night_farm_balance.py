"""밤의 농장 지키기 밸런스 확인: 봇(devtools/night_farm_bot.py)이 날짜마다 여러 판을 하고 점수·시간·웨이브를 모읍니다.
기준(설계 문서): 날마다의 중간 점수가 전체 중간 점수의 ±20% 안. 몇 분 걸려서 check.py 에는 없습니다.

사용법: uv run python scripts/night_farm_balance.py [--days 30] [--games 20] [--skill 1.0] [--start 2026-12-17]"""
import argparse
import datetime
import multiprocessing
import statistics
from collections import defaultdict

from ssalmeok.core.arcade.night_farm import check
from ssalmeok.core.arcade.night_farm.tonight import tonight
from ssalmeok.devtools.night_farm_bot import Bot


def one(job):
    day, seed, skill = job
    w = Bot(seed, skill).play(day)
    return day, w.score, w.wave, w.time, w.state, check(w.score, w.counts(), w.time, {"max_kps": 8}), w.kills / max(w.time, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--skill", type=float, default=1.0)
    ap.add_argument("--start", default="2026-12-17")
    a = ap.parse_args()
    first = datetime.date.fromisoformat(a.start)
    days = [(first + datetime.timedelta(days=i)).isoformat() for i in range(a.days)]
    jobs = [(d, i * 1000 + g, a.skill) for i, d in enumerate(days) for g in range(a.games)]
    with multiprocessing.Pool() as pool:
        rows = pool.map(one, jobs, chunksize=4)
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    total = statistics.median(r[1] for r in rows)
    print(f"전체 중간 점수 {total:,.0f} · 웨이브 {statistics.median(r[2] for r in rows)} · "
          f"시간 {statistics.median(r[3] for r in rows) / 60:.1f}분 (긴 것 {max(r[3] for r in rows) / 60:.1f}분) · "
          f"새벽 {sum(r[4] == 'dawn' for r in rows)}/{len(rows)} · 초당 처치 최대 {max(r[6] for r in rows):.2f} · "
          f"점수 확인 실패 {sum(r[5] is not None for r in rows)}")
    groups = {"규칙": defaultdict(list), "맵": defaultdict(list), "보스": defaultdict(list)}
    for d in days:
        n, med = tonight(d), statistics.median(r[1] for r in by[d])
        ratio = med / total
        groups["규칙"][n.rule_id].append(ratio)
        groups["맵"][n.map_id].append(ratio)
        groups["보스"][n.bosses[0]].append(ratio)
        print(f"{d} {n.map_id:8}{n.rule_id:9}{n.bosses[0]:8} {med:9,.0f} {ratio:5.2f} {'' if 0.8 <= ratio <= 1.2 else '<- 벗어남'}"
              f"  웨이브 {statistics.median(r[2] for r in by[d]):4} {statistics.median(r[3] for r in by[d]) / 60:4.1f}분")
    for name, g in groups.items():
        print(name, "  ".join(f"{k} {statistics.mean(v):.2f}" for k, v in sorted(g.items())))


if __name__ == "__main__":
    main()
