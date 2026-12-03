"""쌀먹 - 순수 데이터와 규칙 (화면 없이 동작).
레벨표, 작물, 부스트, 동물 목록, 스킨·글꼴 목록, 농장 데이터(만들기·정리), 숫자 표시.
숫자를 바꾸고 싶으면 이 파일에서 바꿉니다. (Qt 화면이 이 값을 씁니다)"""
import json
import math
import os
import random
import re
import sys
import time
from collections import deque

# ---------- 1-1. 파일 위치 (py / exe 공통) ----------

# py로 실행할 때는 프로젝트 폴더(src 의 바로 위), exe(PyInstaller)로 실행할 때는 exe 안에 묶인 폴더.
# 두 곳 모두 그 아래에 resources/(그림·글꼴·아이콘)와 releases/(공지·업데이트 노트)가 같은 모양으로 있습니다.
APP_ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def resource_path(name):
    """resources/ 안의 파일 경로 (예: resource_path("images/coin_16px.png"))"""
    return os.path.join(APP_ROOT, "resources", name)


def release_path(name=""):
    """releases/ 안의 파일 경로 (공지.md, <버전>.md)"""
    return os.path.join(APP_ROOT, "releases", name)

# ---------- 1-2. 플레이어 레벨표 ----------

# 플레이어 레벨: LEVELS[n-1] = 레벨 n이 되는 데 필요한 '레벨 경험치' (평소엔 총 타자 수와 같고, 레벨 부스터 중엔 더 빨리 오름).
# 늘리려면 맨 끝에 숫자만 이어서 추가하면 됩니다. (지금 1~100레벨) (마지막 레벨에 도달하면 '최고 레벨'로 표시)
LEVELS = [
    0, 10, 50, 77, 100, 123, 777, 1000, 1234, 5000,   # Lv.1~10
    7777, 10000, 12345, 20000, 50000, 77777, 100000, 123456, 500000, 777777,   # Lv.11~20
    950914, 1000000, 1234567, 1500000, 1540000, 1590000, 1630000, 1680000, 1730000, 1777777,   # Lv.21~30
    1840000, 1900000, 1970000, 2040000, 2110000, 2180000, 2260000, 2340000, 2420000, 2500000,   # Lv.31~40
    2570000, 2650000, 2730000, 2800000, 2890000, 2970000, 3060000, 3150000, 3240000, 3333333,   # Lv.41~50
    3470000, 3610000, 3760000, 3920000, 4080000, 4250000, 4430000, 4610000, 4800000, 5000000,   # Lv.51~60
    5230000, 5460000, 5710000, 5970000, 6240000, 6520000, 6810000, 7120000, 7440000, 7777777,   # Lv.61~70
    7980000, 8180000, 8390000, 8600000, 8820000, 9040000, 9270000, 9510000, 9750000, 10000000,   # Lv.71~80
    10400000, 10800000, 11300000, 11800000, 12200000, 12800000, 13300000, 13800000, 14400000, 15000000,   # Lv.81~90
    15400000, 15900000, 16400000, 16800000, 17300000, 17800000, 18300000, 18900000, 19400000, 20000000,   # Lv.91~100
]

# ---------- 1-3. 작물 ----------

