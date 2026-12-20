"""오락실 게임들이 같이 쓰는 날짜 섞기 (Qt 없음). 밤의 농장·낮의 들판이 '오늘의 밤/들판'을 정할 때 씁니다.

모든 사람이 같은 날 같은 결과를 보도록 sha256 값으로 직접 섞습니다
(random 모듈의 섞는 방식은 파이썬 버전에 따라 달라질 수 있음). 열쇠 이름은 게임마다 다르게 둡니다."""
import hashlib


def roll(*key):
    """글자·숫자 열쇠로 정해지는 큰 정수 (같은 열쇠면 늘 같은 수)"""
    return int.from_bytes(hashlib.sha256("|".join(map(str, key)).encode("utf-8")).digest()[:8], "big")


def chance(*key):
    """열쇠로 정해지는 0 이상 1 미만의 수"""
    return roll(*key) / 2 ** 64


def shuffled(items, *key):
    """열쇠로 정해지는 순서로 섞은 새 목록"""
    return sorted(items, key=lambda x: roll(*key, x))


def rotation(items, ordinal, name):
    """날마다 하나씩, len(items) 일 동안 모두 한 번씩 나오는 순서에서 ordinal 날의 것. 묶음이 바뀌는 날에도 어제와 다름"""
    size = len(items)
    block, i = divmod(ordinal, size)

    def order(b):
        got = shuffled(items, name, b)
        # 어제(앞 묶음의 마지막)와 같으면 첫째와 둘째를 바꿈. 마지막 자리는 바뀌지 않으므로(size 3 이상) 앞 묶음은 섞은 그대로 봄
        if got[0] == shuffled(items, name, b - 1)[-1]:
            got[0], got[1] = got[1], got[0]
        return got
    return order(block)[i]
