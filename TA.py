"""쌀먹 (키보드 농장) - 어느 창을 쓰고 있어도 키를 누른 횟수를 세고, 작물을 키워 줍니다. (Windows 전용)

조작
  - 작물 카드 영역이나 위쪽 숫자 부분을 드래그하면 창 이동 / 우클릭 또는 [설정] 버튼으로 메뉴
  - 작물 카드 영역은 마우스 휠이나 아래 가는 막대로 좌우로 넘깁니다
  - 설정 메뉴의 [미니 버전]을 켜면 총 횟수·레벨·작물 칸만 있는 작은 창이 됩니다 (작물 칸을 누르면 수확, 작물이 많으면 마우스 휠로 위아래)
  - [공지]를 누르면 같이 묶인 공지.txt 내용을 보여 줍니다
  - [상점]을 누르면 새 창이 열립니다 (신규 작물, 작물 레벨업, 자동 수확, 스킨)
  - 위쪽 'Lv.' 부분을 누르면 레벨 표가, 작물 이름을 누르면 그 작물의 레벨 표가 열립니다
  - 작물 카드·상점·레벨 표에 images 폴더의 작물 그림이 나옵니다
  - [최소화] 버튼으로 창을 내리고, 작업표시줄 아이콘을 누르면 다시 나타납니다
  - 창 크기는 고정입니다 (위치만 바꿀 수 있어요)

코드 구성 (같은 폴더의 파일들)
  data.py  - 순수 데이터와 규칙: 레벨표, 작물, 부스트, 동물, 스킨·글꼴 목록, 농장 데이터, 숫자 표시
  game.py  - Game 클래스: 게임 상태와 규칙 (화면을 모름)
  store.py - 저장 파일 읽기/쓰기
  TA.py    - 이 파일: 화면 표시(스킨 색·글꼴 적용, 창·칸 크기, 그림) + 프로그램 본체(App 클래스)

외부 라이브러리 없이 표준 라이브러리(tkinter, ctypes)만 사용합니다.
키를 '총 몇 번 눌렀는지'만 저장합니다. 어떤 키를, 어떤 순서로 눌렀는지는 기록하지 않습니다.
"""
import ctypes
import json
import math
import os
import random
import re
import sys
import time
import tkinter as tk
from collections import deque
from tkinter import font as tkfont, messagebox, ttk

from data import *      # 데이터·규칙 (data.py)
from game import Game   # 게임 규칙 (game.py)
from store import load, save   # 저장 (store.py)

############################################################
#  제2부. 화면 표시 (tkinter / Windows 의존)
#  Qt로 옮길 때 새로 만들 부분. 색·글꼴은 전역 변수(BG, HOT, FONT 등)를 바꾸는 방식이라 2단계에서 풀어야 할 의존입니다.
############################################################

# ---------- 2-1. 스킨 색 적용 (전역 색 이름 BG, PANEL, ... 을 바꿈) ----------

def apply_skin_globals(skin_id):
    """스킨의 색을 이 파일의 색 이름(BG, PANEL, ...)에 적용합니다."""
    skin = SKIN_BY_ID.get(skin_id) or SKINS[0]
    g = globals()
    for key, value in skin["colors"].items():
        g[key] = value


apply_skin_globals(DEFAULT_SKIN)

# ---------- 2-2. 글꼴 등록과 적용 (전역 FONT, CUR_FONT를 바꿈) ----------
FONT = "Malgun Gothic"         # 지금 쓰는 글꼴 이름 (apply_font_globals가 바꿈)
CUR_FONT = DEFAULT_FONT


def load_fonts():
    """fonts 폴더의 글꼴 파일을 이 프로그램에서만 쓰도록 등록합니다. 창을 만들기 전에 불러야 해요.
    파일이 없거나 등록이 안 되면 그 글꼴은 ok=False가 되어 기본 글꼴로 대신 나옵니다."""
    for f in FONTS:
        if not f["file"]:
            continue
        try:
            path = resource_path(os.path.join(FONT_DIR, f["file"]))
            if os.path.exists(path):
                # 0x10 = FR_PRIVATE: 이 프로그램 안에서만 보이고, 끝나면 사라짐
                f["ok"] = bool(ctypes.windll.gdi32.AddFontResourceExW(path, 0x10, 0))
        except Exception:
            f["ok"] = False


def font_tuple(font_id, size, weight=None):
    """tkinter에 넘길 글꼴 값. 글꼴을 못 쓰면 기본 글꼴로 대신합니다."""
    f = FONT_BY_ID.get(font_id)
    if f is None or not f["ok"]:
        f = FONTS[0]
    px = f["pixel"]
    if px:      # 도트 글꼴: 원래 크기의 정수 배(픽셀)로만 키워서 또렷하게 (굵게는 쓰지 않음)
        return (f["family"], -max(px, int(round(size * 4 / 3 / px)) * px))
    pt = max(1, int(round(size * f["scale"])))
    if f.get("bold"):               # 굵은 글꼴 파일을 쓰는 글꼴은 모든 글자를 굵게 요청
        weight = "bold"
    return (f["family"], pt) if weight is None else (f["family"], pt, weight)


def fnt(size, weight=None):
    """지금 고른 글꼴로 글자 크기(size, 기본 글꼴 기준 pt)를 맞춘 값"""
    return font_tuple(CUR_FONT, size, weight)


def apply_font_globals(font_id):
    global FONT, CUR_FONT
    f = FONT_BY_ID.get(font_id)
    if f is None or not f["ok"]:
        f = FONTS[0]
    CUR_FONT = f["id"]
    FONT = f["family"]

# ---------- 2-3. 창·칸 크기 ----------

