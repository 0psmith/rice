-- 평생 타이핑·클릭 기록: farm_count, stats.keys_all·clicks_all, stats_daily.clicks, 시즌·계정 합치기, 보이지 않음.
-- 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(33);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a1400000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a14@test.local', now(), now()),
  ('b1400000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b14@test.local', now(), now()),
  ('c1400000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c14@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a1400000-0000-0000-0000-00000000000a', 'Ca', 'owner'),
  ('b1400000-0000-0000-0000-00000000000b', 'Cb', 'user'),
  ('c1400000-0000-0000-0000-00000000000c', 'Cc', 'user');     -- 합칠 계정

-- ---------- farm_count ----------
select is(private.farm_count('{"counts": {"keys": 12, "clicks": 3}}', 'keys'), 12::bigint, '정수는 그대로');
select is(private.farm_count('{"counts": {"keys": 12.0}}', 'keys'), 12::bigint, '12.0 도 정수');
select is(private.farm_count('{"coins": 1}', 'keys'), null::bigint, 'counts 가 없으면 null');
select is(private.farm_count('{"counts": [1, 2]}', 'keys'), null::bigint, 'counts 가 dict 가 아니면 null');
select is(private.farm_count('{"counts": {"keys": "12"}}', 'keys'), null::bigint, '글자는 null');
select is(private.farm_count('{"counts": {"keys": -1}}', 'keys'), null::bigint, '음수는 null');
select is(private.farm_count('{"counts": {"keys": 1.5}}', 'keys'), null::bigint, '소수는 null');
select is(private.farm_count('{"counts": {"keys": 1000000000001}}', 'keys'), null::bigint, '10^12 넘으면 null');
select is(private.farm_count('{"counts": {"keys": 1000000000000}}', 'keys'), 1000000000000::bigint, '10^12 까지는 됨');
select is(private.farm_count('"x"', 'keys'), null::bigint, '농장이 dict 가 아니면 null');

-- ---------- 처음 올린 기록 ----------
insert into public.saves (user_id, farm, level, total) values
  ('a1400000-0000-0000-0000-00000000000a', '{"coins": 1, "counts": {"keys": 50, "clicks": 7}}', 1, 100);
select results_eq($$ select keys_all, clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (100::bigint, 7::bigint) $$, '처음 올린 기록: keys_all 은 total 아래로 안 내려감, clicks_all 그대로');
select is((select count(*)::int from public.stats_daily where user_id = 'a1400000-0000-0000-0000-00000000000a'), 0,
          '처음 올린 기록은 하루 칸에 넣지 않음 (클릭도)');

-- ---------- 늘어난 만큼 ----------
update public.stats set updated_at = now() - interval '1 hour' where user_id = 'a1400000-0000-0000-0000-00000000000a';
update public.saves set total = 300, farm = '{"coins": 2, "counts": {"keys": 500, "clicks": 20}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
select results_eq($$ select keys_all, clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (500::bigint, 20::bigint) $$, 'counts 를 따름');
select results_eq($$ select presses, clicks from public.stats_daily where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (200::bigint, 13::bigint) $$, '오늘 칸: 늘어난 입력 200, 늘어난 클릭 13');

-- 클릭만 늘어난 저장 (total 그대로): 하루 칸 clicks 만 더하고, 아무리 많아도 의심 표시는 켜지 않음
update public.saves set farm = '{"coins": 2, "counts": {"keys": 500, "clicks": 50000020}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
select results_eq($$ select presses, clicks from public.stats_daily where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (200::bigint, 50000013::bigint) $$, '클릭만 늘어도 하루 칸에 더함');
select results_eq($$ select clicks_all, flagged from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (50000020::bigint, false) $$, '클릭은 기록만 (매크로 의심 표시 없음)');

-- 줄어든 클릭은 빼지 않음
update public.saves set farm = '{"coins": 2, "counts": {"keys": 500, "clicks": 10}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
select results_eq($$ select clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (50000020::bigint) $$, '줄어든 기록을 올려도 clicks_all 은 내려가지 않음');
select is((select clicks from public.stats_daily where user_id = 'a1400000-0000-0000-0000-00000000000a'),
          50000013::bigint, '줄어든 클릭은 하루 칸에서 빼지 않음');

-- ---------- 예전 앱이 올린 기록 (counts 없음) ----------
update public.stats set updated_at = now() - interval '1 hour' where user_id = 'a1400000-0000-0000-0000-00000000000a';
update public.saves set total = 350, farm = '{"coins": 3}' where user_id = 'a1400000-0000-0000-0000-00000000000a';
select results_eq($$ select keys_all, clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (500::bigint, 50000020::bigint) $$, 'counts 가 없으면(예전 앱) 지난 값 그대로');
select results_eq($$ select presses, clicks from public.stats_daily where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (250::bigint, 50000013::bigint) $$, '입력은 더하고, 클릭은 기준이 없어 더하지 않음');
update public.saves set farm = '{"coins": 3, "counts": {"keys": 600, "clicks": 15}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
select is((select clicks from public.stats_daily where user_id = 'a1400000-0000-0000-0000-00000000000a'),
          50000013::bigint, '지난 기록에 counts 가 없었으면 클릭을 더하지 않음 (다음부터 셈)');
