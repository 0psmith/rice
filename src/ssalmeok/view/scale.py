"""쌀먹 - 화면 크기(앱 배율) 설정 (화면 없이 계산만, 이슈 #87). 설정 창 일반 탭의 '화면 크기' 줄과 시작(app.py)이 같이 씁니다.

창 설정 ui_scale 은 배율 %(100/125/150/175/200, 기본 100)이고 컴퓨터마다 다른 값이라 내보내지 않고 불러와도 지금 값을 둡니다
(storage/save.py 의 NOT_EXPORTED / KEEP_ON_IMPORT). 서버 동기화는 원래 창 설정을 올리지 않습니다.

Qt 의 배율은 QApplication 을 만들기 전에만 정할 수 있어, 시작할 때 저장 파일의 설정만 읽어(storage/save.py 의 read_settings)
환경 변수 QT_SCALE_FACTOR 를 넣습니다 (apply_env). Windows·macOS 의 화면 배율(devicePixelRatio) 위에 곱해집니다.
사용자가 QT_SCALE_FACTOR 를 직접 정해 두었으면 그 값을 그대로 둡니다. 우리가 넣었다는 표시로 SCALE_MARK_ENV 를 같이 넣고,
다시 켤 때(updater.clean_env) 둘 다 빼서 새 프로그램이 설정을 다시 읽게 합니다 (strip_env)."""
UI_SCALE_KEY = "ui_scale"
HINT_KEY = "ui_scale_hint_seen"     # 큰 모니터 안내를 이 컴퓨터에서 한 번 보였음
SCALES = (100, 125, 150, 175, 200)
DEFAULT_SCALE = 100
SOFT_SCALES = (125, 175)            # 도트 그림이 살짝 흐릴 수 있는 배율 (정수 배가 아님)
SCALE_ENV = "QT_SCALE_FACTOR"
SCALE_MARK_ENV = "SSALMEOK_UI_SCALE"    # 쌀먹이 SCALE_ENV 를 넣었다는 표시 (값은 배율 %)
HINT_MIN_WIDTH = 2560               # 주 모니터 논리 너비가 이 이상이고
HINT_MAX_DPR = 1.0                  # 화면 배율(devicePixelRatio)이 이 이하(Windows 100%)면 안내

TITLE = "화면 크기"
DESC = ("큰 모니터에서 창이 작게 보이면 키워요. 다시 켜면 적용돼요. "
        "125%·175%는 도트 그림이 살짝 흐릴 수 있어요(150%·200% 권장).")
ENV_DESC = "QT_SCALE_FACTOR 환경 변수로 배율이 정해져 있어 이 설정은 쓰이지 않아요."
HINT_TITLE = "화면 크기 안내"
HINT_TEXT = "화면이 커서 창이 작게 보일 수 있어요. 설정 → 일반 → 화면 크기에서 키울 수 있어요."
RESTART_BTN = "지금 다시 켜기"


def clean_scale(value):
    """아무 값 -> SCALES 중 하나. 목록에 없거나 숫자가 아니면 DEFAULT_SCALE."""
    if isinstance(value, bool) or not isinstance(value, int):
        return DEFAULT_SCALE
    return value if value in SCALES else DEFAULT_SCALE


def ui_scale(settings):
    """창 설정에서 화면 크기 %"""
    return clean_scale(settings.get(UI_SCALE_KEY)) if isinstance(settings, dict) else DEFAULT_SCALE


def scale_text(scale):
    """버튼 글자: '150%'"""
    return f"{clean_scale(scale)}%"


def factor_text(scale):
    """QT_SCALE_FACTOR 값: 125 -> '1.25', 200 -> '2'"""
    s = clean_scale(scale)
    return f"{s / 100:g}"


def env_value(scale, environ):
    """시작할 때 넣을 QT_SCALE_FACTOR 값. 100% 이거나 사용자가 이미 정해 두었으면 None (넣지 않음)."""
    s = clean_scale(scale)
    if s == DEFAULT_SCALE or environ.get(SCALE_ENV):
        return None
    return factor_text(s)


