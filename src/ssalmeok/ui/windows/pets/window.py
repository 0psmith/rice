"""쌀먹 Qt - 펫 화면의 모양 (스타일시트). 펫 화면(editor.py 의 PetTab)은 콘텐츠 관리 창의 펫 탭(서버에 저장,
ui/windows/content/window.py)과 디버그 창의 펫 탭(resources/animals 에 저장, ui/debug/)이 같이 씁니다.
예전의 따로 있던 '펫 관리' 창은 콘텐츠 관리 창의 펫 탭으로 합쳤습니다."""


def pets_css(c):
    """펫 화면에만 더하는 모양 (입력 칸, 끌어다 놓는 곳, 모션 칸, 대기열 항목). c: 스킨 색. 콘텐츠 관리 창·디버그 창이 씀"""
    return f"""
QLineEdit {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['LINE']}; border-radius: 4px; padding: 3px 6px; }}
QLineEdit:focus {{ border-color: {c['HOT']}; }}
QLineEdit[readOnly="true"] {{ color: {c['SUB']}; }}
QFrame#dropzone {{ background: {c['PANEL']}; border: 1px dashed {c['LINE']}; border-radius: 8px; }}
QFrame#dslot {{ background: {c['PANEL']}; border: 1px solid {c['LINE']}; border-radius: 8px; }}
QFrame#shoprow[sel="true"] {{ background: {c['LINE']}; border-color: {c['HOT']}; }}
QFrame#dropzone[hot="true"], QFrame#dslot[hot="true"] {{ border: 1px dashed {c['HOT']}; }}
QFrame#dtile {{ background: {c['BG']}; border: 1px solid {c['LINE']}; border-radius: 6px; }}
QFrame#dtile:hover {{ border-color: {c['HOT']}; }}
QFrame#dtile QLabel, QFrame#dslot QLabel, QFrame#dropzone QLabel {{ background: transparent; border: none; }}
"""
