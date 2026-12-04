-- 매크로 막기 (서버 기준): 속도 기준(초당 60 + 1000), 하루 상한(500000, 한국 시각), 처음 기록, 켜 있음 알림,
-- stats 직접 쓰기 막기, 본인 표시 읽기, 계정 합치기 뒤 하루 기준. 실행: npx supabase test db
-- 한 트랜잭션 안에서는 now() 가 같으므로 "흐른 시간"과 "지난 날"은 stats 의 updated_at / day_start 를 직접 옮겨서 만듭니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(33);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- A(속도), D(하루 상한), E(날 바뀜), F(며칠 만에 올림), H(켜 있음·읽기), B(같이 치는 기기), C(남), M·S(합치기)
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a6000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a6@test.local', now(), now()),
  ('b6000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b6@test.local', now(), now()),
  ('c6000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c6@test.local', now(), now()),
  ('d6000000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd6@test.local', now(), now()),
  ('e6000000-0000-0000-0000-00000000000e', 'authenticated', 'authenticated', 'e6@test.local', now(), now()),
  ('f6000000-0000-0000-0000-00000000000f', 'authenticated', 'authenticated', 'f6@test.local', now(), now()),
  ('16000000-0000-0000-0000-000000000001', 'authenticated', 'authenticated', 'h6@test.local', now(), now()),
  ('26000000-0000-0000-0000-000000000002', 'authenticated', 'authenticated', 'm6@test.local', now(), now()),
  ('36000000-0000-0000-0000-000000000003', 'authenticated', 'authenticated', 's6@test.local', now(), now());
insert into public.profiles (user_id, nickname, public_rank) values
  ('a6000000-0000-0000-0000-00000000000a', 'Ari', true),
  ('b6000000-0000-0000-0000-00000000000b', 'Bora', true),
  ('c6000000-0000-0000-0000-00000000000c', 'Chan', false),
  ('d6000000-0000-0000-0000-00000000000d', 'Dami', true),
  ('e6000000-0000-0000-0000-00000000000e', 'Eun', true),
  ('f6000000-0000-0000-0000-00000000000f', 'Fay', true),
  ('16000000-0000-0000-0000-000000000001', 'Hana', true),
  ('26000000-0000-0000-0000-000000000002', 'Main', true),
  ('36000000-0000-0000-0000-000000000003', 'Sub', true);

-- ---------- 처음 기록 ----------
insert into public.saves (user_id, farm, level, total) values
  ('a6000000-0000-0000-0000-00000000000a', '{"coins": 1}', 1, 900000);
select is((select flagged from public.stats where user_id = 'a6000000-0000-0000-0000-00000000000a'), false,
          '처음 올린 기록은 지나치게 크지 않으면 표시 없음 (큰 것은 10_tamper_guard)');
select results_eq($$ select day_start, day_base, day_allow from public.stats
                     where user_id = 'a6000000-0000-0000-0000-00000000000a' $$,
                  $$ values ((now() at time zone 'Asia/Seoul')::date, 900000::bigint, 500000::bigint) $$,
                  '처음 기록이 그날(한국 시각)의 기준');

-- ---------- 속도: 초당 60 + 1000 ----------
update public.stats set updated_at = now() - interval '10 seconds'
 where user_id = 'a6000000-0000-0000-0000-00000000000a';
update public.saves set total = 900000 + 1600, farm = '{"coins": 2}'
 where user_id = 'a6000000-0000-0000-0000-00000000000a';
select is((select flagged from public.stats where user_id = 'a6000000-0000-0000-0000-00000000000a'), false,
          '10초에 1600 늘어난 것은 괜찮음 (한도 10*60+1000)');
update public.stats set updated_at = now() - interval '10 seconds'
 where user_id = 'a6000000-0000-0000-0000-00000000000a';
update public.saves set total = 901600 + 1601, farm = '{"coins": 3}'
 where user_id = 'a6000000-0000-0000-0000-00000000000a';
select is((select flagged from public.stats where user_id = 'a6000000-0000-0000-0000-00000000000a'), true,
          '10초에 1601 늘어나면 표시');
select is((select total from public.saves where user_id = 'a6000000-0000-0000-0000-00000000000a'), 903201::bigint,
          '표시만 하고 저장은 막지 않음');

-- ---------- 하루 상한: 같은 날 500000 까지 (속도는 3시간 지난 것으로 넉넉히: 10800*60+1000) ----------
insert into public.saves (user_id, farm, level, total) values
  ('d6000000-0000-0000-0000-00000000000d', '{"coins": 1}', 1, 1000);
update public.stats set updated_at = now() - interval '3 hours'
 where user_id = 'd6000000-0000-0000-0000-00000000000d';
update public.saves set total = 1000 + 500000, farm = '{"coins": 2}'
 where user_id = 'd6000000-0000-0000-0000-00000000000d';
