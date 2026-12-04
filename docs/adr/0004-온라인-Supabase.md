# ADR 0004: 온라인 기능은 Supabase로 (서버 쪽)

- 상태: 채택 (2026-12-04)
- 관련: 계획 [2026-12-04-온라인-계정-동기화-친구-펫서버](../plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md), 설정 안내 [online-setup.md](../online-setup.md)
- 코드: `supabase/migrations/20261204000000_init.sql`, `supabase/functions/`, `supabase/tests/`, `supabase/config.jsonc`
- 기록 확인: vault에 이 저장소의 온라인 기능 관련 기록이 없다.

## 맥락

쌀먹에 계정, PC·Mac 기록 공유, 친구·순위, 서버에 올리는 펫을 더한다. 사용자 결정은 다음과 같다.

- 비용은 0원이다(Supabase 무료 플랜).
- 로그인은 Google과 카카오만 쓴다. 한 사람은 계정(Supabase 사용자 id) 하나만 갖는다. 다른 로그인 방법은 그 계정에 붙인다(직접 연결). 이미 둘로 나뉜 계정은 합친다.
- 앱에는 공개 키(publishable key)만 넣는다. 관리자 키(secret / service role)는 저장소와 앱 어디에도 두지 않는다.
- 저장하는 것은 키를 누른 *횟수*뿐이다. 어떤 키를 눌렀는지는 서버에도 저장하지 않는다.

앱(파이썬 클라이언트)은 다른 작업에서 만든다. 이 ADR은 서버 쪽(표, 권한, RPC, Edge Function)만 다룬다.

## 결정

1. **권한은 모두 DB의 RLS로 막는다.** 다섯 표(`profiles`, `saves`, `stats`, `friendships`, `pets`) 모두 RLS를 켠다. Supabase는 `public`의 새 표를 `anon`/`authenticated`에게 모두 열어 두므로, 마이그레이션이 먼저 `revoke all`을 하고 필요한 권한만 다시 준다.
   - 열(column) 단위 권한도 쓴다. 예: `profiles`는 `nickname`, `public_rank`만 고칠 수 있다. 그래서 `role`은 REST로 바꿀 수 없고, `set_role` RPC(owner만)로만 바뀐다.
   - `pets`는 지우는 권한 자체가 없다. 숨기기(`status = 'hidden'`)로 대신한다.
2. **상태를 바꾸는 규칙은 `security definer` 함수로 만든다.** 모두 `set search_path = ''`이고 이름을 스키마까지 적는다.
   - RLS 정책 안에서 쓰는 도우미(`role_of`, `is_pet_admin`, `are_friends`, `is_public`, `pet_path_ok`)와 트리거 함수는 `private` 스키마에 둔다. 이 스키마는 API(PostgREST)에 노출되지 않는다.
   - `private` 함수는 기본 실행 권한을 거두고, 정책 도우미만 `authenticated`에게 연다. 처음에는 거두는 줄이 `merge_accounts`를 만들기 전에 있어서, 로그인한 사용자가 그 함수를 부를 수 있었다. 테스트가 잡았고, 지금은 파일 맨 끝에서 거둔다.
3. **순위 요약 `stats`는 `saves` 트리거만 쓴다.**
   - 앱이 올린 `farm`에서 동물 id(1마리 이상, `^[a-z0-9_]{1,32}$`), 동물 수, 스킨을 꺼낸다. 레벨·총 입력은 `saves`에서, 닉네임은 `profiles`에서 가져온다.
   - 치트 검사: 지난 저장 뒤 늘어난 `total`이 `지난 초 × 50 + 1000`보다 크면 `flagged = true`로 표시한다. 저장은 막지 않고, 표시는 한 번 켜지면 남는다. 전체 순위에서만 뺀다.
   - 시각은 언제나 서버 시계(`now()`)다. `saves.updated_at`은 트리거가 덮어쓰므로, 앱의 "다른 기기에서 하고 있어요" 판단 기준이 된다.
4. **없을 수 있는 한 줄은 JSON으로 돌려준다.**
   - `my_profile()`과 `friend_farm()`은 `jsonb`를 돌려준다. 표 모양(composite)으로 돌려주면 PostgREST가 빈 값을 `{"user_id": null, ...}`로 보낸다(로컬에서 확인함).
   - JSON으로 돌려주면 없을 때 응답 본문이 그대로 `null`이다.
