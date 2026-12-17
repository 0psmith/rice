"""대메뉴 목록 (Qt 없음). 기본 화면 상단의 대메뉴 버튼을 누르면 펼쳐지는 판(ui/main/menu_panel.py)과
우클릭 메뉴의 '메뉴 >'(ui/main_window.py)가 같은 목록·순서·막힘 규칙을 씁니다.
항목마다 id(창 여는 동작의 이름, MainWindow.menu_actions 의 키), 이름(말풍선·메뉴 글자), 그림(판은 images/btn_<그림>.png, 우클릭 메뉴는 icon_<그림>.png),
준비됐는지(ready)와 온라인 기능인지(online)를 적습니다. 새 창이 생기면 그 항목의 ready 를 켜고 동작만 이으면 됩니다."""

SOON = "준비 중"                     # 아직 만들지 않은 항목 표시
OFFLINE = "온라인 꺼짐"              # 온라인 기능을 쓸 수 없는 판(서버 주소·키 없음)에서 순위 표시
MENU_COLS = 3                        # 펼침 판 한 줄 칸 수 (3 x 3)

# 대메뉴 항목 (화면 순서: 위 줄부터 왼쪽 -> 오른쪽)
MENU_ITEMS = (
    # 칸 자리는 기획 시안(통합요청 2차 1쪽)대로 (이슈 #206)
    {"id": "shop", "name": "상점", "icon": "shop", "ready": True, "online": False},
    {"id": "gacha", "name": "뽑기", "icon": "gacha", "ready": True, "online": False},
    {"id": "basket", "name": "바구니", "icon": "basket", "ready": True, "online": False},
    {"id": "arcade", "name": "오락실", "icon": "arcade", "ready": True, "online": False},
    # 일일 퀘스트·도전과제 창 (이슈 #160·#161). 진행도는 로그인 없이도 보이고 받기만 로그인 (창 안에서 안내)
    {"id": "achievements", "name": "도전과제", "icon": "trophy", "ready": True, "online": False},
    # 마이페이지 창 (이슈 #156). 온라인 기능이 없어도 열려 내 통계를 보이므로 online 이 아님 (대표 고르기만 창 안에서 막힘)
    {"id": "account", "name": "마이페이지", "icon": "friends", "ready": True, "online": False},
    {"id": "ranking", "name": "순위", "icon": "stats", "ready": True, "online": True},
    {"id": "help", "name": "도움말", "icon": "help", "ready": False, "online": False},
    {"id": "notice", "name": "공지", "icon": "notice", "ready": True, "online": False},
)


def menu_entries(online=True, actions=None):
    """화면에 그릴 대메뉴 항목들. online: 온라인 기능을 쓸 수 있는지 (서버 설정이 있음, 로그인과는 상관없음).
    actions: 이어진 동작 id 들(주면 그 안에 없는 항목은 준비 중으로 봄).
    돌려주는 dict: id, name, icon, enabled(누르면 동작), why(막힌 까닭: '' / SOON / OFFLINE),
    tip(말풍선 글자), label(우클릭 메뉴 글자)."""
    out = []
    for item in MENU_ITEMS:
        why = ""
        if not item["ready"] or (actions is not None and item["id"] not in actions):
            why = SOON
        elif item["online"] and not online:
            why = OFFLINE
        name = item["name"]
        out.append({"id": item["id"], "name": name, "icon": item["icon"], "enabled": not why, "why": why,
                    "tip": f"{name} ({why})" if why else name,
                    "label": f"{name} ({why})" if why else name})
    return out


def menu_rows(entries, cols=MENU_COLS):
    """펼침 판의 줄 나누기: [[항목, ...], ...] (한 줄에 cols 개)"""
    return [list(entries[i:i + cols]) for i in range(0, len(entries), cols)]
