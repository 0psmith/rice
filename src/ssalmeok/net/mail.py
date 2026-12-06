"""쌀먹 - 우편함 통신 (화면과 무관, Qt 없음). 운영 우편(관리자가 보낸 보석·코인·물건·글, 이슈 #69)과 오락실 주간 보상을
한 목록으로 읽고 받습니다. 우편함 흐름(ui/arcade.py 의 ArcadeService)과 관리 창 '우편' 탭(ui/windows/admin.py)이 씁니다.
서버 약속 (supabase/migrations/20261222000000_mail.sql, 설계 docs/plans/2026-12-06-운영-우편.md):
- mail_inbox() -> {"now", "mail": [{id, title, body, gems, coins, items, sender, created_at, expires_at, claimed_at}] (최근 30),
  sender 는 서버가 보낸 우편(환영 우편 등, 보낸 관리자 없음)이면 'SYSTEM', 관리자가 보냈으면 null
  (20261226000000_welcome_mail.sql 이 더한 칸, 그 전 서버에는 없음),
  "arcade": [{id, game, week, rank, gems, created_at, claimed_at}] (최근 30)}. 오락실은 끝난 주를 먼저 정산.
  이 함수가 없는 예전 서버(404 / PGRST202)면 net.arcade.Arcade.mailbox (오락실만).
- mail_claim(p_ids) -> 이번에 받음으로 바꾼 수 (내 것, 받지 않음, 기한이 없거나 지나지 않은 것만). 오락실은 arcade_claim.
- 관리(관리자·주인): admin_mail_recipients(p_nicknames, p_all) -> {"count", "missing"},
  admin_send_mail(p_title, p_body, p_gems, p_coins, p_nicknames, p_all, p_expires_at, p_items) -> {"id", "recipients"},
  admin_mail_list() -> [{id, title, body, gems, coins, items, to_all, recipients, claimed, created_at, expires_at, by}] (최근 30).
목록의 줄은 모두 같은 모양으로 정리합니다 (clean_mailbox):
  {"kind": "arcade" / "ops", "id": 서버 번호, "key": 농장 arcade.claimed 에 적는 번호 (오락실은 id, 운영 우편은 MAIL_KEY_BASE + id),
   "created_at", "claimed_at", "expires_at": epoch 초 또는 None, "gems", "coins": 0 이상 정수,
   "items": 물건 [{"kind", "id", "n"}] (오락실은 []), 오락실은 "game", "week", "rank",
   운영 우편은 "title", "body", "sender" (보낸 이 글자 또는 None)}. 최근 것이 위.
서버 오류 이름은 ADMIN_MESSAGES 의 한국어로 바꿔 AdminApiError 로, 앱에서 먼저 걸러낸 값은 AdminError 로 올립니다."""
import datetime
import re

from ssalmeok.core.balance.arcade import (MAIL_ITEM_KINDS, MAIL_ITEM_N_MAX, MAIL_ITEM_NO_ID, MAIL_ITEM_ONE, MAIL_ITEMS_MAX,
                                          MAIL_KEY_BASE)
from ssalmeok.net import policy as P
from ssalmeok.net.admin import AdminApiError, AdminError, admin_message
from ssalmeok.net.arcade import Arcade, _first, _whole, clean_inbox
from ssalmeok.net.client import ApiError, AuthError

ARCADE, OPS = "arcade", "ops"   # 우편 종류
TITLE_MAX = 40                  # 제목 글자 수 (서버와 같음)
SENDER_MAX = 20                 # 보낸 이 글자 수 (서버는 'SYSTEM' 또는 null 만 줌)
BODY_MAX = 500                  # 글 글자 수
GEMS_MAX = 1000                 # 우편 하나의 보석
COINS_MAX = 10_000_000          # 우편 하나의 코인
NAMES_MAX = 100                 # 한 번에 보낼 닉네임 수
EXPIRY_MIN = 10 * 60            # 기한은 지금(서버 시각)부터 이만큼 뒤부터
EXPIRY_MAX = 365 * 24 * 3600    # 그리고 이만큼 안
LIST_MAX = 30                   # 서버가 주는 줄 수 (종류마다)
KST = datetime.timezone(datetime.timedelta(hours=9))
_SPLIT = re.compile(r"[,\n\r]+")
_ITEM_ID = re.compile(r"^[a-z0-9_]{1,32}$")
_TRIM = " \t\r\n　"


