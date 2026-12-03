"""쌀먹 Qt - 화면 크기와 그림 이름 (Tk 버전 TA.py 의 2부 상수와 같은 값). 규칙·확률·가격은 data.py 에 있습니다."""

# ---------- 창·칸 크기 ----------
NORMAL_W = 1008                # 기본 화면 너비 (고정, 작물 카드가 정확히 6장 보임). 높이는 내용에 맞춰 자동
LV_BAR_W = 200                 # 레벨 진행 바 길이
CARD_W, CARD_H = 156, 196      # 작물 카드 크기 (그림 포함)
CARD_IMG = 64                  # 작물 카드 그림 크기
WHEEL_STEP = 40                # 휠 한 칸에 카드 영역이 움직이는 픽셀

# ---------- 그림 파일 이름 ----------
# images 폴더(프로젝트 폴더 안, exe에서는 exe 안)의 PNG. 없는 그림은 글자만 보입니다.
IMG_DIR = "images"
CROP_IMG = {"데이지": "daisy", "쌀": "rice", "호두": "walnut", "밤": "chestnut", "딸기": "strawberry",
            "인삼": "ginseng", "고추": "pepper", "배": "pear", "사과": "apple", "마늘": "garlic",
            "고구마": "sweetpotato", "별": "star"}
STAGE_IMG = ["{c}_1_seed", "sprout", "{c}_3_growing", "{c}_4_harvest"]    # 단계 0~3
MONEY_NAME = {"coin": "코인", "gem": "보석"}      # 재화 그림(coin_16px.png, gem_16px.png)이 없을 때 쓰는 글자
MONEY_IMG = 16                                    # 재화 그림 크기
BTN_IMG = 32                   # 상단 버튼 그림 크기 (btn_shop / btn_gacha / btn_notice / btn_settings / btn_minimize / btn_close .png)

# ---------- 부스트 표시 ----------
FIRE_GIF = "fire_clock_anim_24px.gif"     # 작물 부스트 중 표시 (images 폴더, 없으면 글자만)
MOUSE_GIF = "mouse_click_anim_24px.gif"   # 레벨 부스터 중 표시
BOOST_SLOT_H = 24                         # 부스트·재화 한 줄 높이 (GIF 높이)
BOOST_NAMES = {"crop": "작물", "level": "레벨"}
BOOST_ROWS = ("crop", "level")            # 위 줄: 코인으로 산 작물 부스트 / 아래 줄: 보석으로 산 레벨 부스터