# 작물
#   name   : 이름
#   unlock : 상점에서 살 수 있게 되는 플레이어 레벨
#   price  : 구입 코인 (0이고 unlock이 1이면 처음부터 가지고 시작)
#   steps  : [씨앗→새싹, 새싹→자라는 중, 자라는 중→수확 가능] 각 단계에 '새로' 필요한 타자 수
#   levels : 작물 레벨표. levels[0]이 1레벨. (그 레벨의 수확 코인, 그 레벨로 올리는 데 드는 코인)
#            작물 레벨을 늘리려면 levels 끝에 (수확 코인, 올리는 비용)을 추가하세요.
# 작물을 늘리려면 CROPS에 한 줄(딕셔너리)을 추가하세요.
CROPS = [
    {"name": "데이지", "unlock": 1, "price": 0, "steps": [70, 100, 130],
     "levels": [(10, 0), (11, 60), (12, 90), (13, 130), (14, 180), (15, 240), (16, 300), (17, 350), (18, 400), (19, 500), (20, 550), (21, 650), (22, 700), (23, 800), (24, 900), (25, 1000), (26, 1100), (27, 1200), (29, 1400), (31, 1600)]},
    {"name": "쌀", "unlock": 1, "price": 0, "steps": [100, 150, 200],
     "levels": [(20, 0), (21, 100), (23, 170), (24, 250), (25, 300), (27, 400), (28, 500), (30, 600), (32, 700), (34, 850), (36, 1000), (38, 1100), (41, 1300), (43, 1500), (46, 1700), (48, 1900), (51, 2000), (54, 2500), (58, 3000), (61, 3000)]},
    {"name": "호두", "unlock": 10, "price": 300, "steps": [350, 500, 650],
     "levels": [(150, 0), (159, 800), (169, 1300), (179, 1800), (190, 2500), (201, 3000), (214, 3500), (227, 4500), (240, 5500), (255, 6500), (270, 7500), (287, 8500), (304, 10000), (323, 11000), (342, 13000), (363, 15000), (385, 16000), (409, 18000), (433, 21000), (460, 23000)]},
    {"name": "밤", "unlock": 20, "price": 110000, "steps": [450, 650, 850],
     "levels": [(332, 0), (352, 3600), (373, 6000), (396, 8000), (420, 10000), (445, 13000), (472, 17000), (501, 20000), (531, 24000), (564, 28000), (598, 32000), (634, 38000), (673, 44000), (713, 50000), (757, 56000), (803, 64000), (851, 72000), (903, 82000), (958, 92000), (1016, 100000)]},
    {"name": "딸기", "unlock": 30, "price": 210000, "steps": [550, 850, 1100],
     "levels": [(722, 0), (766, 8000), (813, 12000), (862, 17000), (915, 22000), (970, 30000), (1029, 36000), (1092, 44000), (1158, 52000), (1228, 62000), (1303, 72000), (1382, 82000), (1466, 96000), (1555, 110000), (1649, 120000), (1750, 140000), (1856, 160000), (1968, 180000), (2088, 200000), (2215, 220000)]},
    {"name": "인삼", "unlock": 40, "price": 390000, "steps": [750, 1100, 1500],
     "levels": [(1646, 0), (1746, 17000), (1852, 28000), (1964, 40000), (2084, 52000), (2210, 66000), (2344, 82000), (2487, 100000), (2638, 120000), (2798, 140000), (2968, 160000), (3148, 190000), (3339, 220000), (3542, 250000), (3757, 280000), (3985, 320000), (4227, 360000), (4484, 400000), (4757, 450000), (5045, 500000)]},
    {"name": "고추", "unlock": 50, "price": 690000, "steps": [950, 1400, 1900],
     "levels": [(3550, 0), (3765, 38000), (3994, 60000), (4236, 84000), (4494, 110000), (4767, 140000), (5056, 180000), (5363, 210000), (5689, 260000), (6034, 300000), (6401, 350000), (6790, 410000), (7202, 470000), (7639, 530000), (8103, 610000), (8595, 690000), (9117, 770000), (9671, 870000), (10258, 970000), (10881, 1100000)]},
    {"name": "배", "unlock": 60, "price": 1200000, "steps": [1200, 1900, 2500],
     "levels": [(7951, 0), (8434, 84000), (8946, 130000), (9490, 190000), (10066, 250000), (10677, 320000), (11326, 400000), (12014, 480000), (12743, 570000), (13517, 680000), (14338, 790000), (15209, 910000), (16132, 1000000), (17112, 1200000), (18151, 1400000), (19254, 1500000), (20423, 1700000), (21663, 2000000), (22979, 2200000), (24375, 2400000)]},
    {"name": "사과", "unlock": 70, "price": 2100000, "steps": [1600, 2500, 3000],
     "levels": [(17138, 0), (18178, 180000), (19282, 290000), (20454, 410000), (21696, 540000), (23013, 690000), (24411, 850000), (25893, 1000000), (27466, 1200000), (29134, 1500000), (30903, 1700000), (32780, 2000000), (34771, 2300000), (36883, 2600000), (39123, 2900000), (41499, 3300000), (44019, 3700000), (46692, 4200000), (49528, 4700000), (52536, 5300000)]},
    {"name": "마늘", "unlock": 80, "price": 3600000, "steps": [2000, 3000, 4000],
     "levels": [(36930, 0), (39173, 390000), (41552, 620000), (44076, 880000), (46753, 1200000), (49592, 1500000), (52604, 1800000), (55799, 2200000), (59187, 2700000), (62782, 3100000), (66595, 3700000), (70639, 4200000), (74929, 4900000), (79480, 5600000), (84306, 6300000), (89427, 7200000), (94858, 8100000), (100618, 9100000), (106729, 10000000), (113211, 11000000)]},
    {"name": "고구마", "unlock": 90, "price": 6100000, "steps": [2500, 4000, 5500],
     "levels": [(83709, 0), (88793, 890000), (94185, 1400000), (99905, 2000000), (105973, 2600000), (112409, 3400000), (119235, 4200000), (126477, 5100000), (134158, 6000000), (142305, 7100000), (150948, 8300000), (160115, 9600000), (169839, 11000000), (180154, 13000000), (191095, 14000000), (202700, 16000000), (215010, 18000000), (228068, 21000000), (241919, 23000000), (256611, 26000000)]},
    {"name": "별", "unlock": 100, "price": 10000000, "steps": [3500, 5500, 7000],
     "levels": [(189741, 0), (201264, 2000000), (213487, 3200000), (226452, 4500000), (240205, 6000000), (254793, 7600000), (270267, 9500000), (286681, 11000000), (304091, 14000000), (322559, 16000000), (342148, 19000000), (362928, 22000000), (384969, 25000000), (408348, 29000000), (433148, 32000000), (459454, 37000000), (487357, 41000000), (516955, 47000000), (548350, 52000000), (581652, 58000000)]},
]
STAGE_NAMES = ["씨앗", "새싹", "자라는 중", "수확 가능"]
AUTO_PRICE = 77777          # 자동 수확 (모든 작물에 적용)
CROP_BY_NAME = {c["name"]: c for c in CROPS}

