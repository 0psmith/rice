"""낮의 들판 지키기 밸런스 확인: 봇(devtools/day_field_bot.py)이 날짜마다 여러 판을 하고 버틴 시간·점수·레벨을 모읍니다.
기준은 설계 문서(docs/plans/2026-12-20-낮의-들판-끝없는-판.md)의 '밸런스 기준' 표입니다.
- simple: 날짜마다 버틴 시간 중간 3분 이상
- good (판마다 slip 0~0.35 로 사람마다 다른 실수):
  날짜마다 버틴 시간 중간 6~9분, 전체 90번째 백분위 12분 이하·최대 15분 미만, 날짜마다 중간 점수가 전체의 ±20%,
  5:00 레벨 중간 13~18, 7:00 보스를 잡은 판 절반 이상, 날짜마다 점수 75번째 / 25번째 1.3 이상
- 둘 다: 점수 확인(check) 실패 0, 초당 처치 최대가 KPS_DEFAULT 의 절반 이하
몇 분 걸려서 check.py 에는 없습니다. 사람이 읽는 도구라 기준을 벗어나도 종료 코드는 0 입니다.

사용법: uv run python scripts/day_field_balance.py [--days 30] [--games 20] [--skill good|simple] [--start 2026-12-20] [--limit 1900]
        [--cards best|random] [--start-weapon bees 또는 sickle:2]
--cards random 은 카드를 아무거나 골라 '무기' 줄(그 무기를 가진 판의 중간 점수 / 전체 중간, 기준 0.75~1.25)을 볼 때 씁니다.
--start-weapon 은 날마다의 시작 무기 대신 그 무기로 시작합니다(START_WEAPONS 를 정할 때).
--limit 은 한 판의 최대 초입니다. simple 의 3분 기준만 빨리 볼 때 400 처럼 줄입니다(그 초에서 멈춘 판은 그때까지 버틴 것으로 셈)."""
import argparse
import datetime
import multiprocessing
import random
import statistics
import time
from collections import defaultdict

from ssalmeok.core.arcade.day_field import check
from ssalmeok.core.arcade.day_field.today import today
from ssalmeok.core.balance import day_field as B
from ssalmeok.devtools.day_field_bot import Bot

SLIP_MAX = 0.35             # good 봇이 판마다 뽑는 slip 의 끝


def one(job):
    """한 판: (날짜, 점수, 버틴 초, 끝 상태, 레벨, 점수 확인 문제, 초당 처치, 5:00 레벨, 7:00 보스를 잡았는지,
    가진 무기들, 시작 무기)"""
    day, seed, skill, limit, cards, start = job
    slip = random.Random(seed).uniform(0, SLIP_MAX) if skill == "good" else 0.0
    seen = {"level": None, "boss": None, "n": 0}

    def on_step(w, events):
        if seen["level"] is None and w.time >= B.BOSS_AT:
            seen["level"] = w.level
        for ev in events:
            if ev[0] == "boss_in":
                seen["n"] += 1
                if seen["n"] == 3:                  # 3번째 보스 = 7:00 에 나오는 첫 한계 보스
                    seen["boss"] = ev[1]

    w = Bot(seed, skill, slip, cards, start).play(day, max_seconds=limit, on_step=on_step)
    bad = check(w.score, w.counts(), w.time, {"swarm_kps": B.KPS_DEFAULT})
    killed = seen["boss"] is not None and seen["boss"].dead
    return day, w.score, w.time, w.state, w.level, bad, w.kills / max(w.time, 1), seen["level"], killed, \
        [i for i in w.owned if i in B.WEAPON_IDS], start[0] if start else w.field.start