5. **오류는 `P0001` + 짧은 영어 코드**(`nickname_taken` 등)다.
   - PostgREST는 HTTP 400과 `{"code":"P0001","message":"<코드>"}`로 보낸다.
   - 권한이 없으면 `42501`(HTTP 401/403)이다.
6. **Edge Function 세 개**(`account-delete`, `account-cleanup-new`, `account-merge`)는 Deno로 만든다.
   - 관리자 키는 함수 환경 변수에서 읽는다. 새 키(`SUPABASE_SECRET_KEYS`의 `default`)를 먼저 쓰고, 없으면 예전 `SUPABASE_SERVICE_ROLE_KEY`를 쓴다. 로컬 스택은 아직 예전 이름만 넣어 준다(확인함).
   - 새 API 키(`sb_publishable_…`/`sb_secret_…`)는 JWT가 아니다. 그래서 플랫폼의 `verify_jwt` 검사를 끈다(`config.jsonc`의 `functions`, 배포할 때 `--no-verify-jwt`).
   - 대신 함수 안에서 `auth.getUser(<사용자 토큰>)`로 Auth 서버에 물어 사용자를 확인한다.
7. **계정 합치기는 DB 함수 하나로 옮기고, 그다음 사용자를 지운다.**
   - `private.merge_accounts`가 한 트랜잭션 안에서 다음을 한다.
     - 친구 관계를 옮긴다. 겹치는 관계는 수락 쪽을 남기고, 둘 사이의 관계는 지운다.
     - 권한은 높은 쪽(owner > pet_admin > user)을 남긴다.
     - 고른 기록을 옮긴다. 옮긴 뒤 치트 표시는 두 계정의 원래 값으로 되돌린다.
     - 만든 펫과 올린 파일의 주인을 주 계정으로 바꾼다.
     - 합칠 계정의 프로필·기록·요약을 지운다.
   - 그래서 auth 사용자를 지우기 전에도 순위에 같은 사람이 두 번 나오지 않는다.
   - PostgREST는 `public`만 노출하므로, Edge Function은 `service_role`만 실행할 수 있는 입구 `public.admin_merge_accounts`로 부른다.
   - 같은 인자로 다시 불러도 안전하다. 사용자 삭제가 실패하면 같은 요청을 다시 보내면 된다.
8. **Storage 파일 주인.** Supabase는 Storage 파일의 주인인 사용자를 지울 수 없다고 안내한다.
   - 그래서 계정을 지우기 전에 `public.admin_prepare_delete`가 `pets` 버킷 파일의 주인을 비운다. 펫 그림은 모두가 쓰므로 지우지 않는다.
   - 다른 버킷에 그 사람이 올린 파일이 있으면 그 목록을 돌려준다. Edge Function이 Storage API로 지운다. 지금은 다른 버킷이 없다.
9. **`pets` 버킷**은 공개 읽기다.
   - 파일 하나는 2MB까지, 형식은 `image/gif`, `image/png`만 받는다.
   - 경로는 `<펫 id>/<펫 id>_무엇.gif|png` 한 단계만 된다.
   - 올리기와 덮어쓰기(`x-upsert`)는 pet_admin과 owner만 할 수 있다.
10. **로컬 설정은 `supabase/config.jsonc`에 둔다.** 지금 CLI(3.x)가 `config.toml` 대신 만드는 형식이다.
    - 직접 연결(manual linking)을 켠다.
    - 콜백 주소 `http://localhost:53682~53684/callback`을 넣는다.
    - Google·카카오 항목은 비밀 값이 없으므로 로컬에서는 끈다.

## 계약과 달라진 점 (앱 쪽과 맞출 것)

- `pets.weight`는 `int`가 아니라 `double precision`이고, 범위는 `0 < weight ≤ 1000`이다.
  - 지금 `animals.json`에 `0.1`, `0.4`, `0.5` 가중치가 있다.
  - `devtools/pets.parse_weight`도 0보다 큰 소수를 받고, `core/animals.load_animals`는 0 이하를 1로 바꾼다.