# ---------- 1-4. 부스트와 보석 ----------

# 부스트: 정해진 시간 동안 작물이 자라는 속도만 높입니다 (타자 수·레벨·통계는 실제 그대로).
# ratio = 가격 배수 (현재 "타자 1,000번당 수입" x ratio). 프로그램을 끄면 사라집니다 (저장 안 함).
BOOSTS = [
    {"id": "b2", "name": "30분 2배", "mult": 2, "secs": 1800, "ratio": 3.0},
    {"id": "b5", "name": "3분 5배", "mult": 5, "secs": 180, "ratio": 1.2},
]
BOOST_BY_ID = {b["id"]: b for b in BOOSTS}
# 레벨 부스터 (뽑기 > 기능): 보석으로 사고, 켜져 있는 동안 레벨 경험치가 mult배로 오릅니다 (작물·통계는 그대로).
# 레벨 부스터끼리는 겹치지 않습니다 (하나가 켜져 있으면 다른 배수는 못 삼). 켜진 동안 같은 걸 또 사면 secs만큼 늘어납니다.
# 작물 부스트(코인)와는 별개라서 같이 켜질 수 있습니다. 해금 조건 없음. 새 단계는 한 줄만 더하면 됩니다.
LEVEL_BOOSTS = [
    {"name": "레벨 2배 (5분)", "mult": 2, "secs": 300, "gems": 1},
    {"name": "레벨 5배 (3분)", "mult": 5, "secs": 180, "gems": 3},
]
GEM_CHANCE = 0.01              # 마우스 클릭 1번당 보석을 얻을 확률 (1%)
CLICK_CAP = 10                 # 1초에 이 횟수를 넘는 클릭은 세지 않음 (자동 클릭 방지)

# ---------- 1-5. 동물 (뽑기 > 내 동물) 규칙과 목록 ----------

ANIMAL_DIR = "animals"          # animals/<id>/<id>_idle_32px.gif (_walk_, _rest_ 도 같은 폴더)
# 스프라이트 시트: animals/<id>/<id>_sheet.png (animals/<id>_sheet.png 도 가능). 있으면 GIF 대신 시트를 씁니다.
#   위에서부터 1행 걷기(walk), 2행 멈춤(idle), 3행 쉬기(rest). 가로로 프레임이 이어지고 프레임은 정사각형(높이/3).
#   행마다 비어 있는 뒤쪽 칸은 자동으로 빼므로 프레임 수는 안 적어도 됩니다 (필요하면 animals.json의 "frames"로 지정).
SHEET_ROWS = ("walk", "idle", "rest")
GACHA_COST = 5                  # 뽑기 1회 가격 (보석)
ANIMAL_CHANCE = 0.2             # 뽑기에서 동물이 나올 확률 (나머지는 코인)
GACHA_COIN_RATIO = 3.0          # 코인이 나오면 "지금 1,000타당 수입" x 이 배수
DUP_GEMS = 2                    # 중복 1마리를 교환하면 받는 보석
SLOT_START, SLOT_MAX = 3, 10    # 화면에 나올 동물 칸: 처음 / 최대
SLOT_PRICES = [2, 3, 4, 5, 6, 7, 8]   # 칸을 늘릴 때 드는 보석 (SLOT_START칸부터 차례로)
WALK_SLOT_START, WALK_SLOT_MAX = 1, 10           # 작업표시줄 동물 칸: 처음 / 최대
WALK_SLOT_PRICES = [3, 4, 5, 6, 8, 10, 12, 15, 20]   # 보석 (WALK_SLOT_START칸부터 차례로)
# 작업표시줄 위를 걸어 다니는 동물: 바탕화면 맨 아래(작업표시줄 바로 위)에 투명한 창을 따로 띄웁니다.
# 기본 화면 / 미니 버전 각각 설정 메뉴에서 켜고 끌 수 있고, 동물은 뽑기 > 내 동물에서 고르며, 칸은 뽑기 > 기능에서 보석으로 늘립니다.

