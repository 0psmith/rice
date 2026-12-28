"""온라인 화면 테스트용 가짜 Supabase (계정·기록·친구를 기억하는 서버). net_fake.FakeSupabase 위에 길을 정해 둡니다.
토큰은 'acc-<사용자>' / 'ref-<사용자>', 로그인 코드는 'code-<사용자>' 모양입니다. 진짜 네트워크와 진짜 저장 폴더는 쓰지 않습니다.

길 더하기 (하위 클래스, 예: tests/admin_fake.py): FakeSupabase.on(방법, 경로, 답) 은 (방법, 경로)마다 하나라서
__init__ 에서 super().__init__() 뒤에 self.srv.on("POST", "/rest/v1/rpc/<함수>", self._내함수) 로 더하거나 덮어씁니다.
답 함수는 req 를 받아 (상태, 몸) 을 돌려줍니다 (req.json(), req.query, self.uid_of(req) 로 보낸 사람).
배율·시즌 상태: self.rates (dict, game_rates 가 그대로 답함), self.seasons ([{id, name, started_at}], 마지막이 지금 시즌),
start_season(이름) 이 번호만 올리고(예전 admin_start_season: 기록은 그대로, 지난 번호 행을 흉내), full_reset() 이 관리자 전체 초기화
(admin_full_reset: saves 행도 새 농장으로)를 흉내 냅니다. 기록 올리기(saves)는
서버 트리거처럼 로그인한 사람이 지금 시즌보다 작은 season 으로 쓰면 'season_changed'(details=지금 번호), 크면 'season_invalid'.
서버 콘텐츠 (supabase/migrations/20261212000000_content.sql 흉내): self.content {(kind, id): 행}, self.content_objects
{버킷 경로: bytes}. 누구나 읽고, 쓰기(행 insert/PATCH, 버킷 올리기)는 역할이 admin/owner 인 사용자만 (아니면 RLS 처럼 막음).
쓰기 검사 트리거(경로·칸, 기본 스킨·글꼴 지키기, 작물 이름 못 바꿈·겹침, rev 올림)도 흉내 냅니다.
put_content(...) 가 행과 파일을 바로 넣고, content_fail = (상태, 본문) 이면 content 표 읽기를 그 답으로 돌려줍니다.
서버 펫 (콘텐츠 관리 창의 펫 탭, net/pet_store.py): self.pet_rows {id: 행}, self.pet_objects {버킷 경로: bytes}. 누구나 읽고,
쓰기(행 insert/PATCH, 버킷 pets 올리기)는 역할이 admin/owner 인 사용자만 (예전 'pet_admin' 은 막힘, 서버와 같음).
정책 예약 적용 (supabase/migrations/20261214000000_policy.sql 흉내): self.policy_version (정책 번호), self.rate_schedule
([{"rates", "at"}], 배율 예약), 서버 시각은 server_time() = time.time() + self.time_shift (테스트가 시계를 앞으로 돌림).
policy_head / game_policy / policy_seen(로그인만, self.seen) 과 content 의 effective_at·prev 규칙(만들기·고치기 2분 뒤, 90초~30일
검사, prev 는 적용 중인 모습), 펫·콘텐츠·시즌·배율 예약을 바꾸면 번호가 오름. drop_policy() 는 정책 함수를 없앰 (예전 서버).
오락실 (supabase/migrations/20261216000000_arcade.sql, 20261218000000_arcade_podium.sql, 20261219000000_arcade_whack.sql,
20270101000080_arcade_night_farm.sql, 20270101000092_arcade_day_field.sql, 20270101000094_arcade_garden.sql 흉내):
arcade_config / arcade_start / arcade_finish / arcade_board / arcade_inbox / arcade_mailbox / arcade_claim 을 서버와 같은 숫자·규칙으로
흉내 냅니다 (admin_arcade_* 는 tests/admin_fake.py). 상태: self.arcade (설정 dict),
arcade_runs {id: 판}, arcade_daily (판 보석을 없앤 뒤로는 쓰지 않음, 20261231000001_arcade_no_gems.sql), arcade_weeks {(게임, 주): 정산 줄}, arcade_mail [우편함 줄].
arcade_old = True 면 arcade_mailbox 가 없는 예전 서버 (404).
운영 우편 (supabase/migrations/20261222000000_mail.sql 흉내): mail_inbox / mail_claim (관리자 보내기·목록은 tests/admin_fake.py).
상태: ops_mail {id: 우편 {id, title, body, gems, coins, items, to_all, created_at, expires_at(epoch 초 또는 None), by}},
ops_box [{mail_id, user_id, claimed_at}]. mail_inbox 줄의 sender 는 system 우편(환영 우편)이면 'SYSTEM'.
mail_old = True 면 mail_inbox / mail_claim 이 없는 예전 서버 (404).
시각은 server_time() (time_shift 로 앞으로 돌림), 하루·주(월요일 시작)는 한국 시각. 정산은 board / inbox 를 부를 때 한 번만.
플레이 기록 (20261223000000_game_log.sql, 20261225000000_my_game_log.sql 흉내): log_events 와 my_game_log (자기 줄, 종류, id 내림차순,
p_before, more). log_old / my_log_old = True 면 그 함수가 없는 예전 서버 (404), my_log_fail = (상태, 본문) 이면 my_game_log 를 그 답으로.
일일 퀘스트·도전과제 (20261231000000_quests.sql 흉내): quest_config / quest_state / quest_claim / quest_ack. 상태: quests (정리한 설정),
quest_daily {(사용자, 퀘스트 id, 한국 날짜): 받은 줄}, quest_ach {(사용자, 과제 id): upto}, quest_grants [grant 줄], quest_calls (받은 요청 차례),
quest_fail {RPC 이름: (상태, 본문)}. drop_quests() 는 퀘스트 함수가 없는 예전 서버.
quest_claim 은 20261231000010_quest_stage.sql 처럼 도전과제를 과제마다 한 단계, p_all 이 참이면 쌓인 단계를 모두 줍니다.
quest_stage_old = True 면 그 전 서버: p_all 을 보내면 함수를 못 찾고(404 PGRST202), 늘 쌓인 단계를 모두 줌."""
import datetime
import hashlib
import math
import re
import struct
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from net_fake import FakeSupabase, token_response

from ssalmeok.core.arcade.day_field import check as day_field_check
from ssalmeok.core.arcade.crate import check as crate_check
from ssalmeok.core.arcade.garden import check as garden_check
from ssalmeok.core.arcade.night_farm import check as night_farm_check
from ssalmeok.core.balance.quests import SERVER_KINDS
from ssalmeok.net.client import Client

KEY = "sb_publishable_test"


_last_iso = [0.0]
_iso_lock = threading.Lock()


def iso(t=None):
    """서버 시각 글자. t 를 주지 않으면 지금 (부를 때마다 조금씩이라도 늘어남: 비교해서 고치기(CAS) 확인용)"""
    if t is None:
        with _iso_lock:
            t = max(time.time(), _last_iso[0] + 0.001)
            _last_iso[0] = t
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat()


def parse_iso(v):
    """서버 시각 글자 -> epoch 초 (없거나 이상하면 None)"""
    if not isinstance(v, str) or not v:
        return None
    try:
        return datetime.datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


class MemStore:
    """로그인 기억 저장소 흉내 (운영체제 보안 저장소 대신)"""

    def __init__(self, token=None):
        self.token = token

    def load(self):
        return self.token

    def save(self, t):
        self.token = t
        return True

    def delete(self):
        self.token = None


def err(code, status=400, details=None):
    body = {"code": "P0001", "message": code}
    if details is not None:
        body["details"] = details
    return status, body


