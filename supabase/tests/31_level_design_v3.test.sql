-- 레벨디자인 v3 (20270101000010_level_design_v3.sql, 이슈 #216): 레벨 표 500칸, 작물 만렙 20,
-- 레벨 한도는 v3·v2·v1 표 중 높은 쪽 (게시 전 앱이 v2 표로 센 레벨을 잘못 표시하지 않게). 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(10);
update public.app_config set value = '5' where key = 'exp_cap_mult';

select is(cardinality(private.level_table()), 500, '새 레벨 표는 500칸');
select is((private.level_table())[2], 1300::bigint, '레벨 2 = 경험치 1,300');
select is((private.level_table())[500], 21060000::bigint, '레벨 500 = 경험치 21,060,000');
select is(private.level_of(1299), 1, '1299 = 레벨 1');
select is(private.level_of(1300), 2, '1300 = 레벨 2');
select is(private.level_of(999999999), 500, '끝을 넘으면 최고 레벨 500');
select is(private.crop_level_max(), 20::bigint, '내장 작물 만렙 20');
select is(private.level_of_v2(5000000), 408, 'v2 표로 경험치 500만 = 레벨 408');
select is(private.level_cap(1000000), 408, '총 100만번 (경험치 최대 500만): v3 표 203 보다 v2 표 408 이 높음');
select is(private.crop_top_level('쌀'), 20::bigint, '서버 콘텐츠에 없는 작물의 만렙은 내장 만렙 20');

select * from finish();
rollback;
