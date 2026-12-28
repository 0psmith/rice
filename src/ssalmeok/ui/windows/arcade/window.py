"""쌀먹 Qt - 오락실 창 (ArcadeWindow). 한 창 안에서 화면 셋을 바꿔 보여 줍니다.
- 목록: 위에 탭 둘(ARCADE_TABS). 게임 탭은 도트 오락실 맵(map.py 의 ArcadeMap, 이슈 #195): 5칸에 게임기(빈 칸은 '준비 중'),
  게임기를 누르면 말풍선(이름·조작·설명·내 이번 주 최고·[이번 주 순위 ›]·[시작], 판 보석·하루 상한은 없앰, 이슈 #162),
  '이번 주 순위 ›'를 누르면 맵 위에 그 게임의 이번 주 순위 판(toggle_board, [‹ 뒤로]로 말풍선으로). Enter 는 고른 게임 시작,
  Esc 는 순위 판 -> 말풍선 -> 창 순서로 닫음. 다른 탭으로 가거나 창을 닫으면 말풍선·순위 판도 닫습니다.
  명예의 전당 탭은 게임마다 이번 주 1~3등 = 지금대로면 보상을 받을 사람, 지난 주 1~3등과 받은 보석, 정산까지 남은
  시간, 등수별 보상입니다. 남은 시간은 1분마다 고치고, 0을 지나면 (어느 탭이든) 순위를 한 번 다시 받습니다 (그때 서버가 정산).
  로그인하지 않았으면 순위 대신 안내만. 게임·결과 화면에서는 탭 줄을 숨기고, [목록으로]로 돌아오면 떠나기 전 탭 그대로입니다
  (창을 닫았다 열면 게임 탭).
  주간 보상 우편이 새로 오면(ctl.arcade.mail_arrived) 어느 탭이든 맨 위에 안내(게임 탭은 맵 위 띠)와 [우편함 열기]를 보입니다
  (창이 닫혀 있으면 MainWindow 가 안내 상자로).
- 게임: 게임마다의 화면 (crate.py 의 CrateView, whack.py 의 WhackView, night_farm/ 의 NightFarmView, day_field/ 의 DayFieldView,
  garden.py 의 GardenView). word_rain.py 의 WordRainView 는 오락실에서 뺀 게임(RETIRED_GAMES)이라 GAMES 에 되돌려 놓아야 열림.
  창이 포커스를 잃거나 최소화되면 멈춥니다. 공개 전 게임이 생기면 DEBUG_GAMES 에 적어 디버그 모드에서만 play_debug 로 엽니다
  (서버가 모르는 게임이라 서버 판을 열지 않고, 끝나면 결과만 이 컴퓨터에서 보임).
  게임 화면에 began 시그널이 있으면(밤의 농장·낮의 들판 지키기) 서버 판은 [시작]이 아니라 그때 엽니다. resized 가 있으면([크게]) 게임 화면에 있는 동안만 창을 키웁니다.
- 결과: 점수, 이번 주 내 순위 (글자는 view/arcade.py 의 result_lines), 서버가 알려 준 오늘 판 수와 일일 퀘스트 목표
  ('오늘 오락실 2 / 3판 (일일 퀘스트)', quest_text) -> [다시] / [목록으로].
판 시작·끝·서버는 모두 ctl.arcade (ui/arcade.py 의 ArcadeService)가 맡고, 이 창은 부르고 결과(finished)를 보여 주기만 합니다.
판 도중에 창을 닫으면 그 판은 버립니다(ctl.arcade.cancel). 창을 열 때마다 설정과 우편함을 다시 확인합니다(refresh)."""
import random

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from ssalmeok.core.arcade import GAME_BY_ID, GAMES, week_end
from ssalmeok.core.arcade.word_rain import load_words
from ssalmeok.net.policy import server_now
from ssalmeok.paths import resource_path
from ssalmeok.ui import sound as arcade_sound
from ssalmeok.ui.online import message
from ssalmeok.ui.theme.consts import ARCADE_TABS, ARCADE_W
from ssalmeok.ui.theme.style import font_spec, qfont
from ssalmeok.ui.widgets.common import button, clear, label, set_tip
from ssalmeok.ui.widgets.dialog import confirm
from ssalmeok.ui.widgets.popup import PopupWindow, modal, modal_active
from ssalmeok.ui.widgets.rows import RowsMixin
from ssalmeok.ui.windows.arcade.crate import CrateView
from ssalmeok.ui.windows.arcade.day_field.view import DayFieldView
from ssalmeok.ui.windows.arcade.garden import GardenView
from ssalmeok.ui.windows.arcade.map import ArcadeMap
from ssalmeok.ui.windows.arcade.night_farm.view import NightFarmView
from ssalmeok.ui.windows.arcade.pause import QUIT_BODY, QUIT_NO, QUIT_TITLE, QUIT_YES
from ssalmeok.ui.windows.arcade.whack import WhackView
from ssalmeok.ui.windows.arcade.word_rain import FIELD_H, WordRainView
from ssalmeok.view.arcade import (board_rows, card_lines, countdown_text, last_podium_rows, last_text, podium_rows, quest_target,
                                  quest_text, result_lines, rules_text)