class FakeCloud:
    def __init__(self):
        self.srv = FakeSupabase()
        self.users = {}             # uid -> {"profile": dict|None, "save": dict|None, "providers": [..]}
        self.taken = set()          # 이미 쓰는 닉네임 (소문자)
        self.refresh_ok = True
        self.slow_save = 0.0        # 기록 올리기를 이만큼 늦게 답함 (끌 때 시간 제한 확인)
        self.leaders = []
        self.friend_rows = []
        self.farms = {}
        self.strangers = set()      # farms 에 넣었지만 친구가 아닌 사람 (전체 순위 1~5위면 볼 수 있음, 20270101000091_top_farm.sql)
        self.top_farm_old = False   # 참이면 친구 농장만 보이는 예전 서버 (strangers 는 늘 not_friend)
        self.merged = []
        self.inbox = {}             # uid -> {device_id: 우편함 줄}  (같이 치기)
        self.lock = threading.RLock()   # 두 앱이 같은 가짜 서버를 동시에 쓸 때
        self.drop_push_reply = 0    # 이 수만큼 push_presses 를 받아 더한 뒤 응답 대신 오류(503)를 돌려줌 (응답 잃음 흉내)
        self.pushes = []            # 받은 push_presses 인자
        self.slow_push = 0.0        # push_presses 를 이만큼 늦게 답함 (끌 때 시간 제한 확인)
        self.flagged = set()        # 서버가 '매크로 의심' 표시를 한 사용자 (stats.flagged)
        self.stats_fail = False     # stats 읽기를 서버 오류(500)로 답함 (표시를 못 읽는 경우)
        self.flag_reasons = {}      # uid -> 표시한 까닭 (stats.flag_reason: 'speed' / 'debug' / 'edited' ...)
        self.old_stats = False      # flag_reason 열이 없는 예전 서버 흉내 (그 열을 고르면 400)
        self.old_gems = False       # 흔들기 보석 열(saves.absorbed_gems, press_inbox.gems)이 없는 예전 서버 흉내
        self.devices = []           # 받은 report_device (사용자, 인자)
        self.devices_fail = False   # report_device 를 서버 오류(500)로 답함
        # 기간 순위 (period_leaderboard / my_periods). 날짜는 today(한국 시각 날짜 흉내) 기준으로 서버와 같은 규칙으로 셈
        self.today = datetime.date(2026, 12, 4)
        self.period_rows = {}       # (scope 'global'|'friends', period, back) -> 줄 목록 (d_from / d_to 는 여기서 붙임)
        self.my_presses = {}        # period -> 내가 그 기간(이번)에 친 수
        self.period_fail = False    # period_leaderboard 를 서버 오류(500)로 답함
        self.mine_fail = False      # my_periods 를 서버 오류(500)로 답함
        # 배율·시즌 (supabase/migrations/20261211000000_admin.sql)
        self.rates = {"exp": 1, "grow": 1, "coin": 1, "gem": 1}     # game_rates 의 답 (그대로)
        self.seasons = [{"id": 1, "name": "시즌 1", "started_at": "2026-10-31T15:00:00+00:00"}]   # 마지막이 지금 시즌
        self.season_refusals = []   # 시즌 때문에 거절한 기록 올리기 (사용자, 보낸 season, 지금 시즌)
        # 정책 예약 적용
        self.policy_version = 1     # 정책 번호 (펫·콘텐츠·시즌·배율 예약이 바뀌면 오름)
        self.rate_schedule = []     # 배율 예약 [{"rates": dict, "at": epoch 초}] (at 이 지난 것은 '지금 배율')
        self.time_shift = 0.0       # 서버 시계 = 이 컴퓨터 시계 + time_shift (예약 시각을 지나게 하려고 돌림)
        self.seen = {}              # policy_seen: uid -> {"version", "app_version", "seen_at"}
        self.heads = 0              # policy_head 를 받은 수
        # 오락실
        self.arcade = self.arcade_clean({"daily_cap": 0})   # app_config 'arcade' (모든 칸이 있는 설정, 판 보석을 없애 하루 상한 0)
        self.arcade_runs = {}       # id -> 판 {id, user_id, game, started_at, ended_at, seconds, score, counts, gems, week, status, reason}
        self.arcade_daily = {}      # (uid, date, game) -> 그날 그 게임으로 준 보석 (상한도 게임마다)
        self.arcade_weeks = {}      # (game, date) -> {"top_score", "winner", "bonus", "podium": [{rank, user_id, score, gems}]}
        self.arcade_mail = []       # 1~3등 보상 우편함 [{id, user_id, game, week, gems, rank, claimed_at(서버 시각 또는 None)}]
        self.arcade_old = False     # 참이면 arcade_mailbox 가 없는 예전 서버
        # 운영 우편
        self.ops_mail = {}          # id -> {id, title, body, gems, coins, to_all, created_at, expires_at, by}
        self.ops_box = []           # [{mail_id, user_id, claimed_at(서버 시각 또는 None)}]
        self.mail_old = False       # 참이면 mail_inbox / mail_claim 이 없는 예전 서버
        # 플레이 기록 (supabase/migrations/20261223000000_game_log.sql 흉내, 관리자 보기는 tests/admin_fake.py)
        self.log_rows = []          # 저장한 줄 [{id, user_id, cid, device_id, app_version, at, created_at, kind, data}]
        self.log_calls = []        # log_events 로 받은 요청의 줄 수 (오류로 답한 것도)
        self.log_old = False        # 참이면 log_events 가 없는 예전 서버 (404)
        self.log_fail = None        # (상태, 본문): log_events 를 이 답으로 (서버 오류·하루 상한 흉내)
        self.log_cap = 3000          # 사람당 24시간 상한
        self.my_log_old = False     # 참이면 my_game_log 가 없는 예전 서버 (404)
        self.my_log_fail = None     # (상태, 본문): my_game_log 를 이 답으로
        self.my_log_asks = []       # my_game_log 로 받은 요청 본문
        s = self.srv
        s.on("POST", "/auth/v1/token", self._token)
        s.on("GET", "/auth/v1/user", self._user)
        s.on("POST", "/auth/v1/logout", (204, None))
        s.on("GET", "/auth/v1/user/identities/authorize", (200, {"url": "https://example.invalid/link"}))
        s.on("POST", "/rest/v1/rpc/my_profile", self._my_profile)
        s.on("POST", "/rest/v1/rpc/create_profile", self._create_profile)
        s.on("PATCH", "/rest/v1/profiles", self._patch_profile)
        s.on("GET", "/rest/v1/saves", self._get_save)
        s.on("POST", "/rest/v1/saves", self._put_save)
        s.on("PATCH", "/rest/v1/saves", self._patch_save)
        s.on("GET", "/rest/v1/press_inbox", self._get_inbox)
        s.on("GET", "/rest/v1/stats", self._get_stats)
        s.on("POST", "/rest/v1/rpc/report_device", self._report_device)
        s.on("POST", "/rest/v1/rpc/push_presses", self._push_presses)
        s.on("POST", "/rest/v1/rpc/touch_save", self._touch_save)
        s.on("POST", "/functions/v1/account-merge", self._merge)
        s.on("POST", "/functions/v1/account-cleanup-new", self._cleanup)
        s.on("POST", "/functions/v1/account-delete", self._delete)
        s.on("POST", "/rest/v1/rpc/leaderboard", lambda r: (200, self.leaders))
        s.on("POST", "/rest/v1/rpc/period_leaderboard", self._period_leaderboard)
        s.on("POST", "/rest/v1/rpc/my_periods", self._my_periods)
        s.on("POST", "/rest/v1/rpc/my_friends", lambda r: (200, self.friend_rows))
        s.on("POST", "/rest/v1/rpc/friend_farm", self._friend_farm)
        # 마이페이지 대표 작물·동물 (supabase/migrations/20261230000000_showcase.sql)
        self.showcases = {}         # uid -> {"crop", "animals"}
        self.showcase_old = False   # 참이면 my_showcase / set_showcase 가 없고 friend_farm 이 예전 모양인 서버
        self.frame_old = False      # 참이면 테두리(20270101000030_frame.sql) 전 서버: my_showcase 에 frame 칸이 없고 p_frame 을 모름
        self.showcase_calls = []    # 받은 set_showcase 인자
        s.on("POST", "/rest/v1/rpc/my_showcase", self._my_showcase)
        s.on("POST", "/rest/v1/rpc/set_showcase", self._set_showcase)
        s.on("POST", "/rest/v1/rpc/find_profiles", self._find)
        s.on("POST", "/rest/v1/rpc/set_role", self._set_role)
        s.on("POST", "/rest/v1/rpc/send_friend_request", (200, {"id": 9, "status": "pending"}))
        # 서버 펫 (표 pets, 버킷 pets): 창이 만드는 PetSync 와 콘텐츠 관리 창의 펫 탭이 씀. 처음에는 없음
        self.pet_rows = {}          # id -> 행
        self.pet_objects = {}       # 버킷 경로 -> bytes
        s.on("GET", "/rest/v1/pets", self._pets_get)
        s.on("POST", "/rest/v1/pets", self._pets_insert)
        s.on("PATCH", "/rest/v1/pets", self._pets_patch)
        s.on("POST", "/rest/v1/rpc/game_rates", lambda r: (200, self.current_rates()))
        s.on("POST", "/rest/v1/rpc/current_season", lambda r: (200, [dict(self.seasons[-1])]))
        s.on("POST", "/rest/v1/rpc/policy_head", self._policy_head)
        s.on("POST", "/rest/v1/rpc/game_policy", self._game_policy)
        s.on("POST", "/rest/v1/rpc/policy_seen", self._policy_seen)
        # 서버 공지 (supabase/migrations/20261217000000_notice.sql): 누구나 읽음. 관리자 쓰기는 admin_fake
        self.notice = {"text": "- 서버 공지", "updated_at": "2026-12-05T05:06:00+00:00"}
        s.on("POST", "/rest/v1/rpc/game_notice", lambda r: (200, dict(self.notice)))
        for name in ("start", "finish", "board", "inbox", "mailbox", "claim"):
            s.on("POST", f"/rest/v1/rpc/arcade_{name}", getattr(self, f"_arcade_{name}"))
        s.on("POST", "/rest/v1/rpc/arcade_config", lambda r: (200, dict(self.arcade_cfg())))
        s.on("POST", "/rest/v1/rpc/mail_inbox", self._mail_inbox)
        s.on("POST", "/rest/v1/rpc/mail_claim", self._mail_claim)
        s.on("POST", "/rest/v1/rpc/log_events", self._log_events)
        s.on("POST", "/rest/v1/rpc/my_game_log", self._my_game_log)
        # 일일 퀘스트·도전과제 (supabase/migrations/20261231000000_quests.sql 흉내, 관리자 쓰기 admin_set_quests 는 admin_fake)
        from ssalmeok.core.quest import clean_config as quest_clean
        self.quests = quest_clean(None)     # app_config 'quests' (정리한 설정)
        self.quest_daily = {}       # (uid, 퀘스트 id, 한국 날짜) -> {"gems", "grant_id", "claimed_at"}
        self.quest_ach = {}         # (uid, 과제 id) -> 받은 데까지의 진행도 (upto)
        self.quest_grants = []      # [{id, user_id, gems, items, detail, delivered_at}]
        self.quest_marks = set()    # (uid, 표시): 서버가 남기는 평생 표시 (친구 농장을 본 'friend_visit', 20270101000040_quest_items.sql)
        self.set_rows = []          # 세트 도전과제 (quest_sets 표, 20270101000060_collect_sets.sql): 앱이 받는 모양 + "deleted"
        self.sets_old = False       # 참이면 세트 기능 전 서버: quest_config 에 sets 칸이 없음
        self.quest_items_old = False    # 참이면 물건 보상·1회성 과제(20270101000040) 전 서버: progress·items 를 주지 않음
        self.quest_calls = []       # 받은 요청 (RPC 이름, uid, 본문) 차례대로
        self.quest_fail = {}        # RPC 이름 -> (상태, 본문): 그 답으로 (서버 오류·응답 잃음 흉내)
        self.quest_stage_old = False    # p_all 이 없는 예전 quest_claim (20261231000010 전)
        for name in ("config", "state", "claim", "ack"):
            s.on("POST", f"/rest/v1/rpc/quest_{name}", getattr(self, f"_quest_{name}"))
        # 서버 콘텐츠 (표 content, 버킷 content)
        self.content = {}           # (kind, id) -> 행
        self.content_objects = {}   # 버킷 경로 -> bytes
        self.content_fail = None    # (상태, 본문): content 표 읽기를 이 답으로 (이상한 답·서버 오류 흉내)
        s.on("GET", "/rest/v1/content", self._content_get)
        s.on("POST", "/rest/v1/content", self._content_insert)
        s.on("PATCH", "/rest/v1/content", self._content_patch)
        plain = s._answer

        def answer(req):            # 버킷 경로는 파일마다 달라서 앞부분으로 고름
            if req.path.startswith("/storage/v1/object/public/content/"):
                key = urllib.parse.unquote(req.path.split("/storage/v1/object/public/content/", 1)[1])
                with self.lock:
                    data = self.content_objects.get(key)
                return (200, data, None) if data is not None else (400, {"statusCode": "404", "error": "not_found",
                                                                          "message": "Object not found"}, None)
            if req.method == "POST" and req.path.startswith("/storage/v1/object/content/"):
                return self._content_upload(req)
            if req.path.startswith("/storage/v1/object/public/pets/"):
                key = urllib.parse.unquote(req.path.split("/storage/v1/object/public/pets/", 1)[1])
                with self.lock:
                    data = self.pet_objects.get(key)
                return (200, data, None) if data is not None else (400, {"statusCode": "404", "error": "not_found",
                                                                          "message": "Object not found"}, None)
            if req.method == "POST" and req.path.startswith("/storage/v1/object/pets/"):
                return self._pets_upload(req)
            return plain(req)
        s._answer = answer

    @property
    def url(self):
        return self.srv.url

    def client(self):
        return Client(self.srv.url, KEY, sleep=lambda s: None)

    def close(self):
        self.srv.close()

    # ----- 사용자 -----
    def add_user(self, uid, nickname=None, role="user", providers=("google",), save=None):
        prof = None if nickname is None else {"user_id": uid, "nickname": nickname, "role": role, "public_rank": True}
        self.users[uid] = {"profile": prof, "save": save, "providers": list(providers)}
        if nickname:
            self.taken.add(nickname.lower())
        return self.users[uid]

    def identities(self, uid):
        return [{"identity_id": f"id-{p}-{uid}", "id": f"{p}-sub-{uid}", "provider": p, "identity_data": {}}
                for p in self.users[uid]["providers"]]

    def uid_of(self, req):
        a = req.headers.get("authorization", "")
        return a[len("Bearer acc-"):] if a.startswith("Bearer acc-") else None

    def _session(self, uid):
        return token_response(user_id=uid, access=f"acc-{uid}", refresh=f"ref-{uid}", identities=self.identities(uid))

    def _token(self, req):
        body = req.json() or {}
        if req.query.get("grant_type") == "pkce":
            uid = str(body.get("auth_code", ""))[len("code-"):]
        else:
            if not self.refresh_ok:
                return 400, {"error_code": "refresh_token_not_found", "msg": "bad"}
            uid = str(body.get("refresh_token", ""))[len("ref-"):]
        if uid not in self.users:
            self.add_user(uid)
        return 200, self._session(uid)

    def _user(self, req):
        uid = self.uid_of(req)
        if uid not in self.users:
            return 401, {"error_code": "bad_jwt", "msg": "no"}
        return 200, {"id": uid, "email": "", "identities": self.identities(uid)}

    def _my_profile(self, req):
        u = self.users.get(self.uid_of(req))
        return 200, (u or {}).get("profile")

    def check_nickname(self, nick, mine=None):
        """서버 트리거(profiles_check_nickname) 흉내: 앞뒤 공백을 자르고 char_length 2~12, 제어 문자 없음, 겹치지 않음.
        (다듬은 닉네임, None) 또는 (None, 오류 응답). mine: 지금 내 닉네임 (같은 사람이 대소문자만 바꾸는 것은 겹침이 아님)"""
        nick = str(nick or "").strip(" \t\r\n\u3000")
        if not 2 <= len(nick) <= 12 or any(unicodedata.category(c) == "Cc" or c in "\u00ad\u200b\ufeff" for c in nick):
            return None, err("nickname_invalid")
        if nick.lower() in self.taken and nick.lower() != (mine or "").lower():
            return None, err("nickname_taken")
        return nick, None

    def _create_profile(self, req):
        uid = self.uid_of(req)
        nick, bad = self.check_nickname((req.json() or {}).get("nickname", ""))
        if bad:
            return bad
        self.taken.add(nick.lower())
        self.users[uid]["profile"] = {"user_id": uid, "nickname": nick, "role": "user", "public_rank": True}
        return 200, self.users[uid]["profile"]

    def _patch_profile(self, req):
        uid = self.uid_of(req)
        prof = (self.users.get(uid) or {}).get("profile")
        if prof is None:
            return 200, []                      # RLS 로 고칠 줄이 없음
        values = dict(req.json() or {})
        if "nickname" in values:
            old = prof["nickname"]
            nick, bad = self.check_nickname(values["nickname"], mine=old)
            if bad:
                return bad
            self.taken.discard(old.lower())
            self.taken.add(nick.lower())
            values["nickname"] = nick
        prof.update(values)
        return 200, [prof]

    def _no_gem_column(self, req, name):
        """예전 서버 흉내: 없는 열을 고르거나(42703) 쓰면(PGRST204) 400"""
        if not self.old_gems:
            return None
        if name in req.query.get("select", "").split(","):
            return 400, {"code": "42703", "message": f"column {name} does not exist"}
        body = req.json() if req.method in ("POST", "PATCH") else None
        if isinstance(body, dict) and name in body:
            return 400, {"code": "PGRST204", "message": f"Could not find the '{name}' column in the schema cache"}
        return None

    def _get_save(self, req):
        bad = self._no_gem_column(req, "absorbed_gems")
        if bad:
            return bad
        uid = req.query.get("user_id", "")[3:]
        if uid != self.uid_of(req):
            return 200, []
        row = self.users.get(uid, {}).get("save")
        return 200, [dict(row)] if row else []

    # ----- 시즌 -----
    @property
    def season(self):
        """지금 시즌 번호"""
        return self.seasons[-1]["id"]

    def start_season(self, name=None):
        """새 시즌을 시작합니다 (서버 admin_start_season 흉내: 기록·우편함은 그대로, 번호만). 새 번호"""
        with self.lock:
            sid = self.season + 1
            self.seasons.append({"id": sid, "name": name or f"시즌 {sid}", "started_at": iso()})
            self.bump()
        return sid

    def full_reset(self):
        """관리자 전체 초기화 흉내 (admin_full_reset, supabase/migrations/20270101000000_full_reset.sql): 번호를 올리고
        모든 saves 행을 새 농장({season: 새 번호}, 총 입력 0)으로 바꾸고 주 기기 표시·흡수 위치·같이 치기 우편함을 비웁니다.
        대표·퀘스트 받은 기록·오락실 판·주간 순위·모든 우편도 지우고, 프로필이 있는 사람마다 환영 우편(달팽이)을 다시 넣습니다.
        계정·프로필·친구·플레이 기록은 그대로. 새 번호"""
        with self.lock:
            sid = self.season + 1
            self.seasons.append({"id": sid, "name": f"초기화 {sid}", "started_at": iso()})
            for u in self.users.values():
                row = u.get("save")
                if row:
                    u["save"] = dict(row, farm={"season": sid}, total=0, level=1, season=sid, absorbed={}, absorbed_gems={},
                                     device_id=None, device_name=None, updated_at=iso())
            self.inbox.clear()
            self.showcases.clear()
            self.quest_daily.clear()
            self.quest_ach.clear()
            self.quest_grants.clear()
            self.quest_marks.clear()
            self.arcade_runs.clear()
            self.arcade_daily.clear()
            self.arcade_weeks.clear()
            self.arcade_mail.clear()
            self.ops_mail.clear()
            self.ops_box.clear()
            uids = [uid for uid, u in self.users.items() if u.get("profile")]
            self.add_ops_mail(uids, title="달팽이 선물", body="쌀먹에 오신 것을 환영해요!\n새 기본 동물 달팽이를 한 마리 보내 드려요.",
                              to_all=True, items=[{"kind": "animal", "id": "snail", "n": 1}], system=True)
            self.bump()
        return sid

    # ----- 정책 예약 적용 -----
    GACHA_DEFAULTS = {"gacha_animal": 0.2, "gacha_coin": 1, "gacha_cost": 1}

    def server_time(self):
        return time.time() + self.time_shift

    def bump(self):
        with self.lock:
            self.policy_version += 1

    def drop_notice(self):
        """공지 함수가 없는 예전 서버 흉내 (404)"""
        for name in ("game_notice", "admin_set_notice"):
            self.srv.routes.pop(("POST", f"/rest/v1/rpc/{name}"), None)

    def drop_policy(self):
        """예전 서버 흉내: 정책 함수가 없음 (404)"""
        for name in ("policy_head", "game_policy", "policy_seen"):
            self.srv.routes.pop(("POST", f"/rest/v1/rpc/{name}"), None)

    def current_rates(self):
        """지금 배율: 지난 예약 중 가장 늦은 것, 없으면 self.rates (뽑기 칸은 기본값으로 채움)"""
        now = self.server_time()
        base = dict(self.GACHA_DEFAULTS, **self.rates)
        due = [r for r in self.rate_schedule if r["at"] <= now]
        if due:
            base.update(max(due, key=lambda r: r["at"])["rates"])
        return base

    def rate_next(self):
        now = self.server_time()
        ahead = sorted((r for r in self.rate_schedule if r["at"] > now), key=lambda r: r["at"])
        return ahead[0] if ahead else None

    def default_at(self):
        """지금+2분을 분 단위로 올린 때 (서버와 같음)"""
        return math.ceil((self.server_time() + 120) / 60.0) * 60.0

    def check_at(self, at):
        """예약 시각 검사: 거절할 답 또는 None"""
        now = self.server_time()
        if at < now + 90:
            return err("policy_too_soon")
        if at > now + 30 * 86400:
            return err("policy_too_late")
        return None

    def _policy_head(self, req):
        self.heads += 1
        return 200, {"version": self.policy_version, "now": iso(self.server_time())}

    def _game_policy(self, req):
        nxt = self.rate_next()
        return 200, {"now": iso(self.server_time()), "version": self.policy_version, "rates": self.current_rates(),
                     "next": None if nxt is None else {"rates": dict(nxt["rates"]), "at": iso(nxt["at"])}}

    def _policy_seen(self, req):
        uid = self.uid_of(req)
        if uid is None:
            return err("not_logged_in")
        b = req.json() or {}
        v = b.get("p_version")
        app = (b.get("p_app_version") or "").strip() or None
        if not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > self.policy_version \
                or (app is not None and len(app) > 20):
            return err("policy_invalid")
        self.seen[uid] = {"version": v, "app_version": app, "seen_at": self.server_time()}
        return 200, {"version": self.policy_version, "now": iso(self.server_time())}

    def _season_guard(self, uid, new, old=None):
        """서버 트리거 saves_season_guard 흉내: 거절할 답 또는 None. 기록·총 입력·시즌이 그대로인 고치기는 통과"""
        if uid is None:
            return None
        if old is not None and all(new.get(k) == old.get(k) for k in ("farm", "total", "season")):
            return None
        sent = new.get("season", 1)
        cur = self.season
        if not isinstance(sent, int) or sent < cur:
            self.season_refusals.append((uid, sent, cur))
            return err("season_changed", details=str(cur))
        if sent > cur:
            self.season_refusals.append((uid, sent, cur))
            return err("season_invalid", details=str(cur))
        return None

    def _put_save(self, req):
        if self.slow_save:
            time.sleep(self.slow_save)
        bad = self._no_gem_column(req, "absorbed_gems")
        if bad:
            return bad
        uid = self.uid_of(req)
        with self.lock:
            row = dict({"absorbed": {}, "absorbed_gems": {}, "season": 1}, **req.json(), updated_at=iso())
            old = self.users[uid].get("save")
            if old and "absorbed_gems" not in req.json():
                row["absorbed_gems"] = old.get("absorbed_gems", {})      # 열이 없는 쪽(예전 앱)이 올려도 그대로 (merge-duplicates)
            bad = self._season_guard(uid, row)
            if bad:
                return bad
            self.users[uid]["save"] = row
        return 201, [row]

    def _patch_save(self, req):
        """PATCH saves?user_id=eq.<나>&updated_at=eq.<시각>: 시각이 그대로일 때만 고침 (아니면 빈 목록)"""
        if self.slow_save:
            time.sleep(self.slow_save)
        bad = self._no_gem_column(req, "absorbed_gems")
        if bad:
            return bad
        uid = self.uid_of(req)
        if req.query.get("user_id", "")[3:] != uid:
            return 200, []
        with self.lock:
            row = self.users.get(uid, {}).get("save")
            want = req.query.get("updated_at")
            if not row or (want is not None and want[3:] != row.get("updated_at")):
                return 200, []
            new = dict({"season": 1}, **row)
            new = dict(new, **req.json(), updated_at=iso())
            bad = self._season_guard(uid, new, dict({"season": 1}, **row))
            if bad:
                return bad
            self.users[uid]["save"] = new
            row = new
        return 200, [dict(row)]

    def set_save_time(self, uid, t):
        """서버 기록의 시각을 옮김 (주 기기가 꺼진 지 오래된 것처럼)"""
        with self.lock:
            self.users[uid]["save"]["updated_at"] = iso(t)

    def _get_stats(self, req):
        """GET stats?select=flagged,flag_reason&user_id=eq.<나>: 본인 줄만 (RLS 흉내). 기록이 없고 표시도 없으면 빈 목록"""
        if self.stats_fail:
            return 500, {"message": "서버 오류 흉내"}
        cols = req.query.get("select", "").split(",")
        if self.old_stats and "flag_reason" in cols:
            return 400, {"code": "42703", "message": "column stats.flag_reason does not exist"}
        uid = req.query.get("user_id", "")[3:]
        if uid != self.uid_of(req) or uid not in self.users:
            return 200, []
        if uid not in self.flagged and not self.users[uid].get("save"):
            return 200, []
        row = {"flagged": uid in self.flagged}
        if "flag_reason" in cols:
            row["flag_reason"] = self.flag_reasons.get(uid) if uid in self.flagged else None
        return 200, [row]

    def _report_device(self, req):
        uid = self.uid_of(req)
        if uid is None:
            return err("not_logged_in")
        if self.devices_fail:
            return 500, {"message": "서버 오류 흉내"}
        with self.lock:
            self.devices.append((uid, req.json() or {}))
        return 204, None

    def _get_inbox(self, req):
        bad = self._no_gem_column(req, "gems")
        if bad:
            return bad
        uid = req.query.get("user_id", "")[3:]
        if uid != self.uid_of(req):
            return 200, []
        with self.lock:
            rows = [dict(r) for _, r in sorted(self.inbox.get(uid, {}).items())]
        cols = ["device_id", "device_name", "presses", "clicks", "updated_at"]
        if "gems" in req.query.get("select", "").split(","):
            cols.append("gems")      # 서버 열 gems: select 에 적었을 때만 (예전 앱은 안 적음)
        return 200, [{k: r.get(k, 0) if k == "gems" else r[k] for k in cols} for r in rows]

    def _push_presses(self, req):
        """서버 push_presses 와 같은 규칙: 기기마다 누적, 같은 번호(seq)는 한 번만 더함.
        p_gems(없으면 0, 0~100)는 흔들기 보석: 기기마다 누적하고 같은 번호면 더하지 않음"""
        if self.slow_push:
            time.sleep(self.slow_push)
        uid = self.uid_of(req)
        b = req.json() or {}
        if uid is None:
            return err("not_logged_in")
        p, c, seq, g = b.get("p_presses"), b.get("p_clicks"), b.get("p_seq"), b.get("p_gems", 0)
        if not isinstance(p, int) or not isinstance(c, int) or not isinstance(g, int) or isinstance(g, bool) \
                or p < 0 or c < 0 or g < 0 or (seq is not None and seq < 1):
            return err("presses_invalid")
        if p > 200000 or c > 20000 or g > 100:
            return err("presses_too_many")
        with self.lock:
            self.pushes.append(dict(b))
            box = self.inbox.setdefault(uid, {})
            cur = box.setdefault(b["p_device_id"], {"device_id": b["p_device_id"], "device_name": b.get("p_device_name"),
                                                    "presses": 0, "clicks": 0, "gems": 0, "seq": 0,
                                                    "updated_at": iso()})
            if seq is not None and seq <= cur["seq"]:
                return 200, {"presses": cur["presses"], "clicks": cur["clicks"], "gems": cur.get("gems", 0),
                             "seq": cur["seq"], "applied": False}
            cur.update(presses=cur["presses"] + p, clicks=cur["clicks"] + c, gems=cur.get("gems", 0) + g,
                       seq=seq if seq is not None else cur["seq"], updated_at=iso())
            if b.get("p_device_name"):
                cur["device_name"] = b["p_device_name"]
            if self.drop_push_reply:
                self.drop_push_reply -= 1
                return 503, {"message": "응답을 잃음"}
            return 200, {"presses": cur["presses"], "clicks": cur["clicks"], "gems": cur["gems"], "seq": cur["seq"],
                         "applied": True}

    def _touch_save(self, req):
        uid = self.uid_of(req)
        dev = (req.json() or {}).get("p_device_id")
        with self.lock:
            row = self.users.get(uid, {}).get("save")
            if not row or row.get("device_id") != dev:
                return 200, None
            row["updated_at"] = iso()
            return 200, row["updated_at"]

    def _merge(self, req):
        uid = self.uid_of(req)
        body = req.json() or {}
        other = str(body.get("secondary_access_token", ""))[len("acc-"):]
        if other == uid:
            return 400, {"error": "same_user"}
        sec = self.users.pop(other)
        if body.get("keep_save") == "secondary" and sec["save"]:
            self.users[uid]["save"] = dict(sec["save"], user_id=uid, updated_at=iso())
        self.merged.append((uid, other, body.get("keep_save")))
        return 200, {"ok": True, "freed_providers": sec["providers"], "role": "user", "kept_save": body.get("keep_save")}

    def _cleanup(self, req):
        self.users.pop(self.uid_of(req), None)
        return 200, {"ok": True}

    def _delete(self, req):
        self.users.pop(self.uid_of(req), None)
        return 200, {"ok": True}

    def period_range(self, period, back):
        """서버 private.period_range 흉내: [시작, 끝) 날짜 두 개 (주는 월요일 시작). 모르는 기간이면 None"""
        t = self.today
        if period == "day":
            s = t - datetime.timedelta(days=back)
            return s, s + datetime.timedelta(days=1)
        if period == "week":
            s = t - datetime.timedelta(days=t.weekday()) - datetime.timedelta(days=7 * back)
            return s, s + datetime.timedelta(days=7)
        if period == "month":
            y, m = t.year, t.month - back
            while m < 1:
                y, m = y - 1, m + 12
            s = datetime.date(y, m, 1)
            return s, datetime.date(y + (m == 12), m % 12 + 1, 1)
        return None

    def _period_leaderboard(self, req):
        if self.uid_of(req) is None:
            return err("not_logged_in")
        b = req.json() or {}
        scope, period, back = b.get("scope"), b.get("period"), b.get("back", 0)
        if scope not in ("global", "friends"):
            return err("scope_invalid")
        if not isinstance(back, int) or not 0 <= back <= 366 or self.period_range(period, back) is None:
            return err("period_invalid")
        if self.period_fail:
            return 500, {"message": "서버 오류 흉내"}
        f, t = self.period_range(period, back)
        lim = min(max(int(b.get("lim") or 50), 1), 100)
        rows = self.period_rows.get((scope, period, back), [])[:lim]
        return 200, [dict(r, d_from=f.isoformat(), d_to=t.isoformat()) for r in rows]

    def _my_periods(self, req):
        if self.uid_of(req) is None:
            return err("not_logged_in")
        if self.mine_fail:
            return 500, {"message": "서버 오류 흉내"}
        out = []
        for p in ("day", "week", "month"):
            f, t = self.period_range(p, 0)
            out.append({"period": p, "presses": self.my_presses.get(p, 0), "d_from": f.isoformat(), "d_to": t.isoformat()})
        return 200, out

    # ----- 서버 콘텐츠 -----
    CONTENT_SLOTS = {"skin": ("normal", "mini"), "effect": ("normal", "mini"), "font": ("font",),
                     "crop": ("seed", "growing", "harvest"), "frame": ("frame", "thumb")}
    CONTENT_PATH = re.compile(r"^(skin|effect|font|crop|frame)/[a-z0-9_]{1,32}/[a-z0-9_.-]{1,80}\.(png|gif|ttf|otf)$")

    def content_admin(self, req):
        u = self.users.get(self.uid_of(req)) or {}
        return (u.get("profile") or {}).get("role") in ("admin", "owner")

    @staticmethod
    def file_entry(path, data):
        """버킷 파일 하나의 files 칸 값 (PNG 면 가로·세로)"""
        w = h = 0
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack_from(">II", data, 16)
        return {"path": path, "sha": hashlib.sha256(data).hexdigest(), "w": w, "h": h, "bytes": len(data)}

    def put_content(self, kind, iid, data, files=None, status="active", sort=0, rev=1, names=None, at=None, prev=None):
        """행과 파일을 바로 넣습니다 (서버 안의 일처럼 검사 없이). files: {칸: bytes}, names: {칸: 파일 이름}
        (생략하면 <칸>.png / font.ttf). at: 적용 시각 (epoch 초, 생략하면 이미 적용됨), prev: 그 전 모습. 넣은 행"""
        entries = {}
        for slot, blob in (files or {}).items():
            name = (names or {}).get(slot) or (f"{slot}.ttf" if kind == "font" else f"{slot}.png")
            path = f"{kind}/{iid}/{name}"
            self.content_objects[path] = bytes(blob)
            entries[slot] = self.file_entry(path, bytes(blob))
        row = {"kind": kind, "id": iid, "data": dict(data), "files": entries, "status": status, "sort": sort,
               "rev": rev, "updated_at": iso(), "prev": prev,
               "effective_at": iso(self.server_time() - 1 if at is None else at)}
        with self.lock:
            self.content[(kind, iid)] = row
            self.policy_version += 1
        return row

    def apply_now(self):
        """예약 중인 콘텐츠·배율 예약을 모두 지금 적용된 것처럼 (시각만 앞당김)"""
        with self.lock:
            for row in self.content.values():
                row["effective_at"] = iso(self.server_time() - 1)
                row["prev"] = None
            for r in self.rate_schedule:
                r["at"] = min(r["at"], self.server_time() - 1)

    @staticmethod
    def _look(row):
        return {k: row[k] for k in ("data", "files", "status", "sort")}

    def _content_rows(self, req):
        rows = sorted(self.content.values(), key=lambda r: (r["kind"], r["sort"], r["id"]))
        for col in ("kind", "id"):
            want = req.query.get(col)
            if want:
                rows = [r for r in rows if f"eq.{r[col]}" == want]
        return rows

    def _content_get(self, req):
        if self.content_fail is not None:
            return self.content_fail
        with self.lock:
            return 200, [dict(r) for r in self._content_rows(req)]

    def _content_check(self, new, old=None):
        """서버 content_before_write 흉내: 거절할 답 또는 None"""
        kind, iid = new.get("kind"), new.get("id")
        if kind not in self.CONTENT_SLOTS or not re.fullmatch(r"[a-z0-9_]{1,32}", str(iid)):
            return 400, {"code": "23514", "message": "new row violates check constraint"}
        if not isinstance(new.get("data"), dict) or not isinstance(new.get("files"), dict):
            return err("content_invalid")
        for slot, it in new["files"].items():
            path = it.get("path") if isinstance(it, dict) else None
            if slot not in self.CONTENT_SLOTS[kind] or not isinstance(path, str) or not self.CONTENT_PATH.match(path) \
                    or path.split("/")[0] != kind or path.split("/")[1] != iid:
                return err("content_invalid")
        if (kind, iid) in (("skin", "green"), ("font", "default")):
            if new.get("status") != "active" or str(new["data"].get("price", 0)) != "0":
                return err("content_protected")
        if kind == "crop":
            name = new["data"].get("name")
            if not isinstance(name, str) or not 1 <= len(name) <= 20:
                return err("content_invalid")
            if old is not None and old["data"].get("name") != name:
                return err("crop_name_immutable")
            if any(k == "crop" and i != iid and r["data"].get("name") == name for (k, i), r in self.content.items()):
                return err("crop_name_taken")
        return None

    def _content_insert(self, req):
        if self.uid_of(req) is None or not self.content_admin(req):
            return 403, {"code": "42501", "message": 'new row violates row-level security policy for table "content"'}
        with self.lock:
            for row in req.json():
                if (row.get("kind"), row.get("id")) in self.content:
                    return 409, {"code": "23505", "message": "duplicate key value violates unique constraint"}
                new = dict({"status": "active", "sort": 0, "data": {}, "files": {}}, **row, rev=1, updated_at=iso())
                bad = self._content_check(new)
                if bad:
                    return bad
                at = parse_iso(row.get("effective_at"))
                if at is None:
                    at = self.default_at()
                else:
                    bad = self.check_at(at)
                    if bad:
                        return bad
                new.update(effective_at=iso(at), prev=None)
                self.content[(new["kind"], new["id"])] = new
                self.policy_version += 1
        return 201, None

    def _content_patch(self, req):
        if self.uid_of(req) is None or not self.content_admin(req):
            return 200, []                              # RLS: 고칠 수 있는 줄이 없음
        with self.lock:
            rows = self._content_rows(req)
            out = []
            for old in rows:
                body = dict(req.json())
                body.pop("prev", None)                  # 서버가 덮어씀
                sent_at = parse_iso(body.pop("effective_at", None))
                new = dict(old, **body)
                bad = self._content_check(new, old)
                if bad:
                    return bad
                now = self.server_time()
                old_at = parse_iso(old.get("effective_at")) or 0.0
                visible = any(new[k] != old[k] for k in ("data", "files", "status", "sort"))
                moved = sent_at is not None and abs(sent_at - old_at) > 0.5
                if visible or (moved and old_at > now):
                    if moved:
                        bad = self.check_at(sent_at)
                        if bad:
                            return bad
                        at = sent_at
                    elif old_at > now + 90:
                        at = old_at
                    else:
                        at = self.default_at()
                    if visible:
                        new["prev"] = self._look(old) if old_at <= now else old.get("prev")
                    new["effective_at"] = iso(at)
                    new["rev"] = old["rev"] + 1
                    new["updated_at"] = iso()
                    self.policy_version += 1
                self.content[(old["kind"], old["id"])] = new
                out.append(dict(new))
        return 200, out

    def _content_upload(self, req):
        key = urllib.parse.unquote(req.path.split("/storage/v1/object/content/", 1)[1])
        if self.uid_of(req) is None or not self.content_admin(req):
            return 400, {"statusCode": "403", "error": "Unauthorized",
                         "message": "new row violates row-level security policy"}, None
        if not self.CONTENT_PATH.match(key):
            return 400, {"statusCode": "400", "error": "invalid", "message": "bad path"}, None
        if len(req.body) > 10 * 1024 * 1024:
            return 400, {"statusCode": "413", "error": "Payload too large", "message": "too large"}, None
        with self.lock:
            if key in self.content_objects and (req.headers.get("x-upsert") or "").lower() != "true":
                return 400, {"statusCode": "409", "error": "Duplicate", "message": "The resource already exists"}, None
            self.content_objects[key] = req.body
        return 200, {"Key": f"content/{key}"}, None

    # ----- 서버 펫 -----
    def _pets_get(self, req):
        with self.lock:
            rows = sorted(self.pet_rows.values(), key=lambda r: r["id"])
            want = req.query.get("id")
            if want:
                rows = [r for r in rows if f"eq.{r['id']}" == want]
            return 200, [dict(r) for r in rows]

    def _pets_insert(self, req):
        if self.uid_of(req) is None or not self.content_admin(req):
            return 403, {"code": "42501", "message": 'new row violates row-level security policy for table "pets"'}
        with self.lock:
            for row in req.json():
                if row.get("id") in self.pet_rows:
                    return 409, {"code": "23505", "message": "duplicate key value violates unique constraint"}
                # size: 출력 크기 (20270101000090_pet_size.sql, 안 보내면 64)
                self.pet_rows[row["id"]] = dict({"status": "active", "fps": None, "size": 64}, **row, rev=1, updated_at=iso())
                self.policy_version += 1
        return 201, None

    def _pets_patch(self, req):
        aid = (req.query.get("id") or "").split(".", 1)[-1]
        if self.uid_of(req) is None or not self.content_admin(req):
            return 200, []                              # RLS: 고칠 수 있는 줄이 없음
        with self.lock:
            row = self.pet_rows.get(aid)
            if row is None:
                return 200, []
            row.update(req.json())
            row["rev"] += 1
            row["updated_at"] = iso()
            self.policy_version += 1
            return 200, [dict(row)]

    def _pets_upload(self, req):
        key = urllib.parse.unquote(req.path.split("/storage/v1/object/pets/", 1)[1])
        if self.uid_of(req) is None or not self.content_admin(req):
            return 400, {"statusCode": "403", "error": "Unauthorized",
                         "message": "new row violates row-level security policy"}, None
        with self.lock:
            self.pet_objects[key] = req.body
        return 200, {"Key": f"pets/{key}"}, None

    # ----- 오락실 (supabase/migrations/20261216000000_arcade.sql, 20261219000000_arcade_whack.sql 흉내) -----
    ARCADE_SPEC = {"gem_score": (1, 1000000, 500, True), "daily_cap": (0, 1000, 30, True),
                   "weekly_bonus": (0, 10000, 50, True), "weekly_bonus_2": (0, 10000, 30, True),
                   "weekly_bonus_3": (0, 10000, 15, True), "min_seconds": (0, 600, 10, True)}
    ARCADE_GAMES = {"word_rain": {"max_lps": (1, 100, 10, False), "stage_words": (1, 1000, 15, True)},
                    "whack": {"max_cps": (1, 100, 8, False)}, "night_farm": {"max_kps": (1, 100, 8, False)},
                    "day_field": {"swarm_kps": (1, 200, 40, False)}, "garden": {"max_dps": (2, 20, 2, True)},
                    "crate": {"max_bps": (1, 20, 2, True)}}
    ARCADE_START_LIMIT = 60     # 1시간 안에 한 게임을 시작할 수 있는 수

    @staticmethod
    def arcade_num(v, lo, hi, whole):
        """서버 private.arcade_num: 숫자이고 범위 안이고 (정수 칸이면) 정수면 그 값, 아니면 None"""
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            return None
        if whole and v != int(v):
            return None
        return int(v) if v == int(v) else v

    @classmethod
    def arcade_clean(cls, raw):
        """서버 private.arcade_clean: 모든 칸이 있는 설정. 없거나 이상한 칸은 기본값"""
        raw = raw if isinstance(raw, dict) else {}
        out = {}
        for k, (lo, hi, d, whole) in cls.ARCADE_SPEC.items():
            v = cls.arcade_num(raw.get(k), lo, hi, whole)
            out[k] = d if v is None else v
        games = raw.get("games") if isinstance(raw.get("games"), dict) else {}
        out["games"] = {}
        for g, spec in cls.ARCADE_GAMES.items():
            gr = games.get(g) if isinstance(games.get(g), dict) else {}
            out["games"][g] = {}
            for k, (lo, hi, d, whole) in spec.items():
                v = cls.arcade_num(gr.get(k), lo, hi, whole)
                out["games"][g][k] = d if v is None else v
        return out

    def arcade_cfg(self):
        return self.arcade_clean(self.arcade)

    @staticmethod
    def kst_date(t):
        return (datetime.datetime.fromtimestamp(t, datetime.timezone.utc) + datetime.timedelta(hours=9)).date()

    def arcade_week(self, back=0):
        """한국 시각 주 시작일 (월요일) - back 주"""
        d = self.kst_date(self.server_time())
        return d - datetime.timedelta(days=d.weekday() + 7 * back)

    def arcade_eligible(self, uid):
        u = self.users.get(uid) or {}
        return bool((u.get("profile") or {}).get("public_rank")) and uid not in self.flagged \
            and ((u.get("save") or {}).get("farm") or {}).get("dev") is None

    def arcade_ranked(self, game, week):
        """그 주의 순위: [(uid, 최고 점수, 그때, 등수)] (점수 높은 순, 먼저 낸 사람이 위)"""
        best = {}
        for r in self.arcade_runs.values():
            if r["game"] == game and r["week"] == week and r["status"] == "done":
                cur = best.get(r["user_id"])
                if cur is None or (-r["score"], r["ended_at"], r["id"]) < (-cur["score"], cur["ended_at"], cur["id"]):
                    best[r["user_id"]] = r
        rows = [(u, r["score"], r["ended_at"]) for u, r in best.items() if self.arcade_eligible(u)]
        rows.sort(key=lambda x: (-x[1], x[2], x[0]))
        return [(u, sc, at, 1 + sum(1 for o in rows if o[1] > sc)) for u, sc, at in rows]

    @staticmethod
    def arcade_int(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 10 ** 9 or v != int(v):
            return None
        return int(v)

    def arcade_check_word_rain(self, score, counts, seconds, cfg):
        """서버 private.arcade_check_word_rain: 문제가 없으면 None, 있으면 이유"""
        c = counts if isinstance(counts, dict) else None
        words, letters, stage = (self.arcade_int((c or {}).get(k)) for k in ("words", "letters", "stage"))
        if c is None or words is None or letters is None or stage is None:
            return "counts"
        if letters > max(seconds, 0) * cfg["max_lps"] + 20 or words > letters:
            return "letters"
        if stage < 1 or stage > 1 + words // max(cfg["stage_words"], 1):
            return "stage"
        if score is None or score < 0 or score > letters * 10 * stage * 3:
            return "score"
        return None

    def arcade_check_whack(self, score, counts, seconds, cfg):
        """서버 private.arcade_check_whack: 문제가 없으면 None, 있으면 이유 (앱 core/arcade/whack.py 의 check 와 같은 식)"""
        c = counts if isinstance(counts, dict) else None
        hits, taps, stage = (self.arcade_int((c or {}).get(k)) for k in ("hits", "taps", "stage"))
        if c is None or hits is None or taps is None or stage is None:
            return "counts"
        secs = max(seconds, 0) + 10
        if taps > secs * cfg.get("max_cps", 8) or hits > taps:
            return "taps"
        if stage < 1 or stage > 6 or stage > 1 + secs // 10:
            return "stage"
        if score is None or score < 0 or score > hits * 10 * stage * 3 * 3:
            return "score"
        return None

    def arcade_check_night_farm(self, score, counts, seconds, cfg):
        """서버 private.arcade_check_night_farm. 앱의 check 와 서버가 같은 표본(night_farm_checks.json)으로 맞춰져 있어 그대로 부름"""
        c = {k: self.arcade_int(v) for k, v in counts.items()} if isinstance(counts, dict) else None
        return night_farm_check(score, c, seconds, cfg)

    def arcade_check_day_field(self, score, counts, seconds, cfg):
        """서버 private.arcade_check_day_field. 앱의 check 와 서버가 같은 표본(day_field_checks.json)으로 맞춰져 있어 그대로 부름"""
        c = {k: self.arcade_int(v) for k, v in counts.items()} if isinstance(counts, dict) else None
        return day_field_check(score, c, seconds, cfg)

    def arcade_check_garden(self, score, counts, seconds, cfg):
        """서버 private.arcade_check_garden. 앱의 check 와 서버가 같은 표본(garden_checks.json)으로 맞춰져 있어 그대로 부름"""
        c = {k: self.arcade_int(v) for k, v in counts.items()} if isinstance(counts, dict) else None
        return garden_check(score, c, seconds, cfg)

    def arcade_check_crate(self, score, counts, seconds, cfg):
        """서버 private.arcade_check_crate. 앱의 check 와 서버가 같은 표본(crate_checks.json)으로 맞춰져 있어 그대로 부름"""
        c = {k: self.arcade_int(v) for k, v in counts.items()} if isinstance(counts, dict) else None
        return crate_check(score, c, seconds, cfg)

    def arcade_prize(self, rank):
        """서버 private.arcade_prize: 등수의 보상 (1~3 밖이면 0). 저장된 값이 순서를 어겨도 윗 등수보다 많이 주지 않음"""
        cfg = self.arcade_cfg()
        b1 = cfg["weekly_bonus"]
        b2 = min(cfg["weekly_bonus_2"], b1)
        return {1: b1, 2: b2, 3: min(cfg["weekly_bonus_3"], b2)}.get(rank, 0)

    def arcade_settle(self, game):
        """서버 private.arcade_settle: 끝난 주 중 아직 정산하지 않은 주를 한 번만 (1~3등, 동점이면 같은 등수 모두 보상)"""
        cur = self.arcade_week(0)
        done = [k[1] for k in self.arcade_weeks if k[0] == game]
        last = max(done) if done else None
        weeks = sorted({r["week"] for r in self.arcade_runs.values()
                        if r["game"] == game and r["status"] == "done" and r["week"] < cur
                        and (last is None or r["week"] > last)})
        for w in weeks:
            if (game, w) in self.arcade_weeks:
                continue
            ranked = self.arcade_ranked(game, w)
            podium = [{"rank": rk, "user_id": uid, "score": sc, "gems": self.arcade_prize(rk)}
                      for uid, sc, _, rk in ranked if rk <= 3]
            self.arcade_weeks[(game, w)] = {"top_score": ranked[0][1] if ranked else None,
                                            "winner": ranked[0][0] if ranked else None,
                                            "bonus": self.arcade_prize(1), "podium": podium}
            for p in podium:
                if p["gems"] > 0 and not any(m["user_id"] == p["user_id"] and m["game"] == game and m["week"] == w
                                             for m in self.arcade_mail):
                    self.arcade_mail.append({"id": len(self.arcade_mail) + 1, "user_id": p["user_id"], "game": game,
                                             "week": w, "gems": p["gems"], "rank": p["rank"], "claimed_at": None})

    def _arcade_user(self, req):
        uid = self.uid_of(req)
        return (uid, None) if uid is not None else (None, err("not_logged_in"))

    def _arcade_start(self, req):
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        game = (req.json() or {}).get("p_game")
        if game not in self.ARCADE_GAMES:
            return err("arcade_game_invalid")
        with self.lock:
            now = self.server_time()
            for r in self.arcade_runs.values():
                if r["user_id"] == uid and r["status"] == "open" and r["started_at"] < now - 7200:
                    r.update(status="void", reason="timeout")
            if sum(1 for r in self.arcade_runs.values() if r["user_id"] == uid and r["game"] == game
                   and r["started_at"] > now - 3600) >= self.ARCADE_START_LIMIT:
                return err("arcade_busy")
            rid = len(self.arcade_runs) + 1
            self.arcade_runs[rid] = {"id": rid, "user_id": uid, "game": game, "started_at": now, "ended_at": None,
                                     "seconds": None, "score": None, "counts": None, "gems": 0,
                                     "week": self.arcade_week(0), "status": "open", "reason": None}
        return 200, {"run_id": rid, "started_at": iso(now)}

    def _arcade_finish(self, req):
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        b = req.json() or {}
        score, counts = b.get("p_score"), b.get("p_counts")
        if isinstance(score, bool) or not isinstance(score, int):
            score = None
        with self.lock:
            run = self.arcade_runs.get(b.get("p_run_id"))
            if run is None or run["user_id"] != uid or run["status"] != "open":
                return err("arcade_run_invalid")
            now = self.server_time()
            secs = now - run["started_at"]
            if secs > 7200 or run["game"] not in self.ARCADE_GAMES:
                return err("arcade_run_invalid")
            cfg = self.arcade_cfg()
            why = getattr(self, f"arcade_check_{run['game']}")(score, counts, secs, cfg["games"][run["game"]])
            st = "done" if why is None else "rejected"
            cur = self.arcade_week(0)
            # 판 보석 없음 (20261231000001_arcade_no_gems.sql, 이슈 #162): 보석 0, arcade_daily 를 쓰지 않음, runs_today 를 더함
            run.update(ended_at=now, seconds=round(secs, 1), score=max(score or 0, 0),
                       counts=counts if isinstance(counts, dict) else None, gems=0, week=cur, status=st, reason=why)
            mine = [r["score"] for r in self.arcade_runs.values() if r["user_id"] == uid and r["game"] == run["game"]
                    and r["week"] == cur and r["status"] == "done"]
            rk = next((x[3] for x in self.arcade_ranked(run["game"], cur) if x[0] == uid), None)
            return 200, {"gems": 0, "score": run["score"], "best": max(mine) if mine else None, "rank": rk,
                         "cap_left": 0, "status": st, "runs_today": self.quest_arcade_today(uid)}

    def _arcade_board(self, req):
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        game = (req.json() or {}).get("p_game")
        if game not in self.ARCADE_GAMES:
            return err("arcade_game_invalid")
        with self.lock:
            self.arcade_settle(game)
            cur = self.arcade_week(0)
            ranked = self.arcade_ranked(game, cur)
            mine = next((x for x in ranked if x[0] == uid), None)
            best = [r["score"] for r in self.arcade_runs.values() if r["user_id"] == uid and r["game"] == game
                    and r["week"] == cur and r["status"] == "done"]

            def nick(u):
                return ((self.users.get(u) or {}).get("profile") or {}).get("nickname")
            k = self.arcade_weeks.get((game, self.arcade_week(1)))
            last = None
            if k and k["winner"] is not None and nick(k["winner"]) is not None:
                last = {"nickname": nick(k["winner"]), "score": k["top_score"]}
            podium = [{"rank": p["rank"], "nickname": nick(p["user_id"]), "score": p["score"], "gems": p["gems"]}
                      for p in (k or {}).get("podium") or [] if nick(p["user_id"]) is not None]
            ends = datetime.datetime.combine(cur + datetime.timedelta(days=7), datetime.time(),
                                             datetime.timezone(datetime.timedelta(hours=9)))
            return 200, {"week": cur.isoformat(),
                         "top": [{"rank": rk, "nickname": nick(u), "score": sc, "at": iso(at)}
                                 for u, sc, at, rk in ranked[:50] if nick(u) is not None],
                         "me": {"best": max(best), "rank": mine[3] if mine else None} if best else None,
                         "last": last, "last_podium": podium, "ends_at": ends.isoformat()}

    def _arcade_inbox(self, req):
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        with self.lock:
            for g in sorted(self.ARCADE_GAMES):
                self.arcade_settle(g)
            return 200, [{"id": m["id"], "game": m["game"], "week": m["week"].isoformat(), "gems": m["gems"],
                          "rank": m["rank"]}
                         for m in self.arcade_mail if m["user_id"] == uid and m["claimed_at"] is None]

    def _arcade_mailbox(self, req):
        if self.arcade_old:                                     # 예전 서버: 함수가 없음
            return 404, {"code": "PGRST202", "message": "Could not find the function public.arcade_mailbox"}
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        with self.lock:
            for g in sorted(self.ARCADE_GAMES):
                self.arcade_settle(g)
            mine = sorted((m for m in self.arcade_mail if m["user_id"] == uid), key=lambda m: -m["id"])[:30]
            return 200, [{"id": m["id"], "game": m["game"], "week": m["week"].isoformat(), "rank": m["rank"],
                          "gems": m["gems"], "claimed_at": None if m["claimed_at"] is None else iso(m["claimed_at"])}
                         for m in mine]

    def _arcade_claim(self, req):
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        ids = (req.json() or {}).get("p_ids") or []
        with self.lock:
            n = 0
            for m in self.arcade_mail:
                if m["user_id"] == uid and m["id"] in ids and m["claimed_at"] is None:
                    m["claimed_at"] = self.server_time()
                    n += 1
            return 200, n

    # ----- 운영 우편 (supabase/migrations/20261222000000_mail.sql 흉내) -----
    def add_ops_mail(self, uids, title="점검 보상", body="", gems=0, coins=0, expires_at=None, to_all=False, by=None, items=None,
                     system=False):
        """운영 우편 하나를 uids 에게 넣음 (관리자 보내기 없이). 우편 번호. system 이면 서버가 보낸 우편(환영 우편,
        20261226000000_welcome_mail.sql: 보낸 관리자 없음) -> mail_inbox 의 sender 가 'SYSTEM'"""
        with self.lock:
            mid = max(self.ops_mail, default=0) + 1
            self.ops_mail[mid] = {"id": mid, "title": title, "body": body, "gems": gems, "coins": coins, "to_all": to_all,
                                  "created_at": self.server_time() + mid * 0.001, "expires_at": expires_at, "by": by,
                                  "items": list(items or []), "system": system}
            for u in dict.fromkeys(uids):
                self.ops_box.append({"mail_id": mid, "user_id": u, "claimed_at": None})
            return mid

    def _log_events(self, req):
        """log_events: 로그인한 사람, 1~20줄, 줄 모양 검사(틀리면 통째로 game_log_invalid), (사용자, cid) 는 한 번만, 24시간 상한"""
        from ssalmeok.net.game_log import row_problem
        rows = (req.json() or {}).get("p_rows")
        self.log_calls.append(len(rows) if isinstance(rows, list) else 0)
        if self.log_old:
            return 404, {"code": "PGRST202", "message": "Could not find the function public.log_events"}
        if self.log_fail is not None:
            return self.log_fail
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        if not isinstance(rows, list) or not 1 <= len(rows) <= 20 or any(
                row_problem(r) is not None or set(r) - {"cid", "device_id", "app_version", "at", "kind", "data"} for r in rows):
            return err("game_log_invalid")
        with self.lock:
            now = self.server_time()
            used = sum(1 for g in self.log_rows if g["user_id"] == uid and g["created_at"] > now - 86400)
            new = [r for r in rows if not any(g["user_id"] == uid and g["cid"] == r["cid"] for g in self.log_rows)]
            new = list({r["cid"]: r for r in new}.values())
            if used + len(new) > self.log_cap:
                return err("game_log_limit")
            for r in new:
                at = parse_iso(r["at"])
                self.log_rows.append(dict(r, id=len(self.log_rows) + 1, user_id=uid, created_at=now,
                                          at=min(max(at, now - 86400), now + 86400)))
            return 200, len(new)

    def _my_game_log(self, req):
        """my_game_log: 로그인한 사람 자기 줄만, p_kind (null 이면 모두, 모르는 종류는 game_log_invalid), id 내림차순, p_limit 1~200
        (기본 50), p_before 보다 작은 id 만, more"""
        from ssalmeok.net.game_log import ALL_KINDS as KINDS
        b = req.json() or {}
        self.my_log_asks.append(b)
        if self.my_log_old:
            return 404, {"code": "PGRST202", "message": "Could not find the function public.my_game_log"}
        if self.my_log_fail is not None:
            return self.my_log_fail
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        kind = b.get("p_kind", "gacha")
        if kind is not None and kind not in KINDS:
            return err("game_log_invalid")
        limit = min(max(b.get("p_limit") or 50, 1), 200)
        before = b.get("p_before")
        with self.lock:
            rows = sorted((g for g in self.log_rows if g["user_id"] == uid and (kind is None or g["kind"] == kind)
                           and (before is None or g["id"] < before)), key=lambda g: -g["id"])
            page = rows[:limit]
            return 200, {"more": len(rows) > limit, "rows": [
                {"id": g["id"], "cid": g["cid"], "at": iso(g["at"]), "created_at": iso(g["created_at"]), "device_id": g["device_id"],
                 "device_name": next((d.get("p_device_name") for u, d in reversed(self.devices)
                                     if u == uid and d.get("p_device_id") == g["device_id"]), None),
                 "app_version": g["app_version"], "kind": g["kind"], "data": g["data"]} for g in page]}

    def _mail_missing(self):
        return 404, {"code": "PGRST202", "message": "Could not find the function public.mail_inbox"}

    def _mail_inbox(self, req):
        if self.mail_old:
            return self._mail_missing()
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        with self.lock:
            for g in sorted(self.ARCADE_GAMES):
                self.arcade_settle(g)
            box = sorted((b for b in self.ops_box if b["user_id"] == uid), key=lambda b: -b["mail_id"])[:30]
            mail = []
            for b in box:
                m = self.ops_mail[b["mail_id"]]
                mail.append({"id": m["id"], "title": m["title"], "body": m["body"], "gems": m["gems"], "coins": m["coins"],
                             "items": m["items"], "sender": "SYSTEM" if m.get("system") else None,
                             "created_at": iso(m["created_at"]),
                             "expires_at": None if m["expires_at"] is None else iso(m["expires_at"]),
                             "claimed_at": None if b["claimed_at"] is None else iso(b["claimed_at"])})
            arc = sorted((m for m in self.arcade_mail if m["user_id"] == uid), key=lambda m: -m["id"])[:30]
            return 200, {"now": iso(self.server_time()), "mail": mail,
                         "arcade": [{"id": m["id"], "game": m["game"], "week": m["week"].isoformat(), "rank": m["rank"],
                                     "gems": m["gems"], "created_at": m.get("created_at"),
                                     "claimed_at": None if m["claimed_at"] is None else iso(m["claimed_at"])}
                                    for m in arc]}

    def _mail_claim(self, req):
        if self.mail_old:
            return self._mail_missing()
        uid, bad = self._arcade_user(req)
        if bad:
            return bad
        ids = (req.json() or {}).get("p_ids") or []
        with self.lock:
            now, n = self.server_time(), 0
            for b in self.ops_box:
                m = self.ops_mail[b["mail_id"]]
                if (b["user_id"] == uid and b["mail_id"] in ids and b["claimed_at"] is None
                        and (m["expires_at"] is None or m["expires_at"] > now)):
                    b["claimed_at"] = now
                    n += 1
            return 200, n

    # ----- 일일 퀘스트·도전과제 (20261231000000_quests.sql) -----
    def drop_quests(self):
        """퀘스트 함수가 없는 예전 서버 흉내 (404)"""
        for name in ("quest_config", "quest_state", "quest_claim", "quest_ack", "admin_set_quests"):
            self.srv.routes.pop(("POST", f"/rest/v1/rpc/{name}"), None)

    def quest_today(self):
        return self.kst_date(self.server_time())

    def quest_farm(self, uid):
        save = (self.users.get(uid) or {}).get("save")
        return save.get("farm") if isinstance(save, dict) and isinstance(save.get("farm"), dict) else None

    def quest_arcade_today(self, uid):
        """private.quest_arcade_today: 오늘(한국 날짜) 끝낸 done 판 중 min_seconds 이상"""
        today, need = self.quest_today(), self.arcade_cfg()["min_seconds"]
        return sum(1 for r in self.arcade_runs.values() if r["user_id"] == uid and r["status"] == "done"
                   and r["ended_at"] is not None and self.kst_date(r["ended_at"]) == today and (r["seconds"] or 0) >= need)

    @staticmethod
    def quest_daily_progress(kind, farm, arcade):
        """private.quest_daily_progress (올라온 농장으로)"""
        q = farm.get("quest") if isinstance(farm.get("quest"), dict) else {}
        if kind == "login":
            return 1
        if kind == "arcade":
            return arcade or 0
        if kind == "keys":
            keys = (farm.get("counts") or {}).get("keys", 0) if isinstance(farm.get("counts"), dict) else 0
            return max(keys - (q.get("keys0") or 0), 0)
        n = q.get("n") if isinstance(q.get("n"), dict) else {}
        return max(n.get(kind, 0) or 0, 0)

    @staticmethod
    def quest_ach_progress(kind, farm, hint=None):
        """private.ach_progress: 배경 모음·만렙 찍은 작물 개수는 least(앱 값, 서버가 센 수)"""
        from ssalmeok.core.quest import ach_progress
        p = ach_progress(kind, farm)
        if kind in ("backgrounds", "crop_max") and hint is not None:
            p = min(int(hint), p)
        return p

    def quest_server_progress(self, uid, kind):
        """private.quest_server_progress: 대표(showcases)·친구(friend_rows 에 accepted)·표시(quest_marks) -> 0/1"""
        sc = self.showcases.get(uid) or {}
        if kind == "showcase_animal":
            return 1 if sc.get("animals") else 0
        if kind == "showcase_crop":
            return 1 if sc.get("crop") else 0
        if kind == "frame_set":
            return 1 if sc.get("frame") else 0
        if kind == "friend_first":
            return 1 if any(isinstance(r, dict) and r.get("status") == "accepted" for r in self.friend_rows) else 0
        if kind == "friend_visit":
            return 1 if (uid, "friend_visit") in self.quest_marks else 0
        return 0

    @staticmethod
    def quest_merge_items(items):
        """quest_claim 의 물건 합치기: 같은 (종류, id) 는 한 줄, 동물은 수를 더해 100마리씩 나눔, 스킨·효과·테두리는 1"""
        order, total = [], {}
        for it in items:
            key = (it["kind"], it["id"])
            if key not in total:
                order.append(key)
                total[key] = 0
            total[key] = total[key] + it["n"] if it["kind"] == "animal" else 1
        out = []
        for kind, iid in order:
            t = total[(kind, iid)]
            while t > 0:
                out.append({"kind": kind, "id": iid, "n": min(100, t)})
                t -= 100
        return out

    def quest_set_line(self, qid):
        """private.set_line: 지우지 않은 세트를 도전과제 줄 모양으로 (없으면 None)"""
        s = next((s for s in self.set_rows if s["id"] == qid and not s.get("deleted")), None)
        return dict(s, type="set", step=1, max=1) if s else None

    @staticmethod
    def quest_set_done(farm, line):
        """private.set_owned >= need_count (영구로 가진 것만, 같은 동물은 1개)"""
        cols = {"skin": "skins", "effect": "effects", "frame": "frames"}
        got = sum(1 for it in line["need"] if ((farm.get("animals") or {}).get(it["id"], 0) >= 1 if it["kind"] == "animal"
                                               else it["id"] in (farm.get(cols[it["kind"]]) or [])))
        return 1 if got >= line["count"] else 0

    def quest_seed(self, uid, farm):
        for a in self.quests["achievements"]:
            if a["type"] == "keys":
                self.quest_ach.setdefault((uid, a["id"]), self.quest_ach_progress("keys", farm))

    def _quest_guard(self, req, name):
        self.quest_calls.append((name, self.uid_of(req), req.json()))
        if name in self.quest_fail:
            return None, self.quest_fail[name]
        uid = self.uid_of(req)
        if uid is None and name != "config":
            return None, err("not_logged_in")
        return uid, None

    def _quest_config(self, req):
        _uid, bad = self._quest_guard(req, "config")
        if bad:
            return bad
        if self.sets_old:
            return 200, self.quests
        return 200, dict(self.quests, sets=[{k: v for k, v in s.items() if k not in ("hidden", "deleted")}
                                            for s in self.set_rows if not s.get("hidden") and not s.get("deleted")])

    def _quest_state(self, req):
        uid, bad = self._quest_guard(req, "state")
        if bad:
            return bad
        with self.lock:
            farm, today = self.quest_farm(uid), self.quest_today()
            if farm is not None:
                self.quest_seed(uid, farm)
            return 200, {
                "now": iso(self.server_time()), "day": today.isoformat(),
                "daily": {q: iso(v["claimed_at"]) for (u, q, d), v in self.quest_daily.items() if u == uid and d == today},
                "ach": {a: v for (u, a), v in self.quest_ach.items() if u == uid},
                "arcade_today": self.quest_arcade_today(uid),
                "pending": [dict({"id": g["id"], "gems": g["gems"]}, **({"items": g["items"]} if g.get("items") else {}))
                            for g in self.quest_grants if g["user_id"] == uid and g["delivered_at"] is None],
                **({} if self.quest_items_old else
                   {"progress": {k: self.quest_server_progress(uid, k) for k in SERVER_KINDS}})}

    def _quest_claim(self, req):
        uid, bad = self._quest_guard(req, "claim")
        if bad:
            return bad
        b = req.json() or {}
        prog = b.get("p_progress")
        if prog is not None and not isinstance(prog, dict):
            return err("quest_invalid")
        d_ids = list(dict.fromkeys(x for x in b.get("p_daily") or [] if x is not None))
        a_ids = list(dict.fromkeys(x for x in b.get("p_ach") or [] if x is not None))
        if len(d_ids) + len(a_ids) > 64:
            return err("quest_invalid")
        if self.quest_stage_old and "p_all" in b:
            return 404, {"code": "PGRST202", "message": "Could not find the function public.quest_claim"}
        whole = self.quest_stage_old or b.get("p_all") is True   # 20261231000010_quest_stage.sql: 아니면 과제마다 한 단계
        with self.lock:
            farm, today = self.quest_farm(uid), self.quest_today()
            if farm is None:
                return err("quest_no_save")
            if d_ids and (farm.get("quest") or {}).get("day") != today.isoformat():
                return err("quest_day")
            self.quest_seed(uid, farm)
            total, done, refused, d_got, a_got, items = 0, [], [], [], {}, []
            for qid in d_ids:
                line = next((x for x in self.quests["daily"] if x["id"] == qid), None)
                if line is None:
                    refused.append({"id": qid, "why": "unknown"})
                elif line.get("hidden"):
                    refused.append({"id": qid, "why": "hidden"})
                elif (uid, qid, today) in self.quest_daily:
                    refused.append({"id": qid, "why": "claimed"})
                elif self.quest_daily_progress(line["type"], farm, self.quest_arcade_today(uid)) < line["target"]:
                    refused.append({"id": qid, "why": "not_done"})
                else:
                    self.quest_daily[(uid, qid, today)] = {"gems": line["gems"], "grant_id": None,
                                                          "claimed_at": self.server_time()}
                    total += line["gems"]
                    d_got.append(qid)
                    done.append(qid)
            for qid in a_ids:
                line = next((x for x in self.quests["achievements"] if x["id"] == qid), None) or self.quest_set_line(qid)
                if line is None:
                    refused.append({"id": qid, "why": "unknown"})
                    continue
                if line.get("hidden"):
                    refused.append({"id": qid, "why": "hidden"})
                    continue
                hint = prog.get(qid) if isinstance(prog, dict) and isinstance(prog.get(qid), (int, float)) else None
                if line["type"] == "set":
                    p = self.quest_set_done(farm, line)
                elif line["type"] in SERVER_KINDS:
                    p = self.quest_server_progress(uid, line["type"])
                else:
                    p = self.quest_ach_progress(line["type"], farm, hint)
                cur = self.quest_ach.setdefault((uid, qid), 0)
                step, mx = line["step"], line.get("max")
                have, top = cur // step, p // step
                if mx is not None:
                    have, top = min(have, mx), min(top, mx)
                ready = max(top - have, 0)
                if ready == 0:
                    refused.append({"id": qid, "why": "claimed" if mx is not None and have >= mx else "not_done"})
                    continue
                if not whole:
                    ready = 1
                new = max(cur, (have + ready) * step)
                self.quest_ach[(uid, qid)] = new
                total += ready * line["gems"]
                items += [dict(it, n=it["n"] * ready) for it in line.get("items") or []]
                a_got[qid] = [cur, new]
                done.append(qid)
            grant = None
            merged = self.quest_merge_items(items)
            if total > 0 or merged:
                gid = len(self.quest_grants) + 1
                self.quest_grants.append({"id": gid, "user_id": uid, "gems": total, "items": merged, "delivered_at": None,
                                          "detail": {"day": today.isoformat(), "daily": d_got, "ach": a_got}})
                for qid in d_got:
                    self.quest_daily[(uid, qid, today)]["grant_id"] = gid
                grant = {"id": gid, "gems": total}
                if merged:
                    grant["items"] = merged
            return 200, {"grant": grant, "done": done, "refused": refused}

    def _quest_ack(self, req):
        uid, bad = self._quest_guard(req, "ack")
        if bad:
            return bad
        ids = (req.json() or {}).get("p_ids") or []
        with self.lock:
            n = 0
            for g in self.quest_grants:
                if g["user_id"] == uid and g["id"] in ids and g["delivered_at"] is None:
                    g["delivered_at"] = self.server_time()
                    n += 1
            return 200, n

    def _friend_farm(self, req):
        """friend_farm: self.farms 에 넣은 사람만 (아니면 not_friend). showcase_old 가 아니면 20261230000000_showcase.sql 처럼
        동물은 대표(지금도 가진 것) 또는 앞 5마리, 대표를 정했으면 showcase 칸 (작물은 그 사람 서버 기록에 있을 때만, 레벨과 같이).
        회차 prestige 칸은 예전 앱을 위해 서버가 계속 주지만 프레스티지를 없앴으므로 늘 0 (이 앱은 읽지 않음).
        농장 카드 칸(keys_all·crop_count 등, 20270101000020_friend_card.sql)은 self.farms 에 넣은 그대로 (넣지 않으면 예전 서버).
        테두리 frame 칸(20270101000030_frame.sql)은 frame_old 가 아니면 고른 테두리 중 그 사람 서버 기록 frames 에 있는 것.
        strangers 에 넣은 사람(친구 아님)은 지금 전체 순위 1~5위일 때만 (20270101000091_top_farm.sql, top_farm_old 면 늘 not_friend),
        친구 농장 구경 표시는 친구 농장일 때만"""
        other = (req.json() or {}).get("other")
        if other not in self.farms:
            return err("not_friend")
        uid = self.uid_of(req)
        friend = other not in self.strangers
        if other != uid and not friend and (self.top_farm_old or not self.in_top_ranks(other)):
            return err("not_friend")
        if uid is not None and other != uid and friend:     # 20270101000040_quest_items.sql: 친구 농장을 본 표시
            self.quest_marks.add((uid, "friend_visit"))
        data = self.farms[other]
        if self.showcase_old or not isinstance(data, dict):
            return 200, data
        owned = [a for a in data.get("animals") or []]
        out = dict(data)
        sc = self.showcases.get(other)
        pick = [a for a in sc["animals"] if a in owned] if sc else []
        out["animals"] = pick or owned[:5]
        if sc is None:
            out["showcase"] = None
        else:
            farm = ((self.users.get(other) or {}).get("save") or {}).get("farm") or {}
            st = next((c for c in farm.get("crops") or [] if isinstance(c, dict) and c.get("id") == sc["crop"]), None)
            out["showcase"] = {"crop": sc["crop"] if st else None, "crop_level": st.get("level") if st else None,
                               "animals": pick}
        if not self.frame_old:
            farm = ((self.users.get(other) or {}).get("save") or {}).get("farm") or {}
            fid = (sc or {}).get("frame")
            out["frame"] = fid if fid and fid in (farm.get("frames") or []) else None
        out.setdefault("prestige", 0)
        return 200, out

    def in_top_ranks(self, uid, n=5):
        """private.in_top_ranks 흉내: 누적 전체 순위(leaders)나 이번 기간 전체 순위(period_rows 의 global, back 0)에서 n 위 안"""
        lists = [self.leaders] + [self.period_rows.get(("global", p, 0), []) for p in ("day", "week", "month")]
        return any(isinstance(r, dict) and r.get("user_id") == uid and isinstance(r.get("rank"), int) and 1 <= r["rank"] <= n
                   for rows in lists for r in rows)

    def _showcase_user(self, req):
        if self.showcase_old:
            return None, (404, {"code": "PGRST202", "message": "Could not find the function public.my_showcase"})
        uid = self.uid_of(req)
        if uid is None:
            return None, err("not_logged_in")
        if not (self.users.get(uid) or {}).get("profile"):
            return None, err("no_profile")
        return uid, None

    def _my_showcase(self, req):
        uid, bad = self._showcase_user(req)
        if bad:
            return bad
        sc = self.showcases.get(uid)
        out = {"crop": sc["crop"], "animals": list(sc["animals"])} if sc else {"crop": None, "animals": []}
        if not self.frame_old:
            out["frame"] = (sc or {}).get("frame")
        return 200, out

    def _set_showcase(self, req):
        """set_showcase: 모양(5마리까지, 겹침 없음, id 모양, 작물 1~40자) -> 내 서버 기록(saves.farm)에 있는지 -> 저장. 모두 비면 지움.
        테두리 p_frame(20270101000030_frame.sql): 보내지 않으면 저장된 것 그대로, '' 이면 없음, 그 밖에는 서버 기록 frames 에 있어야 함.
        showcases 줄에는 테두리가 있을 때만 "frame" 을 넣음 (테두리를 모르는 테스트가 줄을 그대로 비교하게)"""
        uid, bad = self._showcase_user(req)
        if bad:
            return bad
        b = req.json() or {}
        if self.frame_old and "p_frame" in b:
            return 404, {"code": "PGRST202", "message": "Could not find the function public.set_showcase(p_animals, p_crop, p_frame)"}
        crop, animals = b.get("p_crop") or None, list(b.get("p_animals") or [])
        call = {"crop": crop, "animals": animals}
        if "p_frame" in b:
            call["frame"] = b["p_frame"]
        self.showcase_calls.append(call)
        sent = b.get("p_frame")
        if (len(animals) > 5 or len(set(animals)) != len(animals)
                or any(not isinstance(a, str) or not re.fullmatch(r"[a-z0-9_]{1,32}", a) for a in animals)
                or (crop is not None and (len(crop) > 40 or not crop.strip()))
                or (sent not in (None, "") and not (isinstance(sent, str) and re.fullmatch(r"[a-z0-9_]{1,32}", sent)))):
            return err("showcase_invalid")
        frame = (self.showcases.get(uid) or {}).get("frame") if sent is None else (sent or None)
        tail = {} if self.frame_old else {"frame": frame}
        if crop is None and not animals and frame is None:
            self.showcases.pop(uid, None)
            return 200, {"crop": None, "animals": [], **tail}
        farm = ((self.users.get(uid) or {}).get("save") or {}).get("farm") or {}
        have = farm.get("animals") or {}
        if any(not isinstance(have.get(a), int) or have.get(a) < 1 for a in animals):
            return err("showcase_not_owned")
        if crop is not None and not any(isinstance(c, dict) and c.get("id") == crop for c in farm.get("crops") or []):
            return err("showcase_not_owned")
        if sent and sent not in (farm.get("frames") or []):
            return err("showcase_not_owned")
        self.showcases[uid] = {"crop": crop, "animals": animals, **({"frame": frame} if frame else {})}
        return 200, {"crop": crop, "animals": animals, **tail}

    def _find(self, req):
        q = (req.json() or {}).get("query", "").lower()
        # 진짜 서버(find_profiles)처럼 나도 포함: 나를 빼는 것은 앱(Social.find_profiles)의 일. 최대 20명 (순서는 넣은 순서)
        rows = [{"user_id": uid, "nickname": u["profile"]["nickname"], "role": u["profile"]["role"]}
                for uid, u in self.users.items()
                if u["profile"] and q and u["profile"]["nickname"].lower().startswith(q.strip())]
        return 200, rows[:20]

    def _set_role(self, req):
        b = req.json() or {}
        if self.users.get(self.uid_of(req), {}).get("profile", {}).get("role") != "owner":
            return err("not_owner")
        prof = self.users[b["target"]]["profile"]
        prof["role"] = b["new_role"]
        return 200, prof


def browser_return(pending_or_port, code):
    """브라우저 대신 로그인 콜백 주소를 엽니다"""
    port = getattr(pending_or_port, "port", pending_or_port)
    url = f"http://127.0.0.1:{port}/callback?{code}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
