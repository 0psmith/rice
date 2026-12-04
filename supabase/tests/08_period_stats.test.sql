-- 일·주·월 순위 준비: stats_daily 하루 칸, period_leaderboard, my_periods, 계정 합치기. 실행: npx supabase test db
-- 한 트랜잭션 안에서는 now() 가 같으므로 지난 날·지난주 칸은 stats_daily 에 직접 넣어 만듭니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(22);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a8000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a8@test.local', now(), now()),
  ('b8000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b8@test.local', now(), now()),
  ('c8000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c8@test.local', now(), now()),
  ('d8000000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd8@test.local', now(), now()),
  ('e8000000-0000-0000-0000-00000000000e', 'authenticated', 'authenticated', 'e8@test.local', now(), now());
insert into public.profiles (user_id, nickname, public_rank) values
  ('a8000000-0000-0000-0000-00000000000a', 'Pa', true),
  ('b8000000-0000-0000-0000-00000000000b', 'Pb', true),
  ('c8000000-0000-0000-0000-00000000000c', 'Pc', false),     -- 전체 순위 비공개
  ('d8000000-0000-0000-0000-00000000000d', 'Pd', true),      -- 매크로 의심
  ('e8000000-0000-0000-0000-00000000000e', 'Pe', true);      -- 합칠 계정

-- ---------- 하루 칸에 더하기 ----------
insert into public.saves (user_id, farm, level, total) values
  ('a8000000-0000-0000-0000-00000000000a', '{"coins": 1}', 1, 100000);
select is((select count(*)::int from public.stats_daily where user_id = 'a8000000-0000-0000-0000-00000000000a'), 0,
          '처음 올린 기록은 하루 칸에 넣지 않음');
update public.stats set updated_at = now() - interval '1 hour' where user_id = 'a8000000-0000-0000-0000-00000000000a';
update public.saves set total = 100300, farm = '{"coins": 2}' where user_id = 'a8000000-0000-0000-0000-00000000000a';
update public.stats set updated_at = now() - interval '1 hour' where user_id = 'a8000000-0000-0000-0000-00000000000a';
update public.saves set total = 100500, farm = '{"coins": 3}' where user_id = 'a8000000-0000-0000-0000-00000000000a';
select results_eq($$ select day, presses from public.stats_daily where user_id = 'a8000000-0000-0000-0000-00000000000a' $$,
                  $$ values ((now() at time zone 'Asia/Seoul')::date, 500::bigint) $$,
                  '늘어난 만큼 오늘(한국 시각) 칸에 더함 (300 + 200)');
update public.saves set total = 10, farm = '{"coins": 4}' where user_id = 'a8000000-0000-0000-0000-00000000000a';
select is((select presses from public.stats_daily where user_id = 'a8000000-0000-0000-0000-00000000000a'), 500::bigint,
          'total 이 줄어든 저장(초기화)은 빼지 않음');
update public.stats set updated_at = now() - interval '1 hour' where user_id = 'a8000000-0000-0000-0000-00000000000a';
update public.saves set total = 60, farm = '{"coins": 5}' where user_id = 'a8000000-0000-0000-0000-00000000000a';
select is((select presses from public.stats_daily where user_id = 'a8000000-0000-0000-0000-00000000000a'), 550::bigint,
          '초기화 뒤 다시 친 만큼은 더함');
update public.saves set device_name = '노트북' where user_id = 'a8000000-0000-0000-0000-00000000000a';
select is((select presses from public.stats_daily where user_id = 'a8000000-0000-0000-0000-00000000000a'), 550::bigint,
          'total 이 그대로인 저장은 아무것도 안 함');

-- ---------- 다른 사람들 (지난 날 칸은 직접 넣음) ----------
insert into public.saves (user_id, farm, level, total) values
  ('b8000000-0000-0000-0000-00000000000b', '{"coins": 1}', 3, 1000),
  ('c8000000-0000-0000-0000-00000000000c', '{"coins": 1}', 1, 1000),
  ('d8000000-0000-0000-0000-00000000000d', '{"coins": 1}', 1, 1000),
  ('e8000000-0000-0000-0000-00000000000e', '{"coins": 1}', 1, 1000);
update public.stats set flagged = true where user_id = 'd8000000-0000-0000-0000-00000000000d';
insert into public.stats_daily (user_id, day, presses) values
  ('b8000000-0000-0000-0000-00000000000b', private.kst_today(), 900),
  ('b8000000-0000-0000-0000-00000000000b', private.kst_today() - 1, 5000),
  ('b8000000-0000-0000-0000-00000000000b', private.kst_today() - 40, 99999),
  ('c8000000-0000-0000-0000-00000000000c', private.kst_today(), 7000),
  ('d8000000-0000-0000-0000-00000000000d', private.kst_today(), 999999),
  ('e8000000-0000-0000-0000-00000000000e', private.kst_today(), 40),
  ('e8000000-0000-0000-0000-00000000000e', private.kst_today() - 2, 60);

