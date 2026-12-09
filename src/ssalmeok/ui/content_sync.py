"""쌀먹 Qt - 서버 콘텐츠(스킨·효과·글꼴·작물)를 화면에 반영. 설계: docs/plans/2026-12-04-서버-콘텐츠.md
- 받기·캐시는 net/content.py 의 ContentCache, 합치기 규칙은 core/content.py 입니다. 여기는 화면 쪽 뒷정리만 합니다.
- apply_cached(): 켤 때 농장을 읽기 전에(Controller.from_disk) 받아 둔 캐시(<저장 폴더>/content/)를 네트워크 없이 바로 표에 반영.
- apply_items(items, ctl): 표 반영(core.content.apply_server) → 그림 캐시 비우기(스킨·효과 시트 ui.theme.skinart.ART 는
  바뀐 항목만, 작물 그림 ui.theme.images 는 모두) → 새 글꼴 등록(ui.theme.style.register_fonts) → ctl.content_applied()(작물 레벨 맞춤,
  미리보기 정리, changed({"all"})). 전과 같으면 아무것도 하지 않습니다.
- 서버 확인은 펫 확인(ui/pet_sync.py 의 PetSync)이 같은 때(켤 때, 1분마다 묻는 정책 번호가 바뀌었을 때, check_now)에 같이 합니다.
  관리 화면에서 저장한 뒤에는 pet_sync.ensure(ctl).check_now() 로 바로 받아 반영합니다.
- 예약 적용: 캐시에는 적용 시각과 그 전 모습(prev)이 같이 있고, 어느 모습을 쓸지는 서버 시각(net/policy.py 의 server_now)으로
  고릅니다. 적용 시각이 되면 PetSync 의 타이머가 서버에 묻지 않고 apply_cached 로 다시 합칩니다.
- 고른 스킨·글꼴이 표에서 빠져도 기록은 그대로이고 화면만 기본 모양으로 보입니다 (오류 없이).
- 받아 둔 파일이 바꿔치기됐으면 ContentCache.items 가 그 항목을 빼서(내장·기본 모양) 그 파일을 읽지도, 글꼴로 등록하지도
  않습니다. 다시 받은 뒤에는 PetSync 가 refresh() 로 그림 캐시를 비워 진짜 파일을 다시 읽게 합니다."""
import sys
import time

import ssalmeok.storage.save as store
from ssalmeok.core import content
from ssalmeok.net import game as net_game
from ssalmeok.net import policy
from ssalmeok.net.content import ContentCache


def _log(msg):
    try:
        print(f"[서버 콘텐츠 {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr)
    except Exception:
        pass


def cache_for(save_dir=None, client=None):
    """저장 폴더(생략하면 앱 저장 폴더)의 콘텐츠 캐시"""
    return ContentCache(save_dir or store.SAVE_DIR, client)


def refresh_assets(changed=None):
    """표가 바뀐 뒤 그림 캐시를 비우고 새 글꼴을 등록합니다 (QApplication 이 있을 때만 글꼴 등록).
    changed([(kind, id)])를 주면 스킨·효과 그림은 그 항목만 비웁니다 (이슈 #198: 하나만 바뀌어도 지금 배경까지 다시 읽지 않게).
    주지 않으면(받아 둔 파일을 다시 받음) 모두 비웁니다. 작물 그림은 작아서 늘 모두 비웁니다."""
    from PySide6.QtGui import QGuiApplication

    from ssalmeok.ui.theme import images
    from ssalmeok.ui.theme.skinart import ART
    from ssalmeok.ui.theme.style import register_fonts
    if changed is None:
        ART.clear()
    else:
        ART.forget(changed)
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
        refresh_assets(changed)
    except Exception as e:
        _log(f"그림을 다시 읽지 못했어요: {e!r}")
    applied = getattr(ctl, "content_applied", None)
    if applied is not None:
        try:
            applied()
        except Exception as e:
            _log(f"화면에 반영하지 못했어요: {e!r}")
    return changed


def refresh(ctl=None):
    """표는 그대로이고 파일만 바뀌었을 때(바꿔치기된 파일을 지우거나 다시 받음): 그림 캐시를 비우고 글꼴을 다시 등록한 뒤
    화면에 알립니다 (ctl.content_applied -> changed({"all"})). 바꿔치기된 그림을 읽어 둔 것이 있어도 버리게."""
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


def server_now(save_dir=None):
    """서버 시각 추정값. 이번에 켠 뒤 아직 서버에 닿지 않았으면 rates.json 에 받아 둔 시각 차이를 먼저 씀"""
    if not policy.CLOCK.known:
        try:
            policy.CLOCK.restore(net_game.load_state(save_dir or store.SAVE_DIR)["offset"])
        except Exception:
            pass
    return policy.server_now()


def apply_cached(save_dir=None, ctl=None, cache=None, now=None):
    """받아 둔 캐시만 반영합니다 (네트워크 없음, 오류 없이). now: 서버 시각 (생략하면 추정값). 바뀐 (kind, id) 목록"""
    try:
        cache = cache or cache_for(save_dir)
        items = cache.items(server_now(save_dir) if now is None else now)
    except Exception as e:
        _log(f"캐시를 읽지 못했어요: {e!r}")
        return []
    return apply_items(items, ctl)
