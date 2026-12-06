"""쌀먹 - 긴 글 줄바꿈 도우미 (Qt 없음).
Qt 글자 칸(QLabel)은 띄어쓰기에서만 줄을 바꿔서, 파일 이름(data.json.sync-20261206-131327-local.bak)이나 경로·기기 이름처럼
띄어쓰기 없는 긴 낱말이 있으면 칸이 넓어지고 창 오른쪽이 잘립니다. 그런 낱말의 . / \\ _ - : 뒤에 폭 없는 띄어쓰기(U+200B)를
넣어 그 자리에서 줄을 바꿀 수 있게 합니다. 보이는 글자는 그대로입니다."""
import re

ZWSP = "​"
LONG_WORD = 16                      # 이보다 긴 띄어쓰기 없는 낱말만 손댐 (보통 문장은 그대로)
_WORD = re.compile(r"\S{%d,}" % (LONG_WORD + 1))
_BREAK_AFTER = re.compile(r"([./\\_\-:])(?=\S)")


def soft_wrap(text):
    """긴 낱말 안의 . / \\ _ - : 뒤에 줄을 바꿀 수 있는 자리를 넣은 글 (None·빈 글은 그대로)"""
    if not text:
        return text
    return _WORD.sub(lambda m: _BREAK_AFTER.sub(lambda b: b.group(1) + ZWSP, m.group(0)), text)


def break_long(text, every=8):
    """관리자가 쓴 제목·글처럼 띄어쓰기 없이 긴 한글 낱말도 줄을 바꿀 수 있게, 띄어쓰기 없는 긴 낱말에 every 글자마다
    폭 없는 띄어쓰기를 넣은 글 (soft_wrap 을 먼저 함. 짧은 낱말과 None·빈 글은 그대로)"""
    if not text:
        return text

    def cut(m):
        parts = m.group(0).split(ZWSP)
        return ZWSP.join(ZWSP.join(p[i:i + every] for i in range(0, len(p), every)) for p in parts)
    return _WORD.sub(cut, soft_wrap(text))
