"""쌀먹 Qt - 화면 크기와 그림 이름 (Tk 버전 TA.py 의 2부 상수와 같은 값). 규칙·확률·가격은 core/balance/ 에 있습니다.
스킨·효과·글꼴·작물 그림 파일이 어디 있는지는 core/content.py 가 정합니다 (내장 resources/ 또는 받아 둔 서버 콘텐츠)."""
from ssalmeok.core.content import CROP_IMG, EFFECT_DIR, SKIN_DIR  # noqa: F401  (예전 import 자리: 정하는 곳은 core/content.py)

# ---------- 창·칸 크기 ----------
NORMAL_W = 1008                # 기본 화면 너비 (고정, 작물 카드가 정확히 6장 보임). 높이는 내용에 맞춰 자동
LV_BAR_W = 180                 # 레벨 진행 바 길이 (상단 바 폭 1006px 에 어느 글꼴·부스트·배율 표시로도 들어가게. 버튼을 대메뉴로 묶기 전 기준)
CARD_W, CARD_H = 156, 196      # 작물 카드 크기 (그림 포함)
CARD_IMG = 64                  # 작물 카드 그림 크기
STRIP_GAP_H = 8                # 기본 화면 작물 카드 아래 빈 자리 높이 (예전 가로 막대 자리, 창 높이가 그대로이게)

# ---------- 그림 파일 이름 ----------
# images 폴더(프로젝트 폴더 안, exe에서는 exe 안)의 PNG. 없는 그림은 글자만 보입니다.
IMG_DIR = "images"
# 작물 그림(단계 0~3)은 core.content.crop_file 이 찾습니다 (내장 작물: images/<CROP_IMG 이름>_1_seed.png 등, 새싹은 sprout.png)
MONEY_NAME = {"coin": "코인", "gem": "보석"}      # 재화 그림(coin_16px.png, gem_16px.png)이 없을 때 쓰는 글자
MONEY_TIP = {"coin": "코인\n작물 수확 시 얻음", "gem": "보석\n마우스 클릭 시 확률로 얻음"}  # 상단 바 재화 그림 말풍선 (숫자 말풍선은 전체 숫자)
MONEY_IMG = 16                                    # 재화 그림 크기
BTN_IMG = 32                   # 상단 버튼 그림 크기: 16px 도트 그림(btn_<이름>.png / btn_<이름>_pressed.png)을 2배로
BTN_GAP = 4                    # 상단 버튼 사이 간격 (우편함 버튼이 더해져 6 -> 4, 이슈 #100)
PIXEL_SRC = 16                 # 도트 그림 버튼 원본 크기 (btn_<이름>.png)
DIM_OPACITY = 0.35             # 막힌 그림 버튼(준비 중 등)을 그리는 불투명도

# ---------- 대메뉴 펼침 판 (ui/main/menu_panel.py, 목록은 view/menu.py) ----------
MENU_BTN = 32                  # 판의 그림 버튼 크기 (상단 버튼과 같음)
MENU_GAP = 4                   # 판의 버튼 사이 간격
MENU_PAD = 6                   # 판 둘레 여백 (위쪽은 ✕ 줄)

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
NORMAL_RADIUS = 10             # 기본 화면 모서리 둥글기 (바깥 테두리 기준, 이슈 #135)


def window_radius(mini):
    """창 모서리 둥글기: 미니 / 기본 화면"""
    return MINI_RADIUS if mini else NORMAL_RADIUS


