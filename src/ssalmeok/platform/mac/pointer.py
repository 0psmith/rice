"""macOS 마우스 잡기 (오락실 '밤의 농장 지키기'). pyobjc 는 함수 안에서만 import 합니다.

커서를 자리에 묶어 두고 움직인 양만 읽습니다. 커서를 옮기는 방식(QCursor.setPos)과 달리 손쉬운 사용 권한이 필요 없습니다."""
import sys


def hold():
    """커서를 마우스에서 떼어 놓음. 되면 True (안 되면 게임은 ← → 로 둘러봄)"""
    try:
        import Quartz
        if Quartz.CGAssociateMouseAndMouseCursorPosition(False) != 0:
            return False
        Quartz.CGGetLastMouseDelta()            # 그동안 쌓인 움직임은 버림
        return True
    except Exception as e:
        print(f"[오락실] 마우스를 잡지 못함: {e!r}", file=sys.stderr)
        return False


def free():
    try:
        import Quartz
        Quartz.CGAssociateMouseAndMouseCursorPosition(True)
    except Exception as e:
        print(f"[오락실] 마우스를 놓지 못함: {e!r}", file=sys.stderr)


def delta():
    """지난번에 읽은 뒤 가로로 움직인 양"""
    try:
        import Quartz
        return float(Quartz.CGGetLastMouseDelta()[0])
    except Exception:
        return 0.0
