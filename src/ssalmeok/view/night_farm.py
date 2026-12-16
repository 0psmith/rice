"""오락실 '밤의 농장 지키기' 화면에 보일 글자 계산 (Qt 없음, 순수 함수). 규칙은 core/arcade/night_farm/ 입니다."""
import datetime

from ssalmeok.core.arcade.night_farm.maps import MAPS
from ssalmeok.core.balance import night_farm as B

CONTROLS = (("W A S D", "이동"), ("마우스 · ← →", "둘러보기"), ("왼쪽 버튼", "발사 (누르고 있기)"),
            ("1 2 3 · 휠", "무기 바꾸기"), ("Space", "대시 (잠깐 무적)"), ("Esc", "멈춤"))
START_HINT = "화면을 누르면 시작해요"
LOADING = "밤이 깊어지는 중…"
PICK_HINT = "눌러서 고르거나 1 · 2 · 3"
BIG_TEXT, SMALL_TEXT = "크게", "작게"
BIG_TIP, SMALL_TIP = "화면을 두 배로 키워요", "원래 크기로 돌아가요"
NO_BIG_TIP = "이 화면에는 너무 커요"
PAUSED = "멈췄어요"


def night_title(day):
    """'2026-12-17' -> '12월 17일의 밤'"""
    d = datetime.date.fromisoformat(day)
    return f"{d.month}월 {d.day}일의 밤"


def mult_text(mult):
    """점수 배율: 1.0 -> '점수 ×1', 1.15 -> '점수 ×1.15'"""
    return f"점수 ×{mult:g}"


def intro(night):
    """소개 화면 글자: 날짜, 맵, 규칙 이름·설명·배율, 오늘의 보스"""
    r = night.rule
    return {"title": night_title(night.day), "map": MAPS[night.map_id].name, "rule": r["name"], "desc": r["desc"],
            "mult": mult_text(r["mult"]), "boss": B.BOSSES[night.bosses[0]]["name"]}


def pick_title(wave):
    return f"웨이브 {wave} 끝! 강화를 하나 골라요"


def offer_cards(offers, owned):
    """강화 고르기 카드: [(id, 이름, 설명, 지금 단계, 최대 단계)]"""
    return [(u, B.UPGRADES[u]["name"], B.UPGRADES[u]["desc"], owned.get(u, 0), B.UPGRADES[u]["max"]) for u in offers]


def owned_line(owned):
    """멈춤 화면의 '가진 강화' 한 줄: '빠른 손 2 · 잰걸음 1'. 없으면 ''"""
    return " · ".join(f"{B.UPGRADES[u]['name']} {n}" for u, n in owned.items() if n)


def wave_text(wave):
    return f"웨이브 {max(1, wave)} / {B.LAST_WAVE}"


def left_text(left):
    return f"남은 적 {left}" if left else ""


def combo_text(combo, mult):
    """'콤보 12 ×3'. 두 마리부터"""
    return "" if combo < 2 else f"콤보 {combo} ×{mult}" if mult > 1 else f"콤보 {combo}"


def ammo_text(ammo):
    return "∞" if ammo < 0 else str(ammo)
