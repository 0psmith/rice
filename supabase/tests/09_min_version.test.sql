-- 최소 버전 막기: app_config 'min_app_version' 보다 낮은 앱의 저장 거절. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(12);

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a9000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a9@test.local', now(), now()),
  ('b9000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b9@test.local', now(), now());
insert into public.profiles (user_id, nickname) values
  ('a9000000-0000-0000-0000-00000000000a', 'Va'),
  ('b9000000-0000-0000-0000-00000000000b', 'Vb');
-- 예전 버전으로 이미 올려 둔 기록 (서버 안의 일로 넣음: 막지 않음)
insert into public.saves (user_id, farm, level, total, app_version, device_id) values
  ('b9000000-0000-0000-0000-00000000000b', '{"coins": 1}', 1, 100, '2.5.1', 'dev-b');

select is((select value from public.app_config where key = 'min_app_version'), '2.6.0', '처음 최소 버전은 2.6.0');

select set_config('request.jwt.claims', '{"sub":"a9000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ insert into public.saves (user_id, farm, level, total, app_version)
                    values ('a9000000-0000-0000-0000-00000000000a', '{"coins": 1}', 1, 10, '2.5.1') $$,
                 'P0001', 'save_version_older', '낮은 버전은 처음 올리기도 막힘');
select throws_ok($$ insert into public.saves (user_id, farm, level, total, app_version)
                    values ('a9000000-0000-0000-0000-00000000000a', '{"coins": 1}', 1, 10, '2.4') $$,
                 'P0001', 'save_version_older', '두 자리 예전 버전(2.4)도 막힘');
select throws_ok($$ insert into public.saves (user_id, farm, level, total, app_version)
                    values ('a9000000-0000-0000-0000-00000000000a', '{"coins": 1}', 1, 10, null) $$,
                 'P0001', 'save_version_older', '버전이 없으면 막힘');
select lives_ok($$ insert into public.saves (user_id, farm, level, total, app_version)
                   values ('a9000000-0000-0000-0000-00000000000a', '{"coins": 1}', 1, 10, '2.6.0') $$,
                '최소 버전은 올릴 수 있음');
select lives_ok($$ update public.saves set total = 20, farm = '{"coins": 2}', app_version = '2.10.1'
                    where user_id = 'a9000000-0000-0000-0000-00000000000a' $$, '더 높은 버전(2.10.1, 숫자 비교)도 됨');
select is((select value from public.app_config where key = 'min_app_version'), '2.6.0', '로그인한 사람은 설정을 읽을 수 있음');
select throws_ok($$ update public.app_config set value = '1.0.0' $$, '42501', null, '설정은 고칠 수 없음');
reset role;

select set_config('request.jwt.claims', '{"sub":"b9000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ update public.saves set total = 200, farm = '{"coins": 9}'
                    where user_id = 'b9000000-0000-0000-0000-00000000000b' $$,
                 'P0001', 'save_version_older', '예전 버전 앱은 기록을 바꿔 올릴 수 없음 (앱은 업데이트 안내를 보여 줌)');
select lives_ok($$ select public.touch_save('dev-b') $$, '기록이 그대로인 켜 있음 알림은 막지 않음');
select lives_ok($$ update public.saves set total = 300, farm = '{"coins": 3}', app_version = '2.6.0'
                    where user_id = 'b9000000-0000-0000-0000-00000000000b' $$, '업데이트한 뒤에는 다시 올릴 수 있음');
reset role;

update public.app_config set value = '9.0.0' where key = 'min_app_version';
select set_config('request.jwt.claims', '', true);                      -- 로그인한 사용자가 아님
select lives_ok($$ update public.saves set total = 1, app_version = '2.6.0'
                   where user_id = 'b9000000-0000-0000-0000-00000000000b' $$,
                '서버 안의 일(로그인한 사용자가 아님)은 막지 않음');

select * from finish();
rollback;