DEFAULT_ANIMALS = [
    ("bear_moon", "반달곰"), ("bear_polar", "북극곰"), ("beaver", "비버"), ("cat", "고양이"),
    ("dog", "강아지"), ("eagle", "독수리"), ("fox", "여우"), ("giraffe", "기린"),
    ("hamster", "햄스터"), ("hedgehog", "고슴도치"), ("hippo", "하마"), ("lion", "사자"),
    ("meerkat", "미어캣"), ("peacock", "공작"), ("pigeon", "비둘기"), ("rabbit", "토끼"),
    ("raccoon", "너구리"), ("squirrel", "다람쥐"), ("tiger", "호랑이"), ("unicorn", "유니콘"),
]


def load_animals():
    """동물 목록. animals/animals.json 이 있으면 그 목록을, 없으면 기본 20마리를 씁니다.
    json 모양: [{"id": "cat", "name": "고양이"}, {"id": "turtle", "name": "거북이", "weight": 0.1},
               {"id": "bear_moon", "name": "반달곰", "fps": {"walk": 10}, "frames": {"walk": 4}}, ...]
    id = animals 안의 폴더 이름, weight = 뽑힐 상대 가중치 (없으면 1, 작을수록 희귀)
    fps / frames = 스프라이트 시트용 선택 항목 (상태별 프레임 속도 / 프레임 수)"""
    try:
        path = resource_path(os.path.join(ANIMAL_DIR, "animals.json"))
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            out, seen = [], set()
            for it in data:
                aid = str(it["id"])
                if aid not in seen:
                    seen.add(aid)
                    try:
                        wt = float(it.get("weight", 1))
                    except (TypeError, ValueError):
                        wt = 1.0
                    ent = {"id": aid, "name": str(it.get("name") or aid),
                           "weight": wt if wt > 0 else 1.0}
                    for key in ("frames", "fps"):       # 시트용 선택 항목: {"walk": 4, "idle": 8, "rest": 8}
                        if isinstance(it.get(key), dict):
                            ent[key] = {k: v for k, v in it[key].items()
                                        if k in SHEET_ROWS and isinstance(v, (int, float)) and v > 0}
                    out.append(ent)
            if out:
                return out
    except Exception:
        pass
    return [{"id": a, "name": n, "weight": 1.0} for a, n in DEFAULT_ANIMALS]


ANIMALS = load_animals()
ANIMAL_BY_ID = {a["id"]: a for a in ANIMALS}

# ---------- 1-6. 스킨과 글꼴 목록 (정의만) ----------

