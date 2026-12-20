"""쌀먹 - 저장 파일 읽기/쓰기 (Windows: %APPDATA%\\쌀먹\\data.json, macOS: ~/Library/Application Support/쌀먹/data.json). 화면과 무관.
- 저장은 원자적으로 합니다: data.json.tmp 에 다 쓰고 디스크에 내린 뒤 이름만 바꿉니다. 바꾸기 전의 멀쩡한 파일은 data.json.bak 으로 남습니다.
- 읽다가 깨진 파일을 만나면 백업에서 되살리고, 백업도 깨졌으면 새로 시작합니다. 깨진 파일은 지우지 않고
  data.json.broken-<시각> 으로 옮겨 둡니다. 무슨 일이 있었는지는 last_load_kind / last_load_note 에 남깁니다 (화면이 안내).
- carry.json: 업데이트로 다시 켤 때 진행 중인 부스트의 남은 시간을 한 번만 넘기는 파일입니다 (아래 write_carry / take_carry).
- 봉인(storage/seal.py): 저장 파일과 내보낸 파일에 "seal" 을 함께 씁니다. 확인은 키가 있는 exe 만 합니다.
  - 앱 밖에서 바뀐 저장 파일('edited')은 쓰지 않습니다 (주인 결정 2026-12-05). 그 파일은 data.json.edited-<시각> 으로 옮겨
    남기고, 봉인이 맞는 마지막 기록(.tmp / .bak)으로 되돌린 뒤 켠 뒤 한 번 알립니다 (last_load_kind "reverted"). 이때는 'dev'
    표시를 남기지 않습니다. 정상 기록이 하나도 없을 때만 예전처럼 그 파일을 'edited' 표시와 함께 씁니다.
    어느 쪽이든 last_load_edited 가 True 라, 로그인해 있으면 동기화가 서버 기록을 받아 씁니다 (ui/online.py).
  - 개발용 실행(소스)이 쓴 파일은 'debug' 표시만 남기고 그대로 씁니다.
  - 봉인한 저장 파일을 한 번 쓴 컴퓨터에는 저장 폴더에 .seal 파일이 생기고, 그 뒤로는 봉인이 없는 저장 파일도 'edited' 입니다.
  - 앱 밖에서 바뀐 본 파일은 .bak 으로 돌리지 않습니다 (_rotate_backup): .bak 은 늘 마지막 정상 기록으로 남습니다.
  - 불러오기(가져오기)는 봉인이 맞지 않거나 없는 파일을 받지 않습니다 (parse_import)."""
import json
import os
import sys
import time

from ssalmeok.core.farm import clean_farm_report, mark_dev, new_farm
from ssalmeok.storage import seal

# ---------- 저장 ----------
SAVE_FOLDER = "쌀먹"


def default_save_dir(platform=None, environ=None, home=None):
    """저장 폴더. Windows 는 %APPDATA%\\쌀먹 (APPDATA 가 없으면 사용자 폴더 아래),
    macOS 는 ~/Library/Application Support/쌀먹 (Mac 앱이 설정·기록을 두는 표준 위치).
    platform / environ / home 은 테스트용 (생략하면 지금 컴퓨터 값)."""
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    home = os.path.expanduser("~") if home is None else home
    if platform == "darwin":
        return os.path.join(home, "Library", "Application Support", SAVE_FOLDER)
    return os.path.join(environ.get("APPDATA", home), SAVE_FOLDER)


SAVE_DIR = default_save_dir()
SAVE_PATH = os.path.join(SAVE_DIR, "data.json")

# 마지막 load() 에서 일어난 일: "" 보통 / "backup" 백업에서 되살림 / "broken" 깨진 파일을 남기고 새로 시작
# / "blocked" 깨진 파일을 옮기지 못해 이번 실행에서는 저장하지 않음. note 는 사용자에게 보여 줄 글.
last_load_kind = ""
last_load_note = ""
last_load_mark = ""         # 마지막 load() 에서 농장에 새로 남긴 'dev' 표시 ("edited" / "debug" / "" 없음). 화면에는 알리지 않음
last_load_edited = False    # 마지막 load() 에서 앱 밖에서 바뀐 저장 파일을 만남 (되돌렸든 표시하고 썼든). 로그인하면 서버 기록을 씀
last_load_used_edited = False   # 마지막 load() 가 정상 기록이 없어 바뀐 파일의 기록을 'edited' 표시와 함께 씀
_edited_copied = False      # 이번 실행에서 앱 밖에서 바뀐 파일을 옮기지 못해 복사해 둔 적 있음 (잠긴 파일을 저장 때마다 또 복사하지 않게)
MARKER_NAME = ".seal"       # 이 컴퓨터가 봉인한 저장 파일을 쓴 적이 있다는 표시 (내용 없음)
_blocked = False            # True 면 save() 가 아무것도 쓰지 않음 (옮기지 못한 깨진 파일을 덮어쓰지 않게)
_save_failing = False       # 저장 실패를 한 번만 로그에 남기려고


