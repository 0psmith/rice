-- 친구 농장 카드 (20270101000020_friend_card.sql, 이슈 #210): friend_farm 의 평생 횟수·작물·스킨·효과 수, 고른 스킨,
-- 계속 숨기는 하루 기준 칸, 예전 칸, 권한. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(17);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- A: 작물 셋(같은 id 하나 겹침·모양이 다른 줄 하나)·스킨 둘(겹침)·효과 하나, B: A 의 친구(목록 칸이 이상한 모양),
-- C: 모르는 사람
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a3200000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a32@test.local', now(), now()),
  ('b3200000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b32@test.local', now(), now()),
  ('c3200000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c32@test.local', now(), now());
insert into public.profiles (user_id, nickname) values
  ('a3200000-0000-0000-0000-00000000000a', 'CardA'),
  ('b3200000-0000-0000-0000-00000000000b', 'CardB'),
  ('c3200000-0000-0000-0000-00000000000c', 'CardC');
insert into public.saves (user_id, farm, level, total) values
  ('a3200000-0000-0000-0000-00000000000a',
   '{"animals": {"cat": 1, "dog": 2}, "skin": "spring", "skins": ["green", "spring", "spring", 3], "effects": ["snow"],
     "crops": [{"id": "쌀", "level": 20}, {"id": "감자", "level": 3}, {"id": "쌀", "level": 1}, {"id": 7}, "보리"],
     "counts": {"keys": 5000, "clicks": 77}}', 5, 1000),
  ('b3200000-0000-0000-0000-00000000000b',
   '{"animals": {"cat": 1}, "skins": "green", "effects": {"snow": 1}, "crops": {"쌀": 1}}', 2, 100),
  ('c3200000-0000-0000-0000-00000000000c', '{"animals": {"cat": 1}}', 2, 100);
insert into public.friendships (requester, addressee, status) values
  ('a3200000-0000-0000-0000-00000000000a', 'b3200000-0000-0000-0000-00000000000b', 'accepted');

-- ---------- 권한 ----------
set local role anon;
select throws_ok($$ select public.friend_farm('a3200000-0000-0000-0000-00000000000a') $$, '42501', null,
                 '로그인 안 하면 friend_farm 못 부름');
reset role;
select set_config('request.jwt.claims', '{"sub":"b3200000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;

-- ---------- 친구 A 의 카드 ----------
select is((public.friend_farm('a3200000-0000-0000-0000-00000000000a') ->> 'keys_all')::bigint, 5000::bigint,
          '평생 타자 (farm.counts.keys 와 total 중 큰 값)');
select is((public.friend_farm('a3200000-0000-0000-0000-00000000000a') ->> 'clicks_all')::bigint, 77::bigint, '평생 클릭');
select is((public.friend_farm('a3200000-0000-0000-0000-00000000000a') ->> 'crop_count')::int, 2,
          '작물 수: id 가 글자인 객체만, 같은 id 는 한 번');
select is((public.friend_farm('a3200000-0000-0000-0000-00000000000a') ->> 'skin_count')::int, 2,
          '스킨 수: 글자만, 같은 것은 한 번');
select is((public.friend_farm('a3200000-0000-0000-0000-00000000000a') ->> 'effect_count')::int, 1, '효과 수');
select is(public.friend_farm('a3200000-0000-0000-0000-00000000000a') ->> 'skin', 'spring', '고른 스킨 (카드 배경)');
select is((public.friend_farm('a3200000-0000-0000-0000-00000000000a') ->> 'animal_count')::int, 2, '동물 종류 수');
select ok(not (public.friend_farm('a3200000-0000-0000-0000-00000000000a') ?| array['day_start', 'day_base', 'day_allow']),
          '매크로 하루 기준 칸은 계속 숨김');
select ok(public.friend_farm('a3200000-0000-0000-0000-00000000000a')
            ?& array['nickname', 'level', 'total', 'animals', 'flagged', 'showcase', 'prestige'],
          '예전 앱이 읽는 칸은 그대로');
select is((public.friend_farm('a3200000-0000-0000-0000-00000000000a') ->> 'level')::int, 5, '예전 칸 값도 그대로');
select is(public.friend_farm('a3200000-0000-0000-0000-00000000000a') -> 'animals', '["cat", "dog"]'::jsonb,
          '대표가 없으면 가진 동물 앞 5마리 (예전과 같음)');

-- ---------- 목록 칸 모양이 다른 기록은 0 ----------
select is(public.friend_farm('b3200000-0000-0000-0000-00000000000b') -> 'crop_count', '0'::jsonb, '작물 칸이 배열이 아니면 0');
select is(public.friend_farm('b3200000-0000-0000-0000-00000000000b') -> 'skin_count', '0'::jsonb, '스킨 칸이 배열이 아니면 0');
select is(public.friend_farm('b3200000-0000-0000-0000-00000000000b') -> 'effect_count', '0'::jsonb, '효과 칸이 배열이 아니면 0');

-- ---------- 친구가 아니면 못 봄 ----------
-- 전체 순위 1~5위면 친구가 아니어도 보이므로(20270101000091_top_farm.sql, 이슈 #286) C 를 전체 순위에서 뺌
reset role;
update public.profiles set public_rank = false where user_id = 'c3200000-0000-0000-0000-00000000000c';
set local role authenticated;
select throws_ok($$ select public.friend_farm('c3200000-0000-0000-0000-00000000000c') $$, 'P0001', 'not_friend',
                 '모르는 사람 농장은 못 봄');
reset role;

-- ---------- 서버 기록이 없으면 null (예전과 같음) ----------
delete from public.saves where user_id = 'a3200000-0000-0000-0000-00000000000a';
delete from public.stats where user_id = 'a3200000-0000-0000-0000-00000000000a';
select set_config('request.jwt.claims', '{"sub":"b3200000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is(public.friend_farm('a3200000-0000-0000-0000-00000000000a'), null, '올린 기록이 없으면 null');
reset role;

select * from finish();
rollback;