# 스킨: 첫 번째 스킨이 기본(처음부터 가지고 있음, price는 0).
# colors 안의 이름 뜻
#   BG 바탕 / PANEL 카드·버튼 바탕 / LINE 테두리·진행 바 바탕
#   TEXT 기본 글자 / SUB 보조 글자 / GOLD 코인 글자
#   HOT 강조색(버튼·진행 바) / HOT_HOVER 강조색 위에 마우스를 올렸을 때 / ON_HOT 강조색 버튼 위의 글자
# 스킨을 늘리려면 SKINS에 한 줄(딕셔너리)을 추가하세요.
SKIN_PRICE = 1000             # 색 스킨 가격 (전부 같음, 기본 녹색만 무료)
FONT_PRICE = 10000            # 글꼴 가격 (전부 같음, 기본 글꼴만 무료)
STUDY_SKIN_PRICE = 2000       # 서재 스킨 가격 (배경 그림 있음)
XMAS_SKIN_PRICE = 3000        # 크리스마스 스킨 가격 (배경 그림 있음)
SEASON_SKIN_PRICE = 2000      # 계절 스킨 가격 (Qt 버전에서는 이 스킨들에 배경 그림이 붙음: skins 폴더, Tk에서는 색만 적용)
SKINS = [
    {"id": "green", "name": "기본 녹색", "price": 0, "colors": {
        "BG": "#141a10", "PANEL": "#1d2618", "LINE": "#2f3d27", "TEXT": "#e6edd9", "SUB": "#92a384",
        "GOLD": "#e8c766", "HOT": "#9ccc5a", "HOT_HOVER": "#b5dd82", "ON_HOT": "#10150c"}},
    {"id": "blue", "name": "바다 파랑", "price": SKIN_PRICE, "colors": {
        "BG": "#0f1722", "PANEL": "#172236", "LINE": "#27395a", "TEXT": "#e1ebfa", "SUB": "#8aa0c2",
        "GOLD": "#f0cf70", "HOT": "#5ca3f0", "HOT_HOVER": "#8dc0f6", "ON_HOT": "#0b111a"}},
    {"id": "pink", "name": "벚꽃 분홍", "price": SKIN_PRICE, "colors": {
        "BG": "#22141b", "PANEL": "#321d28", "LINE": "#523044", "TEXT": "#fbe6ee", "SUB": "#c496aa",
        "GOLD": "#f4d27a", "HOT": "#f080a8", "HOT_HOVER": "#f5a3c1", "ON_HOT": "#1a0f14"}},
    {"id": "blue_light", "name": "밝은 바다 파랑", "price": SKIN_PRICE, "colors": {
        "BG": "#eef4fb", "PANEL": "#ffffff", "LINE": "#c9d8ea", "TEXT": "#1f2a3a", "SUB": "#6c7f99",
        "GOLD": "#a9780f", "HOT": "#3f84d6", "HOT_HOVER": "#5a9ae0", "ON_HOT": "#ffffff"}},
    {"id": "paper", "name": "밝은 종이", "price": SKIN_PRICE, "colors": {
        "BG": "#f4f1e8", "PANEL": "#ffffff", "LINE": "#d6d1c0", "TEXT": "#2c2a22", "SUB": "#7a7664",
        "GOLD": "#a9780f", "HOT": "#58963c", "HOT_HOVER": "#6fab52", "ON_HOT": "#ffffff"}},
    {"id": "pink_light", "name": "밝은 벚꽃 분홍", "price": SKIN_PRICE, "colors": {
        "BG": "#fbeef2", "PANEL": "#ffffff", "LINE": "#ecc9d6", "TEXT": "#3a2029", "SUB": "#9a6f80",
        "GOLD": "#a9780f", "HOT": "#e0678f", "HOT_HOVER": "#e8809f", "ON_HOT": "#ffffff"}},
    {"id": "yellow", "name": "병아리 노랑", "price": SKIN_PRICE, "colors": {
        "BG": "#1c1708", "PANEL": "#2a2310", "LINE": "#4a3f1a", "TEXT": "#f7efd0", "SUB": "#b8a870",
        "GOLD": "#ff9f43", "HOT": "#f5c518", "HOT_HOVER": "#ffd84a", "ON_HOT": "#1c1708"}},
    {"id": "lemon", "name": "레몬", "price": SKIN_PRICE, "colors": {
        "BG": "#fff9d6", "PANEL": "#fffdf0", "LINE": "#e6d98c", "TEXT": "#3a3210", "SUB": "#8a7a30",
        "GOLD": "#b86e00", "HOT": "#e6b800", "HOT_HOVER": "#f0c933", "ON_HOT": "#3a3210"}},
    {"id": "spring", "name": "봄 들판", "price": SEASON_SKIN_PRICE, "colors": {
        "BG": "#e9f6e2", "PANEL": "#ffffff", "LINE": "#bfe0b5", "TEXT": "#26361f", "SUB": "#6b8460",
        "GOLD": "#a9780f", "HOT": "#e0678f", "HOT_HOVER": "#e8809f", "ON_HOT": "#ffffff"}},
    {"id": "summer", "name": "여름 들판", "price": SEASON_SKIN_PRICE, "colors": {
        "BG": "#e3f3fb", "PANEL": "#ffffff", "LINE": "#b7d9ee", "TEXT": "#14301f", "SUB": "#5b7f6c",
        "GOLD": "#a9780f", "HOT": "#2f9e55", "HOT_HOVER": "#4bb36c", "ON_HOT": "#ffffff"}},
    {"id": "autumn", "name": "가을 들판", "price": SEASON_SKIN_PRICE, "colors": {
        "BG": "#f8ecd4", "PANEL": "#fffaf0", "LINE": "#e3cb9a", "TEXT": "#3d2a14", "SUB": "#8a6c45",
        "GOLD": "#a9660a", "HOT": "#d9822b", "HOT_HOVER": "#e69a4d", "ON_HOT": "#ffffff"}},
    {"id": "winter", "name": "겨울 들판", "price": SEASON_SKIN_PRICE, "colors": {
        "BG": "#eaf1f8", "PANEL": "#ffffff", "LINE": "#c3d3e4", "TEXT": "#1f2d3f", "SUB": "#6a7f99",
        "GOLD": "#a9780f", "HOT": "#4a86c8", "HOT_HOVER": "#6a9dd6", "ON_HOT": "#ffffff"}},
    {"id": "spring_night", "name": "봄 들판 (밤)", "price": SEASON_SKIN_PRICE, "colors": {
        "BG": "#1b2142", "PANEL": "#262f58", "LINE": "#3f4d7e", "TEXT": "#eef2ff", "SUB": "#a5b1d6",
        "GOLD": "#f4d27a", "HOT": "#f080a8", "HOT_HOVER": "#f5a3c1", "ON_HOT": "#1a0f14"}},
    {"id": "summer_night", "name": "여름 들판 (밤)", "price": SEASON_SKIN_PRICE, "colors": {
        "BG": "#181f3d", "PANEL": "#232d56", "LINE": "#38508a", "TEXT": "#eaf2ff", "SUB": "#9fb4d6",
        "GOLD": "#f4d27a", "HOT": "#4cc07a", "HOT_HOVER": "#75d39a", "ON_HOT": "#0b1a12"}},
    {"id": "autumn_night", "name": "가을 들판 (밤)", "price": SEASON_SKIN_PRICE, "colors": {
        "BG": "#1d2140", "PANEL": "#292e55", "LINE": "#444b7c", "TEXT": "#f3f0f4", "SUB": "#b0abc4",
        "GOLD": "#f0c060", "HOT": "#e8943a", "HOT_HOVER": "#f0ae66", "ON_HOT": "#1c1008"}},
    {"id": "winter_night", "name": "겨울 들판 (밤)", "price": SEASON_SKIN_PRICE, "colors": {
        "BG": "#1f2845", "PANEL": "#2b3760", "LINE": "#47588f", "TEXT": "#eef4ff", "SUB": "#a9b8da",
        "GOLD": "#f4d27a", "HOT": "#6aa8e8", "HOT_HOVER": "#8dc0f2", "ON_HOT": "#0b111a"}},
    {"id": "xmas_outdoor", "name": "크리스마스 실외", "price": XMAS_SKIN_PRICE, "colors": {
        "BG": "#141a3a", "PANEL": "#1f2a52", "LINE": "#3b4a80", "TEXT": "#f1f4ff", "SUB": "#a3b0d8",
        "GOLD": "#f4d27a", "HOT": "#d6453d", "HOT_HOVER": "#e56a62", "ON_HOT": "#ffffff"}},
    {"id": "xmas_indoor", "name": "크리스마스 실내", "price": XMAS_SKIN_PRICE, "colors": {
        "BG": "#3a1218", "PANEL": "#52202a", "LINE": "#7a3340", "TEXT": "#fbf1e0", "SUB": "#d1a79a",
        "GOLD": "#f4d27a", "HOT": "#3f9e5a", "HOT_HOVER": "#5cb877", "ON_HOT": "#ffffff"}},
    {"id": "study", "name": "서재", "price": STUDY_SKIN_PRICE, "colors": {
        "BG": "#f3e6cc", "PANEL": "#fffaf0", "LINE": "#d9c39a", "TEXT": "#3b2a1a", "SUB": "#8a6c4a",
        "GOLD": "#a9660a", "HOT": "#a8452f", "HOT_HOVER": "#c05d46", "ON_HOT": "#ffffff"}},
]

