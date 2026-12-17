"""쌀먹 Qt - 일일 퀘스트·도전과제 받기 (ctl.quest, Controller.start_quest 가 만듦). 설계 docs/plans/2026-12-08-일일-퀘스트와-도전과제.md
(2.4절 '보석을 농장에 넣기', 이슈 #160·#161). 창은 ui/windows/quests.py, 규칙은 core/quest.py, 서버는 net/quest.py.

- 설정: 받아 둔 quests.json (PetSync 가 정책 번호가 바뀔 때 받음, 없으면 앱 기본값). 바뀌면 reload_config.
- 받은 기록(state): 로그인한 사용자의 quest_state (오늘 받은 일일 id, 도전과제 받은 데까지, 오늘 오락실 판 수, 알리지 않은 grant).
  로그인·동기화 시작이 바뀔 때, 창을 열 때, 받은 뒤, 오락실 판이 끝난 뒤, 그리고 STATE_EVERY_MS 마다 읽습니다.
  로그인하지 않았으면 서버에 묻지 않습니다(진행도만 보임). 퀘스트 함수가 없는 예전 서버면 missing (받기 없음).
- 받기 (claim): 도전과제 [수령]은 한 번에 한 단계, [모두 받기](whole)는 과제마다 쌓인 단계를 모두 (이슈 #207). 같이 치는 기기면 Controller.blocked_now ([여기를 주 기기로] 상자). 주 기기로 동기화 중일 때만.
  1. 알리지 않은 grant(pending)를 먼저 처리 (아래 되살리기)
  2. Game.quest_roll() → 저장 → 주 기기 올리기 한 번 (OnlineService.upload_now). 실패하면 받지 않고 안내
  3. quest_claim (보석 수는 서버가 정함) → grant {id, gems}
  4. Controller.quest_bonus: 농장 arcade.claimed 에 QUEST_KEY_BASE + id 가 없을 때만 보석을 더하고 번호를 적음 → 저장
  5. 저장하지 못하면 6 을 하지 않음 (다음에 pending 으로 되살림)
  6. 번호가 든 농장을 한 번 더 올리고(upload_now) 서버 기록에 그 번호가 들어갔으면(server_claimed) quest_ack.
     설계는 '저장 → ack' 이지만, 우편 받기와 같은 까닭(이슈 #178)으로 '올림 → ack' 입니다: 먼저 알렸는데 올리기 전에 다른 기기가
     주 기기가 되면 새 주 기기의 농장에는 보석이 없는데 서버는 넣었다고 해 다시 받을 수 없음.
- 되살리기: pending 중 번호가 농장에 없으면 4~6, 있으면 6만. 그래서 3과 5 사이에 꺼져도 다음에 받고, 5와 6 사이에 꺼져도 두 번 받지 않습니다.
- 도전과제 보상 물건(이슈 #224): grant 의 items 를 보석과 같이 Controller.quest_bonus 로 넣습니다(Game.grant, 우편 물건과 같은 규칙).
- 대표·친구 1회성 과제의 진행도는 받은 기록의 progress(서버가 셈)입니다. 대표를 저장하거나 친구가 생기거나 친구 농장을 보면
  그 화면이 poke(ctl) 를 불러 곧 다시 읽습니다.
- 세트 도전과제(이슈 #262, 설정의 sets)도 도전과제 줄로 같이 받습니다: 채웠는지는 서버가 올린 기록으로 다시 봅니다.
- changed: 보일 것(설정·받은 기록·받는 중·안내 글)이 바뀜. 창과 대메뉴 빨간 점(MainWindow.sync_quests)이 받습니다."""
import os

from PySide6.QtCore import QObject, QTimer, Signal

import ssalmeok.storage.save as store
from ssalmeok.core.quest import ach_rows, clean_config, daily_rows, has_badge, ready_ids, set_rows
from ssalmeok.net import quest as net_quest
from ssalmeok.net.client import ApiError, NetError
from ssalmeok.ui.online import message
from ssalmeok.view import quests as V
from ssalmeok.view.online import OFFLINE, SYNCED

