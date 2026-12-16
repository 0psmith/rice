"""밤의 농장 지키기 - 웨이브 사이에 고르는 강화 (Qt 없음)"""
from ssalmeok.core.arcade.night_farm.tonight import shuffled
from ssalmeok.core.balance.night_farm import OFFERS, UPGRADES


def offer(night, n, owned):
    """n 웨이브를 끝낸 뒤 보일 강화 id (최대 3개). 날짜와 웨이브로 정한 차례에서 아직 최대가 아닌 앞의 것들.
    owned 는 {강화 id: 고른 수}"""
    order = shuffled(UPGRADES, "offer", night.day, n)
    return [u for u in order if owned.get(u, 0) < UPGRADES[u]["max"]][:OFFERS]
