"""쌀먹 Qt - 스킨(스타일시트)과 글꼴 등록. Tk 버전의 apply_skin_globals / load_fonts / font_tuple 자리입니다.
색과 글꼴 목록은 core/balance/cosmetics.py 의 SKINS / FONTS 를 그대로 씁니다. (Tk 버전처럼 전역 변수를 바꾸지 않고, 스타일시트 문자열을 만들어 돌려줍니다.)
그 표는 내장 + 서버 콘텐츠를 합친 것이고(core/content.py), 글꼴 파일 자리는 항목의 files["font"] 입니다 (내장 resources/fonts
또는 받아 둔 서버 글꼴). 서버 글꼴이 새로 오면 register_fonts() 를 다시 불러 새 파일만 등록합니다 (ui/content_sync.py)."""
import os

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QColor, QFont, QFontDatabase

from ssalmeok.core.balance.cosmetics import FONTS, FONT_BY_ID, SKINS, SKIN_BY_ID
from ssalmeok.paths import resource_path
from ssalmeok.ui.theme.consts import BASKET_FULL_RED, DANGER_RED, DANGER_RED_HOVER
from ssalmeok.ui.theme.skinart import ART
from ssalmeok.view.cards import card_alpha

FAMILY = {}        # 글꼴 id -> Qt에 등록된 실제 글꼴 이름 (register_fonts가 채움)
_REGISTERED = {}   # (파일 경로, 크기, 고친 시각) -> 등록한 글꼴 이름 (등록에 실패했으면 None). 같은 파일은 한 번만 등록
OUTLINE_PX = 3     # 배경 그림 위 글자(ui.widgets.outline.OutlineLabel)의 테두리 두께 (받침색 PANEL)
# 도트 글꼴의 큰 글자용 짝 글꼴 (내장 파일만): 글꼴 id -> (resources 안의 파일, 원래 크기 px). register_fonts 가 등록하고
# 등록한 이름은 FAMILY[("alt", id)]. 서버에서 받은 글꼴에는 없음(본문 글꼴의 배수만 씀)
PIXEL_ALT = {"galmuri": ("fonts/Galmuri14.ttf", 14)}
BODY_MAX_PT = 11   # 도트 글꼴에서 이 크기(기본 글꼴 pt) 이하는 본문: 원래 크기 그대로
MID_MAX_PT = 15    # 그 위로 이 크기까지(이름·제목·미니 시계)는 짝 글꼴(PIXEL_ALT)의 원래 크기
PIXEL_MIN_PT = 8   # 도트 글꼴에서 이보다 작은 글자는 기본 글꼴로 (원래 크기보다 작게는 또렷하게 못 그림)


def register_font_file(path):
    """글꼴 파일 하나를 이 프로그램에서만 쓰도록 등록하고 글꼴 이름(파일 안의 family)을 돌려줍니다. 못 하면 None.
    같은 파일(경로·크기·고친 시각)은 한 번만 등록합니다. QApplication을 만든 뒤에 불러야 해요.
    관리 화면이 새 글꼴 파일의 이름을 읽을 때도 씁니다."""
    try:
        st = os.stat(path)
    except (OSError, TypeError, ValueError):
        return None
    key = (os.path.normcase(os.path.abspath(path)), st.st_size, st.st_mtime_ns)
    if key in _REGISTERED:
        return _REGISTERED[key]
    family = None
    try:
        with open(path, "rb") as f:       # 내용으로 등록: 파일을 잡고 있지 않아 서버 글꼴을 새로 받아 바꿔 쓸 수 있음 (Windows)
            data = f.read()
        fid = QFontDatabase.addApplicationFontFromData(QByteArray(data))
        if fid != -1:
            names = QFontDatabase.applicationFontFamilies(fid)
            family = names[0] if names else None
            if family is None:
                QFontDatabase.removeApplicationFont(fid)
    except Exception:
        family = None
    _REGISTERED[key] = family
    return family


