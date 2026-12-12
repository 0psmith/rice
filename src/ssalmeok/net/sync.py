"""쌀먹 - 기록 동기화 (화면과 무관). 판단 규칙은 순수 함수이고, SyncEngine 이 client 로 서버와 주고받습니다.
규칙 (docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md "동기화 규칙"):
- 올리기: 로그인 상태에서 바뀐 것이 있으면 60초마다, 그리고 끌 때 saves 에 upsert 합니다. 화면이 타이머로 부릅니다.
- 한 기기만 쓰기: 다른 기기(device_id 가 다름)가 2분 안에 올렸으면 OTHER_DEVICE ("다른 기기에서 하고 있어요").
  이어 하면(take_over) 서버 기록을 받아 오고, 그 뒤부터 이 기기가 씁니다.
- 켤 때: 마지막 동기화 뒤 바뀐 쪽을 씁니다. 둘 다 바뀌었으면 CONFLICT 로 두 기록 요약을 보여 주고 고르게 합니다.
  고르지 않은 쪽은 저장 폴더에 data.json.sync-<시각>.bak 으로 남깁니다 (불러오기로 다시 쓸 수 있는 모양).
- 처음 로그인(이 기기에서 그 사용자와 동기화한 적 없음): 서버가 비었으면 올리고, 같으면 그대로, 다르면 CONFLICT.
  다만 이 기기 기록이 아직 아무것도 하지 않은 기록(총 입력 0)이면 묻지 않고 받습니다.
- 이 컴퓨터 저장 파일이 앱 밖에서 바뀜(prefer_server, storage/save.py 의 last_load_edited): 서버 기록이 있으면 묻지 않고
  서버 기록을 받습니다 (서버 기록이 기준, 주인 결정 2026-12-05). 서버 기록이 없으면 평소처럼 이 컴퓨터 기록을 올립니다.
- 더 새 버전이 쓴 기록: 서버 행의 app_version 이 이 앱보다 새 버전이면(OUTDATED) 올리지도 받지도 않습니다.
  새 버전에서 생긴 작물·스킨·효과·동물을 이 앱은 몰라서 정리(clean_farm)하며 지워 버리고, 그것을 올리면 모든 기기에서
  산 것이 사라지기 때문입니다. 이 컴퓨터 기록은 그대로 두고, 앱을 업데이트하면(버전이 같거나 더 새 것) 다시 이어집니다.
  올리기 바로 전에는 늘 서버 행의 app_version 을 다시 봅니다 (60초마다 읽는 기기·시각 정보에 같이 읽음).
동기화 상태는 저장 폴더의 sync.json 에 둡니다: {version, device_id, user_id, last_synced_server_updated_at,
last_synced_local_hash}. 올리는 것은 농장 기록(farm)과 총 입력 횟수(total)뿐이고, 창 설정(settings)은 올리지 않습니다.
어떤 키를 눌렀는지는 원래 어디에도 없고, 횟수만 있습니다.

여러 기기에서 같이 치기 (2.5, docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md "변경: 여러 기기에서 같이 치기"):
- 주 기기(MAIN): 서버 기록(saves)의 device_id 인 기기. 농장을 바꾸고(사기·수확·뽑기) 기록을 올리는 것은 주 기기뿐입니다.
  아무것도 치지 않아도 TOUCH_EVERY 초마다 touch_save 로 '켜 있음'(updated_at)을 새로 해, 다른 기기가 꺼진 것으로 보지 않게 합니다.
- 같이 치는 기기(HELPER): 주 기기가 켜 있을 때 켠 다른 기기. 키 입력·클릭 '횟수'만 우편함(press_inbox)에 보냅니다(push).
  우편함 줄은 기기마다 '누적' 횟수이고 서버에서 줄이지 않습니다. 같은 묶음을 다시 보내도 번호(seq)로 한 번만 더합니다.
- 주 기기는 우편함을 읽어 기기마다 어디까지 반영했는지(absorbed)와의 차이만 반영하고(inbox_delta), absorbed 를 기록과
  같은 줄(saves.absorbed)에 같이 올립니다. 반영한 농장과 반영 위치가 한 번에 저장되므로, 응답이 끊기거나 주 기기가
  바뀌는 순간에도 두 번 세거나 잃어버리지 않습니다 (주 기기가 바뀌면 새 주 기기의 반영 위치부터 다시 반영).
- 같이 치는 기기(웹 앱의 폰 흔들기)는 보석도 우편함(press_inbox.gems, 기기마다 누적)에 보낼 수 있습니다. 주 기기는 같은 방식으로
  차이만(inbox_gem_delta) 확률 없이 그대로 더하고, 반영 위치는 saves.absorbed_gems 에 같이 올립니다. PC 앱은 보석을 보내지 않습니다.
  이 칸들이 없는 예전 서버면(없는 칸 오류) 예전 칸 목록으로 다시 읽고, 그 뒤로는 absorbed_gems 를 빼고 올립니다 (old_gems).
- 기록 올리기는 마지막으로 본 서버 시각(updated_at)이 그대로일 때만 합니다(PATCH ... updated_at=eq.). 그 사이 다른 기기가
  썼으면 LeaseLostError 로 멈추고, 화면이 다시 판단합니다 (다른 기기가 주 기기가 됐으면 이 기기는 같이 치기로).
- 밀린 횟수(outbox)는 sync.json 에 남아, 오프라인이거나 갑자기 꺼져도 다음에 보냅니다.
  주 기기의 outbox 는 '이 기기에서 쳤지만 아직 올리지 않은 횟수'이고, 같이 치기로 바뀌면 그대로 우편함으로 보냅니다.

전체 초기화 (이슈 #219, docs/adr/0007-전체-초기화.md, 서버 supabase/migrations/20270101000000_full_reset.sql):
예전 '시즌' 구조를 그대로 쓰고 이름만 초기화로 바꿨습니다(코드의 season 은 초기화 번호).
- 농장마다 초기화 번호(farm["season"])가 있고, 올릴 때 saves.season 칸에도 같이 씁니다. 서버는 지금 번호보다 작은 번호로 올리면
  'season_changed'(detail = 지금 번호)로 거절합니다 -> SeasonChangedError. 화면은 켤 때 판단(check_start)을 다시 합니다.
- 관리자가 전체 초기화(admin_full_reset)를 하면 서버가 번호를 올리고 모든 서버 기록(saves)을 새 농장({"season": 새 번호})으로 바꿉니다.
- check_start 는 지금 번호(current_season)를 같이 읽어, 이 컴퓨터 기록이나 서버 기록이 지난 번호면 새 농장
  (core.farm.season_reset, 아무것도 남기지 않음)으로 바꿔 판단합니다 (season_plan). 무엇이 바뀌었는지(local_changed 등)는 바꾸기 전 기록으로 봅니다.
  지난 번호의 기록은 남길 것이 없으므로 고르기(CONFLICT)로 묻지 않습니다: 이 컴퓨터 기록이 지난 번호면 서버 기록을 받고,
  서버 기록이 지난 번호면 올립니다. 이 컴퓨터 기록을 초기화할 때는 화면이 먼저 data.json.season-<번호>.bak 을 남깁니다
  (season_backup, 덮어쓰지 않음).
- 다만 이 기기에서 이 계정과 맞춘 적이 없고 서버에도 기록이 없으면(새 계정 첫 올리기) 이 컴퓨터 기록을 초기화하지 않고
  번호만 지금 번호로 바꿉니다 (초기화 뒤 로그인 전에 혼자 하던 새 사용자의 기록을 지우지 않게. 초기화가 서버 기록을 지우지 않고
  새 농장으로 바꾸므로 서버 기록이 없으면 정말로 처음 올리는 계정입니다).
- 다른 기기가 주 기기이거나(OTHER_DEVICE) 더 새 버전 기록(OUTDATED)이면 번호는 건드리지 않습니다 (주 기기가 바꿈).
- 번호를 모르는 서버(함수가 없음)면 예전처럼 동작하고 saves.season 칸도 보내지 않습니다."""
import datetime
import hashlib
import json
import os
import platform
import threading
import time
import uuid
from dataclasses import dataclass

