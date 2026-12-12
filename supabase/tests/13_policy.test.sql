-- 정책 예약 적용: 정책 번호, 배율·뽑기 예약, 콘텐츠 예약(prev), 받아 간 사람 수, 펫 담당 없앰. 실행: npx supabase test db
-- 테스트 안에서 now() 는 늘 같으므로, "시간이 흐름"은 서버 안의 일(로그인한 사용자가 아님)로 effective_at 을 지난 때로 바꿔 흉내 냅니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(68);
-- 최소 버전 막기(09)는 이 파일에서 번호가 오르는지만 봄
delete from public.app_config where key = 'min_app_version';

create function pg_temp.head() returns bigint language sql as $$ select (public.policy_head() ->> 'version')::bigint $$;
create temp table mark (v bigint);
insert into mark values (0);

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a4000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a13@test.local', now(), now()),
  ('b4000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b13@test.local', now(), now()),
  ('c4000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c13@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a4000000-0000-0000-0000-00000000000a', 'Powner', 'owner'),
  ('b4000000-0000-0000-0000-00000000000b', 'Padmin', 'admin'),
  ('c4000000-0000-0000-0000-00000000000c', 'Puser', 'user');

-- ---------- 정책 번호, 로그인 안 해도 ----------
set local role anon;
select ok(public.policy_head() ?& array['version', 'now'], '로그인 안 해도 정책 번호를 읽음');
select is((public.policy_head() ->> 'now')::timestamptz, now(), '서버 시각을 같이 줌');
select ok(public.game_policy() ?& array['now', 'version', 'rates', 'next'], '로그인 안 해도 정책 전체를 읽음');
select is(public.game_policy() -> 'next', 'null'::jsonb, '처음에는 예약이 없음');
select throws_ok($$ select * from public.rate_schedule $$, '42501', null, '예약 표는 직접 못 읽음');
select throws_ok($$ select * from public.policy_head_state $$, '42501', null, '번호 표는 직접 못 읽음');
select throws_ok($$ select public.policy_seen(1, '2.9.0') $$, '42501', null, '로그인 안 하면 받았다고 알리지 않음');
reset role;

-- ---------- 배율 예약 ----------
update mark set v = pg_temp.head();
select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is((public.admin_set_rates('{"gacha_animal": 0.35, "gacha_cost": 2}') ->> 'at')::timestamptz,
          date_trunc('minute', now() + interval '2 minutes')
            + case when date_trunc('minute', now() + interval '2 minutes') < now() + interval '2 minutes'
                   then interval '1 minute' else interval '0' end,
          '예전 한 인자 부름도 됨: 시각을 안 주면 2분 뒤를 분 단위로 올린 때');
select is(public.game_rates() ->> 'gacha_animal', '0.2', '예약 시각 전에는 지금 배율 그대로');
select is(public.game_policy() -> 'next' -> 'rates' ->> 'gacha_animal', '0.35', '다음 예약에 새 값');
select is(public.game_policy() -> 'next' -> 'rates' ->> 'gacha_cost', '2', '다음 예약에 뽑기 가격 배수');
reset role;
select ok(pg_temp.head() > (select v from mark), '배율 예약은 정책 번호를 올림');

-- 시간이 흐름: 예약 시각이 지남
select set_config('request.jwt.claims', '', true);
update public.rate_schedule set effective_at = now() - interval '1 second' where effective_at > now();
set local role anon;
select is(public.game_rates() ->> 'gacha_animal', '0.35', '예약 시각이 지나면 새 배율 (예전 입구 game_rates)');
select is(public.game_rates() ->> 'exp', '1', '예전 네 칸도 그대로 있음');
select is(public.game_policy() -> 'next', 'null'::jsonb, '지난 예약은 다음 예약이 아님');
reset role;

select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is(public.admin_set_rates('{"exp": 3}', now() + interval '10 minutes') -> 'rates',
          '{"exp": 3, "grow": 1, "coin": 1, "gem": 1, "gacha_animal": 0.35, "gacha_coin": 1, "gacha_cost": 2}'::jsonb,
          '주지 않은 칸은 지금 배율에서 이어 받음');
select is(public.admin_set_rates('{"coin": 2}', now() + interval '1 hour') -> 'rates',
          '{"exp": 3, "grow": 1, "coin": 2, "gem": 1, "gacha_animal": 0.35, "gacha_coin": 1, "gacha_cost": 2}'::jsonb,
          '아직 안 온 예약이 있으면 그 값을 이어 받음');
select is(public.admin_set_rates('{"gem": 1.5}', now() + interval '2 hours') ->> 'exp', '3',
          '예전 관리 창이 읽는 맨 위 칸도 있음');
select is((public.game_policy() -> 'next' ->> 'at')::timestamptz, now() + interval '2 hours', '다음 예약 시각');
select is(public.game_rates() ->> 'exp', '1', '예약 전에는 경험치 배율 그대로');
select throws_ok($$ select public.admin_set_rates('{"exp": 1}', now() + interval '60 seconds') $$,
                 'P0001', 'policy_too_soon', '90초 안쪽은 거절');