def register_fonts():
    """글꼴 표(FONTS)의 글꼴 파일을 이 프로그램에서만 쓰도록 등록합니다. QApplication을 만든 뒤에 불러야 해요.
    파일이 없거나 등록이 안 되면 그 글꼴은 ok=False가 되어 기본 글꼴로 대신 나옵니다. 이미 등록한 파일은 다시 하지 않으므로
    서버 콘텐츠가 바뀐 뒤 다시 불러도 됩니다 (새로 받은 글꼴만 등록)."""
    for f in FONTS:
        if not f.get("file"):
            FAMILY[f["id"]] = f["family"]
            continue
        f["ok"] = False
        path = (f.get("files") or {}).get("font")
        family = register_font_file(path) if path and os.path.exists(path) else None
        if family:
            FAMILY[f["id"]] = family
            f["ok"] = True
    for fid, (rel, _px) in PIXEL_ALT.items():
        alt = register_font_file(resource_path(rel))
        if alt:
            FAMILY[("alt", fid)] = alt
        else:
            FAMILY.pop(("alt", fid), None)


def pixel_spec(font_id, family, px, size, weight=None):
    """도트 글꼴의 (family, 'px', 크기, bold). 기본 글꼴 pt(size)를 픽셀로 바꾼 크기에 가장 가까운 '또렷한 크기'를 고릅니다.
    또렷한 크기 = 원래 글꼴 크기의 정수 배. 같은 묶음의 큰 글꼴(PIXEL_ALT, 예: 갈무리14)이 있으면 그 크기의 배수도 쓸 수 있어
    11px 다음이 22px로 건너뛰지 않습니다(제목·이름은 14px).
    - 본문(BODY_MAX_PT 이하)은 늘 원래 크기 (글꼴마다 폭이 달라 화면이 넘치지 않게)
    - 이름·제목(MID_MAX_PT 이하)은 짝 글꼴 원래 크기 (갈무리: 11px 본문 위 14px). 짝 글꼴은 굵은 파일이 없고,
      흉내 낸 굵게는 도트가 번질 수 있어(Mac) 쓰지 않음
    - 그보다 크면(큰 숫자·물음표) 본문 글꼴의 배수 (굵은 글꼴 그대로)
    짝 글꼴이 없으면 예전처럼 원래 크기의 배수만 씁니다."""
    if size <= BODY_MAX_PT:
        return family, "px", px, False
    alt = PIXEL_ALT.get(font_id)
    alt_family = FAMILY.get(("alt", font_id))
    if alt is not None and alt_family is not None and size <= MID_MAX_PT:
        return alt_family, "px", alt[1], False
    return family, "px", max(px, int(round(size * 4 / 3 / px)) * px), False


def font_spec(font_id, size, weight=None):
    """글꼴 설명 (family, 단위 'pt' 또는 'px', 크기, bold). Tk의 font_tuple과 같은 규칙입니다.
    글꼴을 못 쓰면 기본 글꼴로 대신합니다."""
    f = FONT_BY_ID.get(font_id)
    if f is None or not f["ok"]:
        f = FONTS[0]
    family = FAMILY.get(f["id"], f["family"])
    px = f["pixel"]
    if px and size < PIXEL_MIN_PT:      # 도트 글꼴은 원래 크기보다 작게 못 그림: 아주 작은 표시(미니 ▲▼)는 기본 글꼴로
        return font_spec(FONTS[0]["id"], size, weight)
    if px:      # 도트 글꼴: 원래 크기의 정수 배(픽셀)로만 키워서 또렷하게 (굵게는 쓰지 않음)
        return pixel_spec(f["id"], family, px, size, weight)
    pt = max(1, int(round(size * f["scale"])))
    bold = bool(f.get("bold")) or weight == "bold"      # 굵은 글꼴 파일을 쓰는 글꼴은 모든 글자를 굵게
    return family, "pt", pt, bold