from ssalmeok.core.balance.levels import level_of
from ssalmeok.core.farm import (clean_farm_report, default_field, fit_counts, fit_field, fit_life, fit_quest, fit_table,
                                new_arcade, new_basket, new_counts, new_life, season_of, season_reset)
from ssalmeok.core.game import REMOTE_MAX_CLICKS, REMOTE_MAX_GEMS, REMOTE_MAX_PRESSES
from ssalmeok.net.client import ApiError, AuthError, NetError, OnlineError, eq
from ssalmeok.net.game import current_season
from ssalmeok.storage.save import build_export, write_season_backup
from ssalmeok.update.version import VERSION, is_newer

STATE_NAME = "sync.json"
STATE_VERSION = 1
BACKUP_PREFIX = "data.json.sync-"
UPLOAD_EVERY = 60               # 바뀐 것이 있으면 이 간격(초)으로 올림
LEASE_SECS = 120                # 다른 기기가 이 시간 안에 올렸으면 그 기기가 쓰는 중으로 봄
TABLE = "saves"
OLD_COLUMNS = "user_id,farm,level,total,app_version,device_id,device_name,updated_at,absorbed"   # 보석 칸이 없는 예전 서버
COLUMNS = OLD_COLUMNS + ",absorbed_gems"
META_COLUMNS = "device_id,device_name,updated_at,app_version"     # 올리기 전 확인용 (가벼운 읽기)
INBOX = "press_inbox"                                           # 같이 치는 기기의 우편함 (기기마다 누적 횟수)
INBOX_OLD_COLUMNS = "device_id,device_name,presses,clicks,updated_at"
INBOX_COLUMNS = INBOX_OLD_COLUMNS + ",gems"

# 여러 기기에서 같이 치기
MAIN, HELPER = "main", "helper"         # 이 기기의 역할 (sync.json 의 role)
PUSH_EVERY = 10                         # 같이 치는 기기: 밀린 횟수가 있으면 이 간격(초)으로 보냄
PRESENCE_EVERY = 60                     # 같이 치는 기기: 밀린 것이 없어도 이 간격으로 0 을 보내 '같이 치는 중'을 알림
MIRROR_EVERY = 20                       # 같이 치는 기기: 서버 기록(공유 농장)을 받아 화면을 맞추는 간격
ABSORB_EVERY = 10                       # 주 기기: 같이 치는 기기가 있을 때 우편함을 읽는 간격
ABSORB_IDLE_EVERY = 30                  # 주 기기: 같이 치는 기기가 없을 때 우편함을 읽는 간격
TOUCH_EVERY = 30                        # 주 기기: 올리지 않은 채 이만큼 지나면 '켜 있음'만 새로 함 (LEASE_SECS 보다 충분히 짧게)
MIRROR_LIVE_EVERY = 120                 # 같이 치는 기기: saves 실시간 알림이 살아 있을 때의 mirror 간격 (알림이 오면 바로, ADR 0006)
ABSORB_LIVE_EVERY = 120                 # 주 기기: press_inbox 실시간 알림이 살아 있을 때의 우편함 읽기 간격
PUSH_MAX_PRESSES = 200_000              # 한 번에 보내는 키 입력 상한 (서버 push_presses 와 같음)
PUSH_MAX_CLICKS = 20_000                # 한 번에 보내는 클릭 상한 (서버와 같음)
PUSH_MAX_GEMS = 100                     # 한 번에 보내는 흔들기 보석 상한 (서버 push_presses 의 p_gems 와 같음. PC 앱은 보석을 보내지 않고 웹이 씀)
ABSORBED_MAX = 20                       # 반영 위치를 기억하는 기기 수 상한 (서버 우편함도 한 사람당 20줄)

UPLOAD, DOWNLOAD, CONFLICT, NOTHING, OTHER_DEVICE = "upload", "download", "conflict", "nothing", "other_device"
OUTDATED = "outdated"                   # 서버 기록을 더 새 버전이 썼음: 올리지도 받지도 않음
LOCAL, SERVER = "local", "server"       # 충돌에서 고른 쪽
_FETCH = object()                       # upload(checked=...) 를 주지 않음: 올리기 전에 서버 행을 새로 읽음
STALE = "season_stale"                  # season_plan 이 바꾼 서버 행 표시: 원래 지난(또는 다른) 초기화 번호의 기록이라 받으면 다시 올림


class LeaseLostError(OnlineError):
    """기록을 올리려는데 마지막으로 본 뒤 다른 기기가 서버 기록을 썼어요 (다른 기기가 주 기기가 됐을 수 있음). 올리지 않았습니다."""

    def __init__(self):
        super().__init__("다른 기기가 먼저 기록을 저장했어요. 잠시 뒤 다시 맞춰요.")


class ServerNewerError(OnlineError):
    """서버 기록을 이 앱보다 새 버전이 썼어요. 올리거나 받으면 새 버전에서 산 것이 지워지므로 멈춥니다.
    version: 서버 기록을 쓴 버전"""

    def __init__(self, version):
        super().__init__(f"다른 기기에서 더 새 버전(v{version})으로 저장한 기록이 있어요. 쌀먹을 업데이트해 주세요.")
        self.version = version


class SeasonChangedError(OnlineError):
    """관리자가 전체 초기화를 해 서버가 지난 번호의 기록 올리기를 거절함 ('season_changed', 번호가 더 크면 'season_invalid').
    season: 서버의 지금 초기화 번호 (모르면 None). 화면은 켤 때 판단을 다시 해 새 농장으로 바꿔 올립니다."""

    def __init__(self, season=None, invalid=False):
        super().__init__("기록이 초기화됐어요. 새 농장으로 바꿔서 다시 올릴게요.")
        self.season = season
        self.invalid = invalid


@dataclass
class Decision:
    """할 일. action: UPLOAD / DOWNLOAD / CONFLICT / NOTHING / OTHER_DEVICE / OUTDATED.
    local / server: 기록 요약 (CONFLICT 때 화면이 보여 줌), device_name: OTHER_DEVICE 일 때 그 기기 이름,
    server_version: OUTDATED 일 때 서버 기록을 쓴 (더 새) 버전
    전체 초기화 (season_plan 이 채움, 초기화 번호를 모르면 기본값):
    record: 올리거나 이 컴퓨터에 둘 (total, farm) - 지금 번호로 바꾼 것. None 이면 이 컴퓨터 기록 그대로
    moved: record 가 이 컴퓨터 기록과 달라짐 (화면이 이 컴퓨터 기록을 record 로 바꿔야 함)
    local_reset: 이 컴퓨터 기록이 지난 번호라 새 농장으로 초기화함 (old_season: 그 번호, 화면이 백업을 남김)
    stale: 서버 기록이 지난(다른) 번호였음 (받은 기록도 초기화된 것, 받으면 다시 올림)
    season: 서버의 지금 초기화 번호 (모르면 0). backup: 화면이 남긴 초기화 전 기록 백업 경로"""
    action: str
    local: dict = None
    server: dict = None
    device_name: str = ""
    server_version: str = ""
    record: tuple = None
    moved: bool = False
    local_reset: bool = False
    old_season: int = 0
    stale: bool = False
    season: int = 0
    backup: str = ""


# ---------- 순수 규칙 ----------
def normalize(total, farm):
    """비교·해시용으로 정리한 (total, farm). 서버(jsonb)를 거치며 바뀔 수 있는 모양(키 순서, 숫자 표기)을 맞춥니다."""
    try:
        total = max(0, int(total))
    except (TypeError, ValueError, OverflowError):
        total = 0
    farm, _ = clean_farm_report(farm if isinstance(farm, dict) else {})
    farm["exp"] = max(farm["exp"], total)
    fit_counts(farm, total)                     # 평생 횟수: keys 는 total 이상 (Game 과 같은 규칙)
    fit_life(farm)                              # 평생 누적: 동물은 가진 수 이상 (Game 과 같은 규칙)
    fit_quest(farm)                             # 퀘스트 진행도: 평생 표시는 지금 농장에서 (Game 과 같은 규칙)
    fit_table(farm)                             # 레벨디자인 v1 기록이면 v2 로 옮김 (Game 과 같은 규칙, 이슈 #153)
    fit_field(farm)                             # 밭: 회수한 작물은 빼고, 없으면 기본값 (Game 과 같은 규칙, 이슈 #217)
    return total, farm