def item_problem(it):
    """물건 한 줄이 서버 규칙(private.mail_items_ok)과 앱 규칙에 맞는지: 맞으면 None, 아니면 까닭 글자 (관리 창 검사용)"""
    if not isinstance(it, dict) or set(it) != {"kind", "id", "n"}:
        return "shape"
    kind, id, n = it["kind"], it["id"], it["n"]
    if kind not in MAIL_ITEM_KINDS:
        return "kind"
    if not isinstance(id, str) or (id != "" if kind in MAIL_ITEM_NO_ID else not _ITEM_ID.match(id)):
        return "id"
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= (1 if kind in MAIL_ITEM_ONE else MAIL_ITEM_N_MAX):
        return "n"
    return None


def clean_items(v):
    """서버가 준 물건 목록 -> 규칙에 맞는 줄만 [{"kind", "id", "n"}] (최대 MAIL_ITEMS_MAX 줄). 한 번만 의미가 있는 종류는 n 을 1로"""
    out = []
    for it in v if isinstance(v, list) else []:
        if not isinstance(it, dict):
            continue
        it = {"kind": it.get("kind"), "id": it.get("id"), "n": it.get("n")}
        if it["kind"] in MAIL_ITEM_ONE and isinstance(it["n"], int) and not isinstance(it["n"], bool) and it["n"] >= 1:
            it["n"] = 1
        if item_problem(it) is None:
            out.append(it)
    return out[:MAIL_ITEMS_MAX]


def _text(v, limit):
    return v[:limit] if isinstance(v, str) else ""


def _week_end(week):
    """오락실 주(월요일 날짜 글자)가 끝나 정산되는 때 (다음 월요일 0시 한국 시각, epoch 초). 서버가 created_at 을 주지 않을 때 차례에만 씀"""
    try:
        d = datetime.date.fromisoformat(week or "")
    except (TypeError, ValueError):
        return None
    return datetime.datetime.combine(d + datetime.timedelta(days=7), datetime.time(), KST).timestamp()


def clean_arcade_rows(rows):
    """오락실 줄 -> 우편함 줄 모양 (net.arcade.clean_inbox 에 kind·key·created_at·expires_at·coins 를 더함)"""
    out = []
    raw = {r.get("id"): r for r in rows if isinstance(r, dict)} if isinstance(rows, list) else {}
    for r in clean_inbox(rows):
        made = P.parse_time((raw.get(r["id"]) or {}).get("created_at"))
        out.append(dict(r, kind=ARCADE, key=r["id"], created_at=made if made is not None else _week_end(r["week"]),
                        expires_at=None, coins=0, items=[]))
    return out


def clean_ops_rows(rows):
    """운영 우편 줄 정리: id 가 1 이상 정수이고 제목이 있는 줄만. 보석·코인은 범위 안으로 (넘으면 가장 큰 값)"""
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        rid = _whole(r.get("id"), 0, 1)
        title = _text(r.get("title"), TITLE_MAX).strip()
        if not rid or not title:
            continue
        out.append({"kind": OPS, "id": rid, "key": MAIL_KEY_BASE + rid, "title": title,
                    "body": _text(r.get("body"), BODY_MAX), "sender": _text(r.get("sender"), SENDER_MAX).strip() or None,
                    "gems": min(_whole(r.get("gems")), GEMS_MAX),
                    "coins": min(_whole(r.get("coins")), COINS_MAX), "items": clean_items(r.get("items")),
                    "created_at": P.parse_time(r.get("created_at")),
                    "expires_at": P.parse_time(r.get("expires_at")), "claimed_at": P.parse_time(r.get("claimed_at"))})
    return out


def sort_mail(rows):
    """최근 것이 위: 만든 때(모르면 0), 같으면 운영 우편이 위, 그다음 번호가 큰 것"""
    return sorted(rows, key=lambda m: (m.get("created_at") or 0, m["kind"] == OPS, m["id"]), reverse=True)


def clean_mailbox(d):
    """mail_inbox 결과 -> {"now": 서버 시각(epoch 초) 또는 None, "mail": 두 종류를 합친 줄 (최근 것이 위)}"""
    d = _first(d)
    d = d if isinstance(d, dict) else {}
    return {"now": P.parse_time(d.get("now")),
            "mail": sort_mail(clean_ops_rows(d.get("mail")) + clean_arcade_rows(d.get("arcade")))}