STATE_EVERY_MS = 10 * 60 * 1000     # 로그인해 있으면 받은 기록을 이만큼마다 다시 읽음 (날이 바뀌거나 다른 기기에서 받음)
SOON_MS = 1500                      # 오락실 판이 끝나는 등 곧 다시 읽을 때 기다림 (서버가 판을 적을 시간)


def poke(ctl):
    """서버가 세는 도전과제 진행도(대표·친구)가 바뀌었을 수 있음: 받은 기록을 곧 다시 읽음 (퀘스트 기능이 없으면 아무것도 안 함)"""
    q = getattr(ctl, "quest", None)
    if q is not None:
        q.poke()


class QuestService(QObject):
    changed = Signal()

    def __init__(self, ctl, save_dir=None, parent=None):
        super().__init__(parent if parent is not None else ctl)
        self.ctl = ctl
        on = getattr(ctl, "online", None)
        self.folder = save_dir or getattr(on, "save_dir", None) or store.SAVE_DIR
        self.cfg = clean_config(None)
        self.reload_config(quiet=True)
        self.state = None               # quest_state (net.quest.clean_state 모양) 또는 None (아직 / 로그인 안 함)
        self.state_user = None          # state 를 받은 사용자 id
        self.missing = False            # 서버에 퀘스트 기능이 없음 (예전 서버)
        self.loading = False
        self._again = False             # 읽는 중에 또 부름
        self.busy = False               # 받는 중 (버튼을 끄고 '받는 중…')
        self._settling = False          # 알리지 않은 grant 를 처리하는 중
        self.notice = ""                # 창 맨 위 안내 (받은 결과, 받지 못한 까닭)
        self._key = None                # 마지막으로 본 (사용자, 동기화 시작) — 바뀌면 다시 읽음
        self._art = None
        self.timer = QTimer(self)
        self.timer.setInterval(STATE_EVERY_MS)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(SOON_MS)
        self.soon.timeout.connect(self.refresh)
        ctl.changed.connect(self._on_ctl_changed)
        arc = getattr(ctl, "arcade", None)
        if arc is not None:
            arc.finished.connect(lambda _res: self.soon.start())    # 오늘 오락실 판 수
        QTimer.singleShot(0, lambda: self._on_ctl_changed(frozenset({"online"})))

    # ---------- 설정 ----------
    def reload_config(self, quiet=False):
        """받아 둔 quests.json 을 다시 읽음 (없거나 깨졌으면 앱 기본값). 다음 [수령]부터 새 설정"""
        cfg = net_quest.load_cache(self.folder) or clean_config(None)
        if cfg != self.cfg:
            self.cfg = cfg
            if not quiet:
                self.changed.emit()

    # ---------- 상태 ----------
    def _online(self):
        on = getattr(self.ctl, "online", None)
        if on is None or not getattr(on, "enabled", False) or getattr(on, "closed", False):
            return None
        return on

    def logged_in(self):
        on = self._online()
        return bool(on is not None and on.logged_in)

    def can_login(self):
        """로그인 버튼을 보일 수 있는지 (온라인 기능이 있는 판)"""
        on = getattr(self.ctl, "online", None)
        return bool(on is not None and getattr(on, "enabled", False))

    def _user(self):
        on = self._online()
        return on.auth.user_id if on is not None and on.logged_in else None

    def helping(self):
        on = getattr(self.ctl, "online", None)
        return bool(on is not None and getattr(on, "helping", False))

    def main_ready(self):
        """주 기기로 동기화 중이라 보석을 농장에 넣고 올릴 수 있는지"""
        on = self._online()
        return bool(on is not None and on.logged_in and on.profile is not None and on.started and not on.helping
                    and on.status in (SYNCED, OFFLINE))

    def loaded(self):
        """지금 로그인한 사용자의 받은 기록을 받았는지"""
        return self.state is not None and self.state_user is not None and self.state_user == self._user()

    def today(self):
        return self.ctl.game.quest_today()

    def _same_day(self):
        return self.loaded() and self.state.get("day") == self.today()

    def claimed_today(self):
        """오늘 받은 일일 id (받은 기록의 날짜가 오늘이 아니면 없음: 자정이 지남)"""
        return set(self.state["daily"]) if self._same_day() else set()

    def upto(self):
        return dict(self.state["ach"]) if self.loaded() else {}

    def arcade_today(self):
        return self.state["arcade_today"] if self._same_day() else 0

    def server(self):
        """서버가 센 도전과제 진행도 (대표·친구 종류 -> 0/1, 받은 기록을 아직 못 받았으면 빈 dict)"""
        return dict(self.state.get("progress") or {}) if self.loaded() else {}

    def poke(self):
        """곧(SOON_MS 뒤) 받은 기록을 다시 읽음 (로그인했을 때만)"""
        if self._user() is not None:
            self.soon.start()

    def has_art(self, skin_id):
        """배경 그림이 있는 스킨인지 (설정 창 배경 탭과 같은 기준). 화면 쪽 그림 정보라 처음 쓸 때 가져옴"""
        if self._art is None:
            from ssalmeok.ui.theme.skinart import ART
            self._art = ART.has_art
        return self._art(skin_id)

    def daily(self):
        return daily_rows(self.cfg, self.ctl.game.farm, self.today(), self.claimed_today(), self.logged_in(),
                          self.arcade_today())

    def achievements(self):
        """도전과제 줄 (core.quest.ach_rows) + "per": 한 단계 보석 (ach_rows 의 gems 는 지금 받을 보석)"""
        per = {line["id"]: line["gems"] for line in self.cfg.get("achievements", []) + self.cfg.get("sets", [])}
        rows = ach_rows(self.cfg, self.ctl.game.farm, self.upto(), self.has_art, self.server())
        for r in rows:
            r["per"] = per.get(r["id"], 0)
        return rows

    def lines(self):
        """창에 보일 (일일 줄, 도전과제 줄): view.quests 의 (id, 제목, 보상 글, 상태)"""
        on = self.logged_in()
        can = on and self.loaded() and not self.missing     # 받은 기록을 모르면 [수령]을 켜지 않음 (이미 받은 것일 수 있음)

        def fix(ln):
            return ln if can or ln[3] != V.READY else ln[:3] + (V.WAIT,)
        return ([fix(V.daily_line(r, on)) for r in self.daily()],
                [fix(V.ach_line(r, r["per"], on)) for r in self.achievements()])

    def set_need(self, sid):
        """세트 도전과제의 모을 것 [{"kind", "id", "owned"}] (창이 펼쳐 보임, 없는 세트면 빈 목록)"""
        return next((r["need"] for r in set_rows(self.cfg, self.ctl.game.farm) if r["id"] == sid), [])

    def ready(self):
        """지금 받을 수 있는 (일일 id 목록, 도전과제 id 목록). 받은 기록을 아직 못 받았으면 둘 다 빈 목록"""
        if not self.loaded() or self.missing:
            return [], []
        return ready_ids(self.cfg, self.ctl.game.farm, self.today(), self.claimed_today(), self.upto(), True,
                         self.arcade_today(), self.has_art, self.server())

    def badge(self):
        """대메뉴 도전과제 빨간 점: 로그인했고 받은 기록을 받았고 받을 것이 있음"""
        if not self.loaded() or self.missing or self.helping():
            return False
        return has_badge(self.cfg, self.ctl.game.farm, self.today(), self.claimed_today(), self.upto(), True,
                         self.arcade_today(), self.has_art, self.server())

    def _set_notice(self, text):
        self.notice = text
        self.changed.emit()

    # ---------- 서버 읽기 ----------
    def _api(self):
        on = self._online()
        return net_quest.Quests(on.client, on.auth)

    def _on_ctl_changed(self, kinds):
        if not ("online" in kinds or "all" in kinds):
            return
        on = self._online()
        key = (self._user(), bool(on is not None and on.started))
        if key == self._key:
            return
        old_user = self._key[0] if self._key else None
        self._key = key
        if key[0] != old_user:              # 로그아웃·다른 계정: 이전 사용자의 받은 기록은 버림
            self.state, self.state_user, self.missing, self.notice = None, None, False, ""
            self.changed.emit()
        self.refresh()

    def open(self):
        """창을 열 때: 날짜가 지났으면 일일 카운터를 새로 셈(같이 치는 기기는 주 기기 농장이라 건드리지 않음)하고 받은 기록을 다시 읽음"""
        self.notice = ""
        if not self.helping() and self.ctl.game.quest_roll():
            self.ctl.emit({"money"})
        self.refresh()
        self.changed.emit()

    def refresh(self):
        """받은 기록을 서버에서 다시 읽음 (로그인했을 때만, 스레드). 다 읽으면 알리지 않은 grant 를 처리"""
        user = self._user()
        if user is None:
            if self.state is not None:
                self.state, self.state_user = None, None
                self.changed.emit()
            return
        if self.loading:
            self._again = True
            return
        self.loading = True
        api = self._api()

        def done(res, err):
            self.loading = False
            if self._user() == user:
                if err is None:
                    self.missing = res is None
                    self.state, self.state_user = res, (user if res is not None else None)
                elif not isinstance(err, NetError) and not self.loaded():
                    self.state, self.state_user = None, None
                self.changed.emit()
                if err is None and res is not None and not self.busy:
                    self.settle()
            if self._again:
                self._again = False
                self.refresh()

        self._online().run(api.state, done, "quest")

    # ---------- 되살리기 (알리지 않은 grant) ----------
    def settle(self, after=None):
        """받은 기록의 pending: 번호가 농장에 없으면 보석을 넣고(quest_bonus), 넣은 번호가 서버 기록에 올라가면 quest_ack.
        같이 치는 기기·동기화 전·받는 중이면 하지 않음. after(): 끝나면 (하지 않았어도) 부름"""
        def finish():
            self._settling = False
            if after is not None:
                after()

        pending = list(self.state["pending"]) if self.loaded() else []
        if not pending or self._settling or not self.main_ready():
            if after is not None:
                after()
            return
        self._settling = True
        claimed = set(self.ctl.game.farm["arcade"]["claimed"])
        texts = []
        for g in pending:
            if net_quest.key_of(g["id"]) not in claimed:
                added, saved = self.ctl.quest_bonus(g["id"], g["gems"], items=g.get("items", ()))
                if not saved:                       # 저장하지 못함: 알리지 않음 (다음에 다시, 번호가 있어 두 번 넣지 않음)
                    self._set_notice(V.SAVE_FAILED)
                    finish()
                    return
                if added and (g["gems"] or g.get("items")):
                    texts.append(V.bonus_text(g["gems"], g.get("items", ())))
        if texts:
            self._set_notice(V.RESTORED + " " + " ".join(texts))
        self._ack(pending, finish)

    def _ack(self, grants, after):
        """grants 의 번호가 든 농장을 올린 뒤 서버 기록에 들어간 것만 quest_ack. 올리지 못한 것은 다음에 (pending 으로 남음)"""
        on = self._online()
        if on is None:
            after()
            return

        def uploaded(_ok):
            try:
                keys = on.sync.server_claimed()
            except Exception:
                keys = set()
            ids = [g["id"] for g in grants if net_quest.key_of(g["id"]) in keys]
            if not ids or not self.logged_in():
                after()
                return
            api = self._api()

            def acked(_n, err):
                if err is None and self.loaded():
                    self.state["pending"] = [g for g in self.state["pending"] if g["id"] not in ids]
                after()

            on.run(lambda: api.ack(ids), acked, "quest")

        on.upload_now(uploaded)

    # ---------- 받기 ----------
    def claim(self, daily=None, ach=None, whole=False):
        """[수령] / [모두 받기]: daily·ach 는 받을 id (둘 다 None 이면 지금 받을 수 있는 것 전부, whole 과 같음).
        whole: 도전과제의 쌓인 단계를 모두 받음 ([모두 받기]). 아니면 도전과제는 과제마다 한 단계. 받기를 시작했으면 True"""
        if self.busy:
            return False
        if not self.logged_in():
            self._set_notice(V.LOGIN_HINT)
            return False
        if self.ctl.blocked_now() or self.helping():
            return False                    # 같이 치는 기기: 농장은 주 기기의 것 ([여기를 주 기기로] 상자)
        if self.missing:
            self._set_notice(V.MISSING)
            return False
        if not self.loaded():
            self._set_notice(V.LOADING)
            self.refresh()
            return False
        if not self.main_ready():
            self._set_notice(V.NOT_SYNCED)
            return False
        if self.ctl.game.quest_roll():      # 날짜가 지났으면 카운터를 새로 셈 (올릴 농장에 오늘 날짜가 들어가게)
            self.ctl.emit({"money"})
        ready_d, ready_a = self.ready()
        every = daily is None and ach is None
        whole = whole or every
        want_d = ready_d if every else [i for i in daily or () if i in ready_d]
        want_a = ready_a if every else [i for i in ach or () if i in ready_a]
        if not want_d and not want_a:
            return False
        self.busy = True
        self.notice = ""
        self.changed.emit()
        self.settle(after=lambda: self._upload_then_claim(want_d, want_a, whole))
        return True

    def _end(self, text=None, refresh=True):
        self.busy = False
        if text is not None:
            self.notice = text
        self.changed.emit()
        if refresh:
            self.refresh()

    def _upload_then_claim(self, daily, ach, whole=False):
        on = self._online()
        if on is None or not self.logged_in():
            self._end(V.LOGIN_HINT, refresh=False)
            return
        if self.ctl.unsaved and not self.ctl.save_now():
            self._end(V.SAVE_FAILED, refresh=False)
            return
        hinted = ("backgrounds", "crop_max")            # 서버가 앱이 센 수와 서버가 센 수 중 작은 쪽을 쓰는 종류
        progress = {r["id"]: r["progress"] for r in self.achievements() if r["id"] in ach and r["type"] in hinted}
        before = self.upto()
        rows = {}
        for r in self.achievements():               # 서버가 받았다고 하면 적힐 받은 데까지 (한 단계 / 쌓인 단계 전부)
            rows[r["id"]] = dict(r, upto=r["upto_all"] if whole else r["upto"])

        def uploaded(ok):
            if not ok:
                self._end(V.UPLOAD_FAILED, refresh=False)
                return
            api = self._api()
            on.run(lambda: api.claim(daily, ach, progress, whole), lambda res, err: self._claimed(res, err, before, rows), "quest")

        on.upload_now(uploaded)

    def _claimed(self, res, err, before, rows):
        if err is not None:
            if isinstance(err, ApiError) and err.matches("quest_day"):
                self._end(V.DAY_CHANGED)
            else:
                self._end(message(err))
            return
        if self.loaded():                   # 서버가 받았다고 한 것은 곧바로 받은 모양으로 (다시 읽기 전에)
            for qid in res["done"]:
                if qid in rows:
                    self.state["ach"][qid] = max(before.get(qid, 0), rows[qid]["upto"])
                else:
                    self.state["daily"][qid] = "now"
            if self.state.get("day") != self.today():
                self.state["day"] = self.today()
        grant = res["grant"]
        refused = V.refused_text(res["refused"])
        if grant is None:
            self._end(refused or (V.NOTHING if not res["done"] else V.DONE_NO_GEMS))
            return
        detail = {"daily": [q for q in res["done"] if q not in rows],
                  "ach": {q: [before.get(q, 0), rows[q]["upto"]] for q in res["done"] if q in rows}}
        _added, saved = self.ctl.quest_bonus(grant["id"], grant["gems"], detail, grant.get("items", ()))
        text = V.bonus_text(grant["gems"], grant.get("items", ())) + (" " + refused if refused else "")
        if not saved:                       # 저장하지 못함: 알리지 않음 (다음에 pending 으로, 번호가 있어 두 번 넣지 않음)
            self._end(V.SAVE_FAILED)
            return
        self.notice = text
        self.changed.emit()
        if self.loaded():
            self.state["pending"] = [g for g in self.state["pending"] if g["id"] != grant["id"]] + [dict(grant)]
        self._ack([grant], lambda: self._end())
