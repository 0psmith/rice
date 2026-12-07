# 웹 버전 (폰에서 하기)

PC에서 키우던 농장을 폰 브라우저에서 보고, 상점·뽑기를 하고, 화면을 눌러 키웁니다. 같은 계정이면 PC와 같은 농장입니다. 설계와 이유는 [계획](plans/2026-12-05-웹-버전.md), [ADR 0005](adr/0005-웹-버전.md)에 있습니다.

## 쓰는 사람

- 주소: `https://ssalmeok.ndev.io.kr/` (GitHub Pages 커스텀 도메인. DNS `ssalmeok.ndev.io.kr` CNAME → `0psmith.github.io`, 예전 주소 `0psmith.github.io/rice/`는 이 주소로 넘어감). 로그인(Google·카카오·디스코드)하면 PC와 같은 농장이 보입니다.
- **홈 화면에 추가:** 아이폰 Safari는 공유 → "홈 화면에 추가", 안드로이드 Chrome은 메뉴 → "홈 화면에 추가"(또는 "앱 설치"). 아이콘으로 앱처럼 켜집니다.
  - 폰에서 처음 수확하면 탭 줄 위에 "홈 화면에 추가하면 앱처럼 바로 켜져요" 띠가 뜹니다. [닫기]를 누르면 7일 동안 안 뜨고, 설정 탭의 **앱으로 설치**에서는 늘 안내를 볼 수 있습니다. 이미 설치한 앱으로 켰으면 띠가 없고 설정에 "이미 앱으로 쓰고 있어요"가 보입니다.
  - 안드로이드 Chrome·삼성 인터넷이 설치를 허락하면(브라우저가 정함: 화면을 한 번 이상 누르고 30초쯤 본 뒤) 버튼이 **[앱으로 설치]** 가 되어 바로 설치 창이 뜹니다. 아니면 메뉴로 추가하는 방법을 보여 줍니다.
  - 카카오톡·인스타그램 같은 앱 안의 화면에서는 설치가 안 되므로 Safari·Chrome으로 여는 방법을 보여 줍니다(카카오톡은 [브라우저로 열기] 버튼, [주소 복사]).
- **키우기:** 화면을 누르면 PC의 키 입력 1번으로 칩니다. 키보드 입력칸은 없습니다.
- **바구니:** PC처럼 다 자란 작물을 수확하면(손·자동 수확) 코인이 아니라 바구니에 담기고, 팔아야 코인이 됩니다. 농장 탭 맨 위 바구니 막대(`30/100`)를 누르면 바구니가 열리고, [모두 팔기]로 담긴 작물을 한꺼번에 팝니다(PC의 [판매]와 같이 늘 일괄 판매, 작물별 판매 없음). 바구니가 꽉 차면 팔 때까지 수확되지 않습니다. 칸은 상점 > 기능의 "바구니 확장"으로 늘립니다.
- **흔들어!:** 들어오면 1~2분 안에, 그 뒤로는 3~5분마다 30초 동안 "흔들어!"가 뜹니다(뜰 때 진동이 되는 폰은 진동). 폰을 3번 흔들면 보석 1~2개를 받고, 3시간에 10개까지입니다(한국 시간 0·3·6…21시에 다시 참). 다른 앱을 보거나 화면을 꺼 둔 시간도 절반은 기다린 것으로 치지만, 그동안에는 뜨지 않고 돌아왔을 때 뜹니다. 흔들 수 없는 기기에서는 화면을 5번 눌러도 됩니다.
  - 아이폰은 설정에서 모션 센서 허용을 눌러야 합니다(처음 한 번 안내가 뜸). 흔들기는 HTTPS 주소에서만 됩니다.
  - 그 3시간에 몇 개 받았는지는 **이 브라우저에만** 기록됩니다. 브라우저 데이터를 지우면 한도가 다시 찹니다.
- **터치 보석:** 농장 화면을 50~150번(무작위) 누를 때마다 보석 1개를 받습니다(누른 자리에 '+1 💎'가 떠오름). 3시간에 30개까지이고(흔들어!와 같은 때 다시 참) 흔들어!와 따로 셉니다. 같은 폰·브라우저에서만 이어서 셉니다.
- **보석 한도 보기:** 농장 화면 맨 위의 보석을 누르면 이번 3시간에 터치·흔들기로 몇 개 받았는지(예: 터치 12 / 30 · 흔들기 4 / 10)와 다시 차기까지 남은 시간이 잠깐 보입니다.
- **PC와 같이 켤 때:** 다른 기기가 2분 안에 기록을 올렸으면 폰은 "같이 치는 기기"가 되어 누른 횟수와 흔들기 보석만 보냅니다(PC가 주 기기). 같이 치는 동안 상점·뽑기는 막히고 [여기를 주 기기로]가 뜹니다.
  - 업데이트하지 않은 PC가 주 기기면 흔들기 보석은 그 PC가 업데이트한 뒤에 들어갑니다.
