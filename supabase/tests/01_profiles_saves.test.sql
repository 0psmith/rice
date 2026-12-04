-- 프로필(닉네임·권한)과 기록(saves) 권한 검사. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(25);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- 사용자 넷: A, B, C(프로필 없음), D
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('11111111-1111-1111-1111-111111111111', 'authenticated', 'authenticated', 'a@test.local', now(), now()),
  ('22222222-2222-2222-2222-222222222222', 'authenticated', 'authenticated', 'b@test.local', now(), now()),
  ('33333333-3333-3333-3333-333333333333', 'authenticated', 'authenticated', 'c@test.local', now(), now());

-- ---------- A로 로그인 ----------
select set_config('request.jwt.claims', '{"sub":"11111111-1111-1111-1111-111111111111","role":"authenticated"}', true);
set local role authenticated;

select ok((select public.my_profile() is null), '프로필이 없으면 my_profile 은 null');
select lives_ok($$ select public.create_profile('Alice') $$, '프로필 만들기');
select is(public.my_profile() ->> 'nickname', 'Alice', 'my_profile 이 내 프로필을 돌려줌');
select is(public.my_profile() ->> 'role', 'user', '처음 권한은 user');
select throws_ok($$ select public.create_profile('Other') $$, 'P0001', 'profile_exists', '프로필은 한 번만');
select throws_ok($$ update public.profiles set role = 'owner' $$, '42501', null, '자기 권한은 직접 못 바꿈');
select throws_ok($$ select public.set_role('11111111-1111-1111-1111-111111111111', 'owner') $$,
                 'P0001', 'not_owner', 'set_role 은 owner만');
select throws_ok(
  $$ insert into public.profiles (user_id, nickname) values ('33333333-3333-3333-3333-333333333333', 'Cee') $$,
  '42501', null, '남의 프로필은 못 만듦');

-- 기록
select lives_ok($$ insert into public.saves (farm, level, total, device_id, updated_at)
                   values ('{"coins": 1, "animals": {"cat": 1}}', 2, 100, 'pc-a', '2000-01-01') $$,
                '내 기록 올리기 (user_id 는 기본값 auth.uid())');
select ok((select updated_at > '2001-01-01' from public.saves), 'updated_at 은 서버 시계로 덮어씀');
select lives_ok($$ insert into public.saves (user_id, farm, level, total) values
                   ('11111111-1111-1111-1111-111111111111', '{"coins": 2}', 3, 200)
                   on conflict (user_id) do update set farm = excluded.farm, level = excluded.level,
                   total = excluded.total, user_id = excluded.user_id $$,
                'upsert(덮어쓰기)도 됨');
select throws_ok($$ delete from public.saves $$, '42501', null, '기록 지우기는 계정 삭제로만');

-- ---------- B로 로그인 ----------
select set_config('request.jwt.claims', '{"sub":"22222222-2222-2222-2222-222222222222","role":"authenticated"}', true);

select throws_ok($$ select public.create_profile('alice') $$, 'P0001', 'nickname_taken', '닉네임은 대소문자 상관없이 겹치면 안 됨');
select throws_ok($$ select public.create_profile('ALICE ') $$, 'P0001', 'nickname_taken', '공백을 자른 뒤에도 같으면 안 됨');
select throws_ok($$ select public.create_profile('x') $$, 'P0001', 'nickname_invalid', '1글자는 안 됨');
select throws_ok($$ select public.create_profile('열세글자가넘는아주긴닉네임') $$, 'P0001', 'nickname_invalid', '13자 이상은 안 됨');
select throws_ok($$ select public.create_profile(E'Bo​b') $$, 'P0001', 'nickname_invalid', '보이지 않는 글자는 안 됨');
select lives_ok($$ select public.create_profile('  밥돌 ') $$, '한글 닉네임, 앞뒤 공백은 자름');
select is(public.my_profile() ->> 'nickname', '밥돌', '잘린 닉네임');
select throws_ok($$ update public.profiles set nickname = 'aLiCe' where user_id = auth.uid() $$,
                 'P0001', 'nickname_taken', '바꿀 때도 겹치면 안 됨');
select lives_ok($$ update public.profiles set nickname = 'Bob', public_rank = false where user_id = auth.uid() $$,
                '닉네임과 공개 여부는 바꿀 수 있음');

select is((select count(*) from public.saves), 0::bigint, '남의 기록은 안 보임');
update public.saves set total = 999999 where user_id = '11111111-1111-1111-1111-111111111111';
select throws_ok($$ insert into public.saves (user_id, farm) values ('11111111-1111-1111-1111-111111111111', '{}') $$,
                 '42501', null, '남의 기록은 못 만듦');

-- ---------- 로그인 안 함 ----------
reset role;
set local role anon;
select throws_ok($$ select * from public.profiles $$, '42501', null, '로그인 안 하면 프로필 못 읽음');

reset role;
select is((select total from public.saves where user_id = '11111111-1111-1111-1111-111111111111'), 200::bigint,
          '남이 고치려 한 기록은 그대로');

select * from finish();
rollback;
