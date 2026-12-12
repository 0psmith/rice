-- 기록 변조 막기: 처음 올린 기록 크기, 레벨 한도, 디버그·파일 변경 표시, flag_reason. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(16);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a1000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a10@test.local', now(), now()),
  ('b1000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b10@test.local', now(), now()),
  ('c1000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c10@test.local', now(), now()),
  ('d1000000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd10@test.local', now(), now()),
  ('e1000000-0000-0000-0000-00000000000e', 'authenticated', 'authenticated', 'e10@test.local', now(), now());
insert into public.profiles (user_id, nickname, public_rank) values
  ('a1000000-0000-0000-0000-00000000000a', 'Ta', true),
  ('b1000000-0000-0000-0000-00000000000b', 'Tb', true),
  ('c1000000-0000-0000-0000-00000000000c', 'Tc', true),
  ('d1000000-0000-0000-0000-00000000000d', 'Td', true),
  ('e1000000-0000-0000-0000-00000000000e', 'Te', true);

-- ---------- 레벨 표 ----------
select is(private.level_of(0), 1, '경험치 0 = 레벨 1');
select is(private.level_of(5000), 3, '5000 = 레벨 3 (레벨디자인 v3, 앱의 level_of 와 같음)');
select is(private.level_of(999999999), 500, '끝을 넘으면 최고 레벨');
select is(private.level_cap(1000), 13, '총 1000번이면 경험치 최대 5000 → 레벨 13까지 (v2 표, v3 표로는 3·v1 표로는 10)');

-- ---------- 처음 올린 기록 ----------
insert into public.saves (user_id, farm, level, total) values
  ('a1000000-0000-0000-0000-00000000000a', '{"coins": 1}', 18, 159332);
select results_eq($$ select flagged, flag_reason from public.stats where user_id = 'a1000000-0000-0000-0000-00000000000a' $$,
                  $$ values (false, null::text) $$, '오래 친 보통 기록은 처음 올려도 괜찮음');
insert into public.saves (user_id, farm, level, total) values
  ('b1000000-0000-0000-0000-00000000000b', '{"coins": 1}', 100, 20000000);
select results_eq($$ select flagged, flag_reason from public.stats where user_id = 'b1000000-0000-0000-0000-00000000000b' $$,
                  $$ values (true, 'first'::text) $$, '처음부터 너무 큰 기록은 표시 (first)');

-- ---------- 레벨 ----------
insert into public.saves (user_id, farm, level, total) values
  ('c1000000-0000-0000-0000-00000000000c', '{"coins": 1}', 10, 1000);
select is((select flagged from public.stats where user_id = 'c1000000-0000-0000-0000-00000000000c'), false,
          '레벨 부스터를 끝까지 써서 갈 수 있는 레벨은 괜찮음');
update public.saves set level = 14, farm = '{"coins": 2}' where user_id = 'c1000000-0000-0000-0000-00000000000c';
select results_eq($$ select flagged, flag_reason from public.stats where user_id = 'c1000000-0000-0000-0000-00000000000c' $$,
                  $$ values (true, 'level'::text) $$, '총 입력으로 갈 수 없는 레벨은 표시 (level)');
update public.saves set level = 1, farm = '{"coins": 3}' where user_id = 'c1000000-0000-0000-0000-00000000000c';
select results_eq($$ select flagged, flag_reason from public.stats where user_id = 'c1000000-0000-0000-0000-00000000000c' $$,
                  $$ values (true, 'level'::text) $$, '표시와 까닭은 남음');

update public.app_config set value = '10' where key = 'exp_cap_mult';
select is(private.level_cap(1000), 19, '경험치 배율 한도를 올리면 레벨 한도도 오름 (10000 → 레벨 19)');
update public.app_config set value = '5' where key = 'exp_cap_mult';

-- ---------- 디버그·파일 변경 표시 ----------
insert into public.saves (user_id, farm, level, total) values
  ('d1000000-0000-0000-0000-00000000000d', '{"coins": 1, "dev": "nope"}', 1, 10);
select is((select flagged from public.stats where user_id = 'd1000000-0000-0000-0000-00000000000d'), false,
          '모르는 dev 값은 무시');
update public.saves set farm = '{"coins": 1, "dev": "debug"}' where user_id = 'd1000000-0000-0000-0000-00000000000d';
select results_eq($$ select flagged, flag_reason from public.stats where user_id = 'd1000000-0000-0000-0000-00000000000d' $$,
                  $$ values (true, 'debug'::text) $$, '디버그 메뉴를 쓴 농장은 표시 (debug)');
insert into public.saves (user_id, farm, level, total) values
  ('e1000000-0000-0000-0000-00000000000e', '{"coins": 1, "dev": "edited"}', 1, 10);
select results_eq($$ select flagged, flag_reason from public.stats where user_id = 'e1000000-0000-0000-0000-00000000000e' $$,
                  $$ values (true, 'edited'::text) $$, '저장 파일이 바뀐 농장은 표시 (edited)');

-- ---------- 속도 표시의 까닭, 순위에서 빠짐 ----------
update public.stats set updated_at = now() - interval '1 second' where user_id = 'a1000000-0000-0000-0000-00000000000a';
update public.saves set total = 259332, farm = '{"coins": 9}' where user_id = 'a1000000-0000-0000-0000-00000000000a';
select results_eq($$ select flagged, flag_reason from public.stats where user_id = 'a1000000-0000-0000-0000-00000000000a' $$,
                  $$ values (true, 'speed'::text) $$, '속도 표시도 까닭을 남김 (speed)');

select set_config('request.jwt.claims', '{"sub":"a1000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is((select flag_reason from public.stats where user_id = 'a1000000-0000-0000-0000-00000000000a'), 'speed',
          '본인은 까닭을 읽을 수 있음');
select is((select count(*)::int from public.leaderboard('global')), 0, '표시된 사람은 전체 순위에서 빠짐');
reset role;

select * from finish();
rollback;
