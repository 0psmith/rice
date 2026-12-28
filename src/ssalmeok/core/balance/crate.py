"""쌀먹 - 오락실 '딱 열 상자' 숫자표 (바꿀 수 있는 값). 규칙은 core/arcade/crate/, 설계 docs/plans/2026-12-28-오락실-딱-열-상자.md

숫자를 바꾸면 scripts/crate_balance.py 로 날마다 규칙의 점수 차이를 봅니다(보통 날의 ±10% 안).
시간을 늘리는 값(SECONDS·CLOCKS·CLOCK_PLUS)을 바꾸면 서버 확인식의 132초도 같이 고칩니다(아래 MAX_SECONDS)."""

COLS, ROWS = 14, 11         # 칸 수
GOAL = 10                   # 네모 안의 합이 이 수면 거둠
SECONDS = 120.0             # 한 판 (판이 시작될 때와 섞을 때는 가지 않음)
GOLD, STONE = 10, 11        # 칸의 값: 1~9 는 숫자, 황금 사과(1~9 아무 수), 돌(묶을 수 없음)

CLOCKS, CLOCK_PLUS = 4, 3   # 시계 밭: 시계가 붙은 작물 수, 하나를 거두면 느는 초
GROW_EVERY = 6.0            # 쑥쑥 밭: 새싹이 돋는 간격(초)
SPROUT = 0.55               # 새싹이 작물이 될 때까지(초). 새싹은 빈칸으로 침
MAX_SECONDS = SECONDS + CLOCKS * CLOCK_PLUS     # 가장 긴 판 (서버 private.arcade_check_crate 와 같음)

INTRO = 1.05                # 판을 깔고 시작할 때까지
STUCK_WAIT = 0.6            # 묶을 곳이 없어진 뒤 섞기 시작할 때까지 (마지막 상자를 보여 줌)
MIX_SECONDS = 1.0           # 섞는 시간
MIX_TRIES = 20              # 이만큼 섞어도 묶을 곳이 없으면 새 판
LAST_SECONDS = 10           # 마지막 몇 초를 셀지
BIG = 5                     # 이만큼 넘게 묶으면 큰 상자

EVEN = (1,) * 9
LOW = (4, 4, 4, 4, 4, 3, 3, 3, 3)       # 작은 작물 풍년: 1~5 가 조금 더 자주


def _rule(name, desc, fall=False, gold=0, stone=0, clock=0, grow=0.0, weights=EVEN):
    return {"name": name, "desc": desc, "fall": fall, "gold": gold, "stone": stone, "clock": clock, "grow": grow, "weights": weights}


RULES = {
    "plain": _rule("보통 날", "네모로 묶어 합이 10이면 거둬요"),
    "fall": _rule("내리막 밭", "거두면 위에 있던 작물이 떨어져요", fall=True),
    "gold": _rule("황금 사과", "황금 사과는 어떤 숫자로도 쳐요", gold=4),
    "stone": _rule("돌밭", "돌이 든 네모는 거둘 수 없어요", stone=5),
    "small": _rule("작은 작물 풍년", "작은 숫자가 더 자주 나와요", weights=LOW),
    "grow": _rule("쑥쑥 밭", "빈칸에 새 작물이 자라요", grow=GROW_EVERY),
    "clock": _rule("시계 밭", f"시계를 거두면 {CLOCK_PLUS}초가 늘어요", clock=CLOCKS),
}
RULE_IDS = tuple(RULES)     # 게시한 뒤 수나 순서를 바꾸면 날짜마다의 규칙이 달라짐