MINI_CELL, MINI_GAP = 28, 3    # 미니 작물 칸 크기 / 간격 (그림은 TABLE_IMG=16픽셀)
MINI_ROW_H = MINI_CELL + 2 * (MINI_GAP // 2 + 1)    # 미니 작물 한 줄의 높이 (32)
MINI_CROPS_H = 2 * MINI_ROW_H + 2 * 12                # 미니 작물 칸 자리 높이 (밭 6칸 한 줄을 가운데에. 예전 2줄 + ▲▼ 줄 자리 그대로라 창 모양이 같음)
MINI_TOTAL_PAD = 8             # 미니 총 횟수 좌우 여백
TABLE_IMG = 16                 # 미니 작물 칸 그림 크기

# ---------- 매크로 의심 경고 (움직임 시간·크기는 view/macro.py) ----------
MACRO_RED = "#e5534b"           # 경고 띠·작물 카드 덧칠·?! 색 (스킨과 상관없이 늘 빨강)
MACRO_RED_HOT = "#ff6a60"       # 띠가 번쩍일 때의 밝은 빨강
MACRO_ON_RED = "#ffffff"        # 띠 위 글자색
DANGER_RED, DANGER_RED_HOVER = "#d9483f", "#e8625a"   # 되돌릴 수 없는 동작 버튼(#danger) 바탕 (스킨과 상관없이 늘 빨강, 글자 흰색)
LOAD_NOTE_MS = 8000            # 저장 파일 되돌림 안내 말풍선을 보이는 시간 (켤 때 한 번, 평소 안내보다 길게)
TELL_MS = 6000                 # 펫 편집기 오류 안내 말풍선을 보이는 시간
BASKET_FULL_RED = "#e8503a"     # 바구니가 꽉 찼을 때 경고색 (스킨과 상관없이 늘 같은 주황빛 빨강: 상단 바 숫자, 카드 '바구니 가득' 띠, 미니 바구니 동그라미)
BASKET_FULL_ON = "#ffffff"      # 그 경고색 위 글자색 (카드 '바구니 가득' 글자)
MACRO_SWEAT = "#8fd0ff"         # 작물 카드의 땀방울
MACRO_FX_MS = 60                # 경고 중 작물 카드 움직임(흔들림·땀방울) 갱신 간격 (경고 중이고 기본 화면이 보일 때만 돎)

# ---------- 동물 ----------
# 그림 크기·움직임 규칙의 숫자는 view/sprites.py 에 있습니다 (화면 없이 확인하려고).
ANIMAL_TICK_MS = 50             # 동물 위치·동작 갱신 간격

# ---------- 작업표시줄 걷는 동물 ----------
# 동물 창 높이 여유(WALK_PAD)는 view/monitors.py 에 있습니다.
WALK_WINDOW_EVERY = 20          # 이 횟수(50ms 단위)마다 창 위치·모니터 확인 (20 = 1초)
WALK_FULLSCREEN_EVERY = 6       # 이 횟수마다 전체 화면 프로그램 확인 (6 = 0.3초)

# ---------- 상점 창 ----------
SHOP_TABS = ["새 작물", "레벨업", "기능", "색상", "배경", "효과", "글꼴"]          # 상점 탭 이름 (화면에 보이는 글자). 탭마다의 구역 id 는 view.shop.SHOP_TAB_SECTIONS (같은 순서)
SHOP_W, SHOP_LIST_H = 480, 420      # 상점 목록 너비 / 높이 (고정, 넘치면 마우스 휠로 스크롤)
SHOP_IMG = 32                       # 상점 줄의 작물 그림 크기
PREVIEW_MS = 15_000                 # 상점 미리보기(스킨·글꼴·효과)가 저절로 끝날 때까지 (새로 미리보기하면 다시 셈, 이슈 #264)
PREVIEW_TICK_MS = 250               # 상점 미리보기 알림 줄의 남은 초를 고치는 간격
SHOP_FLASH_MS = 350                 # 산 줄이 반짝이는 시간

# ---------- 뽑기 창 ----------
GACHA_TABS = ["뽑기", "픽업", "이력"]          # 예전 '내 동물' 탭은 마이페이지 '내동물' 탭으로 옮김 (이슈 #158)
GACHA_W, GACHA_H = 480, 420         # 뽑기 창 목록 너비 / 높이 (상점과 같은 크기)
DEX_BOX = 80                        # 마이페이지 내동물 탭 칸(그림 상자) 크기
DEX_COLS = 4                        # 마이페이지 내동물 탭 한 줄 칸 수
BANNER_W, BANNER_H = 384, 204       # 뽑기 배너 크기
PULL_BTN_W = 120                    # 뽑기 버튼 그림 너비 (원본 60x24의 2배)
PULL10_BTN_W = 124                  # 10회 뽑기 버튼 그림 너비 (원본 62x24의 2배)
MULTI_COLS = 5                      # 연속 뽑기 결과 한 줄 칸 수
MULTI_PIC = 48                      # 연속 뽑기 결과 칸의 그림 자리 높이 (더 큰 그림은 줄임)
POP_MS = 350                        # 뽑기 결과 그림이 커지며 나타나는 시간

# ---------- 바구니 창 (ui/windows/basket.py) ----------
BASKET_LIST_H = 400                 # 바구니 목록 높이 (고정, 넘치면 마우스 휠로 스크롤)
BASKET_IMG = 64                     # 머리의 바구니 그림 크기 (sack_<단계>_64px.png)
SELL_SRC_W = 50                     # [판매] 버튼 원본 너비 (sell_button_*_50x24.png)
SELL_BTN_W = 100                    # [판매] 버튼 그림 너비 (원본 50x24의 2배)

# ---------- 오락실 창 (ui/windows/arcade) ----------
ARCADE_TABS = ["게임", "명예의 전당"]      # 오락실 창 목록 화면의 탭 이름 (게임 카드 목록 / 명예의 전당)
ARCADE_W, ARCADE_H = 480, 560       # 오락실 창 안쪽 너비 / 대략의 높이 (목록·게임·결과 화면이 같은 크기)
ARCADE_FPS = 30                     # 게임 화면을 다시 그리는 횟수(초당). 판의 시간은 실제로 지난 시간으로 셈

# ---------- 공지 / 레벨 표 / 작물 정보 창 ----------
POPUP_W = 480                       # 세 창 목록 너비 (상점·뽑기와 같음)
NOTICE_H = 360                      # 공지 창 글 상자 높이 (공지 + 패치노트)
NOTICE_TOP_H = 130                  # 그중 위쪽 공지 상자 높이 (나머지는 고른 버전의 패치노트)

# ---------- 업데이트 ----------
UPDATE_FIRST_MS = 5 * 1000          # 켠 뒤 첫 확인까지
SCALE_HINT_MS = 3 * 1000           # 켠 뒤 큰 모니터 화면 크기 안내까지 (view/scale.py, 컴퓨터마다 한 번)
UPDATE_EVERY_MS = 30 * 60 * 1000    # 그 뒤 확인 간격 30분 (GitHub API는 토큰 없이 IP당 시간당 60번까지)
UPDATE_NOTES_H = 300                # 업데이트 창 노트 상자 높이

# ---------- 서버 펫 ----------
PET_SYNC_FIRST_MS = 3 * 1000        # 켠 뒤 서버 정책(펫·배율·콘텐츠·시즌) 첫 확인까지 (받아 둔 것은 켤 때 바로 씀)
POLICY_CHECK_MS = 60 * 1000         # 그 뒤 정책 번호만 묻는 간격 (번호가 바뀌었을 때만 전체를 받음, ui/pet_sync.py)
POLICY_LIVE_MS = 10 * 60 * 1000     # 실시간 정책 알림(ADR 0006)이 살아 있을 때 정책 번호를 묻는 간격 (알림이 오면 바로)
POLICY_BELL_SPREAD_MS = 8 * 1000    # 정책 알림을 받고 묻기 전 0~이만큼 더 기다림 (켜 둔 모든 앱이 한순간에 서버를 부르지 않게)
PET_SYNC_EVERY_MS = 5 * 60 * 1000   # 예전 서버(정책 번호 없음)에서 전체를 받는 간격
POLICY_SEEN_MS = 5 * 60 * 1000      # 로그인한 앱이 '이 정책까지 받았어요'를 알리는 간격 (새 번호를 적용했을 때도 알림)
DUE_MAX_MS = 60 * 60 * 1000         # 예약 시각 타이머를 한 번에 거는 가장 긴 시간 (더 멀면 그때 다시 계산)
LV_LIST_H = 400                     # 레벨 표 목록 높이
LEVELUP_SRC_W = 62                  # [레벨업] 버튼 원본 너비 (62x24)
LEVELUP_BTN_W = 124                  # 작물 레벨 표 창 [레벨업] 버튼 그림 너비 (원본 62x24의 2배)
CROP_LIST_H = 320                   # 작물 정보 표 목록 높이 (고정)
INFO_IMG = 48                       # 작물 정보 창 성장 단계 그림 크기
ROW_H = 28                          # 표 한 줄 높이

# ---------- 설정 창 ----------
SETTINGS_LIST_H = 520               # 설정 창 목록 높이 (고정, 넘치면 마우스 휠로 스크롤)
SWITCH_W, SWITCH_H = 40, 22         # 켜고 끄는 스위치 크기
SLIDER_W = 140                      # 설정 창 슬라이더 너비 (작물 칸 투명도)

# ---------- 온라인 창 (계정 / 순위 / 권한) ----------
ACCOUNT_LIST_H = 520                # 계정 창 목록 높이 (고정, 넘치면 마우스 휠로 스크롤)
SOCIAL_LIST_H = 460                 # 순위 창 목록 높이 (친구 탭은 마이페이지로 옮김, 이슈 #158)
ROLES_LIST_H = 380                  # 권한 창 목록 높이
ADMIN_LIST_H = 520                  # 관리 창 목록 높이
ADMIN_TABS = ["배율", "초기화", "매크로 의심", "적용 현황", "오락실", "공지", "우편", "기록", "퀘스트"]      # 관리 창 탭
QUEST_TABS = ["일일", "주간", "도전과제"]   # 퀘스트 창 탭 (ui/windows/quests.py, 이슈 #160·#161. 번호는 QUEST_TABS.index(...))
QUEST_LIST_H = 460                  # 퀘스트 창 목록 높이
QUEST_DOT_MS = 1000                 # 도전과제 빨간 점을 다시 셀 때까지 모으는 시간 (농장 바뀜이 잦아서)
CONTENT_W = 600                     # 콘텐츠 관리 창 너비 (목록·편집기)
CONTENT_LIST_H = 520                # 콘텐츠 관리 창 목록 높이 (편집기는 아래 버튼 줄을 뺀 만큼)
FARM_ANIMAL = 32                    # 친구 농장 요약의 동물 그림 크기
MYPAGE_TABS = ["내 농장", "내동물", "도감", "친구"]   # 마이페이지 창 탭 (이슈 #156, 내동물·친구 #158, 도감 #157)
COLLECTION_TABS = ["작물", "배경", "동물", "효과", "테두리"]   # 마이페이지 도감 탭의 작은 탭 (view/collection.py 의 COLLECTION_KINDS 와 같은 순서)
COLL_BOX = 72                       # 도감 칸(그림 상자) 크기
COLL_IMG = 48                       # 도감 칸의 그림 크기
COLL_COLS = 5                       # 도감 한 줄 칸 수
MYPAGE_LIST_H = 520                 # 마이페이지 창 목록 높이
HERO_H = 240                        # 마이페이지 위 카드(스킨 배경 첫 프레임) 높이 (너비는 목록 폭). 테두리 그림 한 배 세로(core/content.py FRAME_H)와 같음
HERO_ANIMAL = 40                    # 위 카드 대표동물존의 동물 그림 크기
HERO_BADGE = 64                     # 위 카드 오른쪽 아래 뱃지존(대표 작물) 그림 크기
PICK_W, PICK_H = 100, 96            # 대표 고르기 칸(그림 + 이름) 크기
PICK_IMG = 48                       # 대표 고르기 칸의 그림 크기
PICK_COLS = 4                       # 대표 고르기 한 줄 칸 수
PICK_TABS = (("crop", "작물"), ("animal", "동물"), ("frame", "테두리"))     # 대표선택 구역의 작은 탭 (테두리는 이슈 #222)
PICK_FRAME_W, PICK_FRAME_H = 92, 48  # 대표 고르기 칸의 테두리 그림 크기 (462x240 비율)
SYNC_DOT = 10                       # 상단 바 동기화 표시(동그라미) 크기

# ---- 배경 그림 (스킨 시트) ----
# 내장 스킨 그림: skins\<스킨id>_normal_sheet.png / <스킨id>_mini_sheet.png (프레임을 가로로 이어 붙인 시트). SKIN_DIR 는 core/content.py
ART_NORMAL_ASPECT = NORMAL_W / 400    # 기본 화면 그림 프레임의 가로/세로 비율 (프레임 수를 세는 기준)
ART_MINI_ASPECT = 1.0                 # 미니 화면 그림 프레임 비율 (216 x 216)
BG_FPS = 4                     # 배경 애니메이션 초당 프레임 수
ART_CACHE_BYTES = 64 * 1024 * 1024   # 창 크기로 맞춘 배경·효과 그림 캐시 상한 (기본 화면 그림 하나가 약 13MB)
SKIN_THUMB_W, SKIN_THUMB_H = 80, 32   # 상점 목록의 스킨 그림 썸네일
# 내장 효과 그림: effects\<묶음>\<효과id>_<normal/mini>_sheet.png (예: effects\weather\rain_normal_sheet.png). EFFECT_DIR 는 core/content.py
SETTINGS_TABS = ["일반", "색상", "배경", "효과", "글꼴", "동물", "기록"]     # 설정 창 탭

# ---- 별도 창 ----
DRAG_START = 4                 # 이만큼(픽셀) 넘게 움직여야 창 끌기로 봄 (그보다 적으면 클릭)
MODAL_RETRY_MS = 200           # 확인 상자가 떠 있어 미룬 다시 그리기를 다시 해 보는 간격