- **스킨·글꼴·켜 둔 동물은 PC와 같이 바뀝니다**(농장 기록의 값을 그대로 씀). 설정 탭에는 가진 스킨·글꼴만 보입니다(사는 것은 상점의 색상·배경·글꼴 탭). 산 부스트는 농장 기록에 끝나는 시각이 적혀 웹을 닫았다 열어도, PC로 넘어가도 남은 시간만큼 이어집니다(이슈 #179).
- 새 버전이 나오면 "새 버전이 있어요 [새로 고침]"이 뜹니다. 웹 버전은 늘 PC 버전과 같습니다.
- 못 하는 것: 계정 관리, 친구 추가, 관리자 기능, 오락실, 공지 창, 내보내기·가져오기, 로그인 없이 하기.

## 만드는 사람

폴더 `web/`(Vite + TypeScript, 프레임워크 없음). 숫자·표는 파이썬이 원본이고 웹은 뽑아 낸 JSON만 읽습니다.

```powershell
cd web
npm ci                  # 설치 (Node 24 이상)
npm run dev             # 개발 서버 http://localhost:5173/ (?demo=... 로 가짜 서버 화면)
npm run typecheck       # 타입 점검
npm test                # 테스트 (파이썬 정답 파일과 같은지 포함)
npm run build           # web/dist/ 만들기 (resources/ 의 그림·글꼴은 dist/res/ 로 복사됨)
npm run shots           # 폰 크기 화면 그림을 .ai/ 에 저장 (Playwright, 자동 점검에는 안 들어감)
```

- 파이썬에서 뽑는 파일(손으로 고치지 않음, 규칙·숫자를 바꾸면 다시 돌림):
  ```powershell
  uv run python scripts/export_web_data.py     # web/src/data/game-data.json (숫자·표·버전·서버 주소)
  uv run python scripts/web_golden.py          # web/test/golden/*.json (Game 규칙 정답)
  uv run python scripts/web_view_golden.py     # web/test/golden_view/*.json (view/ 계산 정답)
  ```
  `uv run python scripts/check.py`가 세 파일이 최신인지 확인합니다(Node가 있으면 `npm run typecheck`·`npm test`도 돌림. `SSALMEOK_SKIP_WEB=1`이면 그것만 건너뜀).
- **앱으로 설치 안내**(이슈 #66): 규칙(기기·앱 안 브라우저·설치한 앱인지 알아보기, 첫 수확 뒤 띠, 7일 쉬기 `ssalmeok.install.v1`, 밖으로 여는 주소)은 `web/src/app/install.ts`(테스트 `test/install.test.ts`), 화면은 `web/src/ui/install.ts`, 첫 수확 알림은 `Session.onHarvest`입니다.
  - 밖으로 여는 주소: 카카오톡 `kakaotalk://web/openExternal?url=<주소>`, 라인 `?openExternalBrowser=1`, 그 밖의 안드로이드 앱 안은 `intent://<호스트·경로>#Intent;scheme=https;package=com.android.chrome;end`. iOS의 다른 앱 안 브라우저는 바로 여는 방법이 없어 안내 글과 주소 복사만 있습니다.
  - **서비스 워커는 쓰지 않습니다.** 지금 Chrome 설치 조건(HTTPS, manifest의 이름·192/512 아이콘·`start_url`·`display`, 사용자가 누르고 머문 시간)에 서비스 워커가 없고, 캐시가 `version.json`·새 버전 화면을 막을 위험만 생기기 때문입니다. 삼성 인터넷 등이 설치 창을 주지 않으면 메뉴 안내로 갑니다.
  - 아이콘: `public/apple-touch-icon.png`(180), `public/icon-maskable-{192,512}.png`(Android가 둥글게 잘라도 남게 가운데 80% 안). PC 아이콘 `resources/icon.ico`의 도트를 정수 배로 키워 만듭니다: `uv run --with pillow python web/scripts/make_icons.py`.
  - 화면 그림: `npm run shots`의 `e2e/install.spec.ts`(아이폰 Safari 띠·안내, 안드로이드 Chrome 설치 창·메뉴 안내, 카카오톡 안내, 설치한 앱). 진짜 폰 설치는 Playwright로 확인할 수 없어 사람이 확인합니다.
- **실시간 초인종**(이슈 #72, [ADR 0006](adr/0006-실시간-연결.md)): `src/net/live.ts`가 supabase-js 채널(`policy`, 비공개 `user:<내 id>` + Presence 키 = 기기 id)을 얇게 감싼 `LiveTransport`이고, `src/ui/app.ts`의 `startApp`이 만들어 `Session`을 거쳐 `Online`(`src/app/online.ts`)과 `PolicySync`(`src/app/policySync.ts`)에 넘깁니다.
  - 같이 치는 웹은 `saves` 바뀜 → 곧 서버 기록으로 맞춤, 주 기기 웹은 `press_inbox` 바뀜 → 곧 우편함 읽기(주 기기는 `saves`를 듣지 않음). `policy` 알림 → 0~8초 뒤 정책 번호 확인.
  - 채널에 들어가 있는 동안 주기 조회는 늘어납니다(맞춤·우편함 2분, 정책 번호 10분). `subscribe` 상태가 `SUBSCRIBED`가 아니면(오류·시간 초과·끊김) 예전 간격 그대로이고, 다시 들어가면 한 번 읽어 메웁니다. 알림 내용은 믿지 않고 REST로 다시 읽습니다.
  - 알림은 `src/app/scheduler.ts`의 `Bell`로 모아 한 번 합니다. 토큰(로그인·새로 받기·로그아웃)은 supabase-js가 Realtime에 알아서 넣습니다. 멈추면(`Session.stop`) 채널에서 나오고 연결을 닫습니다.
  - 웹에는 우편함이 없어 `mail`은 듣지 않습니다. 시험은 가짜 통로 `test/fakeLive.ts`(`test/online.test.ts`, `test/policySync.test.ts`의 "실시간 초인종").
- **플레이 기록**(이슈 #75, PC 설계 [플레이 기록](plans/2026-12-06-플레이-기록.md)): 로그인한 주 기기(같이 치는 기기가 아님, 맞추는 탭)에서 한 뽑기·구매·판매·중복 교환·서버 기록 받기·시즌 초기화를 서버 `log_events`로 남깁니다. 관리 창 기록 탭에는 기기 이름 '폰 (웹)'(`report_device`)으로 보입니다.
  - 줄 만들기·검사·보내기는 `src/net/gameLog.ts`(파이썬 `net/game_log.py`와 같음, 정답 `test/golden_view/game_log.json`, 숫자는 `game-data.json`의 `game_log`), 언제 모으고 보내는지는 `src/app/gameLog.ts`의 `PlayLog`(파이썬 `ui/game_log.py`)입니다. 화면은 `Session`의 `buy`·`pull`·`sell`·`sellAll`·`exchange`를 부르고, 서버 기록 받기는 `Online.applySynced`가 남깁니다.
  - 모으면 바로 보내고, 켠 지 1분 뒤·5분마다 남은 줄을 보냅니다. 못 보낸 줄은 localStorage `ssalmeok:game_log`에 사용자(uid)별로 둡니다(1000줄, 글자 40만 자까지. 넘으면 오래된 것부터). `log_events`가 없는 서버면 그 페이지에서는 더 보내지 않습니다. 시험은 `test/gameLog.test.ts`(가짜 서버의 `log_events`).
- 흔들기 숫자는 `src/ssalmeok/core/balance/shake.py`에서 바꾸고 `export_web_data.py`를 다시 돌립니다.
- 배포: 새 버전 게시(태그) 때 자동 빌드의 `web` job이 빌드한 결과를 `deploy-web` job이 GitHub Pages에 올립니다(PC 릴리스가 성공한 뒤). 절차는 [release.md](release.md), 서버 쪽은 [online-setup.md](online-setup.md).
- 서버 칸(`press_inbox.gems`, `saves.absorbed_gems`, `push_presses(p_gems)`)은 마이그레이션 `20261220000000_inbox_gems.sql`이고, 점검은 `supabase/tests/19_inbox_gems.test.sql`입니다.

## 처음 한 번 해야 하는 설정 (저장소 주인)

1. 서버 마이그레이션 적용 + pgTAP 점검: [online-setup.md](online-setup.md)의 1절과 "웹 버전 서버 설정".
2. Supabase Auth Redirect URLs에 `https://ssalmeok.ndev.io.kr/`와 `http://localhost:5173/` 추가(2026-12-06 함): [online-setup.md](online-setup.md) 4절.
3. GitHub 저장소 Settings → Pages → Source를 **GitHub Actions**로 바꾸기. 안 하면 `deploy-web` job이 실패합니다. Custom domain은 `ssalmeok.ndev.io.kr`, Enforce HTTPS 켬(2026-12-06 함. Actions로 배포하므로 `CNAME` 파일은 필요 없음)
4. `github-pages` 환경의 배포 규칙도 한 번 고칩니다. 자동으로 만들어지는 이 환경은 **기본 브랜치(master)에서 도는 배포만** 허용하는데, `deploy-web`은 `v*` 태그에서 돌아서 그대로면 배포가 거절됩니다. Settings → Environments → `github-pages` → Deployment branches and tags에서 **Add deployment branch or tag rule**로 종류 Tag, 이름 `v*`를 추가합니다(2026-12-06 함). (환경은 첫 `deploy-web` 실행 때 만들어지므로 목록에 없으면 먼저 Settings → Environments에서 `github-pages`를 만들어도 됩니다. 규칙이 맞는지는 처음 게시하는 태그에서 `deploy-web`이 통과하는지로 확인합니다. 거절되면 Actions 화면의 오류 글에 이 규칙을 보라고 나옵니다.)