def qfont(spec):
    """font_spec 결과를 QFont로 (글자 너비·높이를 재거나 직접 그릴 때 씁니다)"""
    family, unit, size, bold = spec
    f = QFont(family)
    if unit == "px":
        f.setPixelSize(size)
    else:
        f.setPointSize(size)
    f.setBold(bold)
    return f


def font_css(spec):
    """font_spec 결과를 스타일시트 한 줄로"""
    family, unit, size, bold = spec
    return f'font-family: "{family}"; font-size: {size}{unit}; font-weight: {"bold" if bold else "normal"};'


def skin_colors(skin_id):
    return (SKIN_BY_ID.get(skin_id) or SKINS[0])["colors"]


def has_art(skin_id, kind):
    """이 스킨에 그 화면(kind: 'normal' / 'mini')의 배경 그림이 있는지 (skins 폴더의 시트 파일로 정함)"""
    return ART.count(skin_id, kind) > 0


def outline_px(skin_id, kind):
    """그 화면의 테두리 글자 두께: 배경 그림이 있으면 OUTLINE_PX, 단색 스킨이면 0(보통 글자)"""
    return OUTLINE_PX if has_art(skin_id, kind) else 0


def rgba(color, alpha):
    """'#rrggbb' -> 스타일시트의 rgba(r, g, b, alpha)"""
    q = QColor(color)
    return f"rgba({q.red()}, {q.green()}, {q.blue()}, {alpha})"


def look_rules(skin_id):
    """배경 그림에 따라 달라지는 규칙: 테두리 글자 두께·색.
    테두리 두께는 단색 스킨에도 0으로 꼭 적습니다 (qproperty 는 스타일을 다시 입힐 때 적힌 것만 바꾸므로, 안 적으면 이전 값이 남음).
    작물 칸 투명도는 창 전체가 아니라 카드 줄에만 입힙니다 (card_rule, ui.main.cards.CardStrip)."""
    c = skin_colors(skin_id)
    rules = [f"OutlineLabel {{ qproperty-outlineWidth: {outline_px(skin_id, 'normal')}; "
             f"qproperty-outlineColor: {c['PANEL']}; }}",
             f"QWidget#minipage OutlineLabel {{ qproperty-outlineWidth: {outline_px(skin_id, 'mini')}; }}"]
    return "\n".join(rules) + "\n"


def card_rule(skin_id, clear):
    """기본 화면 작물 카드 바탕을 투명도 clear %만큼 비치게 하는 규칙 (카드 줄 안쪽 판에 따로 입힘: 슬라이더를 끄는 동안
    창 전체 스타일시트를 다시 만들지 않으려고). 배경 그림이 없는 스킨이거나 0%면 빈 글자 (창 스타일시트의 불투명한 바탕 그대로)."""
    if clear <= 0 or not has_art(skin_id, "normal"):
        return ""
    return f"QFrame#card {{ background: {rgba(skin_colors(skin_id)['PANEL'], card_alpha(clear))}; }}"


def tip_stylesheet(skin_id, font_id):
    """직접 만든 말풍선 창(ui.widgets.tips.TipWindow)의 모양. 이 창은 메인 창의 자식이 아니라 스타일을 따로 받습니다."""
    c = skin_colors(skin_id)
    return (f"QLabel {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']}; "
            f"padding: 3px 6px; {font_css(font_spec(font_id, 9))} }}")


