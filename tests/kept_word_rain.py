"""오락실에서 뺀 단어 소나기(core/arcade 의 RETIRED_GAMES, 이슈 #319)를 시험에서만 제자리(slot 2, 딱 열 상자 대신)에 되돌려 놓음.

공용 흐름(창·서버 통신·관리 칸)의 시험이 단어 소나기를 예시로 쓰고, 보관한 게임이 되살릴 수 있는 상태인지도 이것으로 확인합니다.
실제 게임 목록은 test_arcade_core.py, 새 게임으로 하는 창 시험은 test_crate_ui.py 가 봅니다.

쓰는 법: 시험 파일에 setUpModule() 을 두고 keep(unittest.addModuleCleanup), 또는 시험 묶음의 setUp 에서 keep(self.addCleanup)"""
from ssalmeok.core import arcade
from ssalmeok.core.balance import arcade as balance
from ssalmeok.net.arcade import COUNT_KEYS
from ssalmeok.view.admin import GAME_ROWS

ID, OUT = "word_rain", "crate"
ROWS = (("max_lps", "초당 최대 글자", "이보다 빠르게 친 판은 인정하지 않아요.", "글자"),
        ("stage_words", "단계당 단어", "이만큼 단어를 없앨 때마다 한 단계씩 올라요.", "개"))


def keep(add_cleanup):
    game = next(g for g in arcade.RETIRED_GAMES if g["id"] == ID)
    swaps = ((arcade.GAME_BY_ID, game), (balance.GAME_DEFAULTS, balance.RETIRED_DEFAULTS[ID]), (COUNT_KEYS, ("words", "letters", "stage")),
             (GAME_ROWS, ROWS))
    before = [(d, dict(d)) for d, _ in swaps]
    games = list(arcade.GAMES)

    def restore():
        for d, old in before:
            d.clear()
            d.update(old)
        arcade.GAMES[:] = games

    add_cleanup(restore)
    for (d, value), (_, old) in zip(swaps, before):         # 있던 자리(맨 앞)에
        d.clear()
        d.update({ID: value}, **{k: v for k, v in old.items() if k != OUT})
    arcade.GAMES[:] = [game] + [g for g in games if g["id"] != OUT]
