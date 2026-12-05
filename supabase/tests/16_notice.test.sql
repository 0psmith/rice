-- 서버 공지: 누구나 읽기, 관리자만 바꾸기, 바뀌면 정책 번호가 오름. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(16);

create function pg_temp.head() returns bigint language sql as $$ select (public.policy_head() ->> 'version')::bigint $$;
create temp table mark (v bigint);
insert into mark values (0);

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a6000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a16@test.local', now(), now()),
  ('b6000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b16@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a6000000-0000-0000-0000-00000000000a', 'Nadmin', 'admin'),
  ('b6000000-0000-0000-0000-00000000000b', 'Nuser', 'user');

-- ---------- 누구나 읽음 ----------
set local role anon;
select ok(public.game_notice() ?& array['text', 'updated_at'], '로그인 안 해도 공지를 읽음');
select ok(public.game_notice() ->> 'text' like '%보석%', '처음 공지에 보석 얻는 법이 있음');
select throws_ok($$ select * from public.notice $$, '42501', null, '공지 표는 직접 못 읽음');
select throws_ok($$ select public.admin_set_notice('x') $$, '42501', null, '로그인 안 하면 못 바꿈');
reset role;

-- ---------- 일반 사용자 ----------
select set_config('request.jwt.claims', '{"sub":"b6000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_set_notice('x') $$, 'P0001', 'not_admin', '일반 사용자는 공지를 못 바꿈');
select throws_ok($$ update public.notice set body = 'x' $$, '42501', null, '표를 직접 고치지 못함');
reset role;

-- ---------- 관리자 ----------
update mark set v = pg_temp.head();
select set_config('request.jwt.claims', '{"sub":"a6000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(public.admin_set_notice(E'- 새 공지\r\n- 둘째 줄\n\n  ') ->> 'text', E'- 새 공지\n- 둘째 줄',
          '줄바꿈을 맞추고 끝의 빈 줄·공백을 지움');
select is(public.game_notice() ->> 'text', E'- 새 공지\n- 둘째 줄', '모두에게 바로 보임');
reset role;
select is(pg_temp.head(), (select v + 1 from mark), '공지가 바뀌면 정책 번호가 오름');
select is((select updated_by from public.notice where id = 1), 'a6000000-0000-0000-0000-00000000000a'::uuid, '누가 바꿨는지 남김');

update mark set v = pg_temp.head();
set local role authenticated;
select is(public.admin_set_notice(E'- 새 공지\n- 둘째 줄') ->> 'text', E'- 새 공지\n- 둘째 줄', '같은 글도 받음');
reset role;
select is(pg_temp.head(), (select v from mark), '같은 글이면 정책 번호가 그대로');

set local role authenticated;
select throws_ok($$ select public.admin_set_notice(null) $$, 'P0001', 'notice_invalid', '빈 값(null)은 거절');
select throws_ok($$ select public.admin_set_notice(repeat('가', 4001)) $$, 'P0001', 'notice_invalid', '4000자 넘으면 거절');
select is(public.admin_set_notice(repeat('가', 4000)) ->> 'text', repeat('가', 4000), '4000자까지는 됨');
select is(public.admin_set_notice('') ->> 'text', '', '빈 글로 공지를 없앨 수 있음');
reset role;

select * from finish();
rollback;
