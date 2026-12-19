-- 순위 요약(stats) 트리거, 친구 요청·수락·끊기, 보이는 범위, 순위표. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(39);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- A(비공개), B(공개), C(비공개), D(공개)
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('aaaaaaaa-0000-0000-0000-000000000001', 'authenticated', 'authenticated', 'a@test.local', now(), now()),
  ('bbbbbbbb-0000-0000-0000-000000000002', 'authenticated', 'authenticated', 'b@test.local', now(), now()),
  ('cccccccc-0000-0000-0000-000000000003', 'authenticated', 'authenticated', 'c@test.local', now(), now()),
  ('dddddddd-0000-0000-0000-000000000004', 'authenticated', 'authenticated', 'd@test.local', now(), now());
insert into public.profiles (user_id, nickname, public_rank) values
  ('aaaaaaaa-0000-0000-0000-000000000001', 'Anna', false),
  ('bbbbbbbb-0000-0000-0000-000000000002', 'Ben', true),
  ('cccccccc-0000-0000-0000-000000000003', 'Cara', false),
  ('dddddddd-0000-0000-0000-000000000004', 'Dan', true);

-- ---------- stats 트리거 ----------
insert into public.saves (user_id, farm, level, total) values
  ('aaaaaaaa-0000-0000-0000-000000000001',
   '{"skin": "spring", "animals": {"cat": 2, "dog": 1, "ghost": 0, "BAD ID": 3, "fox": "x"}}', 5, 1000),
  ('bbbbbbbb-0000-0000-0000-000000000002', '{"skin": "basic", "animals": {}}', 3, 500),
  ('cccccccc-0000-0000-0000-000000000003', '{"animals": "broken"}', 7, 2000),
  ('dddddddd-0000-0000-0000-000000000004', '{}', 2, 100);

select results_eq($$ select nickname, level, total, animal_count, animals, skin, flagged
                     from public.stats where user_id = 'aaaaaaaa-0000-0000-0000-000000000001' $$,
                  $$ values ('Anna'::text, 5, 1000::bigint, 2, array['cat', 'dog']::text[], 'spring'::text, false) $$,
                  '트리거가 동물(1마리 이상, 올바른 id만)·스킨·레벨·닉네임을 채움');
select results_eq($$ select animal_count, animals, skin from public.stats
                     where user_id = 'cccccccc-0000-0000-0000-000000000003' $$,
                  $$ values (0, '{}'::text[], null::text) $$,
                  '모양이 이상한 farm 이어도 저장은 되고 동물 0');

-- 치트 표시: 10초 전에 저장한 것으로 두고 1900 넘게 늘리면 표시 (20261213000000_press_rate.sql 부터 초당 90)
update public.stats set updated_at = now() - interval '10 seconds'
 where user_id in ('aaaaaaaa-0000-0000-0000-000000000001', 'bbbbbbbb-0000-0000-0000-000000000002');
update public.saves set total = 1000 + 1400 where user_id = 'aaaaaaaa-0000-0000-0000-000000000001';
select is((select flagged from public.stats where user_id = 'aaaaaaaa-0000-0000-0000-000000000001'), false,
          '10초에 1400 늘어난 것은 괜찮음 (한도 10*90+1000)');
update public.stats set updated_at = now() - interval '10 seconds'
 where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
update public.saves set total = 500 + 2000 where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
select is((select flagged from public.stats where user_id = 'bbbbbbbb-0000-0000-0000-000000000002'), true,
          '10초에 2000 늘어나면 치트 표시');
update public.stats set updated_at = now() - interval '1 day'
 where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
update public.saves set total = 2200 where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
select is((select flagged from public.stats where user_id = 'bbbbbbbb-0000-0000-0000-000000000002'), true,
          '치트 표시는 한 번 켜지면 남음');
update public.stats set flagged = false where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';  -- 이후 순위 검사용
update public.profiles set nickname = 'Anya' where user_id = 'aaaaaaaa-0000-0000-0000-000000000001';
select is((select nickname from public.stats where user_id = 'aaaaaaaa-0000-0000-0000-000000000001'), 'Anya',
          '닉네임을 바꾸면 stats 도 따라감');

