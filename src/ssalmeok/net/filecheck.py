"""쌀먹 - 받아 둔 서버 파일(펫 그림, 콘텐츠 그림·글꼴)이 받은 그대로인지 확인합니다 (화면과 무관, 표준 라이브러리만).
저장 폴더의 캐시 파일을 다른 그림으로 바꿔치기해도(예: 가진 펫 GIF 자리에 귀한 펫 GIF) 그 파일을 쓰지 않고 다시 받게 합니다.

- 기대하는 지문: 서버가 준 지문(펫 motions 의 "sha", 콘텐츠 files 의 "sha", sha256 의 앞부분)이 있으면 그것,
  없으면(예전 서버 행) 처음 확인할 때 파일 내용의 sha256 을 적어 두고 그 뒤로는 그것과 비교합니다.
- 싸게: 확인한 파일마다 (크기, 고친 시각 ns, 파일 번호) 를 캐시 목록(index.json 의 "checked")에 적어 두고,
  이 셋이 그대로인 파일은 다시 읽지 않습니다. 바뀐 파일(또는 아직 적어 둔 것이 없는 파일)만 내용을 읽어 지문을 셉니다.
  한 번 맞다고 본 파일은 이 프로그램이 켜 있는 동안 메모리(_memo)에도 남겨, 캐시 객체가 여러 개여도 다시 읽지 않습니다.
- 켤 때마다 한 번(deep): 확인 스레드의 첫 확인(verify)은 적어 둔 기록과 메모리 기록을 믿지 않고 모든 파일을 읽어 셉니다
  (index.json 의 기록을 손으로 고치거나 os.utime 으로 시각을 맞춰도 그 실행 안에 찾게). 그 뒤로는 기록으로 건너뜁니다.
- 읽기 전용 파일: 지우기·바꿔 넣기가 막히면 쓰기 권한을 켜고 한 번 더 합니다 (remove, replace).
- 결과: OK(맞음) / MISSING(파일 없음: 예전처럼 다음 서버 확인 때 다시 받음) / BAD(내용이 다르거나 못 읽음).
  BAD 파일은 쓰지 않고, 고치기(fix=True, 서버 확인 스레드에서만)일 때는 지워서 평소 받기 길이 다시 받게 합니다.
- 경로는 캐시 목록의 서버 경로(<id>/<파일> 등)이고, 그 모양 검사(캐시 폴더 밖을 가리키지 않게)는 부르는 쪽이 합니다."""
import hashlib
import os
import stat
import threading

OK, MISSING, BAD = "ok", "missing", "bad"
CHUNK = 1 << 20

hashes = 0                      # 파일 내용을 읽어 지문을 센 수 (확인용: 바뀌지 않은 파일은 다시 세지 않아야 함)
_memo = {}                      # 절대 경로(normcase) -> 맞다고 본 기록 {"st", "sha"} (이번 실행 동안만)
_memo_lock = threading.Lock()
_deep_done = set()              # 이번 실행에서 모든 파일을 한 번 읽어 확인한 캐시 폴더 (normcase)


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def stat_of(path):
    """[크기, 고친 시각 ns, 파일 번호]. 파일이 없으면 None, 다른 이유로 못 보면 OSError"""
    try:
        st = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    return [st.st_size, st.st_mtime_ns, st.st_ino]


def file_sha256(path):
    """파일 내용의 sha256 (16진수). 못 읽으면 None"""
    global hashes
    hashes += 1
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                block = f.read(CHUNK)
                if not block:
                    break
                h.update(block)
    except OSError:
        return None
    return h.hexdigest()


def record(path, data):
    """방금 쓴 파일의 확인 기록 {"st", "sha"} (내용 data 로 지문, 다시 읽지 않음). 메모리에도 남깁니다. 못 보면 None"""
    try:
        st = stat_of(path)
    except OSError:
        return None
    if st is None:
        return None
    rec = {"st": st, "sha": hashlib.sha256(bytes(data)).hexdigest()}
    with _memo_lock:
        _memo[_key(path)] = rec
    return rec


