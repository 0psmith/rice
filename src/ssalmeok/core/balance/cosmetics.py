"""쌀먹 - 꾸미기 표: 스킨(색과 배경 그림), 효과, 글꼴, 테두리(내장 없음, 서버 콘텐츠만)."""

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
# 코인으로 사면 기본·미니 화면 모두에 적용되고, 마이페이지 효과 탭에서 효과마다 켜고 끕니다. fps = 초당 프레임 수.
# group = 같이 켤 수 없는 묶음 (같은 group은 하나만 켜짐. 저장된 선택과 이어지도록 이름은 "weather" 그대로 모든 효과가 씀),
# folder = 그림 폴더 이름 (effects\<folder>, 없으면 group)
# thumb_frame = 목록·도감 썸네일에 쓸 시트 프레임 번호 (선택, 1부터, 없으면 1. core/content.py)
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

# ---------- 기간제 (이슈 #159) ----------
# 스킨(색상·배경)과 효과는 RENT_DAYS 일 동안만 쓰는 기간제로도 삽니다 (글꼴은 영구만). 기간제 값은 항목마다 서버 콘텐츠의
# rent_price 로 바꿀 수 있고(core/content.py, 0 이면 기간제로 팔지 않음), 없으면 RENT_PRICE. 값이 0 인 항목(기본 스킨)은 기간제가 없습니다.
# 기간 중에 또 기간제로 사면 남은 기간에 RENT_DAYS 일을 더하고, 영구로 사면 영구 값 그대로이고 기간제 표시는 지웁니다.
RENT_KINDS = ("skin", "effect")
RENT_PRICE = 10000
RENT_DAYS = 7
RENT_SECS = RENT_DAYS * 24 * 3600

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

# 테두리 (이슈 #222): 마이페이지 내 농장 카드에 덮어 그리는 그림. 앱에 든 테두리는 없고 서버 콘텐츠(core/content.py 의 kind 'frame')로만
# 들어옵니다. 상점에서 팔지 않고 도전과제 보상·운영 우편으로만 얻습니다. 가진 테두리는 농장 'frames', 고른 테두리는 서버 대표(showcase).
FRAMES = []
FRAME_BY_ID = {}
