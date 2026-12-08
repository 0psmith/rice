-- 프레스티지 회차 표시 (20261231000002_prestige.sql, 이슈 #192): private.prestige_n 의 범위, friend_farm 의 prestige 칸,
-- leaderboard·period_leaderboard 의 prestige 열, 다시 만든 순위 함수의 권한. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(24);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- A: 3회차, B: A 의 친구(회차 칸이 범위 밖 10001), C: A 의 친구(회차 칸 없음, 예전 기록), D: 모르는 사람(7회차, 전체 순위 공개)
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2800000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a28@test.local', now(), now()),
  ('b2800000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b28@test.local', now(), now()),
  ('c2800000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c28@test.local', now(), now()),
  ('d2800000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd28@test.local', now(), now());
insert into public.profiles (user_id, nickname) values
  ('a2800000-0000-0000-0000-00000000000a', 'PresA'),
  ('b2800000-0000-0000-0000-00000000000b', 'PresB'),
  ('c2800000-0000-0000-0000-00000000000c', 'PresC'),
  ('d2800000-0000-0000-0000-00000000000d', 'PresD');
insert into public.saves (user_id, farm, level, total) values
  ('a2800000-0000-0000-0000-00000000000a', '{"animals": {"cat": 1}, "prestige": {"n": 3, "last": {"season": 2, "level": 40, "coins": 910, "gems": 0}}}', 5, 1000),
  ('b2800000-0000-0000-0000-00000000000b', '{"animals": {"dog": 1}, "prestige": {"n": 10001}}', 3, 500),
  ('c2800000-0000-0000-0000-00000000000c', '{"animals": {"fox": 1}}', 2, 100),
  ('d2800000-0000-0000-0000-00000000000d', '{"prestige": {"n": 7}}', 4, 9000);
insert into public.friendships (requester, addressee, status) values
  ('a2800000-0000-0000-0000-00000000000a', 'b2800000-0000-0000-0000-00000000000b', 'accepted'),
  ('c2800000-0000-0000-0000-00000000000c', 'a2800000-0000-0000-0000-00000000000a', 'accepted');
insert into public.stats_daily (user_id, day, presses) values
  ('a2800000-0000-0000-0000-00000000000a', private.kst_today(), 300),
  ('b2800000-0000-0000-0000-00000000000b', private.kst_today(), 200),
  ('d2800000-0000-0000-0000-00000000000d', private.kst_today(), 100);

-- ---------- 회차 읽기: 0~10,000 의 정수(JSON 숫자)만 ----------
select is(private.prestige_n('{"prestige": {"n": 3}}'), 3, '정수 회차');
select is(private.prestige_n('{"prestige": {"n": 0}}'), 0, '0회차');
select is(private.prestige_n('{"prestige": {"n": 10000}}'), 10000, '상한 10,000 까지');
select is(private.prestige_n('{"prestige": {"n": 10001}}'), 0, '상한을 넘으면 0');
select is(private.prestige_n('{"prestige": {"n": -1}}'), 0, '음수는 0');
select is(private.prestige_n('{"prestige": {"n": 2.5}}'), 0, '정수가 아니면 0');
select is(private.prestige_n('{"prestige": {"n": "3"}}'), 0, '글자는 0');
select is(private.prestige_n('{"prestige": 5}'), 0, 'prestige 가 객체가 아니면 0');
select is(private.prestige_n('{}'), 0, '칸이 없는 예전 기록은 0');
select is(private.prestige_n(null), 0, '서버 기록이 없으면 0');

-- ---------- 권한 ----------
set local role anon;
select throws_ok($$ select * from public.leaderboard('global') $$, '42501', null, '로그인 안 하면 leaderboard 못 부름');
select throws_ok($$ select * from public.period_leaderboard('global', 'day') $$, '42501', null,
                 '로그인 안 하면 period_leaderboard 못 부름');
reset role;
select set_config('request.jwt.claims', '{"sub":"a2800000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select private.prestige_n('{}') $$, '42501', null, 'private.prestige_n 은 직접 못 부름');

-- ---------- friend_farm ----------
select is((public.friend_farm('a2800000-0000-0000-0000-00000000000a') ->> 'prestige')::int, 3, '내 농장의 회차');
select is((public.friend_farm('b2800000-0000-0000-0000-00000000000b') ->> 'prestige')::int, 0, '범위 밖 회차는 0');
select is((public.friend_farm('c2800000-0000-0000-0000-00000000000c') ->> 'prestige')::int, 0, '회차 칸이 없는 기록은 0');
select is((public.friend_farm('a2800000-0000-0000-0000-00000000000a') ->> 'level')::int, 5, '예전 칸은 그대로');

-- ---------- leaderboard ----------
select results_eq($$ select rank, user_id, prestige from public.leaderboard('friends') $$,
                  $$ values (1::bigint, 'a2800000-0000-0000-0000-00000000000a'::uuid, 3),
                            (2::bigint, 'b2800000-0000-0000-0000-00000000000b'::uuid, 0),
                            (3::bigint, 'c2800000-0000-0000-0000-00000000000c'::uuid, 0) $$,
                  '친구 순위: 순위·순서는 예전 그대로(레벨 순), 회차 열');
select is((select prestige from public.leaderboard('global') where user_id = 'd2800000-0000-0000-0000-00000000000d'), 7,
          '전체 순위에도 회차');
select is((select count(*)::int from public.leaderboard('friends', 2)), 2, 'lim 만큼만');
select results_eq($$ select nickname, level, total, animal_count from public.leaderboard('friends', 1) $$,
                  $$ values ('PresA'::text, 5, 1000::bigint, 1) $$, '예전 열도 그대로');

-- ---------- period_leaderboard ----------
select results_eq($$ select nickname, presses, rank, prestige from public.period_leaderboard('friends', 'day') $$,
                  $$ values ('PresA'::text, 300::bigint, 1::bigint, 3), ('PresB', 200, 2, 0) $$,
                  '기간 친구 순위: 친 수 순 (C 는 친 수가 없어 빠짐), 회차 열');
select is((select prestige from public.period_leaderboard('global', 'day') where nickname = 'PresD'), 7,
          '기간 전체 순위에도 회차');
select results_eq($$ select d_to - d_from from public.period_leaderboard('friends', 'day', 0, 1) $$,
                  $$ values (1) $$, '기간 날짜 열은 그대로 (오늘 = 하루)');
reset role;

select * from finish();
rollback;
