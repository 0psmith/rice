# 온라인 기능 설정 안내 (Supabase)

쌀먹의 로그인, 기록 공유, 친구·순위, 서버 펫은 **Supabase**라는 무료 서버 서비스를 씁니다. 이 문서는 주인이 Supabase 웹사이트에서 한 번만 해 두면 되는 설정을 순서대로 적은 것입니다.

- 설계와 이유: [ADR 0004](adr/0004-온라인-Supabase.md)
- 서버 쪽 파일: `supabase/` 폴더
  - `migrations/`: 표와 권한을 만드는 SQL
  - `functions/`: 계정 삭제·정리·합치기 함수
  - `tests/`: 자동 점검

> **절대 지킬 것:** Supabase 화면에는 키가 두 종류 있습니다.
> - `sb_publishable_…`(공개 키): 앱에 넣어도 됩니다.
> - `sb_secret_…`(비밀 키), 예전 이름 `service_role`: 누구에게도 알려 주지 말고, 파일·채팅·GitHub 어디에도 붙여 넣지 마세요. 이 키가 있으면 모든 기록을 지울 수 있습니다.
> 서버 함수는 비밀 키를 Supabase가 알아서 넣어 주므로, 직접 넣을 일이 없습니다.

## 0. 준비

- Supabase 계정과 프로젝트(지역: 서울). 프로젝트 주소는 `https://<프로젝트-id>.supabase.co` 모양입니다.
  - 지금 프로젝트의 id는 `qepvhfqbvqljtemtwfpv`입니다.
  - 아래에 `<프로젝트-id>`가 나오면 이 값으로 바꿔 읽으세요.
- 2번(서버 함수 올리기)에는 이 PC에 **Node.js**가 있어야 합니다(`npx` 명령을 씀). 1번은 웹사이트에서만 해도 됩니다.

## 1. 표와 권한 만들기 (한 번만)

둘 중 편한 방법 하나를 고르세요.

### 방법 A: 웹사이트에 붙여 넣기 (가장 쉬움)

