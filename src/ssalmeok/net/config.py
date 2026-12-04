"""쌀먹 - 온라인 서버(Supabase) 설정. 주소와 공개용 키(publishable key)는 누구에게 보여도 되는 값이라 코드에 둡니다.
모든 권한은 서버의 RLS(행 단위 보안)가 막습니다. 비밀 키(secret / service role)는 앱과 저장소 어디에도 두지 않습니다.
개발할 때는 환경 변수 SSALMEOK_SUPABASE_URL / SSALMEOK_SUPABASE_KEY 로 다른 프로젝트를 볼 수 있습니다."""
import os

SUPABASE_URL = "https://qepvhfqbvqljtemtwfpv.supabase.co"
SUPABASE_KEY = "sb_publishable_Ws_7RLf16nyJl6QXxaEKPw_ChTdfCmD"     # 공개용 키 (JWT 가 아님, apikey 헤더로만 보냄)
URL_ENV = "SSALMEOK_SUPABASE_URL"
KEY_ENV = "SSALMEOK_SUPABASE_KEY"

PROVIDERS = ("google", "kakao", "discord")             # 켜 둔 로그인 제공자 (화면은 이 순서로 버튼을 보여 줌)
PROVIDER_NAMES = {"google": "Google", "kakao": "카카오", "discord": "디스코드"}
CALLBACK_PORTS = (53682, 53683, 53684)      # 로그인 뒤 브라우저가 돌아올 로컬 포트 후보. Supabase Redirect URLs 에 모두 넣어 둠
CALLBACK_PATH = "/callback"
CALLBACK_HOST = "localhost"                 # redirect_to 에 쓰는 이름 (서버는 127.0.0.1 에만 엶)


def url():
    """서버 주소 (끝의 / 없이). 환경 변수가 있으면 그 값"""
    return (os.environ.get(URL_ENV) or SUPABASE_URL).rstrip("/")


def key():
    """공개용 키. 환경 변수가 있으면 그 값"""
    return os.environ.get(KEY_ENV) or SUPABASE_KEY


def enabled():
    """온라인 기능을 쓸 수 있게 설정돼 있는지 (주소와 키가 둘 다 있음)"""
    return bool(url() and key())


def redirect_url(port):
    """로그인 뒤 돌아올 주소 (Supabase Auth 설정의 Redirect URLs 에 있어야 함)"""
    return f"http://{CALLBACK_HOST}:{port}{CALLBACK_PATH}"
