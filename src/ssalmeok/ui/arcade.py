"""쌀먹 Qt - 오락실 판 흐름 (ArcadeService, ctl.arcade). 판 시작 -> 끝 -> 보석 -> 주간 보상 우편함을 여기 한 곳에서 맡습니다.
규칙은 core/arcade (gems_for, clean_config)와 Game.arcade_*, 통신은 net/arcade.py 의 Arcade, 글자는 view/arcade.py 에 있고,
여기서는 순서대로 부르기만 합니다. 통신은 ctl.online.run 으로 스레드에서 하고, 결과는 화면 스레드에서 반영합니다.

판의 모드 (finished 로 보내는 결과 dict 의 "mode", view/arcade.py 의 result_lines 가 읽음):
- server   서버가 점수를 받아 보석을 정함. 더하는 보석은 min(서버 보석, 이 컴퓨터의 오늘 남은 수)
- rejected 서버가 기록으로 인정하지 않음 (보석 0)
- offline  로그인했지만 시작·끝을 서버에 알리지 못함 (끊김, 시간 초과, 잃어버린 답을 다시 보내 arcade_run_invalid 등).
           앱 규칙(gems_for, 하루 상한)으로 한 번만 주고 다시 보내지 않음 (서버의 답을 쓴 적이 없으니 두 번 받을 수 없음)
- local    로그인하지 않음: 서버에 아무것도 쓰지 않고 앱 규칙대로
- helper   같이 치는 기기: 서버를 부르지 않고 보석 0 (농장은 주 기기의 것이라)
- short    판이 min_seconds 보다 짧음 (보석 0). 서버·앱 어느 쪽이든 (rejected·helper 가 아니면) 이것으로 보임
capped 는 하루 상한 때문에 점수만큼 받지 못했을 때 True 입니다.

우편함(우클릭 "우편함" 창): 오락실 주간 보상(1~3등)과 운영 우편(관리자가 보낸 보석·코인·글, 이슈 #69)을 한 목록으로 둡니다.
refresh() 가 (config 면 설정도 받고) 우편함(net.mail.Mailbox.inbox: 받은 것도 포함, 최근 것이 위)을 읽어 mail 에 두고
mail_changed 를 보냅니다. **자동으로 받지 않습니다.** 받을 우편이 새로 생기면 mail_arrived(안내 글)를 한 번.
줄마다 "key" 는 농장 arcade.claimed 에 적는 번호입니다 (오락실은 우편 번호, 운영 우편은 MAIL_KEY_BASE + 우편 번호).
claim(keys) 가 받기: 보상이 있는 줄마다 Controller.arcade_bonus(농장 arcade.claimed 에 번호를 적고 보석·코인을 더해 바로 저장)
-> bonus(안내 글) -> 저장이 된 뒤에만 서버에 '받음'(종류마다 arcade_claim / mail_claim) -> 우편함을 다시 읽음. 중간에 꺼져도
다음 refresh 때 claimed 에 있는데 서버가 아직 안 받은 번호는 보상 없이 '받음'만 다시 알립니다 (두 번 받지도 잃지도 않음).
글만 있는 운영 우편은 농장에 적지 않고 서버에 '받음'만 알립니다. 기한이 지난 운영 우편은 받지 못합니다 (서버 시각 추정값으로 봄).
같이 치는 기기에서 보상이 있는 우편을 받으려 하면 Controller.blocked_now 로 막아 [여기를 주 기기로] 상자가 뜹니다.
확인 간격: 켠 지 ARCADE_FIRST_MS 뒤 한 번, 그 뒤 MAIL_CHECK_MS(1분)마다 우편함만 (로그인했을 때만), 오락실 설정은
CONFIG_EVERY 번째마다(30분) 같이 받습니다. 1분 확인은 서버 함수 하나(mail_inbox)이고, 끝난 주가 없으면 정산 확인은 색인 몇 줄입니다.
실시간 초인종 (ADR 0006, ctl.online.live 의 ui/live.py LiveLink): 'user:<내 id>' 채널의 'mail' 알림(오락실 주간 보상·운영 우편이
들어옴)을 받으면 곧(0~MAIL_BELL_SPREAD_MS) 우편함을 읽고, 채널에 (다시) 들어가면 한 번 읽습니다. 알림이 살아 있는 동안 1분 확인은
MAIL_LIVE_MS(10분)에 한 번만 우편함을 읽습니다(설정 30분은 그대로). 'policy' 알림(관리 창이 오락실 설정을 바꾸면 정책 번호가 오름)을
받으면 곧 설정도 받습니다. 주간 정산은 우편함·순위를 읽을 때 서버가 만들므로, 첫 정산은 누군가 읽을 때(길어도 10분) 생깁니다."""
import time

