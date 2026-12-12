-- 레벨디자인 v2 (20261229000000_level_design_v2.sql, 이슈 #153): 레벨 표 1000칸, v1 표 함수, 레벨 한도는 표 중 높은 쪽
-- (v1 표로 레벨을 센 예전 앱의 기록을 잘못 표시하지 않게). v3(20270101000010_level_design_v3.sql, 이슈 #216)부터 v2 표는
-- private.level_table_v2() 로 남고 레벨 한도는 v3·v2·v1 중 높은 쪽이라 아래 한도 값은 그대로. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(13);
delete from public.app_config where key = 'min_app_version';
update public.app_config set value = '5' where key = 'exp_cap_mult';

-- ---------- 표 ----------
select is(cardinality(private.level_table_v2()), 1000, 'v2 레벨 표는 1000칸');
select is((private.level_table_v2())[2], 30::bigint, 'v2 레벨 2 = 경험치 30');
select is((private.level_table_v2())[1000], 30000000::bigint, 'v2 레벨 1000 = 경험치 3천만');
select is(cardinality(private.level_table_v1()), 100, '예전 레벨 표는 100칸');
select is(private.level_of_v2(29), 1, 'v2 표로 29 = 레벨 1');
select is(private.level_of_v2(30), 2, 'v2 표로 30 = 레벨 2');
select is(private.level_of_v1(5000), 10, '예전 표로는 5000 = 레벨 10');
select is(private.level_of_v1(999999999), 100, '예전 표의 끝');

-- ---------- 레벨 한도: 두 표 중 높은 쪽 ----------
select is(private.level_cap(123), 6, '총 123번 (경험치 최대 615): 새 표로는 5, 예전 표로는 6 → 6');
select is(private.level_cap(30000), 71, '총 3만번 (경험치 최대 15만): v2 표 71 이 v1 표 18·v3 표 17 보다 높음');

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2600000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a26@test.local', now(), now()),
  ('b2600000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b26@test.local', now(), now());
insert into public.profiles (user_id, nickname, public_rank) values
  ('a2600000-0000-0000-0000-00000000000a', 'T26a', true),
  ('b2600000-0000-0000-0000-00000000000b', 'T26b', true);

insert into public.saves (user_id, farm, level, total) values
  ('a2600000-0000-0000-0000-00000000000a', '{"coins": 1}', 6, 123);
select is((select flagged from public.stats where user_id = 'a2600000-0000-0000-0000-00000000000a'), false,
          '예전 앱이 예전 표로 센 레벨 6 (총 123번, 부스터)은 표시하지 않음');
update public.saves set level = 7, farm = '{"coins": 2}' where user_id = 'a2600000-0000-0000-0000-00000000000a';
select is((select flag_reason from public.stats where user_id = 'a2600000-0000-0000-0000-00000000000a'), 'level',
          '어느 표로도 갈 수 없는 레벨은 표시 (level)');

insert into public.saves (user_id, farm, level, total) values
  ('b2600000-0000-0000-0000-00000000000b', '{"coins": 1, "table": 2}', 71, 30000);
select is((select flagged from public.stats where user_id = 'b2600000-0000-0000-0000-00000000000b'), false,
          '새 앱의 새 표 레벨 71 (총 3만번, 부스터)은 표시하지 않음');

select * from finish();
rollback;
