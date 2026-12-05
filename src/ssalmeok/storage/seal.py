"""쌀먹 - 저장 파일 봉인 (Qt 없음). 저장 파일(data.json)과 내보낸 파일을 메모장 등으로 고친 것을 알아보는 표시입니다.

- 봉인 = HMAC-SHA256(키, {"total": 총 입력, "farm": 농장} 을 정해진 모양의 JSON 으로 쓴 것). 창 설정(settings)은 넣지 않습니다
  (컴퓨터마다 다르고 기록과 상관없음). 파일에는 "seal": {"v": 1, "mac": "<16진수>"} 로 남깁니다.
- 키는 빌드할 때 GitHub secret SAVE_SEAL_KEY 로 만든 ssalmeok/storage/_seal_key.py 의 KEY 입니다 (scripts/write_seal_key.py,
  저장소에는 올리지 않음). 키가 없는 실행(소스 실행, 이 컴퓨터에서 만든 exe)은 "seal": {"v": 1, "by": "source"} 를 쓰고,
  읽을 때 확인도 하지 않습니다 (모두 받아들이고 아무 표시도 하지 않음).
- 키를 바꾸면 모든 사람의 저장 파일이 'edited' 로 표시됩니다. 키는 바꾸지 않습니다.
- 진짜 막는 곳은 서버입니다 (supabase/migrations/20261210000000_tamper_guard.sql). 키가 exe 안에 있으므로 솜씨 있는 사람은
  꺼낼 수 있습니다. 이 봉인은 쉬운 고치기(메모장)를 막는 정도입니다.

확인 결과 (check): OK 맞음 / EDITED 봉인이 맞지 않거나 모양이 이상함 / DEBUG 키 없는 실행이 쓴 파일 / MISSING 봉인 없음 /
None 키가 없어 확인하지 않음. 농장에 남길 표시는 load_mark(저장 파일) / import_mark(불러오기)가 정합니다.
쓰는 쪽(storage/save.py, 주인 결정 2026-12-05): 'edited' 저장 파일은 쓰지 않고 마지막 정상 기록으로 되돌리며(정상 기록이 없을 때만
표시하고 씀), 불러오기는 EDITED / MISSING 파일을 받지 않습니다."""
import hashlib
import hmac
import json

SEAL_VERSION = 1

try:                                        # 빌드할 때만 생기는 파일 (PyInstaller 는 이 import 문을 보고 함께 묶음)
    from ssalmeok.storage._seal_key import KEY
except ImportError:
    KEY = None

OK, EDITED, DEBUG, MISSING = "ok", "edited", "debug", "missing"


def _key():
    """쓸 키 (bytes) 또는 None. 테스트는 이 모듈의 KEY 를 바꿔 넣습니다."""
    return KEY if isinstance(KEY, (bytes, bytearray)) and len(KEY) > 0 else None


def has_key():
    return _key() is not None


def canonical(total, farm):
    """봉인할 글: 키 순서·띄어쓰기를 정해 둔 JSON (UTF-8 바이트)"""
    return json.dumps({"total": total, "farm": farm}, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _mac(key, total, farm):
    return hmac.new(key, canonical(total, farm), hashlib.sha256).hexdigest()


def make(total, farm):
    """파일에 넣을 봉인 dict. 키가 없으면 {"v": 1, "by": "source"}"""
    key = _key()
    if key is None:
        return {"v": SEAL_VERSION, "by": "source"}
    return {"v": SEAL_VERSION, "mac": _mac(key, total, farm)}


def check(record):
    """읽은 파일 내용(dict)의 봉인 확인. 위 docstring 의 결과 중 하나 (키가 없으면 None)."""
    key = _key()
    if key is None:
        return None
    if not isinstance(record, dict) or "seal" not in record:
        return MISSING
    seal = record["seal"]
    if not isinstance(seal, dict) or seal.get("v") != SEAL_VERSION:
        return EDITED
    mac = seal.get("mac")
    if mac is None and seal.get("by") == "source":
        return DEBUG
    if not isinstance(mac, str):
        return EDITED
    try:
        want = _mac(key, record.get("total"), record.get("farm"))
    except (TypeError, ValueError):
        return EDITED
    return OK if hmac.compare_digest(want.encode("ascii"), mac.encode("utf-8")) else EDITED


def load_mark(record, marker):
    """저장 파일을 읽을 때 농장에 남길 표시 ("edited" / "debug" / None).
    marker: 이 컴퓨터가 이미 봉인한 저장 파일을 쓴 적이 있음 (저장 폴더의 .seal 파일).
    봉인이 없을 때 marker 가 없으면 예전 버전에서 올린 뒤 처음 켠 것이라 받아들이고, 있으면 'edited'."""
    got = check(record)
    if got == EDITED:
        return "edited"
    if got == DEBUG:
        return "debug"
    if got == MISSING and marker:
        return "edited"
    return None


def import_mark(record):
    """불러오기(가져오기)할 파일에 남길 표시. 봉인이 없으면 예전 버전에서 내보낸 것인지 고친 것인지 알 수 없어 'edited'."""
    got = check(record)
    if got in (EDITED, MISSING):
        return "edited"
    if got == DEBUG:
        return "debug"
    return None