def build_stylesheet(skin_id, font_id):
    """스킨 색과 글꼴을 합친 스타일시트. 창에 setStyleSheet로 넣으면 안쪽 위젯 전부에 적용됩니다.
    위젯 이름(objectName)으로 모양을 고릅니다. 글자 크기는 기본 글꼴 기준 pt이고 글꼴마다 font_spec이 맞춥니다."""
    c = skin_colors(skin_id)

    def F(size, weight=None):
        return font_css(font_spec(font_id, size, weight))

    return f"""
QWidget {{ background: {c['BG']}; color: {c['TEXT']}; {F(10)} }}
QWidget#root, QWidget#rootmini {{ background: transparent; border: none; }}
QWidget#minipage, QWidget#minipage QWidget {{ background: transparent; }}
QLabel#mtotal {{ color: {c['HOT']}; {F(30, 'bold')} }}
QLabel#mclock {{ color: {c['SUB']}; {F(14)} }}
QLabel#mlvl {{ color: {c['TEXT']}; {F(14, 'bold')} }}
QWidget#clear {{ background: transparent; }}
QToolTip {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']}; padding: 3px; {F(9)} }}
QLabel {{ background: transparent; }}
QLabel#total {{ color: {c['HOT']}; {F(34, 'bold')} }}
QLabel#lvl {{ color: {c['TEXT']}; {F(12, 'bold')} }}
QLabel#sub {{ color: {c['SUB']}; {F(9)} }}
QLabel#gold9 {{ color: {c['GOLD']}; {F(9)} }}
QLabel#coin {{ color: {c['GOLD']}; {F(12, 'bold')} }}
QLabel#gem {{ color: {c['HOT']}; {F(12, 'bold')} }}
QLabel#basket {{ color: {c['TEXT']}; {F(11, 'bold')} }}
QLabel#basketfull {{ color: {BASKET_FULL_RED}; {F(11, 'bold')} }}
QLabel#boost {{ color: {c['HOT']}; {F(10, 'bold')} }}
QLabel#cps {{ color: {c['SUB']}; {F(10)} }}
QLabel#cname {{ color: {c['TEXT']}; {F(12, 'bold')} }}
QLabel#cinfo {{ color: {c['GOLD']}; {F(9)} }}
QLabel#cstage {{ color: {c['SUB']}; {F(9)} }}
QFrame#card {{ background: {c['PANEL']}; border: 1px solid {c['LINE']}; }}
QFrame#btnbox {{ background: transparent; }}
QScrollArea {{ background: {c['BG']}; border: none; }}
QScrollArea#cardstrip, QScrollArea#cardstrip > QWidget {{ background: transparent; }}
QPushButton {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']};
               border-radius: 6px; padding: 6px 12px; }}
QPushButton:hover {{ border-color: {c['HOT']}; }}
QPushButton:checked {{ background: {c['HOT']}; color: {c['ON_HOT']}; border-color: {c['HOT']}; }}
QPushButton:disabled {{ color: {c['SUB']}; }}
QPushButton#hot {{ background: {c['HOT']}; color: {c['ON_HOT']}; border: none; border-radius: 6px;
                   padding: 4px 14px; {F(10, 'bold')} }}
QPushButton#hot:hover {{ background: {c['HOT_HOVER']}; }}
QPushButton#plain {{ background: {c['LINE']}; color: {c['TEXT']}; border: none; border-radius: 6px; padding: 4px 14px; }}
QPushButton#plain:hover {{ background: {c['PANEL']}; }}
QPushButton#harvest {{ background: {c['HOT']}; color: {c['ON_HOT']}; border: none; border-radius: 6px; padding: 0;
                       {F(10, 'bold')} }}
QPushButton#harvest:hover {{ background: {c['HOT_HOVER']}; }}
QProgressBar {{ background: {c['LINE']}; border: none; border-radius: 3px; max-height: 6px; }}
QProgressBar::chunk {{ background: {c['HOT']}; border-radius: 3px; }}
QLabel#stitle {{ color: {c['TEXT']}; {F(14, 'bold')} }}
QLabel#rname {{ color: {c['TEXT']}; {F(11, 'bold')} }}
QLabel#rdesc {{ color: {c['SUB']}; {F(9)} }}
QLabel#hdr {{ color: {c['HOT']}; {F(10, 'bold')} }}
QLabel#hot9 {{ color: {c['HOT']}; {F(9, 'bold')} }}
QLabel#price {{ color: {c['GOLD']}; {F(10)} }}
QLabel#lack {{ color: {c['SUB']}; {F(9)} }}
QFrame#shoprow {{ background: {c['PANEL']}; border: 1px solid {c['LINE']}; border-radius: 8px; }}
QFrame#shoprow:hover {{ border-color: {c['HOT']}; }}
QFrame#shoprow[flash="true"], QFrame#shoprow[pressed="true"] {{ background: {c['LINE']}; border-color: {c['HOT']}; }}
QFrame#basketrow {{ background: {c['PANEL']}; border: 2px solid {c['LINE']}; border-radius: 8px; }}
QFrame#basketrow[has="true"] {{ border-color: {c['HOT']}; }}
QPushButton#fieldcheck {{ background: {c['BG']}; color: {c['ON_HOT']}; border: 2px solid {c['LINE']}; border-radius: 4px;
    padding: 0; min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px; {F(10, 'bold')} }}
QPushButton#fieldcheck:hover {{ border-color: {c['HOT']}; }}
QPushButton#fieldcheck:checked {{ background: {c['HOT']}; border-color: {c['HOT']}; }}
QPushButton#fieldcheck:disabled {{ border-color: {c['LINE']}; color: {c['SUB']}; }}
QPushButton#fieldcheck:checked:disabled {{ background: {c['LINE']}; }}
QLabel#ghead {{ color: {c['TEXT']}; {F(13, 'bold')} }}
QLabel#gcoin {{ color: {c['GOLD']}; {F(13, 'bold')} }}
QLabel#gemprice {{ color: {c['HOT']}; {F(10)} }}
QLabel#tbold {{ color: {c['TEXT']}; {F(10, 'bold')} }}
QLabel#dexname {{ color: {c['TEXT']}; {F(9)} }}
QLabel#qmark {{ color: {c['SUB']}; {F(18, 'bold')} }}
QLabel#cnt {{ color: {c['GOLD']}; {F(9, 'bold')} }}
QFrame#gbanner {{ background: {c['PANEL']}; border: 1px solid {c['LINE']}; }}
QFrame#dexbox {{ background: {c['PANEL']}; border: 2px solid {c['LINE']}; border-radius: 8px; }}
QFrame#dexbox[on="true"] {{ border-color: {c['HOT']}; }}
QFrame#dexbox:hover {{ border-color: {c['HOT']}; }}
QFrame#dexbox[pressed="true"] {{ background: {c['LINE']}; border-color: {c['HOT']}; }}
QLabel#ltext {{ color: {c['TEXT']}; {F(10)} }}
QLabel#lsub {{ color: {c['SUB']}; {F(10)} }}
QLabel#lhot {{ color: {c['HOT']}; {F(10, 'bold')} }}
QLabel#lgold {{ color: {c['GOLD']}; {F(10)} }}
QLabel#tiny {{ color: {c['SUB']}; {F(8)} }}
QFrame#lvcur {{ background: {c['PANEL']}; border: none; border-radius: 6px; }}
QFrame#lvrow {{ background: transparent; border: none; }}
QFrame#infobox {{ background: {c['PANEL']}; border: 1px solid {c['LINE']}; }}
QTextEdit, QPlainTextEdit {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']}; padding: 8px;
             selection-background-color: {c['HOT']}; selection-color: {c['ON_HOT']}; {F(10)} }}
QFrame#banner {{ background: {c['HOT']}; border: none; }}
QFrame#banner QLabel {{ background: transparent; color: {c['ON_HOT']}; {F(10, 'bold')} }}
QPushButton#buy {{ background: {c['HOT']}; color: {c['ON_HOT']}; border: none; border-radius: 6px;
                   padding: 5px 14px; {F(10, 'bold')} }}
QPushButton#buy:hover {{ background: {c['HOT_HOVER']}; }}
QPushButton#buy:disabled {{ background: {c['LINE']}; color: {c['SUB']}; }}
QPushButton#ghost {{ background: {c['LINE']}; color: {c['TEXT']}; border: 1px solid transparent; border-radius: 6px;
                     padding: 4px 10px; {F(9)} }}
QPushButton#ghost:hover {{ border-color: {c['HOT']}; }}
QPushButton#tab {{ background: transparent; color: {c['SUB']}; border: none; border-radius: 6px; padding: 5px 12px; }}
QPushButton#tab:hover {{ color: {c['TEXT']}; }}
QPushButton#tab:disabled {{ color: {c['LINE']}; }}
QPushButton#tab:checked {{ background: {c['HOT']}; color: {c['ON_HOT']}; {F(10, 'bold')} }}
QPushButton#tab[badge="true"] {{ text-align: left; }}
QPushButton#xbtn {{ background: transparent; color: {c['SUB']}; border: none; border-radius: 6px; padding: 2px 8px; }}
QPushButton#xbtn:hover {{ color: {c['TEXT']}; background: {c['PANEL']}; }}
QPushButton#docktab {{ background: transparent; color: {c['SUB']}; border: 1px solid {c['LINE']}; border-radius: 6px; padding: 3px 10px; }}
QPushButton#docktab:hover {{ color: {c['TEXT']}; }}
QPushButton#docktab:checked {{ background: {c['PANEL']}; color: {c['TEXT']}; border-color: {c['HOT']}; }}
QPushButton#dockbtn {{ background: transparent; color: {c['SUB']}; border: none; border-radius: 6px; padding: 2px 8px; }}
QPushButton#dockbtn:hover {{ color: {c['TEXT']}; background: {c['PANEL']}; }}
QPushButton#dockbtn:checked {{ color: {c['HOT']}; background: {c['PANEL']}; }}
QPushButton#danger {{ background: {DANGER_RED}; color: #ffffff; border: none; border-radius: 6px;
                      padding: 5px 14px; {F(10, 'bold')} }}
QPushButton#danger:hover {{ background: {DANGER_RED_HOVER}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c['LINE']}; border-radius: 4px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {c['HOT']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QLineEdit {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']}; border-radius: 6px;
             padding: 4px 8px; selection-background-color: {c['HOT']}; selection-color: {c['ON_HOT']}; }}
QLineEdit:focus {{ border-color: {c['HOT']}; }}
QAbstractSpinBox {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']}; border-radius: 6px;
                    padding: 4px 6px; selection-background-color: {c['HOT']}; selection-color: {c['ON_HOT']}; }}
QAbstractSpinBox:focus {{ border-color: {c['HOT']}; }}
QSlider {{ background: transparent; }}
QSlider::groove:horizontal {{ background: {c['LINE']}; height: 6px; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {c['HOT']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {c['HOT']}; border: 2px solid {c['PANEL']}; width: 12px; margin: -6px 0;
                              border-radius: 8px; }}
QFrame#shoprow[me="true"] {{ border-color: {c['HOT']}; }}
QFrame#shoprow[sel="true"] {{ border: 3px solid {c['HOT']}; }}
QListWidget#nickpop {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['HOT']}; border-radius: 6px;
                       padding: 2px; outline: 0; {F(9)} }}
QListWidget#nickpop::item {{ padding: 5px 8px; border-radius: 4px; background: transparent; }}
QListWidget#nickpop::item:hover, QListWidget#nickpop::item:selected {{ background: {c['HOT']}; color: {c['ON_HOT']}; }}
QMenu {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']}; padding: 4px; }}
QMenu::item {{ padding: 5px 22px; background: transparent; }}
QMenu#iconmenu::item {{ padding: 5px 22px 5px 8px; }}
QMenu#iconmenu::icon {{ padding-left: 8px; }}
QMenu::item:selected {{ background: {c['HOT']}; color: {c['ON_HOT']}; }}
QMenu::item:disabled {{ color: {c['SUB']}; }}
QMenu::separator {{ height: 1px; background: {c['LINE']}; margin: 4px 8px; }}
""" + look_rules(skin_id)
