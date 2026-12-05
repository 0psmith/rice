"""쌀먹 - 온라인 계정에 드는 값.

닉네임 바꾸기: 처음 정하는 닉네임(새 계정)은 무료이고, 이미 정한 닉네임을 바꿀 때 보석 NICK_GEMS 개를 씁니다.
보석은 이 컴퓨터의 농장 기록에 있어 서버는 보석을 보지 않습니다. 앱이 서버에서 닉네임을 바꾼 뒤에만 뺍니다
(ui/controller.py 의 Controller.change_nickname, Game.pay_gems)."""

NICK_GEMS = 10          # 닉네임을 바꿀 때 드는 보석
