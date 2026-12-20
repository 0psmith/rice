-- 펫 출력 크기 pets.size (이슈 #287, 20270101000090_pet_size.sql). 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(14);
delete from public.app_config where key = 'min_app_version';   -- 최소 버전 막기(09)와 상관없는 검사이므로 끔

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a3800000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a38a@test.local', now(), now()),
  ('a3800000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'a38b@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a3800000-0000-0000-0000-00000000000a', 'SizeAdmin', 'admin'),
  ('a3800000-0000-0000-0000-00000000000b', 'SizeUser', 'user');
insert into public.pets (id, name, motions) values
  ('sz_old', '예전 펫', '{"walk": {"path": "sz_old/sz_old_walk_32px.gif", "size": 32, "frames": 8}}');

-- ---------- 칸과 기본값 ----------
select col_type_is('public', 'pets', 'size', 'integer', 'size 는 정수');
select col_not_null('public', 'pets', 'size', 'size 는 비지 않음');
select is((select size from public.pets where id = 'sz_old'), 64, '크기를 안 적은 펫은 기본 64 (예전 앱이 만든 펫)');

-- ---------- 로그인 안 함: 읽기 ----------
set local role anon;
select is((select size from public.pets where id = 'sz_old'), 64, '로그인 안 해도 크기를 읽음');

-- ---------- 관리자: 쓰기 ----------
reset role;
select set_config('request.jwt.claims', '{"sub":"a3800000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ insert into public.pets (id, name, size, motions) values ('sz_big', '큰 펫', 128,
                   '{"walk": {"path": "sz_big/sz_big_walk_64px.gif", "size": 64, "frames": 4}}') $$,
                '관리자는 크기를 정해 펫을 만듦');
select is((select size from public.pets where id = 'sz_big'), 128, '정한 크기 그대로');
select throws_ok($$ insert into public.pets (id, name, size) values ('sz_bad', '이상한 크기', 100) $$, '23514', null,
                 '64/96/128 이 아니면 거절');
select throws_ok($$ insert into public.pets (id, name, size) values ('sz_null', '빈 크기', null) $$, '23502', null,
                 '크기를 비울 수 없음');
update public.pets set size = 96 where id = 'sz_old';
select results_eq($$ select size, rev from public.pets where id = 'sz_old' $$, $$ values (96, 2) $$,
                  '크기만 바꿔도 rev 가 오름 (켜 있는 앱이 다시 받게)');
update public.pets set size = 96 where id = 'sz_old';
select is((select rev from public.pets where id = 'sz_old'), 2, '같은 크기면 rev 그대로');
update public.pets set name = '예전 펫 2' where id = 'sz_old';
select results_eq($$ select size, rev from public.pets where id = 'sz_old' $$, $$ values (96, 3) $$,
                  '크기를 안 보내고 고치면(예전 앱) 크기는 그대로');
select throws_ok($$ update public.pets set size = 32 where id = 'sz_old' $$, '23514', null, '고칠 때도 64/96/128 만');

-- ---------- 일반 사용자: 못 고침 ----------
reset role;
select set_config('request.jwt.claims', '{"sub":"a3800000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
update public.pets set size = 128 where id = 'sz_old';
select is((select size from public.pets where id = 'sz_old'), 96, '일반 사용자는 크기를 못 고침');
select throws_ok($$ insert into public.pets (id, name, size) values ('sz_user', '몰래', 96) $$, '42501', null,
                 '일반 사용자는 펫을 못 만듦');

select * from finish();
rollback;
