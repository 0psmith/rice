"""쌀먹 - 서버 공지 (화면과 무관, 표준 라이브러리만). 계획: docs/plans/2026-12-05-서버-공지.md
- fetch(client): 지금 공지 {"text": 마크다운 글자, "updated_at": 글자} (RPC game_notice, 로그인 없이 됨). 모양이 이상하면 NoticeError.
- 받은 공지는 저장 폴더의 notice.json 에 둡니다 (load_cache / save_cache). 받은 적이 없으면 load_cache 가 None 이고,
  공지 창은 앱에 들어 있는 releases/공지.md 를 보여 줍니다. 서버 공지가 빈 글이면 "공지 없음"입니다 (기본 공지로 돌아가지 않음).
- 관리자가 바꾸는 것은 net/admin.py 의 Admin.set_notice (admin_set_notice).
서버 규칙: supabase/migrations/20261217000000_notice.sql."""
import json
import os
import time

from ssalmeok.net.client import OnlineError

CACHE_NAME = "notice.json"
NOTICE_MAX = 4000               # 공지 글자 수 한도 (서버와 같음)


class NoticeError(OnlineError):
    """서버 답의 모양이 공지가 아님 (프록시 페이지 등): 받아 둔 공지를 그대로 씁니다."""

    def __init__(self):
        super().__init__("서버 공지 답의 모양이 이상해요")


def clean_notice(d):
    """game_notice / admin_set_notice 답 -> {"text", "updated_at"}. 모양이 이상하면 NoticeError"""
    if isinstance(d, list) and len(d) == 1:
        d = d[0]
    if not isinstance(d, dict) or not isinstance(d.get("text"), str):
        raise NoticeError()
    at = d.get("updated_at")
    return {"text": d["text"][:NOTICE_MAX], "updated_at": at if isinstance(at, str) else ""}


def fetch(client):
    """지금 서버 공지 (로그인 없이). 서버 오류는 그대로 OnlineError"""
    return clean_notice(client.rpc("game_notice"))


# ---------- 캐시 (notice.json) ----------
def _path(save_dir):
    return os.path.join(save_dir, CACHE_NAME)


def load_cache(save_dir):
    """받아 둔 공지 {"text", "updated_at"}. 받은 적이 없거나 파일이 깨졌으면 None"""
    try:
        with open(_path(save_dir), "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    try:
        return clean_notice(d)
    except NoticeError:
        return None


def save_cache(save_dir, notice, now=None):
    """받은 공지를 notice.json 에 씁니다 (원자적으로). 썼으면 True"""
    d = dict(clean_notice(notice), fetched_at=time.time() if now is None else now)
    path = _path(save_dir)
    tmp = path + ".tmp"
    try:
        os.makedirs(save_dir, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
