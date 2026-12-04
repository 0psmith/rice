"""쌀먹 Qt - 서버 콘텐츠(스킨·효과·글꼴·작물)를 화면에 반영. 설계: docs/plans/2026-12-04-서버-콘텐츠.md
- 받기·캐시는 net/content.py 의 ContentCache, 합치기 규칙은 core/content.py 입니다. 여기는 화면 쪽 뒷정리만 합니다.
- apply_cached(): 켤 때 농장을 읽기 전에(Controller.from_disk) 받아 둔 캐시(<저장 폴더>/content/)를 네트워크 없이 바로 표에 반영.
- apply_items(items, ctl): 표 반영(core.content.apply_server) → 그림 캐시 비우기(스킨·효과 시트 ui.theme.skinart.ART,
  작물 그림 ui.theme.images) → 새 글꼴 등록(ui.theme.style.register_fonts) → ctl.content_applied()(작물 레벨 맞춤,
  미리보기 정리, changed({"all"})). 전과 같으면 아무것도 하지 않습니다.
- 서버 확인은 펫 확인(ui/pet_sync.py 의 PetSync)이 같은 때(켤 때·30분마다, check_now)에 같이 합니다 (타이머를 따로 두지 않음).
  관리 화면에서 저장한 뒤에는 pet_sync.ensure(ctl).check_now() 로 바로 받아 반영합니다.
- 고른 스킨·글꼴이 표에서 빠져도 기록은 그대로이고 화면만 기본 모양으로 보입니다 (오류 없이)."""
import sys
import time

import ssalmeok.storage.save as store
from ssalmeok.core import content
from ssalmeok.net.content import ContentCache


def _log(msg):
    try:
        print(f"[서버 콘텐츠 {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr)
    except Exception:
        pass


def cache_for(save_dir=None, client=None):
    """저장 폴더(생략하면 앱 저장 폴더)의 콘텐츠 캐시"""
    return ContentCache(save_dir or store.SAVE_DIR, client)


def refresh_assets():
    """표가 바뀐 뒤 그림 캐시를 비우고 새 글꼴을 등록합니다 (QApplication 이 있을 때만 글꼴 등록)"""
    from PySide6.QtGui import QGuiApplication

    from ssalmeok.ui.theme import images
    from ssalmeok.ui.theme.skinart import ART
    from ssalmeok.ui.theme.style import register_fonts
    ART.clear()
    images.clear()
    if QGuiApplication.instance() is not None:
        register_fonts()


def apply_items(items, ctl=None):
    """서버 콘텐츠 목록(ContentCache.items 모양)을 반영합니다. 바뀐 (kind, id) 목록 (같으면 [])"""
    try:
        changed = content.apply_server(items)
    except Exception as e:                          # 이상한 캐시여도 내장 콘텐츠로 계속
        _log(f"반영하지 못했어요: {e!r}")
        return []
    if not changed:
        return []
    try:
        refresh_assets()
    except Exception as e:
        _log(f"그림을 다시 읽지 못했어요: {e!r}")
    applied = getattr(ctl, "content_applied", None)
    if applied is not None:
        try:
            applied()
        except Exception as e:
            _log(f"화면에 반영하지 못했어요: {e!r}")
    return changed


def apply_cached(save_dir=None, ctl=None, cache=None):
    """받아 둔 캐시만 반영합니다 (네트워크 없음, 오류 없이). 바뀐 (kind, id) 목록"""
    try:
        items = (cache or cache_for(save_dir)).items()
    except Exception as e:
        _log(f"캐시를 읽지 못했어요: {e!r}")
        return []
    return apply_items(items, ctl)
