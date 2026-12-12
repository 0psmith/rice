"""쌀먹 - 작물 표 (이름, 해금 레벨, 가격, 자라는 데 필요한 타자 수, 작물 레벨표)와 자동 수확 가격.
숫자는 레벨디자인 v3 (이슈 #216, 작물 51종·1~20레벨): scripts/import_level_design.py 가 xlsx 에서 만든 level_design.py 를 읽습니다.
숫자를 바꾸려면 docs/design/level-design-v3.xlsx 를 고치고 스크립트를 다시 돌립니다 (이 파일의 표를 손으로 고치지 않음)."""
from ssalmeok.core.balance import level_design as _design

# 작물 (앱에 들어 있는 기본값. 실제로 쓰는 표는 이것과 서버 콘텐츠를 합친 것: core/content.py)
#   name   : 이름 (농장 저장 키)
#   unlock : 상점에서 살 수 있게 되는 플레이어 레벨
#   price  : 구입 코인 (0이고 unlock이 1이면 처음부터 가지고 시작)
#   steps  : [씨앗→새싹, 새싹→자라는 중, 자라는 중→수확 가능] 각 단계에 '새로' 필요한 타자 수
#   levels : 작물 레벨표. levels[0]이 1레벨. (그 레벨의 수확 코인, 그 레벨로 올리는 데 드는 코인)
# 그림 id(resources/images/<id>_*.png)는 core/content.py 의 CROP_IMG 가 같은 표에서 만듭니다.
CROPS = [{"name": c["name"], "unlock": c["unlock"], "price": c["price"], "steps": list(c["steps"]),
          "levels": list(c["levels"])} for c in _design.CROPS]
STAGE_NAMES = ["씨앗", "새싹", "자라는 중", "수확 가능"]
AUTO_PRICE = _design.AUTO_PRICE         # 자동 수확 (모든 작물에 적용)
CROP_BY_NAME = {c["name"]: c for c in CROPS}