from ssalmeok.view.arcade_map import SOON
from ssalmeok.view import sound as sound_text
from ssalmeok.view.sound import music_for, new_best

GAMES_TAB, HALL_TAB = (ARCADE_TABS.index(n) for n in ("게임", "명예의 전당"))   # 탭 번호는 이름으로 찾음
LIST_H = FIELD_H + 90           # 목록 화면 높이 (게임 화면과 비슷하게: 화면을 바꿔도 창 크기가 그대로)
BOARD_ROWS = 10                 # 순위 판에 보이는 줄 수 (내가 그 밖이면 아래에 내 줄 한 줄)
LOGIN_HINT = "로그인하면 주간 순위를 볼 수 있어요"
FAME_LOGIN_HINT = "로그인하면 이번 주 1~3등과 지난 주 수상자를 볼 수 있어요"
FAME_EVERY_MS = 60 * 1000       # 명예의 전당 남은 시간을 고치는 간격
FAME_GAP = 16                   # 명예의 전당 두 칸(이번 주 | 지난 주) 사이
FAME_GAME_GAP = 16              # 명예의 전당 게임과 게임 사이 (이슈 #246, 어디까지가 한 게임인지 보이게)
FAME_COL_W = (ARCADE_W - 24 - 28 - 12 - FAME_GAP) // 2   # 한 칸 너비: 목록 여백 24, 카드 여백 28, 스크롤 막대 몫 12를 뺀 절반
_WORDS = {}                     # 게임 id -> 읽어 둔 단어 목록
DEBUG_GAMES = ()    # 공개 전이라 디버그 모드에서만 여는 게임 (GAMES 에 올리면 보통 길로도 열림. 낮의 들판 지키기는 공개해서 비어 있음)


def game_words(game_id):
    """게임의 단어 목록 (처음 한 번만 파일을 읽음)"""
    if game_id not in _WORDS:
        _WORDS[game_id] = load_words(resource_path(f"arcade/{game_id}/words_ko.txt"))
    return _WORDS[game_id]


