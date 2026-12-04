"""macOS 전용 부분 (sys.platform == "darwin" 일 때만 씀). Windows 쪽 같은 일은 한 단계 위의 platform/ 모듈이 합니다.
- events.py       키·클릭 이벤트 고르기 (순수 계산, Qt·pyobjc 없음)
- keys.py         Quartz 이벤트 탭으로 키 누른 횟수 세기 (Windows keys.KeyPoller 와 같은 모양)
- permission.py   입력 모니터링 권한 확인·요청
- single.py       한 번만 실행 (QLockFile) + 이미 켜진 창 부르기 (QLocalServer)
- launch_agent.py 로그인 시 자동 실행 (~/Library/LaunchAgents 의 plist)
- windows.py      투명 창을 모든 데스크톱(Spaces)에 보이게
pyobjc(Quartz, objc)는 함수 안에서만 import 합니다. 그래서 Windows 에서도 이 패키지의 모든 모듈을 import 할 수 있고
(scripts/check.py 가 모든 모듈을 import 해 봄), Windows 에는 pyobjc 가 설치되지도 않습니다."""