from PySide6.QtCore import QObject, QTimer, Signal

from ssalmeok.core.arcade import GAME_BY_ID, clean_config, gems_for
from ssalmeok.core.balance.arcade import BONUS_KEYS, CLAIMED_KEEP, CONFIG_RANGES
from ssalmeok.net import policy as net_policy
from ssalmeok.net.mail import ARCADE, COINS_MAX, GEMS_MAX, expired, has_reward
from ssalmeok.ui.live import USER as LIVE_USER
from ssalmeok.ui.live import Bell
from ssalmeok.view.arcade import bonus_text, mail_text, ops_bonus_text, post_text

ARCADE_FIRST_MS = 10_000        # 앱을 켠 뒤 처음 설정·우편함을 확인할 때까지 (Controller.start_arcade)
MAIL_CHECK_MS = 60 * 1000       # 그 뒤 우편함을 다시 확인하는 간격 (운영 우편이 1분 안에 보이게, 이슈 #69)
CONFIG_EVERY = 30               # 우편함 확인 이 번에 한 번 오락실 설정도 받음 (30분마다. 설정 창을 열 때도 받음)
MAIL_LIVE_MS = 10 * 60 * 1000   # 우편 실시간 알림이 살아 있을 때 우편함을 읽는 간격 (알림이 오면 바로)
MAIL_BELL_SPREAD_MS = 3_000     # 우편 알림 뒤 읽기 전 0~이만큼 더 기다림 ('전체' 운영 우편이면 켜 둔 앱이 한순간에 몰리지 않게)
CONFIG_BELL_SPREAD_MS = 8_000   # 정책 알림 뒤 설정을 받기 전 0~이만큼 (ui/theme/consts.POLICY_BELL_SPREAD_MS 와 같은 까닭)

SERVER, REJECTED, OFFLINE, LOCAL, HELPER, SHORT = "server", "rejected", "offline", "local", "helper", "short"