def forget():
    """메모리 기록과 '이번 실행에서 모두 확인함' 표시를 비웁니다 (테스트: 다시 켠 것처럼)"""
    with _memo_lock:
        _memo.clear()
        _deep_done.clear()


def deep_pending(root):
    """이번 실행에서 아직 root 의 모든 파일을 읽어 확인하지 않았는지"""
    with _memo_lock:
        return _key(root) not in _deep_done


def deep_done(root):
    with _memo_lock:
        _deep_done.add(_key(root))


def _writable(path):
    try:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    except OSError:
        pass


def remove(path):
    """파일을 지웁니다 (읽기 전용이면 쓰기 권한을 켜고 한 번 더). 지웠거나 없으면 True"""
    for again in (False, True):
        try:
            os.remove(path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            if again:
                return False
            _writable(path)
    return False


def replace(src, dest):
    """os.replace (dest 가 읽기 전용이라 막히면 쓰기 권한을 켜고 한 번 더). 안 되면 OSError"""
    try:
        os.replace(src, dest)
    except PermissionError:
        _writable(dest)
        os.replace(src, dest)


def _agrees(rec, want, saved):
    """기록 rec 가 기대 지문(want: 서버 지문 앞부분, saved: 적어 둔 기록)과 맞는지"""
    sha = rec.get("sha") if isinstance(rec, dict) else None
    if not isinstance(sha, str):
        return False
    if want:
        return sha.startswith(want)
    if isinstance(saved, dict) and isinstance(saved.get("sha"), str):
        return sha == saved["sha"]
    return True


def check(path, saved=None, want=None, deep=False):
    """파일 하나 확인. (OK / MISSING / BAD, 맞으면 새 기록 {"st", "sha"} 아니면 None).
    saved: 캐시 목록에 적어 둔 기록, want: 서버 지문 (sha256 앞부분, 없으면 None),
    deep: 크기·시각 기록으로 건너뛰지 않고 늘 읽어 셈 (켤 때마다 한 번)"""
    try:
        st = stat_of(path)
    except OSError:
        return BAD, None
    if st is None:
        return MISSING, None
    key = _key(path)
    with _memo_lock:
        mem = _memo.get(key)
    for rec in (() if deep else (saved, mem)):  # 크기·시각·번호가 그대로면 다시 읽지 않음
        if isinstance(rec, dict) and rec.get("st") == st and _agrees(rec, want, saved):
            if rec is not mem:
                with _memo_lock:
                    _memo[key] = {"st": st, "sha": rec["sha"]}
            return OK, {"st": st, "sha": rec["sha"]}
    digest = file_sha256(path)
    if digest is None:
        return BAD, None
    rec = {"st": st, "sha": digest}
    if not _agrees(rec, want, saved):
        with _memo_lock:
            _memo.pop(key, None)
        return BAD, None
    with _memo_lock:
        _memo[key] = rec
    return OK, rec


def check_files(root, wants, records, fix=False, deep=False):
    """여러 파일 확인. wants: {서버 경로: 서버 지문 또는 None}, records: 캐시 목록의 "checked" dict.
    맞지 않는(BAD) 서버 경로 집합과 records 를 고쳤는지를 돌려줍니다.
    fix: BAD 파일을 지우고(못 지워도 기록은 남겨 다음에도 BAD), 맞은 파일의 기록을 적고, 쓰지 않는 기록을 뺍니다.
    fix 가 아니면 records 와 파일을 건드리지 않습니다 (화면 스레드에서 읽기만 할 때).
    deep: 기록을 믿지 않고 모든 파일을 읽어 셈 (확인 스레드의 켤 때마다 첫 확인)."""
    bad, changed = set(), False
    if not isinstance(records, dict):
        records = {}
    for path, want in wants.items():
        full = os.path.join(root, *path.split("/"))
        saved = records.get(path)
        state, rec = check(full, saved, want, deep)
        if state == BAD:
            bad.add(path)
            if fix:
                remove(full)
        elif state == OK and fix and saved != rec:
            records[path] = rec
            changed = True
    if fix:
        for path in [p for p in records if p not in wants]:
            del records[path]
            changed = True
    return bad, changed