select throws_ok($$ select public.admin_set_rates('{"exp": 1}', now() + interval '31 days') $$,
                 'P0001', 'policy_too_late', '30일 넘으면 거절');
select throws_ok($$ select public.admin_set_rates('{"gacha_animal": 0}') $$, 'P0001', 'rates_invalid', '동물 확률 0 거절');
select throws_ok($$ select public.admin_set_rates('{"gacha_animal": 1.5}') $$, 'P0001', 'rates_invalid', '동물 확률 1 넘으면 거절');
select throws_ok($$ select public.admin_set_rates('{"gacha_coin": 11}') $$, 'P0001', 'rates_invalid', '뽑기 코인 10 넘으면 거절');
select throws_ok($$ select public.admin_set_rates('{"gacha_cost": 0.05}') $$, 'P0001', 'rates_invalid', '뽑기 가격 0.1 아래 거절');
reset role;
select is((select count(*)::int from public.rate_schedule where effective_at > now()), 1, '새 예약이 남은 예약을 바꿈 (늘 하나)');
select is((select value from public.app_config where key = 'exp_cap_mult'), '15', '레벨 한도는 예약이어도 바로 올림');
select is((select detail -> 'rates' ->> 'gem' from public.admin_log where action = 'set_rates' order by id desc limit 1), '1.5',
          '관리 기록에 배율과 시각');

select set_config('request.jwt.claims', '{"sub":"c4000000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_set_rates('{"exp": 2}') $$, 'P0001', 'not_admin', '일반 사용자는 배율을 못 바꿈');
select throws_ok($$ select public.admin_policy_status() $$, 'P0001', 'not_admin', '일반 사용자는 받아 간 사람 수를 못 봄');
reset role;

-- ---------- 콘텐츠 예약 ----------
update mark set v = pg_temp.head();
select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ insert into public.content (kind, id, data) values ('skin', 'aurora', '{"name": "오로라", "price": 100}') $$,
                '관리자는 시각 없이 만듦');
select results_eq($$ select effective_at > now() + interval '90 seconds', prev is null from public.content where id = 'aurora' $$,
                  $$ values (true, true) $$, '새 줄은 2분 뒤에 나타나고 prev 는 없음');
select throws_ok($$ insert into public.content (kind, id, data, effective_at) values ('skin', 'soon', '{}', now() + interval '10 seconds') $$,
                 'P0001', 'policy_too_soon', '콘텐츠도 90초 안쪽은 거절');
select throws_ok($$ insert into public.content (kind, id, data, effective_at) values ('skin', 'late', '{}', now() + interval '40 days') $$,
                 'P0001', 'policy_too_late', '콘텐츠도 30일 넘으면 거절');
reset role;
select ok(pg_temp.head() > (select v from mark), '콘텐츠를 만들면 정책 번호가 오름');

-- 시간이 흐름: aurora 가 적용됨
select set_config('request.jwt.claims', '', true);
update public.content set effective_at = now() - interval '1 hour' where id = 'aurora';

select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ update public.content set data = '{"name": "오로라", "price": 200}', effective_at = now() + interval '10 minutes'
                   where id = 'aurora' $$, '적용된 줄을 10분 뒤로 예약해 고침');
select results_eq($$ select data ->> 'price', prev -> 'data' ->> 'price', prev ->> 'status', effective_at
                       from public.content where id = 'aurora' $$,
                  $$ values ('200'::text, '100'::text, 'active'::text, now() + interval '10 minutes') $$,
                  'prev 는 지금 적용 중인 모습(값 100)');
select lives_ok($$ update public.content set data = '{"name": "오로라", "price": 300}' where id = 'aurora' $$,
                '예약 중에 한 번 더 고침 (시각 안 줌)');
select results_eq($$ select data ->> 'price', prev -> 'data' ->> 'price', effective_at from public.content where id = 'aurora' $$,
                  $$ values ('300'::text, '100'::text, now() + interval '10 minutes') $$,
                  '두 번째 고침: prev 는 첫 모습 그대로, 남은 예약 시각도 그대로');
select lives_ok($$ insert into public.content (kind, id, data, effective_at)
                   values ('effect', 'snow2', '{"name": "눈2"}', now() + interval '1 day') $$, '하루 뒤에 나타날 효과');
select results_eq($$ select prev is null, effective_at from public.content where id = 'snow2' $$,
                  $$ values (true, now() + interval '1 day') $$, '정한 시각 그대로, prev 없음');
reset role;
update mark set v = pg_temp.head();
select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
update public.content set sort = sort where id = 'aurora';
reset role;
select is(pg_temp.head(), (select v from mark), '안 바뀐 쓰기는 번호를 올리지 않음');
select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ update public.content set effective_at = now() + interval '20 minutes' where id = 'aurora' $$,
                '예약 시각만 다시 정함');
select results_eq($$ select prev -> 'data' ->> 'price', effective_at from public.content where id = 'aurora' $$,
                  $$ values ('100'::text, now() + interval '20 minutes') $$, '시각만 바뀌고 prev 그대로');
