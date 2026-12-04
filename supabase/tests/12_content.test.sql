-- 서버 콘텐츠: 읽기는 누구나, 쓰기는 관리자, 모양 검사, 지킬 것, rev, 버킷 경로. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(22);

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a3000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a12@test.local', now(), now()),
  ('b3000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b12@test.local', now(), now()),
  ('c3000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c12@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a3000000-0000-0000-0000-00000000000a', 'Cadmin', 'admin'),
  ('b3000000-0000-0000-0000-00000000000b', 'Cpet', 'pet_admin'),
  ('c3000000-0000-0000-0000-00000000000c', 'Cuser', 'user');

-- ---------- 관리자: 만들기·고치기 ----------
select set_config('request.jwt.claims', '{"sub":"a3000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ insert into public.content (kind, id, data, files) values
  ('skin', 'sakura', '{"name": "벚꽃", "price": 1500}',
   '{"normal": {"path": "skin/sakura/sakura_normal_sheet.png", "sha": "x", "w": 2016, "h": 400}}') $$,
  '관리자는 스킨을 만듦');
select is((select rev from public.content where kind = 'skin' and id = 'sakura'), 1, '처음 rev 1');
select lives_ok($$ update public.content set data = '{"name": "벚꽃", "price": 2000}' where kind = 'skin' and id = 'sakura' $$,
                '가격 바꾸기');
select is((select rev from public.content where kind = 'skin' and id = 'sakura'), 2, '바뀌면 rev 가 오름');
select lives_ok($$ update public.content set sort = sort where kind = 'skin' and id = 'sakura' $$, '그대로 쓰기');
select is((select rev from public.content where kind = 'skin' and id = 'sakura'), 2, '안 바뀌면 rev 그대로');
select lives_ok($$ update public.content set status = 'hidden' where kind = 'skin' and id = 'sakura' $$, '숨기기');
select throws_ok($$ delete from public.content where kind = 'skin' and id = 'sakura' $$, '42501', null, '지우기는 없음');

select throws_ok($$ insert into public.content (kind, id, data, files) values
  ('skin', 'bad', '{}', '{"wall": {"path": "skin/bad/a.png"}}') $$, 'P0001', 'content_invalid', '모르는 칸');
select throws_ok($$ insert into public.content (kind, id, data, files) values
  ('skin', 'bad', '{}', '{"normal": {"path": "skin/other/a.png"}}') $$, 'P0001', 'content_invalid', '다른 id 폴더');
select throws_ok($$ insert into public.content (kind, id, data, files) values
  ('font', 'bad', '{}', '{"font": {"path": "font/bad/x.exe"}}') $$, 'P0001', 'content_invalid', '모르는 파일 종류');
select throws_ok($$ insert into public.content (kind, id, data) values ('music', 'x', '{}') $$, '23514', null,
                 '모르는 종류');

-- 지킬 것
select throws_ok($$ insert into public.content (kind, id, data, status) values ('skin', 'green', '{"price": 0}', 'hidden') $$,
                 'P0001', 'content_protected', '기본 스킨은 숨기지 못함');
select throws_ok($$ insert into public.content (kind, id, data) values ('font', 'default', '{"price": 500}') $$,
                 'P0001', 'content_protected', '기본 글꼴은 값이 0');
select lives_ok($$ insert into public.content (kind, id, data) values ('crop', 'daisy', '{"name": "데이지", "price": 0}') $$,
                '내장 작물 고치기 (서버에 올림)');
select throws_ok($$ update public.content set data = '{"name": "국화", "price": 0}' where kind = 'crop' and id = 'daisy' $$,
                 'P0001', 'crop_name_immutable', '작물 이름은 못 바꿈');
select throws_ok($$ insert into public.content (kind, id, data) values ('crop', 'daisy2', '{"name": "데이지"}') $$,
                 'P0001', 'crop_name_taken', '같은 이름의 작물을 또 만들지 못함');
reset role;

-- ---------- 펫 담당·일반: 못 씀, 로그인 안 해도 읽음 ----------
select set_config('request.jwt.claims', '{"sub":"b3000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ insert into public.content (kind, id, data) values ('effect', 'petx', '{}') $$, '42501', null,
                 '펫 담당은 콘텐츠를 못 만듦');
select is((select count(*)::int from public.content where kind = 'skin'), 1, '로그인한 사람은 읽음');
reset role;
set local role anon;
select is((select data ->> 'price' from public.content where kind = 'skin' and id = 'sakura'), '2000',
          '로그인 안 해도 읽음 (숨긴 것도: 이미 가진 사람이 씀)');
reset role;

select ok(private.content_path_ok('crop/daisy/daisy_1_seed.png') and not private.content_path_ok('crop/daisy/../x.png'),
          '버킷 경로 검사');
select is((select count(*)::int from public.admin_log where action like 'content_%'), 4, '바꾼 것을 관리 기록에 남김');

select * from finish();
rollback;
