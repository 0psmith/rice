"""쌀먹 - 닫기(X)를 누르면 트레이로 보내기 (화면 없이 규칙과 글자만, 이슈 #109). ui/main/tray.py 와 설정 창 일반 탭이 같이 씁니다.

창 설정 close_to_tray 는 True(트레이로 보내기) / False(완전히 끄기) / 없음(아직 고르지 않음)입니다. 컴퓨터마다 다른 값이라
내보내지 않고 불러와도 지금 값을 둡니다 (storage/save.py 의 NOT_EXPORTED / KEEP_ON_IMPORT).
아직 고르지 않았으면(예전 사용자·새 사용자 모두) 처음 닫을 때 한 번 묻고 고른 값을 저장합니다. 그 뒤는 설정 > 일반에서 바꿉니다.
Windows 는 작업표시줄 오른쪽 시스템 트레이, macOS 는 메뉴바에 아이콘이 생깁니다 (Qt 의 QSystemTrayIcon)."""
CLOSE_KEY = "close_to_tray"

QUIT, TRAY, ASK = "quit", "tray", "ask"     # 닫기를 눌렀을 때 할 일: 진짜 끄기 / 트레이로 숨기기 / 물어보기


def close_choice(settings):
    """저장한 고른 값: True(트레이) / False(끄기) / None(아직 고르지 않음, 이상한 값도)"""
    v = (settings or {}).get(CLOSE_KEY)
    return v if isinstance(v, bool) else None


def close_action(settings, tray_ok, quitting=False):
    """닫기를 눌렀을 때 할 일 (QUIT / TRAY / ASK).
    quitting: 진짜 끄는 길(트레이·우클릭 메뉴의 종료, 업데이트·다시 켜기, 로그오프)이면 늘 QUIT.
    tray_ok: 이 컴퓨터에서 트레이를 쓸 수 있는지. 못 쓰면 고른 값과 상관없이 QUIT (묻지도 않음)."""
    if quitting or not tray_ok:
        return QUIT
    choice = close_choice(settings)
    if choice is None:
        return ASK
    return TRAY if choice else QUIT


def tray_shown(settings, tray_ok, hidden):
    """트레이 아이콘을 보일지: 트레이를 쓸 수 있고, 트레이로 보내기를 골랐거나 지금 창이 트레이에 숨어 있을 때"""
    return bool(tray_ok and (close_choice(settings) is True or hidden))


def place(mac):
    """아이콘이 사는 곳 이름: Windows 는 트레이, macOS 는 메뉴바"""
    return "메뉴바" if mac else "트레이"


def switch_title(mac):
    """설정 창 일반 탭의 스위치 이름"""
    return f"닫기(X)를 누르면 {place(mac)}로 보내기"


def switch_desc(mac, tray_ok):
    """스위치 아래 설명. 트레이를 못 쓰는 컴퓨터면 그렇다고 (스위치는 꺼 둠)"""
    if not tray_ok:
        return f"이 컴퓨터에서는 {place(mac)}를 쓸 수 없어서 닫으면 꺼져요"
    return f"창을 닫아도 꺼지지 않고 키 입력을 계속 세요 · 끄려면 {place(mac)} 아이콘 우클릭 > 종료"


ASK_TITLE = "창 닫기"
ASK_CANCEL = "취소"
ASK_QUIT = "완전히 끄기"


def ask_tray_button(mac):
    return f"{place(mac)}로 보내기"


def ask_text(mac):
    """처음 닫을 때 묻는 상자의 글"""
    where = "메뉴바" if mac else "작업표시줄 오른쪽 트레이"
    return (f"닫기(X)를 누르면 어떻게 할까요?\n\n"
            f"{place(mac)}로 보내기: 창만 숨기고 키 입력은 계속 세요. {where}의 쌀먹 아이콘을 누르면 다시 열려요.\n"
            f"완전히 끄기: 쌀먹을 끕니다.\n\n"
            f"나중에 설정 > 일반에서 바꿀 수 있어요.")


TIP = "쌀먹"                            # 트레이 아이콘 말풍선
MENU_OPEN = "열기"
MENU_QUIT = "종료"


def hidden_note(mac):
    """창을 처음 트레이로 보냈을 때 (켜 있는 동안 한 번) 띄우는 알림 글"""
    return f"쌀먹은 {place(mac)}에서 키 입력을 계속 세고 있어요. 끄려면 아이콘 우클릭 > 종료"