select is((select flagged from public.stats where user_id = 'd6000000-0000-0000-0000-00000000000d'), false,
          '하루에 500000 늘어난 것까지는 괜찮음');
select results_eq($$ select day_base, day_allow from public.stats where user_id = 'd6000000-0000-0000-0000-00000000000d' $$,
                  $$ values (1000::bigint, 500000::bigint) $$, '같은 날에는 그날 기준을 그대로 둠');
update public.stats set updated_at = now() - interval '3 hours'
 where user_id = 'd6000000-0000-0000-0000-00000000000d';
update public.saves set total = 1000 + 500001, farm = '{"coins": 3}'
 where user_id = 'd6000000-0000-0000-0000-00000000000d';
select is((select flagged from public.stats where user_id = 'd6000000-0000-0000-0000-00000000000d'), true,
          '하루에 500000 을 넘으면 표시 (속도는 괜찮아도)');

-- ---------- 날이 바뀜: 지난번 total 부터 다시 셈 ----------
insert into public.saves (user_id, farm, level, total) values
  ('e6000000-0000-0000-0000-00000000000e', '{"coins": 1}', 1, 1000);
update public.stats set updated_at = now() - interval '3 hours'
 where user_id = 'e6000000-0000-0000-0000-00000000000e';
update public.saves set total = 400000, farm = '{"coins": 2}'
 where user_id = 'e6000000-0000-0000-0000-00000000000e';
update public.stats set day_start = day_start - 1, updated_at = now() - interval '3 hours'
 where user_id = 'e6000000-0000-0000-0000-00000000000e';
update public.saves set total = 400000 + 400000, farm = '{"coins": 3}'
 where user_id = 'e6000000-0000-0000-0000-00000000000e';
select is((select flagged from public.stats where user_id = 'e6000000-0000-0000-0000-00000000000e'), false,
          '어제 399000 + 오늘 400000: 날이 바뀌면 새로 셈');
select results_eq($$ select day_start, day_base, day_allow from public.stats
                     where user_id = 'e6000000-0000-0000-0000-00000000000e' $$,
                  $$ values ((now() at time zone 'Asia/Seoul')::date, 400000::bigint, 500000::bigint) $$,
                  '새 날의 기준은 지난번 total, 하루가 안 지났으면 한도는 그대로');

-- ---------- 며칠 만에 올림: 흐른 날 수만큼 한도를 늘림 ----------
insert into public.saves (user_id, farm, level, total) values
  ('f6000000-0000-0000-0000-00000000000f', '{"coins": 1}', 1, 1000);
update public.stats set day_start = day_start - 3, updated_at = now() - interval '3 days'
 where user_id = 'f6000000-0000-0000-0000-00000000000f';
update public.saves set total = 1000 + 1900000, farm = '{"coins": 2}'
 where user_id = 'f6000000-0000-0000-0000-00000000000f';
select is((select flagged from public.stats where user_id = 'f6000000-0000-0000-0000-00000000000f'), false,
          '3일 오프라인으로 친 1900000 을 한 번에 올려도 괜찮음');
select is((select day_allow from public.stats where user_id = 'f6000000-0000-0000-0000-00000000000f'), 2000000::bigint,
          '한도 = 500000 * (1 + 흐른 날 수 3)');
update public.stats set updated_at = now() - interval '3 hours'
 where user_id = 'f6000000-0000-0000-0000-00000000000f';
update public.saves set total = 1000 + 2000001, farm = '{"coins": 3}'
 where user_id = 'f6000000-0000-0000-0000-00000000000f';
select is((select flagged from public.stats where user_id = 'f6000000-0000-0000-0000-00000000000f'), true,
          '늘린 한도도 넘으면 표시');

-- ---------- 켜 있음 알림·기기 표시만 바뀐 저장은 하루 칸을 건드리지 않음 ----------
insert into public.saves (user_id, farm, level, total, device_id, device_name) values
  ('16000000-0000-0000-0000-000000000001', '{"coins": 1}', 1, 1000, 'pc', '회사PC');
update public.stats set day_start = '2000-01-01', day_base = 7, day_allow = 9, updated_at = '2000-01-01'
 where user_id = '16000000-0000-0000-0000-000000000001';
select set_config('request.jwt.claims', '{"sub":"16000000-0000-0000-0000-000000000001","role":"authenticated"}', true);
set local role authenticated;
select ok(public.touch_save('pc') is not null, '주 기기가 켜 있음을 알림');
select lives_ok($$ update public.saves set device_name = '집PC' $$, '기기 이름만 바꿔 올림');
reset role;
select results_eq($$ select day_start, day_base, day_allow, updated_at from public.stats
                     where user_id = '16000000-0000-0000-0000-000000000001' $$,
                  $$ values ('2000-01-01'::date, 7::bigint, 9::bigint, '2000-01-01'::timestamptz) $$,
                  '농장·총 입력·레벨이 그대로면 하루 칸과 시각은 그대로');

