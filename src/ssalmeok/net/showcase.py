"""쌀먹 - 마이페이지 대표 작물·대표 동물 (화면과 무관, 이슈 #156). 서버: supabase/migrations/20261230000000_showcase.sql.
대표 선택은 서버에만 둡니다 (농장 기록에 칸을 더하지 않음). 로그인해야 읽고 쓸 수 있습니다.
- Showcase.mine(): 내가 저장한 대표 {"crop": 작물 이름 또는 None, "animals": [동물 id, ...]}.
  이 기능이 없는 예전 서버(404 / PGRST202)면 None (화면은 대표 고르기만 끄고 통계는 그대로).
- Showcase.save(crop, animals): 저장 (모양은 여기서 먼저 확인, 가진 것인지는 서버가 내 서버 기록으로 확인).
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
    """서버 답 {"crop", "animals"(, "crop_level")} -> {"crop": str|None, "crop_level": int|None, "animals": [id, ...]} (순수 함수).
    이상한 칸은 빼고(동물은 id 모양만, 같은 것 한 번, 앞 5마리), dict 가 아니면 None (대표를 정하지 않음)"""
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
    return {"crop": crop, "crop_level": level if crop else None, "animals": animals[:ANIMALS_MAX]}


def check_pick(crop, animals):
    """보낼 대표의 모양 문제 (없으면 None): 서버 showcase_invalid 와 같은 규칙"""
    if crop is not None and not crop_ok(crop):
        return "작물 이름이 올바르지 않아요."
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
        """내가 저장한 대표 {"crop", "crop_level"(늘 None), "animals"}. 예전 서버면 None"""
        self._need_login()
        try:
            data = self.client.rpc("my_showcase")
        except Exception as e:
            if missing_function(e):
                return None
            raise
        return clean_showcase(data) or {"crop": None, "crop_level": None, "animals": []}

    def save(self, crop, animals):
        """대표 저장 -> 서버가 저장한 값 (clean_showcase 모양). 모양이 틀리면 OnlineError (보내지 않음, 글은 한국어)"""
        crop = crop or None
        animals = list(animals or [])
        problem = check_pick(crop, animals)
        if problem:
            raise OnlineError(problem)
        self._need_login()
        data = self.client.rpc("set_showcase", {"p_crop": crop, "p_animals": animals})
        return clean_showcase(data) or {"crop": None, "crop_level": None, "animals": []}
