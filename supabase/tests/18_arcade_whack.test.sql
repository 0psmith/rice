-- 오락실 두더지 잡기: 판 확인(private.arcade_check_whack), 설정, 하루 상한과 시작 제한이 게임마다, 예전 앱이 부르는 모양. 실행: npx supabase test db
-- 판 보석은 20261231000001_arcade_no_gems.sql 부터 늘 0 (이슈 #162): 보석·상한 확인은 그 뒤 모양으로 합니다.
-- 설계: docs/plans/2026-12-05-두더지-잡기.md ("1부 서버", "서버 확인"). 15번(오락실)과 같은 방식으로,
-- 시간이 흐름은 서버 안의 일(postgres)로 started_at 을 지난 때로 바꿔 흉내 내고, 판 번호는 set_config('arc.*') 에 둡니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(60);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔
delete from public.app_config where key = 'min_app_version';

create function pg_temp.wk(n int) returns date language sql as $$ select r.d_from from private.period_range('week', n) r $$;

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a1700000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a17@test.local', now(), now()),
  ('b1700000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b17@test.local', now(), now()),
  ('c1700000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c17@test.local', now(), now()),
  ('d1700000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd17@test.local', now(), now()),
  ('a1700000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad17@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a1700000-0000-0000-0000-00000000000a', 'Whk1', 'user'),
  ('b1700000-0000-0000-0000-00000000000b', 'Whk2', 'user'),
  ('c1700000-0000-0000-0000-00000000000c', 'Whk3', 'user'),
  ('d1700000-0000-0000-0000-00000000000d', 'Whk4', 'user'),
  ('a1700000-0000-0000-0000-0000000000ad', 'WhkAdm', 'admin');

-- ---------- 점수 확인 함수 (core/arcade/whack.py 의 check 와 같은 식) ----------
select is(private.arcade_check_whack(1000, '{"hits": 20, "taps": 25, "stage": 3}', 30, '{"max_cps": 8}'), null,
          '맞는 판은 null');
select is(private.arcade_check_whack(1000, '{"hits": 40, "taps": 50, "stage": 6}', 55, '{"max_cps": 8}'), null,
          '늦게 시작한 정상 판(게임 시간 60초, 서버가 잰 55초)도 통과');
select is(private.arcade_check_whack(100, '{"hits": 10, "taps": 321, "stage": 1}', 30, '{"max_cps": 8}'), 'taps',
          '누른 수가 (초 + 10) x 초당 최대 넘음');
select is(private.arcade_check_whack(100, '{"hits": 10, "taps": 320, "stage": 1}', 30, '{"max_cps": 8}'), null,
          '누른 수가 딱 한도면 됨');
select is(private.arcade_check_whack(100, '{"hits": 26, "taps": 25, "stage": 1}', 30, '{"max_cps": 8}'), 'taps',
          '잡은 수가 누른 수보다 많음');
select is(private.arcade_check_whack(100, '{"hits": 10, "taps": 25, "stage": 7}', 600, '{"max_cps": 8}'), 'stage',
          '단계 7은 없음');
select is(private.arcade_check_whack(100, '{"hits": 10, "taps": 25, "stage": 0}', 30, '{"max_cps": 8}'), 'stage',
          '단계 0은 없음');
select is(private.arcade_check_whack(100, '{"hits": 10, "taps": 25, "stage": 6}', 30, '{"max_cps": 8}'), 'stage',
          '30초 판에 단계 6은 너무 높음 (1 + floor(40 / 10) = 5까지)');
select is(private.arcade_check_whack(100, '{"hits": 10, "taps": 25, "stage": 5}', 30, '{"max_cps": 8}'), null,
          '30초 판에 단계 5는 됨');
select is(private.arcade_check_whack(16201, '{"hits": 20, "taps": 25, "stage": 3}', 30, '{"max_cps": 8}'), 'score',
          '점수가 잡은 수 x 30 x 단계 x 9 넘음 (기본 점수 10 -> 30, 20261227000000_whack_points.sql)');
select is(private.arcade_check_whack(16200,'{"hits": 20, "taps": 25, "stage": 3}', 30, '{"max_cps": 8}'), null,
          '점수가 딱 한도면 됨');
select is(private.arcade_check_whack(-1, '{"hits": 0, "taps": 0, "stage": 1}', 30, '{"max_cps": 8}'), 'score', '음수 점수');
select is(private.arcade_check_whack(null, '{"hits": 0, "taps": 0, "stage": 1}', 30, '{"max_cps": 8}'), 'score', '점수 없음');
select is(private.arcade_check_whack(10, '{"hits": 5, "taps": 8}', 30, '{"max_cps": 8}'), 'counts', '칸 없음');
select is(private.arcade_check_whack(10, '{"hits": "x", "taps": 8, "stage": 1}', 30, '{"max_cps": 8}'), 'counts', '숫자가 아님');
select is(private.arcade_check_whack(10, '{"hits": -1, "taps": 8, "stage": 1}', 30, '{"max_cps": 8}'), 'counts', '음수 횟수');
select is(private.arcade_check_whack(10, '{"hits": 1.5, "taps": 8, "stage": 1}', 30, '{"max_cps": 8}'), 'counts', '정수가 아님');
select is(private.arcade_check_whack(10, '[1, 2]', 30, '{"max_cps": 8}'), 'counts', '객체가 아님');
select is(private.arcade_check_whack(10, null, 30, '{"max_cps": 8}'), 'counts', '횟수 없음');
select is(private.arcade_check_whack(100, '{"hits": 10, "taps": 321, "stage": 1}', 30, '{}'), 'taps',
          '설정에 max_cps 가 없으면 8로 봄');
select is(private.arcade_check_whack(100, '{"hits": 10, "taps": 320, "stage": 1}', 30, null), null,
          '설정이 아예 없어도 8로 봄');

-- ---------- 설정: 아는 게임, 기본값 ----------
select ok(private.arcade_known('whack'), 'whack 는 아는 게임');
select is((public.arcade_config() -> 'games' -> 'whack'), '{"max_cps": 8}'::jsonb, 'arcade_config 의 games 에 whack 기본값');
select is((public.arcade_config() -> 'games' -> 'word_rain'), '{"max_lps": 10, "stage_words": 15}'::jsonb,
          'word_rain 설정은 그대로');

-- ---------- 하루 표: 게임 칸과 기본 키 ----------
select col_not_null('public', 'arcade_daily', 'game', '게임 칸은 비면 안 됨');
select col_hasnt_default('public', 'arcade_daily', 'game', '새 행은 늘 게임을 적음 (기본값 없음)');
select throws_ok($$ insert into public.arcade_daily (user_id, day, gems) values ('d1700000-0000-0000-0000-00000000000d', private.kst_today(), 1) $$,
                 '23502', null, '게임 없이는 넣지 못함');
select lives_ok($$ insert into public.arcade_daily (user_id, day, game, gems) values
                     ('d1700000-0000-0000-0000-00000000000d', private.kst_today(), 'word_rain', 1),
                     ('d1700000-0000-0000-0000-00000000000d', private.kst_today(), 'whack', 2) $$,
                '같은 사람·같은 날이라도 게임마다 한 줄');
select throws_ok($$ insert into public.arcade_daily (user_id, day, game, gems) values ('d1700000-0000-0000-0000-00000000000d', private.kst_today(), 'whack', 3) $$,
                 '23505', null, '같은 게임은 한 줄');
delete from public.arcade_daily where user_id = 'd1700000-0000-0000-0000-00000000000d';

-- ---------- 게임별 하루 상한 (Whk1: word_rain 으로 오늘 30을 다 채움) ----------
insert into public.arcade_daily (user_id, day, game, gems) values ('a1700000-0000-0000-0000-00000000000a', private.kst_today(), 'word_rain', 30);
select set_config('request.jwt.claims', '{"sub":"a1700000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select ok(set_config('arc.w1', public.arcade_start('whack') ->> 'run_id', true) is not null, '두더지 판 시작 (word_rain 상한이 찬 사람도)');
select ok(set_config('arc.w2', public.arcade_start('word_rain') ->> 'run_id', true) is not null, 'word_rain 판 시작');
reset role;
update public.arcade_runs set started_at = now() - interval '60 seconds'
 where id in (current_setting('arc.w1')::bigint, current_setting('arc.w2')::bigint);
set local role authenticated;
select ok(set_config('arc.f1', public.arcade_finish(current_setting('arc.w1')::bigint, 1500,
                                                   '{"hits": 20, "taps": 25, "stage": 3}')::text, true) is not null, '두더지 판 끝냄');
select is(current_setting('arc.f1')::jsonb ->> 'status', 'done', '정상 두더지 판은 done');
select is(current_setting('arc.f1')::jsonb ->> 'gems', '0', '두더지 판도 보석 0 (판 보석 없음)');
select is(current_setting('arc.f1')::jsonb ->> 'cap_left', '0', 'cap_left 는 늘 0');
select is(public.arcade_finish(current_setting('arc.w2')::bigint, 1700, '{"words": 20, "letters": 100, "stage": 2}') ->> 'gems',
          '0', 'word_rain 도 0개');
reset role;
select is((select gems from public.arcade_daily where user_id = 'a1700000-0000-0000-0000-00000000000a' and game = 'whack'
              and day = private.kst_today()), null::int, '두더지 줄을 만들지 않음');
select is((select gems from public.arcade_daily where user_id = 'a1700000-0000-0000-0000-00000000000a' and game = 'word_rain'
              and day = private.kst_today()), 30, 'word_rain 줄은 그대로');

-- 두더지 상한도 자기 줄에서 참 (Whk2: 두더지로 28개)
insert into public.arcade_daily (user_id, day, game, gems) values ('b1700000-0000-0000-0000-00000000000b', private.kst_today(), 'whack', 28);
select set_config('request.jwt.claims', '{"sub":"b1700000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select ok(set_config('arc.w3', public.arcade_start('whack') ->> 'run_id', true) is not null, '판 w3');
reset role;
update public.arcade_runs set started_at = now() - interval '60 seconds' where id = current_setting('arc.w3')::bigint;
set local role authenticated;
select ok(set_config('arc.f3', public.arcade_finish(current_setting('arc.w3')::bigint, 1500,
                                                   '{"hits": 20, "taps": 25, "stage": 3}')::text, true) is not null, '판 w3 끝냄');
select is(current_setting('arc.f3')::jsonb ->> 'gems', '0', '두더지로 28개 받은 날 1500점도 0개');
select is(current_setting('arc.f3')::jsonb ->> 'cap_left', '0', '남은 상한 0');
reset role;

-- ---------- 예전 앱이 부르는 모양과 거절 ----------
select set_config('request.jwt.claims', '{"sub":"a1700000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is((select array_agg(k order by k) from jsonb_object_keys(current_setting('arc.f1')::jsonb) k),
          array['best', 'cap_left', 'gems', 'rank', 'runs_today', 'score', 'status'],
          'arcade_finish 가 돌려주는 칸은 예전 칸 + runs_today (예전 앱은 모르는 칸을 버림)');
select ok(set_config('arc.w4', public.arcade_start('whack') ->> 'run_id', true) is not null, '판 w4');
reset role;
update public.arcade_runs set started_at = now() - interval '60 seconds' where id = current_setting('arc.w4')::bigint;
set local role authenticated;
select is(public.arcade_finish(current_setting('arc.w4')::bigint, 100, '{"hits": 30, "taps": 25, "stage": 1}') ->> 'status',
          'rejected', '잡은 수가 누른 수보다 많은 판은 rejected');
reset role;
select is((select reason from public.arcade_runs where id = current_setting('arc.w4')::bigint), 'taps', '이유를 남김');
select is((select gems from public.arcade_runs where id = current_setting('arc.w4')::bigint), 0, 'rejected 는 보석 0');

-- ---------- 순위와 우편함에 두더지가 낌 ----------
set local role authenticated;
select is(public.arcade_board('whack') -> 'top' -> 0 ->> 'nickname', 'Whk1', '두더지 순위 (1500점 동점이고 끝낸 때도 같으면 user_id 순이라 a1… 인 Whk1 이 위)');
select is(public.arcade_board('whack') -> 'me' ->> 'best', '1500', '내 최고');
select is(public.arcade_inbox(), '[]'::jsonb, '우편함은 두더지가 있어도 부름');
reset role;

-- ---------- 판 시작 제한은 게임마다 (1시간 안에 60번) ----------
insert into public.arcade_runs (user_id, game, started_at, week, status)
select 'c1700000-0000-0000-0000-00000000000c', 'word_rain', now() - interval '10 minutes', pg_temp.wk(0), 'void'
  from generate_series(1, 60);
select set_config('request.jwt.claims', '{"sub":"c1700000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.arcade_start('word_rain') $$, 'P0001', 'arcade_busy', 'word_rain 을 1시간에 60번 시작했으면 거절');
select ok(public.arcade_start('whack') ? 'run_id', '그래도 두더지 시작은 됨');
reset role;

insert into public.arcade_runs (user_id, game, started_at, week, status)
select 'd1700000-0000-0000-0000-00000000000d', 'word_rain', now() - interval '10 minutes', pg_temp.wk(0), 'void'
  from generate_series(1, 59);
select set_config('request.jwt.claims', '{"sub":"d1700000-0000-0000-0000-00000000000d","role":"authenticated"}', true);
set local role authenticated;
select ok(public.arcade_start('word_rain') ? 'run_id', '59번 시작했으면 60번째는 됨');
select throws_ok($$ select public.arcade_start('word_rain') $$, 'P0001', 'arcade_busy', '61번째는 거절');
reset role;

-- ---------- 관리: 두더지 설정과 상위 판 ----------
select set_config('request.jwt.claims', '{"sub":"a1700000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is(public.admin_arcade_config('{"games": {"whack": {"max_cps": 12.5}}}') -> 'games' -> 'whack', '{"max_cps": 12.5}'::jsonb,
          '두더지 초당 최대 클릭을 바꿈');
select throws_ok($$ select public.admin_arcade_config('{"games": {"whack": {"max_cps": 0.5}}}') $$, 'P0001', 'arcade_config_invalid',
                 '서버 범위(1~100) 밖 거절');
select throws_ok($$ select public.admin_arcade_config('{"games": {"whack": {"max_cps": 101}}}') $$, 'P0001', 'arcade_config_invalid',
                 '서버 범위 위 거절');
select throws_ok($$ select public.admin_arcade_config('{"games": {"whack": {"max_lps": 5}}}') $$, 'P0001', 'arcade_config_invalid',
                 '두더지에 없는 칸 거절');
select is((public.admin_arcade_top('whack') -> 0) ->> 'nickname', 'Whk1', '두더지 상위 판');
reset role;

-- ---------- 권한 ----------
set local role authenticated;
select throws_ok($$ select private.arcade_check_whack(1, '{}', 1, '{}') $$, '42501', null, '확인 함수는 직접 못 부름');
reset role;

select * from finish();
rollback;
