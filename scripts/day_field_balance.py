"""낮의 들판 지키기 밸런스 확인: 봇(devtools/day_field_bot.py)이 날짜마다 여러 판을 하고 점수·시간·클리어·레벨을 모읍니다.
기준(설계 문서): simple 봇은 날짜마다 중간 시간 3분 이상, good 봇은 날마다의 중간 점수가 전체 중간 점수의 ±20% 안이고
10분 레벨 25~35, 점수 확인(check) 실패 0, 초당 처치 최대가 KPS_DEFAULT 의 절반 이하. 몇 분 걸려서 check.py 에는 없습니다.

사용법: uv run python scripts/day_field_balance.py [--days 30] [--games 20] [--skill good|simple] [--start 2026-12-20] [--limit 700]
--limit 은 한 판의 최대 초입니다. simple 의 3분 기준만 빨리 볼 때 300 처럼 줄입니다(점수는 그 초에서 멈춘 값)."""
import argparse
import datetime
import multiprocessing
import statistics
import time
from collections import defaultdict

from ssalmeok.core.arcade.day_field import check
from ssalmeok.core.arcade.day_field.today import today
from ssalmeok.core.balance import day_field as B
from ssalmeok.devtools.day_field_bot import Bot


def one(job):
    day, seed, skill, limit = job
    w = Bot(seed, skill).play(day, max_seconds=limit)
    bad = check(w.score, w.counts(), w.time, {"swarm_kps": B.KPS_DEFAULT})
    return day, w.score, w.time, w.state, w.level, bad, w.kills / max(w.time, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--skill", choices=("good", "simple"), default="good")
    ap.add_argument("--start", default="2026-12-20")
    ap.add_argument("--limit", type=float, default=700, help="한 판의 최대 초 (simple 을 빨리 볼 때 줄임)")
    a = ap.parse_args()
    first = datetime.date.fromisoformat(a.start)
    days = [(first + datetime.timedelta(days=i)).isoformat() for i in range(a.days)]
    jobs = [(d, i * 1000 + g, a.skill, a.limit) for i, d in enumerate(days) for g in range(a.games)]
    began = time.monotonic()
    with multiprocessing.Pool() as pool:
        rows = pool.map(one, jobs, chunksize=1)
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    total = statistics.median(r[1] for r in rows)
    clears = [r for r in rows if r[3] == "clear"]
    print(f"{a.skill} · 날짜 {a.days} x {a.games}판 · {time.monotonic() - began:.0f}초")
    print(f"전체 중간 점수 {total:,.0f} · 시간 {statistics.median(r[2] for r in rows):.0f}초 · "
          f"클리어 {len(clears)}/{len(rows)} · 클리어 레벨 중간 "
          f"{statistics.median(r[4] for r in clears) if clears else '-'} "
          f"(범위 {min((r[4] for r in clears), default='-')}~{max((r[4] for r in clears), default='-')}) · "
          f"초당 처치 최대 {max(r[6] for r in rows):.2f} · 점수 확인 실패 {sum(r[5] is not None for r in rows)}")
    groups = {"규칙": defaultdict(list), "맵": defaultdict(list), "보스": defaultdict(list)}
    good = a.skill == "good"
    out = {"점수": [], "시간": [], "레벨": []}
    for d in days:
        f, got = today(d), by[d]
        med = statistics.median(r[1] for r in got)
        secs = statistics.median(r[2] for r in got)
        level = statistics.median(r[4] for r in got)
        ratio = med / total if total else 0
        groups["규칙"][f.rule_id].append(ratio)
        groups["맵"][f.map_id].append(ratio)
        groups["보스"][f.boss].append(ratio)
        mark = []
        if good and not 0.8 <= ratio <= 1.2:            # 점수 차이와 레벨은 good 봇의 기준
            mark.append("점수 벗어남")
            out["점수"].append(d)
        if good and not 25 <= level <= 35:
            mark.append("레벨 벗어남")
            out["레벨"].append(d)
        if secs < 180:
            mark.append("3분 못 버팀")
            out["시간"].append(d)
        print(f"{d} {f.map_id:10}{f.rule_id:8}{f.mid_boss:9}{f.boss:9} {med:8,.0f} {ratio:5.2f} "
              f"{secs:5.0f}초 클리어 {sum(r[3] == 'clear' for r in got)}/{len(got)} 레벨 {level:4.1f}  {' '.join(mark)}")
    for name, g in groups.items():
        print(name, "  ".join(f"{k} {statistics.mean(v):.2f}" for k, v in sorted(g.items())))
    for name, got in out.items():
        if good or name == "시간":
            print(f"{name} 벗어난 날짜 {len(got)}: {' '.join(got)}")


if __name__ == "__main__":
    main()
