"""쌀먹 Qt - 오락실 판 흐름 (ArcadeService, ctl.arcade). 판 시작 -> 끝 -> 보석 -> 주간 1등 우편함을 여기 한 곳에서 맡습니다.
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

주간 1등 보너스(우편함): refresh() 가 설정을 받은 뒤 우편함을 읽고, 항목마다 Controller.arcade_bonus(농장 arcade.claimed 에
번호를 적고 보석을 더해 바로 저장) -> bonus(안내 글) -> 서버에 '받음'(claim). 저장이 된 뒤에만 '받음'을 알리므로,
중간에 꺼져도 다음에 켤 때 claimed 에 있는 번호는 보석 없이 '받음'만 다시 알립니다 (두 번 받지도 잃지도 않음)."""
from PySide6.QtCore import QObject, Signal

from ssalmeok.core.arcade import GAME_BY_ID, clean_config, gems_for
from ssalmeok.core.balance.arcade import CLAIMED_KEEP
from ssalmeok.view.arcade import bonus_text

ARCADE_FIRST_MS = 10_000        # 앱을 켠 뒤 처음 설정·우편함을 확인할 때까지 (Controller.start_arcade)

SERVER, REJECTED, OFFLINE, LOCAL, HELPER, SHORT = "server", "rejected", "offline", "local", "helper", "short"


class ArcadeService(QObject):
    changed = Signal()              # 설정(cfg)이 바뀜 (오늘 받은 보석 / 상한 글자를 다시 그림)
    finished = Signal(dict)         # 판 결과 {"score", "gems", "rank", "best", "mode", "capped", "min_seconds"}
    bonus = Signal(str)             # 주간 1등 보너스를 받음 (안내 글)

    def __init__(self, ctl, parent=None):
        """ctl: Controller (ctl.online 이 있으면 서버를 씀. 없거나 꺼져 있으면 모두 앱 규칙대로)"""
        super().__init__(parent if parent is not None else ctl)
        self.ctl = ctl
        self.cfg = clean_config(None)   # 마지막으로 받은 설정 (처음엔 기본값 DEFAULT_CONFIG)
        self.run = None                 # 지금 판 {"game", "id"(서버 판 번호, 없으면 0), "pending"(시작 답 기다림), "end"}
        self._refreshing = False
        self._again = False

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

    def left(self, game):
        """오늘 그 게임(게임 id)으로 오락실에서 더 받을 수 있는 보석 수 (이 컴퓨터의 농장 기준, 하루 상한은 게임마다)"""
        return self.ctl.game.arcade_left(self.cfg, game)

    def today(self, game):
        """(오늘 그 게임으로 받은 보석, 하루 상한) (view.arcade.today_text 에 그대로)"""
        cap = self.cfg["daily_cap"]
        return cap - self.left(game), cap

    # ---------- 설정과 우편함 ----------
    def refresh(self):
        """설정을 받고(누구나), 로그인했고 같이 치는 기기가 아니면 우편함도 확인합니다. 이미 확인 중이면 끝난 뒤 한 번 더."""
        on = self._online()
        if on is None:
            return
        if self._refreshing:
            self._again = True
            return
        self._refreshing = True
        api = self._api()
        inbox = self.server_ready()

        def work():
            cfg = api.config()
            if not inbox:
                return cfg, None, None
            try:
                return cfg, api.inbox(), None
            except Exception as e:          # 우편함만 실패: 설정은 반영
                return cfg, None, e

        on.run(work, self._refreshed, "arcade")

    def _refreshed(self, res, err):
        self._refreshing = False
        if err is None and res is not None:
            cfg, rows, _inbox_err = res
            if cfg != self.cfg:
                self.cfg = cfg
                self.changed.emit()
            if rows:
                self._take_mail(rows)
        if self._again:
            self._again = False
            self.refresh()

    def _take_mail(self, rows):
        """우편함 항목: 처음 보는 번호면 보석을 더해 저장하고 안내, 그다음 받은 번호를 모두 서버에 '받음'으로"""
        if self._helping():                     # 그 사이 같이 치는 기기가 됨: 주 기기가 받음
            return
        rows = rows[:CLAIMED_KEEP]              # claimed 는 최근 CLAIMED_KEEP 개만 남으므로, 한 번에 그보다 많이 받으면 밀려난 번호를 다시 줄 수 있음
        for r in rows:
            gems = min(r["gems"], self.cfg["weekly_bonus"])
            if self.ctl.arcade_bonus(r["id"], gems) and gems > 0:
                game = GAME_BY_ID.get(r["game"])
                self.bonus.emit(bonus_text(game["name"] if game else r["game"], gems))
        if self.ctl.unsaved and not self.ctl.save_now():    # 저장하지 못함: 다음 확인 때 (claimed 에 남아 보석은 다시 더하지 않음)
            return
        claimed = set(self.ctl.game.farm["arcade"]["claimed"])
        ids = [r["id"] for r in rows if r["id"] in claimed]
        on = self._online()
        if ids and on is not None and on.logged_in:
            api = self._api()
            on.run(lambda: api.claim(ids), None, "arcade")     # 실패하면 다음 확인 때 다시 (보석은 그대로)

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
