"""쌀먹 - 펫 그림 파일 도우미 (Qt 없음). 디버그 창의 펫 탭과 콘텐츠 관리 창의 펫 탭(ui/windows/pets/), 서버 펫 캐시(net/pets.py),
펫 올리기 스크립트(scripts/push_pets.py)가 같이 씁니다. devtools 는 exe 에서 빠지므로 배포 앱이 쓰는 것은 여기에 둡니다.
- GIF 헤더 읽기(가로·세로, 프레임 수), PNG 헤더 읽기(시트 그림), 내용 지문(sha256)
- zip 풀기, 파일 이름으로 모션 짐작, 대기열과 모션 칸 배치(Board)
- id·가중치 검사, 저장할 파일 이름, 펫 폴더의 그림 파일 찾기
- 펫을 저장할 곳(PetStore): 디버그 창은 resources/animals(devtools.pets.LocalPetStore), 배포 앱은 서버(net.pet_store.ServerPetStore)
모든 함수는 화면에 그대로 보여 줄 수 있는 글로 PetError 를 냅니다."""
import hashlib
import os
import re
import shutil
import struct
import zipfile

from ssalmeok.core.animals import PET_SIZES

MOTIONS = ("walk", "idle", "rest")                      # 저장 순서이자 모션 칸 순서
MOTION_NAMES = {"walk": "걷기", "idle": "멈춤", "rest": "쉬기"}
ID_RE = re.compile(r"^[a-z0-9_]+$")
MAX_GIF_BYTES = 20 * 1024 * 1024                        # zip 안에서 이보다 큰 파일은 꺼내지 않음

# 파일 이름에 이 낱말이 있으면 그 모션 칸에 먼저 넣어 둡니다. 영어 낱말은 앞에 다른 영문자가 붙지 않았을 때만
# (forest 의 rest 같은 것은 안 침). 뒤에는 붙어도 됨 (walking, sitting).
MOTION_WORDS = {
    "walk": ("walk", "run", "move", "걷", "걸음", "이동", "달리", "뛰"),
    "idle": ("idle", "stand", "wait", "멈", "대기", "서있", "서 있"),
    "rest": ("rest", "sleep", "sit", "nap", "lie", "쉬", "잠", "앉", "눕", "누워"),
}


class PetError(Exception):
    """화면에 그대로 보여 줄 수 있는 실패 이유"""


# ---------- GIF 헤더 ----------
def gif_info_bytes(data):
    """GIF 내용에서 {"width", "height", "frames"} 를 읽습니다. 크기는 헤더(논리 화면)의 가로·세로이고,
    프레임 수는 이미지 묶음(0x2C) 수입니다. 확장 묶음(0x21)과 그림 데이터는 하위 블록 길이를 따라 건너뜁니다.
    끝이 잘린 파일은 온전히 읽은 프레임까지만 셉니다 (하나도 없으면 PetError)."""
    if len(data) < 13 or data[:6] not in (b"GIF87a", b"GIF89a"):
        raise PetError("GIF 파일이 아니에요")
    width, height = struct.unpack_from("<HH", data, 6)
    if width <= 0 or height <= 0:
        raise PetError("GIF 크기가 0이에요")
    n = len(data)
    pos = 13
    flags = data[10]
    if flags & 0x80:                                    # 전역 색 표
        pos += 3 * (2 << (flags & 7))

    def skip_blocks(p):
        """하위 블록들(길이 1바이트 + 내용)을 길이 0 블록까지 건너뜁니다. 잘렸으면 None."""
        while p < n:
            size = data[p]
            p += 1
            if size == 0:
                return p
            p += size
        return None

    frames = 0
    while pos < n:
        kind = data[pos]
        pos += 1
        if kind == 0x3B:                                # 끝
            break
        if kind == 0x21:                                # 확장 (그래픽 제어, 주석, NETSCAPE 반복 등)
            pos = skip_blocks(pos + 1)                  # 종류 1바이트 다음부터 하위 블록
        elif kind == 0x2C:                              # 이미지 묶음 = 프레임 하나
            if pos + 9 > n:
                break
            local = data[pos + 8]
            pos += 9
            if local & 0x80:                            # 지역 색 표
                pos += 3 * (2 << (local & 7))
            pos = skip_blocks(pos + 1)                  # LZW 최소 코드 크기 1바이트 다음부터 그림 데이터
            if pos is not None:
                frames += 1
        else:
            break                                       # 모르는 묶음: 여기까지만 읽음
        if pos is None:
            break
    if frames == 0:
        raise PetError("GIF 안에 그림이 없거나 파일이 깨졌어요")
    return {"width": width, "height": height, "frames": frames}