def has_reward(row):
    """받으면 농장에 무엇이 더해지는 우편인지 (보석·코인·물건이 있음). 글만 있는 운영 우편은 False"""
    return bool(row.get("gems") or row.get("coins") or row.get("items"))


def expired(row, now):
    """기한이 지났는지 (now: 서버 시각 추정값, epoch 초). 기한이 없으면 False"""
    at = row.get("expires_at")
    return at is not None and now is not None and now >= at


# ---------- 관리: 보낼 값 ----------
def parse_names(text):
    """받는 사람 칸 글 -> 닉네임 목록 (쉼표·줄바꿈으로 나눔, 앞뒤 공백을 빼고 빈 것은 버림, 대소문자만 다른 것은 처음 것만)"""
    out, seen = [], set()
    for part in _SPLIT.split(text or ""):
        name = part.strip(_TRIM)
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out


def send_problems(title, body, gems, coins, names, to_all, expires_at, now, items=()):
    """보내기 전 검사 (서버와 같은 규칙) -> 문제 이름 목록 (없으면 []). 이름은 ADMIN_MESSAGES 의 키:
    mail_title (제목 1~40자), mail_body (글 500자), mail_reward (보석 0~1000, 코인 0~1000만), mail_items (물건 20줄, 줄마다
    item_problem), mail_to_invalid (받는 사람 없음·100명 넘음),
    mail_expiry_invalid (기한이 지금부터 10분 안쪽이거나 365일 넘음)"""
    out = []
    t = (title or "").strip(_TRIM)
    if not 1 <= len(t) <= TITLE_MAX:
        out.append("mail_title")
    if len((body or "").replace("\r\n", "\n").rstrip(" \t\n")) > BODY_MAX:
        out.append("mail_body")
    if not _in_range(gems, GEMS_MAX) or not _in_range(coins, COINS_MAX):
        out.append("mail_reward")
    items = list(items or [])
    if len(items) > MAIL_ITEMS_MAX or any(item_problem(it) for it in items):
        out.append("mail_items")
    if not to_all and not 1 <= len(names or []) <= NAMES_MAX:
        out.append("mail_to_invalid")
    if expires_at is not None and now is not None and not now + EXPIRY_MIN <= expires_at <= now + EXPIRY_MAX:
        out.append("mail_expiry_invalid")
    return out


def _in_range(v, hi):
    return not isinstance(v, bool) and isinstance(v, int) and 0 <= v <= hi


def clean_recipients(d):
    """admin_mail_recipients 결과 -> {"count": 0 이상 정수, "missing": [닉네임]}"""
    d = _first(d)
    d = d if isinstance(d, dict) else {}
    miss = d.get("missing") if isinstance(d.get("missing"), list) else []
    return {"count": _whole(d.get("count")), "missing": [m for m in miss if isinstance(m, str) and m]}


def clean_sent(d):
    """admin_send_mail 결과 -> {"id": 정수 또는 0, "recipients": 0 이상 정수}"""
    d = _first(d)
    d = d if isinstance(d, dict) else {}
    return {"id": _whole(d.get("id"), 0, 1), "recipients": _whole(d.get("recipients"))}


def clean_sent_list(rows):
    """admin_mail_list 결과 -> [{"id", "title", "body", "gems", "coins", "items", "to_all", "recipients", "claimed",
    "created_at", "expires_at", "by"}] (id 가 없는 줄은 뺌, 받은 수는 받는 사람 수를 넘지 않게)"""
    out = []
    for r in rows if isinstance(rows, list) else []:
        rid = _whole(r.get("id"), 0, 1) if isinstance(r, dict) else 0
        if not rid:
            continue
        recipients = _whole(r.get("recipients"))
        by = r.get("by")
        out.append({"id": rid, "title": _text(r.get("title"), TITLE_MAX), "body": _text(r.get("body"), BODY_MAX),
                    "gems": _whole(r.get("gems")), "coins": _whole(r.get("coins")), "items": clean_items(r.get("items")),
                    "to_all": r.get("to_all") is True,
                    "recipients": recipients, "claimed": min(_whole(r.get("claimed")), recipients),
                    "created_at": P.parse_time(r.get("created_at")), "expires_at": P.parse_time(r.get("expires_at")),
                    "by": by if isinstance(by, str) and by else None})
    return out


