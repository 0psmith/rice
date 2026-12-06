-- 관리자 기능: 관리자 권한, 배율, 시즌, 매크로 의심 풀기. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(36);
-- 최소 버전 막기(09)는 이 파일에서 시즌 시작이 다시 켜는지만 봄
delete from public.app_config where key = 'min_app_version';

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a11@test.local', now(), now()),
  ('b2000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b11@test.local', now(), now()),
  ('c2000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c11@test.local', now(), now()),
  ('d2000000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd11@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a2000000-0000-0000-0000-00000000000a', 'Owner', 'owner'),
  ('b2000000-0000-0000-0000-00000000000b', 'Admin', 'user'),
  ('c2000000-0000-0000-0000-00000000000c', 'Pet', 'user'),
  ('d2000000-0000-0000-0000-00000000000d', 'Plain', 'user');
insert into public.saves (user_id, farm, level, total) values
  ('b2000000-0000-0000-0000-00000000000b', '{"coins": 5, "animals": {"cat": 1}}', 9, 4000),
  ('d2000000-0000-0000-0000-00000000000d', '{"coins": 7, "dev": "edited"}', 5, 200);
update public.stats set flagged = true, flag_reason = 'edited' where user_id = 'd2000000-0000-0000-0000-00000000000d';

-- ---------- 권한 ----------
select set_config('request.jwt.claims', '{"sub":"a2000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is((public.set_role('b2000000-0000-0000-0000-00000000000b', 'admin')).role, 'admin', '주인은 관리자를 줄 수 있음');
reset role;

select set_config('request.jwt.claims', '{"sub":"b2000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select ok(private.is_pet_admin(), '관리자는 펫도 관리함');
select throws_ok($$ select public.set_role('d2000000-0000-0000-0000-00000000000d', 'admin') $$, 'P0001', 'not_owner',
                 '관리자는 권한을 줄 수 없음');
reset role;

select set_config('request.jwt.claims', '{"sub":"c2000000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select ok(not private.is_pet_admin(), '일반 사용자는 펫 관리를 못 함 (펫 담당 권한은 20261214 에 없앰)');
select throws_ok($$ select public.admin_set_rates('{"exp": 2}') $$, 'P0001', 'not_admin', '일반 사용자는 배율을 못 바꿈');
select throws_ok($$ select * from public.admin_flagged() $$, 'P0001', 'not_admin', '일반 사용자는 의심 목록을 못 봄');
select throws_ok($$ select public.admin_start_season('시즌 2', '시즌 2', '2.8.0') $$, 'P0001', 'not_admin',
                 '일반 사용자는 시즌을 못 시작');
reset role;

-- ---------- 배율 ----------
set local role anon;
select is(public.game_rates(), '{"exp": 1, "grow": 1, "coin": 1, "gem": 1, "gacha_animal": 0.2, "gacha_coin": 1,
                                  "gacha_cost": 1}'::jsonb,
          '로그인 안 해도 배율을 읽음 (처음 1, 뽑기 칸은 20261214 부터)');
reset role;

select set_config('request.jwt.claims', '{"sub":"b2000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is(public.admin_set_rates('{"exp": 2, "coin": 1.5}') -> 'rates',
          '{"exp": 2, "grow": 1, "coin": 1.5, "gem": 1, "gacha_animal": 0.2, "gacha_coin": 1, "gacha_cost": 1}'::jsonb,
          '관리자는 배율을 바꿈 (준 것만, 20261214 부터는 예약)');
select throws_ok($$ select public.admin_set_rates('{"exp": 11}') $$, 'P0001', 'rates_invalid', '10 넘으면 거절');
select throws_ok($$ select public.admin_set_rates('{"exp": 0.05}') $$, 'P0001', 'rates_invalid', '0.1 아래 거절');
select throws_ok($$ select public.admin_set_rates('{"speed": 2}') $$, 'P0001', 'rates_invalid', '모르는 항목 거절');
select throws_ok($$ select public.admin_set_rates('{"exp": "2"}') $$, 'P0001', 'rates_invalid', '숫자가 아니면 거절');
reset role;
select is((select value from public.app_config where key = 'exp_cap_mult'), '10', '경험치 2배 → 레벨 한도 배수 10');
select is((select count(*)::int from public.admin_log where action = 'set_rates'), 1, '배율 바꾼 것을 남김');
select set_config('request.jwt.claims', '{"sub":"b2000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.admin_set_rates('{"exp": 1}') $$, '다시 1로');
reset role;
select is((select value from public.app_config where key = 'exp_cap_mult'), '10', '레벨 한도는 내리지 않음');

-- ---------- 매크로 의심 풀기 ----------
select set_config('request.jwt.claims', '{"sub":"b2000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select results_eq($$ select nickname, flag_reason from public.admin_flagged() $$,
                  $$ values ('Plain'::text, 'edited'::text) $$, '의심 목록과 까닭');
select lives_ok($$ select public.admin_clear_flag('d2000000-0000-0000-0000-00000000000d') $$, '풀기');
select is((select count(*)::int from public.admin_flagged()), 0, '푼 뒤 목록이 비어 있음');
select throws_ok($$ select public.admin_clear_flag('e2000000-0000-0000-0000-00000000000e') $$, 'P0001', 'not_found',
                 '없는 사람');
reset role;
select results_eq($$ select flagged, flag_reason, day_base from public.stats
                     where user_id = 'd2000000-0000-0000-0000-00000000000d' $$,
                  $$ values (false, null::text, 200::bigint) $$, '표시를 끄고 하루 기준을 지금 total 로');
select is((select farm ? 'dev' from public.saves where user_id = 'd2000000-0000-0000-0000-00000000000d'), false,
          '풀면 농장 기록의 dev 표시도 지움 (이슈 #131: 안 지우면 다음 올리기에서 다시 표시됨)');
select is((select farm ->> 'coins' from public.saves where user_id = 'd2000000-0000-0000-0000-00000000000d'), '7',
          '다른 칸은 그대로');
-- 푼 뒤 같은 기록이 다시 올라와도(dev 없음) 표시가 켜지지 않음
update public.saves set total = total + 1 where user_id = 'd2000000-0000-0000-0000-00000000000d';
select is((select flagged from public.stats where user_id = 'd2000000-0000-0000-0000-00000000000d'), false,
          '푼 뒤 올려도 다시 표시되지 않음');

-- ---------- 시즌 ----------
set local role anon;
select results_eq($$ select id, name from public.current_season() $$, $$ values (1, '시즌 1'::text) $$,
                  '처음은 시즌 1 (로그인 안 해도 읽음)');
reset role;

select set_config('request.jwt.claims', '{"sub":"b2000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_start_season('겨울', '여름', '2.8.0') $$, 'P0001', 'season_confirm_mismatch',
                 '이름을 두 번 같게 써야 함');
select throws_ok($$ select public.admin_start_season('겨울', '겨울', 'abc') $$, 'P0001', 'version_invalid',
                 '최소 버전이 버전 모양이어야 함');
select is(public.admin_start_season('겨울', '겨울', '2.8.0') ->> 'season', '2', '새 시즌 2 시작');
reset role;
select is((select count(*)::int from public.season_archive where season = 1), 2, '지난 시즌 기록 보관');
select results_eq($$ select total, level from public.stats where user_id = 'b2000000-0000-0000-0000-00000000000b' $$,
                  $$ values (0::bigint, 1) $$, '순위 요약은 0부터');
select is((select value from public.app_config where key = 'min_app_version'), '2.8.0', '최소 버전을 올림');

select set_config('request.jwt.claims', '{"sub":"b2000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ update public.saves set total = 4100, farm = '{"coins": 6}', app_version = '2.8.0'
                    where user_id = 'b2000000-0000-0000-0000-00000000000b' $$,
                 'P0001', 'season_changed', '지난 시즌 번호로 올리면 거절 (앱이 초기화 뒤 다시 올림)');
select lives_ok($$ update public.saves set total = 10, level = 1, farm = '{"coins": 0, "animals": {"cat": 1}}',
                    app_version = '2.8.0', season = 2
                    where user_id = 'b2000000-0000-0000-0000-00000000000b' $$, '새 시즌 번호로 올리면 됨');
select throws_ok($$ update public.saves set season = 3, total = 11, app_version = '2.8.0'
                    where user_id = 'b2000000-0000-0000-0000-00000000000b' $$,
                 'P0001', 'season_invalid', '앞선 시즌 번호는 거절');
select results_eq($$ select presses from public.period_leaderboard('global', 'season') where nickname = 'Admin' $$,
                  $$ values (10::bigint) $$, '이번 시즌 순위: 시즌 시작일부터 친 수');
reset role;

select * from finish();
rollback;