def _log(msg):
    """stderr 로 남깁니다 (exe 에서는 platform.log 가 stderr 를 qt_log.txt 로 돌려 둠)."""
    try:
        print(f"[저장 {time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", file=sys.stderr)
    except Exception:
        pass


def _tmp_path():
    return SAVE_PATH + ".tmp"


def _bak_path():
    return SAVE_PATH + ".bak"


def _marker_path():
    return os.path.join(SAVE_DIR, MARKER_NAME)


def _record_text(total, settings, farm):
    """저장 파일 글. 봉인은 total 과 farm 만 덮습니다 (settings 는 컴퓨터마다 다른 창 설정)."""
    return json.dumps({"total": total, "settings": settings, "farm": farm, "seal": seal.make(total, farm)})


def _has_seal(path):
    """파일이 없거나 봉인("seal" 항목)이 있으면 True. 못 읽으면 False"""
    if not os.path.exists(path):
        return True
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.loads(f.read())
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and "seal" in d


def _write_marker():
    """키가 있는 실행에서 봉인한 저장을 마친 뒤: .seal 이 없으면 만듭니다. 업데이트 직후 첫 저장에서는 예전(봉인 없는) 본 파일이
    .bak 으로 옮겨지므로, .bak 도 봉인된 뒤에 만듭니다 (그 .bak 으로 되살려도 'edited' 가 되지 않게)."""
    if not seal.has_key():
        return
    path = _marker_path()
    if os.path.exists(path) or not _has_seal(_bak_path()):
        return
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("")
    except OSError as e:
        _log(f".seal 을 만들지 못함: {e!r}")


def read_record(d):
    """저장 파일·내보낸 파일의 내용 확인 (load 와 parse_import 가 같이 씀).
    (total, settings, farm, 기본값으로 바꾼 항목 목록)을 돌려줍니다. 기록 모양이 아니면 ValueError.
    settings 가 dict 가 아니면 {} 로 둡니다 (기록이 아니라 창 설정이라 문제 목록에는 넣지 않음)."""
    if not isinstance(d, dict):
        raise ValueError("기록 모양이 아님")
    raw_farm = d.get("farm", {})                # 아주 예전 파일(농장 전)에는 farm 이 없음
    if not isinstance(raw_farm, dict):
        raise ValueError("farm 이 dict 가 아님")
    problems = []
    try:
        total = int(d.get("total", 0))
    except (TypeError, ValueError, OverflowError):
        total = -1
    if total < 0:
        problems.append("total")
        total = 0
    farm, farm_problems = clean_farm_report(raw_farm)
    problems += farm_problems
    farm["exp"] = max(farm["exp"], total)       # 예전 저장 파일(경험치 항목 없음)은 총 타자 수로 채움 -> 레벨 그대로
    settings = d.get("settings", {})
    if not isinstance(settings, dict):
        settings = {}
    # 옛 파일에 있던 "keys"(키별 횟수)나 키 모양 항목은 읽지 않고 버립니다.
    return total, settings, farm, problems


def _read_save(path):
    """저장 파일 하나를 읽어 ((total, settings, farm), 기본값으로 바꾼 항목 목록, 읽은 dict).
    깨졌으면 ValueError, 못 열면 OSError. (봉인 확인은 load 가 읽은 dict 로 합니다)"""
    last = None
    for _ in range(3):                          # 백신·동기화 프로그램이 잠깐 잡고 있을 수 있어 조금 기다렸다 다시
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
            break
        except PermissionError as e:
            last = e
            time.sleep(0.2)
    else:
        raise last
    try:
        d = json.loads(text)
    except ValueError:
        raise ValueError("JSON 이 아니거나 내용이 깨짐")
    total, settings, farm, problems = read_record(d)
    return (total, settings, farm), problems, d


