-- 기기 버전 기록: devices, report_device. 실행: npx supabase test db
-- 한 트랜잭션 안에서는 now() 가 같으므로 "오래 전에 본 기기"는 last_seen 을 직접 옮겨서 만듭니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(18);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a7000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a7@test.local', now(), now()),
  ('b7000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b7@test.local', now(), now()),
  ('c7000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c7@test.local', now(), now());

-- ---------- A로 로그인 ----------
select set_config('request.jwt.claims', '{"sub":"a7000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;

select throws_ok($$ select public.report_device('', 'PC', '2.6.0', 'windows', 'installed') $$, 'P0001', 'device_invalid',
                 '빈 기기 id 는 안 됨');
select throws_ok($$ select public.report_device(null, 'PC', '2.6.0', 'windows', 'installed') $$, 'P0001', 'device_invalid',
                 'null 기기 id 는 안 됨');
select throws_ok($$ select public.report_device(repeat('x', 101), 'PC', '2.6.0', 'windows', 'installed') $$, 'P0001',
                 'device_invalid', '기기 id 는 100자까지');
select throws_ok($$ select public.report_device('pc', 'PC', repeat('9', 33), 'windows', 'installed') $$, 'P0001',
                 'device_info_invalid', '버전은 32자까지');
select throws_ok($$ select public.report_device('pc', 'PC', '2.6.0', repeat('w', 17), 'installed') $$, 'P0001',
                 'device_info_invalid', '운영체제는 16자까지');
select throws_ok($$ select public.report_device('pc', 'PC', '2.6.0', 'windows', repeat('e', 17)) $$, 'P0001',
                 'device_info_invalid', '판은 16자까지');

select lives_ok($$ select public.report_device('pc', repeat('가', 120), '2.6.0', 'windows', 'installed') $$, '처음 알림');
select results_eq($$ select char_length(device_name), app_version, os, edition from public.devices $$,
                  $$ values (100, '2.6.0'::text, 'windows'::text, 'installed'::text) $$, '넣은 값 (이름은 100자로 자름)');
reset role;
update public.devices set first_seen = '2000-01-01', last_seen = '2000-01-01'
 where user_id = 'a7000000-0000-0000-0000-00000000000a';
set local role authenticated;
select lives_ok($$ select public.report_device('pc', null, '2.6.1', 'windows', 'portable') $$, '업데이트 뒤 다시 알림');
select results_eq($$ select char_length(device_name), app_version, edition, first_seen, last_seen = now() from public.devices $$,
                  $$ values (100, '2.6.1'::text, 'portable'::text, '2000-01-01'::timestamptz, true) $$,
                  '버전·판·본 시각을 새로 함, 처음 본 시각과 (null 로 보낸) 이름은 그대로');

select throws_ok($$ insert into public.devices (user_id, device_id) values ('a7000000-0000-0000-0000-00000000000a', 'x') $$,
                 '42501', null, '직접 넣을 수 없음');
select throws_ok($$ update public.devices set app_version = '9.9.9' $$, '42501', null, '직접 고칠 수 없음');
select throws_ok($$ delete from public.devices $$, '42501', null, '직접 지울 수 없음');
reset role;

-- ---------- B로 로그인: 남의 줄 ----------
select set_config('request.jwt.claims', '{"sub":"b7000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is((select count(*) from public.devices), 0::bigint, '남의 기기 줄은 안 보임');
reset role;

-- ---------- C: 기기 줄은 20개까지 (가장 오래 보지 못한 줄을 지움) ----------
select set_config('request.jwt.claims', '{"sub":"c7000000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.report_device('d' || i, null, '2.6.0', 'mac', 'mac') from generate_series(1, 20) i $$,
                '기기 20개에서 알림');
reset role;
update public.devices set last_seen = now() - interval '1 day'
 where user_id = 'c7000000-0000-0000-0000-00000000000c' and device_id = 'd7';
set local role authenticated;
select lives_ok($$ select public.report_device('new', null, '2.6.0', 'mac', 'mac') $$, '21번째 기기');
select results_eq($$ select count(*)::int as n, bool_or(device_id = 'd7') as old, bool_or(device_id = 'new') as fresh from public.devices $$,
              $$ values (20, false, true) $$, '20줄로 남고 가장 오래 보지 못한 d7 이 지워짐');
reset role;

-- ---------- 로그인 안 함 ----------
set local role anon;
select throws_ok($$ select public.report_device('pc', 'PC', '2.6.0', 'windows', 'installed') $$, '42501', null,
                 '로그인 안 하면 못 부름');
reset role;

select * from finish();
rollback;