reset role;
select ok(pg_temp.head() > (select v from mark), '예약 시각을 바꾸면 번호가 오름');

-- 시간이 흐름: aurora 예약이 지나고 다시 고치면 prev 는 그 예약된 모습
select set_config('request.jwt.claims', '', true);
update public.content set effective_at = now() - interval '1 minute' where id = 'aurora';
select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
update public.content set status = 'hidden' where id = 'aurora';
select results_eq($$ select status, prev ->> 'status', prev -> 'data' ->> 'price' from public.content where id = 'aurora' $$,
                  $$ values ('hidden'::text, 'active'::text, '300'::text) $$, '숨기기도 예약: prev 는 적용된 300');
reset role;

-- ---------- 펫: 예약 없이, 번호만 ----------
update mark set v = pg_temp.head();
select set_config('request.jwt.claims', '{"sub":"c4000000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ insert into public.pets (id, name) values ('newt', '도롱뇽') $$, '42501', null,
                 '일반 사용자(예전 펫 담당 포함)는 펫을 못 만듦');
update public.pets set name = '해킹';
reset role;
select is(pg_temp.head(), (select v from mark), '막힌 쓰기는 번호를 올리지 않음');
select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ insert into public.pets (id, name) values ('newt', '도롱뇽') $$, '관리자는 펫을 만듦');
reset role;
select ok(pg_temp.head() > (select v from mark), '펫을 만들면 번호가 오름');

-- ---------- 전체 초기화(초기화 번호), 최소 버전 ----------
update mark set v = pg_temp.head();
select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.admin_full_reset('전체 초기화', '2.9.0') $$, '전체 초기화');
reset role;
select ok(pg_temp.head() > (select v from mark), '전체 초기화는 정책 번호를 올림');
update mark set v = pg_temp.head();
update public.app_config set value = '2.9.1' where key = 'min_app_version';
select is(pg_temp.head(), (select v from mark) + 1, '최소 버전을 바꾸면 번호가 오름');

-- ---------- 받아 간 사람 수 ----------
select set_config('request.jwt.claims', '{"sub":"c4000000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select is((public.policy_seen((public.policy_head() ->> 'version')::bigint, '2.9.1') ->> 'version')::bigint,
          (public.policy_head() ->> 'version')::bigint, '지금 번호를 받았다고 알림 (지금 번호를 돌려줌)');
select throws_ok($$ select public.policy_seen((public.policy_head() ->> 'version')::bigint + 1, '2.9.1') $$,
                 'P0001', 'policy_invalid', '지금보다 큰 번호는 거절');
select throws_ok($$ select public.policy_seen(1, repeat('9', 21)) $$, 'P0001', 'policy_invalid', '앱 버전은 20자까지');
select throws_ok($$ select * from public.policy_seen $$, '42501', null, '받아 간 표는 직접 못 읽음');
reset role;
select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.policy_seen((public.policy_head() ->> 'version')::bigint - 1, '2.9.0') $$,
                '관리자 앱은 하나 전 번호');
reset role;
insert into public.policy_seen (user_id, version, app_version, seen_at)
values ('a4000000-0000-0000-0000-00000000000a', pg_temp.head(), '2.9.1', now() - interval '1 hour');

select set_config('request.jwt.claims', '{"sub":"b4000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is((public.admin_policy_status() ->> 'version')::bigint, (public.policy_head() ->> 'version')::bigint, '지금 번호');
select is((public.admin_policy_status() ->> 'online')::int, 2, '15분 안에 알린 사람만 켜 있음');
select is((public.admin_policy_status() ->> 'seen')::int, 1, '그중 지금 번호를 받은 사람');
select set_eq($$ select x ->> 'nickname' from jsonb_array_elements(public.admin_policy_status() -> 'users') x $$,
              $$ values ('Puser'), ('Padmin') $$, '켜 있는 사람 목록');
select is((public.admin_policy_status() -> 'rates_next' ->> 'at')::timestamptz, now() + interval '2 hours', '다음 배율 예약');
select set_eq($$ select x ->> 'id' from jsonb_array_elements(public.admin_policy_status() -> 'content_next') x $$,
              $$ values ('aurora'), ('snow2') $$, '예약 중인 콘텐츠');
reset role;

-- ---------- 펫 담당 권한 없앰 ----------
select set_config('request.jwt.claims', '{"sub":"a4000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.set_role('c4000000-0000-0000-0000-00000000000c', 'pet_admin') $$,
                 'P0001', 'role_invalid', '펫 담당 권한은 줄 수 없음');
reset role;
select throws_ok($$ insert into public.profiles (user_id, nickname, role) values ('c4000000-0000-0000-0000-00000000000c', 'Pdup', 'pet_admin')
                    on conflict (user_id) do update set role = excluded.role $$,
                 '23514', null, '표에도 pet_admin 을 넣지 못함');
select is(private.role_rank('pet_admin'), 0, '권한 순서에서도 빠짐');

select * from finish();
rollback;