-- ---------- 기간 ----------
select results_eq($$ select d_from, d_to from private.period_range('day', 0) $$,
                  $$ values (private.kst_today(), private.kst_today() + 1) $$, '오늘 = [오늘, 내일)');
select results_eq($$ select extract(isodow from d_from)::int, d_to - d_from from private.period_range('week', 1) $$,
                  $$ values (1, 7) $$, '지난주 = 월요일부터 7일');
select results_eq($$ select extract(day from d_from)::int, d_from < private.kst_today() from private.period_range('month', 1) $$,
                  $$ values (1, true) $$, '지난달 = 1일부터');
select throws_ok($$ select * from private.period_range('year', 0) $$, 'P0001', 'period_invalid', '모르는 기간은 오류');

-- ---------- 순위 ----------
select set_config('request.jwt.claims', '{"sub":"a8000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
-- (기대값을 stats_daily 에서 직접 더하므로 역할을 바꾸기 전에)
select is((select presses from public.period_leaderboard('global', 'month', 0) where nickname = 'Pb'),
          (select sum(presses)::bigint from public.stats_daily
            where user_id = 'b8000000-0000-0000-0000-00000000000b'
              and day >= date_trunc('month', private.kst_today()::timestamp)::date),
          '이번 달 = 이번 달 1일부터 더한 값 (40일 전 칸은 빠짐)');
set local role authenticated;
select results_eq($$ select nickname, presses, rank from public.period_leaderboard('global', 'day') $$,
                  $$ values ('Pb'::text, 900::bigint, 1::bigint), ('Pa', 550, 2), ('Pe', 40, 3) $$,
                  '오늘 전체 순위: 비공개(Pc)·매크로 의심(Pd) 빠짐, 친 수 순');
select ok((select count(*) = 3 from public.period_leaderboard('global', 'week'))
          and (select presses from public.period_leaderboard('global', 'month') where nickname = 'Pb')
              >= 900, '이번 주·이번 달도 하루 칸을 더해 셈');
select is((select count(*)::int from public.period_leaderboard('global', 'day', 0, 2)), 2, 'lim 만큼만');
select results_eq($$ select nickname from public.period_leaderboard('friends', 'day') $$,
                  $$ values ('Pa'::text) $$, '친구 순위: 친구가 없으면 나만');
select results_eq($$ select period, presses from public.my_periods() $$,
                  $$ values ('day'::text, 550::bigint), ('week', 550), ('month', 550) $$, '내 오늘·이번 주·이번 달');
select throws_ok($$ select * from public.period_leaderboard('world', 'day') $$, 'P0001', 'scope_invalid',
                 '모르는 범위는 오류');
select throws_ok($$ select * from public.stats_daily $$, '42501', null, '하루 칸은 직접 읽을 수 없음');
select throws_ok($$ insert into public.stats_daily (user_id, day, presses)
                    values ('a8000000-0000-0000-0000-00000000000a', current_date, 1) $$, '42501', null,
                 '하루 칸은 직접 쓸 수 없음');
reset role;

set local role anon;
select throws_ok($$ select * from public.period_leaderboard('global', 'day') $$, '42501', null,
                 '로그인 안 하면 순위를 못 봄');
reset role;

-- ---------- 계정 합치기: 옮긴 total 은 더하지 않고, 합칠 계정의 하루 칸을 옮겨 더함 ----------
set local role service_role;
select is(public.admin_merge_accounts('a8000000-0000-0000-0000-00000000000a',
                                      'e8000000-0000-0000-0000-00000000000e', 'secondary') ->> 'kept_save',
          'secondary', '합칠 계정의 기록을 남김');
reset role;
select results_eq($$ select day, presses from public.stats_daily
                     where user_id = 'a8000000-0000-0000-0000-00000000000a' order by day $$,
                  $$ values (private.kst_today() - 2, 60::bigint), (private.kst_today(), 590::bigint) $$,
                  '오늘 = 550 + 40 (옮긴 기록의 total 차이는 더하지 않음), 이틀 전 60 도 옮김');
select is((select count(*)::int from public.stats_daily where user_id = 'e8000000-0000-0000-0000-00000000000e'), 0,
          '합친 계정의 하루 칸은 남지 않음');

select * from finish();
rollback;