- `my_profile()`, `friend_farm()`은 `jsonb`를 돌려준다. 결정 4의 까닭이다. 응답 JSON의 키 이름은 표의 열 이름과 같다.
- `pets.motions`에는 `walk`/`idle`/`rest` 말고 선택 칸 `sheet`(`{"path": "<id>/<id>_sheet.png"}`)도 넣을 수 있다.
  - 칸마다 `fps`를 적을 수 있다(`animals.json`의 `fps`/`frames`가 모션별 사전이라서).
  - 표의 `fps` 열은 모든 모션에 쓰는 기본값이다.
- 더한 것: `saves.user_id` 기본값 `auth.uid()`, RPC `my_friends()`, service_role 전용 `admin_merge_accounts`, `admin_prepare_delete`.

## 기각한 대안

- **자체 서버(Flask 등) + 호스팅:** 무료로 계속 켜 둘 곳이 마땅치 않다. 로그인(OAuth)·저장소·보안을 직접 만들어야 한다.
- **Firebase:** 카카오 로그인이 기본 제공되지 않는다. 규칙 언어가 따로라서 SQL로 테스트하기 어렵다. Supabase는 Google과 카카오를 모두 기본 제공한다.
- **앱이 표를 직접 쓰고 검사는 앱에서:** 앱의 공개 키는 누구나 꺼낼 수 있다. 그러므로 검사는 서버(RLS, 트리거)에 있어야 한다.
- **친구 요청을 REST insert로:** "상대가 이미 요청했으면 수락"과 중복 막기를 정책만으로 하기 어렵다. 그래서 RPC로 한다.
- **합치기를 Edge Function에서 여러 REST 호출로:** 중간에 실패하면 반쯤 옮겨진 상태가 남는다. 그래서 DB 함수 하나(한 트랜잭션)로 한다.
- **Edge Function이 `SUPABASE_DB_URL`로 DB에 직접 연결:** Postgres 드라이버 의존성이 늘고 연결 수를 쓴다. `public.admin_*` 입구를 service_role에게만 여는 쪽이 간단하다.
- **`verify_jwt` 켜 두기:** 새 API 키와 함께 쓰면 플랫폼 검사가 키를 JWT로 읽으려다 거절할 수 있다(Supabase 안내). 그래서 끄고 함수 안에서 확인한다.
- **닉네임을 한글·영문·숫자로만 제한:** 지금은 길이(2~12자), 앞뒤 공백, 제어 문자와 보이지 않는 글자만 막는다. 글자 종류 제한은 필요해지면 정한다.

## 결과

- 로컬 Supabase 스택(CLI 3.5.0, Postgres 17)에서 다음을 확인했다.
  - pgTAP 117개가 통과했다(`npx supabase test db`).
  - REST·Storage·Edge Function 통합 점검 36개가 통과했다(임시 스크립트).
  - `supabase db lint`에 오류가 없다.
  - `deno check`가 통과했다.
- 실제 Google·카카오 로그인, 직접 연결, 같은 이메일 자동 연결은 로컬에서 확인할 수 없다. 제공자 비밀 값이 필요하기 때문이다. 주인이 실제 프로젝트를 설정한 뒤 확인한다.
- 무료 플랜은 1주일 동안 요청이 없으면 일시 정지된다. 앱은 서버에 닿지 않으면 오프라인처럼 동작해야 한다(앱 쪽 작업).
- 마지막 owner가 계정을 지우는 것은 막지 않는다. 그 뒤에는 주인이 SQL 한 줄로 owner를 다시 정한다.
- 이미 발급된 access token은 계정을 지워도 만료(기본 1시간)까지 유효하다(Supabase 안내). 하지만 그 사이에도 표의 줄은 이미 지워졌다.

## 참고 문서 (2026-12-04 확인)

- API 키와 Edge Function: <https://supabase.com/docs/guides/getting-started/migrating-to-new-api-keys>, <https://supabase.com/docs/guides/functions/secrets>
- 직접 연결(identity linking): <https://supabase.com/docs/guides/auth/auth-identity-linking>
- 카카오 로그인: <https://supabase.com/docs/guides/auth/social-sign-in/auth-kakao>
- Google 로그인: <https://supabase.com/docs/guides/auth/social-sign-in/auth-google>
- 사용자 삭제와 Storage 파일 주인: <https://supabase.com/docs/guides/auth/managing-user-data>
- RLS, security definer 함수: <https://supabase.com/docs/guides/database/postgres/row-level-security>
- 데이터베이스 테스트(pgTAP): <https://supabase.com/docs/guides/database/testing>