def pct(values, q):
    """q 번째 백분위 (0~100, 가까운 순위)"""
    v = sorted(values)
    return v[min(len(v) - 1, max(0, round(q / 100 * (len(v) - 1))))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--skill", choices=("good", "simple"), default="good")
    ap.add_argument("--start", default="2026-12-20")
    ap.add_argument("--limit", type=float, default=1900, help="한 판의 최대 초 (simple 을 빨리 볼 때 줄임)")
    ap.add_argument("--cards", choices=("best", "random"), default="best")
    ap.add_argument("--start-weapon", default=None, help="무기 id 또는 id:단계")
    a = ap.parse_args()
    start = None
    if a.start_weapon:
        wid, _, level = a.start_weapon.partition(":")
        if wid not in B.WEAPON_IDS:
            ap.error(f"모르는 무기: {wid}")
        start = (wid, int(level or 1))
    first = datetime.date.fromisoformat(a.start)
    days = [(first + datetime.timedelta(days=i)).isoformat() for i in range(a.days)]
    jobs = [(d, i * 1000 + g, a.skill, a.limit, a.cards, start) for i, d in enumerate(days) for g in range(a.games)]
    began = time.monotonic()
    with multiprocessing.Pool() as pool:
        rows = pool.map(one, jobs, chunksize=1)
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    good = a.skill == "good"
    times = [r[2] for r in rows]
    total = statistics.median(r[1] for r in rows)
    levels = [r[7] for r in rows if r[7] is not None]
    boss_part = sum(r[8] for r in rows) / len(rows)
    kps = max(r[6] for r in rows)
    fails = sum(r[5] is not None for r in rows)
    dusk = sum(r[3] == "dusk" for r in rows)
    print(f"{a.skill} · 날짜 {a.days} x {a.games}판 · {time.monotonic() - began:.0f}초")
    print(f"버틴 시간 중간 {statistics.median(times):.0f}초 · 90번째 {pct(times, 90):.0f}초 · 최대 {max(times):.0f}초 · "
          f"해 질 녘 {dusk}/{len(rows)} · 중간 점수 {total:,.0f} · "
          f"5:00 레벨 중간 {statistics.median(levels) if levels else '-'} (범위 {min(levels, default='-')}~{max(levels, default='-')}) · "
          f"7:00 보스 잡음 {boss_part:.0%} · 초당 처치 최대 {kps:.2f} · 점수 확인 실패 {fails}")
    misses = []
    if fails:
        misses.append("점수 확인 실패")
    if kps > B.KPS_DEFAULT / 2:
        misses.append("초당 처치")
    if good:
        if pct(times, 90) > 720:
            misses.append("90번째 시간")
        if max(times) >= 900:
            misses.append("최대 시간")
        if levels and not 13 <= statistics.median(levels) <= 18:
            misses.append("5:00 레벨")
        if boss_part < 0.5:
            misses.append("7:00 보스")
    groups = {"규칙": defaultdict(list), "맵": defaultdict(list), "보스": defaultdict(list)}
    out = defaultdict(list)
    for d in days:
        f, got = today(d), by[d]
        scores = [r[1] for r in got]
        med = statistics.median(scores)
        secs = statistics.median(r[2] for r in got)
        ratio = med / total if total else 0
        spread = pct(scores, 75) / max(1, pct(scores, 25))
        for name, key in (("규칙", f.rule_id), ("맵", f.map_id), ("보스", f.boss)):
            groups[name][key].append(ratio)
        mark = []
        if good:
            if not 360 <= secs <= 540:
                mark.append("시간 벗어남")
                out["시간"].append(d)
            if not 0.8 <= ratio <= 1.2:
                mark.append("점수 벗어남")
                out["점수"].append(d)
            if spread < 1.3:
                mark.append("점수 퍼짐 작음")
                out["퍼짐"].append(d)
        elif secs < 180:
            mark.append("3분 못 버팀")
            out["시간"].append(d)
        print(f"{d} {f.map_id:10}{f.rule_id:8}{f.mid_boss:9}{f.boss:9} {med:8,.0f} {ratio:5.2f} {secs:5.0f}초 "
              f"퍼짐 {spread:4.2f}  {' '.join(mark)}")
    for name, g in groups.items():
        print(name, "  ".join(f"{k} {statistics.mean(v):.2f}" for k, v in sorted(g.items())))
    for name, has in (("시작 무기", lambda r, i: r[10] == i), ("무기", lambda r, i: i in r[9])):
        line = []
        for i in B.WEAPON_IDS:
            got = [r for r in rows if has(r, i)]
            if got:
                mid = statistics.median(r[1] for r in got) / total if total else 0
                line.append(f"{i} {mid:.2f} ({statistics.median(r[2] for r in got):.0f}초, {sum(r[2] < 120 for r in got)}/{len(got)}판 2분 전)")
        print(name, " · ".join(line))
    for name, got in out.items():
        print(f"{name} 벗어난 날짜 {len(got)}: {' '.join(got)}")
        misses.append(f"날짜별 {name}")
    print("기준 통과" if not misses else "벗어난 기준: " + ", ".join(misses))


if __name__ == "__main__":
    main()