def gif_info(path):
    """GIF 파일의 {"width", "height", "frames"}. 읽지 못하면 PetError."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise PetError(f"파일을 읽지 못했어요 ({e.strerror or e.__class__.__name__})") from e
    return gif_info_bytes(data)


# ---------- zip ----------
def _member_name(info):
    """zip 안의 이름. UTF-8 표시가 없는 이름은 윈도우 압축(cp949)일 수 있어 한글을 되살려 봅니다."""
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        return name.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def _unique_path(folder, name):
    stem, ext = os.path.splitext(name)
    path = os.path.join(folder, name)
    i = 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem}_{i}{ext}")
        i += 1
    return path


def extract_zip(zip_path, dest):
    """zip 안의 GIF를 모두 dest 폴더에 꺼냅니다 (하위 폴더 안의 것도). __MACOSX, ._ 로 시작하는 파일, GIF가 아닌 파일은
    건너뜁니다. 꺼낸 파일은 dest 바로 아래에 이름이 겹치지 않게 둡니다 (zip 안의 경로로 밖에 쓰지 않음).
    [{"path": 꺼낸 파일, "name": zip 안의 경로}] (zip 안 순서). zip이 아니면 PetError."""
    out = []
    try:
        with zipfile.ZipFile(zip_path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                parts = [p for p in re.split(r"[\\/]+", _member_name(info)) if p not in ("", ".", "..")]
                if not parts or "__MACOSX" in parts or parts[-1].startswith("._"):
                    continue
                if not parts[-1].lower().endswith(".gif") or info.file_size > MAX_GIF_BYTES:
                    continue
                os.makedirs(dest, exist_ok=True)
                path = _unique_path(dest, parts[-1])
                with zf.open(info) as src, open(path, "wb") as f:
                    shutil.copyfileobj(src, f)
                out.append({"path": path, "name": "/".join(parts)})
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError) as e:
        raise PetError(f"zip 을 풀지 못했어요 ({e.__class__.__name__})") from e
    except OSError as e:
        raise PetError(f"zip 을 풀지 못했어요 ({e.strerror or e.__class__.__name__})") from e
    return out


# ---------- 모션 짐작 ----------
def _hits(text):
    low = text.lower()
    found = []
    for motion, words in MOTION_WORDS.items():
        for w in words:
            pat = (r"(?<![a-z])" + re.escape(w)) if w.isascii() else re.escape(w)
            if re.search(pat, low):
                found.append(motion)
                break
    return found


def guess_motion(name):
    """파일 이름(또는 zip 안 경로)으로 모션을 짐작합니다. 'walk' / 'idle' / 'rest', 모르겠거나 여럿이면 None.
    파일 이름에서 먼저 찾고, 없으면 폴더 이름까지 봅니다."""
    base = os.path.splitext(re.split(r"[\\/]", name)[-1])[0]
    for text in (base, os.path.splitext(name)[0]):
        found = _hits(text)
        if len(found) == 1:
            return found[0]
        if found:
            return None
    return None


class Board:
    """편집기의 대기열과 모션 칸 세 개. 항목은 키(아무 값)로만 다룹니다.
    queue: 대기열 키 목록 / slots: {모션: 키 또는 None}"""

    def __init__(self):
        self.queue = []
        self.slots = dict.fromkeys(MOTIONS)

    def add(self, key, name):
        """새 항목. 이름으로 짐작한 모션 칸이 비어 있으면 그 칸에, 아니면 대기열에 넣습니다. 들어간 곳을 돌려줌."""
        motion = guess_motion(name)
        if motion is not None and self.slots[motion] is None:
            self.slots[motion] = key
            return motion
        self.queue.append(key)
        return "queue"

    def where(self, key):
        """'queue', 모션 이름, 또는 None(없음)"""
        if key in self.queue:
            return "queue"
        for m, k in self.slots.items():
            if k == key:
                return m
        return None

    def _take(self, key):
        src = self.where(key)
        if src == "queue":
            self.queue.remove(key)
        elif src is not None:
            self.slots[src] = None
        return src

    def move(self, key, dest):
        """항목을 'queue' 나 모션 칸으로 옮깁니다. 칸에 이미 있던 것은 옮긴 항목이 있던 칸으로 바꾸고
        (대기열에서 왔으면 대기열 끝으로). 옮겼으면 True."""
        src = self.where(key)
        if src is None or src == dest or (dest != "queue" and dest not in self.slots):
            return False
        self._take(key)
        if dest == "queue":
            self.queue.append(key)
            return True
        occupant = self.slots[dest]
        self.slots[dest] = key
        if occupant is not None:
            if src == "queue":
                self.queue.append(occupant)
            else:
                self.slots[src] = occupant
        return True

    def remove(self, key):
        self._take(key)

    def placed(self):
        """{모션: 키} (칸에 들어 있는 것만)"""
        return {m: k for m, k in self.slots.items() if k is not None}


# ---------- id / 가중치 / 파일 이름 ----------
def check_id(aid, taken):
    """id 검사. 괜찮으면 빈 글자, 아니면 이유. taken: 이미 쓰는 id 들 (수정 중인 펫 자신은 빼고 넘김)"""
    if not aid:
        return "코드값(id)을 적어 주세요"
    if not ID_RE.match(aid):
        return "코드값은 영문 소문자, 숫자, _ 만 쓸 수 있어요"
    if aid in taken:
        return f"'{aid}' 는 이미 있는 코드값이에요"
    return ""


def parse_weight(text):
    """가중치 글자를 숫자로. 비어 있으면 1. 0보다 큰 유한한 수가 아니면 PetError. 정수면 int (json 에 1.0 대신 1)"""
    text = str(text).strip()
    if not text:
        return 1
    try:
        x = float(text)
    except ValueError:
        raise PetError("가중치는 숫자로 적어 주세요 (예: 1, 0.5)") from None
    if not (x > 0 and x != float("inf")):
        raise PetError("가중치는 0보다 큰 수여야 해요")
    return int(x) if x.is_integer() else x


def parse_size(size):
    """출력 크기 확인 (이슈 #287): None 이면 None(기본·그대로), 64/96/128(정수나 '96' 같은 글자)이면 그 정수, 아니면 PetError"""
    if size is None:
        return None
    try:
        n = None if isinstance(size, bool) else int(str(size).strip())
    except ValueError:
        n = None
    if n not in PET_SIZES:
        raise PetError("출력 크기는 " + " / ".join(f"{s}px" for s in PET_SIZES) + " 중에서 골라 주세요")
    return n


def target_name(aid, motion, width):
    """저장할 파일 이름: <id>_<모션>_<가로>px.gif"""
    return f"{aid}_{motion}_{int(width)}px.gif"


def motion_files(folder, aid, motion):
    """폴더 안의 그 모션 GIF들 (<id>_<모션>_<숫자>px.gif). 32px 이 먼저, 나머지는 이름 순."""
    if not os.path.isdir(folder):
        return []
    pat = re.compile(rf"^{re.escape(aid)}_{motion}_(\d+)px\.gif$", re.IGNORECASE)
    names = sorted(n for n in os.listdir(folder) if pat.match(n))
    names.sort(key=lambda n: pat.match(n).group(1) != "32")      # 게임(ui/main/animals.gif_path)과 같은 순서
    return [os.path.join(folder, n) for n in names]


def pet_files(root, aid):
    """펫 폴더의 그림 파일. {"walk": 경로 또는 None, "idle": ..., "rest": ..., "sheet": 경로 또는 None}
    시트(<id>_sheet.png)가 있으면 게임은 GIF보다 시트를 먼저 씁니다."""
    folder = os.path.join(root, aid)
    out = {m: (motion_files(folder, aid, m) or [None])[0] for m in MOTIONS}
    sheet = None
    for path in (os.path.join(folder, f"{aid}_sheet.png"), os.path.join(root, f"{aid}_sheet.png")):
        if os.path.isfile(path):
            sheet = path
            break
    out["sheet"] = sheet
    return out


def file_size_text(path):
    """'2.1KB' 처럼 (읽지 못하면 빈 글자)"""
    try:
        n = os.path.getsize(path)
    except OSError:
        return ""
    return f"{n}B" if n < 1024 else f"{n / 1024:.1f}KB" if n < 1024 * 1024 else f"{n / 1048576:.1f}MB"


# ---------- PNG (시트 그림) / 지문 ----------
PNG_SIG = b"\x89PNG\r\n\x1a\n"


def png_info_bytes(data):
    """PNG 내용의 {"width", "height"} (IHDR). PNG 가 아니면 PetError"""
    if len(data) < 24 or data[:8] != PNG_SIG or data[12:16] != b"IHDR":
        raise PetError("PNG 파일이 아니에요")
    width, height = struct.unpack_from(">II", data, 16)
    if width <= 0 or height <= 0:
        raise PetError("PNG 크기가 0이에요")
    return {"width": width, "height": height}


def sha_of(data, n=16):
    """내용 지문 (sha256 앞 n 글자). 서버에 같은 이름으로 다시 올려도 바뀐 것을 알아보게 펫 정보에 같이 적습니다."""
    return hashlib.sha256(bytes(data)).hexdigest()[:n]


# ---------- 저장 준비 ----------
def read_sources(sources):
    """{모션: 원본 경로} -> {모션: (내용, gif 정보)}. 쓰기 전에 모두 읽어 둡니다
    (원본이 바꿀 파일 자신이어도 지우기 전에 읽어 두어 안전하게)."""
    out = {}
    for m, path in sources.items():
        if path is None:
            continue
        if m not in MOTIONS:
            raise PetError(f"모르는 모션이에요: {m}")
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            raise PetError(f"{MOTION_NAMES[m]} 파일을 읽지 못했어요 ({e.strerror or e.__class__.__name__})") from e
        try:
            info = gif_info_bytes(data)
        except PetError as e:
            raise PetError(f"{MOTION_NAMES[m]}: {e}") from None
        out[m] = (data, info)
    return out


def clean_name(name):
    name = str(name or "").strip()
    if not name:
        raise PetError("이름을 적어 주세요")
    return name


def missing_motions(sources):
    """새 펫에 빠진 모션의 이름 목록 (세 모션 모두 있어야 함)"""
    return [MOTION_NAMES[m] for m in MOTIONS if sources.get(m) is None]


# ---------- 저장할 곳 ----------
class PetStore:
    """펫 관리 화면(ui/windows/pets/)이 쓰는 저장할 곳의 모양. 화면은 이 함수들만 부릅니다.
    - LocalPetStore(devtools/pets.py): resources/animals 와 animals.json 을 직접 고침 (디버그 창)
    - ServerPetStore(net/pet_store.py): 서버 pets 표와 저장소 pets 버킷 (배포 앱의 콘텐츠 관리 창 펫 탭)
    remote 가 True 면 화면은 함수를 스레드에서 부르고 결과를 기다립니다 (그동안 버튼을 막음).
    줄(row) 모양: {"id", "name", "weight", "hidden", "files": {"walk"/"idle"/"rest"/"sheet": 로컬 파일 경로 또는 None},
                  "note": 덧붙일 글(없으면 ""), "size": 출력 크기(64/96/128, 없으면 64)}
    add / update 의 size: 동물 줄·작업표시줄에서 걷는 출력 크기 (core.animals.PET_SIZES, None 이면 기본·그대로, 이슈 #287)
    실패는 모두 화면에 그대로 보여 줄 PetError 로 냅니다."""
    remote = False              # 네트워크를 쓰는지 (화면이 스레드에서 부름)
    can_rename = True           # 수정할 때 코드값(id)을 바꿀 수 있는지
    hide_only = False           # 지우지 않고 숨기기/다시 보이기만 하는지
    title = ""                  # 목록 위에 보일 저장할 곳 이름

    def where(self, aid):
        """저장할 곳 글 (편집기 아래 '저장할 곳:' 뒤)"""
        return f"{aid}/"

    def list(self):
        raise NotImplementedError

    def get(self, aid):
        raise NotImplementedError

    def add(self, aid, name, weight, sources, size=None):
        raise NotImplementedError

    def update(self, old_id, new_id, name, weight, sources, size=None):
        raise NotImplementedError

    def delete(self, aid):
        raise PetError("이 저장할 곳에서는 펫을 지울 수 없어요")

    def set_hidden(self, aid, hidden):
        raise PetError("이 저장할 곳에서는 펫을 숨길 수 없어요")