1. Supabase 대시보드에서 프로젝트를 엽니다. 왼쪽 메뉴에서 **SQL Editor**를 엽니다.
2. **New query**를 누릅니다.
3. 저장소의 `supabase/migrations/20261204000000_init.sql` 내용을 **처음부터 끝까지 모두** 복사해 붙여 넣습니다.
4. **Run**을 누릅니다. 아래에 `Success. No rows returned`가 나오면 됩니다.
5. `migrations` 폴더의 나머지 파일도 **이름 순서대로** 하나씩 3~4번처럼 실행합니다(새 query에 붙여 넣고 Run).
   - `20261205000000_save_version_guard.sql`: 더 새 버전 기록 보호
   - `20261206000000_press_inbox.sql`: 여러 기기에서 같이 치기. **2.5.0을 게시하기 전에** 실행해야 합니다. 없으면 2.5.0 앱이 서버 기록을 올리지 못합니다(`absorbed` 열이 없음).
   - `20261220000000_inbox_gems.sql`: 우편함에 흔들기 보석 칸(웹 버전). **웹 버전을 게시하기 전에** 올려야 합니다. 없어도 PC 앱은 그대로 돌아가지만, 폰에서 흔들어 얻은 보석이 주 기기로 가지 않습니다.
   - `20261221000000_arcade_top_per_user.sql`: 관리 창 오락실 탭의 상위 판을 사람마다 최고 판만(이슈 #33). `admin_arcade_top(text)`를 지우고 `admin_arcade_top(text, boolean default false)`로 다시 만들므로 예전 앱의 호출(`p_game`만)은 그대로 모든 판을 받습니다. 올리기 전에는 새 앱이 404를 받고 예전 호출로 모든 판을 받아 앱에서 사람마다 첫 판만 남깁니다(10판 안에서만 고르므로 사람 수가 10보다 적을 수 있음).
   - `20261222000000_mail.sql`: 운영 우편(이슈 #69, `docs/plans/2026-12-06-운영-우편.md`). 표 `mail`·`mail_box`와 `mail_inbox`, `mail_claim`, 관리 `admin_mail_recipients`, `admin_send_mail`, `admin_mail_list`를 새로 만들고, 있던 함수·표는 바꾸지 않습니다. **2026-12-06 실제 서버에 적용함**(주인 승인, `db push`로 셋을 함께). 이 함수가 없는 서버면 새 앱이 `mail_inbox` 404를 받고 예전처럼 오락실 우편만 보이며, 관리 창 우편 탭은 보내기에서 오류가 납니다.
   - `20261223000000_game_log.sql`: 플레이 기록(이슈 #71, `docs/plans/2026-12-06-플레이-기록.md`). 표 `game_log`와 `log_events`(로그인한 사람이 자기 뽑기·구매·판매·우편·오락실 보석·기록이 바뀐 일을 보냄), 관리 `admin_game_log`(닉네임·종류로 최근 기록 보기)를 새로 만들고, 있던 함수·표는 바꾸지 않습니다. **2026-12-06 실제 서버에 적용함**. 이 함수가 없는 서버면 새 앱이 `log_events` 404를 받으면 줄을 파일에 모아 두고 그 실행에서는 더 보내지 않으며(게임에는 영향 없음), 관리 창 기록 탭은 오류가 납니다.
   - `20261224000000_realtime.sql`: 실시간 알림 기반(이슈 #72, `docs/adr/0006-실시간-연결.md`). `saves`·`press_inbox`를 `supabase_realtime` publication에 넣고(표 권한은 그대로), `realtime.messages`에 비공개 채널 정책 셋(`user:<내 id>` 받기·Presence, `policy` 받기)을 만들고, 정책 번호·오락실 우편·운영 우편이 생기면 알림을 보내는 트리거(`policy_head_ring`, `arcade_inbox_ring`, `mail_box_ring`)를 더합니다. **`20261222000000_mail.sql` 뒤에** 올려야 합니다(`mail_box`에 트리거를 걺). **2026-12-06 실제 서버에 적용함** (mail 뒤 순서대로). 게시할 때 대시보드 Realtime 설정의 **Allow public access**를 끌지 정합니다(ADR 0006 "보안").
   - `20261225000000_my_game_log.sql`: 내 플레이 기록 보기(이슈 #110, 뽑기 창 '이력' 탭). `my_game_log`(로그인한 사람 자기 줄만, 종류·쪽 나누기)와 색인 `game_log_user_kind_idx`를 더하고, 있던 함수·표는 바꾸지 않습니다. **`20261223000000_game_log.sql` 뒤에** 올려야 합니다. **2026-12-07 실제 서버에 올림**(2.11.0 게시 때 `db push`). 올리기 전에는 새 앱이 `my_game_log` 404를 받고 이력 탭이 조용히 이 컴퓨터 기록(`gacha_history.json`)을 보여 줍니다.
   - `20261226000000_welcome_mail.sql`: 환영 우편(이슈 #112). 표 `private.mail_welcome`(새 계정에 넣을 우편 목록)을 만들고, 보낸 관리자 없는(`created_by` null) 전체 우편 '달팽이 선물'(물건 `animal` `snail` 1마리, 기한 없음)을 **지금 프로필이 있는 계정마다** 넣고, 새 프로필이 생기면 같은 우편을 넣는 트리거 `profiles_welcome_mail`을 더합니다. `mail_inbox`를 다시 만들어 운영 우편 줄에 `sender`(서버가 보낸 우편이면 `'SYSTEM'`, 관리자 우편이면 null) 칸만 더합니다(예전 앱은 이 칸을 버리고 보통 운영 우편으로 받음). **`20261222000000_mail.sql` 뒤에** 올려야 합니다. **2026-12-07 실제 서버에 올림**(2.11.0 게시 때 `db push`). 올리는 순간 우편이 나가므로, 달팽이 펫이 서버 `pets` 표에서 숨김(`hidden`)이면 먼저 콘텐츠 관리 창 펫 탭에서 [다시 보이기]를 합니다(숨겨도 받는 데는 문제없지만 뽑기에는 나오지 않음).
   - `20261227000000_whack_points.sql`: 두더지 잡기 기본 점수 10 → 30(이슈 #122). `private.arcade_check_whack`의 점수 상한만 3배로 넓힙니다(예전 앱의 점수도 그대로 받음). **새 앱보다 먼저** 올려야 합니다(안 올린 서버는 새 앱의 높은 점수를 `score`로 거절해 보석·순위가 없음). **2026-12-07 실제 서버에 올림**(2.11.0 게시 때 `db push`).
   - `20261228000000_clear_flag_dev.sql`: 관리 창 [풀기](`admin_clear_flag`)가 `saves.farm`의 `dev` 표시도 지움(이슈 #131). 안 지우면 `debug`·`edited` 표시가 남은 기록이 다음 올리기에서 다시 표시됨. 점검은 `supabase/tests/11_admin.test.sql`. 아직 서버에 올리지 않음(2.11.1 게시 때 `db push`).
   - `20261230000000_showcase.sql`: 마이페이지 대표 작물·동물(이슈 #156). 표 `showcase`(사람마다 대표 작물 하나·대표 동물 5마리까지)와 `set_showcase`, `my_showcase`를 새로 만들고, `friend_farm`을 다시 만들어 `animals`를 대표 동물(없으면 앞의 5마리)로 줄이고 `showcase` 칸을 더합니다(돌려주는 모양은 같아 예전 앱도 그대로 읽음). 아직 서버에 올리지 않음(게시 때 `db push`). 올리기 전에는 새 앱의 마이페이지가 `my_showcase` 404를 받고 대표 고르기만 조용히 꺼집니다.
   - 오류가 나면 아무것도 바뀌지 않은 상태입니다. 오류 글을 그대로 개발 담당에게 보여 주세요.
   - 같은 파일을 두 번 실행하면 "already exists" 오류가 납니다. 이미 된 것이니 걱정하지 않아도 됩니다.

### 방법 B: 명령으로 올리기

프로젝트 폴더에서 PowerShell을 열고 차례로 실행합니다.

```powershell
npx supabase login                                      # 브라우저가 열리면 Supabase 로그인
npx supabase link --project-ref <프로젝트-id>            # 데이터베이스 비밀번호를 물으면 입력
npx supabase db push                                    # migrations 폴더의 SQL을 올림
```

나중에 `migrations` 폴더에 새 파일이 생기면 `npx supabase db push`만 다시 하면 됩니다.

> **다음 새 버전을 게시하기 전에** `20261207000000_macro_guard.sql`(매크로 막기)과 `20261207000001_devices.sql`(기기 버전 기록)을 실제 서버에 올려야 합니다(방법 A의 5번, 또는 `npx supabase db push`).
> (2026-12-04: 이 둘과 `20261208000000_period_stats.sql`(일·주·월 순위 하루 칸), `20261209000000_min_version.sql`(최소 버전 막기), `20261210000000_tamper_guard.sql`(기록 변조 막기), `20261211000000_admin.sql`(관리자·배율·시즌·의심 풀기), `20261212000000_content.sql`(서버 콘텐츠)은 실제 서버에 적용했습니다. `20261213000000_press_rate.sql`(매크로 막기 초당 90)과 `20261214000000_policy.sql`(정책 예약 적용, 펫 담당 권한 없앰)은 아직 적용 여부를 확인해야 합니다.)
> (2026-12-05: `20261217000000_notice.sql`(서버 공지, 관리 창 공지 탭)이 새로 생겼습니다. 올리기 전에는 관리 창 공지 탭이 "서버에 아직 공지 기능이 없어요"를 보이고, 앱은 앱에 들어 있는 공지를 보여 줍니다.)
> (2026-12-05: `20261218000000_arcade_podium.sql`(오락실 주간 보상 1~3등, 지난 주 1~3등, 우편함)이 새로 생겼습니다. 올리기 전에 실제 서버의 오락실 설정(`app_config` 'arcade'의 `weekly_bonus`)을 확인합니다(1등 보상이 30보다 작으면 2·3등을 그 아래로 맞춤). 올리기 전에는 새 앱의 우편함이 예전 `arcade_inbox`로 받을 우편만 보여 주고, 명예의 전당의 지난 주 칸은 비어 있습니다.)
> (2026-12-06: 웹 버전의 `20261220000000_inbox_gems.sql`(우편함 흔들기 보석 칸)은 처음에 `20261217000000`이었으나 서버 공지(`20261217000000_notice.sql`)와, 그다음 `20261219000000`이었으나 두더지 잡기(`20261219000000_arcade_whack.sql`)와 번호가 겹쳐 두 번 바꿨습니다. **예전 번호로 이미 올린 서버라면 "already exists" 오류보다 더 위험한 일이 생깁니다.** 서버에 그 번호가 "적용됨"으로 기록돼 있어서 `npx supabase db push`가 같은 번호의 서버 공지나 두더지 잡기 파일을 **조용히 건너뜁니다.** 아래 "웹 버전 서버 설정"의 3번을 따릅니다. 예전 번호로 올린 적이 없으면 아무것도 할 필요 없습니다.)
> (2026-12-06, 2.9.0 게시 전: `20261217000000_notice.sql`, `20261218000000_arcade_podium.sql`, `20261219000000_arcade_whack.sql`, `20261220000000_inbox_gems.sql`, `20261221000000_arcade_top_per_user.sql`을 실제 서버에 적용했습니다. inbox_gems를 예전 번호로 올린 적이 없어 `migration repair`는 하지 않았습니다. `migration list`에서 19개 모두 Remote가 있습니다.)
> (2026-12-06, 2.9.0 게시 뒤: 바구니 결정 D9에 따라 `app_config`의 `min_app_version`을 `2.9.0`으로 올렸습니다. 2.9.0보다 낮은 앱은 온라인 기록 올리기가 막히고 업데이트 안내를 봅니다.)
> (2026-12-08, 2.13.0 게시: 태그 직전에 `20261229000000_level_design_v2.sql`, `20261230000000_showcase.sql`, `20261231000000_quests.sql`, `20261231000001_arcade_no_gems.sql`, `20261231000002_prestige.sql`, `20261231000003_drop_old_crop_row.sql`을 실제 서버에 적용했습니다(로컬 pgTAP 955개 통과 뒤). 빌드가 끝난 뒤 `app_config`의 `min_app_version`을 `2.9.0`에서 `2.13.0`으로 올렸습니다(예전 앱이 `life`·`table`·`quest`·`rent`·`prestige` 칸을 지우지 않게). 이 PC는 IPv6가 안 돼 `--db-url`로 IPv4 세션 풀러(`aws-1-ap-northeast-2.pooler.supabase.com:5432`, 사용자 `postgres.<프로젝트-id>`)를 썼습니다.)
> (2026-12-12: `20270101000000_full_reset.sql`(관리자 전체 초기화 `admin_full_reset`, 예전 `admin_start_season` 지움, 이슈 #219)이 새로 생겼습니다. 이 마이그레이션은 **올리기만 해서는 아무 기록도 바꾸지 않고**, 관리 창 초기화 탭에서 [전체 초기화]를 눌렀을 때만 모든 기록을 새 농장으로 바꿉니다. 이 기능이 든 앱을 게시하기 전에 올립니다. 올리면 예전 관리 창의 시즌 탭 [새 시즌 시작]은 함수를 찾지 못한다는 오류를 보입니다.)
> (2026-12-13: `20270101000020_friend_card.sql`(친구 농장 카드, 이슈 #210)이 새로 생겼습니다. `friend_farm`이 `keys_all`·`clicks_all`(평생 타자·클릭, 이제 친구에게 보임)과 `crop_count`·`skin_count`·`effect_count`를 더 돌려줍니다. 예전 칸은 그대로라 예전 앱도 그대로 읽습니다. 다음 게시 때 올립니다. 올리기 전에는 새 앱의 친구 농장 보기가 예전 요약 카드로 보입니다.)
> (2026-12-13, 주인 지시로 실제 서버에서 직접 정리: ① 서버 콘텐츠 `crop/sweetpotato` 행(예전 v2 레벨표 50줄, 고구마만 50레벨까지 오르던 원인)을 지우고 정책 번호를 218 → 219로 올렸습니다. `20261231000004_drop_sweetpotato_again.sql`과 같은 SQL이라 다음 `db push` 때 그 파일은 지울 것이 없이 정책 번호만 올립니다. ② 12월 8일(한국 시간)에 보낸 운영 우편 7통(번호 10~16, 이슈 #221)과 받은 기록을 지웠습니다. 이미 받은 보상은 되돌리지 않았습니다. `SUPABASE_ACCESS_TOKEN`이 401로 거절돼 둘 다 DB 비밀번호로 IPv4 세션 풀러에 붙어 `npx supabase db query --remote=<db-url>`로 했습니다. 지우기 전 행은 따로 백업해 두었습니다.)
> (2026-12-13, 2.14.0 게시: 태그 직전에 `20261231000004_drop_sweetpotato_again.sql`, `20261231000005_drop_lantern_boats.sql`, `20261231000010_quest_stage.sql`, `20270101000000_full_reset.sql`, `20270101000001_good_stamp_thumb.sql`, `20270101000010_level_design_v3.sql`, `20270101000020_friend_card.sql`, `20270101000030_frame.sql`, `20270101000040_quest_items.sql`을 실제 서버에 적용했습니다(로컬 pgTAP 1,123개 통과 뒤, 새로 만든 프로젝트 한정 access token으로 `db push`). 고구마 행은 이미 직접 지운 뒤라 `000004`는 정책 번호만 올렸습니다. `min_app_version`은 아직 2.13.0이고, 관리 창 초기화 탭에서 [전체 초기화]를 하면 그때 앱 버전(2.14.0)으로 오릅니다.)
> (2026-12-13, 2.14.0 게시 뒤 주인 지시로 전체 초기화: 주인 계정으로 `admin_full_reset('전체 초기화', '2.14.0')`을 불렀습니다(관리 창과 같은 호출, DB 비밀번호 접속에서 그 계정의 JWT 클레임을 넣은 한 트랜잭션). 결과는 초기화 번호 2, 기록 9개 보관·새 농장, 환영 우편 9통이고 `min_app_version`이 2.13.0에서 2.14.0으로 올랐습니다. 켜 있던 2.14.0 앱 7대는 몇 초 안에 새 농장을 받아 주 기기가 됐습니다.)
> (2026-12-13, 몇 분 뒤 주인 지시로 전체 초기화를 되돌림: 초기화 직전에 받아 둔 `saves` 9줄로 농장·총 입력·레벨을 되살렸습니다. 켜 있는 앱이 스스로 받게 하려고 초기화 번호 3(`seasons` 이름 '복구 3')을 새로 만들고 되살린 기록의 번호를 3으로, 주 기기는 비웠습니다(앱은 지난 번호의 이 컴퓨터 기록보다 지금 번호의 서버 기록을 받음, 이때 초기화 안내 상자가 한 번 뜸). 같이 치기 반영 위치는 비웠습니다. 이미 달팽이가 있는 사람의 새 환영 우편(안 받은 것 5통)은 지웠습니다. **되살리지 못한 것**(백업 없음, 무료 요금제라 Supabase 백업도 없음): 도전과제·일일 퀘스트 받은 기록(그래서 지난 단계를 다시 받을 수 있음, 주인 결정으로 그대로 둠), 기간 순위(`stats_daily`), 대표 작물·동물, 이번 주 오락실 판·순위, 운영 우편과 받은 기록. `min_app_version`은 2.14.0 그대로입니다.)
> (2026-12-15, 2.14.1 게시: 태그 직전에 `20270101000050_achievement_cleanup.sql`(도전과제 순서·이름·보상 정리, 레벨 달성·작물 레벨업 숨김, 작물 모으기 진행도에서 처음 작물 빼기)을 실제 서버에 적용했습니다(로컬 pgTAP 1,130개 통과 뒤 `db push --linked`). 저장돼 있던 도전과제 설정도 새 기본값으로 바뀌었고, 관리자가 붙인 보상 물건만 남겼습니다.)
> (2026-12-17, 2.15.0 게시(Mac 빌드가 실패해 릴리스는 2.15.1로 냄): 태그 직전에 `20270101000060_collect_sets.sql`(세트 도전과제), `20270101000070_frame_thumb.sql`(테두리 도감 그림 칸), `20270101000080_arcade_night_farm.sql`(오락실 밤의 농장 지키기 점수 확인·설정)을 실제 서버에 적용했습니다(`db push --remote`, 올린 뒤 `migration list --remote`에 빈 줄 없음). 로컬 pgTAP은 1,211개 중 1,210개 통과이고, 실패한 `25_welcome_mail` 5번은 로컬 DB에서 시험 계정을 지워 받는 사람 수만 남은 탓입니다. 2.14.1 이하 앱은 도감 그림이 있는 테두리를 숨기고 여러 줄 시트를 받지 못하므로, 이런 콘텐츠는 `min_app_version`을 2.15.0으로 올린 뒤에 등록합니다(이 기록을 쓸 때는 아직 올리지 않음).)
> (2026-12-20, 2.16.0 게시: 태그 직전에 `20270101000090_pet_size.sql`(펫 출력 크기 `pets.size` 64/96/128), `20270101000091_top_farm.sql`(`friend_farm`이 친구가 아니어도 전체 순위 1~5위면 허용, `private.in_top_ranks`), `20270101000092_arcade_day_field.sql`(오락실 낮의 들판 지키기 점수 확인·설정 `swarm_kps`)을 실제 서버에 적용했습니다(`db push --remote --yes`, 올린 뒤 `migration list --remote`에 빈 줄 없음). 낮의 들판 마이그레이션은 처음에 `…090`이었으나 펫 크기와 번호가 겹쳐 머지 전에 `…092`로 바꿨습니다. 실제 서버에는 `…092`로만 올라갔으므로 `migration repair`는 필요 없지만, 예전 번호로 올린 로컬 DB는 `…092`가 '이미 있음'으로 실패하니 로컬을 다시 만듭니다(`supabase db reset`).)
> (2026-12-21, 2.17.0 게시: 태그 직전에 `20270101000093_day_field_endless.sql`(낮의 들판 끝없는 판 점수 확인, 예전 식은 `private.arcade_check_day_field_v1`, `app_config.day_field_endless_from` = 2.17.0)을 실제 서버에 적용했습니다(`db push --remote --yes`, 올린 뒤 `migration list --remote`에 빈 줄 없음). `min_app_version`은 아직 올리지 않았으므로 2.16.0 앱의 낮의 들판 판(`clear` 칸)은 예전 식으로 계속 받습니다. `min_app_version`을 2.17.0으로 올리면 예전 판도 저절로 거절됩니다.)
> (2026-12-24, 2.18.0 게시: 태그 직전에 `20270101000094_arcade_garden.sql`(오락실 또르르 텃밭 점수 확인·설정 `max_dps`)을 실제 서버에 적용했습니다(`db push --remote --yes`, 올린 뒤 `migration list --remote`에 빈 줄 없음).)
> (2026-12-28, 2.19.0 게시: 태그 직전에 `20270101000095_arcade_crate.sql`(오락실 딱 열 상자 점수 확인·설정 `max_bps`)을 실제 서버에 적용했습니다(`db push --remote --yes`, 올린 뒤 `migration list --remote`에 빈 줄 없음, 다른 오락실 설정 값은 그대로). 앱에서 뺀 단어 소나기(`word_rain`)는 예전 앱의 판과 마지막 주 정산을 위해 서버에 남아 있고, 게시하고 2주쯤 뒤 따로 뺍니다.)
> 올리지 않아도 앱은 그대로 돌아가지만, 서버의 매크로 판단이 예전 기준(초당 50)으로 남고 하루 상한이 없으며, 기기 버전은 기록되지 않습니다(앱은 실패를 조용히 넘김).

## 2. 서버 함수 올리기 (계정 삭제·정리·합치기)

프로젝트 폴더에서 실행합니다. 1번 방법 B를 했다면 `login`과 `link`는 이미 된 상태입니다.

```powershell
npx supabase login
npx supabase functions deploy account-delete --no-verify-jwt --project-ref <프로젝트-id>
npx supabase functions deploy account-cleanup-new --no-verify-jwt --project-ref <프로젝트-id>
npx supabase functions deploy account-merge --no-verify-jwt --project-ref <프로젝트-id>
```

- `--no-verify-jwt`는 빼면 안 됩니다. 새 방식의 키(`sb_publishable_…`)를 쓰는 앱 요청을 Supabase 입구가 막아 버리기 때문입니다.
  - 로그인 확인은 함수 안에서 직접 합니다.
- 비밀 키를 따로 넣을 필요는 없습니다(Supabase가 함수에 자동으로 넣어 줌).
- 확인: 대시보드 왼쪽 **Edge Functions**에 함수 세 개가 보이면 됩니다.

## 3. 로그인 방법 켜기 (Google, 카카오, 디스코드)

먼저 Supabase의 **콜백 주소**를 적어 둡니다. 두 서비스 모두 이 주소를 넣어야 합니다.

```
https://<프로젝트-id>.supabase.co/auth/v1/callback
```

(대시보드 **Authentication → Sign In / Providers**에서 Google이나 Kakao를 펼치면 "Callback URL"로도 보입니다.)

### Google

1. [Google Cloud 콘솔](https://console.cloud.google.com/)에서 프로젝트를 하나 만듭니다(이름 예: 쌀먹).
2. **Google 인증 플랫폼(Google Auth Platform)**으로 갑니다.
   - **브랜딩**: 앱 이름(쌀먹), 지원 이메일을 적습니다.
   - **대상**: "외부"로 정합니다.
     - 친구들이 바로 쓰려면 "프로덕션으로 게시"를 누릅니다.
     - 테스트 상태로 두면, 테스트 사용자로 등록한 사람만 로그인할 수 있습니다.
   - **데이터 액세스**: 범위에 `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile`이 있는지 봅니다. 기본으로 있으면 그대로 둡니다.
3. **클라이언트 → 클라이언트 만들기**를 누릅니다.
   - 애플리케이션 유형은 **웹 애플리케이션**입니다(데스크톱 앱이 아닙니다).
   - **승인된 리디렉션 URI**에 위의 콜백 주소를 넣고 만듭니다.
4. 나오는 **클라이언트 ID**와 **클라이언트 보안 비밀번호**를 복사합니다.
5. Supabase 대시보드에서 **Authentication → Sign In / Providers → Google**을 엽니다.
   - 켜고, 두 값을 붙여 넣고 저장합니다.

### 카카오

1. [Kakao Developers](https://developers.kakao.com/)에 로그인해 **애플리케이션 추가**를 합니다(이름: 쌀먹).
2. **앱 설정 → 앱 → 플랫폼 키**에서 **REST API 키**를 누릅니다.
   - 이 키가 Supabase의 **Client ID**(REST API Key)입니다.
   - 같은 화면의 **카카오 로그인 Redirect URI**에 위의 콜백 주소를 넣습니다.
   - 같은 화면의 **카카오 로그인 Client Secret** 코드를 복사하고, **활성화**합니다. 이 값이 Supabase의 **Client Secret**입니다.
   - 메뉴 이름은 카카오가 가끔 바꿉니다. 비슷한 이름을 찾으면 됩니다.
3. **제품 설정 → 카카오 로그인 → 일반**에서 사용 설정을 **ON**으로 바꿉니다.
4. **제품 설정 → 카카오 로그인 → 동의항목**에서 다음을 켭니다.
   - **닉네임**(`profile_nickname`), **프로필 사진**(`profile_image`)
   - **카카오계정(이메일)**(`account_email`): 이 항목은 **비즈 앱**으로 바꿔야 켤 수 있습니다.
     - 비즈 앱 전환: **앱 설정 → 앱 → 일반**에서 사업자 정보를 채웁니다.
     - 개인도 개인 개발자 비즈 앱으로 바꿀 수 있습니다(카카오 안내를 따르세요).
5. Supabase 대시보드 **Authentication → Sign In / Providers → Kakao**를 켜고 두 값을 넣고 저장합니다.
   - 이메일 동의항목을 켜지 못했다면, 같은 화면의 **Allow users without an email**을 켭니다.
   - 이 경우 카카오로 가입한 사람은 이메일이 없습니다. Google 계정과 이메일로 자동으로 이어지지 않으므로, 앱의 "카카오 연결하기"로 직접 이어야 합니다(5번).

### 디스코드

1. [Discord Developer Portal](https://discord.com/developers/applications)에 로그인해 **신규 애플리케이션**을 만듭니다(이름: 쌀먹).
2. 왼쪽 **OAuth2**에서 **리디렉션**에 위의 콜백 주소를 넣고 **변경 사항 저장**을 누릅니다.
3. 같은 화면의 **클라이언트 ID**를 복사하고, **비밀 키 초기화**를 눌러 나온 **클라이언트 시크릿**을 복사합니다.
4. Supabase 대시보드 **Authentication → Sign In / Providers → Discord**를 켜고 두 값을 넣고 저장합니다.
   - 디스코드에서 인증한 이메일이 Google과 같으면 자동으로 한 계정이 됩니다.
   - 디스코드 계정에 이메일이 없거나 인증하지 않았으면 로그인할 수 없습니다. 앱이 이메일을 등록·인증하라고 안내합니다(이슈 #312).
   - 로그인하지 못했다는 제보가 오면 대시보드 **Logs → Auth**에서 그 시각의 `/callback` 오류를 봅니다. `Unable to exchange external code`가 여러 사람에게 나면 클라이언트 시크릿이 맞는지 확인합니다.

### 이메일 로그인 끄기

- 쓰지 않으므로 **Authentication → Sign In / Providers → Email**을 끕니다. 아무나 이메일로 계정을 만드는 것을 막습니다.

## 4. 앱이 돌아올 주소 허용하기

로그인한 뒤 브라우저는 이 PC의 쌀먹으로 돌아옵니다. 그 주소를 허용 목록에 넣습니다.

1. **Authentication → URL Configuration**을 엽니다.
2. **Redirect URLs**에 다음 세 줄을 하나씩 추가합니다. 첫 번째 칸이 다른 프로그램에 쓰이고 있으면 앱이 다음 칸을 씁니다.

```
http://localhost:53682/callback
http://localhost:53683/callback
http://localhost:53684/callback
```

**Site URL**은 바꾸지 않아도 됩니다.

웹 버전(폰, [web.md](web.md))도 같은 Redirect URLs 목록을 씁니다. 다음 두 줄도 추가합니다. Google·카카오·디스코드 쪽 설정은 바꾸지 않아도 됩니다.

```
https://ssalmeok.ndev.io.kr/
http://localhost:5173/
```

첫 줄은 배포된 웹 주소(GitHub Pages 커스텀 도메인, 2026-12-06 추가함), 둘째 줄은 `npm run dev`로 개발할 때 씁니다. 주소 끝의 `/`까지 정확히 같아야 합니다.

## 4-1. 웹 버전 서버 설정 (웹을 처음 게시하기 전에)

웹 버전(폰)을 올리기 전에 서버에서 해 둘 일입니다. 순서대로 합니다.

1. **마이그레이션 적용:** `supabase/migrations/20261220000000_inbox_gems.sql`(우편함 `gems` 칸, `saves.absorbed_gems`, `push_presses(p_gems)`)을 올립니다. 1절의 방법 A나 B로 합니다. **이 SQL은 여러 번 실행해도 되는 모양(idempotent)이 아닙니다.** 이미 올린 서버에 다시 실행하면 열이 이미 있다는 오류(`already exists`)로 멈춥니다. 올리기 전에 `npx supabase migration list`로 이미 올렸는지 보고, 한 번만 실행합니다. 앞의 마이그레이션이 빠져 있으면 `npx supabase migration list`로 보고 함께 올립니다.
2. **pgTAP 점검:** 올리기 전에 로컬에서 점검해 둡니다(Docker 필요, 아래 "로컬에서 서버 점검하기"). 이 마이그레이션의 점검은 `supabase/tests/19_inbox_gems.test.sql`입니다.
   ```powershell
   npx supabase test db
   ```
   모두 통과해야 합니다. 예전 PC 앱의 `push_presses` 호출(`p_gems` 없음)이 그대로 되는지도 이 점검이 봅니다.
3. **예전 번호(`20261217000000` 또는 `20261219000000`)로 inbox_gems를 올린 적이 있다면:** 먼저 확인합니다.
   inbox_gems는 번호를 두 번 바꿨습니다. 처음은 `20261217000000`(서버 공지 `20261217000000_notice.sql`과 겹침), 그다음 `20261219000000`(두더지 잡기 `20261219000000_arcade_whack.sql`과 겹침), 지금은 `20261220000000`입니다. 예전 번호로 올린 서버는 그 번호가 "적용됨"으로 기록돼 있어서, `db push`가 같은 번호의 master 파일(서버 공지나 두더지 잡기)을 **조용히 건너뜁니다.**
   ```powershell
   npx supabase migration list
   ```
   `migration list`는 번호만 보여 주므로, 그 번호에 실제로 무엇이 올라갔는지는 대시보드 **SQL Editor**에서 봅니다.
   ```sql
   select version, name from supabase_migrations.schema_migrations
    where version in ('20261217000000', '20261219000000', '20261220000000') order by version;
   select column_name from information_schema.columns
    where table_schema = 'public' and table_name = 'saves' and column_name = 'absorbed_gems';
   ```
   둘째 줄(두 번째 select)이 `absorbed_gems`를 돌려주면 inbox_gems가 이미 들어 있는 서버입니다. 첫째 줄의 `name`이 `inbox_gems`인 번호가 예전 번호입니다.
   (`name`이 비어 있으면 아래로 가립니다: `select to_regclass('public.notice');`가 비어 있으면(null) 경우 1, 아니면 `select to_regprocedure('private.arcade_game_spec()');`가 비어 있을 때 경우 2입니다.)
   - **경우 1: `20261217000000`의 name이 `inbox_gems`** (`20261220000000`은 Remote가 비어 있음). 서버 공지가 아직 안 올라갔습니다.
     ```powershell
     npx supabase migration repair --status reverted 20261217000000   # 기록에서 17번을 '안 올림'으로
     npx supabase migration repair --status applied 20261220000000    # inbox_gems 는 이미 들어 있으니 20번을 '올림'으로
     npx supabase db push --include-all                               # notice(17번)와 빠진 18·19번이 올라감
     ```
   - **경우 2: `20261219000000`의 name이 `inbox_gems`** (`20261220000000`은 Remote가 비어 있음). 두더지 잡기(`arcade_whack`)가 아직 안 올라갔습니다.
     ```powershell
     npx supabase migration repair --status reverted 20261219000000   # 기록에서 19번을 '안 올림'으로
     npx supabase migration repair --status applied 20261220000000    # inbox_gems 는 이미 들어 있으니 20번을 '올림'으로
     npx supabase db push --include-all                               # arcade_whack(19번)이 올라감
     ```
   - `repair`는 기록만 고치고 SQL은 실행하지 않습니다. 마지막 `db push --include-all`이 빠진 파일을 실제로 실행합니다. 그냥 `db push`는 안 됩니다: repair 뒤에는 로컬의 17번이나 19번이 서버에 마지막으로 올라간 20번보다 앞 번호라서, CLI가 "Found local migration files to be inserted before the last migration on remote database" 오류로 거절합니다. `--include-all`이 그렇게 뒤늦게 끼워 넣는 파일도 올립니다. inbox_gems(20번)는 '올림'으로 적었으므로 다시 실행되지 않습니다(다시 실행하면 `already exists`로 멈춤).
   - 끝나면 `migration list`로 모든 줄에 Remote가 있는지, 위 SQL의 첫째 줄에서 17번이 `notice`, 19번이 `arcade_whack`, 20번이 `inbox_gems`인지 다시 봅니다. CLI 버전에 따라 `repair`로 적은 줄의 `name`이 비어 있을 수 있는데, 그때는 `saves`에 `absorbed_gems` 열이 있는지로 inbox_gems 가 들어 있는지 확인합니다.
   - 예전 번호로 올린 적이 없으면(`absorbed_gems` 열이 없음) 이 단계는 필요 없습니다. 그냥 1번대로 올립니다.
   - 방법 A(SQL Editor에 붙여 넣기)로만 올렸다면 마이그레이션 기록이 서버에 없으므로 `repair`는 필요 없습니다. 이미 만든 열을 다시 만들지 않게 파일을 두 번 실행하지만 않으면 됩니다.
4. **Redirect URLs 추가:** 위 4절의 `https://ssalmeok.ndev.io.kr/`와 `http://localhost:5173/` (2026-12-06 추가함).
5. **GitHub Pages 켜기(한 번만):** 저장소 Settings → Pages → Source를 **GitHub Actions**로 바꿉니다. 안 하면 새 버전 게시 때 `deploy-web` job이 실패합니다([release.md](release.md)).
   `github-pages` 환경의 배포 규칙도 한 번 고칩니다. 자동으로 만들어지는 이 환경은 **기본 브랜치(master)에서 도는 배포만** 허용하는데, `deploy-web`은 `v*` 태그에서 돌아서 그대로면 배포가 거절됩니다. Settings → Environments → `github-pages` → Deployment branches and tags에서 **Add deployment branch or tag rule**로 종류 Tag, 이름 `v*`를 추가합니다. (환경은 첫 `deploy-web` 실행 때 만들어지므로 목록에 없으면 먼저 Settings → Environments에서 `github-pages`를 만들어도 됩니다. 규칙이 맞는지는 처음 게시하는 태그에서 `deploy-web`이 통과하는지로 확인합니다. 거절되면 Actions 화면의 오류 글에 이 규칙을 보라고 나옵니다.)

올린 뒤 이 문서 1절의 적용 기록에 날짜와 함께 적어 둡니다.

## 5. 로그인 방법 직접 연결 허용

한 사람이 Google과 카카오를 둘 다 쓰더라도, 계정(기록, 친구, 닉네임)은 하나여야 합니다. 앱의 "Google 연결하기 / 카카오 연결하기"가 되도록 다음을 켭니다.

- **Authentication → Sign In / Providers**(또는 **Auth Settings**)에서 **Allow manual linking**을 켜고 저장합니다.

## 6. 앱에 넣을 값

개발 담당에게 다음 두 가지만 알려 주면 됩니다. 둘 다 공개해도 되는 값입니다.

- **Project URL**: `https://<프로젝트-id>.supabase.co`
- **Publishable key**: `sb_publishable_…`
  - 위치: 대시보드 **Project Settings → API Keys**
  - `sb_secret_…`는 알려 주지 않습니다.

## 7. 나를 owner(주인)로 만들기

1. 앱에서 로그인하고 닉네임을 정합니다.
2. Supabase **SQL Editor**에서 다음 한 줄을 실행합니다. `내닉네임`은 방금 정한 닉네임으로 바꿉니다.

```sql
update public.profiles set role = 'owner' where nickname = '내닉네임';
```

3. 아래에 `Success. 1 rows affected`(1줄 바뀜)가 나와야 합니다. 0줄이면 닉네임 글자가 다른 것이니 다시 확인합니다.
   - SQL Editor는 관리자 권한으로 실행되므로 이 줄이 됩니다. 앱에서는 이렇게 권한을 바꿀 수 없습니다.
4. 이제 앱의 "권한" 창에서 도와줄 친구를 찾아 `admin`(관리자)을 줄 수 있습니다. 관리자는 배율·전체 초기화·콘텐츠·펫을 관리합니다.
   - 예전의 `pet_admin`(펫 담당)은 `20261214000000_policy.sql`부터 없습니다. 있던 펫 담당은 일반(`user`)이 됩니다.
   - owner는 여러 명이어도 됩니다.
   - 마지막 owner는 앱에서 내릴 수 없습니다.

## 7-1. 내장 펫을 서버로 처음 올리기 (2.4부터 펫은 서버에서 관리)

7번까지 마쳐 내가 owner(또는 admin)여야 합니다.

1. 미리 보기(아무것도 올리지 않음):
   ```powershell
   uv run python scripts/push_pets.py
   ```
   올릴 펫과 건너뛸 펫 목록이 나옵니다.
2. 실제로 올리기:
   ```powershell
   uv run python scripts/push_pets.py --apply            # Google로 로그인
   uv run python scripts/push_pets.py --apply --provider kakao
   ```
   - 브라우저가 열리면(또는 나온 주소를 열어) 로그인합니다. 권한이 owner/admin이 아니면 멈춥니다.
   - 여러 번 돌려도 됩니다. 같은 그림·같은 정보는 건너뜁니다. 서버에서 고친 펫은 `--overwrite`를 주지 않으면 그대로 둡니다.
3. 그다음부터 펫은 앱의 우클릭 메뉴 **콘텐츠 관리** → **펫** 탭에서 추가·수정·숨기기를 합니다(관리자·주인만). 다른 사람들의 앱은 켤 때 받고, 그 뒤 1분마다 정책 변경 번호를 확인해 바뀌었으면 펫을 받아 옵니다.

## 8. 잘 됐는지 확인

- [ ] **Table Editor**에 `profiles`, `saves`, `stats`, `friendships`, `pets`, `press_inbox`, `devices` 표가 있고, 모두 "RLS enabled"입니다.
- [ ] **Storage**에 `pets` 버킷이 있고 "Public"입니다.
- [ ] **Edge Functions**에 `account-delete`, `account-cleanup-new`, `account-merge`가 있습니다.
- [ ] 앱에서 Google로 로그인이 됩니다. 카카오로도 로그인이 됩니다.
- [ ] 같은 사람이 "연결하기"로 다른 방법을 붙이면, 계정 창의 연결된 목록에 둘 다 보입니다.

## 9. 알아 둘 것

- **무료 플랜은 1주일 동안 아무도 쓰지 않으면 일시 정지됩니다.** 쓰는 사람이 있으면 멈추지 않습니다.
  - 멈췄다면 대시보드에서 프로젝트를 열고 **Restore**(다시 켜기)를 누릅니다.
  - 그동안 앱은 오프라인처럼 동작합니다. 게임은 그대로 할 수 있습니다.
- 계정을 지우면 서버의 그 사람 기록, 닉네임, 친구 관계, 순위가 모두 지워집니다.
  - 그 사람이 관리자로 올린 펫·콘텐츠와 그림은 모두가 쓰는 것이라 남습니다.
- 서버에 올라가는 것은 농장 기록(키를 누른 **횟수** 포함)과 닉네임, 로그인한 기기의 이름·쌀먹 버전·운영체제뿐입니다. 어떤 키를 눌렀는지는 어디에도 저장하지 않습니다.
  - 여러 기기에서 같이 칠 때도 같이 치는 기기는 누른 **횟수**만 `press_inbox`에 보냅니다.
- 로그인한 앱은 그 컴퓨터의 쌀먹 버전·운영체제·판(설치판/포터블/소스/Mac)과 컴퓨터 이름을 `devices` 표에 알립니다(켤 때 한 번, 켜 있으면 1시간에 한 번까지). 로그인하지 않은 앱은 아무것도 보내지 않습니다.
  - 누가 어떤 버전을 쓰는지 보려면 **SQL Editor**에서: `select p.nickname, d.device_name, d.app_version, d.os, d.edition, d.last_seen from public.devices d left join public.profiles p using (user_id) order by d.last_seen desc;`
- 로그인 이메일은 Supabase 로그인 기록에만 있고, 다른 사용자에게는 닉네임만 보입니다.

---

## 앱을 만드는 사람용 (클라이언트 계약)

모든 요청에는 헤더 `apikey: <publishable key>`를 붙입니다. 로그인한 요청에는 `Authorization: Bearer <access_token>`도 붙입니다. RPC는 `POST /rest/v1/rpc/<이름>`에 JSON 본문(인자 이름 그대로)으로 부릅니다.

### 로그인 (PKCE)

- 로그인 시작: 브라우저로 `GET /auth/v1/authorize?provider=google|kakao&redirect_to=http://localhost:<port>/callback&code_challenge=<S256>&code_challenge_method=s256`를 엽니다. 콜백에 `?code=`가 옵니다.
- 세션으로 바꾸기: `POST /auth/v1/token?grant_type=pkce`, 본문 `{"auth_code": "<code>", "code_verifier": "<verifier>"}`
- 갱신: `POST /auth/v1/token?grant_type=refresh_token`, 본문 `{"refresh_token": "..."}`
- 직접 연결(로그인한 상태): `GET /auth/v1/user/identities/authorize?provider=...&redirect_to=...&code_challenge=...&code_challenge_method=s256&skip_http_redirect=true`. 헤더에 `Authorization: Bearer`가 있어야 합니다.
  - 응답 `{"url": ...}`을 브라우저로 엽니다. 돌아온 `code`는 위와 같이 바꿉니다.
- 연결된 방법 목록: `GET /auth/v1/user`의 `identities`
- 연결 해제: `DELETE /auth/v1/user/identities/<identity_id>`. 방법이 둘 이상일 때만 됩니다.

로컬 스택에서는 이 주소들이 있는지만 확인했습니다. 실제 Google·카카오 흐름은 실제 프로젝트에서 확인해야 합니다.

### 표 (`public`)

| 표 | 열 | 로그인한 사용자가 할 수 있는 것 |
|---|---|---|
| `profiles` | `user_id uuid`, `nickname text`, `role text`(`user`/`admin`/`owner`. 예전 `pet_admin`은 20261214에 없앰), `public_rank bool`, `created_at` | 모두 읽기. 본인 줄의 `nickname`, `public_rank`만 PATCH. 만들기는 `create_profile` |
| `saves` | `user_id`(기본값 본인), `farm jsonb`, `level int`, `total bigint`, `app_version`, `device_id`, `device_name`(각 32/100/100자까지), `absorbed jsonb`(같이 치기 반영 위치, 기본 `{}`), `absorbed_gems jsonb`(같이 치기 보석 반영 위치 `{기기 id: 개수}`, 기본 `{}`), `updated_at`(서버 시계, 트리거가 덮어씀) | 본인 줄만 읽기·쓰기. 처음 넣기: `POST /rest/v1/saves?on_conflict=user_id` + `Prefer: resolution=merge-duplicates`. 2.5부터 있는 줄은 `PATCH /rest/v1/saves?user_id=eq.<나>&updated_at=eq.<마지막으로 본 시각>`(빈 결과면 그 사이 다른 기기가 씀). 지우기 없음. `farm`은 객체, 256KB 이하. `absorbed`·`absorbed_gems`는 객체, 16KB 이하. `absorbed_gems`는 `absorbed`와 따로 두어, 이 칸을 모르는 예전 앱이 올려도 그대로 남음 |
| `press_inbox` | `user_id`, `device_id`, `device_name`, `presses bigint`, `clicks bigint`(기기마다 보낸 누적), `gems bigint`(폰 웹이 보낸 흔들기 보석 누적, 기본 0), `seq bigint`(마지막으로 더한 묶음 번호), `updated_at` | 본인 줄 읽기만. 쓰기는 `push_presses`. 한 사람당 20줄 |
| `stats` | `user_id`, `nickname`, `level`, `total`, `animal_count`, `animals text[]`, `skin`, `flagged`, `updated_at` (+ 읽을 수 없는 `day_start`, `day_base`, `day_allow`) | 위 열만 읽기(본인, 수락된 친구, `public_rank`인 사람). `select=*`는 `42501`이므로 열 이름을 적어서 읽음. 쓰기는 `saves` 트리거뿐 |
| `devices` | `user_id`, `device_id`(1~100자, `sync.json`의 기기 id), `device_name`(100자), `app_version`(32자), `os`(16자: `windows`/`mac`/그 밖은 `sys.platform`), `edition`(16자: `installed`/`portable`/`source`/`mac`), `first_seen`, `last_seen` | 본인 줄 읽기만. 쓰기는 `report_device`. 한 사람당 20줄 |
| `friendships` | `id bigint`, `requester`, `addressee`, `status`(`pending`/`accepted`), `created_at` | 당사자만 읽기·지우기. 요청·수락은 RPC |
| `pets` | `id text`(`^[a-z0-9_]{1,32}$`), `name`(1~40자), `weight double precision`(0 초과 1000 이하), `status`(`active`/`hidden`), `fps int`(1~60, null 가능), `motions jsonb`, `rev int`, `created_by`, `updated_at` | 모두(익명 포함) 읽기. admin/owner만 만들기·고치기(upsert `on_conflict=id` 가능). 지우기 없음. 예약 없이 바로 바뀌고 정책 번호가 오름 |

- `pets.motions` 모양: `{"walk": {"path": "<id>/<id>_walk_32px.gif", "size": 32, "frames": 8, "fps": 10}, "idle": {...}, "rest": {...}, "sheet": {"path": "<id>/<id>_sheet.png"}}`
  - 칸은 `walk`/`idle`/`rest`/`sheet`만 쓸 수 있고, 모두 선택입니다.
  - `path`는 그 펫 폴더 안이어야 합니다.
  - 칸 안의 다른 키(`size`, `frames`, `fps`)는 서버가 검사하지 않습니다.
- `rev`는 내용이 바뀔 때만 1씩 오르고, `updated_at`도 그때 바뀝니다. `id`는 바꿀 수 없습니다.
- 저장소 `pets` 버킷: 공개 주소는 `/storage/v1/object/public/pets/<id>/<파일>`입니다.
  - 올리기: `POST /storage/v1/object/pets/<id>/<id>_….gif`. 덮어쓸 때는 헤더 `x-upsert: true`를 붙입니다.
  - 2MB 이하, `image/gif`·`image/png`만 받습니다.
  - 경로는 `<id>/<id>_[a-z0-9_]+.(gif|png)` 한 단계만 됩니다.

### RPC (`authenticated`만)

| 함수 | 돌려주는 것 |
|---|---|
| `my_profile()` | 프로필 JSON 객체, 없으면 `null` |
| `create_profile(nickname text)` | 만든 `profiles` 줄(객체) |
| `set_role(target uuid, new_role text)` | 바뀐 `profiles` 줄(객체). owner만 |
| `find_profiles(query text)` | `[{user_id, nickname, role}]`. 닉네임 앞부분, 대소문자 무시, 최대 20개. `%`·`_`는 글자 그대로 |
| `send_friend_request(target uuid)` | `friendships` 줄(객체). 상대가 먼저 보낸 요청이 있으면 `status: "accepted"` |
| `respond_friend_request(request_id bigint, accept boolean)` | 없음. 거절은 지움 |
| `remove_friend(other uuid)` | 없음. 보낸 요청 취소도 이것으로 하고, 관계가 없어도 오류가 나지 않음 |
| `my_friends()` | `[{id, user_id, nickname, status, direction, created_at}]`. `direction`은 `friend`/`incoming`/`outgoing` |
| `leaderboard(scope text, lim int = 50)` | `[{rank, user_id, nickname, level, total, animal_count, skin}]`. 레벨·총 입력 순, 같으면 같은 `rank`. `lim`은 1~100 |
| `friend_farm(other uuid)` | `stats` 줄 JSON 객체(`day_*` 칸은 뺌). `keys_all`·`clicks_all`(평생 타자·클릭)과 서버 기록의 `crop_count`·`skin_count`·`effect_count`(친구 농장 카드, `20270101000020_friend_card.sql`, 그 전에는 `keys_all`·`clicks_all`도 뺐음). 기록이 없으면 `null`. `animals`는 대표 동물 중 아직 가진 것(고른 순서), 대표가 없으면 가진 동물 앞의 5마리. `showcase`는 대표를 정한 적이 없으면 `null`, 있으면 `{crop(아직 가진 대표 작물 또는 null), crop_level, animals}`(`20261230000000_showcase.sql`) |
| `set_showcase(p_crop text = null, p_animals text[] = '{}')` | `{crop, animals}`. 마이페이지 대표 작물 하나·대표 동물 5마리까지. 서버 기록(`saves.farm`)에 있는 것만(작물은 가졌는지만 보고 만렙은 앱이 확인). 둘 다 비우면 줄을 지움(정하지 않은 것과 같음). 프로필이 있어야 함 |
| `my_showcase()` | `{crop, animals}`. 정한 적이 없으면 `{crop: null, animals: []}` |
| `push_presses(p_device_id text, p_device_name text, p_presses bigint, p_clicks bigint, p_seq bigint = null, p_gems bigint = 0)` | `{presses, clicks, gems, seq, applied}`: 이 기기의 누적. `p_seq`가 이미 받은 번호 이하면 더하지 않고(보석도) `applied: false`. 한 번에 키 입력 200000, 클릭 20000, 보석 100까지. `p_gems`를 모르는 예전 앱의 호출도 그대로 됨 |
| `report_device(p_device_id text, p_device_name text, p_app_version text, p_os text, p_edition text)` | 없음. 이 기기 줄을 넣거나 고치고 `last_seen`을 지금으로. `null`로 보낸 칸은 전 값을 그대로 둠. 이름은 100자로 자름. 새 기기가 21번째면 가장 오래 보지 못한 줄을 지움 |
| `touch_save(p_device_id text)` | 이 기기가 `saves.device_id`면 `updated_at`을 새로 하고 그 시각, 아니면 `null`. 기록 내용·순위 요약은 그대로 |

- 같이 치기 (2.5): 같이 치는 기기는 `push_presses`로 횟수만 보내고 `saves`를 쓰지 않습니다. 주 기기는 `press_inbox`를 읽어 `누적 - saves.absorbed[기기]`만큼 반영하고, 새 반영 위치를 농장과 같은 PATCH로 올립니다. 설계는 `docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md`의 "변경: 여러 기기에서 같이 치기".
- 순위 요약 트리거는 농장·총 입력·레벨이 그대로인 쓰기를 건너뛰고, 치트 한도에 이번 쓰기에서 늘어난 반영 위치(우편함 누적까지만)를 더합니다.
- **매크로 의심 표시 (`stats.flagged`, `20261207000000_macro_guard.sql`)**: 표시만 하고 막지 않습니다.
  - `saves` 쓰기와 `push_presses`는 기준을 넘어도 **오류 없이 그대로 성공**합니다. 새 오류 코드는 없습니다.
  - 기준: 지난번 이후 초당 90 + 1000(+ 같이 친 횟수), 그리고 한국 시각 하루에 총 입력 500000(며칠 만에 올리면 흐른 날 수만큼 더 줌). 처음 올린 기록은 판단하지 않습니다. 한 번 켜진 표시는 남습니다.
  - 표시된 사람은 `leaderboard('global')`에서만 빠지고 `friends`에는 나옵니다.
  - 앱은 본인 표시를 `GET /rest/v1/stats?select=flagged&user_id=eq.<나>`로 읽습니다(줄이 없으면 표시 없음). 못 읽으면 표시 없음으로 봅니다.
  - 화면 글과 오류 글에는 기준 숫자를 쓰지 않습니다(숫자를 알려 주면 그 바로 아래로 맞춰 칠 수 있음).
- `leaderboard`의 `scope`
  - `global`: `public_rank`를 켜고 치트 표시가 없는 사람
  - `friends`: 나와 수락된 친구. 치트 표시가 있어도 나옴

### 정책 번호와 예약 적용 (`20261214000000_policy.sql`)

자세한 규칙은 `docs/plans/2026-12-04-정책-예약-적용.md`. 시각은 모두 서버 시각입니다.

| 함수 | 누가 | 돌려주는 것 |
|---|---|---|
| `policy_head()` | 누구나(로그인 안 해도) | `{"version", "now"}`. 앱은 1분마다 이것만 부르고, `version`이 바뀌었을 때만 나머지를 받음 |
| `game_policy()` | 누구나 | `{"now", "version", "rates": 지금 배율, "next": {"rates", "at"} 또는 null}` |
| `game_rates()` | 누구나 | 지금 적용 중인 배율 `{exp, grow, coin, gem, gacha_animal, gacha_coin, gacha_cost}` (예전 앱용) |
| `current_season()` | 누구나 | `[{id, name, started_at}]`. 지금 초기화 번호(예전 이름 시즌) |
| `admin_set_rates(p_rates jsonb, p_at timestamptz = null)` | admin/owner | `{"rates", "at"}` + 같은 배율 칸을 맨 위에도. 바로 바꾸지 않고 예약 (기본 2분 뒤를 분 단위로 올림, 90초~30일). 남은 예약은 새 예약으로 바뀜 |
| `policy_seen(p_version bigint, p_app_version text)` | 로그인한 사람 | `{"version", "now"}`. 적용한 정책 번호와 앱 버전(20자까지)을 알림. 새 번호를 적용했을 때와 5분마다 |
| `admin_policy_status()` | admin/owner | `{"version", "now", "rates_next", "content_next": [{kind, id, at}], "online", "seen", "users": [{nickname, version, app_version, seen_at}]}`. 켜 있음 = 15분 안에 알림 |
| `admin_full_reset(p_confirm, p_min_version)` | admin/owner | `{season, archived, saves, welcome}`. 전체 초기화(`20270101000000_full_reset.sql`, `docs/adr/0007-전체-초기화.md`). 확인 문구 '전체 초기화', 모든 `saves`를 새 농장으로, 순위·퀘스트·오락실·우편 지움, 환영 우편 다시, 최소 버전 올림. 예전 `admin_start_season`은 지움 |
| `admin_flagged()`, `admin_clear_flag(target)` | admin/owner | `docs/plans/2026-12-04-관리자-기능.md` |

- 배율 칸: `exp`·`grow`·`coin`·`gem`·`gacha_coin`·`gacha_cost`는 배수(0.1~10, 기본 1), `gacha_animal`은 뽑기에서 동물이 나올 확률 그대로(0.01~1, 기본 0.2).
- `content` 표에 `effective_at`(적용 시각), `prev`(그 전까지 쓸 모습 `{data, files, status, sort}`, null이면 아직 없음)가 있습니다.
  - 앱은 `서버 시각 < effective_at`이면 `prev`, 아니면 지금 칸을 씁니다.
  - 관리자는 만들기·고치기에 `effective_at`을 같이 보낼 수 있습니다(안 보내면 2분 뒤).
  - 버킷 파일은 바꿀 때마다 새 이름으로 올립니다(`prev`가 가리키는 파일을 덮어쓰지 않게).
- 정책 번호는 배율 예약, 콘텐츠·펫 만들기와 고치기(`rev`가 오를 때), 전체 초기화(예전 새 시즌), `app_config` 값이 바뀔 때 오릅니다.
- 오류:

| 코드 | 나오는 곳 | 뜻 |
|---|---|---|
| `not_admin` | 관리 RPC | 관리자·주인이 아님 |
| `rates_invalid` | `admin_set_rates` | 모르는 칸, 숫자가 아님, 범위 밖 |
| `policy_too_soon` | `admin_set_rates`, content 쓰기 | 예약 시각이 지금부터 90초 안쪽 |
| `policy_too_late` | `admin_set_rates`, content 쓰기 | 예약 시각이 30일 넘게 뒤 |
| `policy_invalid` | `policy_seen` | 번호가 없거나 음수이거나 지금 번호보다 큼, 또는 앱 버전이 20자 넘음 |

### 오락실 (`20261216000000_arcade.sql`, `20261218000000_arcade_podium.sql`, 두더지 잡기 `20261219000000_arcade_whack.sql`, 관리 상위 판 사람별 `20261221000000_arcade_top_per_user.sql`)

`20261219000000_arcade_whack.sql`(2.9.0)은 하루 상한과 시작 제한을 게임마다로 바꾸고 두더지 잡기(`whack`)를 더합니다. 아래 표와 설명은 이 마이그레이션을 적용한 뒤의 동작입니다.
- `arcade_config()`의 `games`에 `whack` `{"max_cps"}`(초당 최대 클릭, 기본 8, 서버 범위 1~100, 앱 관리 창은 1~30)이 더해집니다. 이 마이그레이션이 저장된 `app_config` `arcade`도 한 번 다시 쓰므로 정책 번호가 한 번 오릅니다.
- `daily_cap`(기본 30)은 게임마다 따로 적용됩니다. `arcade_daily`의 기본 키는 `(user_id, day, game)`입니다.
- `arcade_start`의 한도(`arcade_busy`)는 1시간에 그 게임으로 60판입니다(이전에는 모든 게임 합쳐 20번).
- `arcade_finish`의 `whack` 확인: `p_counts` = `{"hits", "taps", "stage"}`.

자세한 규칙은 `docs/plans/2026-12-04-미니게임-오락실.md`의 "보석과 하루 상한", "주간 순위와 1등 보상", "서버"와 `docs/plans/2026-12-05-오락실-주간-보상-3등-명예의-전당-우편함.md`(1~3등, 우편함). 시각·날짜는 모두 서버 기준이고, 하루는 한국 시각 0시, 주는 한국 시각 월요일 0시에 시작합니다.

| 함수 | 누가 | 돌려주는 것 |
|---|---|---|
| `arcade_config()` | 누구나(로그인 안 해도) | `{"gem_score", "daily_cap", "weekly_bonus", "weekly_bonus_2", "weekly_bonus_3", "min_seconds", "games": {"word_rain": {"max_lps", "stage_words"}, "whack": {"max_cps"}}}`. 이상한 칸은 기본값(500, 30, 50, 30, 15, 10, 10, 15, 8). `daily_cap`은 게임마다 따로 적용합니다. `weekly_bonus`가 1등, `_2`·`_3`이 2·3등 보상 |
| `arcade_start(p_game text)` | 로그인한 사람 | `{"run_id", "started_at"}`. 시작 시각은 서버 시각. 1시간에 그 게임으로 60판까지(게임마다 따로 셈) |
| `arcade_finish(p_run_id bigint, p_score int, p_counts jsonb)` | 로그인한 사람 | `{"gems", "score", "best", "rank", "cap_left", "status"}`. `status`는 `done`/`rejected`. `cap_left`는 그 게임의 오늘 남은 수. `best`·`rank`는 이번 주 이 게임의 내 최고와 등수(없으면 `null`, 순위 대상이 아니면 `rank`만 `null`) |
| `arcade_board(p_game text)` | 로그인한 사람 | `{"week", "top": [{rank, nickname, score, at}] (50), "me": {best, rank} 또는 null, "last": {nickname, score} 또는 null, "last_podium": [{rank, nickname, score, gems}], "ends_at"}`. `last_podium`은 지난 주 정산 때의 1~3등(지금 닉네임, 탈퇴한 사람은 뺌), `ends_at`은 이번 주가 끝나는 때(다음 월요일 0시 KST). 끝난 주를 먼저 정산 |
| `arcade_inbox()` | 로그인한 사람 | `[{id, game, week, gems, rank}]`: 받지 않은 주간 보상. 모든 게임의 끝난 주를 먼저 정산. 2.9 전 앱이 자동으로 받는 길 |
| `arcade_mailbox()` | 로그인한 사람 | `[{id, game, week, rank, gems, claimed_at}]`: 받은 것도 포함한 최근 30개(id 내림차순, 받지 않았으면 `claimed_at`이 `null`). 먼저 정산 |
| `arcade_claim(p_ids bigint[])` | 로그인한 사람 | 이번에 받음으로 표시한 수 (내 것이고 아직 받지 않은 것만) |
| `admin_arcade_config(p_config jsonb)` | admin/owner | 바뀐 설정 전체. 준 칸만 바꿈(`games`는 게임·칸마다). 정수 칸: `gem_score` 1~1000000, `daily_cap` 0~1000, `weekly_bonus`·`weekly_bonus_2`·`weekly_bonus_3` 0~10000(바꾼 뒤 1등 ≥ 2등 ≥ 3등이 아니면 `arcade_config_invalid`), `min_seconds` 0~600, `stage_words` 1~1000. `max_lps`·`max_cps` 1~100(소수 둘째 자리까지) |
| `admin_arcade_top(p_game text, p_per_user boolean default false)` | admin/owner | `[{run_id, nickname, score, seconds, at}]`: 이번 주 순위 대상의 done 판 상위 10. `p_per_user`가 true면 사람마다 최고 판 하나만(같은 점수면 먼저 끝낸 판, `20261221000000_arcade_top_per_user.sql`). 기본값 false는 예전 앱이 받던 모든 판 |
| `admin_arcade_void(p_run_id bigint)` | admin/owner | `true`. 그 판은 순위·정산에서 빠짐(이미 정산한 주와 준 보석은 그대로) |

- `arcade_finish`
  - 흐른 시간 = 서버 시각 − `started_at`. 2시간 넘은 판은 끝낼 수 없고(`arcade_run_invalid`), 다음 `arcade_start` 때 `void`가 됩니다.
  - 점수 확인(`word_rain`, `p_counts` = `{"words", "letters", "stage"}`): `letters ≤ 흐른 초 × max_lps + 20`, `words ≤ letters`, `1 ≤ stage ≤ 1 + floor(words ÷ stage_words)`, `0 ≤ score ≤ letters × 10 × stage × 3`. 어기면 `rejected`(보석 0, 순위 없음)이고 이유(`letters`/`stage`/`score`, 횟수 모양이 틀리면 `counts`)는 서버에만 남습니다.
  - 점수 확인(`whack`, `p_counts` = `{"hits", "taps", "stage"}`): `taps ≤ (흐른 초 + 10) × max_cps`, `hits ≤ taps`, `1 ≤ stage ≤ min(6, 1 + floor((흐른 초 + 10) ÷ 10))`, `0 ≤ score ≤ hits × 30 × stage × 9`(기본 점수 30, `20261227000000_whack_points.sql`부터. 그 전은 10). 어기면 `rejected`(이유 `taps`/`stage`/`score`, 횟수 모양이 틀리면 `counts`)입니다.
  - 보석 = `min(floor(score ÷ gem_score), daily_cap − 오늘 그 게임으로 준 수)`. `rejected`이거나 흐른 시간이 `min_seconds`보다 짧으면 0입니다. 오늘 = 끝낸 때의 한국 시각 날짜. 상한은 게임마다 따로 셉니다(`arcade_daily`의 기본 키 `(user_id, day, game)`).
- 순위: 게임·주마다 한 사람의 `done` 판 최고 점수. 전체 순위 공개(`public_rank`), 매크로 의심 아님(`stats.flagged`), 농장에 `dev` 표시 없음인 사람만. 같은 점수는 같은 `rank`, 먼저 낸 사람이 위. 판의 주는 끝낸 때의 주입니다.
- 정산(크론 없음): `arcade_board`·`arcade_inbox`가 끝난 주 중 아직 정산하지 않은 주를 그때 한 번 정산합니다. 등수(동점이면 1·1·3)가 3 이하인 사람에게 그 등수의 보상(`weekly_bonus`, `_2`, `_3`)이 우편함에 들어갑니다(보상이 0이면 우편 없음). 그때의 1~3등은 `arcade_weeks.podium`에 남아, 뒤의 무효·의심 표시로 바뀌지 않습니다. 대상 판단은 정산하는 때의 상태입니다. 가장 늦게 정산한 주보다 앞의 주는 다시 보지 않습니다.
- 표 `arcade_runs`, `arcade_daily`, `arcade_weeks`, `arcade_inbox`는 직접 읽거나 쓰지 못합니다(RPC로만).
- 설정은 `app_config`의 `arcade`(JSON 글자, 이 키만 4096자까지, 다른 키는 256자)이고, 바뀌면 정책 번호가 오릅니다.
- 오류:

| 코드 | 나오는 곳 | 뜻 |
|---|---|---|
| `not_logged_in` | 로그인 RPC | 토큰 없이 부름 |
| `arcade_game_invalid` | `arcade_start`, `arcade_board`, `admin_arcade_top` | 모르는 게임 |
| `arcade_busy` | `arcade_start` | 1시간 안에 그 게임으로 60번 넘게 시작 |
| `arcade_run_invalid` | `arcade_finish`, `admin_arcade_void` | 내 판이 아님, 이미 끝남, 2시간 지남, 없는 판, 판의 게임을 더는 모름 |
| `arcade_config_invalid` | `admin_arcade_config` | 객체가 아님, 모르는 칸·게임, 숫자가 아님, 범위 밖, 정수 칸에 소수, 저장하면 4096자 넘음 |
| `not_admin` | `admin_arcade_*` | 관리자·주인이 아님 |

### 운영 우편 (`20261222000000_mail.sql`, 2026-12-06 실제 서버에 적용)

설계는 `docs/plans/2026-12-06-운영-우편.md`. 표 `mail`, `mail_box`는 RPC로만 씁니다. 전체에게 보내면 보내는 순간 있던 계정마다 `mail_box` 줄을 만듭니다.

| 함수 | 누가 | 돌려주는 것 |
|---|---|---|
| `mail_inbox()` | 로그인한 사람 | `{"now", "mail": [{id, title, body, gems, coins, items, sender, created_at, expires_at, claimed_at}] (최근 30, `sender`는 `20261226000000_welcome_mail.sql`부터: 서버가 보낸 우편이면 'SYSTEM', 아니면 null), "arcade": [{id, game, week, rank, gems, created_at, claimed_at}] (최근 30)}`. 오락실은 끝난 주를 먼저 정산. 새 앱이 1분마다 부름 |
| `mail_claim(p_ids bigint[])` | 로그인한 사람 | 이번에 받음으로 바꾼 수 (내 것, 아직 받지 않음, 기한이 없거나 지나지 않은 것만) |
| `admin_mail_recipients(p_nicknames text[], p_all boolean default false)` | admin/owner | `{"count", "missing"}`: 받을 계정 수와 모르는 닉네임 (쓰지 않음) |
| `admin_send_mail(p_title text, p_body text, p_gems int, p_coins bigint, p_nicknames text[], p_all boolean, p_expires_at timestamptz default null, p_items jsonb default '[]')` | admin/owner | `{"id", "recipients"}`. 제목 1~40자, 글 500자, 보석 0~1000, 코인 0~10,000,000, 물건 `[{"kind", "id", "n"}]` 20줄(종류는 정해진 목록, id 모양만, n 1~100), 닉네임 1~100개, 기한은 없음 또는 10분 뒤~365일 안 |
| `admin_mail_list()` | admin/owner | `[{id, title, body, gems, coins, items, to_all, recipients, claimed, created_at, expires_at, by}]` 최근 30 |

| 코드 | 나오는 곳 | 뜻 |
|---|---|---|
| `mail_invalid` | `admin_send_mail` | 제목·글·보석·코인·물건이 범위 밖 |
| `mail_to_invalid` | `admin_mail_recipients`, `admin_send_mail` | 전체가 아닌데 닉네임이 0개이거나 100개 넘음 |
| `mail_unknown_nickname` | `admin_send_mail` | 없는 닉네임이 있음(`detail`에 ', '로). 아무에게도 보내지 않음 |
| `mail_expiry_invalid` | `admin_send_mail` | 기한이 지금부터 10분 안쪽이거나 365일 넘음 |
| `not_admin` | `admin_mail_*`, `admin_send_mail` | 관리자·주인이 아님 |

환영 우편(`20261226000000_welcome_mail.sql`, 이슈 #112): `private.mail_welcome`에 적힌 우편(기한이 지나지 않은 것)을 새 프로필이 생길 때 트리거가 그 계정의 `mail_box`에 넣고 `recipients`를 늘립니다(이미 있으면 그대로라 한 계정이 한 번만). 지금은 '달팽이 선물' 한 통이고, 환영 우편을 바꾸려면 이 표에 줄을 더하거나 지웁니다(SQL, 관리 창 없음).

### 플레이 기록 (`20261223000000_game_log.sql`, 2026-12-06 실제 서버에 적용)

설계는 `docs/plans/2026-12-06-플레이-기록.md`. 표 `game_log`는 RPC로만 씁니다. 서버는 농장 기록을 보지 않으므로 '앱이 알려 준 것'의 기록입니다. 종류(`kind`)는 gacha 뽑기, buy 구매, sell 바구니 판매, exchange 중복 동물 교환, mail 운영 우편 받기, arcade 오락실 보석(판·주간 보상), sync 서버 기록으로 바뀜, season 전체 초기화(예전 시즌 초기화), import 불러오기, reset 기록 초기화, revert 앱 밖에서 바뀐 저장 파일 되돌림, debug 디버그 조작입니다.

| 함수 | 누가 | 돌려주는 것 |
|---|---|---|
| `log_events(p_rows jsonb)` | 로그인한 사람(내 것만) | 이번에 새로 저장한 줄 수. 줄 `{cid(uuid), device_id, app_version, at, kind, data}` 1~20줄. `data`는 객체이고 글자로 2048자 이하(서버는 모양을 모르고 크기만 봄). 다만 `gacha`는 `{"batch": 1 또는 10, "cost", "results"}`(길이 = `batch`의 배열, 칸은 `{"kind": "animal", "id", "n"(뽑은 뒤 가진 수), "dup"(선택)}` / `{"kind": "coin", "n"}` / `{"kind": "gem", "n"}`)를 서버도 확인함. 같은 `(user, cid)`는 한 번만 저장(다시 보내도 늘지 않음). `at`은 서버 지금 ±1일로 맞춤. 사람당 24시간에 3000줄까지 |
| `my_game_log(p_kind text default 'gacha', p_limit int default 50, p_before bigint default null)` | 로그인한 사람(내 것만) | `{"rows": [{id, cid, at, created_at, device_id, device_name, app_version, kind, data}], "more"}` 최근 것(id 큰 것)이 위(1~200줄, `p_kind`가 null이면 모든 종류, `p_before`를 주면 그보다 작은 id만, `more`는 뒤에 줄이 더 있는지). `20261225000000_my_game_log.sql`, 뽑기 창 '이력' 탭이 씀 |
| `admin_game_log(p_nickname text, p_kinds text[] default null, p_limit int default 100)` | admin/owner | `{"nickname", "rows": [{id, at, created_at, device_id, device_name, app_version, kind, data}]}` 최근 것이 위(1~200줄, `device_name`은 `devices` 표에서, `p_kinds`가 비면 모든 종류). 읽기만 하므로 `admin_log`에는 남기지 않음 |

| 코드 | 나오는 곳 | 뜻 |
|---|---|---|
| `game_log_invalid` | `log_events`, `my_game_log`(모르는 종류) | 줄 모양이 틀림(통째로 거절), 0줄이거나 21줄 이상, 모르는 종류, `data`가 객체가 아니거나 2048자 초과 |
| `game_log_limit` | `log_events` | 24시간에 3000줄을 넘음(이번 호출은 저장하지 않음) |
| `game_log_unknown_nickname` | `admin_game_log` | 없는 닉네임 |
| `not_admin` | `admin_game_log` | 관리자·주인이 아님 |

### 서버 함수 (`POST /functions/v1/<이름>`, `Authorization: Bearer <access_token>`)

| 함수 | 본문 | 성공 응답 |
|---|---|---|
| `account-delete` | 없음 | `{"ok": true}` |
| `account-cleanup-new` | 없음 | `{"ok": true}`. 프로필이 없고 만든 지 15분 안인 사용자만 |
| `account-merge` | `{"secondary_access_token": "...", "keep_save": "primary" \| "secondary"}` | `{"ok": true, "freed_providers": ["kakao"], "role": "admin", "kept_save": "secondary"}` |

- `account-merge`는 Authorization의 사용자가 남는 쪽(주 계정)입니다.
- 실패하면 `{"error": "<코드>"}`와 HTTP 상태(400/401/405/409/500)가 옵니다.

### 오류 코드

DB(RPC·REST)의 오류는 HTTP 400과 `{"code": "P0001", "message": "<코드>"}`로 옵니다.

| 코드 | 나오는 곳 | 뜻 |
|---|---|---|
| `not_logged_in` | RPC | 토큰 없이 부름 |
| `nickname_invalid` | `create_profile`, profiles PATCH | 앞뒤 공백을 자른 뒤 2~12자가 아니거나, 제어 문자·보이지 않는 글자가 있음 |
| `nickname_taken` | `create_profile`, profiles PATCH | 대소문자 상관없이 같은 닉네임이 있음 |
| `profile_exists` | `create_profile` | 이미 프로필이 있음 |
| `no_profile` | `send_friend_request`, `set_showcase` | 내 프로필이 아직 없음 |
| `not_owner` | `set_role` | owner가 아님 |
| `role_invalid` | `set_role` | `user`/`admin`/`owner`가 아님 (`pet_admin`도 거절) |
| `last_owner` | `set_role` | 마지막 owner를 내리려 함 |
| `not_found` | `set_role`, `send_friend_request`, `respond_friend_request` | 사람(프로필) 또는 내가 받은 대기 중 요청이 없음 |
| `self` | `send_friend_request` | 나에게 요청 |
| `already_friends` | `send_friend_request` | 이미 친구 |
| `already_requested` | `send_friend_request` | 이미 보낸 요청이 있음 |
| `too_many_requests` | `send_friend_request` | 보낸 대기 중 요청이 50개 이상 |
| `not_friend` | `friend_farm` | 수락된 친구가 아님 |
| `showcase_invalid` | `set_showcase` | 동물이 5마리 넘음·겹침, id 모양이 틀림, 작물 이름이 비었거나 40자 초과 |
| `showcase_not_owned` | `set_showcase` | 서버 기록(`saves.farm`)에 없는 작물·동물(기록이 없어도) |
| `scope_invalid` | `leaderboard` | `global`/`friends`가 아님 |
| `pet_invalid` | pets 쓰기 | `motions` 모양이 틀림 |
| `pet_id_immutable` | pets 고치기 | `id`를 바꾸려 함 |
| `device_invalid` | `push_presses`, `report_device` | 기기 id가 없거나 1~100자가 아님 |
| `device_info_invalid` | `report_device` | 버전이 32자, 운영체제나 판이 16자를 넘음 |
| `presses_invalid` | `push_presses` | 횟수·보석이 없거나 음수, 또는 묶음 번호가 1보다 작음 |
| `presses_too_many` | `push_presses` | 한 번에 키 입력 200000, 클릭 20000, 보석 100을 넘음 |

서버 함수의 오류 코드(`{"error": ...}`)는 다음과 같습니다.

| 코드 | HTTP | 뜻 |
|---|---|---|
| `unauthorized` | 401 | 토큰이 없거나 틀리거나 만료됨 |
| `secondary_unauthorized` | 401 | 합칠 계정 토큰이 틀림 |
| `bad_request` | 400 | 본문 JSON이 틀림 |
| `keep_save_invalid` | 400 | `keep_save` 값이 틀림 |
| `same_user` | 400 | 두 토큰이 같은 사용자 |
| `not_found` | 400 | 사용자가 없음 |
| `not_new` | 409 | 프로필이 있거나 만든 지 15분이 지남 |
| `merge_failed` | 500 | 옮기기 실패. 아무것도 바뀌지 않음 |
| `delete_failed` | 500 | 사용자 삭제 실패. 합치기라면 옮기기는 끝났으니 같은 요청을 다시 보냄 |
| `server_error` | 500 | 그 밖의 서버 오류 |
| `method_not_allowed` | 405 | POST가 아님 |

권한이 없는 표 접근은 `{"code": "42501"}`(HTTP 401/403)입니다. 형식 검사 실패는 `23514`(check), 남의 줄 쓰기는 `42501`(RLS)입니다.

### 로컬에서 서버 점검하기

Docker Desktop을 켠 뒤, 프로젝트 폴더에서 실행합니다.

```powershell
npx supabase start -x realtime,studio,imgproxy,mailpit,logflare,vector,supavisor
npx supabase test db                       # supabase/tests 의 pgTAP 점검
npx supabase db lint                       # SQL 함수 검사
npx supabase stop --no-backup              # 끄기 (로컬 데이터 지움)
```

- 이 Windows PC에서는 `127.0.0.1:54321`로는 응답이 없고 `localhost:54321`로 응답합니다. 그래서 `start`가 "health check" 오류로 끝날 수 있습니다.
  - 이때는 `--ignore-health-check`를 붙이고, 주소는 `http://localhost:54321`을 씁니다.
- 로컬 Edge Function에는 예전 이름의 키(`SUPABASE_SERVICE_ROLE_KEY`)가 들어갑니다. 실제 프로젝트에서는 새 이름(`SUPABASE_SECRET_KEYS`)이 들어갑니다. 함수는 둘 다 읽습니다.