-- ---------- 사용자는 stats 를 직접 못 씀, 본인 표시만 읽음 ----------
set local role authenticated;
select throws_ok($$ update public.stats set flagged = false $$, '42501', null, '표시를 직접 끌 수 없음');
select throws_ok($$ update public.stats set day_allow = 999999999 $$, '42501', null, '하루 한도를 직접 고칠 수 없음');
select throws_ok($$ insert into public.stats (user_id, flagged)
                   values ('16000000-0000-0000-0000-000000000001', false) $$, '42501', null, 'stats 에 직접 넣을 수 없음');
select throws_ok($$ delete from public.stats $$, '42501', null, 'stats 를 직접 지울 수 없음');
select throws_ok($$ select day_base from public.stats $$, '42501', null, '하루 칸은 읽을 수 없음 (기준 숫자를 숨김)');
select ok(not (public.friend_farm('16000000-0000-0000-0000-000000000001') ? 'day_allow')
          and public.friend_farm('16000000-0000-0000-0000-000000000001') ? 'flagged',
          '농장 요약에도 하루 칸은 없음');
select is((select count(*) from public.stats where user_id = 'c6000000-0000-0000-0000-00000000000c'), 0::bigint,
          '남(비공개, 친구 아님)의 줄은 안 보임');
select set_config('request.jwt.claims', '{"sub":"a6000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
select is((select flagged from public.stats where user_id = 'a6000000-0000-0000-0000-00000000000a'), true,
          '앱이 읽는 길(본인 줄의 flagged): 켜진 표시');
select set_config('request.jwt.claims', '{"sub":"16000000-0000-0000-0000-000000000001","role":"authenticated"}', true);
select is((select flagged from public.stats where user_id = '16000000-0000-0000-0000-000000000001'), false,
          '앱이 읽는 길(본인 줄의 flagged): 꺼진 표시');
reset role;

-- ---------- push_presses: 초당 60 + 1000 (처음 보는 기기는 1시간: 217000, 한 번에 보내는 상한 200000 보다 큼) ----------
insert into public.saves (user_id, farm, level, total) values
  ('b6000000-0000-0000-0000-00000000000b', '{"coins": 1}', 1, 100);
select set_config('request.jwt.claims', '{"sub":"b6000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is(public.push_presses('mac', '맥북', 200000, 0, 1) -> 'applied', 'true'::jsonb,
          '처음 보는 기기: 한 번에 보낼 수 있는 최대 200000');
reset role;
select is((select flagged from public.stats where user_id = 'b6000000-0000-0000-0000-00000000000b'), false,
          '처음 보낸 200000 은 표시 없음');
update public.press_inbox set updated_at = now() - interval '10 seconds'
 where user_id = 'b6000000-0000-0000-0000-00000000000b';
set local role authenticated;
select lives_ok($$ select public.push_presses('mac', '맥북', 1600, 0, 2) $$, '10초 뒤 1600');
reset role;
select is((select flagged from public.stats where user_id = 'b6000000-0000-0000-0000-00000000000b'), false,
          '10초에 1600 은 괜찮음');
update public.press_inbox set updated_at = now() - interval '10 seconds'
 where user_id = 'b6000000-0000-0000-0000-00000000000b';
set local role authenticated;
select lives_ok($$ select public.push_presses('mac', '맥북', 1601, 0, 3) $$, '10초 뒤 1601 (막지는 않음)');
reset role;
select is((select flagged from public.stats where user_id = 'b6000000-0000-0000-0000-00000000000b'), true,
          '10초에 1601 은 표시');

-- ---------- 계정 합치기: 옮긴 기록이 그날의 기준이 됨 ----------
insert into public.saves (user_id, farm, level, total) values
  ('26000000-0000-0000-0000-000000000002', '{"coins": 1}', 1, 300),
  ('36000000-0000-0000-0000-000000000003', '{"coins": 9}', 9, 900000);
set local role service_role;
select is(public.admin_merge_accounts('26000000-0000-0000-0000-000000000002',
                                      '36000000-0000-0000-0000-000000000003', 'secondary') ->> 'kept_save',
          'secondary', '합칠 계정 기록을 남기고 합침');
reset role;
update public.stats set updated_at = now() - interval '1 hour'
 where user_id = '26000000-0000-0000-0000-000000000002';
update public.saves set total = 900000 + 1000, farm = '{"coins": 10}'
 where user_id = '26000000-0000-0000-0000-000000000002';
select results_eq($$ select flagged, day_base from public.stats where user_id = '26000000-0000-0000-0000-000000000002' $$,
                  $$ values (false, 900000::bigint) $$, '합친 뒤 다음 올리기도 하루 상한에 걸리지 않음');

select * from finish();
rollback;
