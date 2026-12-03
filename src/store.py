"""쌀먹 - 저장 파일 읽기/쓰기 (%APPDATA%\\쌀먹\\data.json). 화면과 무관."""
import json
import os
import time

from data import clean_farm, new_farm

# ---------- 저장 ----------
_APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
SAVE_DIR = os.path.join(_APPDATA, "쌀먹")
SAVE_PATH = os.path.join(SAVE_DIR, "data.json")


def load():
    try:
        with open(SAVE_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        # 옛 파일에 있던 "keys"(키별 횟수)나 키 모양 항목은 읽지 않고 버립니다.
        total = int(d.get("total", 0))
        farm = clean_farm(d.get("farm", {}))
        farm["exp"] = max(farm["exp"], total)    # 예전 저장 파일(경험치 항목 없음)은 총 타자 수로 채움 -> 레벨 그대로
        return total, d.get("settings", {}), farm
    except Exception:
        return 0, {}, new_farm()


def save(total, settings, farm):
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        with open(SAVE_PATH, "w", encoding="utf-8") as f:
            json.dump({"total": total, "settings": settings, "farm": farm}, f)
    except Exception:
        pass


# ---------- 내보내기 / 불러오기 ----------
NOT_EXPORTED = ("qt_pos", "qt_mini_pos", "walk_monitor")           # 컴퓨터마다 다른 값: 내보내지 않음
KEEP_ON_IMPORT = ("qt_pos", "qt_mini_pos", "walk_monitor", "topmost", "mini")   # 불러와도 지금 값을 유지하는 창 설정


def export_name(now=None):
    return time.strftime("쌀먹_백업_%Y%m%d_%H%M.json", time.localtime(now))


def build_export(total, settings, farm):
    st = {k: v for k, v in settings.items() if k not in NOT_EXPORTED}
    return {"total": int(total), "settings": st, "farm": farm}


def write_export(path, total, settings, farm):
    """파일로 씁니다. 성공하면 None, 실패하면 이유 글."""
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(build_export(total, settings, farm), f, ensure_ascii=False, indent=1)
        return None
    except Exception as e:
        return f"파일을 쓰지 못했어요 ({e.__class__.__name__})"


def parse_import(text):
    """불러온 글을 확인해 (total, settings, farm)을 돌려줍니다. 쌀먹 기록이 아니거나 값이 이상하면 ValueError(안내 글)."""
    try:
        d = json.loads(text)
    except Exception:
        raise ValueError("JSON 파일이 아니거나 내용이 깨져 있어요.")
    if not isinstance(d, dict) or not isinstance(d.get("farm"), dict) or not isinstance(d["farm"].get("crops"), list):
        raise ValueError("쌀먹 기록 파일이 아니에요.")
    try:
        total = int(d.get("total", 0))
        if total < 0:
            raise ValueError
        farm = clean_farm(d["farm"])
    except Exception:
        raise ValueError("기록 안의 값이 올바르지 않아요.")
    settings = d.get("settings", {})
    if not isinstance(settings, dict):
        settings = {}
    farm["exp"] = max(farm["exp"], total)
    return total, {k: v for k, v in settings.items() if k not in KEEP_ON_IMPORT}, farm


def read_import(path):
    """파일을 읽어 parse_import 결과를 돌려줍니다. 문제가 있으면 ValueError(안내 글)."""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except Exception:
        raise ValueError("파일을 읽지 못했어요.")
    return parse_import(text)


def merge_settings(current, imported):
    """불러온 설정에 지금의 창 설정(위치, 항상 위, 미니, 모니터)을 합칩니다."""
    out = dict(imported)
    for k in KEEP_ON_IMPORT:
        if k in current:
            out[k] = current[k]
    return out