# 효과: 화면 위에 겹쳐 그려지는 움직이는 그림 (Qt 버전만. 그림은 effects\<group>\<id>_<normal/mini>_sheet.png, Tk에서는 쓰지 않음)
# 코인으로 사면 기본·미니 화면 모두에 적용되고, 설정에서 효과마다 켜고 끕니다. fps = 초당 프레임 수.
# group = 같이 켤 수 없는 묶음 (같은 group은 하나만 켜짐. 저장된 선택과 이어지도록 이름은 "weather" 그대로 모든 효과가 씀),
# folder = 그림 폴더 이름 (effects\<folder>, 없으면 group)
EFFECT_PRICE = 5000
EFFECTS = [
    {"id": "rain", "name": "비 효과", "group": "weather", "price": EFFECT_PRICE, "fps": 8},
    {"id": "snow", "name": "눈 효과", "group": "weather", "price": EFFECT_PRICE, "fps": 4},
    {"id": "glow_large", "name": "큰 광원 효과", "group": "weather", "folder": "light", "price": EFFECT_PRICE, "fps": 4},
    {"id": "glow_small", "name": "작은 광원 효과", "group": "weather", "folder": "light", "price": EFFECT_PRICE, "fps": 4},
]
EFFECT_BY_ID = {e["id"]: e for e in EFFECTS}

DEFAULT_SKIN = SKINS[0]["id"]
SKIN_BY_ID = {s["id"]: s for s in SKINS}

# ---------- 글꼴 / 크기 ----------
FONT_DIR = "fonts"             # 글꼴 파일 폴더 (.py 옆, 빌드 때 --add-data "fonts;fonts")
# 글꼴 목록. file이 있으면 프로그램이 켜질 때 윈도우에 임시로 등록합니다 (설치 필요 없음).
#   family: 글꼴 파일 안의 이름 / pixel: 도트 글꼴이면 원래 크기(px), 글자 크기를 이 배수로 맞춤
#   bold: True면 모든 글자를 굵게 (굵은 글꼴 파일을 등록해 둔 글꼴)
#   scale: 글자가 작아 보이는 글꼴을 키우는 배율 / ok: 파일이 있고 등록에 성공했는지
FONTS = [
    {"id": "default", "name": "기본 (맑은 고딕)", "family": "Malgun Gothic", "file": None,
     "price": 0, "pixel": None, "scale": 1.0, "ok": True},
    {"id": "galmuri", "name": "갈무리 (도트)", "family": "Galmuri11 Bold", "file": "Galmuri11-Bold.ttf",
     "price": FONT_PRICE, "pixel": 11, "scale": 1.0, "ok": False},
    {"id": "gaegu", "name": "개구 (손글씨)", "family": "Gaegu", "file": "Gaegu-Bold.ttf", "bold": True,
     "price": FONT_PRICE, "pixel": None, "scale": 1.15, "ok": False},
    {"id": "dohyeon", "name": "도현체 (굵은 고딕)", "family": "Do Hyeon", "file": "DoHyeon-Regular.ttf",
     "price": FONT_PRICE, "pixel": None, "scale": 1.0, "ok": False},
]
FONT_BY_ID = {f["id"]: f for f in FONTS}
DEFAULT_FONT = FONTS[0]["id"]

