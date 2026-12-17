"""쌀먹 Qt - 마이페이지 '효과' 탭 (이슈 #263). 예전 설정 창 '효과' 탭을 그대로 옮겼습니다.
가진 효과(영구 + 기간 중인 기간제)만 한 줄씩 스위치로 켜고 끕니다. 하나도 없으면 안내 한 줄.
켜고 끄는 규칙·저장·알림은 controller(set_effect_on), 목록과 글자는 view.cosmetics 입니다.
창(ui/windows/mypage.py)이 build() 로 내용을 받아 목록에 넣고, 효과가 바뀌면(changed: cosmetics / all) 다시 그립니다."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ssalmeok.view.cosmetics import OWNED_EMPTY, owned_effects, rent_desc

DESC = "화면 위에 움직이는 효과가 겹쳐요 (기본·미니 화면 모두) · 효과는 하나만 켜져요"


class EffectsTab:
    """마이페이지 '효과' 탭. page: MyPageWindow (ctl·game, 카드 줄을 만드는 RowsMixin)"""
    KINDS = frozenset({"cosmetics"})            # 이 탭을 다시 그릴 바뀜 ('all' 은 늘)

    def __init__(self, page, index):
        self.page = page
        self.index = index                      # MYPAGE_TABS 의 번호

    def wants(self, kinds):
        return "all" in kinds or bool(self.KINDS & kinds)

    def changed(self, kinds):
        """다시 그리기 전에 할 일 없음 (이 탭에만 남겨 두는 것이 없음)"""

    def left(self):
        """다른 탭으로 갔을 때 할 일 없음"""

    def build(self):
        page, ctl, g = self.page, self.page.ctl, self.page.game
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(12, 4, 12, 12)
        lay.setSpacing(8)
        page.section(lay, "효과")
        effects = owned_effects(g.farm, g.wall())                       # 기간 중인 기간제도 (이슈 #159)
        for e in effects:
            eid = e["id"]
            desc = rent_desc(g.rent_left("effect", eid), DESC) if g.rented("effect", eid) else DESC
            page.toggle(lay, e["name"], desc, ctl.effect_on(eid), lambda on, i=eid: ctl.set_effect_on(i, on))
        if not effects:
            page.text_block(page.card(lay)[0], OWNED_EMPTY, "")
        lay.addStretch(1)
        return content