# ---------- 미니 모드 ----------
MINI_W = 216                   # 미니 너비 (고정)
MINI_PAD = 12                  # 미니 좌우 여백
MINI_CLOCK_TOP = 8             # 미니 시계의 위쪽 여백
MINI_CLOCK_OVERLAP = 4         # 시계와 총합계 사이를 이만큼(픽셀) 더 좁힘 (클수록 가까워짐)
MINI_RADIUS = 16               # 미니 모서리 둥글기
MINI_CELL, MINI_GAP = 28, 3    # 미니 작물 칸 크기 / 간격 (그림은 TABLE_IMG=16픽셀)
MINI_COLS = 6                  # 미니 작물 한 줄에 보이는 칸 수 (6칸 = 너비 216)
MINI_ROWS = 2                  # 미니에서 한 번에 보이는 줄 수 (넘으면 마우스 휠로 위아래)
MINI_ROW_H = MINI_CELL + 2 * (MINI_GAP // 2 + 1)    # 미니 작물 한 줄의 높이 (32)
MINI_ARROW_H = 12              # 미니 작물 칸 위/아래의 ▲▼ 표시 줄 높이
MINI_TOTAL_PAD = 8             # 미니 총 횟수 좌우 여백
TABLE_IMG = 16                 # 미니 작물 칸 그림 크기

# ---------- 동물 움직임과 표시 ----------
SHEET_FPS = {"walk": 6, "idle": 6, "rest": 4}      # 시트 프레임 속도 기본값 (animals.json의 "fps"로 동물마다 바꿀 수 있음)
ANIMAL_BASE = 32                # 동물 그림 원본 크기 (px)
ANIMAL_ZOOM = 2                 # 화면에 걸어 다니는 동물 그림 배율 (32px x 배율)
ANIMAL_DISPLAY = ANIMAL_BASE * ANIMAL_ZOOM     # 화면에 보이는 동물 높이 (원본이 이보다 크면 줄여서, 작으면 정수 배로 키워서 이 안에 맞춤)
ANIMAL_FACE_RIGHT = True        # 동물 그림 원본이 오른쪽을 보고 있으면 True, 왼쪽이면 False
ANIMAL_SPEED_MIN = 20           # 걷는 속도 (px/초): 천천히 칠 때
ANIMAL_SPEED_MAX = 150          # 걷는 속도: 아주 빠르게 칠 때
ANIMAL_SPEED_PER_CPS = 12       # 초당 타자 1회당 늘어나는 속도
ANIMAL_ACCEL = 400              # 빨라질 때 가속 (px/초²)
ANIMAL_DECEL = 70               # 타자를 멈췄을 때 서서히 줄어드는 감속 (px/초²)
ANIMAL_REST_SEC = 30            # 키보드를 이만큼 안 치면 쉬는(앉는) 동작
ANIMAL_TICK_MS = 50             # 동물 위치·동작 갱신 간격

# ---------- 작업표시줄 걷는 동물 ----------
WALK_PAD = 4                    # 동물 창 높이 = 동물 그림 높이 + 이 여유(px)
WALK_WINDOW_EVERY = 20          # 이 횟수(50ms 단위)마다 창 위치·모니터 확인 (20 = 1초)
WALK_FULLSCREEN_EVERY = 6       # 이 횟수마다 전체 화면 프로그램 확인 (6 = 0.3초)

# ---------- 상점 창 ----------
SHOP_TABS = ["새 작물", "레벨업", "기능", "색상", "배경", "글꼴"]          # 상점 탭 이름 (화면에 보이는 글자)
SHOP_TAB_HEADERS = ["신규 작물", "작물 레벨업", "기능", "색상", "배경", "글꼴"]   # 탭마다 qt_shoplogic.shop_entries 의 구역 제목 (SHOP_TABS와 같은 순서)
SHOP_W, SHOP_LIST_H = 480, 420      # 상점 목록 너비 / 높이 (고정, 넘치면 마우스 휠로 스크롤)
SHOP_IMG = 32                       # 상점 줄의 작물 그림 크기
SHOP_FLASH_MS = 350                 # 산 줄이 반짝이는 시간

# ---------- 뽑기 창 ----------
GACHA_TABS = ["기능", "뽑기", "내 동물"]
GACHA_W, GACHA_H = 480, 420         # 뽑기 창 목록 너비 / 높이 (상점과 같은 크기)
DEX_BOX = 80                        # 도감 칸(그림 상자) 크기
DEX_COLS = 4                        # 도감 한 줄 칸 수
BANNER_W, BANNER_H = 384, 204       # 뽑기 배너 크기
PULL_BTN_W = 120                    # 뽑기 버튼 그림 너비 (원본 60x24의 2배)
POP_MS = 350                        # 뽑기 결과 그림이 커지며 나타나는 시간

# ---------- 공지 / 레벨 표 / 작물 정보 창 ----------
POPUP_W = 480                       # 세 창 목록 너비 (상점·뽑기와 같음)
NOTICE_NAME = "공지.md"             # releases/ 안의 공지 파일 (패치노트는 releases/<버전>.md, exe에는 releases 폴더째 묶음)
NOTICE_H = 360                      # 공지 글 상자 높이

# ---------- 업데이트 ----------
UPDATE_FIRST_MS = 5 * 1000          # 켠 뒤 첫 확인까지
UPDATE_EVERY_MS = 6 * 3600 * 1000   # 그 뒤 확인 간격 (GitHub API는 토큰 없이 IP당 시간당 60번까지)
UPDATE_NOTES_H = 300                # 업데이트 창 노트 상자 높이
LV_LIST_H = 400                     # 레벨 표 목록 높이
CROP_LIST_H = 320                   # 작물 정보 표 목록 높이 (고정)
INFO_IMG = 48                       # 작물 정보 창 성장 단계 그림 크기
ROW_H = 28                          # 표 한 줄 높이

# ---------- 설정 창 ----------
SETTINGS_LIST_H = 520               # 설정 창 목록 높이 (고정, 넘치면 마우스 휠로 스크롤)
SWITCH_W, SWITCH_H = 40, 22         # 켜고 끄는 스위치 크기

# ---- 배경 그림 (스킨 시트) ----
SKIN_DIR = "skins"             # skins\<스킨id>_normal_sheet.png / <스킨id>_mini_sheet.png (프레임을 가로로 이어 붙인 시트)
ART_NORMAL_ASPECT = NORMAL_W / 400    # 기본 화면 그림 프레임의 가로/세로 비율 (프레임 수를 세는 기준)
ART_MINI_ASPECT = 1.0                 # 미니 화면 그림 프레임 비율 (216 x 216)
BG_FPS = 4                     # 배경 애니메이션 초당 프레임 수
SKIN_THUMB_W, SKIN_THUMB_H = 80, 32   # 상점 목록의 스킨 그림 썸네일
EFFECT_DIR = "effects"          # effects\<묶음>\<효과id>_<normal/mini>_sheet.png (예: effects\weather\rain_normal_sheet.png)
SETTINGS_TABS = ["일반", "색상", "배경", "글꼴", "동물", "기록"]     # 설정 창 탭