class ArcadeWindow(RowsMixin, PopupWindow):
    KINDS = frozenset({"online", "cosmetics", "settings"})

    def __init__(self, win):
        super().__init__(win, "오락실", "arcadewin")
        self.arcade = self.ctl.start_arcade()
        self.arcade.changed.connect(self.on_config)
        self.arcade.finished.connect(self.on_finished)
        self.arcade.mail_arrived.connect(self.on_mail)
        self.sound = arcade_sound.ensure(self.ctl)     # 오락실 소리 (설정 arcade_sound, 이슈 #299)
        self.sound.hold(True, "window")                 # 창이 보일 때(showEvent)부터 냄
        self.state = "list"             # list / game / waiting(서버 답을 기다림) / result
        self.tab = GAMES_TAB            # 목록 화면의 탭 (ARCADE_TABS 의 번호). 창을 닫으면 게임 탭으로
        self.gid = None                 # 지금(마지막) 게임 id
        self.views = {}                 # 게임 id -> 게임 화면 (한 번 만들어 다시 씀)
        self.view = None
        self.notice = ""                # 새 우편 안내 (목록 맨 위, [닫기]로 지움)
        self.expanded = None            # 순위 판을 연 게임 id
        self.boards = {}                # 게임 id -> 받은 순위 (로그인하지 않았으면 None)
        self.board_err = {}             # 게임 id -> 순위를 받지 못한 까닭 (한국어)
        self.loading = set()            # 순위를 받는 중인 게임 id
        self.best = {}                  # 게임 id -> 내 이번 주 최고 점수
        self.trial = None               # 디버그 창에서 고른 또르르 텃밭의 밭·딱 열 상자의 규칙 (play_trial)
        self.user = None                # 순위·최고 점수를 받은 사용자 (로그인이 바뀌면 다 버림)
        self._map_shape = None          # 마지막으로 맞춘 맵(말풍선·순위 판·우편 띠)의 모양 (같으면 손대지 않음)
        self.last_score = 0
        self.last_seconds = 0.0
        self._shape = None              # 마지막으로 그린 목록의 모양 (같으면 키 입력마다 다시 만들지 않음)
        self.fame_box = None            # 명예의 전당 카드
        self.fame_time = None           # 정산까지 남은 시간 글자
        self.now = server_now           # 서버 시각 (테스트에서 바꿈)
        self._fame_reloaded = None      # 주가 끝나 순위를 다시 받은 그 끝 시각 (한 번만)
        self.fame_timer = QTimer(self)
        self.fame_timer.setInterval(FAME_EVERY_MS)
        self.fame_timer.timeout.connect(self.tick_fame)
        self.fame_timer.start()

        self._small_pos = self._big_pos = None      # [크게] 로 키우기 전 자리 / 키운 뒤 자리
        self.stack = QStackedWidget()
        self.stack.setObjectName("clear")
        self.stack.setFixedWidth(ARCADE_W)
        self.tab_btns = self.make_tabs(ARCADE_TABS, self.select_tab)
        self.tabs_bar = self.tab_btns[0].parentWidget()     # 탭 줄: 목록 화면(list_page)의 맨 위 (게임·결과 화면에는 없음)
        self.outer.removeWidget(self.tabs_bar)
        self.list_page = clear(QWidget())
        list_lay = QVBoxLayout(self.list_page)
        list_lay.setContentsMargins(0, 0, 0, 0)
        list_lay.setSpacing(0)
        list_lay.addWidget(self.tabs_bar)
        self.scroll = self.make_scroll(LIST_H)
        self.scroll.setMinimumSize(ARCADE_W, 0)            # 높이는 탭 줄을 뺀 나머지 (탭 줄 높이는 글꼴마다 달라서 레이아웃에 맡김)
        self.scroll.setMaximumSize(ARCADE_W, 16777215)
        self.map = ArcadeMap()
        self.map.set_games(GAMES)
        self.map.picked.connect(self.on_pick)
        self.map.bubble.start.connect(lambda: self.play(self.picked_game()))
        self.map.bubble.board.connect(lambda: self.toggle_board(self.picked_game()))
        self.map.board.back.connect(lambda: self.toggle_board(self.expanded))
        self.map.board.start.connect(lambda: self.play(self.expanded))
        self.map.strip.open_mail.connect(self.open_mail)
        self.map.strip.dismiss.connect(self.clear_notice)
        self.map.sound_clicked.connect(self.toggle_sound)
        self.sync_sound_btn()
        self.map_page = clear(QWidget())
        map_lay = QVBoxLayout(self.map_page)
        map_lay.setContentsMargins(0, 0, 0, 0)
        map_lay.addWidget(self.map, 0, Qt.AlignHCenter | Qt.AlignTop)
        map_lay.addStretch(1)
        self.list_stack = QStackedWidget()               # 게임 탭은 맵, 명예의 전당 탭은 스크롤 목록
        self.list_stack.setObjectName("clear")
        self.list_stack.addWidget(self.map_page)
        self.list_stack.addWidget(self.scroll)
        list_lay.addWidget(self.list_stack)
        self.list_page.setFixedSize(ARCADE_W, LIST_H)      # 탭 줄까지 합쳐 LIST_H (화면을 바꿔도 창 크기 그대로)
        self.stack.addWidget(self.list_page)
        self.game_page = clear(QWidget())
        self.game_lay = QVBoxLayout(self.game_page)
        self.game_lay.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.game_page)
        self.result_page = clear(QWidget())
        self.result_lay = QVBoxLayout(self.result_page)
        self.result_lay.setContentsMargins(0, 0, 0, 0)
        self.result_box = None
        self.stack.addWidget(self.result_page)
        self.outer.addWidget(self.stack)
        self.style_tabs()
        self.refresh_list()

    # ----- 탭 -----
    def style_tabs(self):
        for i, b in enumerate(self.tab_btns):
            b.setChecked(i == self.tab)

    def select_tab(self, i):
        if i != self.tab:
            self.tab = i
            self.scroll.verticalScrollBar().setValue(0)
            self.close_map()                        # 다른 탭으로 가면 말풍선·순위 판을 닫음
        self.style_tabs()
        if self.page_name() == "list":
            self.refresh_list(keep=0)

    # ----- 화면 바꾸기 -----
    # 탭 줄은 목록 화면(list_page) 안에 있어서 게임·결과 화면으로 바뀌면 같이 가려집니다.
    def page_name(self):
        w = self.stack.currentWidget()
        return "list" if w is self.list_page else "game" if w is self.game_page else "result"

    def set_page(self, page):
        """목록 / 게임 / 결과로 바꿈. 키워 둔 게임 화면은 게임에서만 큼"""
        if page is not self.game_page and hasattr(self.view, "fold"):
            self.view.fold()
        self.stack.setCurrentWidget(page)
        self.sync_music()

    # ----- 소리 -----
    def sync_music(self):
        """지금 화면의 배경음악 (목록·맵 / 게임마다 / 결과는 없음)"""
        self.sound.music(music_for(self.page_name(), self.gid))

    def toggle_sound(self):
        """맵의 소리 버튼: 설정 arcade_sound 를 뒤집음 (설정 창 스위치와 같은 값, 바뀜 알림으로 버튼·소리가 따름)"""
        if self.sound.available():
            self.ctl.set_switch(sound_text.KEY, not self.ctl.switch(sound_text.KEY))

    def sync_sound_btn(self):
        self.map.set_sound(self.ctl.switch(sound_text.KEY), self.sound.available())

    def fit_stack(self):
        """[크게] / [작게]: 창을 게임 화면 크기에 맞추고, 화면 밖으로 나가지 않게 옮김 (작아지면 있던 자리로)"""
        big = bool(getattr(self.view, "big", False))
        before = self.pos()
        self.stack.setFixedWidth(self.view.sizeHint().width() if big else ARCADE_W)
        self.outer.activate()
        self.adjustSize()
        if not self.isVisible() or self.docked():
            return
        if big:
            x, y = self.fit_pos(self.x(), self.y(), self)
            self.move(x, y)
            self._small_pos, self._big_pos = before, self.pos()
        elif self._small_pos is not None:
            if self.pos() == self._big_pos:                 # 키운 동안 옮겼으면 그 자리에 둠
                self.move(self._small_pos)
            self._small_pos = None

    def leave_game(self):
        """게임 화면을 떠남: 하던 판은 버림. 이미 끝나 마지막 연출만 남은 판이면 점수를 보냄"""
        if self.view is None:
            return
        if self.is_settled():
            self.view.finish()
            return
        running = self.view.running
        self.view.stop()
        if running:
            self.arcade.cancel()

    def is_settled(self):
        return hasattr(self.view, "settled") and self.view.settled()

    def show_list(self):
        self.leave_game()
        self.state = "list"
        self.refresh_list()
        self.set_page(self.list_page)

    def view_for(self, game_id):
        """게임 화면 (게임마다 한 번 만들어 다시 씀)"""
        view = self.views.get(game_id)
        if view is None:
            make = {"word_rain": lambda: WordRainView(self.ctl, game_words("word_rain"), random.Random()),
                    "whack": lambda: WhackView(self.ctl, random.Random()),
                    "night_farm": lambda: NightFarmView(self.ctl, random.Random()),
                    "day_field": lambda: DayFieldView(self.ctl, random.Random()),
                    "garden": lambda: GardenView(self.ctl, random.Random()),
                    "crate": lambda: CrateView(self.ctl, random.Random())}
            view = make[game_id]()
            view.sound = self.sound
            view.ended.connect(self.on_ended)
            view.quit_asked.connect(self.ask_quit)
            if hasattr(view, "began"):
                view.began.connect(lambda: self.on_began(game_id))
            if hasattr(view, "resized"):
                view.resized.connect(self.fit_stack)
            self.views[game_id] = view
            self.game_lay.addWidget(view)
        return view

    def debug_mode(self):
        """이 창을 띄운 기본 창이 디버그 모드인지 (소스 실행. exe 에서는 늘 아님)"""
        return bool(getattr(self.parent(), "debug", False))

    def play_debug(self, game_id, rng=None):
        """디버그 모드에서만: 아직 GAMES 에 없는 게임(공개 전)도 play 와 같은 길로 시작 (디버그 창의 [낮의 들판 시험])"""
        if self.debug_mode() and game_id in DEBUG_GAMES:
            self.play(game_id, rng=rng, debug=True)

    def play_trial(self, rule_id, game_id="garden"):
        """디버그 모드에서만: 또르르 텃밭·딱 열 상자를 고른 규칙으로 해 봄 (디버그 창). 순위·최고 기록에는 들어가지 않음"""
        if self.debug_mode():
            self.play(game_id, trial=rule_id)

    def play(self, game_id, words=None, rng=None, debug=False, trial=None):
        """게임 시작 (words / rng 는 테스트에서 바꿔 끼움, words 는 단어 소나기에만).
        debug: 디버그 모드면 GAMES 에 없는 게임도 엶 (play_debug, 결과 화면의 [다시]).
        trial: 디버그 모드면 또르르 텃밭·딱 열 상자를 이 규칙으로 함. 서버 판을 열지 않아 결과가 이 컴퓨터에만 보임"""
        if game_id not in GAME_BY_ID and not (debug and self.debug_mode() and game_id in DEBUG_GAMES):
            return
        view = self.view_for(game_id)
        if self.view is not None and self.view is not view:     # 다른 게임 화면에서 바로 옴 (디버그 창의 시험 등): [목록으로]처럼
            self.leave_game()                                   # 하던 판은 버림 (숨은 채 타이머가 돌다 끝을 새 게임 이름으로 보내지 않게)
        if words is not None and game_id == "word_rain":
            view.words = list(words)
        view.rng = rng if rng is not None else random.Random()
        for gid, v in self.views.items():
            v.setVisible(gid == game_id)
        self.gid = game_id
        self.view = view
        self.trial = trial if hasattr(view, "trial") and self.debug_mode() else None
        if hasattr(view, "trial"):
            view.trial = self.trial
        self.state = "game"
        self.sound.prepare(game_id)
        self.sound.sfx("ui_start")
        self.set_page(self.game_page)
        if self.trial:
            self.arcade.cancel()                            # 하던 순위 판의 번호로 시험 점수를 보내지 않게
        elif not hasattr(view, "began"):
            self.arcade.begin(game_id)
        if hasattr(view, "best_score"):                     # 낮의 들판·또르르 텃밭·딱 열 상자: 이번 주 내 최고를 넘는 순간을 알림
            view.best_score = None if self.trial else self.best.get(game_id)
        view.start()
        self.activateWindow()
        view.focus_input()

    def on_began(self, game_id):
        """소개를 넘겨 판이 시작됨: 서버 판을 엶. GAMES 에 없는 게임(디버그 모드로 연 공개 전 게임)은 서버가 모르므로 열지 않음
        (끝날 때 ctl.arcade.end 는 열린 판이 없으니 서버에 묻지 않고 이 컴퓨터 결과만 돌려줌)"""
        if game_id in GAME_BY_ID:
            self.arcade.begin(game_id)

    def ask_quit(self):
        """판 도중 [‹ 나가기]·멈춤 화면의 [나가기] (이슈 #197): 멈추고 묻고, [그만두기] 면 판을 버리고 맵, 아니면 이어 함.
        버린 판은 서버에 끝을 보내지 않아 점수·순위·일일 퀘스트에 들어가지 않음 (창을 닫을 때와 같음)"""
        view = self.view
        if view is None:
            return
        if not view.running:                                # 판을 시작하기 전(오늘의 밤 소개): 묻지 않고 맵으로
            self.show_list()
            return
        if self.is_settled():                               # 끝난 판의 마지막 연출: 묻지 않고 결과로
            view.finish()
            return
        view.pause()
        with modal():
            ok = self.confirm(QUIT_TITLE, QUIT_BODY, QUIT_YES, QUIT_NO, danger=True)
        if self.view is not view or not view.running:          # 묻는 동안 창을 닫음 등
            return
        if ok:
            self.show_list()
        else:
            view.resume()

    def confirm(self, title, text, yes, no="취소", danger=False):
        """확인 상자 (테스트가 바꿔 끼우는 자리)"""
        return confirm(self, title, text, yes, no, danger=danger)

    def on_ended(self, score, counts, seconds):
        """판이 끝남: 결과는 ctl.arcade 가 finished 로 (바로 또는 서버 답이 온 뒤)"""
        self.state = "waiting"
        self.last_score = int(score)
        self.last_seconds = float(seconds)
        self.show_result(None)
        self.arcade.end(self.gid, score, counts, seconds)

    def on_finished(self, res):
        if self.state == "waiting" and self.is_mine(res) and new_best(res, self.best.get(self.gid)):
            self.sound.sfx("best")
        if res.get("best") is not None and self.gid is not None:     # 서버가 알려 준 이번 주 내 최고
            self.best[self.gid] = res["best"]
            self.boards.pop(self.gid, None)                              # 순위는 다음에 펼칠 때 다시 받음
        if self.state != "waiting" or not self.is_mine(res):     # 창을 닫았거나 새 판 중이거나 지난 판의 답: 화면만 맞춤
            if self.page_name() == "list" and self.isVisible():
                self.refresh_list()
            return
        self.state = "result"
        self.show_result(res)

    def is_mine(self, res):
        """기다리던 판의 결과인지 (점수와 게임 시간이 끝낸 판과 같음). 닫은 뒤 늦게 온 지난 판의 답을 새 판 결과로 보이지 않게"""
        return int(res.get("score", -1)) == self.last_score and abs(float(res.get("seconds", -1.0)) - self.last_seconds) < 1e-6

    def show_result(self, res):
        """결과 화면. res 가 None 이면 '결과를 확인하는 중…'"""
        if self.result_box is not None:
            self.result_box.hide()
            self.result_box.deleteLater()
        box = clear(QWidget())
        lay = QVBoxLayout(box)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(10)
        lay.addStretch(2)
        game = GAME_BY_ID.get(self.gid) or {"name": ""}
        lay.addWidget(label(game["name"], "hdr", Qt.AlignCenter))
        lines = result_lines(res) if res is not None else [f"{self.last_score:,}점"]
        lay.addWidget(label(lines[0], "total", Qt.AlignCenter))
        if res is None:
            lay.addWidget(label("결과를 확인하는 중…", "lsub", Qt.AlignCenter))
        else:
            for text in lines[1:]:
                lb = label(text, "ltext", Qt.AlignCenter)
                lb.setWordWrap(True)
                lay.addWidget(lb)
            quest = quest_text(res.get("runs_today"), quest_target(self.quest_cfg()))
            if quest:
                lay.addSpacing(6)
                lay.addWidget(label(quest, "lgold", Qt.AlignCenter))
        lay.addSpacing(18)
        if res is None:                             # 기다리는 동안은 버튼 없음 (✕ 로 닫으면 결과는 나중에 들어오고 목록으로)
            lay.addStretch(3)
            self.result_box = box
            self.result_lay.addWidget(box)
            self.set_page(self.result_page)
            return
        btns = clear(QWidget())
        bl = QHBoxLayout(btns)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(10)
        bl.addStretch(1)
        bl.addWidget(button("다시", "buy", lambda _=False: self.play(self.gid, debug=True, trial=self.trial)))
        bl.addWidget(button("목록으로", "ghost", lambda _=False: self.show_list()))
        bl.addStretch(1)
        lay.addWidget(btns)
        lay.addStretch(3)
        self.result_box = box
        self.result_lay.addWidget(box)
        self.set_page(self.result_page)

    def quest_cfg(self):
        """일일 퀘스트 설정 (ctl.quest 가 받아 둔 것, 아직 없으면 None: 결과 화면의 퀘스트 줄을 보이지 않음)"""
        quest = getattr(self.ctl, "quest", None)
        return getattr(quest, "cfg", None)

    # ----- 순위 -----
    def _check_user(self):
        """로그인한 사용자가 바뀌었으면 받아 둔 순위·최고 점수를 버립니다. 바뀌었으면 True"""
        on = getattr(self.ctl, "online", None)
        uid = on.auth.user_id if on is not None and on.enabled and on.logged_in else None
        if uid == self.user:
            return False
        self.user = uid
        self.boards, self.board_err, self.best = {}, {}, {}
        self.loading.clear()
        return True

    def reload(self):
        """창을 열 때: 설정·우편함 확인, 로그인했으면 게임마다 이번 주 순위(내 최고 점수)를 다시 받음"""
        self.arcade.refresh()
        self._check_user()
        self.boards.clear()
        self.board_err.clear()
        if self.user is not None:
            for g in GAMES:
                self.load_board(g["id"])
        if self.state in ("list",):
            self.refresh_list()                     # 펼쳐 둔 순위는 refresh_list 가 다시 받음 (로그인하지 않았으면 바로 안내)

    def toggle_board(self, game_id):
        """순위 판을 열거나(그 게임기를 고르고) 닫음(말풍선으로 돌아감)"""
        if game_id not in GAME_BY_ID:
            return
        if self.expanded == game_id:
            self.expanded = None
        else:
            self.pick(game_id)
            self.expanded = game_id
            if game_id not in self.boards:
                self.load_board(game_id)
        self.refresh_list()

    # ----- 맵 -----
    def pick(self, game_id):
        """그 게임의 게임기를 고르고 말풍선을 엶 (None 이면 풀기)"""
        g = GAME_BY_ID.get(game_id)
        self.map.pick(None if g is None else g["slot"])

    def picked_game(self):
        """고른 게임기의 게임 id ('준비 중'이나 고르지 않았으면 None)"""
        slot = self.map.picked_slot
        if slot is None:
            return None
        gid = self.map.spot(slot).gid
        return None if gid == SOON else gid

    def on_pick(self, slot):
        """고른 칸이 바뀜: 말풍선 내용을 넣고 띄움. 다른 게임을 고르면 열어 둔 순위 판은 닫음"""
        gid = self.picked_game()
        if self.expanded is not None and self.expanded != gid:
            self.expanded = None
            self.map.show_board(False)
        if slot is None:
            self._map_shape = None
            return
        self.sound.sfx("ui_pick")
        if gid is None:
            self.map.bubble.show_soon()
        else:
            self.map.bubble.show_game(GAME_BY_ID[gid], self.best_text(gid))
        self._map_shape = None
        self.map.place_bubble()
        self.sync_map()

    def close_map(self):
        self.expanded = None
        self.map.pick(None)

    def best_text(self, game_id):
        return card_lines(GAME_BY_ID[game_id], self.best.get(game_id))[2]

    def map_shape(self):
        on = getattr(self.ctl, "online", None)
        return (self.map.picked_slot, self.expanded, self.user, self.notice, self.ctl.look_ids()[1],
                bool(on is not None and on.enabled), on.nickname if on is not None else "",
                tuple(sorted(self.best.items())), tuple(sorted(self.loading)), tuple(sorted(self.board_err.items())),
                tuple((k, id(v)) for k, v in sorted(self.boards.items())))

    def sync_map(self):
        """맵의 말풍선 최고 점수·순위 판·우편 띠를 지금 상태에 맞춤. 모양이 같으면 손대지 않음 (누르던 버튼이 사라지지 않게)"""
        shape = self.map_shape()
        if shape == self._map_shape:
            return
        self._map_shape = shape
        self.map.set_font_id(self.ctl.look_ids()[1])
        self.map.set_notice(self.notice)
        gid = self.picked_game()
        if gid is not None and self.map.bubble.has_game:
            self.map.bubble.set_best(self.best_text(gid))
            if self.map.bubble.isVisible():
                self.map.place_bubble()
        if self.expanded is not None:
            self.fill_board(self.expanded)
        if self.map.board.isVisible() != (self.expanded is not None):
            self.map.show_board(self.expanded is not None)

    def load_board(self, game_id):
        if game_id in self.loading:
            return
        self.loading.add(game_id)
        self.board_err.pop(game_id, None)
        user = self.user

        def done(board, err):
            if user != self.user:
                return                          # 그새 로그인이 바뀜
            self.loading.discard(game_id)
            if err is not None:
                self.board_err[game_id] = message(err)
                self.boards.pop(game_id, None)
            else:
                self.boards[game_id] = board
                if board is not None:
                    me = board.get("me")
                    self.best[game_id] = me["best"] if me else None
            if self.isVisible() and self.page_name() == "list":
                self.refresh_list()
        self.arcade.board(game_id, done)

    # ----- 목록 -----
    def refresh_list(self, keep=None):
        if modal_active():
            self.defer({"all"})
            return
        self.take_pending()
        gid = self.expanded
        if gid is not None and gid not in self.boards and gid not in self.board_err and gid not in self.loading:
            self.load_board(gid)                    # 열어 둔 순위를 아직 받지 않음 (로그인 바뀜·판이 끝나 버린 뒤)
        if self.tab == GAMES_TAB:
            self.list_stack.setCurrentWidget(self.map_page)
            self.fame_time = None
            self.sync_map()
            self._shape = self.list_shape()
            return
        self.list_stack.setCurrentWidget(self.scroll)
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        if self.notice:
            ml, rl = self.card(lay)
            self.text_block(ml, "우편", self.notice)
            rl.addWidget(button("우편함 열기", "buy", lambda _=False: self.open_mail()), 0, Qt.AlignRight)
            rl.addWidget(button("닫기", "ghost", lambda _=False: self.clear_notice()), 0, Qt.AlignRight)
        self.fame_time = None
        self.fame_panel(lay)
        lay.addStretch(1)
        self.swap(self.scroll, content, keep)
        self._shape = self.list_shape()

    def list_shape(self):
        """목록 모양을 정하는 것들. 같으면 다시 만들지 않음 (누르던 [시작]·카드가 떼기 전에 지워지지 않게)"""
        on = getattr(self.ctl, "online", None)
        return (self.tab, self.notice, self.expanded, self.user, self.ctl.look_ids()[1],
                bool(on is not None and on.enabled), on.nickname if on is not None else "",
                tuple(sorted(self.best.items())), tuple(sorted(self.loading)), tuple(sorted(self.board_err.items())),
                tuple((k, id(v)) for k, v in sorted(self.boards.items())))

    # ----- 명예의 전당 -----
    def fame_ends(self):
        """이번 주가 끝나는 때 (epoch 초): 받은 순위의 ends_at, 없으면 서버 시각으로 계산한 다음 월요일 0시"""
        for g in GAMES:
            b = self.boards.get(g["id"])
            if b and b.get("ends_at"):
                return b["ends_at"]
        return week_end(self.now())

    def tick_fame(self):
        """남은 시간 글자만 고침. 주가 끝났으면(0 이하) 순위를 한 번 다시 받음 (그때 서버가 지난 주를 정산)"""
        ends = self.fame_ends()
        left = ends - self.now()
        if self.fame_time is not None:              # 명예의 전당 탭이 보일 때만 글자가 있음
            try:
                self.fame_time.setText(countdown_text(left))
            except RuntimeError:                    # 이미 지운 글자 (목록을 다시 만듦)
                pass
        if left <= 0 and self._fame_reloaded != ends and self.isVisible() and self.page_name() == "list":
            self._fame_reloaded = ends
            self.reload()

    def fame_panel(self, lay):
        box = QFrame()
        box.setObjectName("lvcur")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 10, 14, 10)
        bl.setSpacing(4)
        head = clear(QWidget())
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(label("명예의 전당", "hdr"))
        hl.addStretch(1)
        self.fame_time = label(countdown_text(self.fame_ends() - self.now()), "lgold")
        hl.addWidget(self.fame_time)
        bl.addWidget(head)
        self.fame_box = box
        lay.addWidget(box)

        def note(text, into=bl, obj="lsub"):
            lb = label(text, obj)
            lb.setWordWrap(True)
            into.addWidget(lb)

        if self.user is None:
            note(FAME_LOGIN_HINT)
        else:
            on = getattr(self.ctl, "online", None)
            nick = on.nickname if on is not None else None
            for i, g in enumerate(GAMES):
                if i:
                    bl.addSpacing(FAME_GAME_GAP)
                bl.addWidget(label(g["name"], "rname"))
                self.fame_game(bl, g["id"], nick, note)
            bl.addSpacing(FAME_GAME_GAP)                       # 마지막 게임과 아래 안내 줄 사이도 같은 여백
        note(rules_text(self.arcade.cfg))

    def fame_game(self, bl, game_id, nick, note):
        """게임 하나: 이번 주 1~3등 | 지난 주 1~3등 (두 칸)"""
        if game_id in self.board_err:
            note(f"순위를 불러오지 못했어요. {self.board_err[game_id]}")
            return
        board = self.boards.get(game_id)
        if board is None:
            note("불러오는 중…")
            return
        row = clear(QWidget())
        cols = QHBoxLayout(row)
        cols.setContentsMargins(0, 2, 0, 0)
        cols.setSpacing(FAME_GAP)
        for head, rows, empty in (("이번 주", [(r, n, sc, m, "") for r, n, sc, m in podium_rows(board, nick)],
                                   "이번 주 기록이 아직 없어요"),
                                  ("지난 주", [(r, n, sc, False, g) for r, n, sc, g in last_podium_rows(board)],
                                   "지난 주 기록이 없어요")):
            col = clear(QWidget())
            cl = QVBoxLayout(col)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(2)
            cl.addWidget(label(head, "lsub"))
            for r in rows:
                cl.addWidget(self.fame_row(*r))
            if not rows:
                note(empty, cl)
            cl.addStretch(1)
            cols.addWidget(col, 1)
        bl.addWidget(row)

    def fame_row(self, rank, nick, score, mine, gems):
        row = clear(QWidget())
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        obj = "lhot" if mine else "ltext"
        hl.addWidget(label(f"{rank}", obj, Qt.AlignRight | Qt.AlignVCenter, 14))
        fm = QFontMetrics(qfont(font_spec(self.ctl.look_ids()[1], 10, "bold")))      # 굵은 글자로 재서 넉넉하게
        rest = 14 + fm.horizontalAdvance(score) + (fm.horizontalAdvance(gems) + 6 if gems else 0) + 6 * 2 + 4
        shown = fm.elidedText(nick, Qt.ElideRight, max(30, FAME_COL_W - rest))     # 남는 너비에 맞춰 … 으로 줄임 (카드가 창 밖으로 넘지 않게)
        nl = label(shown, obj)
        nl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)                # 닉네임 길이가 칸 너비를 밀어내지 않게
        if shown != nick:
            set_tip(nl, nick)
        hl.addWidget(nl, 1)
        hl.addWidget(label(score, "lgold", Qt.AlignRight | Qt.AlignVCenter))
        if gems:
            hl.addWidget(label(gems, "lsub", Qt.AlignRight | Qt.AlignVCenter))
        return row

    def clear_notice(self):
        self.notice = ""
        self.refresh_list()

    def fill_board(self, game_id):
        """순위 판 내용: 로그인 전 안내·불러오는 중·오류(다시 불러오기)·10줄과 내 줄·지난 주 1등·정산까지 남은 시간"""
        g = GAME_BY_ID[game_id]
        head, rows, foot, btns = [], [], [], []
        on = getattr(self.ctl, "online", None)
        board = self.boards.get(game_id)
        if game_id in self.board_err:
            foot.append(f"순위를 불러오지 못했어요. {self.board_err[game_id]}")
            btns.append(("다시 불러오기", lambda: self.retry_board(game_id), "arcmap_ghost"))
        elif game_id in self.loading or game_id not in self.boards:
            foot.append("불러오는 중…")
        elif board is None:
            foot.append(LOGIN_HINT)
            if on is not None and on.enabled:
                btns.append(("계정 창 열기", self.win.open_account, "arcmap_ghost"))
        else:
            head = [last_text(board), countdown_text(self.fame_ends() - self.now())]
            all_rows = board_rows(board, on.nickname if on is not None else None)
            rows = all_rows[:BOARD_ROWS]
            if not all_rows:
                foot.append("이번 주 기록이 아직 없어요")
            me = board.get("me")
            if me and not any(r[3] for r in rows):
                foot.append((f"내 최고 {me['best']:,}점" + (f" · {me['rank']:,}등" if me.get("rank") else ""), "gold"))
        self.map.board.set_content(f"{g['name']} · 이번 주 순위", g.get("icon"), head, rows, foot, btns)

    def retry_board(self, game_id):
        self.load_board(game_id)
        self.refresh_list()

    # ----- 바뀜 -----
    def on_changed(self, kinds):
        if "settings" in kinds or "all" in kinds:
            self.sync_sound_btn()
        changed_user = self._check_user()
        if changed_user and self.user is not None:
            for g in GAMES:
                self.load_board(g["id"])
        if self.page_name() == "list" and self._shape != self.list_shape():
            self.refresh_list()                     # 모양이 같으면 다시 만들지 않음 (누르던 [시작]이 떼기 전에 지워지지 않게)

    def on_config(self):
        """설정이 바뀜: 명예의 전당의 보상 안내 글자를 다시 그림 (목록이 보일 때만, 게임 중이면 다음에 목록으로 올 때)"""
        if self.page_name() == "list" and self.isVisible():
            self.refresh_list()

    def open_mail(self):
        self.clear_notice()
        self.win.open_mailbox()

    def on_mail(self, text):
        """새 우편 안내: 창이 보일 때만 목록 맨 위에 (닫혀 있으면 MainWindow 가 안내 상자로)"""
        if not self.isVisible():
            return
        self.notice = f"{self.notice}\n{text}" if self.notice else text
        if self.page_name() == "list":
            self.refresh_list()

    # ----- 멈춤 / 닫기 -----
    def pause_game(self):
        if self.view is not None and self.view.running:
            self.view.pause()

    def changeEvent(self, e):
        t = e.type()
        if t == QEvent.ActivationChange and not self.isActiveWindow():
            self.pause_game()
        elif t == QEvent.WindowStateChange and self.isMinimized():
            self.pause_game()
        super().changeEvent(e)

    def keyPressEvent(self, e):
        key = e.key()
        if key == Qt.Key_Escape and self.view is not None and self.view.running and not self.view.paused:
            self.view.pause()                       # 판 중 Esc 는 멈춤 (멈춘 뒤 Esc 는 창 닫기)
            return
        if self.page_name() == "list" and self.tab == GAMES_TAB:
            if key == Qt.Key_Escape and self.expanded is not None:
                self.toggle_board(self.expanded)    # 순위 판 -> 말풍선 -> 창 순서로 닫음
                return
            if key == Qt.Key_Escape and self.map.picked_slot is not None:
                self.map.pick(None)
                return
            if key in (Qt.Key_Return, Qt.Key_Enter) and self.picked_game() is not None:
                self.play(self.expanded or self.picked_game())     # 순위 판이 열려 있어도 Enter 는 [시작]
                return
            if key in (Qt.Key_Left, Qt.Key_Right):
                self.map.keyPressEvent(e)
                return
        super().keyPressEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self.sync_music()
        self.sound.hold(False, "window")

    def hideEvent(self, e):
        self.pause_game()
        self.sound.hold(True, "window")
        super().hideEvent(e)

    def closeEvent(self, e):
        """판 도중에 닫으면 그 판은 버립니다. 다시 열면 목록"""
        self.leave_game()
        for view in self.views.values():
            if hasattr(view, "forget"):
                view.forget()                       # 그림을 많이 쓰는 게임은 닫을 때 놓아 줌
        self.state = "list"
        self.tab = GAMES_TAB                        # 다시 열면 게임 탭 (말풍선·순위 판 없이 맵만)
        self.close_map()
        self.style_tabs()
        self.sound.hold(True, "window")
        self.set_page(self.list_page)
        self.sound.close()                          # 곡을 멈추고 장치를 닫음 (다시 열면 showEvent 가 맵 곡부터)
        self.sound.hold(True, "window")
        super().closeEvent(e)