# ---------- 1-7. 농장 데이터 · 레벨 계산 · 저장 · 숫자 표시 ----------

# ---------- 게임 로직 (화면과 분리) ----------
def level_of(total):
    lv = 1
    for i, need in enumerate(LEVELS):
        if total >= need:
            lv = i + 1
    return lv


def next_level_info(total):
    """(현재 레벨 시작 타자 수, 다음 레벨 필요 타자 수). 최고 레벨이면 None."""
    lv = level_of(total)
    if lv >= len(LEVELS):
        return None
    return LEVELS[lv - 1], LEVELS[lv]


def new_crop(name):
    return {"id": name, "level": 1, "stage": 0, "progress": 0.0}


def starter_names():
    return [c["name"] for c in CROPS if c["price"] == 0 and c["unlock"] <= 1]


def new_farm():
    return {"coins": 0, "crops": [new_crop(n) for n in starter_names()], "auto": False,
            "skins": [DEFAULT_SKIN], "skin": DEFAULT_SKIN, "effects": [],
            "fonts": [DEFAULT_FONT], "font": DEFAULT_FONT, "gems": 0, "exp": 0,
            "animals": {}, "animal_slots": SLOT_START, "animal_on": [],
            "walk_slots": WALK_SLOT_START, "walk_on": []}


def read_count(v, default, problems, name):
    """0 이상의 정수 하나를 읽습니다. 숫자가 아니거나(NaN·무한대 포함) 음수면 default 를 쓰고 problems 에 이름을 적습니다."""
    try:
        n = int(v)
    except (TypeError, ValueError, OverflowError):
        n = -1
    if n < 0:
        problems.append(name)
        return default
    return n


def _read_float(v, default, problems, name):
    """0 이상의 유한한 실수 하나 (아니면 default, problems 에 이름)"""
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        x = -1.0
    if not math.isfinite(x) or x < 0:
        problems.append(name)
        return default
    return x


def _read_list(d, key, problems):
    """목록 항목. 없으면 빈 목록, 목록이 아니면(null 등) 빈 목록으로 하고 problems 에 이름을 적습니다."""
    v = d.get(key, [])
    if isinstance(v, list):
        return v
    problems.append(key)
    return []


def _read_ids(d, key, known, first, problems):
    """id 목록 (스킨·글꼴·효과): first(기본으로 가진 것)로 시작해, 아는 id만 한 번씩. 글자가 아닌 항목은 problems 에."""
    out = list(first)
    for i, v in enumerate(_read_list(d, key, problems)):
        if not isinstance(v, str):
            problems.append(f"{key}[{i}]")
        elif v in known and v not in out:      # 모르는 id(다른 버전에서 생긴 것)는 조용히 뺌
            out.append(v)
    return out


def _read_crops(d, problems):
    """작물 목록. 이상한 작물 하나는 그 작물만 빼고, 빠진 기본 작물은 뒤에 채웁니다."""
    crops, seen = [], set()
    for i, st in enumerate(_read_list(d, "crops", problems)):
        if not isinstance(st, dict):
            problems.append(f"crops[{i}]")
            continue
        name = st.get("id")
        if not isinstance(name, str) or name not in CROP_BY_NAME or name in seen:
            continue
        seen.add(name)
        top = len(CROP_BY_NAME[name]["levels"])
        stage = min(3, read_count(st.get("stage", 0), 0, problems, f"crops[{i}].stage"))
        progress = _read_float(st.get("progress", 0), 0.0, problems, f"crops[{i}].progress")
        crops.append({"id": name,
                      "level": max(1, min(top, read_count(st.get("level", 1), 1, problems, f"crops[{i}].level"))),
                      "stage": stage,
                      "progress": 0.0 if stage >= 3 else progress})
    for name in starter_names():
        if name not in seen:
            crops.append(new_crop(name))
    return crops


def _read_animals(d, problems):
    """가진 동물 {id: 마릿수}. 목록에서 빠진 id도 기록은 지우지 않음. 마릿수가 이상한 동물만 뺌."""
    raw = d.get("animals", {})
    if not isinstance(raw, dict):
        problems.append("animals")
        return {}
    animals = {}
    for k, v in raw.items():
        n = read_count(v, 0, problems, f"animals.{k}")
        if isinstance(k, str) and n >= 1:
            animals[k] = n
    return animals


def _read_on(d, key, animals, slots, problems):
    """켜 둔 동물 (가진 것만, 칸 수까지)"""
    on = []
    for k in _read_list(d, key, problems):
        if isinstance(k, str) and k in animals and k not in on and len(on) < slots:
            on.append(k)
    return on