-- ---------- A로 로그인: 친구 요청 ----------
select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-0000-0000-0000-000000000001","role":"authenticated"}', true);
set local role authenticated;

select throws_ok($$ insert into public.friendships (requester, addressee)
                   values ('aaaaaaaa-0000-0000-0000-000000000001', 'bbbbbbbb-0000-0000-0000-000000000002') $$,
                 '42501', null, '친구 줄을 직접 넣을 수 없음 (RPC로만)');
select is((public.send_friend_request('bbbbbbbb-0000-0000-0000-000000000002')).status, 'pending', 'A가 B에게 요청');
select throws_ok($$ select public.send_friend_request('bbbbbbbb-0000-0000-0000-000000000002') $$,
                 'P0001', 'already_requested', '같은 요청 두 번은 안 됨');
select throws_ok($$ select public.send_friend_request('aaaaaaaa-0000-0000-0000-000000000001') $$,
                 'P0001', 'self', '나에게는 요청 못 함');
select throws_ok($$ select public.send_friend_request('eeeeeeee-0000-0000-0000-000000000009') $$,
                 'P0001', 'not_found', '없는 사람');
select is((public.send_friend_request('cccccccc-0000-0000-0000-000000000003')).status, 'pending', 'A가 C에게 요청');
-- 전체 순위 1~5위면 친구가 아니어도 보이므로(20270101000091_top_farm.sql, 이슈 #286) 이 검사 동안만 B 를 전체 순위에서 뺌
reset role;
update public.profiles set public_rank = false where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
set local role authenticated;
select throws_ok($$ select public.friend_farm('bbbbbbbb-0000-0000-0000-000000000002') $$,
                 'P0001', 'not_friend', '수락 전에는 친구 농장 못 봄');
reset role;
update public.profiles set public_rank = true where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
set local role authenticated;
select is((public.friend_farm('aaaaaaaa-0000-0000-0000-000000000001') -> 'level')::int, 5, '내 농장은 볼 수 있음');

-- ---------- D: 남의 요청은 안 보임 ----------
select set_config('request.jwt.claims', '{"sub":"dddddddd-0000-0000-0000-000000000004","role":"authenticated"}', true);
select is((select count(*) from public.friendships), 0::bigint, '당사자가 아니면 친구 줄이 안 보임');
select throws_ok($$ select public.respond_friend_request(
                     (select max(id) from public.friendships), true) $$,
                 'P0001', 'not_found', '내가 받은 요청이 아니면 답할 수 없음');

-- ---------- B: 거꾸로 요청하면 바로 수락 ----------
select set_config('request.jwt.claims', '{"sub":"bbbbbbbb-0000-0000-0000-000000000002","role":"authenticated"}', true);
select is((select count(*) from public.my_friends() where direction = 'incoming'), 1::bigint, 'B: 받은 요청 1개');
select is((public.send_friend_request('aaaaaaaa-0000-0000-0000-000000000001')).status, 'accepted',
          'B가 A에게 요청하면 A의 요청을 수락');
select throws_ok($$ select public.send_friend_request('aaaaaaaa-0000-0000-0000-000000000001') $$,
                 'P0001', 'already_friends', '이미 친구');
select is((select count(*) from public.friendships), 1::bigint, '한 쌍은 한 줄만');
select is((select count(*) from public.stats where user_id = 'aaaaaaaa-0000-0000-0000-000000000001'), 1::bigint,
          '친구는 비공개 A의 농장 요약을 봄');
select is(public.friend_farm('aaaaaaaa-0000-0000-0000-000000000001') -> 'animals', '["cat", "dog"]'::jsonb,
          'friend_farm 으로 친구 동물 목록');

-- ---------- C: 거절 후 다시 요청받고 수락 ----------
select set_config('request.jwt.claims', '{"sub":"cccccccc-0000-0000-0000-000000000003","role":"authenticated"}', true);
select lives_ok($$ select public.respond_friend_request(
                     (select id from public.friendships where requester = 'aaaaaaaa-0000-0000-0000-000000000001'), false) $$,
                'C가 거절');
select is((select count(*) from public.friendships), 0::bigint, '거절하면 지워짐');

select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-0000-0000-0000-000000000001","role":"authenticated"}', true);
select lives_ok($$ select public.send_friend_request('cccccccc-0000-0000-0000-000000000003') $$, 'A가 다시 요청');
select set_config('request.jwt.claims', '{"sub":"cccccccc-0000-0000-0000-000000000003","role":"authenticated"}', true);
select lives_ok($$ select public.respond_friend_request(
                     (select id from public.friendships where requester = 'aaaaaaaa-0000-0000-0000-000000000001'), true) $$,
                'C가 수락');

-- ---------- D(모르는 사람): 공개한 사람만 보임 ----------
select set_config('request.jwt.claims', '{"sub":"dddddddd-0000-0000-0000-000000000004","role":"authenticated"}', true);
select set_eq($$ select user_id from public.stats $$,
              $$ values ('bbbbbbbb-0000-0000-0000-000000000002'::uuid), ('dddddddd-0000-0000-0000-000000000004'::uuid) $$,
              '모르는 사람: 공개한 B와 나만 보임 (비공개 A, C는 안 보임)');
select set_eq($$ select user_id from public.leaderboard('global') $$,
              $$ values ('bbbbbbbb-0000-0000-0000-000000000002'::uuid), ('dddddddd-0000-0000-0000-000000000004'::uuid) $$,
              '전체 순위: 공개한 사람만');
select set_eq($$ select user_id from public.leaderboard('friends') $$,
              $$ values ('dddddddd-0000-0000-0000-000000000004'::uuid) $$,
              '친구가 없으면 친구 순위에는 나만');
select throws_ok($$ select * from public.leaderboard('everyone') $$, 'P0001', 'scope_invalid', '모르는 scope');

-- ---------- A: 친구 순위 ----------
select set_config('request.jwt.claims', '{"sub":"aaaaaaaa-0000-0000-0000-000000000001","role":"authenticated"}', true);
select results_eq($$ select rank, user_id from public.leaderboard('friends') $$,
                  $$ values (1::bigint, 'cccccccc-0000-0000-0000-000000000003'::uuid),
                            (2::bigint, 'aaaaaaaa-0000-0000-0000-000000000001'::uuid),
                            (3::bigint, 'bbbbbbbb-0000-0000-0000-000000000002'::uuid) $$,
                  '친구 순위: 나와 친구들, 레벨 순 (C 7, A 5, B 3)');
select is((select count(*) - count(distinct user_id) from public.leaderboard('friends')), 0::bigint,
          '친구 순위에 같은 사람은 한 번만');
select is((select count(*) from public.leaderboard('global', 1)), 1::bigint, 'lim 으로 줄 수 제한');

reset role;
update public.stats set flagged = true where user_id = 'bbbbbbbb-0000-0000-0000-000000000002';
set local role authenticated;
select set_eq($$ select user_id from public.leaderboard('global') $$,
              $$ values ('dddddddd-0000-0000-0000-000000000004'::uuid) $$,
              '치트 표시가 있으면 전체 순위에서 빠짐');

-- ---------- 친구 끊기 ----------
select lives_ok($$ select public.remove_friend('bbbbbbbb-0000-0000-0000-000000000002') $$, 'A가 B와 친구 끊기');
select lives_ok($$ select public.remove_friend('bbbbbbbb-0000-0000-0000-000000000002') $$, '없는 관계를 끊어도 오류 없음');
select set_config('request.jwt.claims', '{"sub":"bbbbbbbb-0000-0000-0000-000000000002","role":"authenticated"}', true);
select is((select count(*) from public.stats where user_id = 'aaaaaaaa-0000-0000-0000-000000000001'), 0::bigint,
          '친구를 끊으면 비공개 A의 요약이 안 보임');
select throws_ok($$ select public.friend_farm('aaaaaaaa-0000-0000-0000-000000000001') $$,
                 'P0001', 'not_friend', '친구를 끊으면 친구 농장도 못 봄');

reset role;
set local role anon;
select throws_ok($$ select * from public.stats $$, '42501', null, '로그인 안 하면 stats 못 읽음');

select * from finish();
rollback;
