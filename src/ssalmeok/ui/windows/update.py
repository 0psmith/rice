"""쌀먹 Qt - 자동 업데이트 화면. 확인·받기는 update/updater.py(화면 없음)가 하고, 여기서는 언제 확인할지, 창, 다시 켜기를 맡습니다.
- 켠 지 UPDATE_FIRST_MS 뒤에 한 번, 그 뒤 UPDATE_EVERY_MS 마다 확인 (설정 auto_update 가 꺼져 있으면 안 함)
- 새 버전이 있으면 업데이트 창(노트 + [업데이트] / [나중에])을 띄움. 나중에를 누른 버전은 이번 실행 동안 다시 안 띄움
- 인터넷이 없거나 막힌 망이면 확인이 updater.CHECK_TIMEOUT 안에 조용히 실패하고, 설정 창의 상태 글만 바뀜 (창 없음. 진짜 까닭은 로그 한 줄, 같은 까닭은 다시 적지 않음)
- [업데이트] (포터블): <exe>.new 로 받고 sha256 확인 -> 이름 바꿔 교체 -> 진행 중인 부스트 남은 시간을 carry.json 에 적음
  -> 저장 -> 새 exe 를 띄우고 이 프로그램은 끝남 (새 프로그램이 부스트를 이어 받음)
- [업데이트] (설치판): 설치 파일을 임시 폴더로 받고 sha256 확인 -> carry.json -> 저장 -> 설치 파일을 조용히 띄우고 이 프로그램은 끝남
  (설치 파일이 이 프로그램이 끝나기를 기다렸다가 설치하고 --after-update <pid> 로 다시 켬, docs/adr/0002-인스톨러.md)
- [업데이트] (Mac 앱): zip 을 임시 폴더로 받고 sha256 확인 -> .app 옆에 풀어 지금 .app 과 바꿈 -> carry.json -> 저장
  -> open -n 으로 새 앱을 띄우고 이 프로그램은 끝남 (docs/adr/0003-macOS.md)
- 시간을 기다리는 타이머는 모두 이 관리자(QObject)가 가진 QTimer 라서 관리자가 사라지면 같이 멈춤"""
import sys
import threading
import time

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextEdit, QVBoxLayout, QWidget

from ssalmeok.update import updater
from ssalmeok.ui.theme.consts import POPUP_W, UPDATE_EVERY_MS, UPDATE_FIRST_MS, UPDATE_NOTES_H
from ssalmeok.view.info import notes_markdown
from ssalmeok.ui.widgets.popup import PopupWindow
from ssalmeok.update.version import VERSION


RESTART_DELAY_MS = 300           # 파일을 바꾼 뒤 다시 켜기까지


