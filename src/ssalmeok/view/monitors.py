"""쌀먹 - 작업표시줄 동물의 모니터 고르기 규칙 (화면 없이 계산만). Tk 버전의 list_monitors / current_monitor /
check_walker_fullscreen 계산 부분입니다. 모니터 목록을 읽고 창을 띄우는 일은 ui/main/walkers.py 가 합니다.
모니터 하나: {dev(이름), mon(전체 영역), work(작업표시줄 뺀 영역), primary, size(실제 픽셀)}"""
from ssalmeok.view.sprites import ANIMAL_DISPLAY

WALK_PAD = 4                    # 동물 창 높이 = 동물 그림 높이 + 이 여유(px)
SHELL_CLASSES = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")    # 바탕화면·작업표시줄은 전체 화면으로 안 봄


def sort_monitors(mons):
    """주 모니터가 맨 앞, 나머지는 왼쪽→오른쪽, 위→아래"""
    return sorted(mons, key=lambda d: (not d["primary"], d["mon"][0], d["mon"][1]))


def pick_monitor(mons, want):
    """작업표시줄 동물을 보여 줄 모니터. 고른 모니터가 지금 없으면 주 모니터. 목록이 비면 None."""
    if not mons:
        return None
    for m in mons:
        if want and m["dev"] == want:
            return m
    return mons[0]


def walker_geo(work, size=ANIMAL_DISPLAY):
    """동물 창의 (x, y, 너비, 높이): 작업 영역(작업표시줄 뺀 영역) 바로 아래 끝, 너비는 작업 영역 전체.
    size: 걷는 동물 중 가장 큰 출력 크기(px, 기본 64). 창 높이 = size + WALK_PAD 이고 창 아래 끝(발 자리)은 그대로"""
    l, t, r, b = work
    h = int(size) + WALK_PAD
    return (l, b - h, max(100, r - l), h)


def monitor_label(i, m, count):
    """'모니터 1 (주)  2560×1440' (하나뿐이면 끝에 안내)"""
    w, h = m["size"]
    label = f"모니터 {i + 1}{' (주)' if m['primary'] else ''}  {w}×{h}"
    return label + "  (하나뿐이에요)" if count == 1 else label


def monitor_setting(dev, mons):
    """저장할 값: 주 모니터는 '기본'(빈 글자)으로 저장"""
    primary = next((m["dev"] for m in mons if m["primary"]), "")
    return "" if dev == primary else dev


def is_fullscreen(class_name, rect, mon):
    """맨 앞 창(class_name, rect=(왼쪽, 위, 오른쪽, 아래))이 모니터 영역 mon 전체를 덮으면 True. 바탕화면·작업표시줄은 제외."""
    if class_name in SHELL_CLASSES:
        return False
    return rect[0] <= mon[0] and rect[1] <= mon[1] and rect[2] >= mon[2] and rect[3] >= mon[3]