def unknown_names(err):
    """mail_unknown_nickname 오류의 detail('a, b') -> ['a', 'b']"""
    details = getattr(err, "details", None)
    return [n.strip() for n in details.split(",") if n.strip()] if isinstance(details, str) else []


class Mailbox:
    """client: net.client.Client, auth: user_id 와 access_token() 을 가진 로그인 상태 (net.auth.Auth)"""

    def __init__(self, client, auth):
        self.client = client
        self.auth = auth
        self.arcade = Arcade(client, auth)

    def _rpc(self, name, args=None):
        self.arcade._need_login()
        try:
            return self.client.rpc(name, args)
        except AuthError:
            raise
        except ApiError as e:
            text = admin_message(e)
            if text:
                raise AdminApiError(e, text) from e
            raise

    def inbox(self):
        """우편함: 운영 우편과 오락실 주간 보상을 합친 줄 (clean_mailbox 의 "mail", 최근 것이 위). 서버 시각도 맞춥니다.
        서버에 mail_inbox 가 없으면(예전 서버) 오락실만 (Arcade.mailbox)"""
        try:
            got = clean_mailbox(self._rpc("mail_inbox"))
        except AuthError:
            raise
        except ApiError as e:
            if not P.missing_function(e):
                raise
            return sort_mail(clean_arcade_rows(self.arcade.mailbox()))
        if got["now"] is not None:
            P.CLOCK.observe(got["now"])
        return got["mail"]

    def claim(self, rows):
        """받음 표시: rows(우편함 줄)를 종류별로 서버에 알림 -> 이번에 받음으로 바뀐 수의 합. 줄이 없으면 서버에 묻지 않고 0"""
        rows = [r for r in rows or [] if isinstance(r, dict)]
        arcade = [r["id"] for r in rows if r.get("kind") == ARCADE]
        ops = sorted({r["id"] for r in rows if r.get("kind") == OPS})
        n = self.arcade.claim(arcade) if arcade else 0
        if ops:
            n += _whole(self._rpc("mail_claim", {"p_ids": ops}))
        return n

    # ----- 관리 (관리자·주인) -----
    def admin_recipients(self, names, to_all=False):
        """받는 사람 확인 (아무것도 쓰지 않음) -> {"count", "missing"}"""
        names = [] if to_all else list(names or [])
        if not to_all and not 1 <= len(names) <= NAMES_MAX:
            raise AdminError("mail_to_invalid")
        return clean_recipients(self._rpc("admin_mail_recipients", {"p_nicknames": names, "p_all": bool(to_all)}))

    def admin_send(self, title, body, gems, coins, names, to_all, expires_at=None, items=()):
        """운영 우편 보내기 -> {"id", "recipients"}. 앱이 먼저 검사해(send_problems) 문제가 있으면 첫 문제로 AdminError.
        모르는 닉네임이 있으면 서버가 아무에게도 보내지 않고 mail_unknown_nickname (화면 글 끝에 그 닉네임들을 붙임)"""
        names = [] if to_all else list(names or [])
        items = [dict(it) for it in items or []]
        bad = send_problems(title, body, gems, coins, names, to_all, expires_at, P.server_now(), items)
        if bad:
            raise AdminError("mail_invalid" if bad[0] in ("mail_title", "mail_body", "mail_reward", "mail_items") else bad[0])
        args = {"p_title": title.strip(_TRIM), "p_body": (body or "").replace("\r\n", "\n").rstrip(" \t\n"),
                "p_gems": gems, "p_coins": coins, "p_nicknames": names, "p_all": bool(to_all),
                "p_expires_at": P.iso_time(expires_at) if expires_at is not None else None, "p_items": items}
        try:
            return clean_sent(self._rpc("admin_send_mail", args))
        except AdminApiError as e:
            missing = unknown_names(e) if e.matches("mail_unknown_nickname") else []
            if missing:                             # 화면 글에 모르는 닉네임을 붙임
                e.args = (f"{e.args[0]} 확인해 주세요: {', '.join(missing)}",)
            raise

    def admin_list(self):
        """최근 보낸 우편 30통 (clean_sent_list 모양, 최근 것이 위)"""
        return clean_sent_list(self._rpc("admin_mail_list"))