def apply_env(environ, settings):
    """설정을 보고 environ 에 QT_SCALE_FACTOR(와 표시)를 넣습니다. 넣은 배율 % 또는 None.
    지난 실행이 넣은 표시가 남아 있으면(다시 켜기에서 빼지 못한 경우) 먼저 지우고 새로 정합니다."""
    strip_env(environ)
    s = ui_scale(settings)
    v = env_value(s, environ)
    if v is None:
        return None
    environ[SCALE_ENV] = v
    environ[SCALE_MARK_ENV] = str(s)
    return s


def strip_env(environ):
    """쌀먹이 넣은 QT_SCALE_FACTOR 를 뺍니다 (사용자가 직접 정한 값은 그대로). 다시 켜는 새 프로그램이 설정을 다시 읽게."""
    if environ.pop(SCALE_MARK_ENV, None) is not None:
        environ.pop(SCALE_ENV, None)
    return environ


def env_override(environ):
    """사용자(쌀먹 밖)가 QT_SCALE_FACTOR 를 정해 두었으면 True (설정이 쓰이지 않음)"""
    return bool(environ.get(SCALE_ENV)) and not environ.get(SCALE_MARK_ENV)


def running_scale(environ):
    """지금 실행에 쓰인 화면 크기 %. 사용자가 QT_SCALE_FACTOR 를 직접 정해 두었으면 None."""
    if env_override(environ):
        return None
    mark = environ.get(SCALE_MARK_ENV)
    if mark:
        try:
            return clean_scale(int(mark))
        except ValueError:
            return DEFAULT_SCALE
    return DEFAULT_SCALE


def effective_scale(environ):
    """지금 실행에 실제로 곱해진 배율 % (사용자가 QT_SCALE_FACTOR 를 정했으면 그 값, 못 읽으면 100)"""
    run = running_scale(environ)
    if run is not None:
        return run
    try:
        v = float(environ.get(SCALE_ENV)) * 100
    except (TypeError, ValueError):
        return DEFAULT_SCALE
    return v if v > 0 else DEFAULT_SCALE


def fits(option, current, size, avail):
    """배율 option % 로 다시 켰을 때 창(size=(너비, 높이), 지금 배율 current % 에서의 논리 px)이
    화면 작업 영역(avail=(너비, 높이), 지금 배율의 논리 px) 안에 들어가면 True. 값을 못 읽으면 True (막지 않음)."""
    try:
        k = clean_scale(option) / float(current)
        return size[0] * k <= avail[0] + 0.5 and size[1] * k <= avail[1] + 0.5
    except (TypeError, ValueError, ZeroDivisionError, IndexError):
        return True


TOO_BIG_TIP = "이 화면에는 너무 커요"


def options(saved, current, size, avail):
    """설정 줄의 버튼들: [(배율, 누를 수 있는지, 화면에 들어가는지)].
    화면에 안 들어가는 배율은 막되, 저장한 값과 100% 는 늘 누를 수 있음 (저장한 값이 안 들어가면 그대로 고른 채 말풍선만)."""
    saved = clean_scale(saved)
    out = []
    for v in SCALES:
        ok = fits(v, current, size, avail)
        out.append((v, ok or v == saved or v == DEFAULT_SCALE, ok))
    return out


def needs_restart(settings, environ):
    """저장한 화면 크기가 지금 실행과 달라 다시 켜야 적용되면 True (환경 변수로 정해져 있으면 False)"""
    run = running_scale(environ)
    return run is not None and ui_scale(settings) != run


def should_hint(settings, width, dpr, environ):
    """큰 모니터를 100%로 쓰는 것 같으면 True: 아직 안내한 적 없고, 화면 크기 100%, 환경 변수 없음,
    주 모니터 논리 너비 HINT_MIN_WIDTH 이상, devicePixelRatio HINT_MAX_DPR 이하 (Mac 레티나는 2라 해당 없음)."""
    if not isinstance(settings, dict) or settings.get(HINT_KEY):
        return False
    if ui_scale(settings) != DEFAULT_SCALE or environ.get(SCALE_ENV):
        return False
    try:
        return width >= HINT_MIN_WIDTH and dpr <= HINT_MAX_DPR
    except TypeError:
        return False


def restart_note(scale):
    """바꾼 뒤 보이는 안내"""
    return f"다시 켜면 {scale_text(scale)}로 바뀌어요."