def _free_name(base):
    """base 가 없으면 base, 있으면 base-1, base-2 ... 중 비어 있는 이름"""
    name, i = base, 0
    while os.path.exists(name):
        i += 1
        name = f"{base}-{i}"
    return name


def _preserve(path, move=True, label="broken"):
    """깨진 파일을 <이름>.<label>-<시각> 으로 옮겨(move=False 면 복사해) 남깁니다. 지우거나 덮어쓰지 않습니다.
    label: "broken" 깨진 파일 / "edited" 앱 밖에서 바뀐 파일. 남긴 경로, 못 남겼으면 None."""
    dest = _free_name(f"{path}.{label}-{time.strftime('%Y%m%d-%H%M%S')}")
    if move:
        try:
            os.rename(path, dest)
            return dest
        except OSError:
            pass
    try:                                        # 옮기지 못하면(잠겨 있음) 내용을 복사라도 해 둠
        with open(path, "rb") as src, open(dest, "wb") as out:
            out.write(src.read())
        return dest
    except OSError as e:
        _log(f"파일을 남기지 못함: {path} ({e!r})")
        return None


def _set_note(kind, note):
    global last_load_kind, last_load_note
    last_load_kind, last_load_note = kind, note
    _log(f"불러오기: {kind} - {note}")


def _kept_text(kept):
    names = ", ".join(os.path.basename(p) for p in kept)
    return f" 원래 파일은 지우지 않고 {names} 로 남겨 두었어요 ({SAVE_DIR})." if kept else ""


def _try_read(path, kept):
    """load 의 한 단계: 읽으면 (결과, 문제 목록, 읽은 dict), 깨졌으면 그 파일을 .broken 으로 옮기고 kept 에 적은 뒤 None.
    본 파일을 옮기지도 못하면 OSError (덮어쓰면 안 되므로 저장을 막아야 함)."""
    try:
        return _read_save(path)
    except Exception as e:
        _log(f"{os.path.basename(path)} 을 읽지 못함: {e!r}")
    if path == _tmp_path():                     # 쓰다 만 임시 파일은 남길 필요 없음 (다음 저장이 덮어씀)
        return None
    dest = _preserve(path)
    if dest is None and path == SAVE_PATH:
        raise OSError("깨진 저장 파일을 옮기지 못함")
    if dest:
        kept.append(dest)
    return None


def load():
    """(total, settings, farm). 본 파일 → 저장 도중 끝나 남은 .tmp(다 쓴 것만 읽힘) → .bak 순서로 읽습니다.
    깨진 파일은 .broken 으로 남기고, 파일이 있었는데 새 농장으로 시작하거나 값을 고쳤으면 last_load_kind / last_load_note 에 남깁니다.
    봉인(키가 있는 exe 만): 앱 밖에서 바뀐 파일('edited')은 건너뛰고 다음 파일을 봅니다. 봉인이 맞는 파일이 있으면 그 기록으로
    되돌리고(_revert), 없을 때만 처음 만난 바뀐 파일을 'dev' 표시와 함께 씁니다. 어느 쪽이든 last_load_edited 가 True.
    'debug'(개발용 실행이 쓴 파일)는 표시만 남기고 그대로 씁니다 (_seal_mark)."""
    global last_load_kind, last_load_note, last_load_mark, last_load_edited, last_load_used_edited, _blocked
    last_load_kind, last_load_note, last_load_mark, last_load_edited, _blocked = "", "", "", False, False
    last_load_used_edited = False
    main, tmp, bak = SAVE_PATH, _tmp_path(), _bak_path()
    had_main, had_bak = os.path.exists(main), os.path.exists(bak)
    marker = os.path.exists(_marker_path())
    kept = []                                   # .broken 으로 남긴 파일들
    edited = None                               # 앱 밖에서 바뀌어 건너뛴 첫 파일 (경로, 읽은 것)
    for path in (main, tmp, bak):
        if not os.path.exists(path):
            continue
        try:
            got = _try_read(path, kept)
        except OSError:
            _blocked = True
            _set_note("blocked", "저장 파일을 읽지 못했고 옮길 수도 없었어요. 기록을 덮어쓰지 않도록 이번 실행에서는 "
                                 "저장하지 않아요. 프로그램을 껐다가 다시 켜 주세요.")
            return 0, {}, new_farm()
        if got is None:
            continue
        if seal.load_mark(got[2], marker) == "edited":
            last_load_edited = True
            if edited is None:
                edited = (path, got)
            continue                            # 바뀌기 전의 정상 기록을 찾아 봄
        if edited is not None:
            return _revert(edited[0], path, got[0], kept)
        return _use(path, got, had_main, kept)
    if edited is not None:                      # 정상 기록이 없음: 예전처럼 'edited' 표시를 남기고 씀
        last_load_used_edited = True
        return _use(edited[0], edited[1], had_main, kept)
    if had_main or had_bak:
        _set_note("broken", "저장 파일이 깨져서 읽지 못했고 백업도 쓸 수 없어 새로 시작해요." + _kept_text(kept))
    return 0, {}, new_farm()


