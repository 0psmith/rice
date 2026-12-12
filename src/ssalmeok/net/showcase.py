"""쌀먹 - 마이페이지 대표 작물·대표 동물·테두리 (화면과 무관, 이슈 #156·#222). 서버: supabase/migrations/20261230000000_showcase.sql,
테두리는 20270101000030_frame.sql. 대표 선택은 서버에만 둡니다 (농장 기록에 칸을 더하지 않음). 로그인해야 읽고 쓸 수 있습니다.
- Showcase.mine(): 내가 저장한 대표 {"crop": 작물 이름 또는 None, "animals": [동물 id, ...], "frame": 테두리 id 또는 None,
  "frames_ok": 서버가 테두리를 아는지}. 이 기능이 없는 예전 서버(404 / PGRST202)면 None (화면은 대표 고르기만 끄고 통계는 그대로).
  테두리 전 서버(my_showcase 답에 frame 칸이 없음)면 frames_ok 가 거짓이고, 화면은 테두리 고르기만 끕니다.
- Showcase.save(crop, animals, frame, frames_ok): 저장 (모양은 여기서 먼저 확인, 가진 것인지는 서버가 내 서버 기록으로 확인).
  frames_ok 일 때만 p_frame 을 보냅니다 (테두리 없음은 '': 서버는 p_frame 이 없으면(예전 앱) 저장된 테두리를 그대로 둠).
  서버 오류는 client.ApiError 그대로 (showcase_invalid / showcase_not_owned 는 client.MESSAGES 의 한국어).
- 다른 사람 농장 보기(friend_farm)의 'showcase' 칸은 clean_showcase 로 읽습니다 (view/mypage.py 의 other_farm)."""
from ssalmeok.core.content import ID_RE
from ssalmeok.net.client import AuthError, OnlineError
from ssalmeok.net.policy import missing_function

ANIMALS_MAX = 5             # 대표 동물 수 상한 (서버 showcase_animals_count 와 같음)
CROP_NAME_MAX = 40          # 대표 작물 이름 길이 상한 (서버 showcase_crop_shape 와 같음, 농장 작물 이름 UNKNOWN_CROP_NAME 과 같음)


def crop_ok(name):
    """대표 작물 이름 모양 (1~40자, 공백만은 안 됨)"""
    return isinstance(name, str) and 0 < len(name) <= CROP_NAME_MAX and bool(name.strip())


def clean_showcase(data):
    """서버 답 {"crop", "animals"(, "crop_level", "frame")} -> {"crop": str|None, "crop_level": int|None, "animals": [id, ...],
    "frame": id|None} (순수 함수). 이상한 칸은 빼고(동물은 id 모양만, 같은 것 한 번, 앞 5마리, 테두리는 id 모양만),
    dict 가 아니면 None (대표를 정하지 않음)"""
    if isinstance(data, list):
        data = data[0] if data else None
    if not isinstance(data, dict):
        return None
    crop = data.get("crop") if crop_ok(data.get("crop")) else None
    level = data.get("crop_level")
    level = level if isinstance(level, int) and not isinstance(level, bool) and level >= 1 else None
    animals = []
    for a in data.get("animals") or []:
        if isinstance(a, str) and ID_RE.match(a) and a not in animals:
            animals.append(a)
    frame = data.get("frame")
    frame = frame if isinstance(frame, str) and ID_RE.match(frame) else None
    return {"crop": crop, "crop_level": level if crop else None, "animals": animals[:ANIMALS_MAX], "frame": frame}


def check_pick(crop, animals, frame=None):
    """보낼 대표의 모양 문제 (없으면 None): 서버 showcase_invalid 와 같은 규칙"""
    if crop is not None and not crop_ok(crop):
        return "작물 이름이 올바르지 않아요."
    if frame is not None and not (isinstance(frame, str) and ID_RE.match(frame)):
        return "테두리 id 가 올바르지 않아요."
    animals = list(animals or [])
    if len(animals) > ANIMALS_MAX:
        return f"대표 동물은 {ANIMALS_MAX}마리까지 고를 수 있어요."
    if len(set(animals)) != len(animals) or any(not isinstance(a, str) or not ID_RE.match(a) for a in animals):
        return "동물 id 가 올바르지 않아요."
    return None


class Showcase:
    """auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth)"""

    def __init__(self, client, auth):
        self.client = client
        self.auth = auth

    def _need_login(self):
        if not self.auth.user_id or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")

    def mine(self):
        """내가 저장한 대표 {"crop", "crop_level"(늘 None), "animals", "frame", "frames_ok"}. 예전 서버면 None"""
        self._need_login()
        try:
            data = self.client.rpc("my_showcase")
        except Exception as e:
            if missing_function(e):
                return None
            raise
        out = clean_showcase(data) or empty()
        out["frames_ok"] = isinstance(data, dict) and "frame" in data
        return out

    def save(self, crop, animals, frame=None, frames_ok=False):
        """대표 저장 -> 서버가 저장한 값 (clean_showcase 모양). 모양이 틀리면 OnlineError (보내지 않음, 글은 한국어).
        frames_ok(서버가 테두리를 앎)일 때만 테두리를 보냄 (없으면 '' 로 지움)"""
        crop = crop or None
        frame = frame or None
        animals = list(animals or [])
        problem = check_pick(crop, animals, frame)
        if problem:
            raise OnlineError(problem)
        self._need_login()
        args = {"p_crop": crop, "p_animals": animals}
        if frames_ok:
            args["p_frame"] = frame or ""
        data = self.client.rpc("set_showcase", args)
        return clean_showcase(data) or empty()


def empty():
    """대표를 정하지 않은 사람의 값 (clean_showcase 모양)"""
    return {"crop": None, "crop_level": None, "animals": [], "frame": None}