class ArcadeService(QObject):
    changed = Signal()              # 설정(cfg)이 바뀜 (오늘 받은 보석 / 상한 글자를 다시 그림)
    finished = Signal(dict)         # 판 결과 {"score", "gems", "rank", "best", "mode", "capped", "min_seconds"}
    bonus = Signal(str)             # 주간 보상을 받음 (claim, 안내 글)
    mail_changed = Signal()         # mail 이 바뀜 (우편함 창, 메뉴의 받을 수)
    mail_arrived = Signal(str)      # 받을 우편이 새로 옴 (안내 글)

    def __init__(self, ctl, parent=None):
        """ctl: Controller (ctl.online 이 있으면 서버를 씀. 없거나 꺼져 있으면 모두 앱 규칙대로)"""
        super().__init__(parent if parent is not None else ctl)
        self.ctl = ctl
        self.cfg = clean_config(None)   # 마지막으로 받은 설정 (처음엔 기본값 DEFAULT_CONFIG)
        self.run = None                 # 지금 판 {"game", "id"(서버 판 번호, 없으면 0), "pending"(시작 답 기다림), "end"}
        self._refreshing = False
        self._again = False             # 확인 중에 또 부름: False / "mail" / "config" (설정도)
        self.mail = []                  # 우편함 (net.mail.clean_mailbox 의 줄 모양: 오락실·운영 우편, 최근 것이 위, 받은 것 포함)
        self.mail_user = None           # mail 을 받은 사용자 id (로그인이 바뀌면 비움)
        self._seen = set()              # 이번 실행에서 '왔어요'를 알린 우편 (줄의 key)
        self._claiming = False
        self.live = None                # 실시간 초인종 (ctl.online.live, start_checks 에서 붙임)
        self._last_mail = None          # 마지막으로 우편함을 읽기 시작한 때 (time.monotonic)
        self.mail_bell = Bell(lambda: self.refresh(config=False) or True, delay_ms=0, spread_ms=MAIL_BELL_SPREAD_MS,
                              parent=self)
        self.config_bell = Bell(lambda: self.refresh(config=True) or True, delay_ms=0, spread_ms=CONFIG_BELL_SPREAD_MS,
                                parent=self)
        ctl.changed.connect(self._on_ctl_changed)

    # ---------- 읽기 ----------
    def _online(self):
        on = getattr(self.ctl, "online", None)
        if on is None or not getattr(on, "enabled", False) or getattr(on, "closed", False):
            return None
        return on

    def _helping(self):
        on = getattr(self.ctl, "online", None)
        return bool(on is not None and getattr(on, "helping", False))

    def _logged_in(self):
        on = self._online()
        return bool(on is not None and on.logged_in)

    def server_ready(self):
        """판을 서버에 알릴 수 있는지: 로그인했고 같이 치는 기기가 아님"""
        return self._logged_in() and not self._helping()

    def _api(self):
        from ssalmeok.net.arcade import Arcade
        on = self._online()
        return Arcade(on.client, on.auth)

    def _mailbox(self):
        from ssalmeok.net.mail import Mailbox
        on = self._online()
        return Mailbox(on.client, on.auth)

    def left(self, game):
        """오늘 그 게임(게임 id)으로 오락실에서 더 받을 수 있는 보석 수 (이 컴퓨터의 농장 기준, 하루 상한은 게임마다)"""
        return self.ctl.game.arcade_left(game, self.cfg)

    def today(self, game):
        """(오늘 그 게임으로 받은 보석, 하루 상한) (view.arcade.today_text 에 그대로)"""
        cap = self.cfg["daily_cap"]
        return cap - self.left(game), cap

    # ---------- 설정과 우편함 ----------
    def refresh(self, config=True):
        """우편함을 확인합니다 (로그인했을 때만, 같이 치는 기기도 봄). config 면 오락실 설정도 받습니다(누구나).
        이미 확인 중이면 끝난 뒤 한 번 더. 로그인하지 않았고 config 도 아니면 서버에 묻지 않습니다."""
        on = self._online()
        if on is None:
            return
        user = self._user()
        if not config and user is None:
            return
        if self._refreshing:
            self._again = "config" if config or self._again == "config" else "mail"
            return
        self._refreshing = True
        api = self._api() if config else None
        box = self._mailbox() if user is not None else None
        if box is not None:
            self._last_mail = time.monotonic()

        def work():
            cfg = api.config() if config else None
            if box is None:
                return cfg, None, None, user
            try:
                return cfg, box.inbox(), None, user
            except Exception as e:          # 우편함만 실패: 설정은 반영
                return cfg, None, e, user

        on.run(work, self._refreshed, "arcade")

    def start_checks(self):
        """켠 지 ARCADE_FIRST_MS 뒤 한 번(설정과 우편함), 그 뒤 MAIL_CHECK_MS 마다 우편함 (Controller.start_arcade 가 부름)"""
        QTimer.singleShot(ARCADE_FIRST_MS, self, self.refresh)
        self._ticks = 0
        self._timer = QTimer(self)
        self._timer.setInterval(MAIL_CHECK_MS)
        self._timer.timeout.connect(self.tick)
        self._timer.start()
        self.attach_live()

    def tick(self):
        """1분마다: 우편함, CONFIG_EVERY 번에 한 번은 설정도. 우편 알림이 살아 있으면 우편함은 MAIL_LIVE_MS 에 한 번"""
        self._ticks = getattr(self, "_ticks", 0) + 1
        config = self._ticks % CONFIG_EVERY == 0
        if (not config and self.mail_live() and self._last_mail is not None
                and time.monotonic() - self._last_mail < MAIL_LIVE_MS / 1000 - 1):
            return
        self.refresh(config=config)

    # ---------- 실시간 초인종 ----------
    def attach_live(self, live=None):
        """우편·정책 알림을 받습니다 (live 를 주지 않으면 ctl.online.live). 없으면 1분 확인 그대로"""
        if live is None:
            live = getattr(getattr(self.ctl, "online", None), "live", None)
        if live is None or live is self.live:
            return
        self.live = live
        live.rang.connect(self._on_rang)
        live.live_changed.connect(self._on_live)

    def mail_live(self):
        """우편 알림이 살아 있는지 (로그인한 사용자 채널)"""
        return bool(self.live is not None and self.live.user_live)

    def _on_rang(self, kind, _data):
        if kind == "mail":
            self.mail_bell.ring()
        elif kind == "policy":
            self.config_bell.ring()

    def _on_live(self, kind, on):
        if kind == LIVE_USER and on:
            self.mail_bell.ring()               # (다시) 들어감: 끊긴 사이 온 우편이 있을 수 있어 한 번 읽음

    def _refreshed(self, res, err):
        self._refreshing = False
        if err is None and res is not None:
            cfg, rows, _mail_err, user = res
            if cfg is not None and cfg != self.cfg:
                self.cfg = cfg
                self.changed.emit()
            if rows is not None and user == self._user():
                self._take_mail(user, rows)
        if self._again:
            again, self._again = self._again, False
            self.refresh(config=again == "config")

    def _user(self):
        """로그인한 사용자 id (아니면 None)"""
        on = self._online()
        return on.auth.user_id if on is not None and on.logged_in else None

    def _on_ctl_changed(self, kinds):
        if "online" in kinds and self.mail_user is not None and self._user() != self.mail_user:
            self._set_mail(None, [])                    # 로그아웃·다른 계정: 이전 사용자의 우편은 버림
            return
        if "online" in kinds or "all" in kinds:
            self._send_lost(again=True)                 # 방금 올렸을 수 있음: 기다리던 '받음'을 알림

    def _set_mail(self, user, rows):
        if user != self.mail_user:
            self._seen = set()
        self.mail_user = user
        if rows != self.mail:
            self.mail = rows
        self.mail_changed.emit()

    def claimed(self, row):
        """받은 우편인지: 서버가 받았다고 하거나 이 농장이 이미 받음 (서버에 알리기 전에 꺼진 경우)"""
        return row.get("claimed_at") is not None or row["key"] in self.ctl.game.farm["arcade"]["claimed"]

    def expired(self, row):
        """받지 않은 채 기한이 지난 운영 우편인지 (서버 시각 추정값으로)"""
        return expired(row, net_policy.server_now())

    def unclaimed(self):
        """받을 수 있는 우편 (최근 것이 위, 기한이 지난 것은 뺌)"""
        return [m for m in self.mail if not self.claimed(m) and not self.expired(m)]

    def _take_mail(self, user, rows):
        """받은 우편함을 둠. 이 농장은 받았는데 서버가 아직 모르는 번호는 '받음'만 다시 알리고, 새 우편이면 알림"""
        self._set_mail(user, rows)
        self._send_lost(again=False)
        new = [m for m in self.unclaimed() if m["key"] not in self._seen]
        if new:
            self._seen.update(m["key"] for m in new)
            self.mail_arrived.emit(self._arrived_text(new))

    @staticmethod
    def _arrived_text(new):
        if all(m["kind"] == ARCADE for m in new):
            game = GAME_BY_ID.get(new[0]["game"]) if len(new) == 1 else None
            return mail_text(game["name"] if game else None, len(new))
        return post_text(new[0].get("title") if len(new) == 1 else None, len(new))

    def _server_keys(self):
        """서버 기록(saves.farm)에 이미 들어 있다고 확인한 받은 번호 (마지막으로 올리거나 받은 농장의 것)"""
        on = self._online()
        if on is None:
            return set()
        try:
            return on.sync.server_claimed()
        except Exception:                               # 동기화를 쓸 수 없음: 아무 번호도 확인하지 못함
            return set()

    def _send_lost(self, again):
        """이 농장은 받았는데 서버가 아직 '받음'을 모르는 우편을 알립니다. 보상이 있는 우편은 그 번호가 든 농장을
        서버에 올린 뒤에만 (_send_claim). 같이 치는 기기·다른 사용자의 우편함·보내는 중이면 하지 않음."""
        if self._claiming or self._helping() or self.mail_user is None or self.mail_user != self._user():
            return
        farm_claimed = set(self.ctl.game.farm["arcade"]["claimed"])
        lost = [m for m in self.mail if m.get("claimed_at") is None and m["key"] in farm_claimed and not self.expired(m)]
        if lost:
            self._send_claim(lost, again=again)

    def _send_claim(self, rows, again, save=True):
        """저장한 뒤 서버에 '받음'. 저장하지 못하면 보내지 않음 (claimed 에 남아 보상은 다시 더하지 않고, 다음에 다시).
        save 가 거짓이면(글만 있는 우편뿐) 저장하지 않고 보냄.
        보상이 있는 우편은 그 번호가 든 농장이 서버 기록에 올라간 뒤에만 보냅니다(이슈 #178): 먼저 '받음'을 알렸는데 농장을
        올리기 전에 다른 기기가 주 기기가 되면, 새 주 기기의 농장에는 보상이 없는데 서버는 받았다고 해 다시 받을 수 없음.
        기다리는 줄은 받은 동작이 곧 올리기를 걸어 두었고(Controller.acted), 올린 뒤 온라인 바뀜(_on_ctl_changed)에서 보냄.
        그 전에 이 농장이 버려지면(같이 치기로 바뀜) 서버는 받지 않은 채라 새 주 기기에서 다시 받을 수 있음."""
        if save and self.ctl.unsaved and not self.ctl.save_now():
            return False
        on = self._online()
        if on is None or not on.logged_in:
            return False
        on_server = self._server_keys()
        rows = [dict(r) for r in rows if not has_reward(r) or r["key"] in on_server]
        if not rows:                                    # 모두 올리기를 기다림
            return True
        box = self._mailbox()

        def done(_res, _err):                           # 실패해도 다음 refresh 때 다시 (보상은 그대로)
            self._claiming = False
            if again:
                self.refresh(config=False)
        self._claiming = again
        on.run(lambda: box.claim(rows), done, "arcade")
        return True

    def claim(self, keys=None):
        """우편 받기: keys(줄의 "key", 없으면 받을 것 전부, 한 번에 CLAIMED_KEEP 개까지). 보상을 더하고 저장한 뒤 서버에 '받음'을 알리고
        우편함을 다시 읽습니다. 받기를 시작했으면 True (로그인 안 함, 받을 것이 없으면 False).
        같이 치는 기기에서 보상이 있는 우편을 받으려 하면 Controller.blocked_now 로 막고([여기를 주 기기로] 상자) False."""
        if not self._logged_in() or self._claiming:
            return False
        want = None if keys is None else set(keys)
        rows = [m for m in reversed(self.unclaimed()) if want is None or m["key"] in want]   # 오래된 것부터
        rows = rows[:CLAIMED_KEEP]              # claimed 는 최근 CLAIMED_KEEP 개만 남으므로, 한 번에 그보다 많이 받으면 밀려난 번호를 다시 줄 수 있음
        if not rows:
            return False
        paying = [r for r in rows if has_reward(r)]
        if paying and (self.ctl.blocked_now() or self._helping()):
            return False                        # 같이 치는 기기: 농장은 주 기기의 것이라 (글만 있는 우편은 확인 가능)
        cap = CONFIG_RANGES[BONUS_KEYS[0]][1]           # 서버 값이 이상해도 보상 칸의 가장 큰 값까지 (지금 설정이 아님: 정산 뒤
        #                                                 관리자가 보상을 낮춰도 몇 주 뒤 받는 우편은 적힌 만큼)
        for r in paying:
            if r["kind"] == ARCADE:
                gems = min(r["gems"], cap)
                if self.ctl.arcade_bonus(r["key"], gems) and gems > 0:
                    game = GAME_BY_ID.get(r["game"])
                    self.bonus.emit(bonus_text(game["name"] if game else r["game"], gems, r["rank"]))
            else:
                gems, coins = min(r["gems"], GEMS_MAX), min(r["coins"], COINS_MAX)
                got = self.ctl.mail_bonus(r["key"], gems, coins, r.get("items") or [])
                if got is not None:
                    self.bonus.emit(ops_bonus_text(r["title"], gems, coins, got))
        self.mail_changed.emit()
        return self._send_claim(rows, again=True, save=bool(paying))

    # ---------- 판 ----------
    def begin(self, game_id):
        """판 시작. 서버를 쓸 수 있으면(로그인, 같이 치는 기기 아님) 서버에 시작을 알립니다 (답은 스레드에서).
        아니면 판 번호 없이 진행합니다. 앞 판이 남아 있으면 버립니다."""
        run = {"game": game_id, "id": 0, "pending": False, "end": None}
        self.run = run
        if not self.server_ready():
            return
        run["pending"] = True
        api = self._api()

        def done(rid, err):
            run["pending"] = False
            run["id"] = rid if err is None and rid else 0
            if run["end"] is not None:          # 답을 기다리는 동안 판이 끝남
                self._finish(run, *run["end"])

        self._online().run(lambda: api.start(game_id), done, "arcade")

    def cancel(self):
        """판을 끝내지 않고 버립니다 (창을 닫음 등). 서버의 열린 판은 서버가 나중에 무효로 합니다."""
        self.run = None

    def end(self, game_id, score, counts, seconds):
        """판 끝: 결과를 finished(dict) 로 보냅니다 (서버 답을 기다리면 나중에). 바로 정해지면 그 결과도 돌려주고, 아니면 None."""
        run = self.run if self.run is not None and self.run["game"] == game_id else None
        self.run = None
        score = max(0, int(score))
        seconds = float(seconds)
        if self._helping():
            return self._send(self._result(score, seconds, 0, HELPER))
        if run is None:
            run = {"game": game_id, "id": 0, "pending": False, "end": None}
        if run["pending"]:
            run["end"] = (score, counts, seconds)
            return None
        return self._finish(run, score, counts, seconds)

    def _finish(self, run, score, counts, seconds):
        if self._helping():
            return self._send(self._result(score, seconds, 0, HELPER))
        if not run["id"]:
            return self._grant_local(score, seconds, OFFLINE if self._logged_in() else LOCAL, run["game"])
        if not self._logged_in():              # 판 사이에 로그아웃
            return self._grant_local(score, seconds, LOCAL, run["game"])
        api = self._api()

        def done(fin, err):
            if self._helping():                 # 기다리는 사이 같이 치는 기기가 됨: 농장은 주 기기의 것이라 주지 않음
                self._send(self._result(score, seconds, 0, HELPER))
            elif err is not None or fin is None:  # 끊김·시간 초과·arcade_run_invalid: 앱 규칙으로 한 번만, 다시 보내지 않음
                self._grant_local(score, seconds, OFFLINE, run["game"])
            else:
                self._grant_server(score, seconds, fin, run["game"])

        self._online().run(lambda: api.finish(run["id"], score, counts, run["game"]), done, "arcade")
        return None

    def _short(self, seconds):
        return seconds < self.cfg["min_seconds"]

    def _grant_local(self, score, seconds, mode, game):
        want = gems_for(score, seconds, self.cfg)
        added = self.ctl.arcade_reward(want, game, self.cfg) if want > 0 else 0
        if self._short(seconds):
            mode = SHORT
        return self._send(self._result(score, seconds, added, mode, capped=added < want))

    def _grant_server(self, score, seconds, fin, game):
        if fin["status"] != "done":
            return self._send(self._result(score, seconds, 0, REJECTED, rank=fin["rank"], best=fin["best"]))
        if self._short(seconds):
            return self._send(self._result(score, seconds, 0, SHORT, rank=fin["rank"], best=fin["best"]))
        want = max(gems_for(score, seconds, self.cfg), fin["gems"])
        left = self.left(game)
        give = min(fin["gems"], left)
        added = self.ctl.arcade_reward(give, game, self.cfg) if give > 0 else 0
        capped = added < want and (left < want or fin["cap_left"] == 0)
        return self._send(self._result(score, seconds, added, SERVER, rank=fin["rank"], best=fin["best"], capped=capped))

    def _result(self, score, seconds, gems, mode, rank=None, best=None, capped=False):
        return {"score": score, "gems": gems, "rank": rank, "best": best, "mode": mode, "capped": bool(capped),
                "min_seconds": self.cfg["min_seconds"], "seconds": seconds}

    def _send(self, res):
        self.finished.emit(res)
        return res

    # ---------- 순위 ----------
    def board(self, game_id, done):
        """이번 주 순위 (net.arcade.clean_board 모양)를 스레드에서 받아 done(순위 또는 None, 오류 또는 None)으로.
        로그인하지 않았으면 서버에 묻지 않고 바로 done(None, None)."""
        if not self._logged_in():
            done(None, None)
            return
        api = self._api()
        self._online().run(lambda: api.board(game_id), done, "arcade")