update public.stats set updated_at = now() - interval '1 hour' where user_id = 'a1400000-0000-0000-0000-00000000000a';
update public.saves set total = 2000, farm = '{"coins": 3, "counts": {"keys": "많이", "clicks": -4}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
select results_eq($$ select keys_all, clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (2000::bigint, 50000020::bigint) $$, '이상한 counts: 지난 값, 키 입력은 total 이상');

-- ---------- 번호가 바뀜 (예전 시즌) ----------
-- 새 번호로 처음 올린 기록: presses 는 새 total 전부, 클릭은 평생 횟수라 늘어난 만큼만
update public.saves set farm = '{"coins": 3, "counts": {"keys": 2000, "clicks": 15}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
-- 예전 admin_start_season(20270101000000_full_reset.sql 에서 없앰)이 하던 일을 그대로 흉내 냄: 번호를 올리고 순위 요약의
-- total 만 0 으로. (전체 초기화는 stats 를 지우므로 30_full_reset 에서 봄. 여기서는 번호가 바뀐 기록의 평생 횟수 셈만 봄)
insert into public.seasons (id, name) values (2, '초기화 2');
update public.stats set total = 0, level = 1, updated_at = now(),
       day_start = (now() at time zone 'Asia/Seoul')::date, day_base = 0, day_allow = 500000;
select is(private.season_now(), 2, '새 번호 2');
select results_eq($$ select total, keys_all, clicks_all from public.stats
                     where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (0::bigint, 2000::bigint, 50000020::bigint) $$, '새 시즌: total 만 0, 평생 횟수는 그대로');
update public.saves set season = 2, total = 40, level = 1,
       farm = '{"coins": 0, "season": 2, "counts": {"keys": 2040, "clicks": 18}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
select results_eq($$ select keys_all, clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (2040::bigint, 50000020::bigint) $$, '새 시즌 기록: 키 입력은 이어서, 클릭은 지난 최고 그대로');
select results_eq($$ select presses, clicks from public.stats_daily where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (1940::bigint, 50000016::bigint) $$, '하루 칸: 입력 + 40 (새 시즌 total), 클릭 + 3');

-- ---------- 계정 합치기: 하루 칸 clicks 도 옮겨 더함 ----------
insert into public.saves (user_id, farm, level, total, season) values
  ('c1400000-0000-0000-0000-00000000000c', '{"coins": 1, "season": 2, "counts": {"keys": 9, "clicks": 4}}', 1, 9, 2);
insert into public.stats_daily (user_id, day, presses, clicks) values
  ('c1400000-0000-0000-0000-00000000000c', private.kst_today(), 9, 4),
  ('c1400000-0000-0000-0000-00000000000c', private.kst_today() - 1, 5, 2);
select set_config('request.jwt.claims', '{"role":"service_role"}', true);   -- Edge Function 처럼 (시즌 막기는 로그인한 사용자만)
set local role service_role;
select is(public.admin_merge_accounts('a1400000-0000-0000-0000-00000000000a',
                                      'c1400000-0000-0000-0000-00000000000c', 'secondary') ->> 'kept_save',
          'secondary', '합칠 계정의 기록을 남김');
reset role;
select results_eq($$ select day, presses, clicks from public.stats_daily
                     where user_id = 'a1400000-0000-0000-0000-00000000000a' order by day $$,
                  $$ values (private.kst_today() - 1, 5::bigint, 2::bigint),
                            (private.kst_today(), 1949::bigint, 50000020::bigint) $$,
                  '하루 칸의 clicks 도 옮겨 더함 (옮긴 기록의 차이는 더하지 않음)');
select results_eq($$ select keys_all, clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (2040::bigint, 50000020::bigint) $$, '합칠 계정의 작은 기록을 남겨도 평생 횟수는 내려가지 않음');

-- ---------- 기록 초기화 (농장 counts 가 0부터): 서버 평생 칸은 그대로, 넘어서면 따라감 ----------
update public.saves set total = 0, level = 1, farm = '{"coins": 0, "season": 2, "counts": {"keys": 0, "clicks": 0}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
select results_eq($$ select keys_all, clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (2040::bigint, 50000020::bigint) $$, '낮은 counts 를 올려도 서버 평생 칸은 그대로');
update public.saves set total = 3000, farm = '{"coins": 0, "season": 2, "counts": {"keys": 3000, "clicks": 50000021}}'
 where user_id = 'a1400000-0000-0000-0000-00000000000a';
select results_eq($$ select keys_all, clicks_all from public.stats where user_id = 'a1400000-0000-0000-0000-00000000000a' $$,
                  $$ values (3000::bigint, 50000021::bigint) $$, '지난 최고를 넘으면 농장 값을 따름');

-- ---------- 표 칸은 직접 못 읽고, friend_farm 으로만 보임 ----------
insert into public.saves (user_id, farm, level, total, season) values
  ('b1400000-0000-0000-0000-00000000000b', '{"coins": 1, "season": 2, "counts": {"keys": 3, "clicks": 1}}', 1, 3, 2);
select set_config('request.jwt.claims', '{"sub":"b1400000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select keys_all from public.stats where user_id = 'b1400000-0000-0000-0000-00000000000b' $$,
                 '42501', null, '본인도 keys_all 칸은 직접 읽을 수 없음');
select ok(public.friend_farm('b1400000-0000-0000-0000-00000000000b') ?& array['keys_all', 'clicks_all'],
          'friend_farm 에는 평생 횟수가 있음 (친구 농장 카드, 20270101000020_friend_card.sql)');
reset role;

select * from finish();
rollback;