def read_settings(save_dir=None):
    """창 설정(settings)만 읽습니다. 파일을 고치거나 옮기지 않고 예외도 내지 않습니다 (없거나 못 읽으면 {}).
    QApplication 을 만들기 전(화면 크기, view/scale.py)에 쓰려고 둔 것으로, load 와 같은 순서(본 파일 → .tmp → .bak)로 보고
    앱 밖에서 바뀐 파일은 load 처럼 건너뜁니다 (그런 파일만 있으면 그 설정을 씀)."""
    d = SAVE_DIR if save_dir is None else save_dir
    main = os.path.join(d, "data.json")
    try:
        marker = os.path.exists(os.path.join(d, MARKER_NAME))
    except Exception:
        marker = False
    edited = None
    for path in (main, main + ".tmp", main + ".bak"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.loads(f.read())
            if not isinstance(raw, dict):
                continue
            st = raw.get("settings", {})
            st = st if isinstance(st, dict) else {}
            if seal.load_mark(raw, marker) == "edited":
                if edited is None:
                    edited = st
                continue
            return st
        except Exception:
            continue
    return edited if edited is not None else {}


def _use(path, got, had_main, kept):
    """load 가 고른 파일 path 의 기록을 씁니다: 봉인 표시를 남기고, 백업에서 되살렸거나 값을 고쳤으면 안내 글을 남깁니다."""
    res, problems, raw = got
    _seal_mark(raw, res[2])
    if path == _bak_path() or (path == _tmp_path() and had_main):
        _set_note("backup", "저장 파일을 읽지 못해 바로 전 백업에서 기록을 되살렸어요. "
                            "마지막 몇 초 동안의 기록은 빠졌을 수 있어요." + _kept_text(kept))
    elif problems:                              # 읽었지만 일부 값이 이상해 그 항목만 기본값으로 바꿈: 원본을 복사해 둠
        copy = _preserve(path, move=False)
        _set_note("fixed", f"저장 파일의 일부 값({', '.join(problems[:5])})이 올바르지 않아 그 항목만 처음 값으로 "
                           "바꿨어요." + _kept_text([copy] if copy else []))
    return res


def _revert(edited_path, good_path, res, kept):
    """앱 밖에서 바뀐 파일(edited_path)을 쓰지 않고, 봉인이 맞는 마지막 기록(good_path 의 res)으로 되돌립니다.
    바뀐 본 파일은 지우지 않고 data.json.edited-<시각> 으로 옮겨 둡니다 (옮기지 못하면 복사. 그때는 다음 저장의
    _rotate_backup 이 다시 옮김). 'dev' 표시는 남기지 않습니다 (쓰는 기록은 정상이므로). 켠 뒤 한 번 안내합니다."""
    if edited_path == SAVE_PATH:                # 쓰다 만 .tmp 는 남길 필요 없음 (다음 저장이 덮어씀)
        dest = _keep_edited(edited_path)
        if dest:
            kept.append(dest)
    _log(f"{os.path.basename(edited_path)} 이 앱 밖에서 바뀌어(봉인 다름) 쓰지 않고 "
         f"{os.path.basename(good_path)} 의 기록으로 되돌림")
    global last_load_kind, last_load_note
    last_load_kind = "reverted"
    last_load_note = ("저장 파일이 앱 밖에서 바뀌어서 마지막 정상 기록으로 되돌렸어요. "
                      "마지막 몇 초 동안의 기록은 빠졌을 수 있어요." + _kept_text(kept))
    return res


def _keep_edited(path):
    """앱 밖에서 바뀐 파일을 data.json.edited-<시각> 으로 옮겨 남깁니다. 옮기지 못하면(잠김) 이번 실행에서 한 번만 복사합니다
    (잠긴 파일을 저장할 때마다 복사해 같은 파일이 쌓이지 않게). 남긴 경로, 남기지 않았으면 None."""
    global _edited_copied
    if _edited_copied:
        dest = _free_name(f"{path}.edited-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            os.rename(path, dest)
            return dest
        except OSError:
            return None
    dest = _preserve(path, label="edited")
    if dest and os.path.exists(path):           # 옮기지 못해 복사함
        _edited_copied = True
    return dest


def _seal_mark(raw, farm):
    """읽은 저장 파일 raw 의 봉인을 확인해, 맞지 않으면 farm 에 'dev' 표시를 남깁니다 (키가 없는 실행은 아무것도 안 함).
    알림 상자는 띄우지 않고 로그에 한 번만 남깁니다. 표시는 다음 저장에서 봉인과 함께 파일에 남습니다."""
    global last_load_mark
    mark = seal.load_mark(raw, os.path.exists(_marker_path()))
    if mark and mark_dev(farm, mark):
        last_load_mark = mark
        _log(f"저장 파일 봉인이 맞지 않아 농장에 '{mark}' 표시를 남김 (온라인 순위에서 빠짐)")


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _rotate_backup():
    """지금 본 파일이 멀쩡하면 data.json.bak 으로 옮깁니다 (바로 뒤에 새 파일로 바꿈).
    깨져 있으면 백업 대신 .broken 으로, 앱 밖에서 바뀌었으면(키가 있는 exe 만) .edited 로 남겨 .bak 이 늘 마지막 정상 기록이게 합니다.
    못 읽으면(잠김) 그대로 둡니다."""
    main = SAVE_PATH
    if not os.path.exists(main):
        return
    try:
        _, _, raw = _read_save(main)
    except ValueError:
        _log("저장하려는데 data.json 이 깨져 있어 남겨 둠")
        _preserve(main)
        return
    except OSError:
        return
    if seal.load_mark(raw, os.path.exists(_marker_path())) == "edited":
        _log("저장하려는데 data.json 이 앱 밖에서 바뀌어 있어 백업으로 쓰지 않고 남겨 둠")
        _keep_edited(main)
        return
    os.replace(main, _bak_path())


def save(total, settings, farm):
    """원자 저장. 성공하면 True, 실패하면 False (실패는 로그에 남김. 화면은 다음에 다시 저장함)."""
    global _save_failing
    if _blocked:
        return False
    tmp = _tmp_path()
    try:
        text = _record_text(total, settings, farm)
        os.makedirs(SAVE_DIR, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())               # 정전이 나도 다 쓴 파일만 남게 디스크에 먼저 내림
        try:
            _rotate_backup()
        except OSError as e:                   # 백업을 못 만들어도 저장은 계속
            _log(f"백업을 만들지 못함: {e!r}")
        os.replace(tmp, SAVE_PATH)
    except Exception as e:
        if not _save_failing:
            _log(f"저장하지 못함: {e!r}")
        _save_failing = True
        if os.path.exists(SAVE_PATH):          # 본 파일이 없으면(백업으로 옮긴 직후 실패) 다 쓴 .tmp 가 최신이라 남김
            _remove(tmp)
        return False
    if _save_failing:
        _log("저장이 다시 됨")
    _save_failing = False
    _write_marker()
    return True


# ---------- 내보내기 / 불러오기 ----------
# 컴퓨터마다 다른 값: 내보내지 않음 (ui_scale·ui_scale_hint_seen: 화면 크기, view/scale.py, close_to_tray: 닫으면 트레이로, view/tray.py,
# hide_topbar: 기본 화면 상단 바 숨기기, view/hide.py. 작은 화면에서 쓰는 모양이라 컴퓨터마다 다름.
# arcade_big: 오락실 [크게], day_field_pet: 낮의 들판에 함께 갈 동물. 그림이 있는 동물이 컴퓨터마다 다를 수 있음,
# arcade_sound·arcade_sfx_volume·arcade_music_volume: 오락실 소리 켜짐·크기. 스피커·자리가 컴퓨터마다 다름, view/sound.py)
NOT_EXPORTED = ("qt_pos", "qt_mini_pos", "walk_monitor", "walk_taskbar", "dock_popups", "magnet_popups", "ui_scale", "ui_scale_hint_seen",
                "close_to_tray", "hide_topbar", "arcade_big", "day_field_pet", "arcade_sound", "arcade_sfx_volume",
                "arcade_music_volume")
# 불러와도 지금 값을 유지하는 창 설정
KEEP_ON_IMPORT = ("qt_pos", "qt_mini_pos", "walk_monitor", "walk_taskbar", "dock_popups", "magnet_popups", "topmost", "mini", "ui_scale",
                  "ui_scale_hint_seen", "close_to_tray", "hide_topbar", "arcade_big", "day_field_pet", "arcade_sound",
                  "arcade_sfx_volume", "arcade_music_volume")


def export_name(now=None):
    return time.strftime("쌀먹_백업_%Y%m%d_%H%M.json", time.localtime(now))


def build_export(total, settings, farm):
    """내보낼 파일 내용. 저장 파일처럼 봉인을 붙입니다 (불러올 때 확인)."""
    st = {k: v for k, v in settings.items() if k not in NOT_EXPORTED}
    total = int(total)
    return {"total": total, "settings": st, "farm": farm, "seal": seal.make(total, farm)}


def write_export(path, total, settings, farm):
    """파일로 씁니다. 성공하면 None, 실패하면 이유 글."""
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(build_export(total, settings, farm), f, ensure_ascii=False, indent=1)
        return None
    except Exception as e:
        return f"파일을 쓰지 못했어요 ({e.__class__.__name__})"


SEASON_BACKUP = "data.json.season-{}"       # 전체 초기화 전 기록 (save_dir 안, 끝에 .bak, 예전 이름 그대로)


def season_backup_path(save_dir, season):
    """전체 초기화 전 기록을 남길 새 경로: data.json.season-<번호>.bak, 이미 있으면 -2, -3 ... (덮어쓰지 않음)"""
    base = os.path.join(save_dir, SEASON_BACKUP.format(int(season)))
    path, i = base + ".bak", 1
    while os.path.exists(path):
        i += 1
        path = f"{base}-{i}.bak"
    return path


def write_season_backup(save_dir, season, total, settings, farm):
    """초기화 번호 season 의 (초기화 전) 기록을 저장 폴더에 내보내기 모양(설정 > 기록 > 불러오기로 다시 쓸 수 있음)으로 남깁니다.
    창 위치 같은 컴퓨터별 설정은 뺍니다. 남긴 경로 (실패하면 OSError)"""
    os.makedirs(save_dir, exist_ok=True)
    path = season_backup_path(save_dir, season)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(build_export(total, settings or {}, farm), f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return path


IMPORT_EDITED = "쌀먹 밖에서 바뀐 파일이라 가져올 수 없어요."
IMPORT_NO_SEAL = "쌀먹 밖에서 바뀌지 않았는지 확인할 수 없는 파일이라 가져올 수 없어요 (예전 버전에서 내보낸 파일도 그래요)."


def parse_import(text, report=False):
    """불러온 글을 확인해 (total, settings, farm)을 돌려줍니다. 쌀먹 기록이 아니거나 값이 이상하면 ValueError(안내 글).
    저장 파일 읽기와 달리 이상한 값을 조용히 고치지 않습니다 (고치면 보석·동물 등이 말없이 사라질 수 있어서).
    봉인 (키가 있는 exe 만, 주인 결정 2026-12-05): 맞지 않으면 IMPORT_EDITED, 없으면 IMPORT_NO_SEAL 로 받지 않습니다
    (내보낸 파일에는 버전이 적혀 있지 않아, 봉인이 생기기 전 파일인지 봉인을 지운 파일인지 알 수 없음).
    개발용 실행이 내보낸 파일('debug')은 받되 농장에 'debug' 표시를 남깁니다 (seal.import_mark).
    report=True 면 (total, settings, farm, 새로 남긴 표시 "debug" / None) — 화면이 가져오기 전에 알리려고."""
    try:
        d = json.loads(text)
    except Exception:
        raise ValueError("JSON 파일이 아니거나 내용이 깨져 있어요.")
    if not isinstance(d, dict) or not isinstance(d.get("farm"), dict) or not isinstance(d["farm"].get("crops"), list):
        raise ValueError("쌀먹 기록 파일이 아니에요.")
    got = seal.check(d)
    if got == seal.EDITED:
        raise ValueError(IMPORT_EDITED)
    if got == seal.MISSING:
        raise ValueError(IMPORT_NO_SEAL)
    total, settings, farm, problems = read_record(d)
    if problems:
        shown = ", ".join(problems[:5]) + (f" 외 {len(problems) - 5}개" if len(problems) > 5 else "")
        raise ValueError(f"기록 안의 값이 올바르지 않아요 ({shown}).")
    mark = seal.import_mark(d)
    if mark and not mark_dev(farm, mark):
        mark = None                             # 이미 같거나 더 강한 표시가 있던 기록
    settings = {k: v for k, v in settings.items() if k not in KEEP_ON_IMPORT}
    if report:
        return total, settings, farm, mark
    return total, settings, farm


def read_import(path, report=False):
    """파일을 읽어 parse_import 결과를 돌려줍니다. 문제가 있으면 ValueError(안내 글)."""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except Exception:
        raise ValueError("파일을 읽지 못했어요.")
    return parse_import(text, report)


def merge_settings(current, imported):
    """불러온 설정에 지금의 창 설정(위치, 항상 위, 미니, 모니터)을 합칩니다."""
    out = dict(imported)
    for k in KEEP_ON_IMPORT:
        if k in current:
            out[k] = current[k]
    return out


# ---------- 업데이트로 다시 켤 때 부스트 넘기기 (carry.json) ----------
# 진행 중인 부스트는 이제 농장 'boosts' 칸(끝나는 시각)에 저장돼 껐다 켜도 이어집니다 (이슈 #179, core/farm.py).
# 이 파일은 그 칸이 없던 예전 버전에서 업데이트할 때를 위해 남겨 둔 길입니다 (농장 칸에서 이미 켠 종류는 Game.restore_carry 가 건너뜀).
# 다시 켜기 직전에 쓰고, --after-update <이전 pid> 로 켜진 새 프로그램이 한 번 읽고 지웁니다.
# 모양: {"version": 1, "pid": 이전 프로그램 pid, "written": 쓴 시각(벽시계, 다른 프로세스와 비교해야 해서),
#        "boosts": Game.carry_state() 결과}  (키 입력 같은 기록은 없고 부스트 남은 시간뿐)
CARRY_NAME = "carry.json"
CARRY_VERSION = 1
CARRY_STALE_SECS = 600      # 쓴 지 이보다 오래된 파일은 이번 재시작 것이 아니라고 보고 버림
CARRY_MAX_ELAPSED = 60      # 쓴 뒤 흐른 시간을 남은 시간에서 빼되 이만큼까지만


def _carry_path():
    return os.path.join(SAVE_DIR, CARRY_NAME)


def write_carry(boosts, pid, now=None):
    """진행 중인 부스트(boosts)를 carry.json 에 원자적으로 씁니다. 넘길 것이 없으면 남은 파일을 지웁니다.
    파일을 썼으면 True (실패해도 업데이트를 막지 않도록 예외는 내지 않고 로그만)."""
    if not boosts:
        discard_carry()
        return False
    path = _carry_path()
    tmp = path + ".tmp"
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        text = json.dumps({"version": CARRY_VERSION, "pid": int(pid),
                           "written": time.time() if now is None else now, "boosts": boosts})
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return True
    except Exception as e:
        _log(f"부스트를 넘길 파일을 쓰지 못함: {e!r}")
        _remove(tmp)
        return False


def discard_carry():
    _remove(_carry_path())


def take_carry(prev_pid, now=None):
    """carry.json 을 읽고 (결과와 상관없이) 지웁니다. 이전 프로그램 pid 가 맞고 너무 오래되지 않았으면
    (boosts, 흐른 초)를 돌려주고, 파일이 없거나 깨졌거나 pid 가 다르거나 오래됐으면 None.
    흐른 시간은 0 ~ CARRY_MAX_ELAPSED 로 자릅니다 (벽시계가 뒤로 갔으면 0)."""
    path = _carry_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return None
    except Exception as e:
        _log(f"부스트 넘김 파일을 읽지 못해 지움: {e!r}")
        discard_carry()
        return None
    discard_carry()                                  # 한 번만 씀
    try:
        if (not isinstance(d, dict) or d.get("version") != CARRY_VERSION or not isinstance(d.get("boosts"), dict)
                or isinstance(d.get("pid"), bool) or int(d["pid"]) != int(prev_pid)):
            return None
        age = (time.time() if now is None else now) - float(d["written"])
    except (TypeError, ValueError, OverflowError, KeyError):
        return None
    if age > CARRY_STALE_SECS:
        return None
    return d["boosts"], min(max(0.0, age), CARRY_MAX_ELAPSED)