def clean_farm_report(d):
    """clean_farm 과 같지만 (정리한 농장, 기본값으로 바꾼 항목 이름 목록)을 돌려줍니다.
    항목마다 따로 확인하므로, 이상한 값은 그 항목(또는 그 작물·동물 하나)만 기본값이 되고 나머지는 그대로 남습니다."""
    problems = []
    if not isinstance(d, dict):
        return new_farm(), ["farm"]
    crops = _read_crops(d, problems)
    skins = _read_ids(d, "skins", SKIN_BY_ID, [DEFAULT_SKIN], problems)
    skin = d.get("skin") if d.get("skin") in skins else DEFAULT_SKIN
    fonts = _read_ids(d, "fonts", FONT_BY_ID, [DEFAULT_FONT], problems)   # 예전 저장 파일에는 글꼴 항목이 없어도 됨
    font = d.get("font") if d.get("font") in fonts else DEFAULT_FONT
    effects = _read_ids(d, "effects", EFFECT_BY_ID, [], problems)        # 산 효과 (예전 저장 파일에는 없어도 됨)
    animals = _read_animals(d, problems)
    slots = max(SLOT_START, min(SLOT_MAX, read_count(d.get("animal_slots", SLOT_START), SLOT_START, problems, "animal_slots")))
    wslots = max(WALK_SLOT_START, min(WALK_SLOT_MAX,
                                      read_count(d.get("walk_slots", WALK_SLOT_START), WALK_SLOT_START, problems, "walk_slots")))
    auto = d.get("auto", False)
    if not isinstance(auto, (bool, int)):
        problems.append("auto")
        auto = False
    farm = {"coins": read_count(d.get("coins", 0), 0, problems, "coins"), "crops": crops,
            "auto": bool(auto), "skins": skins, "skin": skin, "effects": effects,
            "fonts": fonts, "font": font,
            "gems": read_count(d.get("gems", 0), 0, problems, "gems"),     # 보석 (희귀 재료)
            "exp": read_count(d.get("exp", 0), 0, problems, "exp"),        # 레벨 경험치 (레벨 부스터 때문에 총 타자 수와 따로)
            "animals": animals, "animal_slots": slots,
            "animal_on": _read_on(d, "animal_on", animals, slots, problems),    # 화면에 나올 동물
            "walk_slots": wslots,
            "walk_on": _read_on(d, "walk_on", animals, wslots, problems)}       # 작업표시줄 위를 걸을 동물
    return farm, problems


def clean_farm(d, strict=False):
    """저장된 농장 데이터를 읽되, 설정표가 바뀌어도 깨지지 않게 정리합니다.
    strict=True(기록 불러오기)면 값이 이상한 항목이 하나라도 있을 때 조용히 고치지 않고 ValueError(항목 이름들)를 냅니다.
    모르는 id(다른 버전의 작물·스킨 등)는 어느 쪽이든 조용히 뺍니다."""
    farm, problems = clean_farm_report(d)
    if strict and problems:
        raise ValueError(", ".join(problems))
    return farm


def round_price(x):
    """읽기 쉬운 값으로: 위 두 자리만 남기고 반올림 (최소 10)"""
    if x < 10:
        return 10
    digits = len(str(int(x)))
    step = 10 ** (digits - 2) if digits > 2 else 1
    return max(10, int(round(x / step)) * step)


UNITS = ["K", "M", "B", "T"]
UNIT_FROM = 10_000          # 이 숫자부터 단위를 붙임 (그 아래는 전체 숫자)


def fmt(n):
    """큰 숫자를 K, M, B, T로 줄입니다 (소수점은 최대 두 자리, 끝의 0은 뗌). 예: 12345 -> 12.35K"""
    n = int(n)
    if n < UNIT_FROM:
        return f"{n:,}"
    k = 1
    while k < len(UNITS) and n >= 1000 ** (k + 1):
        k += 1
    div = 1000 ** k
    hundredths = (n * 100 + div // 2) // div          # 소수 둘째 자리까지 반올림
    if hundredths >= 100_000 and k < len(UNITS):      # 999,999 -> 1000K 가 아니라 1M
        k += 1
        div = 1000 ** k
        hundredths = (n * 100 + div // 2) // div
    whole, frac = divmod(hundredths, 100)
    text = f"{whole:,}" + (("." + f"{frac:02d}".rstrip("0")) if frac else "")
    return text + UNITS[k - 1]


def parse_pos(text):
    """'1000x340+10+20' 또는 '+10+20' 에서 (x, y)를 꺼냅니다. Tk는 음수 위치를 '+-51'로 적어요."""
    m = re.search(r"([+-]-?\d+)([+-]-?\d+)$", text or "")
    if not m:
        return None
    try:
        return int(m[1].replace("+-", "-")), int(m[2].replace("+-", "-"))
    except ValueError:
        return None
