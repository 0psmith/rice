-- 마이페이지 대표 작물·동물 (20261230000000_showcase.sql, 이슈 #156): set_showcase 검사(모양·가진 것), my_showcase,
-- friend_farm 의 동물 5마리·대표 칸, 권한. 실행: npx supabase test db
-- 돌려주는 값의 frame 칸은 20270101000030_frame.sql 에서 더함 (테두리, 이슈 #222. 자세한 검사는 33_frame.test.sql)
begin;
create extension if not exists pgtap with schema extensions;
select plan(27);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- A: 동물 7종·작물 둘, B: A 의 친구(동물 둘), C: 모르는 사람, D: 서버 기록 없음
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2600000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a26@test.local', now(), now()),
  ('b2600000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b26@test.local', now(), now()),
  ('c2600000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c26@test.local', now(), now()),
  ('d2600000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd26@test.local', now(), now());
insert into public.profiles (user_id, nickname) values
  ('a2600000-0000-0000-0000-00000000000a', 'ShowA'),
  ('b2600000-0000-0000-0000-00000000000b', 'ShowB'),
  ('c2600000-0000-0000-0000-00000000000c', 'ShowC'),
  ('d2600000-0000-0000-0000-00000000000d', 'ShowD');
insert into public.saves (user_id, farm, level, total) values
  ('a2600000-0000-0000-0000-00000000000a',
   '{"animals": {"ant": 1, "bee": 2, "cat": 1, "dog": 1, "eel": 1, "fox": 3, "gnu": 1, "old": 0},
     "crops": [{"id": "쌀", "level": 20}, {"id": "감자", "level": 3}]}', 5, 1000),
  ('b2600000-0000-0000-0000-00000000000b', '{"animals": {"cat": 1, "dog": 1}, "crops": [{"id": "쌀", "level": 1}]}', 2, 100),
  ('c2600000-0000-0000-0000-00000000000c', '{"animals": {"cat": 1}}', 2, 100);
insert into public.friendships (requester, addressee, status) values
  ('a2600000-0000-0000-0000-00000000000a', 'b2600000-0000-0000-0000-00000000000b', 'accepted');

-- ---------- 권한 ----------
set local role anon;
select throws_ok($$ select public.my_showcase() $$, '42501', null, '로그인 안 하면 my_showcase 못 부름');
select throws_ok($$ select public.set_showcase(null, '{}') $$, '42501', null, '로그인 안 하면 set_showcase 못 부름');
reset role;
select set_config('request.jwt.claims', '{"sub":"a2600000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select * from public.showcase $$, '42501', null, '표를 직접 읽을 수 없음 (RPC 로만)');

-- ---------- 대표를 정하기 전 ----------
select is(public.my_showcase(), '{"crop": null, "animals": [], "frame": null}'::jsonb, '정하지 않았으면 빈 대표');
select is(jsonb_array_length(public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'animals'), 5,
          '대표가 없으면 동물은 앞 5마리만');
select is(public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'animals', '["ant", "bee", "cat", "dog", "eel"]'::jsonb,
          '앞 5마리는 id 순 (stats.animals)');
select is((public.friend_farm('a2600000-0000-0000-0000-00000000000a') ->> 'animal_count')::int, 7, '가진 동물 수는 그대로');
select is(public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'showcase', 'null'::jsonb, '대표 칸은 null');

-- ---------- 모양 검사 ----------
select throws_ok($$ select public.set_showcase(null, array['ant', 'bee', 'cat', 'dog', 'eel', 'fox']) $$,
                 'P0001', 'showcase_invalid', '동물 6마리는 안 됨');
select throws_ok($$ select public.set_showcase(null, array['ant', 'ant']) $$, 'P0001', 'showcase_invalid', '같은 동물 두 번');
select throws_ok($$ select public.set_showcase(null, array['BAD ID']) $$, 'P0001', 'showcase_invalid', 'id 모양');
select throws_ok($$ select public.set_showcase(repeat('가', 41), '{}') $$, 'P0001', 'showcase_invalid', '작물 이름 41자');
select throws_ok($$ select public.set_showcase('   ', '{}') $$, 'P0001', 'showcase_invalid', '공백만인 작물 이름');

-- ---------- 가진 것인지 ----------
select throws_ok($$ select public.set_showcase(null, array['zebra']) $$, 'P0001', 'showcase_not_owned', '없는 동물');
select throws_ok($$ select public.set_showcase(null, array['old']) $$, 'P0001', 'showcase_not_owned', '0마리인 동물');
select throws_ok($$ select public.set_showcase('딸기', '{}') $$, 'P0001', 'showcase_not_owned', '없는 작물');

-- ---------- 저장·읽기 ----------
select is(public.set_showcase('쌀', array['fox', 'gnu', 'cat']), '{"crop": "쌀", "animals": ["fox", "gnu", "cat"], "frame": null}'::jsonb,
          '저장하면 저장한 값을 돌려줌');
select is(public.my_showcase(), '{"crop": "쌀", "animals": ["fox", "gnu", "cat"], "frame": null}'::jsonb, 'my_showcase 로 읽음');
select is(public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'animals', '["fox", "gnu", "cat"]'::jsonb,
          '대표 동물을 고른 순서로');
select is(public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'showcase',
          '{"crop": "쌀", "crop_level": 20, "animals": ["fox", "gnu", "cat"]}'::jsonb, '대표 작물과 레벨');

-- ---------- 친구가 봄 ----------
select set_config('request.jwt.claims', '{"sub":"b2600000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
select is((public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'showcase') ->> 'crop', '쌀', '친구도 대표 작물을 봄');
-- 전체 순위 1~5위면 친구가 아니어도 보이므로(20270101000091_top_farm.sql, 이슈 #286) 이 검사 동안만 A 를 전체 순위에서 뺌
reset role;
update public.profiles set public_rank = false where user_id = 'a2600000-0000-0000-0000-00000000000a';
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"c2600000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
select throws_ok($$ select public.friend_farm('a2600000-0000-0000-0000-00000000000a') $$, 'P0001', 'not_friend',
                 '친구가 아니면 여전히 못 봄');
reset role;
update public.profiles set public_rank = true where user_id = 'a2600000-0000-0000-0000-00000000000a';
set local role authenticated;

-- ---------- 대표가 더는 없음 (기록이 바뀜) ----------
reset role;
update public.saves set farm = '{"animals": {"ant": 1, "bee": 1}, "crops": [{"id": "감자", "level": 3}]}'
 where user_id = 'a2600000-0000-0000-0000-00000000000a';
select set_config('request.jwt.claims', '{"sub":"a2600000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'animals', '["ant", "bee"]'::jsonb,
          '대표 동물이 다 없어지면 가진 동물 앞 5마리');
select is(public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'showcase',
          '{"crop": null, "crop_level": null, "animals": []}'::jsonb, '없어진 대표는 빼고 보임');

-- ---------- 비우기 ----------
select is(public.set_showcase(null, '{}'), '{"crop": null, "animals": [], "frame": null}'::jsonb, '둘 다 비우면 정하지 않은 사람');
select is(public.friend_farm('a2600000-0000-0000-0000-00000000000a') -> 'showcase', 'null'::jsonb, '비우면 대표 칸이 다시 null');

-- ---------- 서버 기록 없음 ----------
select set_config('request.jwt.claims', '{"sub":"d2600000-0000-0000-0000-00000000000d","role":"authenticated"}', true);
select throws_ok($$ select public.set_showcase(null, array['cat']) $$, 'P0001', 'showcase_not_owned',
                 '서버 기록이 없으면 아무것도 대표로 못 함');
reset role;

select * from finish();
rollback;
