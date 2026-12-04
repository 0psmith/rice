-- 서버 펫, pets 저장소 버킷, 권한(set_role), 닉네임 찾기. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(33);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- O(owner), P(admin: 2026-12-14 부터 펫 관리는 관리자·주인만), U(user)
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('00000000-0000-0000-0000-0000000000a1', 'authenticated', 'authenticated', 'o@test.local', now(), now()),
  ('00000000-0000-0000-0000-0000000000a2', 'authenticated', 'authenticated', 'p@test.local', now(), now()),
  ('00000000-0000-0000-0000-0000000000a3', 'authenticated', 'authenticated', 'u@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('00000000-0000-0000-0000-0000000000a1', 'Owner', 'owner'),
  ('00000000-0000-0000-0000-0000000000a2', 'PetGuy', 'admin'),
  ('00000000-0000-0000-0000-0000000000a3', 'User_1', 'user');
insert into public.pets (id, name, motions) values
  ('cat', '고양이', '{"walk": {"path": "cat/cat_walk_32px.gif", "size": 32, "frames": 8}}');

select is((select public from storage.buckets where id = 'pets'), true, 'pets 버킷은 공개 읽기');
select is((select file_size_limit from storage.buckets where id = 'pets'), 2097152::bigint, 'pets 버킷 2MB 제한');
select is((select allowed_mime_types from storage.buckets where id = 'pets'), array['image/gif', 'image/png'],
          'pets 버킷은 GIF·PNG만');

-- ---------- 로그인 안 함 ----------
set local role anon;
select is((select name from public.pets where id = 'cat'), '고양이', '로그인 안 해도 펫 목록을 읽음');
select throws_ok($$ insert into public.pets (id, name) values ('dog', '강아지') $$, '42501', null,
                 '로그인 안 하면 펫을 못 만듦');

-- ---------- 일반 사용자 ----------
reset role;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000a3","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ insert into public.pets (id, name) values ('dog', '강아지') $$, '42501', null,
                 '일반 사용자는 펫을 못 만듦');
update public.pets set name = '해킹' where id = 'cat';
select is((select name from public.pets where id = 'cat'), '고양이', '일반 사용자는 펫을 못 고침');
select throws_ok($$ insert into storage.objects (bucket_id, name) values ('pets', 'cat/cat_walk_32px.gif') $$,
                 '42501', null, '일반 사용자는 pets 버킷에 못 올림');
select throws_ok($$ select public.set_role('00000000-0000-0000-0000-0000000000a3', 'admin') $$,
                 'P0001', 'not_owner', '일반 사용자는 권한을 못 줌');

-- 닉네임 찾기
select set_eq($$ select nickname from public.find_profiles('pE') $$, $$ values ('PetGuy') $$,
              '앞부분으로 찾기, 대소문자 무시');
select is_empty($$ select * from public.find_profiles('%') $$, '% 는 글자 그대로 (모두 찾기 안 됨)');
select set_eq($$ select nickname from public.find_profiles('user_') $$, $$ values ('User_1') $$, '_ 도 글자 그대로');
select is_empty($$ select * from public.find_profiles('   ') $$, '빈 검색어는 결과 없음');

-- ---------- 관리자 (펫 관리) ----------
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000a2","role":"authenticated"}', true);
select lives_ok($$ insert into public.pets (id, name, weight, motions) values ('dog', '강아지', 0.5,
                   '{"walk": {"path": "dog/dog_walk_32px.gif", "size": 32, "frames": 6, "fps": 10},
                     "sheet": {"path": "dog/dog_sheet.png"}}') $$,
                '관리자는 펫을 만듦 (소수 가중치, 시트 포함)');
select results_eq($$ select rev, created_by from public.pets where id = 'dog' $$,
                  $$ values (1, '00000000-0000-0000-0000-0000000000a2'::uuid) $$, '새 펫은 rev 1, 만든 사람 기록');
update public.pets set name = '멍멍이' where id = 'dog';
select is((select rev from public.pets where id = 'dog'), 2, '고치면 rev 가 오름');
update public.pets set name = '멍멍이' where id = 'dog';
select is((select rev from public.pets where id = 'dog'), 2, '내용이 같으면 rev 그대로');
update public.pets set status = 'hidden' where id = 'cat';
select is((select status from public.pets where id = 'cat'), 'hidden', '관리자는 펫을 숨김');
select throws_ok($$ update public.pets set id = 'wolf' where id = 'dog' $$, 'P0001', 'pet_id_immutable', 'id 는 못 바꿈');
select throws_ok($$ delete from public.pets where id = 'dog' $$, '42501', null, '펫은 지울 수 없음 (숨기기로)');
select throws_ok($$ insert into public.pets (id, name, motions) values ('fox', '여우',
                   '{"walk": {"path": "cat/cat_walk_32px.gif"}}') $$,
                 'P0001', 'pet_invalid', '다른 펫 폴더 경로는 안 됨');
select throws_ok($$ insert into public.pets (id, name, motions) values ('fox', '여우', '{"jump": {"path": "fox/fox_jump.gif"}}') $$,
                 'P0001', 'pet_invalid', '모르는 모션 칸은 안 됨');
select throws_ok($$ insert into public.pets (id, name) values ('Fox!', '여우') $$, '23514', null, 'id 는 영문 소문자·숫자·_ 만');
select throws_ok($$ insert into public.pets (id, name, created_by) values ('fox', '여우', '00000000-0000-0000-0000-0000000000a1') $$,
                 '42501', null, '만든 사람은 직접 못 적음');
select lives_ok($$ insert into storage.objects (bucket_id, name) values ('pets', 'dog/dog_walk_32px.gif') $$,
                '관리자는 pets 버킷에 올림');
select throws_ok($$ insert into storage.objects (bucket_id, name) values ('pets', 'dog/cat_walk_32px.gif') $$,
                 '42501', null, '파일 이름은 폴더의 펫 id 로 시작해야 함');
select throws_ok($$ insert into storage.objects (bucket_id, name) values ('pets', 'dog/sub/dog_walk.gif') $$,
                 '42501', null, '폴더는 한 단계만');
select throws_ok($$ select public.set_role('00000000-0000-0000-0000-0000000000a3', 'admin') $$,
                 'P0001', 'not_owner', '관리자도 권한은 못 줌');

-- ---------- owner ----------
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000a1","role":"authenticated"}', true);
select is((public.set_role('00000000-0000-0000-0000-0000000000a3', 'admin')).role, 'admin',
          'owner 는 admin 을 줌');
select throws_ok($$ select public.set_role('00000000-0000-0000-0000-0000000000a3', 'king') $$,
                 'P0001', 'role_invalid', '모르는 권한');
select throws_ok($$ select public.set_role('00000000-0000-0000-0000-0000000000ff', 'user') $$,
                 'P0001', 'not_found', '없는 사람');
select throws_ok($$ select public.set_role('00000000-0000-0000-0000-0000000000a1', 'user') $$,
                 'P0001', 'last_owner', '마지막 owner 는 못 내림');
select lives_ok($$ select public.set_role('00000000-0000-0000-0000-0000000000a2', 'owner');
                   select public.set_role('00000000-0000-0000-0000-0000000000a1', 'user') $$,
                'owner 가 둘이면 하나는 내릴 수 있음');

select * from finish();
rollback;