NORMAL_W = 1008                # 기본 화면 너비 (고정, 작물 카드가 정확히 6장 보임). 높이는 내용에 맞춰 자동으로 정해짐
DEFAULT_GEO = f"{NORMAL_W}x340"
MINI_W = 216                   # 미니 버전 너비 (고정)
MINI_PAD = 12                  # 미니 좌우 여백
MINI_CLOCK_TOP = 8             # 미니 시계의 위쪽 여백
MINI_CLOCK_OVERLAP = 4         # 시계와 총합계 사이를 이만큼(픽셀) 더 좁힘 (클수록 가까워짐)
MINI_RADIUS = 16               # 미니 모서리 둥글기 (Windows 11 기능이 안 될 때 쓰는 방식에서만 적용)
MINI_ROUND_MODE = "auto"       # "auto": Windows 11 기능 먼저, 안 되면 직접 자름 / "dwm": 윈도우 기능만 / "region": 직접 자름만
MINI_CELL, MINI_GAP = 28, 3    # 미니 작물 칸 크기 / 간격 (그림은 TABLE_IMG=16픽셀)
MINI_COLS = 6                  # 미니 작물 한 줄에 보이는 칸 수 (6칸 = 너비 216)
MINI_ROWS = 2                  # 미니에서 한 번에 보이는 줄 수 (넘으면 마우스 휠로 위아래)
MINI_ROW_H = MINI_CELL + 2 * (MINI_GAP // 2 + 1)    # 미니 작물 한 줄의 높이
MINI_ARROW_H = 12              # 미니 작물 칸 위/아래의 ▲▼ 표시 줄 높이
LV_BAR_W = 200
CARD_W, CARD_H = 156, 196      # 작물 카드 크기 (그림 포함)
SHOP_W, SHOP_MAX_H = 480, 420  # 상점 목록 너비 / 높이(고정)
GACHA_TABS = ["기능", "뽑기", "내 동물"]
GACHA_W, GACHA_H = 412, 360    # 뽑기 창 목록 너비 / 높이 (고정). 기능 탭은 줄이 넘치면 마우스 휠로 넘김
DEX_BOX = 80                   # 도감 칸(그림 상자) 크기
SHOP_TABS = ["신규 작물", "작물 레벨업", "기능", "스킨"]   # shop_entries의 구역 제목과 같아야 함
LV_WIN_W, LV_WIN_H = 530, 400  # 레벨 표 목록 너비 / 높이
NOTICE_NAME = "공지.txt"        # 공지 파일 (이 .py와 같은 폴더 / exe에는 --add-data로 같이 묶기)
NOTICE_W, NOTICE_H = 52, 20     # 공지 창 글자 수(가로) x 줄 수(세로)
CROP_WIN_W, CROP_WIN_MAX_H = 440, 320  # 작물 레벨 표 목록 너비 / 최대 높이

# ---------- 2-4. 그림 파일 이름과 크기 ----------

# ---------- 작물 그림 ----------
# images 폴더(프로그램 옆, exe에서는 exe 안)에 아래 이름의 PNG를 넣으면 보입니다. 없는 그림은 글자만 보입니다.
#   {작물}_1_seed.png(씨앗), sprout.png(새싹, 모든 작물 공용), {작물}_3_growing.png(자라는 중), {작물}_4_harvest.png(수확)
IMG_DIR = "images"
CROP_IMG = {"데이지": "daisy", "쌀": "rice", "호두": "walnut", "밤": "chestnut", "딸기": "strawberry",
            "인삼": "ginseng", "고추": "pepper", "배": "pear", "사과": "apple", "마늘": "garlic",
            "고구마": "sweetpotato", "별": "star"}
STAGE_IMG = ["{c}_1_seed", "sprout", "{c}_3_growing", "{c}_4_harvest"]    # 단계 0~3
CARD_IMG = 64        # 작물 카드 그림 크기
SHOP_IMG = 32        # 상점 그림 크기
TABLE_IMG = 16       # 플레이어 레벨 표 그림 크기
MONEY_NAME = {"coin": "코인", "gem": "보석"}      # 재화 그림(images/coin_16px.png, gem_16px.png)이 없을 때 쓰는 글자
MONEY_IMG = 16                                    # 재화 그림 크기
BTN_IMG = 32         # 상단 버튼 그림 크기 (images 폴더의 btn_shop / btn_gacha / btn_notice / btn_settings / btn_minimize / btn_close .png, 원본 16px의 2배)
INFO_IMG = 48        # 작물 레벨 표 그림 크기

# ---------- 아이콘 ----------
# 프로그램 옆(또는 exe 안)에 icon.ico 가 있으면 창/작업표시줄 아이콘으로 씁니다. 없으면 기본 아이콘.
ICON_NAME = "icon.ico"

# ---------- 2-5. 부스트 표시 ----------

FIRE_GIF = "fire_clock_anim_24px.gif"    # images 폴더 (부스트 중 표시, 없으면 글자만)
MOUSE_GIF = "mouse_click_anim_24px.gif"   # 레벨 부스터 중 표시 (images 폴더, 없으면 글자만)
FIRE_MS = 140                            # 불꽃 한 프레임 시간(ms)
BOOST_KINDS = ("level", "crop")          # 미니에서 시계 왼쪽 / 오른쪽 자리 순서
BOOST_SLOT_H = 24                        # 기본 화면 부스트 한 줄 높이 (GIF 높이)
BOOST_NAMES = {"crop": "작물", "level": "레벨"}

# ---------- 2-6. 동물 움직임과 표시 ----------

SHEET_FPS = {"walk": 6, "idle": 6, "rest": 4}      # 시트 프레임 속도 기본값 (animals.json의 "fps"로 동물마다 바꿀 수 있음)
ANIMAL_ZOOM = 2                 # 화면에 걸어 다니는 동물 그림 배율 (32px x 배율)
ANIMAL_FACE_RIGHT = True        # 동물 그림 원본이 오른쪽을 보고 있으면 True, 왼쪽이면 False
ANIMAL_SPEED_MIN = 20           # 걷는 속도 (px/초): 천천히 칠 때
ANIMAL_SPEED_MAX = 150          # 걷는 속도: 아주 빠르게 칠 때
ANIMAL_SPEED_PER_CPS = 12       # 초당 타자 1회당 늘어나는 속도
ANIMAL_ACCEL = 400              # 빨라질 때 가속 (px/초²)
ANIMAL_DECEL = 70               # 타자를 멈췄을 때 서서히 줄어드는 감속 (px/초²)
ANIMAL_REST_SEC = 30            # 키보드를 이만큼 안 치면 쉬는(앉는) 동작
WALK_KEY = "#010203"                              # 투명하게 만들 색 (동물 그림에 없는 색)
WALK_PAD = 4                                      # 동물 창 높이 = 동물 그림 높이 + 이 여유(px)



############################################################
#  제3부. 프로그램 본체 (App 클래스)
#  화면 만들기 + 키 감지. 게임 규칙은 game.py 의 Game 클래스가 맡습니다.
############################################################

class App:
    def __init__(self, root):
        self.root = root
        self.user32 = ctypes.windll.user32
        self._get_key = self.user32.GetAsyncKeyState
        try:        # 호출 준비를 한 번만 해 두면 키 검사가 빨라집니다
            self._get_key.argtypes = [ctypes.c_int]
            self._get_key.restype = ctypes.c_short
        except Exception:
            pass
        self.game = Game({}, clock=lambda: time.time())      # 게임 상태와 규칙 (화면과 분리)
        self.total, self.settings, self.farm = load()
        self.mini = bool(self.settings.get("mini", False))      # 미니 버전 (저장됨)
        apply_skin_globals(self.farm["skin"])
        apply_font_globals(self.farm["font"])
        self.recent = deque()
        self.last_press = time.time()
        self.cur_cps = 0
        self.acv = None
        self._atime_job = None
        self.sprites = {}
        self.wwin = None                # 작업표시줄 위 동물 창 (투명)
        self.wcv = None
        self.wsprites = {}
        self._wgeo = None
        self._wmon = None               # 동물이 있는 모니터 정보 (1초마다 새로 읽음)
        self._wtick = 0
        self._whidden = False
        self.dex_mode = 0               # 도감 선택 대상: 0 = 화면 안 동물 칸, 1 = 작업표시줄 동물 칸
        self.aframes = {}
        self.asheets = {}               # 동물 스프라이트 시트 (자른 프레임들)
        self._atime = 0.0
        self.best = 0
        self.card_ui = []
        self.main = None
        self.shop = None
        self.shop_body = None
        self.shop_tab = 0               # 상점에서 보고 있는 탭 (저장 안 함)
        self.pv_skin = None             # 미리보기 중인 스킨 (저장 안 함)
        self.pv_font = None             # 미리보기 중인 글꼴 (저장 안 함)
        self.lvwin = None
        self.lvbody = None
        self.nwin = None                # 공지 창
        self.nbody = None
        self.cwin = None
        self.cbody = None
        self.crop_sel = None
        self.imgs = {}
        self.boost = None               # 진행 중인 부스트 {"id","mult","until"} (저장 안 함) - 실제 값은 self.game에 있음
        self.lboost = None              # 레벨 부스터 {"mult","until"} (저장 안 함) - 실제 값은 self.game에 있음
        self._gifs = {}                 # GIF 프레임 (파일 이름 -> 프레임 목록, 처음 필요할 때 한 번 읽음)
        self._gif_labels = {"crop": [], "level": []}
        self._gif_idx = 0
        self._gif_job = None
        self.bw = {}                    # 부스트 표시 위젯 {"crop"/"level": {...}}
        self.boost_row = None
        self.click_recent = deque()     # 최근 1초 안의 클릭 시각 (초당 CLICK_CAP 제한용)
        self._gems = -1
        self.gacha = None
        self.gacha_body = None
        self.gacha_tab = 0
        self.gacha_result = None        # 가장 최근 뽑기 결과 (저장 안 함)
        self._dex_canvas = None
        self._feat_canvas = None        # 기능 탭의 스크롤 영역
        self._feat_parent = None        # 기능 탭 줄을 넣을 곳 (기능 탭을 만드는 동안만 값이 있음)
        self._dex_msg = ""
        self._dirty = False          # 화면을 다시 그려야 하는지 (키를 눌렀을 때 true)
        self._unsaved = False        # 저장 안 한 변화가 있는지
        self._last_geo = ""
        self._vc = {}                # 마지막으로 화면에 쓴 글자 (같으면 다시 쓰지 않음)
        self._bar_w = -1
        self._shop_job = None
        self._gsig = None
        self._shop_sig = None
        self._shop_lack = []
        self._level = 0
        self._coins = -1
        self.lvl_bar = None
        self.mini_ui = []               # 미니 버전의 작물 칸들
        self.mini_canvas = None         # 미니 작물 영역(세로 스크롤)
        self.mini_vbar = None
        self.mini_up = None
        self.mini_down = None
        self._mini_arrow_sig = None
        self._ntip = None               # 줄여 쓴 숫자 위에 올렸을 때 전체 숫자를 보여 주는 말풍선
        self._ntip_widget = None
        self._ntip_get = None
        self._round_job = None          # 미니 둥근 모서리 다시 맞추기 예약
        self._round_sig = None
        self._mini_len = -1             # 미니 총 횟수 글자 길이 (글자 크기 자동 조절용)
        self._tip = None                # 미니 말풍선
        self._tip_crop = None
        self._hide_job = None
        self._drag = (0, 0)
        self._press = (0, 0)         # 마지막으로 누른 화면 위치 (클릭과 드래그 구분용)
        self._hb_grab = 0.0
        self._fit_h = 340
        self._min_state = None

        # 설정값 (메뉴의 체크 표시와 연결됨)
        self.topmost_var = tk.BooleanVar(value=bool(self.settings.get("topmost", False)))
        self.mini_var = tk.BooleanVar(value=self.mini)
        self.strip_var = tk.BooleanVar(value=bool(self.settings.get("show_strip", True)))
        self.walk_normal_var = tk.BooleanVar(value=bool(self.settings.get("walk_normal", True)))
        self.walk_mini_var = tk.BooleanVar(value=bool(self.settings.get("walk_mini", True)))

        root.title("쌀먹")
        try:        # 아이콘 파일이 있으면 적용 (상점 등 새 창에도 같이 적용됨)
            icon = resource_path(ICON_NAME)
            if os.path.exists(icon):
                root.iconbitmap(default=icon)
        except Exception:
            pass
        root.minsize(MINI_W if self.mini else NORMAL_W, 100)
        root.geometry(self.initial_geometry())

        # ----- 우클릭 / 설정 메뉴 (스킨을 바꿔도 다시 만들지 않음) -----
        self.menu = tk.Menu(root, tearoff=0)
        self.menu.add_checkbutton(label="항상 위에 표시", variable=self.topmost_var,
                                  command=self.change_topmost)
        self.menu.add_checkbutton(label="미니 버전", variable=self.mini_var,
                                  command=self.change_mini)
        self.menu.add_checkbutton(label="화면 안 동물 (기본 화면)", variable=self.strip_var,
                                  command=self.change_strip)
        self.menu.add_checkbutton(label="작업표시줄 동물 (기본 화면)", variable=self.walk_normal_var,
                                  command=self.change_walk)
        self.menu.add_checkbutton(label="작업표시줄 동물 (미니 버전)", variable=self.walk_mini_var,
                                  command=self.change_walk)
        self.walk_mon_var = tk.StringVar(value=self.settings.get("walk_monitor", ""))
        self.mon_menu = tk.Menu(self.menu, tearoff=0)           # 열 때마다 연결된 모니터로 새로 채움
        self.menu.add_cascade(label="작업표시줄 동물 모니터", menu=self.mon_menu)
        self.menu.add_separator()
        self.menu.add_command(label="상점", command=self.open_shop)
        self.menu.add_command(label="뽑기", command=self.open_gacha)
        self.menu.add_command(label="공지", command=self.open_notice)
        self.menu.add_command(label="레벨 표 보기", command=self.open_levels)
        self.menu.add_command(label="최소화", command=self.minimize)
        self.menu.add_separator()
        self.menu.add_command(label="기록 초기화...", command=self.request_reset)
        self.menu.add_command(label="종료", command=self.close)

        # 감시할 가상키 (마우스 버튼 제외, Shift/Ctrl/Alt 공용 코드는 좌우 키로 대신 감지). 총 횟수만 셉니다.
        skip = {0x10, 0x11, 0x12}
        self.vks = [vk for vk in range(8, 255) if vk not in skip]
        self.down = [False] * 256

        self.build_ui()
        self.fit_height()
        self.apply_topmost()
        self.apply_borderless()
        root.bind("<MouseWheel>", self.on_wheel)        # 작물 카드를 휠로 좌우로 넘김
        root.bind("<Configure>", self.on_root_configure, add="+")

        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Map>", self.on_map)
        self.poll()
        self.autosave()
        self.tick()
        self.ui_flush()

    def setup_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Farm.Horizontal.TProgressbar", troughcolor=LINE, background=HOT,
                        bordercolor=PANEL, lightcolor=HOT, darkcolor=HOT, thickness=6)

    # ============================================================
    #  화면 만들기 (스킨을 바꾸면 이 함수로 전체를 새 색으로 다시 만듭니다)
    # ============================================================
    def build_ui(self):
        self.acv = None            # 이전 화면의 동물 칸은 main과 함께 사라짐
        self.sprites = {}
        self.mini_canvas = self.mini_vbar = self.mini_up = self.mini_down = None
        self._mini_arrow_sig = None
        if self._atime_job is not None:      # 옛 이동 타이머가 새 화면에서 겹쳐 돌지 않게
            try:
                self.root.after_cancel(self._atime_job)
            except Exception:
                pass
            self._atime_job = None
        self.sync_walkers()                  # 작업표시줄 동물은 화면을 다시 만들어도 그대로 두고 타이머만 이어 붙임
        if self.mini:
            self.build_mini_ui()
            return
        root = self.root
        root.configure(bg=BG)
        self.setup_style()
        self.main = tk.Frame(root, bg=BG)
        self.main.pack(fill="both", expand=True)
        main = self.main

        # ----- 상단 바 -----
        top = tk.Frame(main, bg=BG)
        top.pack(fill="x", padx=16, pady=(12, 0))
        self.total_var = tk.StringVar()
        tbox = tk.Frame(top, bg=BG)             # 큰 숫자(실제 타자 수) + 아래에 작게 레벨 반영 타자 수
        tbox.pack(side="left")
        total_lbl = tk.Label(tbox, textvariable=self.total_var, bg=BG, fg=HOT,
                             font=fnt(34, "bold"))
        total_lbl.pack(anchor="w")
        self.exp_var = tk.StringVar()
        self.bonus_var = tk.StringVar()
        exp_row = tk.Frame(tbox, bg=BG)
        exp_row.pack(anchor="w")
        exp_lbl = tk.Label(exp_row, textvariable=self.exp_var, bg=BG, fg=SUB, font=fnt(9))
        exp_lbl.pack(side="left")
        bonus_lbl = tk.Label(exp_row, textvariable=self.bonus_var, bg=BG, fg=GOLD, font=fnt(9))
        bonus_lbl.pack(side="left", padx=(4, 0))
        for w in (exp_lbl, bonus_lbl):
            self.attach_num_tip(w, lambda: self.exp_tip_text(True))

        # 플레이어 레벨: 'Lv. 7' + 다음 레벨까지 진행 바
        lv_box = tk.Frame(top, bg=BG)
        lv_box.pack(side="left", anchor="s", padx=(28, 16), pady=(0, 8))
        lv_row = tk.Frame(lv_box, bg=BG)
        lv_row.pack(fill="x")
        self.lvl_var = tk.StringVar()
        self.lvl_sub_var = tk.StringVar()
        lvl_lbl = tk.Label(lv_row, textvariable=self.lvl_var, bg=BG, fg=TEXT, font=fnt(12, "bold"))
        lvl_lbl.pack(side="left")
        lvl_sub = tk.Label(lv_row, textvariable=self.lvl_sub_var, bg=BG, fg=SUB, font=fnt(9))
        lvl_sub.pack(side="right", padx=(12, 0))
        self.lvl_bar = tk.Canvas(lv_box, width=LV_BAR_W, height=6, bg=LINE, highlightthickness=0)
        self.lvl_bar.pack(pady=(3, 0))

        # 버튼 묶음: 버튼 둘레를 받침(PANEL 색)으로 감쌉니다.
        btns = tk.Frame(top, bg=PANEL)
        btns.pack(side="right", anchor="s", pady=(0, 6))
        self.make_btn(btns, "shop", "상점", self.open_shop, primary=True).pack(
            side="left", padx=(6, 3), pady=6)
        self.make_btn(btns, "gacha", "뽑기", self.open_gacha).pack(side="left", padx=3, pady=6)
        self.make_btn(btns, "notice", "공지", self.open_notice).pack(side="left", padx=3, pady=6)
        self.menu_btn = self.make_btn(btns, "settings", "설정", self.menu_from_button)
        self.menu_btn.pack(side="left", padx=3, pady=6)
        self.make_btn(btns, "minimize", "최소화", self.minimize).pack(side="left", padx=3, pady=6)
        self.make_btn(btns, "close", "닫기", self.close).pack(side="left", padx=(3, 6), pady=6)
        self.coin_var = tk.StringVar()
        self.gem_var = tk.StringVar()
        # 재화는 버튼 왼쪽에 위아래로 쌓음 (위 코인, 아래 보석, 왼쪽 맞춤). 부스트 줄과 같은 높이라
        # 코인 줄은 작물 부스트와, 보석 줄은 레벨 부스터와 가로로 나란히 맞습니다.
        money_col = tk.Frame(top, bg=BG)
        money_col.pack(side="right", anchor="s", pady=(0, 8), padx=(0, 14))
        slots = []
        for _ in range(2):
            slot = tk.Frame(money_col, bg=BG)
            slot.pack(fill="x")
            tk.Frame(slot, bg=BG, width=1, height=BOOST_SLOT_H).pack(side="left")   # 줄 높이 고정용
            slots.append(slot)
        coin_lbl, coin_parts = self.money_label(slots[0], "coin", BG, GOLD, fnt(12, "bold"), self.coin_var)
        coin_lbl.pack(side="left")
        gem_lbl, gem_parts = self.money_label(slots[1], "gem", BG, HOT, fnt(12, "bold"), self.gem_var)
        gem_lbl.pack(side="left")
        self._coin_lbl = money_col
        for w in coin_parts:
            self.attach_num_tip(w, lambda: self.full_text(self.farm["coins"], " 코인"))
        for w in gem_parts:
            self.attach_num_tip(w, lambda: self.full_text(self.gems, " 보석"))
        money_parts = [money_col, *slots, coin_lbl, gem_lbl] + coin_parts + gem_parts
        self._gif_labels = {"crop": [], "level": []}
        self.bw = {}
        # 부스트 표시: 코인 왼쪽에 위아래로 쌓음. 위 줄은 코인으로 산 작물 부스트, 아래 줄은 보석으로 산 레벨
        # 부스터. 자리는 고정이라 하나만 켜져도 줄이 안 움직이고, 글자는 오른쪽(코인 쪽)에 맞춥니다.
        self.boost_row = tk.Frame(top, bg=BG)
        self.boost_row.pack(side="right", anchor="s", pady=(0, 8), padx=(0, 10), after=money_col)
        for kind in ("crop", "level"):
            slot = tk.Frame(self.boost_row, bg=BG)
            slot.pack(fill="x")
            tk.Frame(slot, bg=BG, width=1, height=BOOST_SLOT_H).pack(side="left")   # 줄 높이 고정용
            box = tk.Frame(slot, bg=BG)
            gif = self.make_gif_label(box, kind)
            if gif is not None:
                gif.pack(side="left", padx=(0, 4))
            var = tk.StringVar()
            tk.Label(box, textvariable=var, bg=BG, fg=HOT,
                     font=fnt(10, "bold")).pack(side="left")
            self.bw[kind] = {"box": box, "var": var, "on": False}
        self.attach_num_tip(total_lbl, lambda: self.full_text(self.total, "회"))
        self.cps_var = tk.StringVar()
        cps_lbl = tk.Label(top, textvariable=self.cps_var, bg=BG, fg=SUB,
                           font=fnt(10), justify="right")
        cps_lbl.pack(side="right", anchor="s", pady=(0, 6), padx=(0, 18))

        # ----- 작물 카드 영역 (마우스 휠 / 아래 가는 막대로 좌우로 넘김) -----
        self.strip_canvas = tk.Canvas(main, height=CARD_H + 8, bg=BG, highlightthickness=0,
                                      xscrollincrement=40)
        self.strip_canvas.pack(fill="x", padx=12, pady=(10, 0))
        self.strip_inner = tk.Frame(self.strip_canvas, bg=BG)
        self.strip_canvas.create_window((0, 0), window=self.strip_inner, anchor="nw")
        self.strip_inner.bind("<Configure>", self.on_strip_configure)
        self.hbar = tk.Canvas(main, height=8, bg=BG, highlightthickness=0, cursor="hand2")
        self.hbar.pack(fill="x", padx=(12, 34), pady=(2, 10))
        self.hbar.bind("<Configure>", lambda e: self.on_xscroll(*self.strip_canvas.xview()))
        self.hbar.bind("<ButtonPress-1>", self.hbar_press)
        self.hbar.bind("<B1-Motion>", self.hbar_move)
        self.strip_canvas.configure(xscrollcommand=self.on_xscroll)

        self.sync_animals(refit=False)

        # 창 이동: 카드 영역과 위쪽 숫자 부분을 끌면 됩니다 (버튼은 제외). 우클릭 메뉴는 여러 곳에서
        for w in (main, top, btns, tbox, total_lbl, exp_row, exp_lbl, bonus_lbl, cps_lbl,
                  self.strip_canvas, self.strip_inner, self.hbar, *money_parts):
            self.bind_drag(w)
        for w in (main, top, btns, tbox, total_lbl, exp_row, exp_lbl, bonus_lbl, cps_lbl, lv_box, lv_row, lvl_lbl,
                  lvl_sub, self.lvl_bar, self.strip_canvas, self.strip_inner, *money_parts):
            w.bind("<Button-3>", self.show_menu)
        # 레벨 표시를 왼쪽 클릭하면 레벨 표 창이 열립니다
        for w in (lv_box, lv_row, lvl_lbl, lvl_sub, self.lvl_bar):
            w.bind("<Button-1>", lambda e: self.open_levels())
            w.config(cursor="hand2")

        self.build_cards()
        self.update_total()
        self.refresh_farm()

    # ============================================================
    #  미니 버전: 총 횟수 + 레벨 + 작물 칸(16픽셀 그림, 다 자란 것을 누르면 수확)
    # ============================================================
    def build_mini_ui(self):
        root = self.root
        root.configure(bg=BG)
        self.setup_style()
        self.main = tk.Frame(root, bg=BG)
        self.main.pack(fill="both", expand=True)
        main = self.main
        self.total_var = tk.StringVar()
        self.lvl_var = tk.StringVar()
        self.lvl_sub_var = tk.StringVar()       # 미니에는 안 보이지만 갱신 코드가 같이 씀
        self.coin_var = tk.StringVar()
        self.gem_var = tk.StringVar()           # 미니에는 안 보이지만 갱신 코드가 같이 씀
        self.cps_var = tk.StringVar()
        self.lvl_bar = None
        self._mini_len = -1
        self.clock_var = tk.StringVar()         # 윈도우 시계 (24시간제, 분이 바뀔 때만 갱신)
        self.clock_lbl = tk.Label(main, textvariable=self.clock_var, bg=BG, fg=SUB,
                                  font=fnt(14), pady=0)
        try:
            clock_h = tkfont.Font(font=fnt(14)).metrics("linespace")
        except Exception:
            clock_h = 24
        # 시계는 자리를 차지하지 않게 띄워 놓고, 총합계를 그 아래로 바짝 붙입니다.
        self.clock_lbl.place(relx=0.5, y=MINI_CLOCK_TOP, anchor="n")
        try:                                    # 총합계 칸 높이를 고정 (글자가 작아져도 창 높이가 안 변함)
            total_h = tkfont.Font(font=fnt(30, "bold")).metrics("linespace")
        except Exception:
            total_h = 48
        self.total_box = tk.Frame(main, bg=BG, height=total_h)
        self.total_box.pack(fill="x", padx=8,
                            pady=(MINI_CLOCK_TOP + clock_h - MINI_CLOCK_OVERLAP, 0))
        self.total_box.pack_propagate(False)
        self.total_lbl = tk.Label(self.total_box, textvariable=self.total_var, bg=BG, fg=HOT,
                                  font=fnt(30, "bold"))
        self.total_lbl.pack(fill="both", expand=True)
        self.clock_lbl.lift()
        self.exp_var = tk.StringVar()                    # 미니에는 안 보이지만 갱신 코드가 같이 씀
        self.bonus_var = tk.StringVar()
        self._gif_labels = {"crop": [], "level": []}
        self.bw = {}
        for kind in BOOST_KINDS:                         # 레벨은 시계 왼쪽, 작물은 시계 오른쪽 (시간은 말풍선)
            lab = self.make_gif_label(main, kind)
            fallback = lab is None
            if fallback:                                 # 그림이 없으면 작은 x2 글자
                lab = tk.Label(main, text="", bg=BG, fg=HOT, font=fnt(9, "bold"))
            self.attach_num_tip(lab, lambda k=kind: self.boost_tip_text(k))
            self.bind_drag(lab)
            self.bw[kind] = {"box": lab, "var": tk.StringVar(), "on": False, "text": fallback}
        self.attach_num_tip(self.total_lbl, lambda: self.exp_tip_text(False))
        lvl_lbl = tk.Label(main, textvariable=self.lvl_var, bg=BG, fg=TEXT,
                           font=fnt(14, "bold"), cursor="hand2")
        lvl_lbl.pack(pady=(6, 0))
        lvl_lbl.bind("<Button-1>", lambda e: self.open_levels())      # 눌러서 레벨 표
        self.mini_up = self.make_arrow_slot(main, -1)       # 위로 가릴 줄이 있으면 ▲
        self.mini_grid = tk.Frame(main, bg=BG)
        self.mini_grid.pack(fill="x", padx=MINI_PAD)
        self.mini_down = self.make_arrow_slot(main, 1)      # 아래로 가릴 줄이 있으면 ▼
        self.build_mini_cells()
        for w in (main, self.clock_lbl, self.total_box, self.total_lbl, self.mini_grid):
            self.bind_drag(w)
        for w in (main, self.clock_lbl, self.total_box, self.total_lbl, lvl_lbl, self.mini_grid):
            w.bind("<Button-3>", self.show_menu)
        self.update_clock()
        self.update_boost_ui()
        self.update_total()
        self.refresh_farm()

    def update_clock(self):
        """미니의 시계를 윈도우 시각(24시간제 HH:MM)으로 맞춥니다. 같은 글자면 건드리지 않음."""
        if self.mini:
            self._setv("clock", self.clock_var, time.strftime("%H:%M"))

    def make_arrow_slot(self, parent, direction):
        """미니 작물 영역 위/아래의 고정 높이 줄. 가려진 줄이 있을 때만 ▲/▼가 보이고, 누르면 한 줄 이동."""
        slot = tk.Frame(parent, bg=BG, height=MINI_ARROW_H)
        slot.pack(fill="x")
        slot.pack_propagate(False)
        lab = tk.Label(slot, text="", bg=BG, fg=SUB, font=fnt(6), cursor="hand2")
        lab.place(relx=0.5, rely=0.5, anchor="center")
        lab.bind("<Button-1>", lambda e, d=direction: self.mini_scroll(d))
        self.bind_drag(slot)
        slot.bind("<Button-3>", self.show_menu)
        return lab

    def mini_rows(self):
        return (len(self.farm["crops"]) + MINI_COLS - 1) // MINI_COLS

    def mini_top_row(self):
        try:
            return max(0, int(round(self.mini_canvas.canvasy(0) / MINI_ROW_H)))
        except Exception:
            return 0

    def mini_scroll(self, delta):
        """미니 작물 영역을 한 줄씩 위(-1)/아래(1)로. 줄이 다 보이면 아무것도 안 함."""
        if self.mini_canvas is None or self.mini_rows() <= MINI_ROWS:
            return
        try:
            self.mini_canvas.yview_scroll(delta, "units")
        except tk.TclError:
            return
        self.update_mini_arrows()

    def on_mini_yscroll(self, lo, hi):
        """미니 작물 영역이 움직이면 오른쪽 가는 막대를 다시 그립니다. 다 보이면 막대는 숨김."""
        bar = self.mini_vbar
        if bar is None:
            return
        try:
            bar.delete("all")
            lo, hi = float(lo), float(hi)
            if hi - lo >= 0.999:
                return
            h = MINI_ROWS * MINI_ROW_H
            bar.create_rectangle(0, 0, 2, h, fill=LINE, width=0)
            bar.create_rectangle(0, lo * h, 2, hi * h, fill=HOT, width=0)
        except tk.TclError:
            pass

    def update_mini_arrows(self, force=False):
        """가려진 줄이 있는 쪽에 ▲/▼를 보입니다. 거기에 다 자란 작물이 있으면 강조색."""
        if self.mini_canvas is None or self.mini_up is None or self.mini_down is None:
            return
        rows, top = self.mini_rows(), self.mini_top_row()
        above, below = top > 0, top + MINI_ROWS < rows
        ripe_up = ripe_down = False
        for i, st in enumerate(self.farm["crops"]):
            if st["stage"] >= 3:
                r = i // MINI_COLS
                if r < top:
                    ripe_up = True
                elif r >= top + MINI_ROWS:
                    ripe_down = True
        sig = (above, below, ripe_up, ripe_down)
        if not force and sig == self._mini_arrow_sig:
            return
        self._mini_arrow_sig = sig
        self.mini_up.config(text="▲" if above else "", fg=HOT if ripe_up else SUB)
        self.mini_down.config(text="▼" if below else "", fg=HOT if ripe_down else SUB)

    def build_mini_cells(self):
        """미니의 작물 칸을 (다시) 만듭니다. 작물이 추가되거나 초기화될 때만 호출됩니다.
        칸 영역은 크기가 고정이고, 줄이 MINI_ROWS를 넘으면 마우스 휠로 위아래로 넘깁니다."""
        self.hide_tip()
        for w in self.mini_grid.winfo_children():
            w.destroy()
        self.mini_ui = []
        self._mini_arrow_sig = None
        cw, ch = MINI_W - 2 * MINI_PAD, MINI_ROWS * MINI_ROW_H
        cv = tk.Canvas(self.mini_grid, width=cw, height=ch, bg=BG, highlightthickness=0,
                       yscrollincrement=MINI_ROW_H)
        cv.pack()
        self.mini_canvas = cv
        self.mini_vbar = tk.Canvas(self.mini_grid, width=2, height=ch, bg=BG, highlightthickness=0)
        self.mini_vbar.place(relx=1.0, x=0, y=0, anchor="ne")
        holder = tk.Frame(cv, bg=BG)
        cv.create_window((cw // 2, 0), window=holder, anchor="n")     # 가운데 정렬
        cv.configure(scrollregion=(0, 0, cw, max(self.mini_rows(), MINI_ROWS) * MINI_ROW_H),
                     yscrollcommand=self.on_mini_yscroll)
        for w in (cv, holder):
            self.bind_drag(w)
            w.bind("<Button-3>", self.show_menu)
        for i, st in enumerate(self.farm["crops"]):
            name = st["id"]
            cell = tk.Frame(holder, bg=PANEL, width=MINI_CELL, height=MINI_CELL,
                            highlightthickness=1, highlightbackground=LINE)
            cell.grid(row=i // MINI_COLS, column=i % MINI_COLS, padx=MINI_GAP // 2 + 1,
                      pady=MINI_GAP // 2 + 1)
            cell.grid_propagate(False)
            cell.pack_propagate(False)
            pic = tk.Label(cell, bg=PANEL, fg=SUB, font=fnt(9))
            pic.pack(expand=True)
            for w in (cell, pic):
                w.bind("<ButtonPress-1>", self.drag_start)
                w.bind("<B1-Motion>", self.drag_move)
                w.bind("<ButtonRelease-1>", lambda e, n=name: self.mini_click(e, n))
                w.bind("<Enter>", lambda e, n=name: self.show_tip(n))
                w.bind("<Leave>", lambda e: self.hide_tip_later())
                w.bind("<Button-3>", self.show_menu)
            self.mini_ui.append({"cell": cell, "pic": pic, "sig": None})
        self.update_mini_arrows(force=True)
        try:
            self.fit_height()
        except Exception:
            pass

    def refresh_mini(self):
        for ui, st in zip(self.mini_ui, self.farm["crops"]):
            stage = st["stage"]
            sig = (st["id"], stage)
            if ui["sig"] == sig:
                continue
            ui["sig"] = sig
            photo = self.crop_image(st["id"], stage, TABLE_IMG)
            ui["pic"].config(image=photo if photo else "", text="" if photo else st["id"][:1])
            ui["pic"].image = photo
            if stage >= 3:          # 다 자랐으면 강조 테두리
                ui["cell"].config(highlightbackground=HOT, highlightthickness=2)
            else:
                ui["cell"].config(highlightbackground=LINE, highlightthickness=1)
        self.update_mini_arrows()
        if self._tip is not None:
            self.refresh_tip()

    def mini_click(self, e, crop_name):
        # 거의 안 움직였을 때만 수확 (끌었으면 창 이동)
        if abs(e.x_root - self._press[0]) <= 4 and abs(e.y_root - self._press[1]) <= 4:
            self.harvest(crop_name)

    def tip_text(self, name):
        st = self.crop_state(name)
        if st is None:
            return name, ""
        crop = CROP_BY_NAME[name]
        if st["stage"] >= 3:
            return name, f"작물 Lv. {st['level']} · 수확 가능 (눌러서 +{self.harvest_coins(st):,}코인)"
        pct = int(st["progress"] * 100 / crop["steps"][st["stage"]])
        return name, f"작물 Lv. {st['level']} · {STAGE_NAMES[st['stage']]} {pct}%"

    def show_tip(self, name):
        """마우스를 올린 작물의 이름과 진행률을 작은 말풍선으로 보여 줍니다."""
        if self._hide_job is not None:          # 칸 안쪽 그림으로 옮겨 가며 생긴 Leave는 무시
            self.root.after_cancel(self._hide_job)
            self._hide_job = None
        if self._tip is not None and self._tip_crop == name:
            return
        try:
            self.hide_tip()
            idx = [st["id"] for st in self.farm["crops"]].index(name)
            cell = self.mini_ui[idx]["cell"]
            tip = tk.Toplevel(self.root)
            tip.overrideredirect(True)
            tip.attributes("-topmost", True)
            box = tk.Frame(tip, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
            box.pack()
            self._tip_title = tk.Label(box, bg=PANEL, fg=TEXT, font=fnt(10, "bold"), anchor="w")
            self._tip_title.pack(fill="x", padx=8, pady=(5, 0))
            self._tip_sub = tk.Label(box, bg=PANEL, fg=SUB, font=fnt(9), anchor="w")
            self._tip_sub.pack(fill="x", padx=8, pady=(0, 5))
            self._tip = tip
            self._tip_crop = name
            self.refresh_tip()
            tip.geometry(f"+{cell.winfo_rootx()}+{cell.winfo_rooty() + MINI_CELL + 4}")
        except Exception:
            self._tip = None
            self._tip_crop = None

    def refresh_tip(self):
        try:
            title, sub = self.tip_text(self._tip_crop)
            self._tip_title.config(text=title)
            self._tip_sub.config(text=sub)
        except Exception:
            pass

    def hide_tip_later(self):
        if self._hide_job is None:
            self._hide_job = self.root.after(80, self.hide_tip)

    def hide_tip(self):
        self._hide_job = None
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:
                pass
        self._tip = None
        self._tip_crop = None

    # ----- 줄여 쓴 숫자에 마우스를 올리면 전체 숫자(원 단위) 말풍선 -----
    def full_text(self, n, suffix=""):
        """단위로 줄여서 보이는 숫자만 전체 숫자 글자를 돌려줍니다 (이미 전체가 보이면 빈 글자)."""
        n = int(n)
        return "" if fmt(n) == f"{n:,}" else f"{n:,}{suffix}"

    def attach_num_tip(self, widget, getter):
        widget.bind("<Enter>", lambda e: self.num_tip_show(widget, getter), add="+")
        widget.bind("<Leave>", lambda e: self.num_tip_hide(), add="+")

    def num_tip_show(self, widget, getter):
        try:
            self.num_tip_hide()
            text = getter()
            if not text:
                return
            tip = tk.Toplevel(self.root)
            tip.overrideredirect(True)
            tip.attributes("-topmost", True)
            box = tk.Frame(tip, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
            box.pack()
            lab = tk.Label(box, text=text, bg=PANEL, fg=TEXT, font=fnt(10))
            lab.pack(padx=8, pady=4)
            tip.geometry(f"+{widget.winfo_rootx()}+{widget.winfo_rooty() + widget.winfo_height() + 4}")
            self._ntip, self._ntip_widget, self._ntip_get, self._ntip_label = tip, widget, getter, lab
        except Exception:
            self._ntip = None

    def refresh_ntip(self):
        """말풍선을 보고 있는 동안 숫자가 바뀌면 같이 고칩니다. 대상이 없어졌으면 닫습니다."""
        try:
            if not self._ntip_widget.winfo_exists():
                self.num_tip_hide()
                return
            text = self._ntip_get()
            if not text:
                self.num_tip_hide()
            else:
                self._ntip_label.config(text=text)
        except Exception:
            self.num_tip_hide()

    def num_tip_hide(self):
        if self._ntip is not None:
            try:
                self._ntip.destroy()
            except Exception:
                pass
        self._ntip = self._ntip_widget = self._ntip_get = None

    def fit_total_font(self, txt):
        """미니의 총 횟수가 너비를 넘으면 글자 크기를 한 단계씩 줄입니다."""
        if len(txt) == self._mini_len:
            return
        self._mini_len = len(txt)
        avail = MINI_W - 2 * 8 - 4
        size = 30
        while size > 10:
            try:
                if tkfont.Font(font=fnt(size, "bold")).measure(txt) <= avail:
                    break
            except Exception:
                break
            size -= 2
        self.total_lbl.config(font=fnt(size, "bold"))
        self.fit_height()

    def change_strip(self):
        """기본 화면 아래의 동물 켜기/끄기 (끄면 동물만 사라지고 빈 칸과 창 크기는 그대로)."""
        self.settings["show_strip"] = bool(self.strip_var.get())
        self.sync_animals()
        self.save_now()

    def change_walk(self):
        """작업표시줄 동물 켜기/끄기 (기본 화면 / 미니 버전 따로)."""
        self.settings["walk_normal"] = bool(self.walk_normal_var.get())
        self.settings["walk_mini"] = bool(self.walk_mini_var.get())
        self.sync_walkers()
        self.save_now()

    def change_mini(self):
        """미니 버전 켜기/끄기. 모드마다 창 위치를 따로 기억합니다."""
        self.save_now()                          # 지금 모드의 창 위치/크기를 먼저 저장
        self.hide_tip()
        self.mini = bool(self.mini_var.get())
        self.settings["mini"] = self.mini
        try:                                     # 이전 모드의 크기 제한을 풀고 새 모드 크기로
            self.root.minsize(1, 1)
            self.root.maxsize(32000, 32000)
        except Exception:
            pass
        self.root.geometry(self.initial_geometry())
        self._round_sig = None
        self.rebuild_ui()
        self.apply_round()
        self.save_now()

    def rebuild_ui(self):
        self._rebuild_ui()

    def _rebuild_ui(self):
        """스킨이 바뀌거나 초기화될 때 화면 전체를 현재 스킨 색으로 다시 만듭니다."""
        self.hide_tip()
        self.num_tip_hide()
        if self.main is not None:
            self.main.destroy()
        self.card_ui = []
        self.mini_ui = []
        self._level = level_of(self.exp)      # 창들은 호출한 쪽에서 이미 새로 그렸으므로 다시 그리지 않음
        self._coins = self.farm["coins"]
        self._gems = self.farm["gems"]
        self._vc = {}
        self._bar_w = -1
        self.build_ui()
        self.update_boost_ui()
        self.fit_height()

    # ----- 창 위치/크기 -----
    def on_screen(self, w, h, x, y):
        try:
            gm = self.user32.GetSystemMetrics
            vx, vy, vw, vh = gm(76), gm(77), gm(78), gm(79)
            return vx - w + 80 < x < vx + vw - 80 and vy < y < vy + vh - 80
        except Exception:
            return False

    def initial_geometry(self):
        if self.mini:       # 미니: 따로 저장한 위치, 처음엔 일반 화면의 위치에서 시작
            pos = parse_pos(self.settings.get("mini_pos")) or parse_pos(self.settings.get("geometry"))
            if pos and self.on_screen(MINI_W, 200, *pos):
                return f"{MINI_W}x200+{pos[0]}+{pos[1]}"
            return f"{MINI_W}x200"
        pos = parse_pos(self.settings.get("geometry", ""))      # 크기는 고정이라 저장된 위치만 씁니다
        if pos is None or not self.on_screen(NORMAL_W, 340, *pos):
            return DEFAULT_GEO
        return f"{NORMAL_W}x340+{pos[0]}+{pos[1]}"

    def fit_height(self):
        """창 높이를 내용(상단 바 + 작물 카드 + 막대)에 딱 맞게 고정합니다. 너비만 바꿀 수 있어요."""
        try:
            self.root.update_idletasks()
            h = self.main.winfo_reqheight()
            if h < 100:
                return
            self._fit_h = h
            if self.mini:
                self.root.minsize(MINI_W, h)
                self.root.maxsize(MINI_W, h)
                self.root.geometry(f"{MINI_W}x{h}")
                return
            self.root.minsize(NORMAL_W, h)
            self.root.maxsize(NORMAL_W, h)
            self.root.geometry(f"{NORMAL_W}x{h}")
        except Exception:
            pass

    # 창 이동: 카드 영역/위쪽 숫자 부분을 드래그
    def bind_drag(self, w):
        w.bind("<ButtonPress-1>", self.drag_start)
        w.bind("<B1-Motion>", self.drag_move)

    def drag_start(self, e):
        self._press = (e.x_root, e.y_root)
        self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

    def drag_move(self, e):
        dx, dy = self._drag
        self.root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

    # ----- 메뉴 -----
    def show_menu(self, e):
        self.popup(self.menu, e.x_root, e.y_root)

    def menu_from_button(self):
        b = self.menu_btn
        self.popup(self.menu, b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def popup(self, menu, x, y):
        if menu is self.menu:
            self.fill_monitor_menu()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    # ----- 설정 적용 -----
    def apply_topmost(self):
        self.root.attributes("-topmost", bool(self.topmost_var.get()))

    def apply_round(self):
        """미니 버전(테두리 숨김일 때만)의 창 모서리를 둥글게 합니다.
        1) Windows 11: 윈도우 자체 기능(DWM)으로 매끄럽게  2) 안 되면 창 모양을 둥근 영역으로 잘라 냄."""
        self._round_job = None
        try:
            hwnd = self.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        except Exception:
            return
        round_on = bool(self.mini)
        dwm_ok = False
        if MINI_ROUND_MODE in ("auto", "dwm"):
            try:
                pref = ctypes.c_int(2 if round_on else 0)       # 33: 모서리 설정 / 2: 둥글게, 0: 기본
                hr = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    ctypes.c_void_p(hwnd), 33, ctypes.byref(pref), ctypes.sizeof(pref))
                dwm_ok = (hr == 0)
            except Exception:
                dwm_ok = False
        try:
            w, h = self.root.winfo_width(), self.root.winfo_height()
            if round_on and not dwm_ok and MINI_ROUND_MODE != "dwm" and w >= 100 and h >= 50:
                gdi = ctypes.windll.gdi32
                gdi.CreateRoundRectRgn.restype = ctypes.c_void_p
                rgn = gdi.CreateRoundRectRgn(0, 0, w + 1, h + 1, MINI_RADIUS * 2, MINI_RADIUS * 2)
                self.user32.SetWindowRgn(ctypes.c_void_p(hwnd), ctypes.c_void_p(rgn), True)
            else:
                self.user32.SetWindowRgn(ctypes.c_void_p(hwnd), None, True)
        except Exception:
            pass

    def on_root_configure(self, e):
        """미니의 크기가 바뀌면 둥근 영역을 다시 맞춥니다 (창을 옮길 때는 하지 않음)."""
        if e.widget is not self.root or not self.mini:
            return
        size = (e.width, e.height)
        if size == self._round_sig:
            return
        self._round_sig = size
        if self._round_job is not None:
            self.root.after_cancel(self._round_job)
        self._round_job = self.root.after(30, self.apply_round)

    def apply_borderless(self):
        """제목줄·테두리 숨김은 항상 적용 (시작할 때 한 번)."""
        self.root.overrideredirect(True)
        self.apply_round()
        self.show_in_taskbar()

    def show_in_taskbar(self):
        """테두리를 숨긴 창도 작업표시줄에 나타나게 합니다. (윈도우 창 스타일을 직접 바꿈)"""
        try:
            GWL_EXSTYLE, WS_EX_APPWINDOW, WS_EX_TOOLWINDOW = -20, 0x00040000, 0x00000080
            self.root.update_idletasks()
            hwnd = self.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            get = getattr(self.user32, "GetWindowLongPtrW", None) or self.user32.GetWindowLongW
            setl = getattr(self.user32, "SetWindowLongPtrW", None) or self.user32.SetWindowLongW
            get.restype = ctypes.c_ssize_t
            get.argtypes = [ctypes.c_void_p, ctypes.c_int]
            setl.restype = ctypes.c_ssize_t
            setl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
            style = get(hwnd, GWL_EXSTYLE)
            setl(hwnd, GWL_EXSTYLE, (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW)
            # 바뀐 스타일은 창을 한 번 숨겼다 보여야 작업표시줄에 반영됩니다
            self.root.withdraw()
            self.root.after(20, self.reshow_after_style)
        except Exception:
            pass

    def minimize(self):
        """최소화. 테두리를 숨긴 창은 그대로는 최소화가 안 되므로, 잠깐 테두리를 되살린 뒤 최소화합니다."""
        self._min_state = "pending"              # 테두리를 바꾸며 생기는 창 재표시는 '복원'으로 보지 않음
        self.root.overrideredirect(False)
        self.root.after(80, self.do_iconify)

    def do_iconify(self):
        self.root.iconify()
        self.root.after(250, self.mark_iconic)

    def mark_iconic(self):
        try:
            iconic = self.root.state() == "iconic"
        except Exception:
            iconic = False
        if iconic:
            self._min_state = "iconic"           # 이제부터 다시 나타나면 '복원'
        else:                                    # 최소화가 안 됐으면 원래 상태로 되돌림
            self._min_state = None
            self.restore_borderless()

    def on_map(self, e):
        """최소화에서 돌아오면 테두리 숨김 상태와 작업표시줄 표시를 다시 적용합니다."""
        if e.widget is not self.root or self._min_state != "iconic":
            return
        self._min_state = None
        self.refresh_all_now()                   # 돌아오자마자 숫자·시계·부스트를 최신으로
        self.root.after(10, self.restore_borderless)

    def refresh_all_now(self):
        """최소화 중 건너뛴 화면 갱신을 지금 한 번에 합니다."""
        try:
            self._dirty = False
            self.update_total()
            self.refresh_farm()
            self.update_clock()
            self.update_boost_ui()
        except Exception:
            pass

    def restore_borderless(self):
        self.root.overrideredirect(True)
        self.show_in_taskbar()
        self.apply_topmost()
        self.apply_round()
        self.refresh_all_now()

    def reshow_after_style(self):
        self.root.deiconify()
        self.apply_topmost()
        self.apply_round()
        self.refresh_all_now()

    def change_topmost(self):
        self.apply_topmost()
        self.save_now()

    # ============================================================
    #  작물 카드
    # ============================================================
    def on_strip_configure(self, e):
        self.strip_canvas.configure(scrollregion=(0, 0, e.width, e.height))

    def on_wheel(self, e):
        if self.mini:                       # 미니: 작물 칸을 한 줄씩 위아래로
            self.mini_scroll(-1 if e.delta > 0 else 1)
            return
        self.strip_canvas.xview_scroll(-1 if e.delta > 0 else 1, "units")

    def on_xscroll(self, lo, hi):
        """작물 카드 영역이 움직이면 아래 가는 막대를 다시 그립니다. 다 보이면 막대는 숨김."""
        lo, hi = float(lo), float(hi)
        bar = self.hbar
        bar.delete("all")
        if hi - lo >= 0.999:
            return
        w = max(1, bar.winfo_width())
        bar.create_rectangle(0, 2, w, 6, fill=LINE, width=0)
        bar.create_rectangle(lo * w, 1, hi * w, 7, fill=HOT, width=0)

    def hbar_press(self, e):
        lo, hi = self.strip_canvas.xview()
        f = e.x / max(1, self.hbar.winfo_width())
        self._hb_grab = (f - lo) if lo <= f <= hi else (hi - lo) / 2     # 막대를 잡았으면 잡은 자리 유지
        self.hbar_move(e)

    def hbar_move(self, e):
        self.strip_canvas.xview_moveto(e.x / max(1, self.hbar.winfo_width()) - self._hb_grab)

    def make_btn(self, parent, key, text, command, primary=False):
        """상단 버튼. images/btn_<key>.png 가 있으면 그림(글자 없이)으로, 없으면 글자 버튼으로 만듭니다."""
        bg, fg, active = (HOT, ON_HOT, HOT_HOVER) if primary else (LINE, TEXT, PANEL)
        img = self.get_image(f"btn_{key}", BTN_IMG)
        if img:
            # 그림에 이미 버튼 바탕이 그려져 있으니, 버튼 바탕은 둘레 받침(PANEL)과 같게 해서 그림만 보이게 함
            btn = tk.Button(parent, image=img, command=command, bg=PANEL, activebackground=PANEL,
                            relief="flat", borderwidth=0, highlightthickness=0, padx=2, pady=2,
                            cursor="hand2")
            btn.image = img
            return btn
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=active,
                         activeforeground=fg, relief="flat",
                         font=fnt(10, "bold" if primary else "normal"), padx=14, pady=4)

    @property
    def exp(self):
        return self.farm["exp"]

    @exp.setter
    def exp(self, v):
        self.farm["exp"] = v

    @property
    def gems(self):
        return self.farm["gems"]

    @gems.setter
    def gems(self, v):
        self.farm["gems"] = v

    # 게임 상태는 self.game 안에 있고, App 코드는 예전처럼 self.farm / self.boost / self.lboost 로 읽고 씁니다.
    @property
    def farm(self):
        return self.game.farm

    @farm.setter
    def farm(self, v):
        self.game.farm = v

    @property
    def boost(self):
        return self.game.boost

    @boost.setter
    def boost(self, v):
        self.game.boost = v

    @property
    def lboost(self):
        return self.game.lboost

    @lboost.setter
    def lboost(self, v):
        self.game.lboost = v

    @property
    def total(self):
        return self.game.total

    @total.setter
    def total(self, v):
        self.game.total = v

    @property
    def best(self):
        return self.game.best

    @best.setter
    def best(self, v):
        self.game.best = v

    @property
    def recent(self):
        return self.game.recent

    @recent.setter
    def recent(self, v):
        self.game.recent = v

    @property
    def last_press(self):
        return self.game.last_press

    @last_press.setter
    def last_press(self, v):
        self.game.last_press = v

    @property
    def cur_cps(self):
        return self.game.cur_cps

    @cur_cps.setter
    def cur_cps(self, v):
        self.game.cur_cps = v

    @property
    def click_recent(self):
        return self.game.click_recent

    @click_recent.setter
    def click_recent(self, v):
        self.game.click_recent = v

    def handle_expired(self):
        """Game에서 시간이 다 돼 끝난 부스트가 있으면 화면을 고칩니다."""
        if not self.game.expired:
            return
        done = self.game.pop_expired()
        if "boost" in done:
            self.update_boost_ui()
            self.request_shop_refresh()
        if "lboost" in done:
            self.refresh_gacha()

    def money_str(self, kind, value, tail=""):
        """재화 숫자 글자. 그림이 있으면 숫자만, 없으면 '숫자 코인'처럼 이름을 붙입니다."""
        if self.get_image(f"{kind}_16px", MONEY_IMG):
            return f"{value}{tail}"
        return f"{value} {MONEY_NAME[kind]}{tail}"

    def money_label(self, parent, kind, bg, fg, font, textvariable=None, text=None):
        """[재화 그림] 숫자 를 한 묶음으로 만듭니다. (묶음 틀, 안쪽 위젯들)을 돌려줘요."""
        box = tk.Frame(parent, bg=bg)
        parts = []
        img = self.get_image(f"{kind}_16px", MONEY_IMG)
        if img:
            pic = tk.Label(box, image=img, bg=bg, bd=0, highlightthickness=0)
            pic.image = img
            pic.pack(side="left", padx=(0, 4))
            parts.append(pic)
        kw = {"textvariable": textvariable} if textvariable is not None else {"text": text}
        lab = tk.Label(box, bg=bg, fg=fg, font=font, **kw)
        lab.pack(side="left")
        parts.append(lab)
        return box, parts

    # ============================================================
    #  뽑기 (새 창): 기능(보석으로 사는 것) / 뽑기 / 내 동물(도감)
    # ============================================================
    def gacha_alive(self):
        if self.gacha is None:
            return False
        try:
            return bool(self.gacha.winfo_exists())
        except Exception:
            return False

    def open_gacha(self):
        if self.gacha_alive():
            self.gacha.lift()
            self.refresh_gacha(True)
            return
        win = tk.Toplevel(self.root)
        win.title("뽑기")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.protocol("WM_DELETE_WINDOW", self.close_gacha)
        try:
            win.geometry(f"+{self.root.winfo_x() + 80}+{self.root.winfo_y() + 80}")
        except Exception:
            pass
        self.gacha = win
        win.bind("<MouseWheel>", self.gacha_wheel)
        self.build_gacha_body()

    def gacha_wheel(self, e):
        cv = self._dex_canvas if self.gacha_tab == 2 else self._feat_canvas if self.gacha_tab == 0 else None
        if cv is not None:
            try:
                cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
            except Exception:
                pass

    def build_gacha_body(self):
        if self.gacha_body is not None:
            try:
                self.gacha_body.destroy()
            except Exception:
                pass
        body = tk.Frame(self.gacha, bg=BG)
        body.pack(fill="both", expand=True)
        self.gacha_body = body
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 8))
        tk.Label(head, text="뽑기", bg=BG, fg=TEXT, font=fnt(14, "bold")).pack(side="left")
        self.gacha_gem_var = tk.StringVar()
        box, parts = self.money_label(head, "gem", BG, HOT, fnt(11, "bold"), self.gacha_gem_var)
        box.pack(side="right")
        for w in parts:
            self.attach_num_tip(w, lambda: self.full_text(self.gems, " 보석"))
        tabs = tk.Frame(body, bg=BG)
        tabs.pack(fill="x", padx=10)
        self.gacha_tab_btns = []
        for i, name in enumerate(GACHA_TABS):
            b = tk.Label(tabs, text=name, font=fnt(10), padx=10, pady=5, cursor="hand2")
            b.bind("<Button-1>", lambda e, i=i: self.select_gacha_tab(i))
            b.pack(side="left", padx=(0, 2))
            self.gacha_tab_btns.append(b)
        self.style_gacha_tabs()
        self.gacha_list = tk.Frame(body, bg=BG, width=GACHA_W, height=GACHA_H)
        self.gacha_list.pack(fill="both", expand=True)
        self.gacha_list.pack_propagate(False)
        self.refresh_gacha(True)

    def style_gacha_tabs(self):
        for i, b in enumerate(self.gacha_tab_btns):
            if i == self.gacha_tab:
                b.configure(bg=HOT, fg=ON_HOT, font=fnt(10, "bold"))
            else:
                b.configure(bg=PANEL, fg=SUB, font=fnt(10))

    def select_gacha_tab(self, i):
        if i == self.gacha_tab:
            return
        self.gacha_tab = i
        if i != 1:
            self.gacha_result = None          # 뽑기 탭을 나가면 결과 그림은 홍보 그림으로 돌아감
        self._dex_msg = ""
        self.style_gacha_tabs()
        self.refresh_gacha(True)

    def refresh_gacha(self, force=False):
        """위쪽 보석 숫자는 항상 고치고, 탭 안은 force이거나 도감이 아닐 때 다시 만듭니다
        (보석이 늘 때마다 도감의 스크롤 위치가 튀지 않게)."""
        if not self.gacha_alive():
            return
        self.gacha_gem_var.set(self.money_str("gem", fmt(self.gems)))
        if self.gacha_tab == 2 and not force:
            return
        if self.gacha_tab == 1:                   # 뽑기 탭: 버튼을 누를 수 있는지만 영향
            sig = (1, self.gems >= GACHA_COST)
        else:                                     # 기능 탭: 두 상품을 살 수 있는지, 부스터 사용 중인지
            sig = (self.gacha_tab, tuple(self.gems >= lb["gems"] for lb in LEVEL_BOOSTS),
                   self.gems >= (self.slot_price() or 0), self.gems >= (self.walk_slot_price() or 0),
                   self.lboost["mult"] if self.lboost_active() else 0)
        if not force and sig == self._gsig:       # 보석 숫자만 바뀐 경우엔 탭 안을 다시 만들지 않음
            return
        self._gsig = sig
        self.num_tip_hide()
        pos = 0.0
        keep = self._dex_canvas if self.gacha_tab == 2 else self._feat_canvas if self.gacha_tab == 0 else None
        if keep is not None:
            try:
                pos = keep.yview()[0]
            except Exception:
                pos = 0.0
        for w in self.gacha_list.winfo_children():
            w.destroy()
        self._dex_canvas = None
        self._feat_canvas = None
        if self.gacha_tab == 0:
            self.build_gacha_features(pos)
        elif self.gacha_tab == 1:
            self.build_gacha_pull()
        else:
            self.build_gacha_dex(pos)

    # ----- 기능 탭 -----
    def gacha_row(self, name, desc, price=None, cmd=None, note="", blocked=""):
        parent = self._feat_parent or self.gacha_list
        tk.Frame(parent, bg=LINE, height=1).pack(fill="x")
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", padx=14, pady=10)
        left = tk.Frame(row, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=name, bg=BG, fg=TEXT, font=fnt(11, "bold"), anchor="w").pack(fill="x")
        tk.Label(left, text=desc, bg=BG, fg=SUB, font=fnt(9), anchor="w", justify="left",
                 wraplength=230).pack(fill="x")
        right = tk.Frame(row, bg=BG)
        right.pack(side="right", padx=(12, 0))
        if note:
            tk.Label(right, text=note, bg=BG, fg=SUB, font=fnt(9)).pack(anchor="e")
        if price is None:
            return
        price_box, _ = self.money_label(right, "gem", BG, HOT, fnt(10),
                                        text=self.money_str("gem", fmt(price)))
        price_box.pack(anchor="e")
        brow = tk.Frame(right, bg=BG)
        brow.pack(anchor="e", pady=(4, 0))
        if blocked:                       # 지금은 못 사는 이유 (다른 부스터가 켜져 있음 등)
            tk.Label(brow, text=blocked, bg=BG, fg=SUB, font=fnt(9)).pack(side="left")
        elif self.gems >= price:
            tk.Button(brow, text="구매", command=cmd, bg=HOT, fg=ON_HOT,
                      activebackground=HOT_HOVER, activeforeground=ON_HOT, relief="flat",
                      font=fnt(10, "bold"), padx=12).pack(side="left")
        else:
            tk.Label(brow, text="보석 부족", bg=BG, fg=SUB, font=fnt(9)).pack(side="left")

    def slot_price(self):
        return self.game.slot_price()

    def walk_slot_price(self):
        return self.game.walk_slot_price()

    def buy_walk_slot(self):
        if not self.game.buy_walk_slot():
            return
        self._dex_msg = ""
        self.refresh_farm()
        self.refresh_gacha(True)
        self.save_now()

    def build_gacha_features(self, pos=0.0):
        """기능 탭: 줄이 많으면 마우스 휠로 위아래로 넘길 수 있게 스크롤 영역 안에 만듭니다."""
        canvas = tk.Canvas(self.gacha_list, width=GACHA_W, height=GACHA_H, bg=BG,
                           highlightthickness=0, yscrollincrement=30)
        canvas.pack(fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        canvas.create_window((0, 0), window=inner, anchor="nw", width=GACHA_W)
        inner.bind("<Configure>", lambda e: canvas.configure(
            scrollregion=(0, 0, e.width, max(e.height, 1))))
        self._feat_canvas = canvas
        self._feat_parent = inner
        try:
            self.fill_gacha_features()
        finally:
            self._feat_parent = None
        if pos:                              # 구매 뒤 다시 만들어도 보던 위치 유지
            try:
                canvas.update_idletasks()
                canvas.configure(scrollregion=(0, 0, GACHA_W, inner.winfo_reqheight()))
                canvas.yview_moveto(pos)
            except tk.TclError:
                pass

    def fill_gacha_features(self):
        cur = self.lboost["mult"] if self.lboost_active() else 0
        for lb in LEVEL_BOOSTS:
            mins, sec = divmod(lb["secs"], 60)
            span = f"{mins}분" + (f" {sec}초" if sec else "")
            if cur == lb["mult"]:
                note, blocked = f"사용 중 (사면 {span} 추가)", ""
            elif cur:
                note, blocked = "", "다른 부스터 사용 중"
            else:
                note, blocked = "", ""
            self.gacha_row(lb["name"], f"{span} 동안 레벨이 {lb['mult']}배로 올라요",
                           lb["gems"], lambda m=lb["mult"]: self.buy_level_boost(m), note, blocked)
        n = self.farm["animal_slots"]
        price = self.slot_price()
        self.gacha_row("화면 안 동물 칸 늘리기",
                       f"화면 안에 나올 동물 칸이 늘어요 ({n}칸 → {n + 1}칸, 최대 {SLOT_MAX}칸)"
                       if price is not None else f"최대({SLOT_MAX}칸)까지 늘렸어요",
                       price, self.buy_slot, "" if price is not None else "최대")
        wn = self.farm["walk_slots"]
        wprice = self.walk_slot_price()
        self.gacha_row("작업표시줄 동물 칸 늘리기",
                       f"작업표시줄 위를 걸어 다닐 동물 칸이 늘어요 ({wn}칸 → {wn + 1}칸, 최대 {WALK_SLOT_MAX}칸)"
                       if wprice is not None else f"최대({WALK_SLOT_MAX}칸)까지 늘렸어요",
                       wprice, self.buy_walk_slot, "" if wprice is not None else "최대")

    def buy_level_boost(self, mult):
        res = self.game.buy_level_boost(mult)
        self.handle_expired()
        if res == "blocked":                # 다른 배수가 켜져 있으면 못 삼
            self.refresh_gacha(True)
            return
        if res != "ok":
            return
        self.update_boost_ui()
        self.refresh_farm()
        self.refresh_gacha(True)
        self.save_now()

    def buy_slot(self):
        if not self.game.buy_slot():
            return
        self.refresh_farm()
        self.refresh_gacha(True)
        self.save_now()

    # ----- 뽑기 탭 -----
    def animal_image(self, aid, zoom):
        """동물 그림(서 있는 첫 장)을 zoom배로. 없으면 None."""
        key = ("animal", aid, zoom)
        if key in self.imgs:
            return self.imgs[key]
        img = None
        try:
            sh = self.animal_sheet(aid)
            if sh and sh["frames"].get("idle"):             # 시트가 있으면 멈춤 행의 첫 장
                img = sh["frames"]["idle"][0]
                if zoom > 1:
                    img = img.zoom(zoom)
                self.imgs[key] = img
                return img
            path = resource_path(os.path.join(ANIMAL_DIR, aid, f"{aid}_idle_32px.gif"))
            if os.path.exists(path):
                img = tk.PhotoImage(master=self.root, file=path, format="gif -index 0")
                if zoom > 1:
                    img = img.zoom(zoom)
        except Exception:
            img = None
        self.imgs[key] = img
        return img

    def animal_name(self, aid):
        a = ANIMAL_BY_ID.get(aid)
        return a["name"] if a else aid

    def build_gacha_pull(self):
        res = self.gacha_result
        ban = tk.Frame(self.gacha_list, bg=PANEL, width=384, height=204,
                       highlightthickness=1, highlightbackground=LINE)
        ban.pack(pady=(10, 0))
        ban.pack_propagate(False)
        if res is None:
            img = self.get_image("gacha_banner_384x204", 384)
            if img:
                lab = tk.Label(ban, image=img, bd=0, bg=PANEL)
                lab.image = img
                lab.pack(fill="both", expand=True)
            else:
                tk.Label(ban, text="뽑기", bg=PANEL, fg=TEXT, font=fnt(20, "bold")).pack(expand=True)
        elif res["kind"] == "animal":
            inner = tk.Frame(ban, bg=PANEL)
            inner.pack(expand=True)
            pic = self.animal_image(res["id"], 4)
            if pic:
                lab = tk.Label(inner, image=pic, bg=PANEL, bd=0)
                lab.image = pic
                lab.pack()
            tk.Label(inner, text=f"{self.animal_name(res['id'])}를 뽑았어요!", bg=PANEL, fg=TEXT,
                     font=fnt(13, "bold")).pack(pady=(6, 0))
            tk.Label(inner, text="새로운 동물이에요!" if res["count"] == 1
                     else f"이미 있는 동물이에요 (지금 {res['count']}마리)",
                     bg=PANEL, fg=HOT if res["count"] == 1 else SUB, font=fnt(10)).pack()
        else:
            inner = tk.Frame(ban, bg=PANEL)
            inner.pack(expand=True)
            pic = self.get_image("coin_16px", 64)
            if pic:
                lab = tk.Label(inner, image=pic, bg=PANEL, bd=0)
                lab.image = pic
                lab.pack()
            tk.Label(inner, text=f"코인 {res['amount']:,}을 받았어요!", bg=PANEL, fg=GOLD,
                     font=fnt(13, "bold")).pack(pady=(6, 0))
        brow = tk.Frame(self.gacha_list, bg=BG)
        brow.pack(fill="x", padx=14, pady=(8, 0))
        can = self.gems >= GACHA_COST
        # 왼쪽: 모은 동물 수 / 확률
        info = tk.Frame(brow, bg=BG)
        info.pack(side="left", anchor="n")
        got = sum(1 for a in ANIMALS if self.farm["animals"].get(a["id"], 0) > 0)
        pa = ANIMAL_CHANCE * 100
        tk.Label(info, text=f"모은 동물 {got}/{len(ANIMALS)}마리", bg=BG, fg=TEXT,
                 font=fnt(10, "bold")).pack(anchor="w")
        tk.Label(info, text=f"동물 {pa:g}% · 코인 {100 - pa:g}%", bg=BG, fg=SUB,
                 font=fnt(9)).pack(anchor="w", pady=(2, 0))
        # 오른쪽: 버튼 + 그 아래 소모 재화
        right = tk.Frame(brow, bg=BG)
        right.pack(side="right")
        normal = self.get_image("gacha_button_normal_60x24", 120)
        pressed = self.get_image("gacha_button_pressed_60x24", 120)
        if normal:
            btn = tk.Label(right, image=normal, bd=0, bg=BG, highlightthickness=0)
            btn.image = normal
            btn.pack(anchor="e")
            if can:
                btn.config(cursor="hand2")
                btn.bind("<ButtonPress-1>", lambda e: btn.config(image=pressed or normal))
                btn.bind("<ButtonRelease-1>", lambda e: self.gacha_release(btn, normal, e))
            elif pressed:
                btn.config(image=pressed)       # 보석이 모자라면 눌린 모양으로 두고 누를 수 없게
                btn.image = pressed
        else:
            tk.Button(right, text="뽑기", command=self.do_pull if can else None,
                      state="normal" if can else "disabled", bg=HOT, fg=ON_HOT,
                      activebackground=HOT_HOVER, activeforeground=ON_HOT, relief="flat",
                      font=fnt(11, "bold"), padx=18, pady=4).pack(anchor="e")
        crow = tk.Frame(right, bg=BG)
        crow.pack(anchor="e", pady=(4, 0))
        cost_box, _ = self.money_label(crow, "gem", BG, HOT, fnt(10),
                                       text=self.money_str("gem", str(GACHA_COST)))
        cost_box.pack(side="left")
        tk.Label(crow, text="1회" if can else "1회 · 보석 부족", bg=BG, fg=SUB,
                 font=fnt(9)).pack(side="left", padx=(6, 0))

    def gacha_release(self, btn, normal, e):
        """버튼 위에서 마우스를 뗐을 때만 뽑습니다 (밖에서 떼면 취소)."""
        try:
            inside = 0 <= e.x < btn.winfo_width() and 0 <= e.y < btn.winfo_height()
        except Exception:
            inside = True
        try:
            btn.config(image=normal)
        except Exception:
            pass
        if inside:
            self.do_pull()

    def do_pull(self):
        res = self.game.do_pull()
        if res is None:
            return
        self.gacha_result = res
        self._unsaved = True
        self.refresh_farm()
        self.refresh_gacha(True)
        self.save_now()

    # ----- 내 동물 탭 (도감) -----
    def dup_count(self):
        return self.game.dup_count()

    def build_gacha_dex(self, pos=0.0):
        f = self.farm
        mode = self.dex_mode
        animals = f["animals"]
        if mode == 0:
            slots, on = f["animal_slots"], f["animal_on"]
        else:
            slots, on = f["walk_slots"], f["walk_on"]
        top = tk.Frame(self.gacha_list, bg=BG)
        top.pack(fill="x", padx=14, pady=(8, 4))
        for i, (nm, cnt_on, cnt_all) in enumerate((("화면 안", len(f["animal_on"]), f["animal_slots"]),
                                                   ("작업표시줄", len(f["walk_on"]), f["walk_slots"]))):
            tb = tk.Label(top, text=f"{nm} {cnt_on}/{cnt_all}", font=fnt(9, "bold" if i == mode else "normal"),
                          padx=8, pady=3, cursor="hand2",
                          bg=HOT if i == mode else PANEL, fg=ON_HOT if i == mode else SUB)
            tb.bind("<Button-1>", lambda e, i=i: self.select_dex_mode(i))
            tb.pack(side="left", padx=(0, 4))
        dup = self.dup_count()
        if dup:
            tk.Button(top, text=f"중복 일괄 교환 (+{dup * DUP_GEMS})", command=self.exchange_dups,
                      bg=HOT, fg=ON_HOT, activebackground=HOT_HOVER, activeforeground=ON_HOT,
                      relief="flat", font=fnt(9, "bold"), padx=8).pack(side="right")
        else:
            tk.Label(top, text="중복 없음", bg=BG, fg=SUB, font=fnt(9)).pack(side="right")
        hint = ("칸을 눌러 화면 안에 나올 동물을 고르세요" if mode == 0
                else "칸을 눌러 작업표시줄 위를 걸을 동물을 고르세요")
        tk.Label(self.gacha_list, text=self._dex_msg or hint,
                 bg=BG, fg=GOLD if self._dex_msg else SUB, font=fnt(9), anchor="w").pack(
            fill="x", padx=14)
        canvas = tk.Canvas(self.gacha_list, width=GACHA_W, height=GACHA_H - 64, bg=BG,
                           highlightthickness=0, yscrollincrement=30)
        canvas.pack(fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        canvas.create_window((0, 0), window=inner, anchor="nw", width=GACHA_W)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        holder = tk.Frame(inner, bg=BG)
        holder.pack(pady=(4, 8))
        cols = 4
        for i, a in enumerate(ANIMALS):
            aid = a["id"]
            n = animals.get(aid, 0)
            is_on = aid in on
            cell = tk.Frame(holder, bg=BG)
            cell.grid(row=i // cols, column=i % cols, padx=7, pady=5)
            box = tk.Frame(cell, bg=PANEL, width=DEX_BOX, height=DEX_BOX, highlightthickness=2,
                           highlightbackground=HOT if is_on else LINE)
            box.pack()
            box.pack_propagate(False)
            widgets = [box]
            if n:
                pic = self.animal_image(aid, 2)
                if pic:
                    lab = tk.Label(box, image=pic, bg=PANEL, bd=0)
                    lab.image = pic
                else:
                    lab = tk.Label(box, text=a["name"], bg=PANEL, fg=TEXT, font=fnt(9))
                lab.pack(expand=True)
                widgets.append(lab)
            else:
                lab = tk.Label(box, text="?", bg=PANEL, fg=SUB, font=fnt(18, "bold"))
                lab.pack(expand=True)
            if n >= 2:
                cnt = tk.Label(box, text=f"x{n}", bg=PANEL, fg=GOLD, font=fnt(9, "bold"))
                cnt.place(relx=1.0, rely=1.0, anchor="se", x=-3, y=-2)
                widgets.append(cnt)
            if is_on:
                chk = tk.Label(box, text="✔", bg=PANEL, fg=HOT, font=fnt(10, "bold"))
                chk.place(x=3, y=0)
                widgets.append(chk)
            tk.Label(cell, text=a["name"] if n else "???", bg=BG, fg=TEXT if n else SUB,
                     font=fnt(9)).pack(pady=(2, 0))
            if n:
                for w in widgets:
                    w.bind("<Button-1>", lambda e, aid=aid: self.toggle_animal(aid))
                    w.config(cursor="hand2")
        self._dex_canvas = canvas
        if pos:
            # 스크롤 범위를 직접 정하고 바로 이동 (예약해 두면 범위가 정해지기 전에 실행돼 맨 위로 튈 수 있음)
            try:
                canvas.update_idletasks()
                canvas.configure(scrollregion=(0, 0, GACHA_W, inner.winfo_reqheight()))
                canvas.yview_moveto(pos)
            except tk.TclError:
                pass
            canvas.after(60, lambda: canvas.yview_moveto(pos))   # 혹시 모를 늦은 배치 대비

    # ----- 화면 아래를 걸어 다니는 동물 (기본 화면에서만, 키보드 속도에 따라) -----
    def animal_sheet(self, aid):
        """동물 스프라이트 시트를 상태별 프레임(원본 크기)으로 자릅니다. 시트가 없거나 읽기 실패면 None → GIF 사용."""
        if aid in self.asheets:
            return self.asheets[aid]
        res = None
        try:
            for path in (resource_path(os.path.join(ANIMAL_DIR, aid, f"{aid}_sheet.png")),
                         resource_path(os.path.join(ANIMAL_DIR, f"{aid}_sheet.png"))):
                if os.path.exists(path):
                    res = self.cut_sheet(aid, path)
                    break
        except Exception:
            res = None
        self.asheets[aid] = res
        return res

    def cut_sheet(self, aid, path):
        sheet = tk.PhotoImage(master=self.root, file=path)
        sw, sh = sheet.width(), sheet.height()
        fs = sh // len(SHEET_ROWS)                  # 프레임 한 변 = 시트 높이 / 3
        if fs < 1 or sw < fs:
            return None
        cols = sw // fs
        info = ANIMAL_BY_ID.get(aid, {})
        want = info.get("frames", {})
        frames = {}
        for r, state in enumerate(SHEET_ROWS):
            n = int(want.get(state, 0)) or cols
            n = min(n, cols)
            row = []
            for c in range(n):
                x0, y0 = c * fs, r * fs
                if not want.get(state) and self.cell_empty(sheet, x0, y0, fs):
                    break                           # 프레임 수를 안 적었으면 첫 빈 칸에서 끝
                im = tk.PhotoImage(master=self.root, width=fs, height=fs)
                im.tk.call(im, "copy", sheet, "-from", x0, y0, x0 + fs, y0 + fs, "-to", 0, 0)
                row.append(im)
            frames[state] = row
        if not frames.get("idle") and not frames.get("walk"):
            return None
        fps = dict(SHEET_FPS)
        fps.update({k: float(v) for k, v in info.get("fps", {}).items()})
        return {"frames": frames, "fps": fps, "sheet": sheet}    # sheet를 들고 있어야 그림이 사라지지 않음

    @staticmethod
    def cell_empty(sheet, x0, y0, fs):
        """칸의 모든 점이 투명하면 True (불투명한 점을 하나라도 찾으면 바로 끝)."""
        for y in range(y0, y0 + fs):
            for x in range(x0, x0 + fs):
                if not sheet.transparency_get(x, y):
                    return False
        return True

    def animal_period(self, aid, state):
        """시트 동물의 프레임 간격(초). GIF 동물이면 None (기본 간격 사용)."""
        sh = self.asheets.get(aid)
        return (1.0 / max(sh["fps"].get(state, 8), 0.5)) if sh else None

    def animal_frames(self, aid, state, flip):
        """동물 동작(idle/walk/rest) 프레임 목록(확대·반전 적용). 시트가 있으면 시트, 없으면 GIF. 없으면 []."""
        key = (aid, state, flip)
        if key in self.aframes:
            return self.aframes[key]
        frames = []
        try:
            sh = self.animal_sheet(aid)
            if sh:
                for im in sh["frames"].get(state, []):
                    if ANIMAL_ZOOM > 1:
                        im = im.zoom(ANIMAL_ZOOM)
                    frames.append(self.flip_image(im) if flip else im)
            else:
                path = resource_path(os.path.join(ANIMAL_DIR, aid, f"{aid}_{state}_32px.gif"))
                if os.path.exists(path):
                    for i in range(60):
                        try:
                            im = tk.PhotoImage(master=self.root, file=path, format=f"gif -index {i}")
                        except tk.TclError:
                            break
                        if ANIMAL_ZOOM > 1:
                            im = im.zoom(ANIMAL_ZOOM)
                        frames.append(self.flip_image(im) if flip else im)
        except Exception:
            frames = []
        self.aframes[key] = frames
        return frames

    def flip_image(self, im):
        w, h = im.width(), im.height()
        fl = tk.PhotoImage(master=self.root, width=w, height=h)
        for x in range(w):
            fl.tk.call(fl, "copy", im, "-from", x, 0, x + 1, h, "-to", w - 1 - x, 0)
        return fl

    def sync_animals(self, refit=True):
        """기본 화면에는 동물 칸을 항상 두고(동물이 없어도 빈 칸), 켜 둔 동물만 걷게 합니다. 미니 버전엔 칸 없음."""
        if self.mini or self.main is None:
            if self.acv is not None:
                self.acv.destroy()
                self.acv = None
                self.sprites = {}
            return
        want = []                       # 끄면 칸(높이)은 그대로 두고 동물만 걷지 않게 함 (창 크기 변동 없음)
        if self.strip_var.get():
            want = [aid for aid in self.farm["animal_on"]
                    if self.animal_frames(aid, "walk", False) or self.animal_frames(aid, "idle", False)]
        if self.acv is None:
            h = 32 * ANIMAL_ZOOM + 6
            self.acv = tk.Canvas(self.main, height=h, bg=BG, highlightthickness=0)
            self.acv.pack(fill="x", padx=12, pady=(0, 6), after=self.hbar)
            self.bind_drag(self.acv)
            self.acv.bind("<Button-3>", self.show_menu)
            self.sprites = {}
            if refit:
                self.fit_height()
        for aid in list(self.sprites):
            if aid not in want:
                self.acv.delete(self.sprites.pop(aid)["item"])
        for aid in want:
            if aid in self.sprites:
                continue
            self.sprites[aid] = self.new_sprite(self.acv)
        self.ensure_tick()

    def new_sprite(self, cv):
        return {
            "x": None,           # 칸 너비가 정해진 뒤 첫 갱신 때 무작위로 정함
            "shown": None,
            "dir": random.choice((-1, 1)), "speed": 0.0,
            "mult": random.uniform(0.8, 1.2), "state": "idle", "fi": 0, "ft": 0.0,
            "turn": random.uniform(8, 20),
            "item": cv.create_image(0, 0, anchor="sw", state="hidden"),
        }

    def ensure_tick(self):
        """걷는 동물이 하나라도 있으면 이동 타이머를 켭니다."""
        if self._atime_job is None and ((self.acv is not None and self.sprites)
                                        or (self.wcv is not None and self.wsprites)):
            self._atime = time.time()
            self.animal_tick()

    def animal_tick(self):
        """50ms마다 동물 위치·동작을 갱신 (걷는 동물이 없어지면 멈춤).
        화면 안 동물은 최소화 중엔 쉬고, 작업표시줄 동물은 계속 움직입니다."""
        inwin = self.acv is not None and bool(self.sprites)
        onbar = self.wcv is not None and bool(self.wsprites)
        if not inwin and not onbar:
            self._atime_job = None
            return
        now = time.time()
        dt = min(0.2, max(0.0, now - self._atime))
        self._atime = now
        try:
            if inwin and self.root.state() != "iconic":
                self.animal_step(self.acv, self.sprites, now, dt)
            if onbar:
                self._wtick += 1
                if self._wtick % 20 == 0:                  # 1초마다: 작업표시줄 위치·모니터 확인
                    self.check_walker_window()
                if self._wtick % 6 == 0:                   # 0.3초마다: 전체 화면 프로그램이 앞인지 확인
                    self.check_walker_fullscreen()
                if not self._whidden:
                    self.animal_step(self.wcv, self.wsprites, now, dt)
        except tk.TclError:
            self._atime_job = None
            return
        self._atime_job = self.root.after(50, self.animal_tick)

    # ----- 작업표시줄 위 동물 (투명한 창을 따로 띄움) -----
    def walkers_enabled(self):
        return bool(self.walk_mini_var.get() if self.mini else self.walk_normal_var.get())

    def list_monitors(self):
        """연결된 모니터 목록 [{dev, mon(전체 영역), work(작업표시줄 뺀 영역), primary}], 주 모니터가 맨 앞. 실패하면 []."""
        try:
            from ctypes import wintypes

            class MONITORINFOEXW(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                            ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD),
                            ("szDevice", ctypes.c_wchar * 32)]
            found = []
            proto = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.POINTER(wintypes.RECT), ctypes.c_void_p)

            def cb(hmon, hdc, rect, lparam):
                mi = MONITORINFOEXW()
                mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
                if ctypes.windll.user32.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(mi)):
                    m, w = mi.rcMonitor, mi.rcWork
                    found.append({"dev": mi.szDevice,
                                  "mon": (m.left, m.top, m.right, m.bottom),
                                  "work": (w.left, w.top, w.right, w.bottom),
                                  "primary": bool(mi.dwFlags & 1)})
                return 1
            ctypes.windll.user32.EnumDisplayMonitors(None, None, proto(cb), 0)
            found.sort(key=lambda d: (not d["primary"], d["mon"][0], d["mon"][1]))
            return found
        except Exception:
            return []

    def current_monitor(self):
        """작업표시줄 동물을 보여 줄 모니터. 고른 모니터가 지금 없으면 주 모니터. 목록을 못 얻으면 None."""
        mons = self.list_monitors()
        if not mons:
            return None
        want = self.settings.get("walk_monitor", "")
        for m in mons:
            if want and m["dev"] == want:
                return m
        return mons[0]

    def fill_monitor_menu(self):
        mons = self.list_monitors()
        menu = self.mon_menu
        menu.delete(0, "end")
        cur = self.current_monitor()
        self.walk_mon_var.set(cur["dev"] if cur else "")
        if not mons:
            menu.add_command(label="모니터 정보를 읽지 못했어요", state="disabled")
            return
        for i, m in enumerate(mons):
            l, t, r, b = m["mon"]
            label = f"모니터 {i + 1}{' (주)' if m['primary'] else ''}  {r - l}×{b - t}"
            if len(mons) == 1:
                menu.add_command(label=label + "  (하나뿐이에요)", state="disabled")
            else:
                menu.add_radiobutton(label=label, value=m["dev"], variable=self.walk_mon_var,
                                     command=self.change_walk_monitor)

    def change_walk_monitor(self):
        """고른 모니터로 작업표시줄 동물을 옮깁니다 (동물은 새 모니터 폭에서 다시 무작위 위치로)."""
        dev = self.walk_mon_var.get()
        mons = self.list_monitors()
        primary = next((m["dev"] for m in mons if m["primary"]), "")
        self.settings["walk_monitor"] = "" if dev == primary else dev      # 주 모니터는 '기본'으로 저장
        if self.wwin is not None:
            self.check_walker_window()
            for sp in self.wsprites.values():
                sp["x"] = None
                sp["shown"] = None
        self.save_now()

    def work_area(self):
        """(왼쪽, 위, 오른쪽, 아래): 고른 모니터에서 작업표시줄을 뺀 영역. 못 구하면 주 모니터 값으로 짐작."""
        m = self.current_monitor()
        if m is not None:
            return m["work"]
        try:
            class RECT(ctypes.Structure):
                _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
            rc = RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0):
                return rc.l, rc.t, rc.r, rc.b
        except Exception:
            pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight() - 48

    def walker_window_geo(self):
        l, t, r, b = self.work_area()
        h = 32 * ANIMAL_ZOOM + WALK_PAD
        return (l, b - h, max(100, r - l), h)

    def sync_walkers(self):
        """작업표시줄 동물을 현재 설정·선택에 맞춥니다 (켜져 있고 고른 동물이 있을 때만 창을 만듦)."""
        want = []
        if self.walkers_enabled():
            want = [aid for aid in self.farm["walk_on"]
                    if self.animal_frames(aid, "walk", False) or self.animal_frames(aid, "idle", False)]
        if not want:
            self.destroy_walker_window()
            return
        if self.wwin is None and not self.make_walker_window():
            return
        for aid in list(self.wsprites):
            if aid not in want:
                self.wcv.delete(self.wsprites.pop(aid)["item"])
        for aid in want:
            if aid not in self.wsprites:
                self.wsprites[aid] = self.new_sprite(self.wcv)
        self.ensure_tick()

    def make_walker_window(self):
        try:
            win = tk.Toplevel(self.root)
            win.overrideredirect(True)
            win.configure(bg=WALK_KEY)
            win.attributes("-topmost", True)
            win.attributes("-transparentcolor", WALK_KEY)
            x, y, w, h = self.walker_window_geo()
            win.geometry(f"{w}x{h}+{x}+{y}")
            cv = tk.Canvas(win, bg=WALK_KEY, highlightthickness=0, bd=0)
            cv.pack(fill="both", expand=True)
            win.update_idletasks()
            self.make_click_through(win)
        except Exception:
            try:
                win.destroy()
            except Exception:
                pass
            return False
        self.wwin, self.wcv, self.wsprites = win, cv, {}
        self._wgeo = (x, y, w, h)
        self._whidden = False
        return True

    def make_click_through(self, win):
        """동물 창이 마우스 클릭을 가로채지 않게(클릭이 뒤의 창·작업표시줄로 통과) 하고 포커스도 받지 않게 함."""
        try:
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_LAYERED = 0x20, 0x80, 0x08000000, 0x80000
            hwnd = self.user32.GetParent(win.winfo_id()) or win.winfo_id()
            get = getattr(self.user32, "GetWindowLongPtrW", None) or self.user32.GetWindowLongW
            setl = getattr(self.user32, "SetWindowLongPtrW", None) or self.user32.SetWindowLongW
            get.restype = ctypes.c_ssize_t
            get.argtypes = [ctypes.c_void_p, ctypes.c_int]
            setl.restype = ctypes.c_ssize_t
            setl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
            style = get(hwnd, GWL_EXSTYLE)
            setl(hwnd, GWL_EXSTYLE,
                 style | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED)
        except Exception:
            pass

    def destroy_walker_window(self):
        if self.wwin is not None:
            try:
                self.wwin.destroy()
            except Exception:
                pass
        self.wwin = self.wcv = None
        self.wsprites = {}
        self._wgeo = None
        self._wmon = None
        self._whidden = False

    def fullscreen_app_active(self):
        """지금 맨 앞에 전체 화면 프로그램(게임·영상 등)이 있으면 True. 바탕화면·작업표시줄은 제외."""
        try:
            class RECT(ctypes.Structure):
                _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
            u = ctypes.windll.user32
            hw = u.GetForegroundWindow()
            if not hw:
                return False
            buf = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(hw, buf, 64)
            if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                return False
            rc = RECT()
            u.GetWindowRect(hw, ctypes.byref(rc))
            m = self._wmon or self.current_monitor()    # 동물이 있는 모니터를 덮는 창이면 전체 화면으로 봄
            ml, mt, mr, mb = m["mon"] if m else (0, 0, self.root.winfo_screenwidth(),
                                               self.root.winfo_screenheight())
            return rc.l <= ml and rc.t <= mt and rc.r >= mr and rc.b >= mb
        except Exception:
            return False

    def check_walker_fullscreen(self):
        """0.3초마다: 전체 화면 프로그램이 앞이면 동물 창을 숨기고, 아니면 다시 보입니다."""
        if self.wwin is None:
            return
        try:
            full = self.fullscreen_app_active()
            if full and not self._whidden:
                self.wwin.withdraw()
                self._whidden = True
            elif not full and self._whidden:
                self.wwin.deiconify()
                self._whidden = False
        except tk.TclError:
            pass

    def check_walker_window(self):
        """1초마다: 작업표시줄 위치·크기나 고른 모니터가 바뀌었으면 동물 창을 다시 맞추고, 맨 위로 올립니다."""
        if self.wwin is None:
            return
        try:
            self._wmon = self.current_monitor()
            self.check_walker_fullscreen()
            geo = self.walker_window_geo()
            if geo != self._wgeo:
                x, y, w, h = geo
                self.wwin.geometry(f"{w}x{h}+{x}+{y}")
                self._wgeo = geo
            if not self._whidden:
                self.wwin.attributes("-topmost", True)      # 다른 창이 위로 올라왔어도 다시 맨 위로
        except tk.TclError:
            pass

    def animal_step(self, cv, sprites, now, dt):
        W = cv.winfo_width()
        if W < 100:                      # 아직 화면에 배치되기 전
            return
        H = cv.winfo_height() if cv is not self.acv else int(cv.cget("height"))
        size = 32 * ANIMAL_ZOOM
        for sp in sprites.values():     # 시작 위치: 칸 전체에서 무작위 (서로 너무 붙지 않게)
            if sp["x"] is None:
                placed = [o["x"] for o in sprites.values() if o["x"] is not None]
                x = random.uniform(0, max(1, W - size))
                for _ in range(20):
                    if all(abs(x - p) >= size * 0.9 for p in placed):
                        break
                    x = random.uniform(0, max(1, W - size))
                sp["x"] = x
        idle_for = now - self.last_press
        cps = self.cur_cps
        base = 0.0
        if cps > 0:
            base = min(ANIMAL_SPEED_MAX, ANIMAL_SPEED_MIN + cps * ANIMAL_SPEED_PER_CPS)
        for aid, sp in sprites.items():
            target = base * sp["mult"]
            if target > sp["speed"]:
                sp["speed"] = min(target, sp["speed"] + ANIMAL_ACCEL * dt)
            else:
                sp["speed"] = max(target, sp["speed"] - ANIMAL_DECEL * dt)   # 서서히 줄어듦
            if sp["speed"] > 3:
                state = "walk"
            else:
                sp["speed"] = 0.0
                state = "rest" if idle_for >= ANIMAL_REST_SEC else "idle"
            if state != sp["state"]:
                sp["state"] = state
                sp["fi"] = 0
                sp["ft"] = 0.0
            if state == "walk":
                sp["x"] += sp["dir"] * sp["speed"] * dt
                sp["turn"] -= dt
                if sp["x"] <= 0:
                    sp["x"], sp["dir"] = 0, 1
                elif sp["x"] >= W - size:
                    sp["x"], sp["dir"] = max(0, W - size), -1
                elif sp["turn"] <= 0:
                    sp["dir"] = -sp["dir"]
                if sp["turn"] <= 0:
                    sp["turn"] = random.uniform(8, 20)
            face_flip = (sp["dir"] > 0) != ANIMAL_FACE_RIGHT
            frames = (self.animal_frames(aid, state, face_flip)
                      or self.animal_frames(aid, "idle", face_flip))
            if not frames:
                continue
            period = self.animal_period(aid, state) or {"walk": 0.13, "idle": 0.32, "rest": 0.44}[state]
            if state == "walk":
                period *= max(0.5, min(2.5, 60.0 / max(sp["speed"], 1.0)))   # 빠를수록 발도 빨리
            sp["ft"] += dt
            while sp["ft"] >= period:
                sp["ft"] -= period
                sp["fi"] += 1
            img = frames[sp["fi"] % len(frames)]
            shown = (id(img), int(sp["x"]))
            if shown != sp["shown"]:             # 그림이나 위치가 바뀐 때만 다시 그림
                if sp["shown"] is None:
                    cv.itemconfigure(sp["item"], state="normal")
                if sp["shown"] is None or sp["shown"][0] != shown[0]:
                    cv.itemconfigure(sp["item"], image=img)
                cv.coords(sp["item"], shown[1], H - 2)
                sp["shown"] = shown

    def select_dex_mode(self, mode):
        if mode == self.dex_mode:
            return
        self.dex_mode = mode
        self._dex_msg = ""
        self.refresh_gacha(True)

    def toggle_animal(self, aid):
        walk = self.dex_mode == 1
        on = self.farm["walk_on" if walk else "animal_on"]
        if aid in on:
            on.remove(aid)
            self._dex_msg = ""
        elif len(on) >= self.farm["walk_slots" if walk else "animal_slots"]:
            self._dex_msg = ("작업표시줄 칸이 가득 찼어요 (기능 탭에서 칸을 늘릴 수 있어요)" if walk
                             else "칸이 가득 찼어요 (기능 탭에서 칸을 늘릴 수 있어요)")
        else:
            on.append(aid)
            self._dex_msg = ""
        self._unsaved = True
        if walk:
            self.sync_walkers()
        else:
            self.sync_animals()
        self.refresh_gacha(True)
        self.save_now()

    def exchange_dups(self):
        dup = self.dup_count()
        if not dup:
            return
        try:
            ok = messagebox.askyesno(
                "중복 교환", f"중복 {dup}마리를 보석 {dup * DUP_GEMS}개로 바꿀까요?\n"
                "(동물은 종류마다 한 마리씩 남아요)", parent=self.gacha)
        except Exception:
            ok = True
        if not ok:
            return
        self.game.exchange_dups()
        self._dex_msg = f"보석 {dup * DUP_GEMS}개를 받았어요"
        self.refresh_farm()
        self.refresh_gacha(True)
        self.save_now()

    def restyle_gacha(self):
        if self.gacha_alive():
            self.gacha.configure(bg=BG)
            self.build_gacha_body()

    def close_gacha(self):
        if self.gacha is not None:
            try:
                self.gacha.destroy()
            except Exception:
                pass
        self.gacha = None
        self.gacha_body = None
        self.gacha_result = None
        self._dex_canvas = None
        self._feat_canvas = None
        self.num_tip_hide()

    def get_image(self, fname, size):
        """images 폴더의 PNG를 size 크기로 불러옵니다. 없거나 읽을 수 없으면 None."""
        key = (fname, size)
        if key in self.imgs:
            return self.imgs[key]
        img = None
        try:
            path = resource_path(os.path.join(IMG_DIR, fname + ".png"))
            if os.path.exists(path):
                img = tk.PhotoImage(master=self.root, file=path)
                w = img.width()
                if w and w != size:        # 정수 배로 키우거나 줄여서 도트가 흐려지지 않게 함
                    g = math.gcd(size, w)
                    img = img.zoom(size // g).subsample(w // g)
        except Exception:
            img = None
        self.imgs[key] = img
        return img

    def crop_image(self, crop_name, stage, size):
        base = CROP_IMG.get(crop_name)
        if base is None:
            return None
        return self.get_image(STAGE_IMG[stage].format(c=base), size)

    def name_click(self, e, crop_name):
        if abs(e.x_root - self._press[0]) <= 4 and abs(e.y_root - self._press[1]) <= 4:   # 거의 안 움직였으면 클릭
            self.open_crop_info(crop_name)

    def crop_state(self, name):
        return self.game.crop_state(name)

    def harvest_coins(self, st):
        return self.game.harvest_coins(st)

    def build_cards(self):
        """작물 카드를 (다시) 만듭니다. 작물이 추가되거나 초기화될 때만 호출됩니다."""
        self.num_tip_hide()
        if self.mini:
            self.build_mini_cells()
            return
        for w in self.strip_inner.winfo_children():
            w.destroy()
        self.card_ui = []
        for st in self.farm["crops"]:
            card = tk.Frame(self.strip_inner, bg=PANEL, width=CARD_W, height=CARD_H,
                            highlightthickness=1, highlightbackground=LINE)
            card.pack(side="left", padx=4, pady=4)
            card.pack_propagate(False)
            imgbox = tk.Frame(card, bg=PANEL, width=CARD_IMG, height=CARD_IMG)
            imgbox.pack(pady=(8, 0))
            imgbox.pack_propagate(False)
            pic = tk.Label(imgbox, bg=PANEL)
            pic.pack(expand=True)
            name = tk.Label(card, bg=PANEL, fg=TEXT, font=fnt(12, "bold"))
            name.pack(pady=(2, 0))
            info = tk.Label(card, bg=PANEL, fg=GOLD, font=fnt(9))
            info.pack()
            stage = tk.Label(card, bg=PANEL, fg=SUB, font=fnt(9))
            stage.pack(pady=(4, 0))
            slot = tk.Frame(card, bg=PANEL, height=30)
            slot.pack(fill="x", padx=12, pady=(6, 10))
            slot.pack_propagate(False)
            bar = ttk.Progressbar(slot, style="Farm.Horizontal.TProgressbar", maximum=100)
            btn = tk.Button(slot, text="수확", command=lambda n=st["id"]: self.harvest(n), bg=HOT,
                            fg=ON_HOT, activebackground=HOT_HOVER, activeforeground=ON_HOT,
                            relief="flat", font=fnt(10, "bold"))
            for w in (card, imgbox, pic, name, info, stage, slot, bar):    # 버튼 말고는 전부 드래그로 창 이동
                self.bind_drag(w)
                w.bind("<Button-3>", self.show_menu)
            tip_get = (lambda n=st["id"]: self.full_text(
                self.harvest_coins(self.crop_state(n)), " 코인") if self.crop_state(n) else "")
            self.attach_num_tip(info, tip_get)
            self.attach_num_tip(btn, tip_get)
            # 이름을 (드래그 없이) 클릭하면 그 작물의 레벨 표
            name.config(cursor="hand2")
            name.bind("<ButtonRelease-1>", lambda e, n=st["id"]: self.name_click(e, n))
            self.card_ui.append({"name": name, "info": info, "stage": stage, "bar": bar,
                                 "btn": btn, "mode": None, "pic": pic, "img_key": None,
                                 "last": {}})

    def _cfg(self, ui, key, widget, **kw):
        """값이 바뀐 경우에만 위젯을 고칩니다."""
        sig = tuple(kw.items())
        if ui["last"].get(key) != sig:
            ui["last"][key] = sig
            widget.config(**kw)

    def refresh_cards(self):
        if self.mini:
            self.refresh_mini()
            return
        for ui, st in zip(self.card_ui, self.farm["crops"]):
            crop = CROP_BY_NAME[st["id"]]
            stage = st["stage"]
            top = len(crop["levels"])
            coins = self.harvest_coins(st)
            self._cfg(ui, "name", ui["name"], text=crop["name"])
            if ui["img_key"] != (st["id"], stage):          # 단계가 바뀔 때만 그림을 바꿈
                photo = self.crop_image(st["id"], stage, CARD_IMG)
                ui["pic"].config(image=photo if photo else "")
                ui["pic"].image = photo
                ui["img_key"] = (st["id"], stage)
            self._cfg(ui, "info", ui["info"],
                      text=f"작물 Lv. {st['level']}{' (최고)' if st['level'] >= top else ''}"
                           f" · 수확 {fmt(coins)}코인")
            if stage >= 3:
                self._cfg(ui, "stage", ui["stage"], text=STAGE_NAMES[3])
                if ui["mode"] != "ripe":
                    ui["bar"].pack_forget()
                    ui["btn"].pack(fill="both", expand=True)
                    ui["mode"] = "ripe"
                self._cfg(ui, "btn", ui["btn"], text=f"수확 +{fmt(coins)}")
            else:
                pct = int(st["progress"] * 100 / crop["steps"][stage])
                self._cfg(ui, "stage", ui["stage"], text=f"{STAGE_NAMES[stage]} · {pct}%")
                if ui["mode"] != "grow":
                    ui["btn"].pack_forget()
                    ui["bar"].pack(fill="x", pady=10)
                    ui["mode"] = "grow"
                self._cfg(ui, "bar", ui["bar"], value=pct)

    def refresh_farm(self):
        self.update_top()
        self.refresh_cards()
        if self._ntip is not None:
            self.refresh_ntip()

    def _setv(self, key, var, value):
        """글자가 바뀐 경우에만 화면의 글자 변수를 고칩니다."""
        if self._vc.get(key) != value:
            self._vc[key] = value
            var.set(value)

    def draw_bar(self, ratio):
        w = int(LV_BAR_W * max(0.0, min(1.0, ratio)))
        if w == self._bar_w:           # 길이가 같으면 다시 그리지 않음
            return
        self._bar_w = w
        if self.lvl_bar is None:       # 미니에는 진행 바가 없음
            return
        self.lvl_bar.delete("all")
        if w > 0:
            self.lvl_bar.create_rectangle(0, 0, w, 6, fill=HOT, width=0)

    def update_top(self):
        lv = level_of(self.exp)
        self._setv("lvl", self.lvl_var, f"Lv. {lv}")
        info = next_level_info(self.exp)
        if info is None:
            sub, ratio = "최고 레벨", 1.0
        else:
            floor, nxt = info
            sub = f"다음 레벨까지 {nxt - self.exp:,}"
            ratio = (self.exp - floor) / (nxt - floor)
        self._setv("lvl_sub", self.lvl_sub_var, sub)
        self.draw_bar(ratio)
        coins = self.farm["coins"]
        self._setv("coin", self.coin_var, self.money_str("coin", fmt(coins)))
        self._setv("gem", self.gem_var, self.money_str("gem", fmt(self.gems)))
        if lv != self._level:           # 레벨이 바뀌면 레벨 표와 상점(레벨 필요 표시)을 갱신
            self._level = lv
            self.refresh_levels()
            self.request_shop_refresh()
        if coins != self._coins:        # 코인이 바뀌면 상점(코인 부족 표시)만 갱신
            self._coins = coins
            self.request_shop_refresh()
        if self.gems != self._gems:     # 보석이 바뀌면 뽑기 창(보석 부족 표시)을 갱신
            self._gems = self.gems
            self.refresh_gacha()

    def request_shop_refresh(self):
        """상점 창은 한꺼번에 모아서 (0.25초에 한 번 이하) 다시 그립니다."""
        if self._shop_job is not None or not self.shop_alive():
            return
        self._shop_job = self.root.after(250, self.run_shop_refresh)

    def run_shop_refresh(self):
        self._shop_job = None
        self.refresh_shop()

    # ----- 부스트 -----
    def boost_active(self):
        """진행 중인 부스트가 있으면 True (시간이 다 됐으면 여기서 끝냅니다)."""
        act = self.game.boost_active()
        self.handle_expired()
        return act

    def boost_mult(self):
        mult = self.game.boost_mult()
        self.handle_expired()
        return mult

    def lboost_active(self):
        """레벨 부스터가 켜져 있으면 True (시간이 다 됐으면 여기서 끝냅니다)."""
        act = self.game.lboost_active()
        self.handle_expired()
        return act

    def lvl_mult(self):
        mult = self.game.lvl_mult()
        self.handle_expired()
        return mult

    def start_level_boost(self, lb):
        """레벨 부스터를 켭니다. 이미 켜져 있으면 남은 시간에 그 부스터의 시간을 더합니다."""
        self.game.start_level_boost(lb)
        self.handle_expired()
        self.update_boost_ui()

    def boost_info(self, kind):
        """(배수, 끝나는 시각) 또는 None. kind: 'crop'(작물) / 'level'(레벨)"""
        info = self.game.boost_info(kind)
        self.handle_expired()
        return info

    def boost_text(self, kind="crop"):
        """'작물 x2 · 28:41' / '레벨 x2 · 04:10' (부스트 중이 아니면 빈 글자)"""
        info = self.boost_info(kind)
        if info is None:
            return ""
        left = max(0, int(math.ceil(info[1] - time.time())))
        return f"{BOOST_NAMES[kind]} x{info[0]} · {left // 60:02d}:{left % 60:02d}"

    def exp_tip_text(self, always):
        """레벨 반영 타자 수 말풍선 글자. 미니의 큰 숫자 위에서는 큰 숫자 전체도 같이 보여 줍니다."""
        lines = []
        if not always:
            full = self.full_text(self.total, "회")
            if full:
                lines.append(full)
        elif fmt(self.exp) == f"{self.exp:,}" and fmt(self.exp - self.total) == f"{self.exp - self.total:,}":
            return ""                    # 이미 전부 다 보이면 말풍선 없음
        lines.append(f"레벨 반영 {self.exp:,}")
        if self.exp > self.total:
            lines.append(f"(+부스터 {self.exp - self.total:,})")
        return "\n".join(lines)

    def boost_tip_text(self, kind):
        """미니에서 부스트 그림 위에 올렸을 때 말풍선 글자 (부스트 중이 아니면 빈 글자)"""
        if self.boost_info(kind) is None:
            return ""
        if kind == "crop":
            return self.boost_text("crop")
        lines = [f"레벨 반영 {self.exp:,}"]
        if self.exp > self.total:
            lines.append(f"(+부스터 {self.exp - self.total:,})")
        lines.append(self.boost_text("level"))
        return "\n".join(lines)

    def income_per_1000(self):
        return self.game.income_per_1000()

    def boost_price(self, bid):
        return self.game.boost_price(bid)

    def start_boost(self, bid):
        self.game.start_boost(bid)
        self.update_boost_ui()
        self.request_shop_refresh()

    def end_boost(self):
        self.game.end_boost()
        self.update_boost_ui()
        self.request_shop_refresh()

    def gif_frames(self, kind):
        """부스트 GIF 프레임 목록 (파일이 없으면 빈 목록). 한 번만 읽습니다."""
        fname = FIRE_GIF if kind == "crop" else MOUSE_GIF
        if fname not in self._gifs:
            frames = []
            try:
                path = resource_path(os.path.join(IMG_DIR, fname))
                if os.path.exists(path):
                    for i in range(200):
                        try:
                            frames.append(tk.PhotoImage(master=self.root, file=path,
                                                        format=f"gif -index {i}"))
                        except tk.TclError:
                            break
            except Exception:
                frames = []
            self._gifs[fname] = frames
        return self._gifs[fname]

    def make_gif_label(self, parent, kind):
        """부스트 GIF 라벨을 만들어 돌려줍니다 (파일이 없으면 None). 움직임은 animate_gifs가 담당."""
        frames = self.gif_frames(kind)
        if not frames:
            return None
        lab = tk.Label(parent, image=frames[0], bg=BG, bd=0, highlightthickness=0)
        self._gif_labels[kind].append(lab)
        return lab

    def animate_gifs(self):
        self._gif_job = None
        if not any(self.boost_info(k) is not None for k in BOOST_KINDS):
            return
        self._gif_idx += 1
        for kind in BOOST_KINDS:
            frames = self.gif_frames(kind)
            if not frames:
                continue
            for lab in self._gif_labels[kind]:
                try:
                    lab.config(image=frames[self._gif_idx % len(frames)])
                except Exception:
                    pass
        self._gif_job = self.root.after(FIRE_MS, self.animate_gifs)

    def update_boost_ui(self):
        """부스트 표시를 현재 상태에 맞춥니다 (남은 시간 글자, 보이기/숨기기, GIF 움직임)."""
        changed = False
        for kind in BOOST_KINDS:
            w = self.bw.get(kind)
            if w is None:
                continue
            info = self.boost_info(kind)
            on = info is not None
            try:
                self._setv("boost_" + kind, w["var"], self.boost_text(kind) if on else "")
                if self.mini:
                    box = w["box"]
                    if w.get("text"):
                        box.config(text=f"x{info[0]}" if on else "")
                    half = self.clock_lbl.winfo_reqwidth() // 2 + 6
                    if kind == "crop":
                        pos = {"relx": 0.5, "x": half, "y": MINI_CLOCK_TOP, "anchor": "nw"}
                    else:
                        pos = {"relx": 0.5, "x": -half, "y": MINI_CLOCK_TOP, "anchor": "ne"}
                    if on and not w["on"]:
                        box.place(**pos)
                        box.lift()
                    elif on:
                        box.place_configure(x=pos["x"])
                    elif w["on"]:
                        box.place_forget()
                        self.num_tip_hide()
                elif on != w["on"]:
                    changed = True
                w["on"] = on
            except Exception:
                pass
        if changed and not self.mini and self.boost_row is not None:
            try:                              # 켜진 것만 자기 줄에 보이게 함 (줄 자리는 그대로)
                for kind in BOOST_KINDS:
                    box = self.bw[kind]["box"]
                    box.pack_forget()
                    if self.bw[kind]["on"]:
                        box.pack(side="right")
            except Exception:
                pass
        if self._gif_job is None and any(w["on"] for w in self.bw.values()) \
                and (self.gif_frames("crop") or self.gif_frames("level")):
            self._gif_job = self.root.after(FIRE_MS, self.animate_gifs)
        if self._ntip is not None:
            self.refresh_ntip()

    # ----- 성장 / 수확 -----
    def grow(self, presses):
        """키를 누른 횟수만큼 가진 모든 작물을 키웁니다 (부스트 중이면 성장만 배로)."""
        harvested = self.game.grow(presses)
        self.handle_expired()
        if harvested:
            self._unsaved = True

    def harvest(self, name, refresh=True):
        if self.game.harvest(name) is None:
            return
        self._unsaved = True
        if refresh:
            self.refresh_farm()

    # ============================================================
    #  상점 (새 창)
    # ============================================================
    def price_for(self, act, arg=None):
        price = self.game.price_for(act, arg)
        self.handle_expired()
        return price

    def buy(self, act, arg=None):
        ok = self.game.buy(act, arg)
        self.handle_expired()
        if not ok:
            return
        if act == "crop":
            self.build_cards()
        elif act == "skin":
            self.set_skin(arg)                   # 사면 바로 적용 (미리보기도 끝남)
        elif act == "font":
            self.set_font(arg)
        elif act == "boost":
            self.update_boost_ui()
            self.request_shop_refresh()
        self.refresh_farm()
        self.refresh_shop()
        self.refresh_cropwin()
        self.save_now()

    def apply_look(self):
        """색이 바뀐 뒤 모든 창을 새 색으로 다시 만듭니다."""
        self.restyle_shop()
        self.restyle_gacha()
        self.restyle_levels()
        self.restyle_notice()
        self.restyle_cropwin()
        self.rebuild_ui()

    def set_skin(self, skin_id):
        """산 스킨을 적용합니다. 화면 전체를 새 색으로 다시 만듭니다."""
        changed = self.game.select_skin(skin_id)
        if changed is None:
            return
        was_preview = self.pv_skin is not None
        self.pv_skin = None
        if not changed and not was_preview:
            return
        apply_skin_globals(skin_id)
        self.apply_look()
        self.save_now()

    def set_font(self, font_id):
        """산 글꼴을 적용합니다. 화면 전체를 새 글꼴로 다시 만듭니다."""
        changed = self.game.select_font(font_id)
        if changed is None:
            return
        was_preview = self.pv_font is not None
        self.pv_font = None
        if not changed and not was_preview:
            return
        apply_font_globals(font_id)
        self.apply_look()
        self.save_now()

    def preview(self, act, arg):
        """안 산 스킨/글꼴을 잠깐 입혀 봅니다. 저장하지 않고, 상점을 닫으면 원래대로 돌아와요."""
        if act == "skin" and arg in SKIN_BY_ID and arg not in self.farm["skins"]:
            self.pv_skin = arg
            apply_skin_globals(arg)
            self.apply_look()
        elif act == "font" and arg in FONT_BY_ID and FONT_BY_ID[arg]["ok"] \
                and arg not in self.farm["fonts"]:
            self.pv_font = arg
            apply_font_globals(arg)
            self.apply_look()

    def end_preview(self):
        if self.pv_skin is None and self.pv_font is None:
            return
        self.pv_skin = None
        self.pv_font = None
        apply_skin_globals(self.farm["skin"])
        apply_font_globals(self.farm["font"])
        self.apply_look()
        self.refresh_shop()

    def shop_alive(self):
        if self.shop is None:
            return False
        try:
            if self.shop.winfo_exists():
                return True
        except Exception:
            pass
        self.shop = None
        self.shop_body = None
        return False

    def open_shop(self):
        if self.shop_alive():
            self.shop.lift()
            self.refresh_shop()
            return
        win = tk.Toplevel(self.root)
        win.title("상점")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.protocol("WM_DELETE_WINDOW", self.close_shop)
        try:
            win.geometry(f"+{self.root.winfo_x() + 60}+{self.root.winfo_y() + 60}")
        except Exception:
            pass
        self.shop = win
        win.bind("<MouseWheel>", lambda e: self.shop_canvas.yview_scroll(
            -1 if e.delta > 0 else 1, "units"))
        self.build_shop_body()

    def build_shop_body(self):
        """상점 창의 내용을 (현재 스킨 색으로) 만듭니다."""
        if self.shop_body is not None:
            try:
                self.shop_body.destroy()
            except Exception:
                pass
        body = tk.Frame(self.shop, bg=BG)
        body.pack(fill="both", expand=True)
        self.shop_body = body
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 8))
        tk.Label(head, text="상점", bg=BG, fg=TEXT, font=fnt(14, "bold")).pack(side="left")
        self.shop_coin_var = tk.StringVar()
        shop_coin_box, shop_coin_parts = self.money_label(head, "coin", BG, GOLD, fnt(11, "bold"),
                                                          self.shop_coin_var)
        shop_coin_box.pack(side="right")
        for w in shop_coin_parts:
            self.attach_num_tip(w, lambda: self.full_text(self.farm["coins"], " 코인"))
        # 탭
        tabs = tk.Frame(body, bg=BG)
        tabs.pack(fill="x", padx=10)
        self.shop_tab_btns = []
        for i, name in enumerate(SHOP_TABS):
            b = tk.Label(tabs, text=name, font=fnt(10), padx=10, pady=5, cursor="hand2")
            b.bind("<Button-1>", lambda e, i=i: self.select_shop_tab(i))
            b.pack(side="left", padx=(0, 2))
            self.shop_tab_btns.append(b)
        self.style_shop_tabs()
        # 미리보기 알림 줄 (미리보기 중일 때만 보임)
        self.shop_banner = tk.Frame(body, bg=HOT)
        self.shop_banner_var = tk.StringVar()
        tk.Label(self.shop_banner, textvariable=self.shop_banner_var, bg=HOT, fg=ON_HOT,
                 font=fnt(10, "bold")).pack(side="left", padx=10, pady=4)
        tk.Button(self.shop_banner, text="미리보기 끝내기", command=self.end_preview,
                  bg=PANEL, fg=TEXT, activebackground=LINE, activeforeground=TEXT,
                  relief="flat", font=fnt(9), padx=8).pack(side="right", padx=6, pady=3)
        # 목록: 세로 마우스 휠로 스크롤
        self.shop_canvas = tk.Canvas(body, width=SHOP_W, height=SHOP_MAX_H, bg=BG,
                                     highlightthickness=0, yscrollincrement=30)
        self.shop_canvas.pack(fill="both", expand=True)
        self.shop_list = tk.Frame(self.shop_canvas, bg=BG)
        self.shop_canvas.create_window((0, 0), window=self.shop_list, anchor="nw", width=SHOP_W)
        self.shop_list.bind("<Configure>", lambda e: self.shop_canvas.configure(
            scrollregion=(0, 0, e.width, max(e.height, SHOP_MAX_H))))
        self.refresh_shop()

    def style_shop_tabs(self):
        for i, b in enumerate(self.shop_tab_btns):
            if i == self.shop_tab:
                b.configure(bg=HOT, fg=ON_HOT, font=fnt(10, "bold"))
            else:
                b.configure(bg=PANEL, fg=SUB, font=fnt(10))

    def select_shop_tab(self, i):
        if i == self.shop_tab:
            return
        self.shop_tab = i
        self.style_shop_tabs()
        try:
            self.shop_canvas.yview_moveto(0)
        except Exception:
            pass
        self.refresh_shop()

    def restyle_shop(self):
        """스킨이 바뀌면 열려 있는 상점 창도 새 색으로 바꿉니다."""
        if self.shop_alive():
            self.shop.configure(bg=BG)
            self.build_shop_body()

    def close_shop(self):
        if self.shop is not None:
            try:
                self.shop.destroy()
            except Exception:
                pass
        self.shop = None
        self.shop_body = None
        self.num_tip_hide()
        self.end_preview()          # 상점을 닫으면 미리보기도 끝

    def shop_entries(self):
        """상점에 보여 줄 줄 목록. ('header', 제목) 또는 ('row', {...}).
        row 안: name, desc, act, arg, note(있으면 버튼 대신 표시), btn(가격 없이 누르는 버튼 이름), swatch(색 견본)"""
        lv = level_of(self.exp)
        out = []

        def row(name, desc, act, arg=None, note="", btn="", swatch=None, crop=None, sample=None):
            out.append(("row", {"name": name, "desc": desc, "act": act, "arg": arg,
                                "note": note, "btn": btn, "swatch": swatch, "crop": crop,
                                "sample": sample}))

        new_crops = [c for c in CROPS if self.crop_state(c["name"]) is None]
        if new_crops:
            out.append(("header", "신규 작물"))
            for c in new_crops:
                note = f"Lv. {c['unlock']}에 열려요" if lv < c["unlock"] else ""
                row(c["name"],
                    f"수확 {c['levels'][0][0]:,}코인 · 타자 {sum(c['steps']):,}번이면 다 자라요",
                    "crop", c["name"], note, crop=c["name"])
        out.append(("header", "작물 레벨업"))
        for st in self.farm["crops"]:
            levels = CROP_BY_NAME[st["id"]]["levels"]
            cur = levels[st["level"] - 1][0]
            if st["level"] >= len(levels):
                row(st["id"], f"작물 Lv. {st['level']} · 수확 {cur:,}코인", "level", st["id"], "최고 레벨",
                    crop=st["id"])
            else:
                nxt = levels[st["level"]][0]
                row(st["id"],
                    f"작물 Lv. {st['level']} → Lv. {st['level'] + 1} · 수확 {cur:,} → {nxt:,}코인",
                    "level", st["id"], crop=st["id"])
        out.append(("header", "기능"))
        row("자동 수확", "다 자란 작물을 알아서 수확해요 (모든 작물)", "auto", None,
            "구매 완료" if self.farm["auto"] else "")
        for b in BOOSTS:
            note = ""
            if self.boost_active():
                note = "사용 중" if self.boost["id"] == b["id"] else "다른 부스트 사용 중"
            row(b["name"],
                f"{b['secs'] // 60}분 동안 작물이 {b['mult']}배 빨리 자라요",
                "boost", b["id"], note)
        out.append(("header", "스킨"))
        out.append(("sub", "색"))
        for s in SKINS:
            c = s["colors"]
            swatch = [c["BG"], c["PANEL"], c["HOT"], c["TEXT"]]
            if s["id"] not in self.farm["skins"]:
                row(s["name"], "화면 전체 색이 바뀌어요", "skin", s["id"], swatch=swatch)
            elif s["id"] == self.farm["skin"]:
                row(s["name"], "지금 쓰고 있어요", "equip", s["id"], "사용 중", swatch=swatch)
            else:
                row(s["name"], "산 스킨이에요", "equip", s["id"], btn="적용", swatch=swatch)
        out.append(("sub", "글꼴"))
        for f in FONTS:
            if not f["ok"]:
                row(f["name"], "글꼴 파일(fonts 폴더)을 찾지 못했어요", "font_missing", f["id"],
                    "사용 불가", sample=f["id"])
            elif f["id"] not in self.farm["fonts"]:
                row(f["name"], "화면 전체 글꼴이 바뀌어요", "font", f["id"], sample=f["id"])
            elif f["id"] == self.farm["font"]:
                row(f["name"], "지금 쓰고 있어요", "equip_font", f["id"], "사용 중", sample=f["id"])
            else:
                row(f["name"], "산 글꼴이에요", "equip_font", f["id"], btn="적용", sample=f["id"])
        return out

    def shop_sig(self):
        """상점 줄의 '모양'을 나타내는 값. 같으면 줄을 다시 만들 필요가 없습니다 (코인 부족 숫자는 제외)."""
        coins = self.farm["coins"]
        rows, cur, want = [], None, SHOP_TABS[self.shop_tab]
        for entry in self.shop_entries():
            if entry[0] == "header":
                cur = entry[1]
                continue
            if cur != want:
                continue
            if entry[0] == "sub":
                rows.append(entry[1])
                continue
            r = entry[1]
            price = self.price_for(r["act"], r["arg"])
            rows.append((r["name"], r["desc"], r["note"], r["btn"], r["act"], r["arg"], price,
                         None if price is None else coins >= price))
        return (id(self.shop_list), self.shop_tab, self.pv_skin, self.pv_font, BG, HOT, CUR_FONT,
                tuple(rows))

    def refresh_shop(self):
        if not self.shop_alive():
            self._shop_sig = None
            return
        coins = self.farm["coins"]
        self.shop_coin_var.set(self.money_str("coin", fmt(coins)))
        sig = self.shop_sig()
        if sig == self._shop_sig:            # 줄 구성이 같으면 '코인 부족' 숫자만 고침
            for var, price in self._shop_lack:
                var.set(self.money_str("coin", fmt(max(0, price - coins)), " 부족"))
            return
        self._shop_sig = sig
        self._shop_lack = []
        self.num_tip_hide()          # 줄을 새로 만들기 전에 말풍선 닫기
        for w in self.shop_list.winfo_children():
            w.destroy()
        names = []                  # 미리보기 알림 줄
        if self.pv_skin:
            names.append(SKIN_BY_ID[self.pv_skin]["name"])
        if self.pv_font:
            names.append(FONT_BY_ID[self.pv_font]["name"])
        if names:
            self.shop_banner_var.set("미리보기 중: " + " · ".join(names))
            self.shop_banner.pack(fill="x", before=self.shop_canvas)
        else:
            self.shop_banner.pack_forget()
        cur, shown, want = None, 0, SHOP_TABS[self.shop_tab]
        for entry in self.shop_entries():
            if entry[0] == "header":
                cur = entry[1]
                continue
            if cur != want:
                continue
            if entry[0] == "sub":              # 탭 안의 작은 제목 (스킨 탭의 색/글꼴)
                tk.Label(self.shop_list, text=entry[1], bg=BG, fg=HOT, font=fnt(10, "bold"),
                         anchor="w").pack(fill="x", padx=14, pady=(12, 2))
                continue
            shown += 1
            r = entry[1]
            price = self.price_for(r["act"], r["arg"])
            tk.Frame(self.shop_list, bg=LINE, height=1).pack(fill="x")
            row = tk.Frame(self.shop_list, bg=BG)
            row.pack(fill="x", padx=14, pady=10)
            if r["crop"]:          # 수확 단계 그림 (없으면 빈 자리)
                pic = self.crop_image(r["crop"], 3, SHOP_IMG)
                if pic:
                    lab = tk.Label(row, image=pic, bg=BG)
                    lab.image = pic
                    lab.pack(side="left", padx=(0, 10))
                else:
                    tk.Frame(row, bg=BG, width=SHOP_IMG, height=SHOP_IMG).pack(side="left", padx=(0, 10))
            left = tk.Frame(row, bg=BG)
            left.pack(side="left", fill="x", expand=True)
            if r["swatch"]:        # 스킨 색 견본
                sw = tk.Frame(left, bg=BG)
                sw.pack(anchor="w", pady=(0, 4))
                for color in r["swatch"]:
                    tk.Frame(sw, bg=color, width=20, height=12, highlightthickness=1,
                             highlightbackground=LINE).pack(side="left", padx=(0, 2))
            if r["sample"]:        # 글꼴 견본: 그 글꼴로 쓴 이름
                tk.Label(left, text=r["name"], bg=BG, fg=TEXT,
                         font=font_tuple(r["sample"], 12, "bold"), anchor="w").pack(fill="x")
            else:
                tk.Label(left, text=r["name"], bg=BG, fg=TEXT, font=fnt(11, "bold"),
                         anchor="w").pack(fill="x")
            tk.Label(left, text=r["desc"], bg=BG, fg=SUB, font=fnt(9), anchor="w",
                     justify="left").pack(fill="x")
            right = tk.Frame(row, bg=BG)
            right.pack(side="right", padx=(12, 0))
            if r["note"]:
                tk.Label(right, text=r["note"], bg=BG, fg=SUB, font=fnt(10)).pack(anchor="e")
            elif r["btn"]:
                tk.Button(right, text=r["btn"], command=lambda g=r["arg"], a=r["act"]: (self.set_font(g) if a == "equip_font"
                                                              else self.set_skin(g)),
                          bg=HOT, fg=ON_HOT, activebackground=HOT_HOVER, activeforeground=ON_HOT,
                          relief="flat", font=fnt(10, "bold"), padx=12).pack(anchor="e")
            elif price is not None:
                price_box, price_parts = self.money_label(
                    right, "coin", BG, GOLD, fnt(10), text=self.money_str("coin", fmt(price)))
                price_box.pack(anchor="e")
                for w in price_parts:
                    self.attach_num_tip(w, lambda p=price: self.full_text(p, " 코인"))
                brow = tk.Frame(right, bg=BG)
                brow.pack(anchor="e", pady=(4, 0))
                if r["act"] in ("skin", "font"):        # 미리보기 (스킨·글꼴)
                    if (self.pv_skin if r["act"] == "skin" else self.pv_font) == r["arg"]:
                        tk.Label(brow, text="미리보기 중", bg=BG, fg=HOT,
                                 font=fnt(9, "bold")).pack(side="left", padx=(0, 6))
                    else:
                        tk.Button(brow, text="미리보기",
                                  command=lambda a=r["act"], g=r["arg"]: self.preview(a, g),
                                  bg=PANEL, fg=TEXT, activebackground=LINE,
                                  activeforeground=TEXT, relief="flat", font=fnt(9),
                                  padx=8).pack(side="left", padx=(0, 6))
                if coins >= price:
                    tk.Button(brow, text="구매",
                              command=lambda a=r["act"], g=r["arg"]: self.buy(a, g),
                              bg=HOT, fg=ON_HOT, activebackground=HOT_HOVER,
                              activeforeground=ON_HOT, relief="flat", font=fnt(10, "bold"),
                              padx=12).pack(side="left")
                else:
                    lack_var = tk.StringVar(value=self.money_str("coin", fmt(price - coins), " 부족"))
                    self._shop_lack.append((lack_var, price))
                    lack_box, lack_parts = self.money_label(
                        brow, "coin", BG, SUB, fnt(9), textvariable=lack_var)
                    lack_box.pack(side="left")
                    for w in lack_parts:
                        self.attach_num_tip(
                            w, lambda p=price: self.full_text(max(0, p - self.farm["coins"]), " 코인"))
        if shown == 0:
            tk.Label(self.shop_list, text="지금은 보여 줄 항목이 없어요", bg=BG, fg=SUB,
                     font=fnt(10)).pack(pady=40)

    # ============================================================
    #  레벨 표 (새 창): 전체 레벨 수와 레벨별 필요 타자 수
    # ============================================================
    def levels_alive(self):
        if self.lvwin is None:
            return False
        try:
            if self.lvwin.winfo_exists():
                return True
        except Exception:
            pass
        self.lvwin = None
        self.lvbody = None
        return False

    def open_levels(self):
        if self.levels_alive():
            self.lvwin.lift()
            self.refresh_levels()
            return
        win = tk.Toplevel(self.root)
        win.title("레벨 표")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.protocol("WM_DELETE_WINDOW", self.close_levels)
        try:
            win.geometry(f"+{self.root.winfo_x() + 80}+{self.root.winfo_y() + 80}")
        except Exception:
            pass
        self.lvwin = win
        win.bind("<MouseWheel>", lambda e: self.lv_canvas.yview_scroll(
            -1 if e.delta > 0 else 1, "units"))
        self.build_levels_body()

    def build_levels_body(self):
        if self.lvbody is not None:
            try:
                self.lvbody.destroy()
            except Exception:
                pass
        body = tk.Frame(self.lvwin, bg=BG)
        body.pack(fill="both", expand=True)
        self.lvbody = body
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 2))
        tk.Label(head, text="레벨 표", bg=BG, fg=TEXT, font=fnt(14, "bold")).pack(side="left")
        self.lv_head_var = tk.StringVar()
        tk.Label(body, textvariable=self.lv_head_var, bg=BG, fg=SUB, font=fnt(9),
                 anchor="w").pack(fill="x", padx=14, pady=(0, 8))
        cols = tk.Frame(body, bg=BG)
        cols.pack(fill="x", padx=14)
        for text, w, anchor in (("레벨", 9, "w"), ("필요 총 타자 수", 16, "e"),
                                ("다음 레벨까지", 14, "e"), ("열리는 것", 12, "w")):
            tk.Label(cols, text=text, bg=BG, fg=SUB, font=fnt(9), width=w,
                     anchor=anchor).pack(side="left")
        self.lv_canvas = tk.Canvas(body, width=LV_WIN_W, height=LV_WIN_H, bg=BG,
                                   highlightthickness=0, yscrollincrement=30)
        self.lv_canvas.pack(fill="both", expand=True, pady=(4, 8))
        self.lv_list = tk.Frame(self.lv_canvas, bg=BG)
        self.lv_canvas.create_window((0, 0), window=self.lv_list, anchor="nw", width=LV_WIN_W)
        self.lv_list.bind("<Configure>", lambda e: self.lv_canvas.configure(
            scrollregion=(0, 0, e.width, e.height)))
        self.refresh_levels()

    def levels_head_text(self):
        return (f"총 {len(LEVELS)}레벨까지 있어요 · 지금 Lv. {level_of(self.exp)} · "
                f"레벨 반영 {self.exp:,}")

    def refresh_levels(self):
        if not self.levels_alive():
            return
        cur = level_of(self.exp)
        self.lv_head_var.set(self.levels_head_text())
        for w in self.lv_list.winfo_children():
            w.destroy()
        for i, need in enumerate(LEVELS):
            lv = i + 1
            is_cur = lv == cur
            bg = PANEL if is_cur else BG
            fg = TEXT if lv <= cur else SUB
            row = tk.Frame(self.lv_list, bg=bg)
            row.pack(fill="x", padx=14)
            gap = f"+{LEVELS[i] - LEVELS[i - 1]:,}" if i > 0 else "-"
            unlock = [c["name"] for c in CROPS if c["unlock"] == lv and lv > 1]
            mark = " ◀" if is_cur else (" ✓" if lv < cur else "")
            tk.Label(row, text=f"Lv. {lv}{mark}", bg=bg, fg=HOT if is_cur else fg, width=9,
                     anchor="w", font=fnt(10, "bold" if is_cur else "normal")).pack(side="left", pady=3)
            tk.Label(row, text=f"{need:,}", bg=bg, fg=fg, width=16, anchor="e",
                     font=fnt(10)).pack(side="left")
            tk.Label(row, text=gap, bg=bg, fg=SUB, width=14, anchor="e",
                     font=fnt(10)).pack(side="left")
            cell = tk.Frame(row, bg=bg)
            cell.pack(side="left", padx=(6, 0))
            for n in unlock:        # 해금되는 작물: 수확 그림 + 이름
                pic = self.crop_image(n, 3, TABLE_IMG)
                if pic:
                    lab = tk.Label(cell, image=pic, bg=bg)
                    lab.image = pic
                    lab.pack(side="left", padx=(0, 4))
                tk.Label(cell, text=n, bg=bg, fg=GOLD, anchor="w",
                         font=fnt(9)).pack(side="left")
            if not unlock:
                tk.Label(cell, text="", bg=bg, width=12, font=fnt(9)).pack(side="left")

    def restyle_levels(self):
        if self.levels_alive():
            self.lvwin.configure(bg=BG)
            self.build_levels_body()

    def close_levels(self):
        if self.lvwin is not None:
            try:
                self.lvwin.destroy()
            except Exception:
                pass
        self.lvwin = None
        self.lvbody = None

    # ============================================================
    #  공지 (새 창): 같이 묶인 공지.txt 내용을 보여 줌
    # ============================================================
    def read_notice(self):
        try:
            with open(resource_path(NOTICE_NAME), "rb") as f:
                raw = f.read()
        except Exception:
            return "등록된 공지가 없어요."
        for enc in ("utf-8-sig", "cp949"):       # 메모장 저장 방식에 상관없이 한글이 안 깨지게
            try:
                text = raw.decode(enc).strip()
                break
            except UnicodeDecodeError:
                continue
        else:
            text = raw.decode("utf-8", errors="replace").strip()
        return text or "등록된 공지가 없어요."

    def notice_alive(self):
        if self.nwin is None:
            return False
        try:
            if self.nwin.winfo_exists():
                return True
        except Exception:
            pass
        self.nwin = None
        self.nbody = None
        return False

    def open_notice(self):
        if self.notice_alive():
            self.nwin.lift()
            self.build_notice_body()        # 파일을 다시 읽어 최신 내용을 보여 줌
            return
        win = tk.Toplevel(self.root)
        win.title("공지")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.protocol("WM_DELETE_WINDOW", self.close_notice)
        try:
            win.geometry(f"+{self.root.winfo_x() + 70}+{self.root.winfo_y() + 70}")
        except Exception:
            pass
        self.nwin = win
        self.build_notice_body()

    def build_notice_body(self):
        if self.nbody is not None:
            try:
                self.nbody.destroy()
            except Exception:
                pass
        body = tk.Frame(self.nwin, bg=BG)
        body.pack(fill="both", expand=True)
        self.nbody = body
        tk.Label(body, text="공지", bg=BG, fg=TEXT, font=fnt(14, "bold"),
                 anchor="w").pack(fill="x", padx=14, pady=(12, 8))
        box = tk.Frame(body, bg=BG)
        box.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        sb = tk.Scrollbar(box)
        sb.pack(side="right", fill="y")
        txt = tk.Text(box, width=NOTICE_W, height=NOTICE_H, wrap="word", bg=PANEL, fg=TEXT,
                      relief="flat", font=fnt(10), padx=10, pady=8, spacing3=3,
                      highlightthickness=1, highlightbackground=LINE,
                      yscrollcommand=sb.set)
        txt.pack(side="left", fill="both", expand=True)
        sb.configure(command=txt.yview)
        txt.insert("1.0", self.read_notice())
        txt.configure(state="disabled")             # 읽기 전용

    def restyle_notice(self):
        if self.notice_alive():
            self.nwin.configure(bg=BG)
            self.build_notice_body()

    def close_notice(self):
        if self.nwin is not None:
            try:
                self.nwin.destroy()
            except Exception:
                pass
        self.nwin = None
        self.nbody = None

    # ============================================================
    #  작물 레벨 표 (새 창, 하나를 재사용): 작물 이름을 누르면 열림
    # ============================================================
    def cropwin_alive(self):
        if self.cwin is None:
            return False
        try:
            if self.cwin.winfo_exists():
                return True
        except Exception:
            pass
        self.cwin = None
        self.cbody = None
        return False

    def open_crop_info(self, name):
        if name not in CROP_BY_NAME:
            return
        self.crop_sel = name
        if self.cropwin_alive():
            self.cwin.lift()
            self.build_cropwin_body()
            return
        win = tk.Toplevel(self.root)
        win.configure(bg=BG)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.protocol("WM_DELETE_WINDOW", self.close_cropwin)
        try:
            win.geometry(f"+{self.root.winfo_x() + 100}+{self.root.winfo_y() + 100}")
        except Exception:
            pass
        self.cwin = win
        win.bind("<MouseWheel>", lambda e: self.c_canvas.yview_scroll(
            -1 if e.delta > 0 else 1, "units"))
        self.build_cropwin_body()

    def build_cropwin_body(self):
        """선택된 작물의 표를 (현재 스킨 색으로) 만듭니다. 다른 작물을 누르면 내용만 바뀝니다."""
        if self.cbody is not None:
            try:
                self.cbody.destroy()
            except Exception:
                pass
        crop = CROP_BY_NAME.get(self.crop_sel)
        if crop is None:
            self.close_cropwin()
            return
        self.cwin.title(f"{crop['name']} 레벨 표")
        body = tk.Frame(self.cwin, bg=BG)
        body.pack(fill="both", expand=True)
        self.cbody = body
        tk.Label(body, text=f"{crop['name']} 레벨 표", bg=BG, fg=TEXT, font=fnt(14, "bold"),
                 anchor="w").pack(fill="x", padx=14, pady=(12, 0))
        self.c_head_var = tk.StringVar()
        tk.Label(body, textvariable=self.c_head_var, bg=BG, fg=SUB, font=fnt(9),
                 anchor="w").pack(fill="x", padx=14, pady=(0, 8))

        # 성장 단계: 각 단계에 새로 필요한 타자 수
        grow = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        grow.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(grow, text="성장 단계 (단계마다 새로 필요한 타자 수)", bg=PANEL, fg=SUB,
                 font=fnt(9), anchor="w").pack(fill="x", padx=10, pady=(8, 4))
        steps = crop["steps"]
        photos = [self.crop_image(crop["name"], i, INFO_IMG) for i in range(4)]
        if any(photos):             # 단계별 그림 4장 (하나도 없으면 생략)
            strip = tk.Frame(grow, bg=PANEL)
            strip.pack(fill="x", padx=10, pady=(0, 6))
            for i, photo in enumerate(photos):
                cellf = tk.Frame(strip, bg=PANEL)
                cellf.pack(side="left", expand=True)
                holder = tk.Frame(cellf, bg=PANEL, width=INFO_IMG, height=INFO_IMG)
                holder.pack()
                holder.pack_propagate(False)
                if photo:
                    lab = tk.Label(holder, image=photo, bg=PANEL)
                    lab.image = photo
                    lab.pack(expand=True)
                tk.Label(cellf, text=STAGE_NAMES[i], bg=PANEL, fg=SUB,
                         font=fnt(8)).pack()
        for i, n in enumerate(steps):
            line = tk.Frame(grow, bg=PANEL)
            line.pack(fill="x", padx=10, pady=1)
            tk.Label(line, text=f"{STAGE_NAMES[i]} → {STAGE_NAMES[i + 1]}", bg=PANEL, fg=TEXT,
                     font=fnt(10), anchor="w").pack(side="left")
            tk.Label(line, text=f"{n:,}회", bg=PANEL, fg=TEXT, font=fnt(10),
                     anchor="e").pack(side="right")
        tot = tk.Frame(grow, bg=PANEL)
        tot.pack(fill="x", padx=10, pady=(4, 8))
        tk.Label(tot, text="합계 (씨앗 → 수확 가능)", bg=PANEL, fg=HOT, font=fnt(10, "bold"),
                 anchor="w").pack(side="left")
        tk.Label(tot, text=f"{sum(steps):,}회", bg=PANEL, fg=HOT, font=fnt(10, "bold"),
                 anchor="e").pack(side="right")

        cols = tk.Frame(body, bg=BG)
        cols.pack(fill="x", padx=14)
        for text, w, anchor in (("작물 레벨", 9, "w"), ("수확 코인", 14, "e"), ("올리는 비용", 16, "e")):
            tk.Label(cols, text=text, bg=BG, fg=SUB, font=fnt(9), width=w,
                     anchor=anchor).pack(side="left")
        self.c_canvas = tk.Canvas(body, width=CROP_WIN_W, height=CROP_WIN_MAX_H, bg=BG,
                                  highlightthickness=0, yscrollincrement=30)
        self.c_canvas.pack(fill="both", expand=True, pady=(4, 8))
        self.c_list = tk.Frame(self.c_canvas, bg=BG)
        self.c_canvas.create_window((0, 0), window=self.c_list, anchor="nw", width=CROP_WIN_W)
        self.c_list.bind("<Configure>", lambda e: self.c_canvas.configure(
            scrollregion=(0, 0, e.width, e.height)))
        self.refresh_cropwin()

    def refresh_cropwin(self):
        if not self.cropwin_alive():
            return
        crop = CROP_BY_NAME.get(self.crop_sel)
        st = self.crop_state(self.crop_sel)
        if crop is None or st is None:        # 초기화 등으로 작물이 없어졌으면 창을 닫음
            self.close_cropwin()
            return
        levels = crop["levels"]
        cur = st["level"]
        self.c_head_var.set(f"총 {len(levels)}레벨까지 있어요 · 지금 작물 Lv. {cur}")
        for w in self.c_list.winfo_children():
            w.destroy()
        for i, (coins, cost) in enumerate(levels):
            lv = i + 1
            is_cur = lv == cur
            bg = PANEL if is_cur else BG
            fg = TEXT if lv <= cur else SUB
            mark = " ◀" if is_cur else (" ✓" if lv < cur else "")
            row = tk.Frame(self.c_list, bg=bg)
            row.pack(fill="x", padx=14)
            tk.Label(row, text=f"Lv. {lv}{mark}", bg=bg, fg=HOT if is_cur else fg, width=9,
                     anchor="w", font=fnt(10, "bold" if is_cur else "normal")).pack(side="left", pady=3)
            tk.Label(row, text=f"{coins:,}", bg=bg, fg=GOLD, width=14, anchor="e",
                     font=fnt(10)).pack(side="left")
            tk.Label(row, text=f"{cost:,}" if i > 0 else "-", bg=bg, fg=fg, width=16, anchor="e",
                     font=fnt(10)).pack(side="left")
        try:        # 항목이 적으면 창을 목록 높이에 맞춰 줄임
            self.c_list.update_idletasks()
            h = min(CROP_WIN_MAX_H, self.c_list.winfo_reqheight())
            self.c_canvas.configure(height=max(40, h))
        except Exception:
            pass

    def restyle_cropwin(self):
        if self.cropwin_alive():
            self.cwin.configure(bg=BG)
            self.build_cropwin_body()

    def close_cropwin(self):
        if self.cwin is not None:
            try:
                self.cwin.destroy()
            except Exception:
                pass
        self.cwin = None
        self.cbody = None

    def update_total(self):
        txt = fmt(self.total)
        self._setv("total", self.total_var, txt)
        self._setv("exp", self.exp_var, f"레벨 반영 {fmt(self.exp)}")
        bonus = self.exp - self.total
        self._setv("bonus", self.bonus_var, f"(+부스터 {fmt(bonus)})" if bonus > 0 else "")
        if self.mini:
            self.fit_total_font(txt)

    def tick(self):
        cps = self.game.update_cps(time.time())
        self._setv("cps", self.cps_var, f"초당 {cps}회\n최고 {self.best}회")
        if self._min_state != "iconic":          # 최소화 중엔 화면 갱신 생략 (횟수 계산은 계속)
            self.update_clock()
            self.update_boost_ui()
        self.root.after(100, self.tick)

    # ----- 키 입력 감지 (다른 창을 보고 있어도 동작) -----
    def poll(self):
        get = self._get_key
        down = self.down
        presses = 0
        now = 0.0
        for vk in self.vks:
            if get(vk) & 0x8000:
                if not down[vk]:                # 새로 눌린 키
                    down[vk] = True
                    if not presses:
                        now = time.time()
                    presses += 1
            elif down[vk]:
                down[vk] = False
        for vk in (1, 2, 4):                     # 마우스 왼쪽/오른쪽/휠 클릭: 총 횟수엔 안 세고 보석만 확률로 얻음
            if get(vk) & 0x8000:
                if not down[vk]:
                    down[vk] = True
                    self.on_click()
            elif down[vk]:
                down[vk] = False
        if presses:                              # 화면은 ui_flush가 모아서 갱신
            self.game.press(presses, now)        # 총 횟수, 경험치(레벨 부스터 중이면 배로), 작물 성장
            self.handle_expired()
            self._dirty = True
            self._unsaved = True
        self.root.after(10, self.poll)

    def on_click(self):
        """마우스 클릭 1번: 1초에 CLICK_CAP번까지만 세고, 클릭마다 확률로 보석 1개를 얻습니다."""
        if self.game.click(time.time()):
            self._dirty = True
            self._unsaved = True

    def ui_flush(self):
        """키를 눌러 바뀐 화면을 초당 약 30번 이하로 모아서 갱신합니다."""
        if self._dirty and self._min_state != "iconic":      # 최소화 중엔 모아 뒀다가 돌아오면 갱신
            self._dirty = False
            self.update_total()
            self.refresh_farm()
            if self.levels_alive():
                self.lv_head_var.set(self.levels_head_text())
        self.root.after(33, self.ui_flush)

    # ----- 저장/초기화 -----
    def save_now(self):
        self.settings["topmost"] = bool(self.topmost_var.get())
        self.settings.pop("transparent", None)      # 배경 투명 기능은 없어졌으니 옛 설정은 파일에서 지움
        self.settings.pop("borderless", None)       # 예전 설정은 파일에서 지움
        self.settings["mini"] = self.mini
        self.settings["walk_normal"] = bool(self.walk_normal_var.get())
        self.settings["walk_mini"] = bool(self.walk_mini_var.get())
        self.settings["show_strip"] = bool(self.strip_var.get())
        try:
            geo = self.root.winfo_geometry()
            self._last_geo = geo
            if self.mini:                          # 미니는 위치만 따로 저장
                m = re.fullmatch(r"\d+x\d+([+-]-?\d+)([+-]-?\d+)", geo)
                if m and int(geo.split("x")[0]) >= 100:
                    self.settings["mini_pos"] = m[1] + m[2]
            elif int(geo.split("x")[0]) >= 200:    # 창이 아직 그려지기 전의 값은 저장하지 않음
                self.settings["geometry"] = geo
        except Exception:
            pass
        self._unsaved = False
        save(self.total, self.settings, self.farm)

    def autosave(self):
        try:
            geo = self.root.winfo_geometry()
        except Exception:
            geo = self._last_geo
        if self._unsaved or geo != self._last_geo:      # 바뀐 게 있을 때만 저장
            self.save_now()
        self.root.after(5000, self.autosave)

    def request_reset(self):
        """초기화 전에 확인 창을 띄웁니다."""
        if messagebox.askyesno(
                "기록 초기화",
                "정말 초기화할까요?\n레벨, 코인, 작물, 스킨이 모두 처음으로 돌아가며 되돌릴 수 없어요.",
                icon="warning", default="no", parent=self.root):
            self.do_reset()

    def do_reset(self):
        # 타자 수, 코인, 작물(레벨·구매·성장), 자동 수확, 산 스킨을 처음으로 (스킨은 기본 녹색).
        # 항상 위, 창 위치/크기 같은 창 설정(self.settings)은 그대로 둡니다.
        self.game.reset()                  # 총 횟수, 최고 기록, 농장, 부스터를 처음으로
        self.gacha_result = None
        self.pv_skin = None
        self.pv_font = None
        apply_skin_globals(self.farm["skin"])
        apply_font_globals(self.farm["font"])
        self.restyle_shop()
        self.restyle_gacha()
        self.restyle_levels()
        self.restyle_notice()
        self.restyle_cropwin()
        self.rebuild_ui()
        self.save_now()

    def close(self):
        self.save_now()
        self.root.destroy()


if __name__ == "__main__":
    if os.name != "nt":
        raise SystemExit("이 프로그램은 Windows에서만 실행됩니다.")
    try:        # 작업표시줄이 python.exe 가 아닌 이 프로그램 고유의 아이콘을 쓰게 함
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("쌀먹.App")
    except Exception:
        pass
    load_fonts()            # 창을 만들기 전에 글꼴을 등록해야 tkinter가 찾을 수 있어요
    root = tk.Tk()
    App(root)
    root.mainloop()