def _log(msg):
    """조용한 기록: exe 에서는 qt_log.txt 로 갑니다 (platform/log.py 가 stderr 를 돌려 둠). 토큰·주소는 적지 않음"""
    try:
        print(f"[업데이트 {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr)
    except Exception:
        pass


def _why(e):
    """로그에 적을 진짜 까닭 (UpdateError 는 updater 가 붙여 둔 detail, 없으면 한국어 글, 그 밖의 오류는 클래스 이름: 내용)"""
    if isinstance(e, updater.UpdateError):
        return e.detail or str(e)
    return updater.describe(e)


def _mb(n):
    return f"{n / 1048576:.1f}MB"


class UpdateManager(QObject):
    """확인 시점과 결과 처리. 확인·받기는 다른 스레드에서 하고 결과는 시그널로 화면 스레드에 돌아옵니다."""
    checked = Signal(object, str, bool)          # (새 버전 정보 또는 None, 오류 글자, 직접 누른 확인인지)
    progressed = Signal(int, int)
    downloaded = Signal(str, str)                # (받은 파일, 오류 글자)

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.busy = False                        # 확인 중
        self.downloading = False
        self.cancel = False
        self.dismissed = set()                   # 나중에를 누른 버전 (이번 실행 동안)
        self.info = None                         # 마지막으로 찾은 새 버전
        self.status = ""                         # 설정 창에 보여 줄 마지막 확인 결과
        self.checked.connect(self.on_checked)
        self.progressed.connect(self.on_progress)
        self.downloaded.connect(self.on_downloaded)
        self.timer = QTimer(self)
        self.timer.setInterval(UPDATE_EVERY_MS)
        self.timer.timeout.connect(lambda: self.check(False))
        self.timer.start()
        self.first = QTimer(self)                # 켠 뒤 첫 확인. singleShot 이 아니라 멤버라서 창이 없어지면 같이 사라짐
        self.first.setSingleShot(True)
        self.first.setInterval(UPDATE_FIRST_MS)
        self.first.timeout.connect(lambda: self.check(False))
        self.first.start()
        self.restart_timer = QTimer(self)        # 바꾼 뒤 다시 켜기까지 잠깐 (새 모습을 보여 줌)
        self.restart_timer.setSingleShot(True)
        self.restart_timer.setInterval(RESTART_DELAY_MS)
        self.restart_timer.timeout.connect(self.restart)
        self.exe = ""
        self.dl_edition = None
        self.setup = ""                          # 설치판: 받아서 확인한 설치 파일 (다시 켜기 대신 이것을 띄움)
        self._logged = None                      # 마지막으로 로그에 적은 확인 실패 (같은 것은 다시 적지 않음)

    @staticmethod
    def _emit(signal, *args):
        """스레드에서 결과 알리기. 확인이 오래 걸리는 사이 앱이 끝나 이 객체가 사라졌으면 조용히 버림"""
        try:
            signal.emit(*args)
        except RuntimeError:
            pass

    def auto_on(self):
        return bool(self.win.settings.get("auto_update", True))

    # ----- 확인 -----
    def check(self, manual):
        """manual: 설정의 '지금 확인'으로 부른 것 (자동 확인 꺼짐·나중에와 상관없이 결과를 보여 줌)"""
        if self.busy or self.downloading or (not manual and not self.auto_on()):
            return
        self.busy = True
        if manual:
            self.set_status("확인하는 중...")

        def work():
            try:
                res = (updater.check(), "")
                self._logged = None
            except updater.UpdateError as e:         # 인터넷이 없으면 짧은 글(updater.OFFLINE_TEXT)만, 창은 띄우지 않음
                res = (None, str(e))
                self._log_once(f"확인 실패: {_why(e)}")
            except Exception as e:                   # 예상 못 한 오류도 화면을 멈추게 하지 않음
                res = (None, f"확인하지 못했어요 ({e.__class__.__name__})")
                self._log_once(f"확인 실패: {_why(e)}")
            self._emit(self.checked, res[0], res[1], manual)

        threading.Thread(target=work, name="update-check", daemon=True).start()

    def _log_once(self, msg):
        """확인 실패 로그: 30분마다 같은 까닭이 이어지면 처음 한 번만 적음 (스레드에서 불러도 됨)"""
        if msg != self._logged:
            self._logged = msg
            _log(msg)

    def on_checked(self, info, err, manual):
        self.busy = False
        if err:
            self.set_status(err)
            return
        if info is None:
            self.set_status(f"최신 버전이에요 (v{VERSION})")
            return
        self.info = info
        self.set_status(f"새 버전 v{info['version']} 이 있어요")
        if manual or info["version"] not in self.dismissed:
            self.show_window(info)

    def set_status(self, text):
        self.status = text
        sw = self.win.settings_win
        if sw is not None and sw.isVisible():
            sw.refresh()

    def show_window(self, info):
        w = self.win.update_win
        if w is None:
            w = self.win.update_win = UpdateWindow(self.win, self)
        w.show_info(info)
        self.win.show_popup(w, 90)

    def later(self, info):
        if info:
            self.dismissed.add(info["version"])

    # ----- 받기 / 바꾸기 -----
    def start_download(self, info):
        if self.downloading or not updater.can_self_update():
            return
        self.downloading = True
        self.cancel = False
        self.dl_edition = info.get("edition")      # 이번 받기가 설치 파일인지 (끝났을 때 바꾸는 방법이 다름)
        try:
            dest = updater.download_path(info, sys.executable)
        except OSError as e:
            self.downloading = False
            w = self.win.update_win
            if w is not None:
                w.show_error(f"받을 곳을 만들지 못했어요 ({e.strerror or e.__class__.__name__})")
            return

        def work():
            try:
                updater.download(info, dest, lambda got, total: self._emit(self.progressed, got, total),
                                 lambda: self.cancel)
                res = (dest, "")
            except updater.UpdateError as e:
                res = ("", str(e))
                if not self.cancel:
                    _log(f"받기 실패: {_why(e)}")
            except Exception as e:
                res = ("", f"받지 못했어요 ({e.__class__.__name__})")
                _log(f"받기 실패: {_why(e)}")
            self._emit(self.downloaded, *res)

        threading.Thread(target=work, name="update-download", daemon=True).start()

    def stop_download(self):
        self.cancel = True

    def on_progress(self, got, total):
        w = self.win.update_win
        if w is not None:
            w.show_progress(got, total)

    def on_downloaded(self, path, err):
        """받기가 끝났을 때 (화면 스레드). 취소가 먼저 눌렸으면 마지막 청크까지 받았더라도 설치하지 않습니다.
        받기 중에는 새 받기를 시작할 수 없으므로(downloading), 이 시점의 self.cancel 은 이번 받기에 대한 것입니다."""
        self.downloading = False
        w = self.win.update_win
        if self.cancel:
            if path:
                updater.remove_file(path)             # 받아 둔 .new 는 쓰지 않으니 지움
            if w is not None:
                w.show_error("받기를 멈췄어요")
            return
        if err:
            if w is not None:
                w.show_error(err)
            return
        exe = sys.executable
        if self.dl_edition == updater.MAC:
            try:
                updater.install_mac(path, updater.app_bundle(exe))    # 실패하면 지금 앱은 그대로, 받은 zip 은 지워짐
            except updater.UpdateError as e:
                if w is not None:
                    w.show_error(str(e))
                return
            if w is not None:
                w.show_restarting()
            self.exe = exe                            # .app 경로는 그대로라 같은 실행 파일 경로가 새 앱을 가리킴
            self.restart_timer.start()
            return
        if self.dl_edition == updater.INSTALLED:
            self.setup = path                         # 설치판: 바꾸기는 설치 파일이 함
            if w is not None:
                w.show_restarting(installer=True)
            self.restart_timer.start()
            return
        try:
            updater.install(path, exe)
        except updater.UpdateError as e:
            updater.cleanup_old(exe)                  # 받은 .new 는 지움 (.old 는 되돌려졌으므로 없음)
            if w is not None:
                w.show_error(str(e))
            return
        if w is not None:
            w.show_restarting()
        self.exe = exe
        self.restart_timer.start()

    def restart(self):
        """다시 켜기 직전: 진행 중인 부스트의 남은 시간을 넘길 파일에 적고 다시 켭니다 (적지 못해도 업데이트는 계속).
        설치판이면 새 exe 대신 설치 파일을 띄웁니다 (run_installer)."""
        try:
            self.win.ctl.write_carry()
        except Exception:
            pass
        if self.setup:
            self.run_installer()
            return
        self.win.restart_for_update(self.exe)

    def run_installer(self):
        """설치판: 저장하고, 설치 파일을 조용히 띄우고, 이 프로그램을 끝냅니다. 띄우지 못하면 넘길 파일을 지우고 그대로 남습니다."""
        setup, self.setup = self.setup, ""
        self.win.ctl.save_now()
        try:
            updater.run_setup(setup)
        except updater.UpdateError as e:
            try:
                self.win.ctl.discard_carry()
            except Exception:
                pass
            updater.remove_file(setup)
            w = self.win.update_win
            if w is not None:
                w.show_error(str(e))
            return
        self.win.close()                              # 설치 파일이 이 프로세스가 끝나기를 기다렸다가 설치함


class UpdateWindow(PopupWindow):
    """새 버전 안내: 버전, 업데이트 노트(마크다운, 공지 창과 같은 모양), 진행 상황, [업데이트] / [나중에]"""

    def __init__(self, win, manager):
        super().__init__(win, "업데이트", "updatewin")
        self.mgr = manager
        self.info = None
        body = QWidget()
        body.setObjectName("clear")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(12, 4, 12, 12)
        bl.setSpacing(8)
        self.head = QLabel()
        self.head.setObjectName("rname")
        bl.addWidget(self.head)
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setFrameShape(QFrame.NoFrame)
        self.text.setFixedSize(POPUP_W - 24, UPDATE_NOTES_H)
        bl.addWidget(self.text)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(POPUP_W - 24)
        bl.addWidget(self.bar)
        self.msg = QLabel()
        self.msg.setObjectName("rdesc")
        self.msg.setWordWrap(True)
        self.msg.setFixedWidth(POPUP_W - 24)
        bl.addWidget(self.msg)
        row = QHBoxLayout()
        row.addStretch(1)
        self.later_btn = self._button("나중에", "ghost", self.on_later)
        self.go_btn = self._button("업데이트", "buy", self.on_go)
        row.addWidget(self.later_btn)
        row.addWidget(self.go_btn)
        bl.addLayout(row)
        self.outer.addWidget(body)

    @staticmethod
    def _button(text, obj, cb):
        b = QPushButton(text)
        b.setObjectName(obj)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(lambda _=False: cb())
        return b

    def show_info(self, info):
        self.info = info
        self.set_title(f"업데이트 - v{info['version']}")
        self.head.setText(f"새 버전 v{info['version']} 이 나왔어요 · 지금 v{VERSION}")
        notes = [(v, t or "(노트 없음)") for v, t in info.get("notes", [])]
        self.text.setMarkdown(notes_markdown(notes) if notes else "업데이트 노트가 없어요.")
        self.text.verticalScrollBar().setValue(0)
        self.bar.hide()
        self.go_btn.setText("업데이트")
        self.later_btn.setEnabled(True)
        if self.mgr.downloading:
            self.bar.show()
            self.msg.setText("받는 중...")
            self.go_btn.setEnabled(False)
            self.later_btn.setText("취소")
        elif updater.can_self_update() and info.get("edition") == updater.INSTALLED:
            self.msg.setText("업데이트를 누르면 설치 파일을 받아 조용히 설치한 뒤 다시 켜져요. 기록과 켜 둔 부스트는 그대로예요.")
            self.go_btn.setEnabled(True)
            self.later_btn.setText("나중에")
        elif updater.can_self_update():
            self.msg.setText("업데이트를 누르면 새 파일을 받아 바꾼 뒤 다시 켜져요. 기록과 켜 둔 부스트는 그대로예요.")
            self.go_btn.setEnabled(True)
            self.later_btn.setText("나중에")
        else:
            self.msg.setText("py로 실행 중이라 자동 업데이트는 앱에서만 돼요. 소스는 git pull 로 받아 주세요."
                             if sys.platform == "darwin" else
                             "py로 실행 중이라 자동 업데이트는 exe에서만 돼요. 소스는 git pull 로 받아 주세요.")
            self.go_btn.setEnabled(False)
            self.later_btn.setText("닫기")

    def on_go(self):
        if self.info is None:
            return
        self.go_btn.setEnabled(False)
        self.later_btn.setText("취소")
        self.bar.setRange(0, 0)                      # 크기를 알기 전에는 움직이는 막대
        self.bar.show()
        self.msg.setText("받는 중...")
        self.mgr.start_download(self.info)

    def on_later(self):
        if self.mgr.downloading:
            self.mgr.stop_download()
            self.msg.setText("멈추는 중...")
            return
        self.mgr.later(self.info)
        self.close()

    def show_progress(self, got, total):
        if total > 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(got * 1000 / total))
            self.msg.setText(f"받는 중... {_mb(got)} / {_mb(total)}")
        else:
            self.msg.setText(f"받는 중... {_mb(got)}")

    def show_error(self, text):
        self.bar.hide()
        self.msg.setText(text + " · 지금 버전은 그대로예요.")
        self.go_btn.setEnabled(updater.can_self_update())
        self.go_btn.setText("다시 시도")
        self.later_btn.setText("나중에")

    def show_restarting(self, installer=False):
        self.bar.setRange(0, 1000)
        self.bar.setValue(1000)
        self.msg.setText("받았어요. 설치한 뒤 다시 켜져요 (잠시 창이 사라져요)..." if installer else "바꿨어요. 다시 켜는 중...")
        self.later_btn.setEnabled(False)

    def closeEvent(self, e):
        if self.mgr.downloading:                       # 창을 닫으면 받기도 멈춤
            self.mgr.stop_download()
        super().closeEvent(e)