def _fresh_quest(farm):
    """quest 항목이 없던 기록을 읽었을 때의 quest (fit_quest 가 지금 농장에서 채운 값)"""
    bare = {k: v for k, v in farm.items() if k != "quest"}
    return fit_quest(bare)


def record_hash(total, farm):
    """기록(total, farm)의 sha256. 같은 내용이면 어느 기기·서버를 거쳐도 같은 값.
    평생 횟수(counts)가 '항목이 없던 기록을 읽은 값'(keys = total, clicks = 0)이면 해시에 넣지 않습니다:
    counts 를 모르는 예전 앱이 만든 해시(sync.json)·서버 기록과 같게 보여, 업데이트만 했는데 바뀐 것으로 보지 않게.
    오락실 셈(arcade)도 비어 있으면(기본값) 같은 까닭으로 넣지 않습니다. 게임별 셈(by_game)은 게임이 늘 때마다 모양이 달라지고
    (예전 기록은 word_rain 으로 채움) 하루 안에서만 뜻이 있으므로 해시에서 뺍니다.
    바구니(basket)도 빈 기본값(처음 칸, 담긴 것 없음)이면 넣지 않습니다 (업데이트만 한 기록이 예전 해시와 같게).
    평생 누적(life)도 '항목이 없던 기록을 읽은 값'(수확·코인·보석 0, 동물은 지금 가진 수 그대로)이면 넣지 않습니다.
    진행 중인 부스트(boosts)도 비어 있으면 넣지 않습니다 (끝나는 시각이라 시간이 지나도 값은 그대로).
    레벨디자인 표 판 번호(table)는 넣지 않습니다: normalize 가 예전 기록을 지금 표로 옮기고 번호를 적으므로 늘 같은 값이고,
    옮기며 회수·환불한 것이 없으면 예전 앱이 만든 해시와 같게 봅니다 (업데이트만 했는데 바뀐 것으로 보지 않게).
    퀘스트 진행도(quest)도 '항목이 없던 기록을 읽은 값'(아직 센 날이 없음 day "", 평생 표시는 지금 농장에서 나온 것뿐)이면 넣지 않습니다.
    기간제 스킨·효과(rent)도 비어 있으면 넣지 않습니다 (끝나는 시각이라 시간이 지나도 값은 그대로).
    밭(field)도 '항목이 없던 기록을 읽은 값'(가진 작물 중 표 순서로 앞의 6개, default_field)이면 넣지 않습니다.
    받은 테두리(frames)도 비어 있으면 넣지 않습니다 (이슈 #222)."""
    total, farm = normalize(total, farm)
    if farm["counts"] == dict(new_counts(), keys=total):
        del farm["counts"]
    farm["arcade"] = {k: v for k, v in farm["arcade"].items() if k != "by_game"}
    if farm["arcade"] == {k: v for k, v in new_arcade().items() if k != "by_game"}:      # 오락실 셈도 같은 까닭: 비어 있으면 (항목을 모르는 예전 앱과) 같게 봄
        del farm["arcade"]
    if farm["basket"] == new_basket():          # 바구니도 같은 까닭: 빈 기본값이면 (항목을 모르는 예전 앱과) 같게 봄
        del farm["basket"]
    if farm["life"] == dict(new_life(), animals=dict(farm["animals"])):    # 평생 누적도 같은 까닭
        del farm["life"]
    if not farm["boosts"]:                      # 부스트도 같은 까닭: 비어 있으면 (항목을 모르는 예전 앱과) 같게 봄
        del farm["boosts"]
    if farm["quest"] == _fresh_quest(farm):     # 퀘스트 진행도도 같은 까닭
        del farm["quest"]
    if not any(farm["rent"].values()):          # 기간제 스킨·효과도 같은 까닭: 비어 있으면 (항목을 모르는 예전 앱과) 같게 봄
        del farm["rent"]
    if farm["field"] == default_field(farm):    # 밭도 같은 까닭: 기본값이면 (항목을 모르는 예전 앱과) 같게 봄
        del farm["field"]
    if not farm["frames"]:                      # 테두리도 같은 까닭: 비어 있으면 (항목을 모르는 예전 앱과) 같게 봄
        del farm["frames"]
    farm.pop("table", None)                     # 표 판 번호: normalize 뒤에는 늘 지금 판이라 뜻이 없음 (예전 앱 해시와 같게)
    text = json.dumps({"total": total, "farm": farm}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def summary(total, farm, when=None):
    """고르기 화면에 보여 줄 요약: {level, coins, gems, animals(가진 종류 수), basket(바구니에 담긴 수), total, time}.
    바구니에 팔지 않은 값이 클 수 있어 코인만 보고 고르지 않게 담긴 수도 같이 보여 줍니다."""
    total, farm = normalize(total, farm)
    return {"level": level_of(farm["exp"]), "coins": farm["coins"], "gems": farm["gems"],
            "animals": len(farm["animals"]),
            "basket": sum(sum(e["n"].values()) for e in farm["basket"]["crops"].values()),
            "total": total, "time": when}


def parse_time(text):
    """서버 시각(ISO 8601, 예: 2026-12-04T01:02:03.123456+00:00) -> 벽시계 초. 읽지 못하면 None"""
    if not isinstance(text, str) or not text:
        return None
    try:
        t = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return t.timestamp()


def same_time(a, b):
    """서버 시각 두 개가 같은 때인지 (글자가 같거나, 읽어서 같은 시각). 하나라도 읽지 못하면 다름"""
    if isinstance(a, str) and a and a == b:
        return True
    ta, tb = parse_time(a), parse_time(b)
    return ta is not None and tb is not None and abs(ta - tb) < 1e-6


def claimed_keys(farm):
    """농장에 적힌 받은 우편·주간 보상 번호 (farm 'arcade' 'claimed', 모양이 이상하면 빈 목록)"""
    arcade = farm.get("arcade") if isinstance(farm, dict) else None
    keys = arcade.get("claimed") if isinstance(arcade, dict) else None
    return sorted({k for k in keys if isinstance(k, int) and not isinstance(k, bool)}) if isinstance(keys, list) else []


def other_device_active(meta, device_id, now, lease=LEASE_SECS):
    """서버 기록을 다른 기기가 lease 초 안에 올렸으면 True"""
    if not isinstance(meta, dict) or not meta.get("device_id") or meta.get("device_id") == device_id:
        return False
    t = parse_time(meta.get("updated_at"))
    return t is not None and now - t < lease


def server_newer(row, app_version=VERSION):
    """서버 행(전체든 기기·시각만이든)의 app_version 이 app_version 보다 새 버전이면 그 버전 글자 (앞의 v 는 뺌), 아니면 ''.
    버전이 없거나 버전 모양이 아니면 새 버전으로 보지 않습니다."""
    v = row.get("app_version") if isinstance(row, dict) else None
    if not isinstance(v, str):                  # 서버 칸은 글자(text): 다른 모양이면 버전으로 보지 않음
        return ""
    v = v.strip()
    return v.lstrip("vV") if v and is_newer(v, app_version) else ""


def decide_start(state, local_total, local_farm, server, device_id, user_id, now, local_time=None,
                 app_version=VERSION, prefer_server=False):
    """켤 때(또는 로그인 직후) 할 일. state: sync.json 내용(dict), server: saves 행(없으면 None).
    app_version: 이 앱 버전 (서버 기록이 더 새 버전이면 OUTDATED: 올리지도 받지도 않음).
    prefer_server: 이 컴퓨터 저장 파일이 앱 밖에서 바뀌었음. 서버 기록이 있고 다르면 묻지 않고 DOWNLOAD
    (OUTDATED / OTHER_DEVICE 는 평소대로: 어느 쪽도 이 컴퓨터 기록을 올리지 않음)."""
    local_hash = record_hash(local_total, local_farm)
    local_sum = summary(local_total, local_farm, local_time)
    if not server:
        return Decision(UPLOAD, local_sum)
    server_sum = summary(server.get("total"), server.get("farm"), server.get("updated_at"))
    newer = server_newer(server, app_version)
    if newer:                                   # 같은 내용처럼 보여도: 정리하며 모르는 것을 뺀 비교라 믿을 수 없음
        return Decision(OUTDATED, local_sum, server_sum, server_version=newer)
    if other_device_active(server, device_id, now):
        return Decision(OTHER_DEVICE, local_sum, server_sum, str(server.get("device_name") or ""))
    server_hash = record_hash(server.get("total"), server.get("farm"))
    if server_hash == local_hash:
        return Decision(NOTHING, local_sum, server_sum)
    if prefer_server:
        return Decision(DOWNLOAD, local_sum, server_sum)
    known = state.get("user_id") == user_id and state.get("last_synced_local_hash")
    if not known:                               # 이 기기에서 이 사용자와 처음
        if local_sum["total"] == 0:
            return Decision(DOWNLOAD, local_sum, server_sum)
        return Decision(CONFLICT, local_sum, server_sum)
    base = state.get("last_synced_local_hash")
    local_changed = local_hash != base
    server_changed = (server.get("updated_at") != state.get("last_synced_server_updated_at")
                      and server_hash != base)
    if local_changed and server_changed:
        return Decision(CONFLICT, local_sum, server_sum)
    if server_changed:
        return Decision(DOWNLOAD, local_sum, server_sum)
    if local_changed:
        return Decision(UPLOAD, local_sum, server_sum)
    return Decision(NOTHING, local_sum, server_sum)


def to_season(total, farm, season):
    """(total, farm) 을 초기화 번호 season 의 기록으로: (total, farm, 초기화했는지).
    지난 번호면 새 농장((0, season_reset)), 번호가 더 크면(서버 번호가 되돌아감) 번호만 맞추고, 같으면 정리만.
    지난 번호여도 초기화해서 잃는 것이 없는 기록(새로 시작한 기록)은 초기화로 치지 않고 번호만 바꿉니다 (백업·안내를 하지 않게)."""
    total, farm = normalize(total, farm)
    cur = season_of(farm)
    if cur < season:
        moved = dict(farm, season=season)
        fresh = season_reset(farm, season)
        if record_hash(0, fresh) == record_hash(total, moved):
            return total, moved, False
        return 0, fresh, True
    if cur > season:
        farm = dict(farm, season=season)
    return total, farm, False


def server_in_season(server, season):
    """서버 행을 초기화 번호 season 의 것으로 바꾼 복사본 (번호가 달랐으면 STALE 표시). server 가 없으면 그대로"""
    if not server:
        return server
    farm = server.get("farm")
    old = season_of(farm if isinstance(farm, dict) else {})
    if old == season:
        return server
    total, farm, _ = to_season(server.get("total"), farm, season)
    return dict(server, total=total, farm=farm, **{STALE: True})


def season_plan(d, state, local_total, local_farm, server, season, user_id):
    """켤 때 판단(decide_start 결과 d, 바꾸기 전 기록으로 낸 것)을 지금 초기화 번호 season 에 맞춥니다: (Decision, 서버 행).
    - OUTDATED / OTHER_DEVICE 는 그대로 (번호는 주 기기·새 버전이 바꿈).
    - 이 컴퓨터 기록과 서버 행을 지금 번호의 것으로 바꾸고(to_season / server_in_season), 무엇을 할지는 d 를 따르되
      지난 번호의 기록은 새 농장이 되어 남길 것이 없으므로:
      서버 행이 지난 번호(STALE)면 NOTHING·CONFLICT 는 UPLOAD (서버 기록도 지금 번호로),
      이 컴퓨터 기록만 지난 번호면 CONFLICT·UPLOAD·NOTHING 은 DOWNLOAD (지금 번호의 서버 기록이 이김, 초기화 뒤 다른 기기에서 친 것을 덮지 않게).
    - 새 계정 첫 올리기(이 기기에서 맞춘 적 없음, 서버 기록 없음)면 이 컴퓨터 기록은 초기화하지 않고 번호만 바꿉니다.
    - local_reset 은 초기화로 실제로 잃는 것이 있을 때만 True (그때만 화면이 백업을 남기고 안내함)."""
    if not season or d.action in (OUTDATED, OTHER_DEVICE):
        return d, server
    known = state.get("user_id") == user_id and state.get("last_synced_local_hash")
    total, farm = normalize(local_total, local_farm)
    old = season_of(farm)
    first = server is None and not known
    if first:
        rec, reset = (total, dict(farm, season=season)), False
    else:
        n_total, n_farm, reset = to_season(total, farm, season)    # 초기화해도 잃는 것이 없는 기록이면 번호만 (reset False)
        rec = (n_total, n_farm)
    srv = server_in_season(server, season)
    stale = bool(srv and srv.get(STALE))
    action = d.action
    if stale:
        if action in (NOTHING, CONFLICT):
            action = UPLOAD
    elif srv and old < season and not first and action in (CONFLICT, UPLOAD, NOTHING):
        action = DOWNLOAD
    local_sum = summary(*rec, d.local.get("time") if d.local else None)
    server_sum = summary(srv.get("total"), srv.get("farm"), srv.get("updated_at")) if srv else d.server
    out = Decision(action, local_sum, server_sum, d.device_name, d.server_version, record=rec,
                   moved=record_hash(*rec) != record_hash(total, farm), local_reset=reset,
                   old_season=old if reset else 0, stale=stale, season=season)
    return out, srv


def decide_periodic(state, local_total, local_farm, meta, device_id, user_id, now, app_version=VERSION):
    """켜 있는 동안(60초마다, 끌 때) 할 일. meta: 서버 행의 {device_id, device_name, updated_at, app_version} (없으면 None).
    서버 기록을 더 새 버전이 썼으면 OUTDATED (올리지 않음).
    서버가 마지막 동기화 뒤 다른 기기 때문에 바뀌었으면 덮어쓰지 않고 OTHER_DEVICE(2분 안) / CONFLICT 를 돌려줍니다.
    CONFLICT 이면 화면은 decide_start 처럼 전체 기록을 받아 고르게 합니다 (check_start)."""
    newer = server_newer(meta, app_version)
    if newer:
        return Decision(OUTDATED, server_version=newer)
    if state.get("user_id") != user_id or not state.get("last_synced_local_hash"):
        return Decision(CONFLICT) if meta else Decision(UPLOAD)
    if meta and meta.get("updated_at") != state.get("last_synced_server_updated_at"):
        if meta.get("device_id") != device_id:
            if other_device_active(meta, device_id, now):
                return Decision(OTHER_DEVICE, device_name=str(meta.get("device_name") or ""))
            return Decision(CONFLICT)
    if record_hash(local_total, local_farm) != state.get("last_synced_local_hash"):
        return Decision(UPLOAD)
    if not meta:                                # 서버 기록이 지워졌음 (계정 초기화 등): 다시 올림
        return Decision(UPLOAD)
    return Decision(NOTHING)


def due(last_upload, now, every=UPLOAD_EVERY):
    """마지막으로 올린 뒤 every 초가 지났는지 (last_upload 가 None 이면 True)"""
    return last_upload is None or now - last_upload >= every


# ---------- 순수 규칙: 여러 기기에서 같이 치기 ----------
def _count(v):
    """서버·파일에서 읽은 횟수 (음수·이상한 값은 0)"""
    if isinstance(v, bool):
        return 0
    try:
        return max(0, int(v))
    except (TypeError, ValueError, OverflowError):
        return 0


def clean_absorbed(value):
    """반영 위치 {기기 id: {"presses": n, "clicks": m}} 를 정리합니다 (모양이 틀린 칸은 버리고, 기기는 ABSORBED_MAX 개까지)."""
    out = {}
    if not isinstance(value, dict):
        return out
    for dev, v in value.items():
        if not isinstance(dev, str) or not dev or len(dev) > 100 or not isinstance(v, dict):
            continue
        out[dev] = {"presses": _count(v.get("presses")), "clicks": _count(v.get("clicks"))}
    if len(out) > ABSORBED_MAX:                 # 큰 것(오래 같이 친 기기)부터 남김
        keep = sorted(out, key=lambda d: (out[d]["presses"], out[d]["clicks"], d), reverse=True)[:ABSORBED_MAX]
        out = {d: out[d] for d in sorted(keep)}
    return out


def inbox_delta(rows, absorbed, max_presses=REMOTE_MAX_PRESSES, max_clicks=REMOTE_MAX_CLICKS):
    """주 기기가 이번에 반영할 양. rows: 우편함 줄(기기마다 누적 presses·clicks), absorbed: 지금까지 반영한 위치.
    (키 입력, 클릭, 새 반영 위치) 를 돌려줍니다.
    - 누적이 반영 위치보다 작으면(서버 줄이 지워졌다 새로 생김) 그 기기는 처음부터 셉니다.
    - 한 번에 max_presses / max_clicks 까지만 반영하고, 나머지는 반영 위치를 덜 옮겨 다음 번에 반영합니다.
    - 우편함에 없는 기기의 반영 위치는 지웁니다 (줄이 지워진 기기)."""
    old = clean_absorbed(absorbed)
    new = {}
    tp = tc = 0
    seen = [r for r in (rows or []) if isinstance(r, dict) and isinstance(r.get("device_id"), str) and r["device_id"]]
    for r in sorted(seen, key=lambda r: r["device_id"]):
        dev = r["device_id"]
        cur_p, cur_c = _count(r.get("presses")), _count(r.get("clicks"))
        a = old.get(dev, {"presses": 0, "clicks": 0})
        restarted = cur_p < a["presses"] or cur_c < a["clicks"]
        bp, bc = (0, 0) if restarted else (a["presses"], a["clicks"])
        dp = min(cur_p - bp, max_presses - tp)
        dc = min(cur_c - bc, max_clicks - tc)
        new[dev] = {"presses": bp + dp, "clicks": bc + dc}
        tp += dp
        tc += dc
    return tp, tc, clean_absorbed(new)


def clean_absorbed_gems(value):
    """보석 반영 위치 {기기 id: n} 를 정리합니다 (모양이 틀린 칸은 버리고, 기기는 ABSORBED_MAX 개까지 큰 것부터)."""
    out = {}
    if not isinstance(value, dict):
        return out
    for dev, v in value.items():
        if not isinstance(dev, str) or not dev or len(dev) > 100 or isinstance(v, (dict, list)):
            continue
        out[dev] = _count(v)
    if len(out) > ABSORBED_MAX:
        keep = sorted(out, key=lambda d: (out[d], d), reverse=True)[:ABSORBED_MAX]
        out = {d: out[d] for d in sorted(keep)}
    return out


def inbox_gem_delta(rows, absorbed_gems, max_gems=REMOTE_MAX_GEMS):
    """주 기기가 이번에 더할 보석. rows: 우편함 줄(기기마다 누적 gems, 칸이 없으면 0), absorbed_gems: 지금까지 반영한 위치.
    (보석, 새 반영 위치) 를 돌려줍니다. 규칙은 inbox_delta 와 같음: 누적이 줄면 처음부터, 한 번에 max_gems 까지
    (나머지는 위치를 덜 옮겨 다음 번에), 우편함에 없는 기기의 위치는 지움."""
    old = clean_absorbed_gems(absorbed_gems)
    new = {}
    total = 0
    seen = [r for r in (rows or []) if isinstance(r, dict) and isinstance(r.get("device_id"), str) and r["device_id"]]
    for r in sorted(seen, key=lambda r: r["device_id"]):
        dev = r["device_id"]
        cur = _count(r.get("gems"))
        base = old.get(dev, 0)
        if cur < base:
            base = 0
        d = min(cur - base, max_gems - total)
        new[dev] = base + d
        total += d
    return total, clean_absorbed_gems(new)


def old_gem_columns(e):
    """예전 서버라 보석 칸(saves.absorbed_gems, press_inbox.gems)이 없다는 오류인지 (PostgREST 42703 / PGRST204 / PGRST100).
    다른 칸 오류나 검사 오류(23514 등)는 아님: 예전 서버로 잘못 보면 반영 위치를 빼고 올려 두 번 셀 수 있음"""
    if not isinstance(e, ApiError):
        return False
    text = f"{e.message} {e.details or ''}".lower()
    return e.code in ("42703", "PGRST204", "PGRST100") and "gems" in text


def active_devices(rows, device_id, now, lease=LEASE_SECS):
    """우편함 줄 중 lease 초 안에 보낸 다른 기기의 이름 목록 (같이 치는 중인 기기, 이름순)"""
    names = []
    for r in rows or []:
        if not isinstance(r, dict) or r.get("device_id") in (None, "", device_id):
            continue
        t = parse_time(r.get("updated_at"))
        if t is not None and now - t < lease:
            names.append(str(r.get("device_name") or "이름 모름"))
    return sorted(names)


def absorbed_of(row, device_id):
    """서버 기록 행의 반영 위치 중 이 기기 것 {"presses", "clicks"}"""
    a = clean_absorbed(row.get("absorbed") if isinstance(row, dict) else None)
    return a.get(device_id, {"presses": 0, "clicks": 0})


# ---------- 파일 ----------
def _atomic_write(path, text):
    tmp = path + ".tmp"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _free_name(base):
    name, i = base, 0
    while os.path.exists(name):
        i += 1
        name = f"{base}-{i}"
    return name


def load_state(save_dir):
    """sync.json (없거나 깨졌으면 빈 상태). device_id 가 없으면 새로 만들어 저장합니다 (기기마다 한 번)."""
    path = os.path.join(save_dir, STATE_NAME)
    try:
        with open(path, "r", encoding="utf-8") as f:
            st = json.load(f)
        if not isinstance(st, dict):
            st = {}
    except (OSError, ValueError):
        st = {}
    if not isinstance(st.get("device_id"), str) or not st["device_id"]:
        st = {"device_id": str(uuid.uuid4())}
        save_state(save_dir, st)
    st["version"] = STATE_VERSION
    return st


def save_state(save_dir, state):
    state = dict(state, version=STATE_VERSION)
    try:
        _atomic_write(os.path.join(save_dir, STATE_NAME), json.dumps(state, ensure_ascii=False, indent=1))
        return True
    except OSError:
        return False


def write_backup(save_dir, total, farm, settings=None, label="", now=None):
    """고르지 않은 기록을 저장 폴더에 data.json.sync-<시각>[-<label>].bak 으로 남깁니다 (설정의 '불러오기'로 다시 쓸 수 있는
    내보내기 모양, 창 위치 같은 컴퓨터별 설정은 뺌). 남긴 경로"""
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    name = f"{BACKUP_PREFIX}{stamp}" + (f"-{label}" if label else "") + ".bak"
    path = _free_name(os.path.join(save_dir, name))
    _atomic_write(path, json.dumps(build_export(total, settings or {}, farm), ensure_ascii=False, indent=1))
    return path


# ---------- 엔진 ----------
class SyncEngine:
    """로그인한 사용자 한 명의 기록 동기화. 네트워크를 쓰므로 화면은 스레드에서 부릅니다.
    auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth). save_dir: 저장 폴더 (sync.json, .bak 을 둠).
    device_name: 다른 기기에 보여 줄 이 기기 이름 (기본은 컴퓨터 이름). clock: 벽시계 (테스트용).
    sync.json 내용(state)은 화면 스레드(키 입력 횟수 세기)와 일 스레드가 같이 고치므로 늘 self._lock 안에서 고치고 씁니다."""

    def __init__(self, client, auth, save_dir, device_name=None, clock=time.time, app_version=VERSION):
        self.client = client
        self.auth = auth
        self.save_dir = save_dir
        self.device_name = device_name or platform.node() or "이 컴퓨터"
        self.clock = clock
        self.app_version = app_version
        self._lock = threading.RLock()
        self.state = load_state(save_dir)
        self.last_upload = None             # 마지막으로 올린 시각 (due 판단용)
        self.last_touch = None              # 마지막으로 '켜 있음'을 새로 한 시각
        self.season = None                  # 서버의 지금 초기화 번호 (fetch_season / 거절 응답으로 앎, 모르면 None)
        self.old_gems = False               # 서버에 보석 칸(absorbed_gems, 우편함 gems)이 없음 (예전 서버, 한 번 알면 기억)
        self._saved_outbox = self._outbox_key()

    @property
    def device_id(self):
        return self.state["device_id"]

    def _user(self):
        uid = self.auth.user_id
        if not uid or self.auth.access_token() is None:
            raise AuthError(401, "not_authenticated", "not_authenticated")
        return uid

    def _save(self):
        """sync.json 쓰기 (self._lock 을 잡은 채로 부름)"""
        save_state(self.save_dir, self.state)
        self._saved_outbox = self._outbox_key()

    # ----- 같이 치기: 역할과 밀린 횟수 (화면 스레드에서도 부름) -----
    @property
    def role(self):
        with self._lock:
            return HELPER if self.state.get("role") == HELPER else MAIN

    def _box(self, key):
        b = self.state.get(key)
        return {"presses": _count(b.get("presses")), "clicks": _count(b.get("clicks"))} if isinstance(b, dict) else \
            {"presses": 0, "clicks": 0}

    def _outbox_key(self):
        with self._lock:
            return (tuple(self._box("outbox").values()), json.dumps(self.state.get("inflight"), sort_keys=True))

    def count(self, presses=0, clicks=0):
        """이 기기에서 친 횟수를 밀린 횟수(outbox)에 더합니다 (파일에는 persist 때 씀). 키를 칠 때마다 부르므로 가볍게."""
        if presses <= 0 and clicks <= 0:
            return
        with self._lock:
            b = self._box("outbox")
            b["presses"] += max(0, int(presses))
            b["clicks"] += max(0, int(clicks))
            self.state["outbox"] = b

    def unsent(self):
        """아직 서버에 닿지 않은 횟수 (키 입력, 클릭): 밀린 것 + 보내는 중(응답을 못 받은 것)"""
        with self._lock:
            b = self._box("outbox")
            fl = self.state.get("inflight") if isinstance(self.state.get("inflight"), dict) else {}
            return b["presses"] + _count(fl.get("presses")), b["clicks"] + _count(fl.get("clicks"))

    def _uncount(self, counted):
        """올린 기록에 들어간 횟수만큼 밀린 횟수에서 뺍니다 (올리는 동안 더 친 것은 남김)"""
        if not counted:
            return
        b = self._box("outbox")
        b["presses"] = max(0, b["presses"] - _count(counted[0]))
        b["clicks"] = max(0, b["clicks"] - _count(counted[1]))
        self.state["outbox"] = b

    def _clear_outbox(self):
        self.state["outbox"] = {"presses": 0, "clicks": 0}
        self.state.pop("inflight", None)

    def drop_unsent(self):
        """밀린 횟수를 버립니다 (그 횟수가 이미 들어 있는 이 기기 기록을 통째로 올릴 때)"""
        with self._lock:
            self._clear_outbox()
            self._save()

    def persist(self):
        """밀린 횟수가 바뀌었으면 sync.json 에 씁니다 (몇 초마다·끌 때). 썼으면 True"""
        with self._lock:
            if self._outbox_key() == self._saved_outbox:
                return False
            self._save()
            return True

    def absorbed(self):
        """주 기기: 기기마다 반영한 위치 (복사본)"""
        with self._lock:
            return clean_absorbed(self.state.get("absorbed"))

    def set_absorbed(self, absorbed):
        self.set_positions(absorbed=absorbed)

    def absorbed_gems(self):
        """주 기기: 기기마다 보석을 반영한 위치 (복사본)"""
        with self._lock:
            return clean_absorbed_gems(self.state.get("absorbed_gems"))

    def set_absorbed_gems(self, absorbed_gems):
        self.set_positions(absorbed_gems=absorbed_gems)

    def set_positions(self, absorbed=None, absorbed_gems=None):
        """주 기기: 키 입력·클릭 반영 위치와 보석 반영 위치를 sync.json 에 한 번에 씁니다 (None 인 쪽은 그대로)"""
        with self._lock:
            if absorbed is not None:
                self.state["absorbed"] = clean_absorbed(absorbed)
            if absorbed_gems is not None:
                self.state["absorbed_gems"] = clean_absorbed_gems(absorbed_gems)
            self._save()

    def pending(self, row):
        """같이 치는 기기: 이 기기에서 쳤지만 서버 기록(row)에 아직 들어가지 않은 키 입력 수 (화면에만 더해 보여 줌).
        = (우편함에 보낸 누적 - 주 기기가 row 까지 반영한 위치) + 보내는 중 + 밀린 것"""
        mine = absorbed_of(row, self.device_id)["presses"]
        with self._lock:
            pushed = self._box("pushed")["presses"]
        return max(0, pushed - mine) + self.unsent()[0]

    def _check_owner(self, uid):
        """다른 사용자의 같이 치기 정보(밀린 횟수 등)가 남아 있으면 지움 (다른 계정으로 로그인)"""
        with self._lock:
            if self.state.get("multi_user") not in (None, uid):
                for k in ("role", "outbox", "inflight", "push_seq", "pushed", "absorbed", "absorbed_gems"):
                    self.state.pop(k, None)
            self.state["multi_user"] = uid

    def set_role(self, role):
        uid = self._user()
        self._check_owner(uid)
        with self._lock:
            self.state["role"] = role
            self._save()

    def become_helper(self, total, farm, settings=None):
        """같이 치기로 바뀝니다. 이 기기가 주 기기였고 서버에 올리지 않은 것이 있으면 이 기기 기록을 .bak 으로 남깁니다
        (그 사이 산 것은 주 기기 기록에 없으므로. 친 횟수는 밀린 횟수로 남아 우편함으로 갑니다). 남긴 경로 또는 None"""
        uid = self._user()
        self._check_owner(uid)
        path = None
        with self._lock:
            was = self.state.get("role")
            base = self.state.get("last_synced_local_hash")
        if was != HELPER and total and record_hash(total, farm) != base:
            path = write_backup(self.save_dir, total, farm, settings, "local", self.clock())
        self.set_role(HELPER)
        return path

    # ----- 서버 -----
    def _select_new(self, table, columns, old_columns, filters, **kw):
        """보석 칸을 넣어 읽고, 예전 서버(그 칸이 없음)면 예전 칸으로 다시 읽습니다 (그 뒤로는 바로 예전 칸으로)"""
        if not self.old_gems:
            try:
                return self.client.select(table, columns, filters, **kw)
            except ApiError as e:
                if not old_gem_columns(e):
                    raise
                self.old_gems = True
        return self.client.select(table, old_columns, filters, **kw)

    def fetch_server(self):
        """내 서버 기록 (없으면 None)"""
        rows = self._select_new(TABLE, COLUMNS, OLD_COLUMNS, {"user_id": eq(self._user())}, limit=1)
        return rows[0] if rows else None

    def fetch_meta(self):
        """내 서버 기록의 기기·시각·버전만 (없으면 None)"""
        rows = self.client.select(TABLE, META_COLUMNS, {"user_id": eq(self._user())}, limit=1)
        return rows[0] if rows else None

    def fetch_season(self):
        """서버의 지금 초기화 번호 (self.season 에도 적음). 번호를 모르는 서버·이상한 답이면 지난번에 안 값(없으면 None).
        서버에 닿지 않으면 NetError 그대로."""
        try:
            info = current_season(self.client)
        except NetError:
            raise
        except OnlineError:
            info = None
        if info is not None:
            self.season = info["id"]
        return self.season

    def season_backup(self, old_season, total, farm, settings=None):
        """초기화 전 기록을 저장 폴더에 data.json.season-<번호>.bak 으로 남깁니다 (있으면 -2, -3 ...). 남긴 경로"""
        t, f = normalize(total, farm)
        return write_season_backup(self.save_dir, old_season, t, settings, f)

    def note_season(self, season):
        """초기화 안내를 보여 줄지: 이 번호를 처음 보면 sync.json 에 적고 True, 이미 안내했으면 False"""
        with self._lock:
            if _count(self.state.get("season_notice")) >= season:
                return False
            self.state["season_notice"] = season
            self._save()
            return True

    def fetch_inbox(self):
        """주 기기: 내 우편함 줄 목록 (기기마다 누적 횟수, RLS 로 내 것만)"""
        return self._select_new(INBOX, INBOX_COLUMNS, INBOX_OLD_COLUMNS, {"user_id": eq(self._user())},
                                order="device_id") or []

    # ----- 판단 -----
    def check_start(self, total, farm, local_time=None, prefer_server=False):
        """켤 때·로그인 직후: (Decision, 서버 행). 서버 행은 DOWNLOAD/CONFLICT 처리에 그대로 넘깁니다.
        지금 초기화 번호도 읽어 season_plan 으로 맞춥니다 (그때 서버 행은 지금 번호로 바꾼 복사본일 수 있음).
        prefer_server: decide_start 와 같음 (이 컴퓨터 저장 파일이 앱 밖에서 바뀜)."""
        uid = self._user()
        self._check_owner(uid)
        server = self.fetch_server()
        season = self.fetch_season()
        with self._lock:
            state = dict(self.state)
        d = decide_start(state, total, farm, server, self.device_id, uid, self.clock(), local_time,
                         self.app_version, prefer_server)
        d, server = season_plan(d, state, total, farm, server, season, uid)
        if d.action == NOTHING and server:
            with self._lock:
                self._mark(uid, server.get("updated_at"), record_hash(total, farm), farm)
                self._clear_outbox()        # 서버와 같음: 이 기기에서 친 것은 모두 서버 기록에 있음
                self.state["role"] = MAIN
                self._save()
        return d, server

    def _periodic(self, total, farm):
        uid = self._user()
        meta = self.fetch_meta()
        with self._lock:
            state = dict(self.state)
        d = decide_periodic(state, total, farm, meta, self.device_id, uid, self.clock(), self.app_version)
        return d, meta

    def check_periodic(self, total, farm):
        """60초마다·끌 때: Decision (서버에서는 기기·시각·버전만 읽음)"""
        return self._periodic(total, farm)[0]

    def tick(self, total, farm, force=False, counted=None):
        """화면 타이머가 부르는 한 번: 때가 됐고(force 면 늘) 할 일이 UPLOAD 면 올립니다. 돌려주는 값: Decision
        (UPLOAD 면 올린 뒤의 것, OTHER_DEVICE / CONFLICT / OUTDATED 면 올리지 않았으니 화면이 묻기·알리기).
        counted: 이 기록(total, farm)에 들어 있는 밀린 횟수 (올리면 밀린 횟수에서 뺌). 그 사이 다른 기기가 썼으면 LeaseLostError."""
        if not force and not due(self.last_upload, self.clock()):
            return Decision(NOTHING)
        d, meta = self._periodic(total, farm)
        if d.action == UPLOAD:
            self.upload(total, farm, checked=meta, counted=counted)     # 방금 읽은 행으로 확인 (다시 읽지 않음)
        return d

    def _refuse_newer(self, row):
        """서버 행을 이 앱보다 새 버전이 썼으면 ServerNewerError (올리기·받기 전에 부름)"""
        newer = server_newer(row, self.app_version)
        if newer:
            raise ServerNewerError(newer)

    # ----- 하기 -----
    def upload(self, total, farm, checked=_FETCH, counted=None):
        """이 기기 기록을 서버에 올리고 동기화 상태를 고칩니다. 서버가 돌려준 행.
        checked: 방금 읽은 서버 행(전체 또는 기기·시각·버전, 없으면 None). 주지 않으면 올리기 전에 새로 읽습니다.
        서버 행이 있으면 그 행의 시각(updated_at)이 그대로일 때만 고칩니다 (그 사이 다른 기기가 썼으면 LeaseLostError).
        서버 행이 없으면 새로 넣습니다. 서버 기록을 더 새 버전이 썼으면 올리지 않고 ServerNewerError.
        반영 위치(absorbed, 보석은 absorbed_gems: 예전 서버면 빼고)도 같이 올리고, 이 기기를 주 기기로 적습니다.
        counted: tick 과 같음."""
        uid = self._user()
        if checked is _FETCH:
            checked = self.fetch_meta()
        self._refuse_newer(checked)
        total, farm = normalize(total, farm)
        row = {"user_id": uid, "farm": farm, "level": level_of(farm["exp"]), "total": total,
               "app_version": self.app_version, "device_id": self.device_id, "device_name": self.device_name,
               "absorbed": self.absorbed()}
        if not self.old_gems:
            row["absorbed_gems"] = self.absorbed_gems()
        if self.season is not None or farm["season"] != 1:  # 번호를 아는 서버에만 (예전 서버에는 이 칸이 없음)
            row["season"] = farm["season"]
        try:
            try:
                rows = self._write(uid, row, checked)
            except ApiError as e:
                if "absorbed_gems" not in row or not old_gem_columns(e):
                    raise
                self.old_gems = True                # 예전 서버: 그 칸을 빼고 한 번 더 (실패한 쓰기는 아무것도 바꾸지 않음)
                row.pop("absorbed_gems")
                rows = self._write(uid, row, checked)
        except ApiError as e:
            if e.matches("save_version_older"):     # 확인한 뒤 올리기 전 사이에 새 버전이 씀 (서버 트리거가 막음)
                raise ServerNewerError(str(e.details or "?")) from e
            if e.matches("season_changed", "season_invalid"):     # 전체 초기화가 있었음 (detail = 지금 번호)
                cur = _count(e.details) or None
                if cur:
                    self.season = cur
                raise SeasonChangedError(cur, e.matches("season_invalid")) from e
            raise
        back = rows[0] if isinstance(rows, list) and rows else {}
        with self._lock:
            self._mark(uid, back.get("updated_at"), record_hash(total, farm), farm)
            self._uncount(counted)
            self.state["role"] = MAIN
            self.state["multi_user"] = uid
            self._save()
        self.last_upload = self.clock()
        return back

    def _write(self, uid, row, checked):
        """서버 기록 쓰기: 본 행이 있으면 시각이 그대로일 때만 고치고(아니면 LeaseLostError), 없으면 새로 넣음"""
        seen = checked.get("updated_at") if isinstance(checked, dict) else None
        if seen:
            values = {k: v for k, v in row.items() if k != "user_id"}
            rows = self.client.update(TABLE, values, {"user_id": eq(uid), "updated_at": eq(seen)})
            if not rows:
                raise LeaseLostError()
            return rows
        return self.client.upsert(TABLE, row, on_conflict="user_id")

    def download(self, server=None):
        """서버 기록을 (total, farm) 으로 받아 동기화 상태를 고칩니다. 화면은 Game.replace 와 저장을 합니다.
        server 를 주면 다시 받지 않고 그 행을 씁니다. 서버 기록이 없으면 None.
        반영 위치도 그 기록의 것으로 바꾸고(농장과 반영 위치는 늘 같이 다님), 이 기기에서 밀린 횟수는 지웁니다.
        server 가 season_plan 이 지금 번호로 바꾼 행(STALE)이면 받은 기록을 바로 다시 올려 서버도 지금 번호로 맞춥니다.
        주 기기가 없는 행(device_id 없음: 관리자 전체 초기화가 비움)도 바로 올려 이 기기를 주 기기로 적습니다
        (안 그러면 '켜 있음' 알리기가 늘 실패해 30초마다 다시 판단함)."""
        uid = self._user()
        server = server or self.fetch_server()
        if not server:
            return None
        self._refuse_newer(server)                  # 모르는 것을 지운 채 이 컴퓨터에 쓰지 않음
        total, farm = normalize(server.get("total"), server.get("farm"))
        with self._lock:
            self._mark(uid, server.get("updated_at"), record_hash(total, farm), farm)
            self.state["absorbed"] = clean_absorbed(server.get("absorbed"))
            self.state["absorbed_gems"] = clean_absorbed_gems(server.get("absorbed_gems"))
            self._clear_outbox()
            self._save()
        self.last_upload = self.clock()
        if server.get(STALE) or not server.get("device_id"):
            self.upload(total, farm, checked=server)
        return total, farm

    def resolve(self, choice, total, farm, server, settings=None, counted=None):
        """CONFLICT 에서 고른 쪽으로 맞춥니다. 고르지 않은 쪽은 .bak 으로 남깁니다.
        choice=LOCAL: 서버 기록을 남기고 이 기기 기록을 올림 -> (None, 남긴 경로)
        choice=SERVER: 이 기기 기록을 남기고 서버 기록을 받음 -> ((total, farm), 남긴 경로)
        고르는 사이 더 새 버전이 서버에 썼거나 server 가 더 새 버전의 것이면 아무것도 하지 않고 ServerNewerError."""
        if choice == LOCAL:
            meta = self.fetch_meta()                # 고르는 동안 시간이 지났을 수 있음: 올리기 전에 버전을 다시 봄
            self._refuse_newer(meta)
            if meta and not (server and same_time(meta.get("updated_at"), server.get("updated_at"))):
                # 고르는 사이 서버 기록이 바뀜(다른 기기가 올림): 상자에 보인 것과 다른 기록을 덮지 않음.
                # LeaseLostError 로 켤 때 판단을 다시 해 지금 서버 기록으로 다시 묻거나 같이 치기로 (이슈 #178)
                raise LeaseLostError()
            path = None
            if server:
                s_total, s_farm = normalize(server.get("total"), server.get("farm"))
                path = write_backup(self.save_dir, s_total, s_farm, None, "server", self.clock())
            self.upload(total, farm, checked=meta, counted=counted)
            return None, path
        if choice == SERVER:
            self._refuse_newer(server)
            path = write_backup(self.save_dir, total, farm, settings, "local", self.clock())
            return self.download(server), path
        raise ValueError(f"choice 는 {LOCAL!r} / {SERVER!r} 중 하나예요")

    def take_over(self, total, farm, settings=None, claim=False):
        """다른 기기에서 하던 것을 이 기기에서 이어 합니다: 이 기기 기록을 .bak 으로 남기고 서버 기록을 받습니다.
        claim: 받은 기록(없으면 이 기기 기록)을 바로 이 기기 이름으로 올려 '여기서 하는 중'으로 표시 (같은 읽기로 버전 확인).
        받은 기록 (total, farm) (서버 기록이 없으면 None), 남긴 경로.
        서버 기록을 더 새 버전이 썼으면 아무것도 하지 않고 ServerNewerError."""
        self._user()                                # 로그인 확인 (백업을 만들기 전에)
        server = self.fetch_server()
        self._refuse_newer(server)
        path = write_backup(self.save_dir, total, farm, settings, "local", self.clock())
        got = self.download(server) if server else None
        if claim:
            self.upload(*(got or (total, farm)), checked=server)
        return got, path

    # ----- 같이 치기 -----
    def push(self, max_batches=10, presence=False):
        """밀린 횟수를 우편함에 보냅니다 (같이 치는 기기). 한 번에 PUSH_MAX_* 씩, 응답을 못 받은 묶음은 같은 번호(seq)로
        다시 보내 서버가 한 번만 더하게 합니다. presence: 밀린 것이 없어도 0 을 보내 '같이 치는 중'을 알림.
        보낸 뒤 이 기기의 서버 누적 {"presses", "clicks"}."""
        uid = self._user()
        self._check_owner(uid)
        for _ in range(max_batches):
            with self._lock:
                fl = self.state.get("inflight") if isinstance(self.state.get("inflight"), dict) else None
                if fl is None:
                    b = self._box("outbox")
                    if not (b["presses"] or b["clicks"] or presence):
                        break
                    fl = {"seq": _count(self.state.get("push_seq")) + 1,
                          "presses": min(b["presses"], PUSH_MAX_PRESSES), "clicks": min(b["clicks"], PUSH_MAX_CLICKS)}
                    self._uncount((fl["presses"], fl["clicks"]))
                    self.state["inflight"] = fl
                    self._save()                    # 보내기 전에 적어 둠: 응답 전에 꺼져도 다음에 같은 번호로 다시
                presence = False
                fl = dict(fl)
            res = self.client.rpc("push_presses", {"p_device_id": self.device_id, "p_device_name": self.device_name,
                                                   "p_presses": _count(fl.get("presses")),
                                                   "p_clicks": _count(fl.get("clicks")), "p_seq": _count(fl.get("seq"))})
            res = res if isinstance(res, dict) else {}
            seq = _count(res.get("seq"))
            with self._lock:
                if res.get("applied") is True or (seq and seq == fl["seq"]):     # 더했음 / 지난번에 이미 더했음
                    self.state["push_seq"] = seq or fl["seq"]
                    self.state["pushed"] = {"presses": _count(res.get("presses")), "clicks": _count(res.get("clicks"))}
                    self.state.pop("inflight", None)
                elif seq > fl["seq"]:               # 이 기기 번호가 서버보다 뒤처짐 (sync.json 을 잃음): 번호만 맞춰 다시
                    self.state["push_seq"] = seq
                    self.state["inflight"] = dict(fl, seq=seq + 1)
                else:
                    raise ApiError(200, "bad_push", "응답 모양이 이상해요")
                self._save()
        with self._lock:
            return self._box("pushed")

    def touch(self):
        """주 기기가 '켜 있음'만 새로 합니다 (기록은 그대로). 새 서버 시각, 이 기기가 주 기기가 아니면(다른 기기가 이어 받음) None"""
        uid = self._user()
        t = self.client.rpc("touch_save", {"p_device_id": self.device_id})
        self.last_touch = self.clock()
        if not isinstance(t, str) or not t:
            return None
        with self._lock:
            if self.state.get("user_id") == uid:    # 서버 내용은 그대로이므로 시각 기준점만 옮김
                self.state["last_synced_server_updated_at"] = t
                self._save()
        return t

    def claim(self, server):
        """같이 치던 이 기기가 주 기기가 됩니다: 서버 기록(server, 방금 읽은 전체 행)을 그대로 이 기기 이름으로 올려
        (그 사이 다른 기기가 쓰지 않았을 때만, 아니면 LeaseLostError) '여기가 주 기기'로 적고, 그 기록 (total, farm) 을 돌려줍니다.
        반영 위치도 그 기록의 것을 이어 씁니다. 밀린 횟수는 먼저 push 해 두면 주 기기로서 우편함에서 반영합니다."""
        self._user()
        self._refuse_newer(server)
        total, farm = normalize(server.get("total"), server.get("farm"))
        with self._lock:
            self.state["absorbed"] = clean_absorbed(server.get("absorbed"))
            self.state["absorbed_gems"] = clean_absorbed_gems(server.get("absorbed_gems"))
        self.upload(total, farm, checked=server)
        return total, farm

    def _mark(self, uid, server_updated_at, local_hash, farm=None):
        """동기화 기준점을 고칩니다 (self._lock 을 잡은 채로 부르고, 쓰기는 부른 쪽이 함).
        farm: 서버에 있다고 확인한 농장 (그 농장의 받은 우편 번호를 server_claimed 로 적음, 이슈 #178)"""
        with self._lock:
            self.state.update({"user_id": uid, "last_synced_server_updated_at": server_updated_at,
                               "last_synced_local_hash": local_hash})
            if farm is not None:
                self.state["server_claimed"] = claimed_keys(farm)
            self._save()

    def server_claimed(self):
        """서버 기록에 들어 있다고 확인한 받은 우편·주간 보상 번호 (마지막으로 올리거나 받은 농장의 것, 로그인한 사용자 것만).
        보상이 있는 우편은 그 번호가 여기 들어간 뒤에 서버에 '받음'을 알립니다 (ui/arcade.py, 이슈 #178)."""
        with self._lock:
            if self.state.get("user_id") != self.auth.user_id:
                return set()
            keys = self.state.get("server_claimed")
            return {k for k in keys if isinstance(k, int) and not isinstance(k, bool)} if isinstance(keys, list) else set()

    def forget(self):
        """로그아웃·계정 삭제 뒤: 사용자 기준점과 같이 치기 정보를 지웁니다 (device_id 는 그대로)"""
        with self._lock:
            self.state = {"device_id": self.device_id}
            self._save()
        self.last_upload = None
        self.last_touch = None
